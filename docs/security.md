# Security

Threat model, implemented mitigations, and explicit **out-of-scope** items for DocNest.

## Trust boundaries

| Zone | Trust | Notes |
|------|-------|-------|
| System prompts | Trusted | We author grounding + JSON schema rules |
| User questions | Semi-trusted | Authenticated org members |
| Uploaded documents | **Untrusted** | Treat all parsed text as attacker-controlled |
| Metadata (filename, PDF title) | **Untrusted** | Sanitized before model exposure |
| LLM output | Untrusted until validated | Citation + exfil scanning |

Deep dive on prompt injection: [security/prompt-injection.md](security/prompt-injection.md).

---

## Threat model (summary)

```mermaid
flowchart LR
    subgraph threats [Primary threats]
        T1[Cross-tenant data leak]
        T2[Prompt injection via documents]
        T3[Stolen JWT / session]
        T4[DoS via uploads or API abuse]
        T5[LLM output exfiltration]
    end

    subgraph mitigations [Mitigations]
        M1[org_id everywhere]
        M2[Sanitize + validate + refuse]
        M3[Short-lived JWT + revocable refresh token]
        M4[Rate limits + size caps]
        M5[Output filter + no tools]
    end

    T1 --> M1
    T2 --> M2
    T3 --> M3
    T4 --> M4
    T5 --> M5
```

---

## Implemented mitigations

### Authentication

| Control | Implementation |
|---------|----------------|
| Password hashing | bcrypt (`app/core/security.py`) |
| Access tokens | JWT, short-lived (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60`) |
| Refresh tokens | Stored hashed in DB; revoked on password change |
| API auth | Bearer token required (`HTTPBearer` in `deps.py`) |

Web app: httpOnly cookies + CSRF double-submit on mutating requests — see `frontend/app/api/auth/` and `frontend/middleware.ts`.

### Authorization

- Org-scoped RBAC (`OrgMembershipChecker` and role aliases)
- See [multi-tenancy.md](multi-tenancy.md)

### Prompt injection

| Layer | File |
|-------|------|
| Parse-time sanitization | `app/services/injection_defense.py`, `parsing.py` |
| Context boundaries | Sentinel markers in RAG prompts |
| JSON-only generation | `response_format={"type": "json_object"}`, no tools offered |
| Citation validation | `app/services/citations.py` |
| Output scanning | Blocks exfil phrases, unexpected URLs |
| Audit on tool-call attempts | `audit_service.log_security_event` |

### Transport and headers

- CORS restricted via `CORS_ORIGINS`
- Security headers middleware in `app/main.py` (`X-Frame-Options`, `HSTS` in production)

### Rate limiting

`app/middleware/rate_limit.py` + `app/services/rate_limit.py` — a sliding window in Redis, per signed-in user or per IP address before login. `X-Forwarded-For` is ignored unless `TRUST_PROXY_HEADERS=true`. If Redis is down, requests are allowed and a warning is logged.

### Logging and audit

- Structured logs with redaction (`app/core/logging.py`)
- Security audit events for injection/tool-call blocks (`app/services/audit.py`)
- `trace_id` on RAG logs for incident correlation

---

## Residual risks (accepted)

| Risk | Why it remains |
|------|----------------|
| Same-org indirect injection | Members share a document corpus; retrieval cannot distinguish “malicious” vs “policy” text |
| Model jailbreaks | LLMs may occasionally ignore instructions despite JSON mode |
| OCR / steganography | Limited OCR; hidden text stripping is best-effort |
| Insider with owner role | Can exfiltrate all org documents by design |
| Refresh tokens are not rotated | A stolen one works until it expires or the password changes |

---

## Out of scope (not provided)

- SOC 2 / HIPAA certification
- Customer-managed encryption keys (CMEK) for S3 or Postgres
- Field-level encryption at rest in application layer
- WAF / DDoS protection (use Cloudflare/AWS Shield in front)
- SSO / SAML / OIDC (JWT email/password only today)
- Automated malware scanning of uploads (MIME check only)
- Data residency guarantees
- Bug bounty program

If you need these, treat them as separate projects with explicit requirements.

---

## Checklist for changes

- [ ] No secrets in code or logs
- [ ] New endpoints use org RBAC deps
- [ ] User input never concatenated into raw SQL (use SQLAlchemy / parameterized `text()`)
- [ ] Document-derived text sanitized before LLM if new ingestion path added
- [ ] New external HTTP calls use timeouts and retries (`app/core/resilience.py`)
- [ ] Sensitive errors hidden in production (`settings.debug`)

---

## Reporting vulnerabilities

This is a learning project without a security team. If you find a problem, please open an issue without exploit details.

---

## Related

- [Prompt injection detail](security/prompt-injection.md)
- [Multi-tenancy](multi-tenancy.md)
