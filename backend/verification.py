"""Deterministic comparison against signed institutional references."""
from datetime import date
from . import store

KEYS = ("reference", "version", "amount", "currency", "recipient", "deadline", "category")
EXPECTED = {"reference": "id", "version": "version", "amount": "amount",
            "currency": "currency", "recipient": "recipient", "deadline": "deadline", "category": "category"}

def compare(con, institution, extracted):
    data = extracted["fields"]
    ref = data.get("reference", {}).get("value", "").upper()
    candidates = con.execute(
        "SELECT * FROM notices WHERE institution=? AND status IN ('approved','superseded','revoked') ORDER BY id,version DESC",
        (institution,)).fetchall()
    matching = [r for r in candidates if r["id"] == ref] if ref else [r for r in candidates if r["status"] == "approved"]
    chosen = next((r for r in matching if r["status"] == "approved"), matching[0] if len(matching) == 1 else None)
    warnings = list(extracted["warnings"])
    if not ref and len(matching) > 1:
        warnings.append("Several approved notices exist. Supply a notice reference.")
    if not chosen:
        return {"outcome": "Unregistered payment request" if ref else "Insufficient evidence",
                "notice": None, "fields": [], "warnings": warnings, "candidates": [r["id"] for r in matching]}
    valid = store.signature_valid(con, chosen)
    if not valid:
        warnings.append("The registered notice signature did not verify.")
    if chosen["status"] == "revoked":
        warnings.append("The referenced notice has been revoked.")
    if date.fromisoformat(chosen["deadline"]) < date.today():
        warnings.append("The registered notice has passed its deadline.")
    fields = []
    mismatch = []
    missing = []
    for key in KEYS:
        field = data.get(key, {})
        observed = str(field.get("value", ""))
        expected = str(chosen[EXPECTED[key]])
        if not observed and key == "version":
            status = "not supplied"
        elif not observed:
            status = "missing"
            missing.append(key)
        else:
            try:
                left = store.normal_amount(observed) if key == "amount" else observed.strip()
            except ValueError:
                left = observed.strip()
            if key in ("reference", "currency"):
                left = left.upper()
            status = "match" if left == expected else "mismatch"
            if status == "mismatch":
                mismatch.append(key)
        fields.append({"key": key, "expected": expected, "observed": observed, "status": status,
                       "snippet": field.get("snippet", ""), "page": field.get("page"),
                       "confidence": field.get("confidence", 0), "box": field.get("box"),
                       "span": field.get("span")})
    uncertain = [f["key"] for f in fields if f["observed"] and f["confidence"] < 0.8]
    if uncertain:
        warnings.append("Low-confidence extraction for " + ", ".join(uncertain) + ". Confirm these fields manually.")
    observed_version = data.get("version", {}).get("value")
    if observed_version and observed_version != str(chosen["version"]):
        old = next((r for r in matching if str(r["version"]) == observed_version), None)
        if old:
            warnings.append(f"The request refers to historical version {observed_version}.")
    if warnings or not valid or chosen["status"] != "approved":
        outcome = "Manual verification required"
    elif mismatch:
        outcome = "Payment recipient mismatch" if "recipient" in mismatch else (
            "Amount mismatch" if "amount" in mismatch else (
                "Deadline mismatch" if "deadline" in mismatch else "Payment field mismatch"))
    elif missing:
        outcome = "Manual verification required"
    else:
        outcome = "Matches registered notice"
    return {"outcome": outcome, "notice": store.outward(con, chosen), "fields": fields,
            "warnings": warnings, "candidates": sorted(set(r["id"] for r in matching))}
