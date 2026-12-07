# NewsLens India — SSRF Defense & Outbound Network Policy

**Classification:** Network Security Specification  
**Module:** `src/ingestion/ssrf.py` & `src/ingestion/rss.py`  
**Compliance Target:** OWASP A10:2021 Server-Side Request Forgery / CWE-918  

---

## 1. Threat Landscape

NewsLens periodically retrieves articles from hundreds of RSS feeds and news discovery endpoints. If an attacker could inject an arbitrary URL or compromise a feed to redirect outbound traffic, they could:
1. Probe private cloud infrastructure (e.g. AWS IMDSv1 at `http://169.254.169.254/latest/meta-data/`).
2. Scan internal RFC 1918 subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`).
3. Communicate with loopback services (`http://127.0.0.1:8000/`, `http://[::1]:9000/`).
4. Execute protocol smuggling via alternative schemes (`gopher://`, `dict://`, `file://`).
5. Exploit DNS rebinding by answering initial lookups with a public IP and subsequent lookups with `127.0.0.1`.

---

## 2. Validation Policy Specification

Every outbound HTTP request initiated by NewsLens must satisfy the following pipeline:

```
Inbound URL String
       │
       ▼
[ Scheme Enforcement ] ─────────► Must be 'http' or 'https' (rejects file, gopher, ftp, etc.)
       │
       ▼
[ Credential / Userinfo Check ] ─► Must NOT contain '@' or parsed username/password
       │
       ▼
[ Hostname Normalization ] ─────► Rejects 'localhost', '0.0.0.0', 'metadata.google.internal', '*.localhost'
       │
       ▼
[ IP Literal Check ] ───────────► Rejects private, loopback, link-local, multicast, reserved IPs
       │
       ▼
[ DNS Pre-Resolution ] ─────────► Resolves all A and AAAA records via getaddrinfo
       │
       ▼
[ Resolved IP Classification ] ─► Inspects all returned IPv4 and IPv6 addresses
                                   • Rejects if ANY resolved IP is in disallowed networks
                                   • Inspects NAT64 well-known prefix (64:ff9b::/96) embedded IPv4
       │
       ▼
[ Safe Fetch with Redirect Re-Validation ]
       │
       ├─► Inspects Location header on every 3xx response hop
       ├─► Checks hop target URL against the SSRF policy
       └─► Halts and raises error if any hop targets an internal network
```

---

## 3. Disallowed Network Ranges

| Network Category | IPv4 Ranges | IPv6 Ranges | Purpose / Rationale |
| :--- | :--- | :--- | :--- |
| **Loopback** | `127.0.0.0/8` | `::1/128` | Local host socket isolation |
| **Private (RFC 1918 / 4193)** | `10.0.0.0/8`<br>`172.16.0.0/12`<br>`192.168.0.0/16` | `fc00::/7` (ULA) | Intranet / VPC network defense |
| **Link-Local** | `169.254.0.0/16` | `fe80::/10` | Disables cloud metadata access (AWS, GCP, Azure, OpenStack) |
| **Cloud Metadata** | `169.254.169.254` | `fd00:ec2::254` | Explicit IMDS endpoints |
| **Carrier-Grade NAT (CGNAT)**| `100.64.0.0/10` | — | RFC 6598 Shared Address Space |
| **Unspecified / Broadcast** | `0.0.0.0/8`<br>`255.255.255.255/32` | `::/128` | Non-routable targets |
| **Multicast / Reserved** | `224.0.0.0/4`<br>`240.0.0.0/4` | `ff00::/8` | RFC 1112 / RFC 5771 non-unicast |
| **IPv4-Mapped IPv6** | `::ffff:127.0.0.0/104`<br>`::ffff:10.0.0.0/104` | — | Bypasses using dual-stack mapping |

---

## 4. Dual-Stack & NAT64 Considerations

In modern Indian ISP environments (e.g., Reliance Jio, Bharti Airtel) and CDN configurations (e.g., AWS CloudFront), IPv6-only clients connect to IPv4-hosted news publishers via NAT64 / DNS64:
* DNS64 synthesizes an IPv6 address using the Well-Known Prefix `64:ff9b::/96` where the lower 32 bits represent the target IPv4 address.
* Standard Python `ipaddress.ip_address.is_reserved` flags `64:ff9b::/96` as reserved (RFC 6052).
* **NewsLens Mitigation:** `is_ip_disallowed` extracts the embedded 32-bit IPv4 address from `64:ff9b::/96` and evaluates it against IPv4 SSRF rules:
  - If the embedded address is public (e.g. `13.225.5.68` for Indian Express), it is safely permitted.
  - If the embedded address is private (e.g. `64:ff9b::7f00:1` for `127.0.0.1`), it is strictly blocked.

---

## 5. Redirect Validation Architecture

Standard HTTP client libraries follow redirects automatically when `allow_redirects=True`, which exposes applications to open-redirect SSRF pivoting.

NewsLens mitigates this via two complementary safeguards:
1. **Redirect History Audit:** For streaming sessions, every intermediate response object in `resp.history` is inspected. If any `hop.url` resolves to an internal address, the stream is aborted immediately with `STATUS_INVALID_RESPONSE`.
2. **Final URL Re-Validation:** `resp.url` is validated before content consumption.
