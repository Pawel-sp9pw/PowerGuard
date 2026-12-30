"""PowerGuard alpha: read-only monitoring, no shutdown commands."""
import argparse
import datetime
import html
import json
import os
import socket
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from providers.usb_megatec import inventory, read_usb, parse_usb_id

VERSION = "0.1.0-alpha.4"

def read_nut(host, port, name):
    if not name or not all(c.isalnum() or c in "_-" for c in name):
        raise ValueError("Invalid UPS name")
    with socket.create_connection((host, port), timeout=3) as sock:
        sock.sendall(f"LIST VAR {name}\n".encode())
        import shlex
        with sock.makefile("r", encoding="utf-8") as stream:
            if stream.readline().strip() != f"BEGIN LIST VAR {name}":
                raise ValueError("NUT unavailable")
            values = {}
            for line in stream:
                if line.strip() == f"END LIST VAR {name}":
                    return values
                parts = shlex.split(line)
                if len(parts) != 4 or parts[:2] != ["VAR", name]:
                    raise ValueError("Invalid NUT response")
                values[parts[2]] = parts[3]
            raise ValueError("Incomplete NUT response")

def classify(values):
    flags = set(values.get("ups.status", "").split())
    if flags.intersection({"CAL", "FSD", "FAULT", "OFF"}):
        return "unknown"
    if "OB" in flags and "OL" not in flags:
        return "battery"
    if "OL" in flags and "OB" not in flags:
        return "online"
    return "unknown"

def main(argv=None, stop_event=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--data")
    parser.add_argument("--source", choices=("nut","usb"), default="usb" if os.name == "nt" else "nut")
    parser.add_argument("--usb-id", type=parse_usb_id)
    parser.add_argument("--list-usb", action="store_true")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--nut-host", default="127.0.0.1")
    parser.add_argument("--nut-port", type=int, default=3493)
    parser.add_argument("--ups", default="lupus")
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args(argv)
    if args.list_usb:
        print(json.dumps(inventory(), ensure_ascii=True))
        return
    if not args.data:
        parser.error("--data is required unless --list-usb is used")
    source = "simulator" if args.simulate else args.source
    directory = Path(args.data)
    directory.mkdir(parents=True, exist_ok=True)
    db = directory / "history.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS samples (ts INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
    lock = threading.Lock()
    current = {"state":"unknown","source":source,"timestamp":0}
    stop_event = stop_event or threading.Event()
    def poll():
        while not stop_event.is_set():
            try:
                values = ({"ups.status":"OL"} if args.simulate else
                          read_usb(args.usb_id) if args.source == "usb" else
                          read_nut(args.nut_host,args.nut_port,args.ups))
                sample = {"state":classify(values),"values":values}
            except (OSError, ValueError, RuntimeError) as exc:
                sample = {"state":"unknown","error":str(exc)}
            sample.update(timestamp=int(time.time()),source=source)
            with lock:
                current.clear()
                current.update(sample)
            try:
                with sqlite3.connect(db) as con:
                    con.execute("INSERT OR REPLACE INTO samples VALUES (?,?)",(sample["timestamp"],json.dumps(sample)))
                    con.execute("DELETE FROM samples WHERE ts < ?",(sample["timestamp"]-30*86400,))
            except sqlite3.Error as exc:
                import logging
                logging.exception("History write failed")
            stop_event.wait(5)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/v1/status":
                with lock:
                    result = dict(current)
                if time.time() - result.get("timestamp", 0) > 20:
                    result = {"state":"unknown","source":source,"timestamp":0,"error":"No fresh UPS data"}
            elif self.path == "/api/v1/history":
                with sqlite3.connect(db) as con:
                    result = [json.loads(row[0]) for row in con.execute("SELECT payload FROM samples ORDER BY ts DESC LIMIT 720")]
            elif self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type","text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"""<!doctype html><meta charset=utf-8><title>PowerGuard</title><h1>PowerGuard alpha</h1><p>Read-only monitoring. USB is the default on Windows. Stop UPSilon before connecting.</p><pre id=s>Loading</pre><script>async function refresh(){try{let r=await fetch('/api/v1/status');document.getElementById('s').textContent=JSON.stringify(await r.json(),null,2)}catch(e){document.getElementById('s').textContent='Unavailable'}}refresh();setInterval(refresh,5000)</script>""")
                return
            else:
                self.send_error(404)
                return
            body = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    with ThreadingHTTPServer((args.bind,args.port),Handler) as httpd:
        httpd.timeout = 0.5
        worker = threading.Thread(target=poll,daemon=True)
        worker.start()
        try:
            while not stop_event.is_set():
                httpd.handle_request()
        finally:
            stop_event.set()
            worker.join(timeout=5)

if __name__ == "__main__":
    main()
