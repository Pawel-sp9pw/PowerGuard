"""History aggregation and CSV, using only existing recorded samples."""
from contextlib import closing
import csv
import io
import json
import math
import sqlite3

METRICS = ("input.voltage", "output.voltage", "ups.load", "battery.voltage",
           "input.frequency", "ups.temperature", "battery.charge", "battery.runtime")
HOURS = {1, 6, 24, 168, 720}

def numeric(values, key):
    values = values or {}
    raw = values.get(key)
    if raw is None and key in ("battery.voltage", "ups.temperature"):
        raw = values.get(key + ".reported")
    try:
        n = float(raw)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(n):
        return None
    if key == "ups.temperature" and n == 0 and values.get(key) is None:
        return None
    return n / 60 if key == "battery.runtime" else n

def samples(db, start, end):
    with closing(sqlite3.connect(db)) as con:
        for ts, payload in con.execute("SELECT ts,payload FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts", (start,end)):
            try:
                yield ts, json.loads(payload)
            except (ValueError, TypeError):
                continue

def aggregate(db, hours, end):
    if hours not in HOURS:
        raise ValueError("Invalid history range")
    start = end - hours * 3600
    bucket = max(5, math.ceil((end-start)/600/5)*5)
    accum = {k: {} for k in METRICS}
    totals = {k: [0,0.0,None,None] for k in METRICS}
    events = []
    previous = None
    truncated = False
    for ts, s in samples(db,start,end):
        state = s.get("state","unknown")
        source = s.get("source","unknown")
        if state not in ("online","battery","unknown"):
            state = "unknown"
        pair = (state,source)
        if previous is not None and pair != previous:
            events.append({"t":ts,"state":state,"source":source})
            if len(events)>200:
                events.pop(0)
                truncated=True
        previous = pair
        if source == "simulator" or state == "unknown":
            continue
        t = start + ((ts-start)//bucket)*bucket
        for k in METRICS:
            n = numeric(s.get("values"),k)
            if n is None:
                continue
            for a in (totals[k],accum[k].setdefault(t,[0,0.0,None,None])):
                a[0]+=1
                a[1]+=n
                a[2]=n if a[2] is None else min(a[2],n)
                a[3]=n if a[3] is None else max(a[3],n)
    result = {}
    for k,a in totals.items():
        result[k]={"count":a[0],"avg":a[1]/a[0] if a[0] else None,"min":a[2],"max":a[3],
                   "points":[{"t":t,"avg":b[1]/b[0],"min":b[2],"max":b[3]} for t,b in accum[k].items()]}
    return {"start":start,"end":end,"bucket":bucket,"metrics":result,"events":list(reversed(events)),"events_truncated":truncated}

def csv_history(db,hours,end):
    if hours not in HOURS:
        raise ValueError("Invalid history range")
    output=io.StringIO(newline="")
    writer=csv.writer(output)
    writer.writerow(["timestamp_utc","state","source",*METRICS[:-1],"battery.runtime.minutes"])
    from datetime import datetime, timezone
    for ts,s in samples(db,end-hours*3600,end):
        state=s.get("state")
        source=s.get("source")
        state=state if state in ("online","battery","unknown") else "unknown"
        source=source if source in ("usb","nut","simulator") else "unknown"
        writer.writerow([datetime.fromtimestamp(ts,timezone.utc).isoformat(),state,source,
                         *(numeric(s.get("values"),k) if state!="unknown" and source!="simulator" else None for k in METRICS)])
    return output.getvalue().encode("utf-8-sig")
