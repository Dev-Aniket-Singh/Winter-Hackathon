"""Local same-origin PayProof application."""
import hashlib
import hmac
import json
import os
import secrets
import uuid
from pathlib import Path
from time import time

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import extraction, store, verification

store.init()
app = FastAPI(title="PayProof")
FRONTEND = store.ROOT / "frontend"
app.mount("/assets", StaticFiles(directory=FRONTEND), name="assets")
DEMO = os.environ.get("PAYPROOF_DEMO", "1") == "1"

class Login(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)

class DemoRole(BaseModel):
    role: str

class Contact(BaseModel):
    website: str
    contact: str

class Review(BaseModel):
    status: str

@app.middleware("http")
async def security(request: Request, next_call):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return Response("Origin rejected", status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response("Cross-site request rejected", status_code=403)
    response = await next_call(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response

def user(request, roles=None):
    token = request.cookies.get("payproof")
    if not token:
        raise HTTPException(401, "Sign in first.")
    with store.database() as con:
        row = con.execute("SELECT u.* FROM sessions s JOIN users u ON s.username=u.username WHERE s.token=? AND s.expires>?",
                          (hashlib.sha256(token.encode()).hexdigest(), int(time()))).fetchone()
    if not row:
        raise HTTPException(401, "Session expired.")
    if roles and row["role"] not in roles:
        raise HTTPException(403, "This role cannot perform that action.")
    return dict(row)

def session(response, username):
    raw = secrets.token_urlsafe(32)
    with store.database(True) as con:
        con.execute("INSERT INTO sessions VALUES(?,?,?)",
                    (hashlib.sha256(raw.encode()).hexdigest(),username,int(time())+8*3600))
    response.set_cookie("payproof", raw, httponly=True, secure=os.environ.get("PAYPROOF_SECURE_COOKIE")=="1",
                        samesite="strict", max_age=8*3600, path="/")

@app.get("/")
def home():
    return FileResponse(FRONTEND/"index.html")

@app.get("/api/session")
def current(request: Request):
    try:
        row = user(request)
        account = {k: row[k] for k in ("username","role","institution")}
    except HTTPException:
        account = None
    return {"user": account, "demo": DEMO}

@app.post("/api/login")
def login(body: Login, response: Response, request: Request):
    attempt_key = hashlib.sha256((request.client.host + "|" + body.username).encode()).hexdigest()
    with store.database(True) as con:
        attempt = con.execute("SELECT failures,expires FROM login_attempts WHERE key=?", (attempt_key,)).fetchone()
        if attempt and attempt["failures"] >= 5 and attempt["expires"] > int(time()):
            raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
        row = con.execute("SELECT * FROM users WHERE username=?", (body.username,)).fetchone()
        stored = row["password"] if row else store.setting(con,"dummy_password").decode()
        if not store.authenticate(body.password,stored) or not row:
            failures = attempt["failures"] + 1 if attempt and attempt["expires"] > int(time()) else 1
            con.execute("INSERT INTO login_attempts VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET failures=excluded.failures,expires=excluded.expires",
                        (attempt_key, failures, int(time()) + 15*60))
            error = True
        else:
            con.execute("DELETE FROM login_attempts WHERE key=?", (attempt_key,))
            error = False
    if error:
        raise HTTPException(401,"Invalid username or password.")
    session(response,row["username"])
    return {"ok": True}

@app.post("/api/demo-login")
def demo_login(body: DemoRole, response: Response, request: Request):
    if not DEMO or request.client.host not in ("127.0.0.1","::1","testclient"):
        raise HTTPException(403,"Demo roles are available on localhost.")
    if body.role not in ("student","admin","verifier"):
        raise HTTPException(400,"Choose a demo role.")
    username = "demo-"+body.role
    with store.database(True) as con:
        con.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?,1)",(username,body.role,"northbridge",""))
    session(response,username)
    return {"ok": True}

@app.post("/api/logout")
def logout(request: Request,response: Response):
    token=request.cookies.get("payproof")
    if token:
        with store.database(True) as con:
            con.execute("DELETE FROM sessions WHERE token=?", (hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie("payproof",path="/")
    return {"ok":True}

@app.get("/api/institutions")
def institutions(request: Request):
    u=user(request)
    with store.database() as con:
        return [dict(r) for r in con.execute("SELECT * FROM institutions WHERE id=?",(u["institution"],))]

@app.put("/api/institutions/{institution}")
def edit_institution(institution: str, body: Contact, request: Request):
    u=user(request,("admin","verifier"))
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    if not body.website.startswith("https://") or len(body.website)>240 or len(body.contact)>160:
        raise HTTPException(400,"Enter a short HTTPS website and contact.")
    with store.database(True) as con:
        con.execute("UPDATE institutions SET website=?,contact=? WHERE id=?",(body.website,body.contact,institution))
        store.audit(con,u["username"],"contact",institution)
    return {"ok":True}

@app.get("/api/notices")
def notices(request: Request,institution: str="northbridge"):
    u=user(request)
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    with store.database() as con:
        rows=con.execute("SELECT * FROM notices WHERE institution=? ORDER BY id,version DESC",(institution,))
        return [store.outward(con,r) for r in rows if u["role"]!="student" or r["status"]!="draft"]

@app.post("/api/notices")
async def register(request: Request,institution: str=Form(...),id: str=Form(...),amount: str=Form(...),
                   currency: str=Form(...),recipient: str=Form(...),deadline: str=Form(...),
                   issued: str=Form(...),category: str=Form(...),change: str=Form(""),
                   document: UploadFile|None=File(None)):
    u=user(request,("admin","verifier"))
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    raw=await document.read(5*1024*1024+1) if document else json.dumps(
        {"id":id,"amount":amount,"currency":currency,"recipient":recipient,"deadline":deadline}).encode()
    if len(raw)>5*1024*1024:
        raise HTTPException(413,"File exceeds 5 MiB.")
    meta=dict(institution=institution,id=id,amount=amount,currency=currency,recipient=recipient,
              deadline=deadline,issued=issued,category=category,change=change)
    try:
        with store.database(True) as con:
            version=store.register(con,u["username"],meta,raw,document.content_type if document else "application/json")
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    return {"version":version}

@app.post("/api/notices/{institution}/{id}/{version}/{action}")
def decide(institution: str,id: str,version: int,action: str,request: Request):
    u=user(request,("admin","verifier"))
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    if action=="approve" and u["role"]!="verifier":
        raise HTTPException(403,"Verifier approval required.")
    if action not in ("approve","revoke"):
        raise HTTPException(404,"Unknown action.")
    try:
        with store.database(True) as con:
            row=store.notice(con,institution,id,version)
            if not row:
                raise HTTPException(404,"Notice missing.")
            if action=="approve":
                store.approve(con,u["username"],row)
            elif row["status"] in ("approved","superseded"):
                con.execute("UPDATE notices SET status='revoked' WHERE institution=? AND id=? AND version=?",
                            (institution,id,version))
                store.audit(con,u["username"],"revoke",f"{institution}/{id}/{version}")
            else:
                raise ValueError("Only approved notices can be revoked.")
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    return {"ok":True}

@app.post("/api/verify")
async def verify(request: Request,institution: str=Form(...),text: str=Form(""),
                 mode: str=Form("document"),file: UploadFile|None=File(None)):
    u=user(request)
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    if (bool(text.strip())+bool(file))!=1:
        raise HTTPException(400,"Provide either text or a file.")
    try:
        extracted=extraction.extract_file(await file.read(5*1024*1024+1),mode) if file else extraction.extract_text(text)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    with store.database(True) as con:
        result=verification.compare(con,institution,extracted)
        official=con.execute("SELECT contact,website FROM institutions WHERE id=?",(institution,)).fetchone()
        result.update(id=uuid.uuid4().hex,created=store.now(),institution=institution,source=extracted["source"],
                      contact=dict(official),explanation={"source":"deterministic","summary":result["outcome"]})
        mismatch=next((f for f in result["fields"] if f["status"]=="mismatch"),None)
        kind=mismatch["key"] if mismatch else "uncertain"
        recipient=extracted["fields"].get("recipient",{}).get("value","")
        pepper=store.setting(con,"pepper")
        pattern=hmac.new(pepper,(institution+"|"+kind+"|"+recipient).encode(),hashlib.sha256).hexdigest()[:24]
        con.execute("INSERT INTO results VALUES(?,?,?,?,?,?,?)",(result["id"],u["username"],institution,
                    result["created"],json.dumps(result),pattern,kind))
    return result

@app.get("/api/history")
def history(request: Request):
    u=user(request)
    with store.database() as con:
        return [dict(r) for r in con.execute(
            "SELECT id,created,institution,json_extract(payload,'$.outcome') outcome,json_extract(payload,'$.source') source FROM results WHERE owner=? ORDER BY created DESC LIMIT 100",
            (u["username"],))]

def owned_result(request,id):
    u=user(request)
    with store.database() as con:
        row=con.execute("SELECT * FROM results WHERE id=? AND owner=?",(id,u["username"])).fetchone()
    if not row:
        raise HTTPException(404,"Result missing.")
    return row

@app.get("/api/history/{id}")
def result(id: str,request: Request):
    return json.loads(owned_result(request,id)["payload"])

@app.get("/api/history/{id}/report")
def report(id: str,request: Request):
    from html import escape
    r=json.loads(owned_result(request,id)["payload"])
    rows="".join("<tr><th>"+escape(f["key"])+"</th><td>"+escape(f["expected"])+"</td><td>"+
                 escape(f["observed"])+"</td><td>"+escape(f["status"])+"</td></tr>" for f in r["fields"])
    body=f"<h1>PayProof evidence report</h1><p>{escape(r['created'])} · {escape(r['institution'])}</p><h2>{escape(r['outcome'])}</h2><table>{rows}</table><p>Confirm payment details with the institution through its published contact. This comparison does not guarantee transaction safety.</p>"
    return HTMLResponse(body,headers={"Content-Disposition":f'attachment; filename="payproof-{id[:12]}.html"'})

@app.post("/api/history/{id}/report-suspicion")
def report_suspicion(id: str,request: Request):
    row=owned_result(request,id)
    with store.database(True) as con:
        con.execute("INSERT OR IGNORE INTO patterns VALUES(?,?,?,?,?)",(row["pattern"],row["institution"],row["kind"],"suspected",store.now()))
        con.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?)",(row["pattern"],row["owner"],store.now()))
    return {"message":"Signal recorded for institutional review."}

@app.get("/api/radar")
def radar(request: Request,institution: str="northbridge"):
    u=user(request)
    if institution!=u["institution"]:
        raise HTTPException(403,"Wrong institution.")
    with store.database() as con:
        return [dict(r) for r in con.execute(
            "SELECT p.id,p.kind pattern,p.status,p.updated,COUNT(r.reporter) count FROM patterns p LEFT JOIN reports r ON p.id=r.pattern WHERE p.institution=? GROUP BY p.id",
            (institution,))]

@app.post("/api/radar/{id}/review")
def review(id: str,body: Review,request: Request):
    u=user(request,("admin","verifier"))
    if body.status not in ("reviewing","confirmed","resolved"):
        raise HTTPException(400,"Invalid status.")
    with store.database(True) as con:
        count=con.execute("UPDATE patterns SET status=?,updated=? WHERE id=? AND institution=?",
                          (body.status,store.now(),id,u["institution"])).rowcount
        if count:
            store.audit(con,u["username"],"review",id)
    if not count:
        raise HTTPException(404,"Pattern missing.")
    return {"ok":True}
