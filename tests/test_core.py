import os
import tempfile
import unittest

from fastapi.testclient import TestClient


class CoreJourney(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ["PAYPROOF_DATA_DIR"] = self.temp.name
        from backend import store
        store.init()
        from backend.app import app
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def role(self, role):
        response = self.client.post("/api/demo-login", json={"role": role})
        self.assertEqual(response.status_code, 200)

    def test_student_comparison_and_report(self):
        self.role("student")
        with open("demo_data/recipient-mismatch-message.txt", encoding="utf-8") as source:
            text = source.read()
        result = self.client.post("/api/verify", data={"institution": "northbridge", "text": text})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["outcome"], "Payment recipient mismatch")
        self.assertTrue(result.json()["notice"]["signature_valid"])
        evidence = next(f for f in result.json()["fields"] if f["key"] == "recipient")
        self.assertEqual(evidence["status"], "mismatch")
        self.assertEqual(self.client.get("/api/history/"+result.json()["id"]+"/report").status_code, 200)
        self.assertEqual(self.client.post("/api/history/"+result.json()["id"]+"/report-suspicion").status_code, 200)
        self.assertEqual(self.client.get("/api/radar").json()[0]["count"], 1)

    def test_matching_and_authorization(self):
        self.role("student")
        with open("demo_data/matching-message.txt", encoding="utf-8") as source:
            text = source.read()
        result = self.client.post("/api/verify", data={"institution": "northbridge", "text": text})
        self.assertEqual(result.json()["outcome"], "Matches registered notice")
        self.assertEqual(self.client.post("/api/notices/northbridge/WIN-26/2/revoke").status_code, 403)
        self.role("admin")
        self.assertEqual(self.client.post("/api/notices/northbridge/WIN-26/2/approve").status_code, 403)
        self.assertEqual(self.client.get("/api/history/"+result.json()["id"]).status_code, 404)


if __name__ == "__main__":
    unittest.main()
