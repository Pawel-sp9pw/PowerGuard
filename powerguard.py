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

from history import aggregate, csv_history, HOURS
from urllib.parse import urlsplit, parse_qs

from contextlib import closing
import ssl
import central
from telemetry import send_sample

import logging
import urllib.error
import hashlib
from pairing import pairing_script

import planner
from local_rehearsal import Rehearsal

import battery_monitor

VERSION = "0.1.0-alpha.9"
ASSETS = Path(__file__).resolve().parent / "webui"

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
    parser.add_argument("--central-config")
    parser.add_argument("--tls-cert")
    parser.add_argument("--tls-key")
    parser.add_argument("--forward-config")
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
    central_mode = bool(args.central_config)
    if central_mode and (not args.tls_cert or not args.tls_key or args.simulate or args.forward_config):
        parser.error("Central mode requires TLS certificate and key; no simulation/forwarding")
    if central_mode:
        central.read_config(args.central_config)
        central.init_db(db)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS samples (ts INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
    lock = threading.Lock()
    registry_lock = threading.Lock()
    rehearsal = Rehearsal(directory/"rehearsal.json")
    forwarding = {"ok":False,"error":"Brak konfiguracji serwera centralnego"}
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
                with closing(sqlite3.connect(db)) as con, con:
                    con.execute("INSERT OR REPLACE INTO samples VALUES (?,?)",(sample["timestamp"],json.dumps(sample)))
                    con.execute("DELETE FROM samples WHERE ts < ?",(sample["timestamp"]-30*86400,))
            except sqlite3.Error as exc:
                import logging
                logging.exception("History write failed")
            stop_event.wait(5)
    def forward():
        while not stop_event.is_set():
            if args.forward_config and Path(args.forward_config).is_file():
                with lock:
                    sample = dict(current)
                if sample.get("timestamp") and time.time()-sample["timestamp"]<=20 and source!="simulator":
                    target={}
                    try:
                        cfg=central.read_config(args.forward_config)
                        target={"server":cfg.get("server"),"id":cfg.get("id")}
                        sample["rehearsal"]=rehearsal.status()
                        reply=send_sample(args.forward_config,sample)
                        rehearsal.accept(reply.get("plan"))
                        state={"ok":True,"timestamp":int(time.time()),"rehearsal":rehearsal.status(),**target}
                    except urllib.error.HTTPError as exc:
                        state={"ok":False,"error":f"HTTP {exc.code}: "+{401:"Invalid client token or ID",400:"Invalid sample or clock difference",503:"Central database unavailable"}.get(exc.code,"Central rejected request"),**target}
                    except urllib.error.URLError as exc:
                        state={"ok":False,"error":str(exc.reason)[:250],**target}
                    except (OSError,ValueError,KeyError,TypeError) as exc:
                        state={"ok":False,"error":str(exc)[:250],**target}
                    with lock:
                        if not state["ok"] and forwarding.get("error")!=state["error"]:
                            logging.warning("Central telemetry: %s",state["error"])
                        forwarding.clear()
                        forwarding.update(state)
            else:
                with lock:
                    forwarding.clear()
                    forwarding.update(ok=False,error="Brak konfiguracji serwera centralnego")
            stop_event.wait(5)
    class Handler(BaseHTTPRequestHandler):
        def config(self):
            return central.effective_config(db,central.read_config(args.central_config))
        def do_POST(self):
            if central_mode and self.path in ("/api/v1/manage","/api/v1/policies","/api/v1/battery-tests","/api/v1/discharge"):
                # Browser same-origin JSON only, plus administrator authorization.
                if (not central.admin_ok(self.config(),self.headers.get("Authorization",""))
                    or self.headers.get("Origin")!="https://"+self.headers.get("Host","")
                    or self.headers.get("X-PowerGuard-Admin")!="1"
                    or self.headers.get_content_type()!="application/json"):
                    self.send_error(403)
                    return
                try:
                    length=int(self.headers.get("Content-Length","0"))
                    if not 0<length<=4096:
                        raise ValueError("Invalid request")
                    data=json.loads(self.rfile.read(length))
                    with registry_lock:
                        if self.path=="/api/v1/manage":
                            result=central.manage(db,central.read_config(args.central_config),data.get("action"),data.get("id"),data.get("role"))
                        elif self.path=="/api/v1/policies":
                            node=data.get("id")
                            if not central.valid_id(node) or node not in self.config()["agents"]:
                                raise ValueError("Unknown client")
                            planner.set_policy(db,node,data.get("delay"),data.get("reserve"),data.get("duration"),data.get("stage"))
                            result={"saved":True,"mode":"dry-run"}
                        elif self.path=="/api/v1/discharge":
                            if data.get("action")=="arm":
                                rid=battery_monitor.arm(db,self.config(),data.get("id"),data.get("target"),data.get("cutoff"))
                                result={"saved":True,"id":rid}
                            elif data.get("action")=="cancel" and type(data.get("run_id")) is int:
                                battery_monitor.cancel(db,data["run_id"])
                                result={"saved":True}
                            else:
                                raise ValueError("Invalid test action")
                        else:
                            planner.add_test(db,data.get("result"),data.get("note"))
                            result={"saved":True}
                    self.respond(json.dumps(result).encode(),"application/json")
                except (ValueError,TypeError,AttributeError,KeyError):
                    self.send_error(400,"Invalid client or action")
                except sqlite3.Error:
                    self.send_error(503)
                return
            if not central_mode or self.path!="/api/v1/telemetry":
                self.send_error(404)
                return
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=16384:
                    raise ValueError("Invalid length")
                payload=json.loads(self.rfile.read(length))
                node=payload.get("id")
                with registry_lock:
                    config=self.config()
                    if not central.valid_id(node) or not central.agent_ok(config,node,self.headers.get("Authorization","")):
                        self.send_error(401)
                        return
                    central.record(db,config,node,payload.get("sample"))
                    plan=planner.agent_plan(db,config,node)
            except (ValueError,TypeError,AttributeError,KeyError):
                self.send_error(400)
                return
            except sqlite3.Error:
                self.send_error(503)
                return
            self.respond(json.dumps({"accepted":True,"mode":"dry-run","plan":plan}).encode(),"application/json")

        def do_GET(self):
            url = urlsplit(self.path)
            path = url.path
            if path == "/healthz":
                self.respond(b'{"ok":true}',"application/json")
                return
            if central_mode and not central.admin_ok(self.config(),self.headers.get("Authorization","")):
                self.send_response(401)
                self.send_header("WWW-Authenticate",'Basic realm="PowerGuard"')
                self.end_headers()
                return
            if central_mode and path in ("/downloads/powerguard.crt","/downloads/connect-client.ps1","/downloads/pairing.json"):
                cert=Path(args.tls_cert).read_bytes()
                if path.endswith(".crt"):
                    self.respond(cert,"application/x-pem-file","powerguard.crt")
                    return
                node=parse_qs(url.query).get("id",[""])[0]
                if node not in self.config()["agents"]:
                    self.send_error(404)
                    return
                if path.endswith(".json"):
                    import base64
                    from pairing import pairing_script as validate_origin
                    host=self.headers.get("Host","")
                    try:
                        validate_origin("",host,node,cert)
                    except ValueError:
                        self.send_error(400)
                        return
                    body=json.dumps({"server":"https://"+host,"id":node,"certificate":base64.b64encode(cert).decode("ascii")}).encode()
                    self.respond(body,"application/json","pair-"+node+".json")
                    return
                try:
                    script=pairing_script((ASSETS/"connect-client.ps1").read_text(encoding="utf-8"),self.headers.get("Host",""),node,cert)
                except ValueError:
                    self.send_error(400)
                    return
                self.respond(script,"application/octet-stream","connect-"+node+".ps1")
                return
            if central_mode and path == "/api/v1/certificate":
                result={"sha256":hashlib.sha256(Path(args.tls_cert).read_bytes()).hexdigest()}
            elif central_mode and path == "/api/v1/policies":
                result=planner.snapshot(db,self.config())
            elif central_mode and path == "/api/v1/discharge":
                result=battery_monitor.dashboard(db,self.config())
            elif central_mode and path == "/api/v1/battery-tests":
                result={"tests":planner.tests(db)}
            elif path == "/api/v1/releases":
                try:
                    import urllib.request
                    import re
                    req=urllib.request.Request("https://api.github.com/repos/Pawel-sp9pw/PowerGuard/releases",headers={"User-Agent":"PowerGuard","Accept":"application/vnd.github+json"})
                    with urllib.request.urlopen(req,timeout=5) as response:
                        releases=json.load(response)
                    tags=[x["tag_name"] for x in releases if not x.get("draft") and re.fullmatch(r"v\d+\.\d+\.\d+(?:-alpha\.\d+)?",x.get("tag_name",""))]
                    result={"tag":tags[0] if tags else None}
                except (OSError,ValueError,KeyError,TypeError):
                    self.send_error(503,"GitHub unavailable")
                    return
            elif path == "/api/v1/devices":
                result = {"central":central_mode,"devices":central.devices(db,self.config()) if central_mode else []}
            elif path == "/api/v1/status":
                if central_mode:
                    result = central.reference_status(db,self.config())
                else:
                    with lock:
                        result = dict(current)
                if not central_mode and time.time() - result.get("timestamp", 0) > 20:
                    result = {"state":"unknown","source":source,"timestamp":0,"error":"No fresh UPS data"}
                if not central_mode and args.forward_config:
                    with lock:
                        result["forwarding"]=dict(forwarding)
                    if result["forwarding"].get("ok") and time.time()-result["forwarding"].get("timestamp",0)>20:
                        result["forwarding"]["ok"]=False
                        result["forwarding"]["error"]="Brak aktualnego potwierdzenia odbioru"
                result["version"] = VERSION
                result["central"] = central_mode
            elif path == "/api/v1/history":
                with closing(sqlite3.connect(db)) as con, con:
                    result = [json.loads(row[0]) for row in con.execute("SELECT payload FROM samples ORDER BY ts DESC LIMIT 720")]
            elif path in ("/api/v1/summary", "/api/v1/export.csv"):
                try:
                    hours = int(parse_qs(url.query).get("hours", ["24"])[0])
                    if hours not in HOURS:
                        raise ValueError("Invalid range")
                except ValueError:
                    self.send_error(400, "Invalid range")
                    return
                try:
                    if path.endswith(".csv"):
                        body = csv_history(db, hours, int(time.time()))
                        self.respond(body, "text/csv; charset=utf-8", "powerguard-history.csv")
                        return
                    result = aggregate(db, hours, int(time.time()))
                except sqlite3.Error:
                    self.send_error(503, "History unavailable")
                    return
            elif path in ("/", "/assets/dashboard.css", "/assets/dashboard.js"):
                filename, mime = {
                    "/": ("index.html", "text/html; charset=utf-8"),
                    "/assets/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
                    "/assets/dashboard.js": ("dashboard.js", "application/javascript; charset=utf-8"),
                }[path]
                try:
                    body = (ASSETS / filename).read_bytes()
                except OSError:
                    self.send_error(503, "Dashboard unavailable")
                    return
                self.respond(body, mime)
                return
            else:
                self.send_error(404)
                return
            body = json.dumps(result).encode()
            self.respond(body, "application/json")

        def respond(self, body, mime, filename=None):
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    with ThreadingHTTPServer((args.bind,args.port),Handler) as httpd:
        httpd.timeout = 0.5
        workers=[]
        if central_mode:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version=ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(args.tls_cert,args.tls_key)
            httpd.socket=context.wrap_socket(httpd.socket,server_side=True)
        else:
            workers.append(threading.Thread(target=poll,daemon=True))
            if args.forward_config:
                workers.append(threading.Thread(target=forward,daemon=True))
        for worker in workers:
            worker.start()
        try:
            while not stop_event.is_set():
                httpd.handle_request()
        finally:
            stop_event.set()
            for worker in workers:
                worker.join(timeout=5)

if __name__ == "__main__":
    main()
