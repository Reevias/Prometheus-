# M7 7.7 (Has my password leaked?): Risks, Shortcuts, and Terms

Checked **Have I Been Pwned Pwned Passwords API v3 terms** on **2026-12-07**:
- Endpoint `https://api.pwnedpasswords.com/range/<5-hex>` is free with no API key required and no explicit per-minute rate limit (behind Cloudflare DDoS/abuse protection), sends `Add-Padding: true` to pad responses with fake `:0` entries against traffic-size side channels, and requires a descriptive `User-Agent` header (`Prometheus-Assistant/3.0`). API data/spec is licensed under **CC-BY-4.0** (attribution given).

## Shortcuts, Gaps, and Risks

1. **Chat saves user text before `quick.understand()` sees it**
   - **Where:** `prometheus/orchestrator/planner.py:864` (`self.store.add_message(chat_id, "user", text)`), `prometheus/quick.py:189-190`.
   - **What could go wrong:** If the owner types a password into chat alongside `"has my password leaked?"`, `planner.py:864` saves the chat line in `memory.db` before `quick.understand()` intercepts `"Use the button on the Security page"`. Also, if the `instant` feature is disabled (`planner.py:926`) or `@agent` is used (`only`), `quick.understand()` is skipped and the message reaches an AI model.
   - **What would fix it:** Reject/redact password-leak prompts at web send ingress (`prometheus/web/routes.py`) before `store.add_message`, and keep the Security page form as the only password input.

2. **`POST /security/pwned` requires JavaScript (`X-CSRF-Token` header)**
   - **Where:** `prometheus/server.py:85-95` (`promPwned`) and `prometheus/server.py:245-248` (`guard` middleware).
   - **What could go wrong:** Submitting the `<form>` without JavaScript hits `guard` with no `X-CSRF-Token` header and gets `403 CSRF check failed`.
   - **What would fix it:** Keep JS fetch as now, or also accept a signed hidden CSRF form field in `guard` (consistent with `/login` or `promDevice`).

3. **Cleartext over plain HTTP LAN and short-lived Python form string**
   - **Where:** `prometheus/server.py:344-354`, `prometheus/safety/pwned.py:33-38`.
   - **What could go wrong:** On `allow_lan=True` without HTTPS/Tailscale, the form POST sends the password over the local network in cleartext; inside Python, FastAPI's `password` string remains in process memory until garbage collection.
   - **What would fix it:** Compute the SHA-1 prefix in browser WebCrypto or require HTTPS/private Tailscale links when `allow_lan=True`.

4. **In-memory guess limit shares `LoginLimiter`**
   - **Where:** `prometheus/server.py:347-349` (`limiter.attempt("pwned:" + _client_ip(request))`).
   - **What could go wrong:** Caps at 5 leak checks per 5 minutes (even counting empty checks or successful ones) and resets if the server restarts.
   - **What would fix it:** Give `/security/pwned` its own generous burst bucket (for example 15/min) backed cleanly if persistence is needed.

5. **Real live HIBP network call not tested in automated suite**
   - **Where:** `tests/test_m7_pwned.py` (uses `httpx.MockTransport` and monkeypatched `check_password`).
   - **What would fix it:** Optional manual smoke check of a throwaway known breached string (`"password123"`) against live `api.pwnedpasswords.com` from the Security page during Job 3 laptop verification.
