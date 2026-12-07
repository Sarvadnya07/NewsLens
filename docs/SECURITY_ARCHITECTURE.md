# NewsLens India — Security Architecture & Defensive Engineering

**Classification:** Architectural Specification & Control Review  
**Audience:** Platform Architects, Security Engineers, DevSecOps  

---

## 1. Architectural Philosophy: Defense-in-Depth

NewsLens India is engineered under the assumption that external network services, third-party publishers, and inbound user queries are untrusted. Defensive controls are arranged in concentric rings so that no single control failure compromises system integrity or privacy.

```
       ┌──────────────────────────────────────────────────┐
       │ Layer 1: Network & HTTP Security Headers         │
       │  (HSTS, CSP, X-Frame-Options, CORS, Request-ID)  │
       └─────────────────────────┬────────────────────────┘
                                 │
       ┌─────────────────────────▼────────────────────────┐
       │ Layer 2: API Gateway & Access Control            │
       │  (Admin Auth, Sliding-Window Limiter, Lifespan)  │
       └─────────────────────────┬────────────────────────┘
                                 │
       ┌─────────────────────────▼────────────────────────┐
       │ Layer 3: Application & Memory Defense            │
       │  (Pydantic Validation, 20k Char Cap, Single-Flight)
       └─────────────────────────┬────────────────────────┘
                                 │
       ┌─────────────────────────▼────────────────────────┐
       │ Layer 4: Outbound SSRF & Parsing Isolation       │
       │  (DNS Pre-resolution, IP Classification, defusedxml)
       └─────────────────────────┬────────────────────────┘
                                 │
       ┌─────────────────────────▼────────────────────────┐
       │ Layer 5: Durable Persistence & File Confinement  │
       │  (Parameterized SQLite, Strict Path Confinement) │
       └──────────────────────────────────────────────────┘
```

---

## 2. Layer-by-Layer Security Controls

### Layer 1: HTTP Security Headers & Origin Policy
Every HTTP response emitted by the FastAPI backend includes hardened security headers injected via `request_context_middleware`:
* **`Content-Security-Policy`:** Restricts script execution to `'self'`, inline styles for theme tokens, images from trusted HTTPS providers and data URIs, disallows object embedding (`object-src 'none'`), and prevents clickjacking (`frame-ancestors 'none'`).
* **`X-Content-Type-Options: nosniff`:** Prevents MIME-type sniffing by clients.
* **`X-Frame-Options: DENY`:** Forbids embedding in external iframes.
* **`Referrer-Policy: strict-origin-when-cross-origin`:** Strips sensitive query paths on cross-origin navigation.
* **`Permissions-Policy`:** Disables camera, microphone, geolocation, and payment hardware access.
* **`Cross-Origin-Opener-Policy: same-origin`:** Isolates browsing context from external origins.
* **`Strict-Transport-Security: max-age=31536000; includeSubDomains`:** Enforced on HTTPS and production environments.
* **CORS Whitelist:** Explicit allowed origins (`http://localhost:5173`, `http://127.0.0.1:5173`, etc.). Wildcard origin (`*`) is prohibited.

### Layer 2: Inbound API Protection & Authentication
* **Fail-Closed Environment Resolution:** Unknown or invalid `APP_ENV` values fail closed to `production`.
* **Administrative Authentication (`verify_admin_access`):**
  - Production requires configured `ADMIN_API_KEY` (minimum 16 characters) passed via `X-Admin-Key`.
  - Constant-time verification (`hmac.compare_digest`) prevents timing side-channel attacks.
  - Development mode allows unauthenticated loopback access only when explicitly configured.
* **Ingestion Guarding (`verify_ingestion_access`):**
  - Mutating provider synchronization triggers (`POST /api/v1/ingestion/refresh`, `POST /api/v1/integrations/{id}/refresh`) require administrative authorization in production.
* **Sliding-Window Limiter (`SlidingWindowLimiter`):**
  - Thread-safe sliding window rate limiting keyed by client IP and scope.
  - Returns RFC 9457 Problem Details with HTTP 429 and `retry_after_seconds`.

### Layer 3: Application Core & Single-Flight Coordination
* **Single-Flight Coordination (`RefreshCoordinator`):**
  - Prevents race conditions and stampedes from queuing duplicate upstream provider fetches.
  - Returns HTTP 409 Conflict if a refresh for the target scope is already running.
* **Graceful Lifespan Shutdown:**
  - Fast-drains active in-flight worker tasks upon receiving shutdown signals.
* **Input Validation & Boundings:**
  - Article screening endpoint enforces `MAX_INPUT_CHARS = 20,000` to prevent algorithmic complexity or regex DoS attacks.
  - Pydantic models validate all request payloads strictly.

### Layer 4: Outbound SSRF & Parsing Defense
* **SSRF Shield (`src/ingestion/ssrf.py`):**
  - Permitted schemes: `https` and `http` only. Rejects `file`, `gopher`, `dict`, `data`, `ftp`.
  - Rejects userinfo in URLs (`user:pass@host`).
  - Blocks loopback (`127.0.0.0/8`, `::1`), private networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), link-local (`169.254.0.0/16`, `fe80::/10`), cloud metadata (`169.254.169.254`), and IPv6 ULA (`fc00::/7`).
  - Supports NAT64 well-known prefixes (`64:ff9b::/96`) by inspecting embedded IPv4 addresses.
  - Pre-resolves DNS records (`socket.getaddrinfo`) to block DNS rebinding.
  - Validates intermediate redirect hops sequentially against the SSRF policy.
* **XML Defusing (`defusedxml`):**
  - Scans incoming RSS/Atom feed documents before parsing.
  - Blocks entity expansion (Billion Laughs / quadratic blowup) and external DTD references (XXE).
* **Bounded Body Reading:**
  - JSON API responses capped at 12 MiB (`DEFAULT_MAX_JSON_BYTES`).
  - RSS feeds capped at 5 MiB (`MAX_FEED_BYTES`).

### Layer 5: Durable Persistence & Filesystem Confinement
* **SQLite Parameterization:**
  - All database queries use SQL bind parameters (`?`). Zero string formatting or concatenation.
* **Database PRAGMAs:**
  - `PRAGMA foreign_keys = ON;`
  - `PRAGMA integrity_check;` verified clean.
* **Filesystem Confinement:**
  - No user-controlled file paths accepted across API endpoints.
  - Model artifacts loaded exclusively from configured server directories (`models/`).

### Layer 6: Frontend Defensive Engineering
* **URL Sanitization (`frontend/src/utils/security.ts`):**
  - Validates all publisher URLs before rendering in anchor tags (`sanitizeUrl`).
  - Rejects `javascript:`, `data:`, and `vbscript:` pseudo-schemes.
* **Reverse Tabnabbing Defense:**
  - All external article links render with `target="_blank"` and `rel="noopener noreferrer"`.
* **Zero Client-Side Secret Leakage:**
  - API keys and admin secrets are strictly server-side environment variables. Never baked into Vite client bundles.
