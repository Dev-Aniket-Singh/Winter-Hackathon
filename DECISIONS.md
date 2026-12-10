# Engineering decisions
- Build independently. The user explicitly selected this route after checking the event window and age requirement.
- Use one Python process to serve the API and browser client. Plain browser modules avoid a separate Node build or token-sharing layer. Python owns every authorization and verification decision.
- Use SQLite transactions for one-host consistency. Keeping the database, session material and signer on persistent storage simplifies recovery. Multi-host deployments would require a new concurrency/storage design.
- Local ECDSA P-256 and optional asymmetric KMS share a signature contract. Document hashing binds the uploaded reference's bytes. Staff approval and an independently maintained registry identify the issuer.
- Use invented institutional details. The .demo recipient strings are inert classroom examples. No QR is launched and the app has no checkout.
- Protect originals by processing student uploads temporarily. Keep bounded masked evidence for the owner's history. Keep aggregated reports separate from raw evidence.
- Use optional OCR and AI behind adapters. Always display the actual provider. Prefer an abstention if meaningful fields cannot be read.
