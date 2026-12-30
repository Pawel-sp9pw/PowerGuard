from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from history import aggregate, csv_history, numeric

class HistoryTests(unittest.TestCase):
    def test_numeric(self):
        self.assertIsNone(numeric({"ups.temperature.reported":"00.0"},"ups.temperature"))
        self.assertEqual(numeric({"battery.voltage.reported":"27.5"},"battery.voltage"),27.5)
        self.assertEqual(numeric({"battery.runtime":"600"},"battery.runtime"),10)
        self.assertIsNone(numeric({"input.voltage":"NaN"},"input.voltage"))
    def test_history(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"history.db"
            with closing(sqlite3.connect(db)) as con, con:
                con.execute("CREATE TABLE samples (ts INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
                for ts,state,source,v in [(100,"online","usb",230),(105,"battery","usb",0),(110,"unknown","usb",999),(115,"online","simulator",300)]:
                    con.execute("INSERT INTO samples VALUES (?,?)",(ts,json.dumps({"state":state,"source":source,"values":{"input.voltage":v}})))
            data=aggregate(db,1,120)
            metric=data["metrics"]["input.voltage"]
            self.assertEqual((metric["count"],metric["min"],metric["max"],metric["avg"]),(2,0,230,115))
            self.assertEqual(len(data["events"]),3)
            self.assertEqual(data["metrics"]["battery.charge"]["count"],0)
            self.assertIn(b"battery.runtime.minutes",csv_history(db,1,120))
            with self.assertRaises(ValueError):
                aggregate(db,2,120)
