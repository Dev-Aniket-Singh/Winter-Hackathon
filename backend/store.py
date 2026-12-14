"""Transactional state and immutable signed notice records."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = Path(__file__).resolve().parents[1]
SIGNED = ("institution", "id", "version", "amount", "currency", "recipient", "issued",
          "deadline", "category", "digest", "registered", "approved_by", "approved_at", "change", "key_id")
SCHEMA = """
CREATE TABLE IF NOT EXISTS institutions(id TEXT PRIMARY KEY,name TEXT NOT NULL,website TEXT,contact TEXT);
CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY,role TEXT,institution TEXT,password TEXT,demo INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,username TEXT,expires INTEGER);
CREATE TABLE IF NOT EXISTS login_attempts(key TEXT PRIMARY KEY, failures INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notices(institution TEXT,id TEXT,version INTEGER,amount TEXT,currency TEXT,recipient TEXT,
 issued TEXT,deadline TEXT,category TEXT,digest TEXT,document BLOB,media TEXT,registered TEXT,change TEXT,
 status TEXT,approved_by TEXT,approved_at TEXT,key_id TEXT,signature TEXT,PRIMARY KEY(institution,id,version));
CREATE UNIQUE INDEX IF NOT EXISTS approved_head ON notices(institution,id) WHERE status='approved';
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,actor TEXT,action TEXT,target TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS results(id TEXT PRIMARY KEY,owner TEXT,institution TEXT,created TEXT,payload TEXT,pattern TEXT,kind TEXT);
CREATE INDEX IF NOT EXISTS owner_history ON results(owner,created);
CREATE TABLE IF NOT EXISTS patterns(id TEXT PRIMARY KEY,institution TEXT,kind TEXT,status TEXT,updated TEXT);
CREATE TABLE IF NOT EXISTS reports(pattern TEXT,reporter TEXT,created TEXT,PRIMARY KEY(pattern,reporter));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value BLOB);
"""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def folder():
    return Path(os.environ.get("PAYPROOF_DATA_DIR", ROOT / ".payproof")).resolve()

@contextmanager
def database(write=False):
    con = sqlite3.connect(folder() / "registry.sqlite3", timeout=8)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        con.commit()
    finally:
        con.close()

def audit(con, actor, action, target):
    con.execute("INSERT INTO audit(actor,action,target,created) VALUES(?,?,?,?)", (actor, action, target, now()))

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64*1024**2)
    return salt + "." + digest.hex()

def authenticate(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split(".")[0]), stored)

def signature_payload(record):
    return json.dumps({k: record[k] for k in SIGNED}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()

def signature_valid(con, record):
    if not record["signature"]:
        return False
    try:
        payload = signature_payload(record)
        if record["key_id"] != "local-p256":
            from .cloud import KmsSigner
            if record["key_id"] != os.environ.get("PAYPROOF_KMS_KEY_ID"):
                return False
            return KmsSigner(record["key_id"]).verify(payload, record["signature"])
        key = serialization.load_pem_public_key(setting(con, "local_public"))
        key.verify(base64.b64decode(record["signature"], validate=True), payload, ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, InvalidSignature, TypeError):
        return False

def setting(con, key):
    return con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()[0]

def outward(con, record):
    d = {k: record[k] for k in SIGNED + ("status",)}
    d["signature_valid"] = signature_valid(con, record)
    return d

def normal_amount(raw):
    value = str(raw).strip()
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3})(?:\.[0-9]{1,2})?", value) or len(value)>18:
        raise ValueError("Enter a positive amount with at most two decimal places.")
    num = Decimal(value.replace(",", ""))
    if num <= 0 or num > 999999999:
        raise ValueError("Amount is outside the supported range.")
    return format(num, ".2f")

def register(con, actor, meta, document, media):
    data = dict(meta)
    data["id"] = data["id"].strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,39}",data["id"]):
        raise ValueError("Use 2–40 letters, numbers, underscores or hyphens in the reference.")
    if data["currency"] not in {"INR","USD","EUR","GBP"}:
        raise ValueError("Unsupported currency.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}@[A-Za-z0-9.-]{2,64}",data["recipient"]):
        raise ValueError("Enter an exact payment handle in name@provider format.")
    if date.fromisoformat(data["issued"]) > date.fromisoformat(data["deadline"]):
        raise ValueError("The deadline must follow the issue date.")
    if not data["category"].strip() or len(data["category"])>100 or len(data["change"])>250:
        raise ValueError("Enter a category and a change summary within the length limits.")
    data["amount"] = normal_amount(data["amount"])
    version = con.execute("SELECT COALESCE(MAX(version),0)+1 FROM notices WHERE institution=? AND id=?",
                          (data["institution"],data["id"])).fetchone()[0]
    data.update(version=version, document=document, media=media, registered=now(),
                digest=hashlib.sha256(document).hexdigest(), status="draft")
    keys = list(data)
    con.execute(f"INSERT INTO notices({','.join(keys)}) VALUES ({','.join(':'+k for k in keys)})",data)
    audit(con,actor,"register",f"{data['institution']}/{data['id']}/{version}")
    return version

def notice(con, institution, ref, version):
    return con.execute("SELECT * FROM notices WHERE institution=? AND id=? AND version=?",
                       (institution,ref,version)).fetchone()

def approve(con, actor, row):
    if row["status"] != "draft":
        raise ValueError("Only a draft can be approved.")
    key = (row["institution"],row["id"])
    higher = con.execute("SELECT 1 FROM notices WHERE institution=? AND id=? AND version>? AND approved_at IS NOT NULL",
                         (*key,row["version"])).fetchone()
    if higher:
        raise ValueError("A newer version has already been approved.")
    data = dict(row)
    data.update(approved_by=actor, approved_at=now(), key_id=os.environ.get("PAYPROOF_KMS_KEY_ID") or "local-p256")
    payload = signature_payload(data)
    if data["key_id"]=="local-p256":
        private = serialization.load_pem_private_key((folder()/"signer.pem").read_bytes(),password=None)
        signature = base64.b64encode(private.sign(payload,ec.ECDSA(hashes.SHA256()))).decode()
    else:
        from .cloud import KmsSigner
        signature = KmsSigner(data["key_id"]).sign(payload)
    con.execute("UPDATE notices SET status='superseded' WHERE institution=? AND id=? AND status='approved'",key)
    con.execute("UPDATE notices SET status='approved',signature=?,key_id=?,approved_by=?,approved_at=? WHERE institution=? AND id=? AND version=?",
                (signature,data["key_id"],actor,data["approved_at"],*key,row["version"]))
    audit(con,actor,"approve",f"{key[0]}/{key[1]}/{row['version']}")

def init():
    folder().mkdir(mode=0o700,parents=True,exist_ok=True)
    with sqlite3.connect(folder()/"registry.sqlite3") as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
    conn.close()
    with database(True) as con:
        if not con.execute("SELECT 1 FROM settings WHERE key='local_public'").fetchone():
            path = folder()/"signer.pem"
            if not path.exists():
                private = ec.generate_private_key(ec.SECP256R1())
                with os.fdopen(os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),"wb") as keyfile:
                    keyfile.write(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                                        serialization.NoEncryption()))
            key = serialization.load_pem_private_key(path.read_bytes(),password=None)
            con.execute("INSERT INTO settings VALUES('local_public',?)",(key.public_key().public_bytes(
                serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo),))
        con.execute("INSERT OR IGNORE INTO settings VALUES('pepper',?)",(secrets.token_bytes(32),))
        con.execute("INSERT OR IGNORE INTO settings VALUES('dummy_password',?)",(password_hash(secrets.token_urlsafe(32)).encode(),)) if not con.execute("SELECT 1 FROM settings WHERE key='dummy_password'").fetchone() else None
        con.execute("INSERT OR IGNORE INTO institutions VALUES(?,?,?,?)",("northbridge","Northbridge Institute",
                    "https://northbridge.example","fees@northbridge.example"))
        if not os.environ.get("PAYPROOF_DEMO","1")=="1":
            return
        if con.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
            return
        for v,amount in [(1,"2100"),(2,"2400")]:
            data=dict(institution="northbridge",id="WIN-26",amount=amount,currency="INR",
                      recipient="winter@northbridge.demo",issued="2026-12-01",deadline="2026-12-31",
                      category="Winter hostel fee",change="First winter notice" if v==1 else "Revised winter accommodation charge")
            source=(f"Northbridge Institute | Fictional demonstration\nReference: WIN-26\nVersion: {v}\n"
                    f"Category: Winter hostel fee\nAmount: INR {amount}\nRecipient: winter@northbridge.demo\nDue: 2026-12-31\n").encode()
            media="text/plain"
            sample = ROOT/"demo_data"/("registered-notice-v1.txt" if v==1 else "registered-notice.pdf")
            if sample.is_file():
                source=sample.read_bytes()
                media="text/plain" if v==1 else "application/pdf"
            register(con,"demo-registry",data,source,media)
            approve(con,"demo-verifier",notice(con,"northbridge","WIN-26",v))
        con.execute("INSERT INTO settings VALUES('seeded',1)")
