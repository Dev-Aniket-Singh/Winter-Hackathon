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

    def test_tamper_and_qr(self):
        import io
        import qrcode
        from backend import store
        qr = io.BytesIO()
        qrcode.make("upi://pay?pa=winter%40northbrldge.demo&am=2400&cu=INR").save(qr, format="PNG")
        self.role("student")
        result = self.client.post("/api/verify", data={"institution":"northbridge","mode":"qr"},
                                  files={"file":("request.png",qr.getvalue(),"image/png")})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["outcome"], "Payment recipient mismatch")
        with store.database(True) as con:
            con.execute("UPDATE notices SET amount='9999.00' WHERE institution='northbridge' AND id='WIN-26' AND version=2")
        result = self.client.post("/api/verify", data={"institution":"northbridge","text":"Reference: WIN-26\nAmount: INR 2400\nRecipient: winter@northbridge.demo\nDue: 2026-12-31"})
        self.assertEqual(result.json()["outcome"], "Manual verification required")
        self.assertFalse(result.json()["notice"]["signature_valid"])

    def test_low_confidence_requires_review(self):
        from backend import extraction, store, verification
        with open("demo_data/matching-message.txt", encoding="utf-8") as source:
            evidence = extraction.extract_text(source.read())
        evidence["fields"]["recipient"]["confidence"] = 0.5
        with store.database() as con:
            result = verification.compare(con, "northbridge", evidence)
        self.assertEqual(result["outcome"], "Manual verification required")
        self.assertIn("Low-confidence", result["warnings"][-1])

    def test_login_attempt_limit(self):
        from backend import store
        with store.database(True) as con:
            con.execute("INSERT INTO users VALUES(?,?,?,?,0)",
                        ("student1", "student", "northbridge", store.password_hash("correct-password-123")))
        for _ in range(5):
            response = self.client.post("/api/login", json={"username":"student1", "password":"wrong-password"})
            self.assertEqual(response.status_code, 401)
        response = self.client.post("/api/login", json={"username":"student1", "password":"correct-password-123"})
        self.assertEqual(response.status_code, 429)


if __name__ == "__main__":
    unittest.main()
