"""Outbound authenticated TLS telemetry, shared by Windows and Linux agents."""
import json
import ssl
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def send_sample(config_path,sample):
    path=Path(config_path)
    cfg=json.loads(path.read_text(encoding="utf-8-sig"))
    url=urlsplit(cfg["server"])
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.path not in ("","/") or url.query or url.fragment:
        raise ValueError("Central server must be an HTTPS origin")
    ca=Path(cfg["ca_file"])
    if not ca.is_absolute():
        ca=path.parent/ca
    context=ssl.create_default_context(cafile=str(ca))
    body=json.dumps({"id":cfg["id"],"sample":sample}).encode()
    request=urllib.request.Request(cfg["server"].rstrip("/")+"/api/v1/telemetry",data=body,
        headers={"Authorization":"Bearer "+cfg["token"],"Content-Type":"application/json"},method="POST")
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
    with opener.open(request,timeout=5) as reply:
        return json.load(reply)
