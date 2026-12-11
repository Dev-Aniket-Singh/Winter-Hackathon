"""Explicit, optional AWS adapters. Importing this module makes no AWS calls."""

import base64
import binascii
import hashlib
import json
import os
import re


def _client(service):
    import boto3
    from botocore.config import Config

    return boto3.client(service, config=Config(
        connect_timeout=3, read_timeout=12,
        retries={"total_max_attempts": 2, "mode": "standard"},
    ))


class KmsSigner:
    """Use an immutable KMS key ARN/ID selected by the deployment, never by input."""

    def __init__(self, key_id=None, client=None):
        self.key_id = key_id or os.environ["PAYPROOF_KMS_KEY_ID"]
        self.client = client or _client("kms")

    def _request(self, payload):
        return {
            "KeyId": self.key_id,
            "Message": hashlib.sha256(payload).digest(),
            "MessageType": "DIGEST",
            "SigningAlgorithm": "ECDSA_SHA_256",
        }

    def sign(self, payload: bytes) -> str:
        result = self.client.sign(**self._request(payload))
        return base64.b64encode(result["Signature"]).decode("ascii")

    def verify(self, payload: bytes, signature: str) -> bool:
        if not isinstance(signature, str) or not (0 < len(signature) <= 100):
            return False
        try:
            decoded = base64.b64decode(signature, validate=True)
        except (ValueError, binascii.Error):
            return False
        try:
            result = self.client.verify(**self._request(payload), Signature=decoded)
        except self.client.exceptions.KMSInvalidSignatureException:
            return False
        # Other KMS failures must surface. A service outage cannot certify a notice.
        return result.get("SignatureValid") is True


# Evidence identifiers crossing the network may express only these field/status
# concepts. Even a mistakenly supplied account number or snippet stays local.
_TERMS = set("""
recipient upi amount currency rupee deadline due date reference ref notice
version institution category account bank contact approval signature source
status evidence request term expiry expired outdated revoked historical
current unavailable invalid valid absent missing different mismatch match
matches matched registered unregistered unknown insufficient review required
manual confidence low ambiguous multiple candidates confirmed verified
older newer exact unequal equal superseded tampered unverified incomplete
""".split())


def _safe_code(code):
    return (isinstance(code, str) and len(code) <= 64
            and re.fullmatch(r"[a-z]+(?:[_-][a-z]+)*", code) is not None
            and all(term in _TERMS for term in re.split(r"[_-]", code)))


def explain_evidence(evidence: dict[str, str], client=None) -> dict:
    """Order the engine's evidence. Never let model text or omission change a decision."""
    ids = list(evidence)
    source = "deterministic"
    model_id = os.getenv("PAYPROOF_BEDROCK_MODEL_ID")
    if model_id and 1 <= len(ids) <= 12 and all(map(_safe_code, ids)):
        try:
            runtime = client or _client("bedrock-runtime")
            response = runtime.converse(
                modelId=model_id,
                system=[{"text": "Order the supplied field/status codes by importance to a student checking a payment request. Put unresolved trust and recipient issues first. Return only a JSON array containing every supplied code exactly once. Do not add text."}],
                messages=[{"role": "user", "content": [{"text": json.dumps(ids)}]}],
                inferenceConfig={"maxTokens": 280, "temperature": 0},
            )
            blocks = response["output"]["message"]["content"]
            if len(blocks) == 1 and response.get("stopReason") == "end_turn":
                order = json.loads(blocks[0]["text"])
                if (isinstance(order, list) and len(order) == len(ids)
                        and all(isinstance(code, str) for code in order)
                        and set(order) == set(ids)):
                    ids = order
                    source = "bedrock"
        except (ImportError, OSError, ValueError, KeyError, TypeError, IndexError):
            pass
        except Exception as exc:
            # botocore remains optional. Handle its transient/authorization errors
            # without swallowing unexpected application defects.
            if not type(exc).__module__.startswith(("botocore.", "boto3.")):
                raise
    return {"source": source, "evidence_ids": ids,
            "summary": " ".join(evidence[code] for code in ids)}
