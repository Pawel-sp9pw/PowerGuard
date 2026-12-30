"""Read-only MegaTec Q1 USB provider using the OS HID interface.

The MEC/Fabula transport is a USB indexed-string query, not HID Power
Device Class. Only index 3 (status) is requested. Never sweep descriptors.
"""
import re
import time

KNOWN = {(0x0001, 0x0000): "mec", (0x0665, 0x5161): "cypress"}

def parse_q1(reply):
    if not isinstance(reply, str) or len(reply) > 128:
        raise ValueError("Invalid Q1 response")
    # Some descriptor devices replace the initial '(' with another
    # character. Only accept the exact numeric layout after that byte.
    pattern = r"[^0-9\s][ ]*([0-9]{3}\.[0-9]) ([0-9]{3}\.[0-9]) ([0-9]{3}\.[0-9]) ([0-9]{3}) ([0-9]{2}\.[0-9]) ([0-9]{1,3}\.[0-9]{1,2}) ([0-9]{1,3}\.[0-9]) ([01]{8})"
    match = re.fullmatch(pattern, reply.rstrip("\r\n\x00"))
    if not match:
        raise ValueError("Invalid or incomplete MegaTec Q1 status")
    inp, fault, out, load, freq, batt, temp, bits = match.groups()
    if float(inp) > 300 or float(out) > 300 or int(load) > 200 or float(freq) > 100:
        raise ValueError("Q1 readings outside expected range")
    flags = ["OB" if bits[0] == "1" else "OL"]
    if bits[1] == "1":
        flags.append("LB")
    if bits[3] == "1":
        flags.append("FAULT")
    if bits[5] == "1":
        flags.append("CAL")
    if bits[6] == "1":
        flags.append("FSD")
    return {"input.voltage": inp, "input.voltage.fault": fault,
            "output.voltage": out, "ups.load": load,
            "input.frequency": freq, "battery.voltage.reported": batt,
            "ups.temperature.reported": temp, "ups.status": " ".join(flags),
            "megatec.status_bits": bits, "megatec.raw": reply.rstrip("\r\n\x00")}

def get_hid():
    try:
        import hid
    except ImportError as exc:
        raise OSError("HID backend missing: install hidapi") from exc
    return hid

def inventory(backend=None):
    backend = backend or get_hid()
    return [{"vid": f"{d['vendor_id']:04x}", "pid": f"{d['product_id']:04x}",
             "manufacturer": d.get("manufacturer_string") or "",
             "product": d.get("product_string") or "",
             "protocol": KNOWN.get((d["vendor_id"], d["product_id"]), "unsupported")}
            for d in backend.enumerate()]

def choose_device(devices, usb_id=None):
    candidates = []
    for d in devices:
        key = (d["vendor_id"], d["product_id"])
        if key not in KNOWN:
            continue
        if usb_id is not None and key != usb_id:
            continue
        if usb_id is None and key == (1, 0):
            if (d.get("product_string") or "").upper() != "MEC0003" and (d.get("manufacturer_string") or "").upper() != "MEC":
                continue
        if d.get("usage_page") in (1, 7):
            # Do not open keyboard/mouse collections.
            continue
        candidates.append(d)
    if len(candidates) != 1:
        raise OSError("No supported UPS HID interface found" if not candidates else
                      "Multiple UPS HID interfaces; disconnect extra devices or select --usb-id")
    return candidates[0]

def cypress_q1(dev):
    # Drain queued input before the single read-only command.
    deadline = time.monotonic() + 1.5
    while dev.read(8, 100):
        if time.monotonic() >= deadline:
            raise OSError("UPS input did not become idle")
    if dev.write(b"\x00Q1\r\x00\x00\x00\x00\x00") != 9:
        raise OSError("Q1 write failed")
    data = bytearray()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and len(data) < 128:
        packet = bytes(dev.read(8, 200))
        data.extend(packet)
        if b"\r" in data:
            return bytes(data).split(b"\r", 1)[0].decode("ascii")
    raise OSError("Q1 USB response timed out")

def read_usb(usb_id=None, backend=None):
    backend = backend or get_hid()
    selected = choose_device(backend.enumerate(), usb_id)
    key = selected["vendor_id"], selected["product_id"]
    dev = backend.device()
    try:
        dev.open_path(selected["path"])
        reply = dev.get_indexed_string(3) if KNOWN[key] == "mec" else cypress_q1(dev)
        result = parse_q1(reply)
        result["usb.id"] = f"{key[0]:04x}:{key[1]:04x}"
        result["usb.protocol"] = KNOWN[key]
        return result
    finally:
        dev.close()

def parse_usb_id(value):
    if not re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{4}", value):
        raise ValueError("Expected VID:PID in hexadecimal")
    key = tuple(int(part, 16) for part in value.split(":"))
    if key not in KNOWN:
        raise ValueError("Unsupported USB VID:PID")
    return key
