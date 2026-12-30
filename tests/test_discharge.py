import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import central
import battery_monitor as bm

class DischargeTests(unittest.TestCase):
    def test_measurement_and_comparison(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"db"
            central.init_db(db)
            cfg={"reference":"ups","agents":{"ups":{"role":"ups"}}}
            def send(t,state,v=27.5,load=20,flags="OL"):
                central.record(db,cfg,"ups",{"source":"usb","state":state,"timestamp":t,
                    "values":{"battery.voltage.reported":str(v),"ups.load":str(load),"output.voltage":"230","input.voltage":"230" if state=="online" else "0","ups.status":flags}},t)
            for start,duration in ((100,40),(300,30)):
                send(start,"online")
                bm.arm(db,cfg,"ups",60,24.0,start)
                for t in range(start+5,start+5+duration+1,5):
                    send(t,"battery",24.0 if t==start+5+duration else 25.0,flags="OB")
                send(start+10+duration,"online")
            runs=bm.dashboard(db,cfg,400)["runs"]
            self.assertEqual(runs[0]["reason"],"voltage_limit")
            self.assertEqual(runs[0]["measured_seconds"],30)
            self.assertEqual(runs[0]["relative_runtime_pct"],75.0)
            self.assertEqual(runs[0]["estimated_to_endpoint_seconds"],35)
    def test_stale_and_time_limit(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"db"
            central.init_db(db)
            cfg={"reference":"ups","agents":{"ups":{"role":"ups"}}}
            def send(t,state):
                central.record(db,cfg,"ups",{"source":"usb","state":state,"timestamp":t,"values":{
                    "battery.voltage.reported":"26.5","ups.load":"20","output.voltage":"230","ups.status":"OL" if state=="online" else "OB"}},t)
            send(100,"online")
            bm.arm(db,cfg,"ups",15,None,100)
            send(105,"battery")
            send(110,"battery")
            result=bm.dashboard(db,cfg,120)["runs"][0]
            self.assertEqual(result["phase"],"restore")
            self.assertEqual(result["reason"],"time_limit")
            result=bm.dashboard(db,cfg,132)["runs"][0]
            self.assertEqual(result["reason"],"telemetry_lost")
            self.assertEqual(result["invalid"],1)
            send(135,"online")
            self.assertIsNotNone(bm.dashboard(db,cfg,135)["runs"][0]["finish"])
