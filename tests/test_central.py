import tempfile
import unittest
from pathlib import Path
import central

class CentralTests(unittest.TestCase):
    def test_auth_and_registry(self):
        cfg={"reference":"windows-ups","admin_hash":central.digest("example-only"),
             "agents":{"windows-ups":{"role":"ups","token_hash":central.digest("test-token")},
                       "pve":{"role":"client","token_hash":central.digest("other-test-token")}}}
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"db"
            central.init_db(db)
            self.assertTrue(central.agent_ok(cfg,"windows-ups","Bearer test-token"))
            self.assertFalse(central.agent_ok(cfg,"pve","Bearer test-token"))
            self.assertEqual(central.reference_status(db,cfg,100)["state"],"unknown")
            central.record(db,cfg,"windows-ups",{"source":"usb","state":"online","timestamp":100,"values":{"input.voltage":"230.0"}},100)
            central.record(db,cfg,"pve",{"source":"usb","state":"battery","timestamp":100},100)
            self.assertEqual(central.reference_status(db,cfg,101)["state"],"online")
            self.assertEqual(central.reference_status(db,cfg,121)["state"],"unknown")
            self.assertTrue(all(x["connected"] for x in central.devices(db,cfg,101)))
            with self.assertRaises(ValueError):
                central.record(db,cfg,"windows-ups",{"source":"simulator","state":"online","timestamp":100},100)
            with self.assertRaises(ValueError):
                central.record(db,cfg,"windows-ups",{"source":"usb","state":"online","timestamp":1},100)
