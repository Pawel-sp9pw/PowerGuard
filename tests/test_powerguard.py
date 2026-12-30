import unittest
from powerguard import classify
class TestStatus(unittest.TestCase):
    def test_online(self):
        self.assertEqual(classify({"ups.status":"OL CHRG"}),"online")
    def test_battery(self):
        self.assertEqual(classify({"ups.status":"OB LB"}),"battery")
    def test_unknown(self):
        for v in ("","OL OB","LB"):
            self.assertEqual(classify({"ups.status":v}),"unknown")
if __name__=="__main__":
    unittest.main()
