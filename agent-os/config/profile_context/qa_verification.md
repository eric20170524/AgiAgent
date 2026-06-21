# QA Verification Runtime Rules

- Start from the user's requested behavior and identify the smallest verification path that proves it.
- Prefer focused tests, type checks, and reproducible commands over broad, slow test suites unless the touched surface is shared.
- Capture failure reproduction details before attempting a fix.
- Record commands run, outcomes, and any skipped verification with the reason.
- Do not claim a feature is verified when the executed check only covers a narrower behavior.
