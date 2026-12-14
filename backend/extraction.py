"""Bounded, read-only payment evidence extraction. Every box is normalized x, y, width, height."""
import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from PIL import Image, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 8_000_000
MAX_PAGES = 3
MAX_TEXT = 20_000
MAX_LINES = 700
_pdf_lock = threading.Lock()
_file_slots = threading.BoundedSemaphore(2)
_identifier = r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}@[A-Za-z0-9][A-Za-z0-9.-]{0,80}"
_number = r"(?:\d[\d,]*(?:\.\d+)?)"
_currency = r"(?:INR|USD|EUR|GBP|Rs\.?|₹|\$|€|£)"
_separator = r"[ \t]*(?:[:=#–-][ \t]*)?"


def _rx(body):
    return re.compile(body, re.IGNORECASE)


_patterns = {
    "reference": _rx(r"\b(?:notice(?:\s+(?:ref(?:erence)?|id|number|no\.?))?|ref(?:erence)?(?:\s+(?:id|no\.?))?)" + _separator + r"(?P<v>[A-Z0-9][\w./-]{0,69})\b"),
    "version": _rx(r"\b(?:version|ver\.?)" + _separator + r"v?(?P<v>\d+)\b"),
    "deadline": _rx(r"\b(?:due(?:\s+(?:date|by|on))?|deadline|pay\s+by)" + _separator + r"(?P<v>\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"),
    "recipient": _rx(r"\b(?:recipient|payee|upi(?:\s*(?:id|address))?|pay\s+to|send\s+to|transfer\s+to)" + _separator + r"(?P<v>" + _identifier + r")(?![\w@.-])"),
    "amount": _rx(r"(?:\b(?:amount|total|payable)" + _separator + r"(?:" + _currency + r"\s*)?|(?<!\w)" + _currency + r"[ \t]*)(?P<v>" + _number + r")(?![\d.,]\d)"),
    "currency": _rx(r"(?:(?<!\w)(?P<v>" + _currency + r")(?=[ \t]*\d)|\bcurrency" + _separator + r"(?P<explicit>[A-Z]{3})\b|\b\d[.,\d]*\s+(?P<suffix>INR|USD|EUR|GBP)\b)"),
    "category": _rx(r"^\s*(?:fee\s+(?:type|category)|category)\s*[:=-]\s*(?P<v>[^;\n]{1,80})"),
    "institution": _rx(r"^\s*(?:institution(?:\s+name)?|college|university)\s*[:=-]\s*(?P<v>[^;\n]{1,100})"),
    "contact": _rx(r"\b(?:contact|email)\s*[:=-]\s*(?P<v>" + _identifier + r")"),
    "instructions": _rx(r"^\s*(?:payment\s+)?instructions?\s*[:=-]\s*(?P<v>[^;\n]{1,160})"),
    "account": _rx(r"\b(?:account(?:\s+(?:number|no\.?))?|a/c)\s*[:=-]?\s*(?P<v>\d(?:[ -]?\d){7,19})\b"),
    "ifsc": _rx(r"\bIFSC" + _separator + r"(?P<v>[A-Z]{4}0[A-Z0-9]{6})\b"),
}


def _new(source):
    return {"fields": {}, "warnings": [], "source": source}


def _warn(result, message):
    if message not in result["warnings"]:
        result["warnings"].append(message)


def _put(result, key, value, snippet, page, confidence, box=None, span=None):
    value = value.strip()[:180]
    if not value:
        return
    if key == "currency":
        value = {"RS": "INR", "RS.": "INR", "₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}.get(value.upper(), value.upper())
        if "$" in snippet:
            _warn(result, "A dollar sign alone leaves the currency ambiguous. Confirm the currency code.")
    if key == "account":
        value = "ending " + re.sub(r"\D", "", value)[-4:]
        snippet = "Account " + value
        _warn(result, "A bank account appears in this request. Verify the full account with the institution.")
    if key == "instructions":
        # Free-form instructions may contain private details. Keep the literal evidence local and short.
        value = re.sub(r"\b(?:\d[ -]?){6,}\b", "[redacted]", value)
        snippet = value
        if re.search(r"\b(?:pin|otp|password|passcode)\b", value, re.I):
            value = snippet = "[Sensitive instructions omitted]"
            _warn(result, "Sensitive instructions were omitted. Contact the institution.")
    evidence = {"value": value, "snippet": snippet.strip()[:200], "page": page, "confidence": round(confidence, 3)}
    if box:
        evidence["box"] = [round(max(0, min(1, float(n))), 5) for n in box]
    if span:
        evidence["span"] = list(span)
    prev = result["fields"].get(key)
    if prev and prev["value"] != value:
        _warn(result, f"Conflicting {key} values appear in the submitted evidence. Manual review required.")
        prev["confidence"] = 0.0
    elif prev is None or (0 < prev["confidence"] < confidence):
        result["fields"][key] = evidence


def _parse_line(result, line, page, confidence, box=None, offset=None):
    for key, pattern in _patterns.items():
        for match in pattern.finditer(line):
            value = next(v for v in match.groupdict().values() if v is not None)
            # A title such as "Notice issued today" does not establish a notice ID.
            if key == "reference" and not re.search(r"\d|[-_/]", value) and not re.search(r"[:=#]|\bID\b", match[0], re.I):
                continue
            span = None if offset is None else (offset + match.start(), offset + match.end())
            _put(result, key, value, match[0], page, confidence, box, span)


def _parse_uri(result, payload, box=None, page=1):
    if len(payload) > 4096:
        _warn(result, "The QR payload exceeds the supported size.")
        return
    try:
        uri = urlsplit(payload.strip())
        if uri.scheme.lower() != "upi" or uri.netloc.lower() != "pay" or uri.path not in ("", "/") or uri.fragment:
            _warn(result, "External link or unsupported QR format. No destination was opened.")
            return
        params = parse_qsl(uri.query, keep_blank_values=True, errors="strict", max_num_fields=32)
    except (ValueError, UnicodeError):
        _warn(result, "Malformed QR payment data. Manual review required.")
        return
    mapping = {"pa": "recipient", "pn": "payee_name", "am": "amount", "cu": "currency", "tr": "reference"}
    seen = set()
    for name, value in params:
        if name in seen:
            _warn(result, "Duplicate QR parameters make the request ambiguous.")
        seen.add(name)
        if name == "tn":
            for part in value.split(";"):
                _parse_line(result, part, page, 1.0, box)
            continue
        if name not in mapping:
            continue
        if not value or len(value) > 150 or any(ord(c) < 32 for c in value):
            _warn(result, "A QR payment field is empty or malformed.")
            continue
        if name == "pa" and not re.fullmatch(_identifier, value, re.ASCII):
            _warn(result, "The QR recipient has an unsupported format.")
        _put(result, mapping[name], value, f"{name}={value}", page, 1, box)
    if not result["fields"].get("recipient"):
        _warn(result, "The QR lacks a payment recipient.")


def extract_text(text):
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError("Paste up to 20,000 characters.")
    result = _new("pasted text")
    offset = 0
    for line in text.splitlines(keepends=True):
        if line.strip().lower().startswith("upi://"):
            _parse_uri(result, line)
        else:
            _parse_line(result, line.rstrip("\r\n"), 1, 1.0, offset=offset)
        offset += len(line)
    if not result["fields"]:
        _warn(result, "No comparable payment fields were found.")
    return result


def _qr(image, result, page):
    import cv2
    import numpy as np
    sample = image.copy()
    sample.thumbnail((1800, 1800))
    width, height = sample.size
    array = np.asarray(sample.convert("L"))
    try:
        ok, payloads, locations, _ = cv2.QRCodeDetector().detectAndDecodeMulti(array)
    except cv2.error:
        ok = False
    if not ok:
        return False
    if len(payloads) > 1:
        _warn(result, "Multiple QR codes are present. Confirm which one belongs to this request.")
    for payload, points in zip(payloads, locations):
        if not payload:
            _warn(result, "A QR code was detected but could not be read.")
            continue
        x, y = points.min(axis=0)
        right, bottom = points.max(axis=0)
        _parse_uri(result, payload, [x/width, y/height, (right-x)/width, (bottom-y)/height], page)
    return True


def _png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _windows_lines(image):
    script = Path(__file__).with_name("windows_ocr.ps1")
    # Pass image bytes over stdin; preserve the machine's PowerShell execution policy.
    proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                          input=base64.b64encode(_png(image)), capture_output=True, timeout=18)
    if proc.returncode:
        raise RuntimeError("Windows OCR unavailable")
    for line in json.loads(proc.stdout.decode("utf-8-sig")):
        yield line["text"], 0.75, line["box"]


def _tesseract_lines(image):
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
                          input=_png(image), capture_output=True, timeout=18)
    if proc.returncode:
        raise RuntimeError("Tesseract unavailable")
    groups = {}
    for row in csv.DictReader(io.StringIO(proc.stdout.decode("utf-8")), delimiter="\t"):
        if row["level"] != "5" or not row["text"].strip():
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        groups.setdefault(key, []).append(row)
    for words in groups.values():
        x = min(int(w["left"]) for w in words)
        y = min(int(w["top"]) for w in words)
        right = max(int(w["left"])+int(w["width"]) for w in words)
        bottom = max(int(w["top"])+int(w["height"]) for w in words)
        yield (" ".join(w["text"] for w in words), min(float(w["conf"]) for w in words)/100,
               [x/image.width, y/image.height, (right-x)/image.width, (bottom-y)/image.height])


def _textract_lines(image):
    import boto3
    from botocore.config import Config
    body = _png(image)
    if len(body) > MAX_BYTES:
        raise ValueError("Rendered page exceeds the OCR upload limit.")
    client = boto3.client("textract", config=Config(connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 1}))
    response = client.detect_document_text(Document={"Bytes": body})
    for block in response["Blocks"]:
        if block["BlockType"] == "LINE":
            rect = block["Geometry"]["BoundingBox"]
            yield block["Text"], block["Confidence"]/100, [rect[n] for n in ("Left", "Top", "Width", "Height")]


def _read_page(image, page, result, qr_only):
    found = _qr(image, result, page)
    if qr_only:
        if not found:
            _warn(result, "No readable QR code was found on this page.")
        return
    provider = os.getenv("PAYPROOF_OCR_PROVIDER", "local").lower()
    if provider == "textract":
        reader = _textract_lines
    elif provider == "local" and shutil.which("tesseract"):
        reader = _tesseract_lines
    elif provider == "local" and os.name == "nt":
        reader = _windows_lines
    else:
        _warn(result, "OCR is unavailable. Paste the request text for comparison.")
        return
    try:
        count = 0
        for line_count, (line, confidence, box) in enumerate(reader(image), start=1):
            count += len(line)
            if count > MAX_TEXT or line_count > MAX_LINES:
                _warn(result, "Page text exceeded the reading limit. Manual review required.")
                break
            _parse_line(result, line, page, confidence, box)
        if reader is _windows_lines:
            _warn(result, "Windows OCR provides no confidence score. Confirm the extracted fields manually.")
    except Exception:
        # Provider error output may contain identifiers or local paths.
        _warn(result, "OCR could not complete. Paste the request text or ask the institution to verify it.")


def _read_pdf(data, result, qr_only):
    import pypdfium2 as pdfium
    # PDFium requires serialized API calls. Release its native resources before invoking OCR.
    with _pdf_lock:
        try:
            with pdfium.PdfDocument(data) as doc:
                if not 1 <= len(doc) <= MAX_PAGES:
                    raise ValueError("Upload a PDF with one to three pages.")
                pages = []
                for index in range(len(doc)):
                    page = doc[index]
                    try:
                        width, height = page.get_size()
                        if min(width, height) < 1 or max(width, height) > 4500:
                            raise ValueError("Unsupported PDF page dimensions.")
                        scale = min(2, 1800/max(width, height))
                        text_page = page.get_textpage()
                        try:
                            embedded_text = text_page.get_text_range()[:MAX_TEXT]
                        finally:
                            text_page.close()
                        bitmap = page.render(scale=scale)
                        try:
                            pages.append((bitmap.to_pil().convert("RGB"), embedded_text))
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
        except pdfium.PdfiumError as exc:
            raise ValueError("The PDF is unreadable or password protected.") from exc
    for index, (image, embedded_text) in enumerate(pages, start=1):
        if embedded_text.strip() and not qr_only:
            for line in embedded_text.splitlines()[:MAX_LINES]:
                _parse_line(result, line, index, 1.0)
            _qr(image, result, index)
        else:
            _read_page(image, index, result, qr_only)


def extract_file(data: bytes, mode: str = "document"):
    if mode not in ("document", "qr"):
        raise ValueError("Select document or QR mode.")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Upload a nonempty file of at most 5 MiB.")
    if not _file_slots.acquire(blocking=False):
        raise ValueError("Document extraction is busy. Try again shortly.")
    try:
        if data.startswith(b"%PDF-"):
            result = _new("PDF QR" if mode == "qr" else "PDF rendered pages")
            _read_pdf(data, result, mode == "qr")
        else:
            result = _new("QR image" if mode == "qr" else "image")
            try:
                with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as picture:
                    if picture.width * picture.height > MAX_PIXELS or getattr(picture, "n_frames", 1) != 1:
                        raise ValueError("Use a still image of at most eight megapixels.")
                    picture.thumbnail((2200, 2200))
                    _read_page(picture.convert("RGB"), 1, result, mode == "qr")
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
                raise ValueError("Upload a readable PDF, PNG or JPEG file.") from exc
        if not result["fields"]:
            _warn(result, "No comparable payment fields were found.")
        return result
    finally:
        _file_slots.release()
