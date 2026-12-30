"""Central registry, with locally generated credentials. Monitoring only."""
import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import planner
import battery_monitor
from contextlib import closing
from pathlib import Path

def read_config(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def valid_id(value):
    return isinstance(value,str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",value) is not None

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def same(a,b):
    return isinstance(a,str) and isinstance(b,str) and hmac.compare_digest(a.encode(),b.encode())

def admin_ok(config, authorization):
    if not authorization.startswith("Basic "):
        return False
    try:
        user,password=base64.b64decode(authorization[6:],validate=True).decode().split(":",1)
        return user=="admin" and same(digest(password),config["admin_hash"])
    except (ValueError,UnicodeError):
        return False

def agent_ok(config,node,authorization):
    item=config.get("agents",{}).get(node,{})
    return authorization.startswith("Bearer ") and same(digest(authorization[7:]),item.get("token_hash"))

def init_db(db):
    with closing(sqlite3.connect(db)) as con, con:
        planner.init(con)
        battery_monitor.init(con)
        con.execute("CREATE TABLE IF NOT EXISTS registry (id TEXT PRIMARY KEY, role TEXT NOT NULL, token_hash TEXT NOT NULL, removed INTEGER NOT NULL DEFAULT 0)")
        con.execute("CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, ts INTEGER NOT NULL, payload TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS samples (ts INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS agent_samples (id TEXT NOT NULL, ts INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(id,ts))")

def effective_config(db,config):
    """Overlay managed entries over original root-owned config; no permission changes."""
    out=dict(config)
    entries=dict(config.get("agents",{}))
    with closing(sqlite3.connect(db)) as con:
        for node,role,token_hash,removed in con.execute("SELECT id,role,token_hash,removed FROM registry"):
            if removed:
                entries.pop(node,None)
            else:
                entries[node]={"role":role,"token_hash":token_hash}
    out["agents"]=entries
    return out

def manage(db,base_config,action,node,role=None):
    if not valid_id(node) or action not in ("add","rotate","remove"):
        raise ValueError("Invalid action or client ID")
    config=effective_config(db,base_config)
    existing=config["agents"].get(node)
    if action=="add":
        if existing or role not in ("ups","client"):
            raise ValueError("Client already exists or role is invalid")
        if node==config["reference"] and role!="ups":
            raise ValueError("Reference must have UPS role")
    else:
        if not existing:
            raise ValueError("Client does not exist")
        role=existing["role"]
    token=secrets.token_urlsafe(32) if action!="remove" else None
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("INSERT OR REPLACE INTO registry VALUES (?,?,?,?)",(node,role,digest(token) if token else "",int(action=="remove")))
        # Invalidate current connectivity, but retain history.
        con.execute("DELETE FROM agents WHERE id=?",(node,))
        con.execute("DELETE FROM agent_rehearsal WHERE id=?",(node,))
        if action=="remove":
            con.execute("DELETE FROM policies WHERE id=?",(node,))
    return {"id":node,"action":action,"token":token}

def normalize(payload,role,now):
    if not isinstance(payload,dict):
        raise ValueError("Invalid sample")
    source=payload.get("source")
    state=payload.get("state")
    stamp=payload.get("timestamp")
    if type(stamp) not in (int,float) or not abs(now-stamp)<=30:
        raise ValueError("Stale sample or unsynchronized clock")
    if role=="client":
        return {"source":"client","state":"unknown","timestamp":now}
    if source not in ("usb","nut") or state not in ("online","battery","unknown"):
        raise ValueError("Invalid UPS source")
    values=payload.get("values",{})
    if not isinstance(values,dict) or len(values)>64:
        raise ValueError("Invalid values")
    clean={k:v for k,v in values.items() if isinstance(k,str) and len(k)<=80 and isinstance(v,str) and len(v)<=256}
    return {"source":source,"state":state,"values":clean if state!="unknown" else {},
            "timestamp":now,"reported_timestamp":stamp}

def record(db,config,node,payload,now=None):
    now=int(time.time()) if now is None else now
    role=config["agents"][node]["role"]
    sample=normalize(payload,role,now)
    sample["node"]=node
    encoded=json.dumps(sample)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("INSERT OR REPLACE INTO agents VALUES (?,?,?)",(node,now,encoded))
        if role=="ups":
            con.execute("INSERT OR REPLACE INTO agent_samples VALUES (?,?,?)",(node,now,encoded))
            con.execute("DELETE FROM agent_samples WHERE ts<?",(now-30*86400,))
        if role=="ups":
            battery_monitor.observe(con,node,sample,now)
        planner.report(con,node,payload,now)
        if node==config["reference"] and role=="ups":
            planner.observe(con,sample["state"],now)
            con.execute("INSERT OR REPLACE INTO samples VALUES (?,?)",(now,encoded))
            con.execute("DELETE FROM samples WHERE ts<?",(now-30*86400,))
    return sample

def devices(db,config,now=None):
    now=int(time.time()) if now is None else now
    with closing(sqlite3.connect(db)) as con:
        rows={node:(ts,json.loads(payload)) for node,ts,payload in con.execute("SELECT id,ts,payload FROM agents")}
    out=[]
    for node,item in sorted(config["agents"].items()):
        ts,sample=rows.get(node,(0,{}))
        fresh=ts>0 and 0<=now-ts<=20
        out.append({"id":node,"role":item["role"],"reference":node==config["reference"],
                    "connected":fresh,"last_seen":ts,"state":sample.get("state","unknown") if fresh else "unknown",
                    "source":sample.get("source","unknown") if fresh else "unknown"})
    return out

def reference_status(db,config,now=None):
    now=int(time.time()) if now is None else now
    node=config["reference"]
    with closing(sqlite3.connect(db)) as con:
        row=con.execute("SELECT ts,payload FROM agents WHERE id=?",(node,)).fetchone()
    if not row or not 0<=now-row[0]<=20 or config["agents"].get(node,{}).get("role")!="ups":
        return {"state":"unknown","source":"remote","timestamp":0,"error":"Brak aktualnych danych z referencyjnego UPS"}
    return json.loads(row[1])

def save(path,config):
    import os
    import tempfile
    path=Path(path)
    fd,name=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            if path.exists():
                st=path.stat()
                os.fchown(f.fileno(),st.st_uid,st.st_gid)
            os.fchmod(f.fileno(),0o640)
            json.dump(config,f,indent=2)
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def cli():
    p=argparse.ArgumentParser()
    p.add_argument("--config",default="/etc/powerguard/central.json")
    sub=p.add_subparsers(dest="action",required=True)
    init=sub.add_parser("init")
    init.add_argument("--reference",default="windows-ups")
    add=sub.add_parser("add")
    add.add_argument("id")
    add.add_argument("--role",choices=("ups","client"),default="ups")
    a=p.parse_args()
    if a.action=="init":
        if Path(a.config).exists():
            raise SystemExit("Configuration already exists; not overwriting")
        if not valid_id(a.reference):
            raise SystemExit("Invalid reference ID")
        password=secrets.token_urlsafe(24)
        save(a.config,{"reference":a.reference,"admin_hash":digest(password),"agents":{}})
        print("Dashboard user: admin")
        print("Dashboard password (store securely):",password)
    elif a.action=="add":
        config=read_config(a.config)
        if not valid_id(a.id):
            raise SystemExit("Invalid agent ID")
        if a.id==config["reference"] and a.role!="ups":
            raise SystemExit("Reference must be an UPS agent")
        if a.id in config["agents"]:
            raise SystemExit("Agent already registered")
        token=secrets.token_urlsafe(32)
        config["agents"][a.id]={"role":a.role,"token_hash":digest(token)}
        save(a.config,config)
        print("Agent:",a.id)
        print("Token (store securely):",token)
if __name__=="__main__":
    cli()
