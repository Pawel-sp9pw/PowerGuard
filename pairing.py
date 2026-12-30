"""Render a pairing script without including credentials."""
import base64
import re
from urllib.parse import urlsplit

def pairing_script(template,host,node,cert):
    # No interpolation of executable text: only validated IDs and encoded data.
    from central import valid_id
    if not valid_id(node) or not re.fullmatch(r"[A-Za-z0-9.\-]+(?::[0-9]{1,5})?",host):
        raise ValueError("Invalid server name or client ID")
    origin="https://"+host
    url=urlsplit(origin)
    if not url.hostname or (url.port is not None and not 1<=url.port<=65535):
        raise ValueError("Invalid server port")
    def b64(b):
        return base64.b64encode(b).decode("ascii")
    return template.replace("__SERVER_B64__",b64(origin.encode())).replace("__ID_B64__",b64(node.encode())).replace("__CERT_B64__",b64(cert)).encode("utf-8-sig")
