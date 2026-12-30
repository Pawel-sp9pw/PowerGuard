"""Persisted shutdown rehearsal. Never issues a real power command."""
import sqlite3
import time
from contextlib import closing

def init(con):
    con.execute("CREATE TABLE IF NOT EXISTS policies (id TEXT PRIMARY KEY, delay INTEGER NOT NULL, reserve INTEGER NOT NULL, duration INTEGER NOT NULL, stage INTEGER NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS incident (singleton INTEGER PRIMARY KEY CHECK(singleton=1), started INTEGER NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS rehearsals (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, result TEXT NOT NULL, note TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS agent_rehearsal (id TEXT PRIMARY KEY, ts INTEGER NOT NULL, incident INTEGER NOT NULL, phase TEXT NOT NULL)")

def observe(con,state,now):
    if state=="battery":
        con.execute("INSERT OR IGNORE INTO incident VALUES (1,?)",(now,))
    elif state=="online":
        con.execute("DELETE FROM incident WHERE singleton=1")

def set_policy(db,node,delay,reserve,duration,stage):
    if any(type(x) is not int for x in (delay,reserve,duration,stage)):
        raise ValueError("Integer seconds required")
    if not (0<=delay<=86400 and 0<=reserve<=86400 and 0<=duration<=86400 and 1<=stage<=100):
        raise ValueError("Invalid policy")
    if reserve and delay+duration>reserve:
        raise ValueError("Shutdown would exceed configured reserve")
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("INSERT OR REPLACE INTO policies VALUES (?,?,?,?,?)",(node,delay,reserve,duration,stage))

def snapshot(db,config,now=None):
    now=int(time.time()) if now is None else now
    with closing(sqlite3.connect(db)) as con:
        incident=con.execute("SELECT started FROM incident WHERE singleton=1").fetchone()
        policies={r[0]:r[1:] for r in con.execute("SELECT id,delay,reserve,duration,stage FROM policies")}
        reports={r[0]:r[1:] for r in con.execute("SELECT id,ts,incident,phase FROM agent_rehearsal")}
    started=incident[0] if incident else None
    elapsed=max(0,now-started) if started is not None else 0
    rows=[]
    for node in config["agents"]:
        delay,reserve,duration,stage=policies.get(node,(0,0,0,1))
        configured=node in policies
        phase="unconfigured" if not configured else "idle" if started is None else "due" if elapsed>=delay else "waiting"
        ack=reports.get(node)
        rows.append({"id":node,"configured":configured,"delay":delay,"reserve":reserve,"duration":duration,"stage":stage,"phase":phase,
                     "remaining":max(0,delay-elapsed) if started is not None and configured else None,
                     "agent_phase":ack[2] if ack and 0<=now-ack[0]<=20 and ack[1]==(started or 0) else None})
    rows.sort(key=lambda r:(r["stage"],r["delay"],r["id"]))
    warnings=[]
    for r in rows:
        if r["configured"] and not r["reserve"]:
            warnings.append(r["id"]+": reserve not specified")
        for prior in rows:
            if r["configured"] and prior["configured"] and prior["stage"]<r["stage"] and prior["delay"]+prior["duration"]>r["delay"]:
                warnings.append(r["id"]+": stage overlap with "+prior["id"])
    return {"mode":"dry-run","incident":started,"elapsed":elapsed,"clients":rows,"warnings":warnings}

def agent_plan(db,config,node,now=None):
    plan=snapshot(db,config,now)
    row=next((x for x in plan["clients"] if x["id"]==node),None)
    return {"mode":"dry-run","incident":plan["incident"],"configured":bool(row and row["configured"]),
            "remaining":row["remaining"] if row else None}

def report(con,node,sample,now):
    value=sample.get("rehearsal")
    if not isinstance(value,dict):
        return
    incident=value.get("incident")
    phase=value.get("phase")
    if type(incident) is int and incident>=0 and phase in ("idle","waiting","due","unconfigured"):
        con.execute("INSERT OR REPLACE INTO agent_rehearsal VALUES (?,?,?,?)",(node,now,incident,phase))

def add_test(db,result,note,now=None):
    if result not in ("pass","fail","aborted","observation") or not isinstance(note,str) or not 1<=len(note.strip())<=500:
        raise ValueError("Invalid test record")
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("INSERT INTO rehearsals(ts,result,note) VALUES (?,?,?)",(int(time.time()) if now is None else now,result,note.strip()))

def tests(db):
    with closing(sqlite3.connect(db)) as con:
        return [{"ts":t,"result":r,"note":n} for t,r,n in con.execute("SELECT ts,result,note FROM rehearsals ORDER BY id DESC LIMIT 100")]
