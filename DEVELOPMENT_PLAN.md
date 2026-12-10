# Delivery roadmap
The first demonstrable slice follows a student checking a forwarded winter-break hostel fee. Success means the student can identify the changed recipient, inspect the signed source and find a known institutional contact without opening a payment application.

1. Research eligibility, machine readiness, deployment choices and expenses. Record the independent-project decision.
2. Establish a local repository, schema, routes, per-user sessions and synthetic tenant. Check an anonymous request, login and restart.
3. Register drafts, sign immutable versions, advance the current pointer, revoke and audit. Test concurrent drafts, altered signatures and tenant boundaries.
4. Extract bounded text, PDF and image inputs. Preserve source spans or page geometry. Test photographed notices, unreadable content and decoded QR data.
5. Compare a uniquely identified reference, canonical amounts, currency, exact recipient and deadline. Conflicting inputs, ambiguous candidates and low confidence require review.
6. Add paired evidence, QR comparison, version timeline, pseudonymous reporting, deduplication and moderator review. Verify retries and uniqueness.
7. Allow Bedrock to select existing evidence for explanation. Validate its response and provide deterministic fallback.
8. Integrate the student, administrator and verifier interfaces and downloadable reports. Verify a keyboard-accessible browser journey.
9. Test persistence, API access control, failure recovery, latency and cross-module behavior. Capture actual screenshots.
10. Package infrastructure, teardown instructions, dependency setup and optional cloud smoke tests. Live AWS execution requires approved account access and spending.
11. Prepare an independent demo, pitch, slides, feature checklist and limitations. Keep the event eligibility decision visible.
 
Planning estimate for one experienced developer: 12–20 hours for the local signed-reference slice, a further 16–28 hours for OCR, dashboards and regression, and 4–8 hours for a cloud rehearsal and recording. These are effort estimates; measured results belong in TEST_REPORT.md.
