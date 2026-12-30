"""Supervised physical discharge measurement, not a UPS command driver."""
import json
import math
import sqlite3
import statistics
import time
from contextlib import closing

def init(con):
    con.execute("""CREATE TABLE IF NOT EXISTS discharge_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, node TEXT NOT NULL, created INTEGER NOT NULL,
        target INTEGER NOT NULL, cutoff REAL, start INTEGER, finish INTEGER,
        phase TEXT NOT NULL, reason TEXT, invalid INTEGER NOT NULL DEFAULT 0,
        baseline_v REAL, baseline_load REAL, last_seen INTEGER,
        last_report INTEGER, last_battery INTEGER, endpoint INTEGER)""")
    con.execute("""CREATE TABLE IF NOT EXISTS discharge_samples (
        run_id INTEGER NOT NULL, ts INTEGER NOT NULL, voltage REAL, load REAL,
        output REAL, input REAL, flags TEXT, state TEXT NOT NULL,
        PRIMARY KEY(run_id,ts))""")

def number(values,key):
    try:
        v=float(values.get(key))
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None

def readings(sample):
    v=sample.get("values") or {}
    return (number(v,"battery.voltage") if v.get("battery.voltage") is not None
            else number(v,"battery.voltage.reported"),number(v,"ups.load"),
            number(v,"output.voltage"),number(v,"input.voltage"),v.get("ups.status",""))

def arm(db,config,node,target,cutoff,now=None):
    now=int(time.time()) if now is None else now
    if config["agents"].get(node,{}).get("role")!="ups":
        raise ValueError("Select a registered UPS")
    if type(target) is not int or not 15<=target<=300:
        raise ValueError("Test duration: 15–300 seconds")
    if cutoff is not None and (type(cutoff) not in (int,float) or not math.isfinite(cutoff) or cutoff<=0):
        raise ValueError("Invalid user-defined voltage limit")
    with closing(sqlite3.connect(db)) as con,con:
        if con.execute("SELECT 1 FROM discharge_runs WHERE finish IS NULL").fetchone():
            raise ValueError("Another test is active; restore mains and finish it first")
        row=con.execute("SELECT ts,payload FROM agents WHERE id=?",(node,)).fetchone()
        if not row or not 0<=now-row[0]<=15:
            raise ValueError("No fresh UPS sample")
        s=json.loads(row[1])
        v,load,out,inp,flags=readings(s)
        if s.get("state")!="online" or s.get("source") not in ("usb","nut") or not 0<=now-s.get("reported_timestamp",0)<=15 or set(flags.split())&{"LB","CAL","FAULT","FSD","OFF"}:
            raise ValueError("UPS must be on healthy mains before testing")
        if v is None or v<=0 or load is None or not 1<=load<=100:
            raise ValueError("Missing voltage or usable nonzero load")
        if cutoff is not None and cutoff>=v:
            raise ValueError("Voltage limit must be below current voltage")
        cur=con.execute("""INSERT INTO discharge_runs(node,created,target,cutoff,phase,baseline_v,baseline_load,last_seen,last_report)
            VALUES(?,?,?,?,?,?,?,?,?)""",(node,now,target,cutoff,"armed",v,load,now,s["reported_timestamp"]))
        return cur.lastrowid

def expire(con,now):
    con.execute("""UPDATE discharge_runs SET phase='finished',finish=?,reason='no_transition',invalid=1
                   WHERE finish IS NULL AND phase='armed' AND created<?""",(now,now-120))
    con.execute("""UPDATE discharge_runs SET phase='restore',reason='telemetry_lost',invalid=1
                   WHERE finish IS NULL AND phase IN ('running','restore') AND last_seen<? AND invalid=0""",(now-20,))
    con.execute("""UPDATE discharge_runs SET phase='restore',reason='time_limit'
                   WHERE finish IS NULL AND phase='running' AND start+target<=?""",(now,))

def observe(con,node,sample,now):
    expire(con,now)
    row=con.execute("""SELECT id,phase,created,target,cutoff,start,last_report,last_battery,reason,invalid
                       FROM discharge_runs WHERE node=? AND finish IS NULL""",(node,)).fetchone()
    if not row:
        return
    rid,phase,created,target,cutoff,start,prev,last_battery,reason,invalid=row
    stamp=sample.get("reported_timestamp",0)
    if type(stamp) not in (int,float) or stamp<=prev or not -5<=now-stamp<=15:
        return
    v,load,out,inp,flags=readings(sample)
    flag=set(flags.split())
    state=sample.get("state")
    con.execute("UPDATE discharge_runs SET last_seen=?,last_report=? WHERE id=?",(now,stamp,rid))
    if phase=="armed":
        if state!="battery":
            return
        start=now
        phase="running"
        con.execute("UPDATE discharge_runs SET start=?,phase=? WHERE id=?",(start,phase,rid))
    if state=="online":
        con.execute("UPDATE discharge_runs SET finish=?,phase='finished',reason=COALESCE(reason,'manual_return') WHERE id=?",(now,rid))
        return
    if state!="battery" or flag&{"FAULT","FSD","OFF","CAL"} or v is None or v<=0 or load is None or not 1<=load<=100 or out is None or out<=0:
        con.execute("UPDATE discharge_runs SET phase='restore',reason='invalid_reading',invalid=1 WHERE id=?",(rid,))
        return
    con.execute("INSERT OR REPLACE INTO discharge_samples VALUES(?,?,?,?,?,?,?,?)",(rid,now,v,load,out,inp,flags,state))
    con.execute("UPDATE discharge_runs SET last_battery=? WHERE id=?",(now,rid))
    # Stop prompt does not switch power; the operator must restore mains.
    if "LB" in flag:
        new_reason="battery_low"
    elif cutoff is not None and v<=cutoff:
        new_reason="voltage_limit"
    elif now-start>=target:
        new_reason="time_limit"
    else:
        new_reason=None
    if new_reason and not invalid and (phase=="running" or (reason=="time_limit" and new_reason!="time_limit")):
        con.execute("UPDATE discharge_runs SET phase='restore',reason=?,endpoint=? WHERE id=?",(new_reason,now,rid))

def cancel(db,run_id,now=None):
    now=int(time.time()) if now is None else now
    with closing(sqlite3.connect(db)) as con,con:
        row=con.execute("SELECT phase FROM discharge_runs WHERE id=? AND finish IS NULL",(run_id,)).fetchone()
        if not row:
            raise ValueError("No active test")
        if row[0]=="armed":
            con.execute("UPDATE discharge_runs SET phase='finished',finish=?,reason='cancelled',invalid=1 WHERE id=?",(now,run_id))
        else:
            con.execute("UPDATE discharge_runs SET phase='restore',reason='cancelled',invalid=1 WHERE id=?",(run_id,))

def summarize(row,points):
    result=dict(row)
    result["points"]=points
    t0=row["start"]
    end=row["last_battery"]
    result["measured_seconds"]=max(0,end-t0) if t0 is not None and end is not None else None
    volt=[p["voltage"] for p in points if p["voltage"] is not None]
    loads=[p["load"] for p in points if p["load"] is not None]
    result["min_voltage"]=min(volt) if volt else None
    result["mean_load"]=statistics.mean(loads) if loads else None
    result["load_spread"]=max(loads)-min(loads) if loads else None
    result["voltage_sag"]=round(row["baseline_v"]-volt[0],3) if volt and row["baseline_v"] is not None else None
    result["endpoint_seconds"]=max(0,row["endpoint"]-t0) if row["endpoint"] is not None and t0 is not None else None
    return result

def comparable(a,b):
    if (a["node"]!=b["node"] or a["reason"]!=b["reason"] or a["cutoff"]!=b["cutoff"]
            or a["reason"] not in ("battery_low","voltage_limit")
            or a["invalid"] or b["invalid"] or a["finish"] is None or b["finish"] is None):
        return False
    if any(x["endpoint_seconds"] is None or x["endpoint_seconds"]<15 or x["mean_load"] is None
           or x["load_spread"] is None or x["load_spread"]>max(1,x["mean_load"]*.10)
           or len(x["points"])<4 for x in (a,b)):
        return False
    return abs(a["mean_load"]-b["mean_load"])<=max(1,min(a["mean_load"],b["mean_load"])*.10)

def dashboard(db,config,now=None):
    now=int(time.time()) if now is None else now
    with closing(sqlite3.connect(db)) as con,con:
        con.row_factory=sqlite3.Row
        expire(con,now)
        rows=con.execute("SELECT * FROM discharge_runs ORDER BY id DESC LIMIT 50").fetchall()
        runs=[]
        for row in rows:
            points=[dict(p) for p in con.execute("SELECT ts,voltage,load,output,input,flags,state FROM discharge_samples WHERE run_id=? ORDER BY ts",(row["id"],))]
            runs.append(summarize(row,points))
    for i,run in enumerate(runs):
        matches=[b for b in runs[i+1:] if comparable(run,b)]
        run["baseline_id"]=matches[-1]["id"] if matches else None
        run["baseline_seconds"]=matches[-1]["endpoint_seconds"] if matches else None
        run["relative_runtime_pct"]=round(100*run["endpoint_seconds"]/matches[-1]["endpoint_seconds"],1) if matches else None
        run["estimated_to_endpoint_seconds"]=round(statistics.median([run["endpoint_seconds"]]+[b["endpoint_seconds"] for b in matches[:4]])) if matches else None
    return {"runs":runs,"ups":[n for n,a in config["agents"].items() if a["role"]=="ups"],"now":now,
            "automatic_transfer":False}
