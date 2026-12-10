# PayProof architecture
A student checks a document against an independently registered reference. Only an authorized verifier can approve a new version. A match describes the fields examined at the recorded time. It never authorizes a transfer.

## Components
The browser uses same-origin JSON and multipart HTTPS APIs. FastAPI serves static assets and delegates extraction, comparison, signature operations and persistence. SQLite owns users, hashed session tokens, institutions, immutable notice versions, audit events, user-owned results and community reports. The local demo binds to loopback. Optional cloud adapters handle OCR, signing and evidence selection. See docs/CLOUD.md for infrastructure.

## Data and trust boundaries
A notice is identified by institution, reference and version. Its signed envelope includes the issuer ID, version, fee category, recipient, amount, currency, issue date, deadline, reference document SHA-256 and registration metadata. Status changes have a separate audited lifecycle. Older versions remain available to the timeline. A database write transaction serializes approval with replacement. Revocation cannot reactivate a prior version.

A verification stores its owner, creation time, reference snapshot, minimized comparison evidence and source. An evidence field has a key, expected and observed values, status, snippet, page and confidence. Raw student files are transient. The report groups by a keyed per-institution recipient digest and discrepancy kind. A uniqueness constraint counts a reporter once per pattern. Only staff can moderate a pattern.

## API contract
Session discovery and login start at /api/session and /api/login. A local-only demo role selector is available on loopback. Authenticated students read institutions, published notices and their own history. POST /api/verify accepts an institution and either text or one file. GET /api/history/{id}/report exports dated evidence. POST /api/history/{id}/report-suspicion records a pseudonymous incident signal. Institution admins post draft notices and manage contacts. Verification admins approve drafts. Both can revoke and review radar results within their institution. State-changing browser calls require same-origin checks. Individual route schemas are available in local /docs.

## Failure behavior
Missing, conflicting or ambiguous fields require review. An invalid signature or revoked reference prevents a current match. A failed AI call leaves the deterministic result available. OCR and QR input never confer authority on a source. Unknown dates and currencies remain unknown. A student can always consult the contact already registered for the institution.
