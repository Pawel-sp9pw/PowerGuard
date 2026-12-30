import unittest
from unittest.mock import Mock
from providers.usb_megatec import parse_q1, read_usb, choose_device
from powerguard import classify

ONLINE = "(230.0 230.0 230.0 032 50.0 27.1 25.0 00000001\r"
BATTERY = "(000.0 230.0 230.0 032 50.0 25.2 25.0 11000001\r"
MEC = {"vendor_id":1,"product_id":0,"product_string":"MEC0003","path":b"fake"}

class UsbTests(unittest.TestCase):
    def test_online(self):
        v = parse_q1(ONLINE)
        self.assertEqual(classify(v), "online")
        self.assertEqual(v["input.voltage"], "230.0")
        self.assertNotIn("battery.charge", v)
    def test_battery(self):
        v = parse_q1(BATTERY)
        self.assertEqual(classify(v), "battery")
        self.assertIn("LB", v["ups.status"])
    def test_calibration(self):
        self.assertEqual(classify(parse_q1(ONLINE.replace("00000001","10000101"))), "unknown")
    def test_invalid(self):
        for value in ("UPS No Ack", "", ONLINE[:-4], ONLINE.replace("230.0","999.0"), ONLINE.replace("00000001","0000000X")):
            with self.assertRaises(ValueError):
                parse_q1(value)
    def test_mec_query(self):
        hid = Mock()
        hid.enumerate.return_value = [MEC]
        device = hid.device.return_value
        device.get_indexed_string.return_value = ONLINE
        self.assertEqual(read_usb(backend=hid)["usb.id"], "0001:0000")
        device.get_indexed_string.assert_called_once_with(3)
        device.write.assert_not_called()
        device.close.assert_called_once()
    def test_no_device_or_ambiguous(self):
        for items in ([], [MEC, MEC], [{"vendor_id":1,"product_id":0,"product_string":"Other","path":b"no"}]):
            with self.assertRaises(OSError):
                choose_device(items)
    def test_cypress(self):
        hid = Mock()
        hid.enumerate.return_value = [{"vendor_id":0x0665,"product_id":0x5161,"path":b"fake"}]
        device = hid.device.return_value
        device.write.return_value = 9
        raw = ONLINE.encode()
        device.read.side_effect = [[]] + [list(raw[i:i+8]) for i in range(0,len(raw),8)]
        self.assertEqual(read_usb(backend=hid)["usb.protocol"], "cypress")
        device.write.assert_called_once_with(b"\x00Q1\r\x00\x00\x00\x00\x00")
        device.close.assert_called_once()
