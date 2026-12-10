---
name: security-audit
description: Perform a defensive security audit of RAG App code, configuration, or a scoped change, and report evidence, impact, and remediation.
---

# Security audit

Read the root `AGENTS.md` for the intended access model and project contracts. Start with the requested scope and follow data and credentials across the boundaries the code actually uses. Base findings on source, configuration defaults, and safe local control checks. Use synthetic data for any checks and redact credentials, tokens, and private document content from evidence.

- Trace authorization from `app/api/router.py` through `app/core/auth.py` for upload and both query routes. Check active-user enforcement, bearer and cookie authentication, session expiry and revocation, the `X-RAG-Session` guard, and credentialed CORS in `main.py`. The documented collection is shared by active accounts. Evaluate access against that model and any stricter deployment requirements the requester supplies.
- Follow untrusted uploads from `app/api/documents.py` into `app/services/parsing.py` and ingestion. Check bounds on upload bytes, archive expansion, parsing, and embedding work. Inspect file type validation and error handling.
- Trace retrieved text and metadata into `app/services/prompts.py`, provider calls in `app/llm/`, API responses, and the React renderer. Check for unintended disclosure, treatment of document text as untrusted input, and safe rendering of generated content and citations.
- Review relevant settings in `app/core/config.py` and `.env.example` and dependency locks in `requirements.txt` and `frontend/package-lock.json`. Look for insecure defaults and leakage through errors or logs. Verify dependency findings against the exact locked version and whether the vulnerable behavior applies.

Report confirmed findings in severity order with file and line, the affected control, relevant preconditions, impact, and a remediation. Mark any material uncertainty and explain what evidence would resolve it. Keep verification defensive, such as checking that unauthorized requests are rejected or unsafe inputs are handled safely. Report coverage gaps and avoid exploit development or testing against live services. Make code changes only when the requester also asks for remediation.
