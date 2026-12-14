# PayProof

Independent local demonstration of institutional payment verification. The fictional Northbridge Institute has a signed winter hostel notice. A student can compare a pasted request, inspect evidence, download a report and submit a pseudonymous community signal. Administrators register drafts and verifiers approve them. This repository began before Winter Hacks 2026 and is ineligible for that event.

## Run in Windows PowerShell

```powershell
$python = 'C:\Users\anike\AppData\Local\Programs\Python\Python314\python.exe'
& $python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PAYPROOF_DATA_DIR = (Join-Path (Get-Location) '.payproof')
$env:PAYPROOF_DEMO = '1'
.\.venv\Scripts\python.exe -m backend.manage init
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765. Choose Student and the Changed recipient sample. Institution admin registers a draft. Verifier approves it. Demo roles are restricted to loopback. All institution details are fictional.

For tests, install the local test dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`, then run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. The optional browser smoke check uses Playwright and Chrome and runs with `python tests\browser_smoke.py` from an environment that has Playwright installed. Create a personal account with `.\.venv\Scripts\python.exe -m backend.manage user --username yourname --role student`.

A matched notice describes a comparison at the time shown in the report. Confirm payment through the institution's published contact before transferring funds. Selectable-text PDFs are supported locally. Scanned images use the local Windows OCR helper with a process-scoped policy override and a conservative confidence score. If OCR fails, the result remains manual review. The AWS package under infrastructure is an untested deployment proposal. No AWS resources were created.

Read [architecture](ARCHITECTURE.md), [security](SECURITY.md), [test results](TEST_REPORT.md), [limits](HANDOFF.md) and [event rules](HACKATHON_RULES.md).
