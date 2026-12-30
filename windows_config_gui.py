"""Local Windows configuration GUI. Credentials never travel in command arguments."""
import base64
import ctypes
import hashlib
import json
import os
import re
import sys
import time
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
import webbrowser
from telemetry import send_sample

def service_directory():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\S-1-5-19") as k:
        profile=winreg.QueryValueEx(k,"ProfileImagePath")[0]
    return Path(os.path.expandvars(profile))/"AppData"/"Local"/"PowerGuard"/"service"

def launch():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        exe=sys.executable
        params="--configure" if getattr(sys,"frozen",False) else '"'+str(Path(__file__).with_name("windows_entry.py"))+'" --configure'
        result=ctypes.windll.shell32.ShellExecuteW(None,"runas",exe,params,None,1)
        if result<=32:
            messagebox.showerror("PowerGuard","Nie uzyskano uprawnień administratora.")
        return
    root=tk.Tk()
    root.title("PowerGuard — konfiguracja klienta")
    root.geometry("660x420")
    frame=ttk.Frame(root,padding=20)
    frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Połączenie z serwerem centralnym",font=("Segoe UI",15,"bold")).pack(anchor="w")
    ttk.Label(frame,text="Pobierz plik parowania JSON z zakładki Klienci. Token wpisz osobno.").pack(anchor="w",pady=8)
    bundle={}
    selected=tk.StringVar(value="Nie wybrano pliku")
    fingerprint=tk.StringVar()
    token=tk.StringVar()
    status=tk.StringVar(value="")
    def choose():
        filename=filedialog.askopenfilename(filetypes=[("PowerGuard JSON","*.json")])
        if not filename:
            return
        try:
            if Path(filename).stat().st_size>32768:
                raise ValueError("Plik zbyt duży")
            obj=json.loads(Path(filename).read_text(encoding="utf-8-sig"))
            url=urlsplit(obj["server"])
            if url.scheme!="https" or not url.hostname or url.username or url.password or url.path not in ("","/") or url.query or url.fragment:
                raise ValueError("Niepoprawny adres HTTPS")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",obj["id"]):
                raise ValueError("Niepoprawny identyfikator")
            cert=base64.b64decode(obj["certificate"],validate=True)
            if not cert.startswith(b"-----BEGIN CERTIFICATE-----"):
                raise ValueError("Niepoprawny certyfikat")
            bundle.clear()
            bundle.update(server=obj["server"].rstrip("/"),id=obj["id"],cert=cert)
            selected.set(bundle["id"]+" @ "+bundle["server"])
            fingerprint.set("")
            status.set("Odcisk SHA-256 pliku certyfikatu:\n"+hashlib.sha256(cert).hexdigest())
        except (OSError,ValueError,TypeError,KeyError) as exc:
            bundle.clear()
            selected.set("Niepoprawny plik")
            messagebox.showerror("PowerGuard",str(exc))
    ttk.Button(frame,text="Wybierz plik parowania…",command=choose).pack(anchor="w")
    ttk.Label(frame,textvariable=selected).pack(anchor="w",pady=8)
    ttk.Label(frame,text="SHA-256 z zaufanej konsoli serwera:").pack(anchor="w")
    ttk.Entry(frame,textvariable=fingerprint,width=72).pack(fill="x")
    ttk.Label(frame,text="Token klienta:").pack(anchor="w",pady=(10,0))
    ttk.Entry(frame,textvariable=token,show="•").pack(fill="x")
    ttk.Label(frame,textvariable=status,wraplength=610).pack(anchor="w",pady=10)
    def finish(ok,msg):
        button.config(state="normal")
        status.set(msg)
        if ok:
            token.set("")
            messagebox.showinfo("PowerGuard",msg)
    def work(data,secret):
        import tempfile
        tmp=None
        try:
            directory=service_directory()
            if not directory.is_dir():
                raise OSError("Uruchom najpierw usługę PowerGuard.")
            with urlopen("http://127.0.0.1:8080/api/v1/status",timeout=4) as response:
                sample=json.load(response)
            if sample.get("source")!="usb" or not sample.get("timestamp"):
                raise ValueError("Brak bieżącego odczytu USB w lokalnej usłudze.")
            certname="central-"+hashlib.sha256(data["cert"]).hexdigest()+".pem"
            certpath=directory/certname
            certpath.write_bytes(data["cert"])
            cfg={"server":data["server"],"id":data["id"],"token":secret,"ca_file":certname}
            fd,name=tempfile.mkstemp(dir=directory,suffix=".json")
            tmp=Path(name)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(cfg,f)
            reply=send_sample(tmp,sample)
            if reply.get("accepted") is not True:
                raise OSError("Centrala nie potwierdziła pomiaru.")
            os.replace(tmp,directory/"central-agent.json")
            tmp=None
            root.after(0,finish,True,"Centrala przyjęła pomiar. Konfiguracja zapisana.")
        except Exception as exc:
            root.after(0,finish,False,"Nie zapisano konfiguracji: "+str(exc)[:200])
        finally:
            if tmp and tmp.exists():
                tmp.unlink()
    def apply():
        if not bundle or not token.get().strip():
            status.set("Wybierz plik i podaj token.")
            return
        if fingerprint.get().strip().lower()!=hashlib.sha256(bundle["cert"]).hexdigest():
            status.set("Odcisk certyfikatu nie zgadza się. Nie wysłano tokenu.")
            return
        button.config(state="disabled")
        status.set("Sprawdzanie połączenia…")
        threading.Thread(target=work,args=(dict(bundle),token.get().strip()),daemon=True).start()
    button=ttk.Button(frame,text="Sprawdź połączenie i zapisz",command=apply)
    button.pack(anchor="w")
    root.mainloop()

def home():
    root=tk.Tk()
    root.title("PowerGuard")
    root.geometry("440x200")
    f=ttk.Frame(root,padding=20)
    f.pack(fill="both",expand=True)
    ttk.Label(f,text="PowerGuard",font=("Segoe UI",18,"bold")).pack(anchor="w",pady=(0,12))
    ttk.Button(f,text="Otwórz lokalny panel WWW",command=lambda:webbrowser.open("http://127.0.0.1:8080")).pack(fill="x",pady=4)
    ttk.Button(f,text="Konfiguruj połączenie z centralą",command=lambda:(root.destroy(),launch())).pack(fill="x",pady=4)
    root.mainloop()
