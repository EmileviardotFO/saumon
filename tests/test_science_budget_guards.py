import pathlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import science_pdf_pilot as pilot

class PilotGuardTests(unittest.TestCase):
    def test_xml_is_not_pdf(self):
        xml={"doi":"10.1/x","format":"JATS XML","verified":True}
        pdf={"doi":"10.1/y","format":"PDF","verified":True}
        self.assertEqual(pilot.count_pdf_records([xml]),0)
        self.assertEqual(pilot.count_pdf_records([xml,pdf,pdf]),1)
        self.assertEqual(pilot.count_pdf_records([dict(pdf,verified=False)]),0)
    def test_refusal_policy(self):
        self.assertEqual(pilot.http_action(403),"stop_doi")
        self.assertEqual(pilot.http_action(429),"stop_pass")
        self.assertEqual(pilot.http_action(404),"continue")
    def test_exhausted_budget_stops_before_any_client(self):
        self.assertEqual(pilot.MAX_ATTEMPTS,0)
        with self.assertRaisesRegex(SystemExit,"budget exhausted"):
            pilot.live()

if __name__=="__main__":
    unittest.main()
