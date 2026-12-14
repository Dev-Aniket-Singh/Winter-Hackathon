import io
import unittest

from PIL import Image, ImageDraw, ImageFont

from backend.extraction import extract_file, extract_text


class ExtractionTests(unittest.TestCase):
    def test_selectable_pdf_text_is_extracted(self):
        text = b"BT /F1 16 Tf 35 230 Td (Reference: WIN-26) Tj 0 -35 Td (Amount: INR 2400) Tj 0 -35 Td (Recipient: winter@northbridge.demo) Tj ET"
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 300] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(text)).encode() + b" >>\nstream\n" + text + b"\nendstream",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for number, body in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(str(number).encode()+b" 0 obj\n"+body+b"\nendobj\n")
        start = len(pdf)
        pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
        for offset in offsets[1:]:
            pdf.extend(f"{offset:010d} 00000 n \n".encode())
        pdf.extend(b"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n"+str(start).encode()+b"\n%%EOF")
        result = extract_file(bytes(pdf))
        self.assertEqual(result["fields"]["reference"]["value"], "WIN-26")
        self.assertEqual(result["fields"]["recipient"]["value"], "winter@northbridge.demo")
        self.assertEqual(result["fields"]["reference"]["page"], 1)

    def test_conflicting_labelled_fields_warn(self):
        result = extract_text("Recipient: first@bank.demo\nRecipient: second@bank.demo")
        self.assertTrue(any("Conflicting recipient" in warning for warning in result["warnings"]))
        self.assertEqual(result["fields"]["recipient"]["confidence"], 0)

    def test_external_qr_link_is_not_followed(self):
        import qrcode
        payload = io.BytesIO()
        qrcode.make("https://example.com/pay").save(payload, format="PNG")
        result = extract_file(payload.getvalue(), "qr")
        self.assertFalse(result["fields"])
        self.assertTrue(any("External link" in warning for warning in result["warnings"]))

    def test_png_ocr_returns_fields_for_manual_review(self):
        image = Image.new("RGB", (1100, 330), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 32)
        for index, line in enumerate(("Reference: WIN-26", "Amount: INR 2400", "Recipient: winter@northbridge.demo")):
            draw.text((25, 25 + index * 90), line, fill="black", font=font)
        payload = io.BytesIO()
        image.save(payload, format="PNG")
        result = extract_file(payload.getvalue())
        self.assertEqual(result["source"], "image")
        self.assertEqual(result["fields"]["reference"]["value"], "WIN-26")
        self.assertEqual(result["fields"]["amount"]["value"], "2400")
        self.assertEqual(result["fields"]["recipient"]["value"], "winter@northbridge.demo")
        self.assertTrue(result["warnings"])


if __name__ == "__main__":
    unittest.main()
