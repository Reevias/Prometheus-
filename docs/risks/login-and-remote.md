# Login, phone, cloud copy, webhook

## R-18 Some settings still need no password again — **Medium** · owner's list
- **What could happen:** a stolen browser cookie can still change the spending cap or turn auto-update on.
- **Protects you today:** the owner's list (Resume, access from other devices, new MCP key, webhook, pairing code,
  paid AI without asking, disconnecting GitHub/Google, risky approvals) needs the password since 4 Dec.
- **Decision:** these two were not on your list; tell me if they should be.

## R-21 A remembered device's cookie works for 30 days if stolen with the device — **Medium** · leftover of 7.6
- Details and the other 7.6 leftovers: `docs/missing.md` → "Remember this device (M7 7.6) — leftover risks".

## R-22 The phone's confirm is the same key holder — **Medium** · 7.1
- See R-8: the phone's own "yes" step comes from the same phone key, so it proves nothing more than the key.

## Closed

### R-17 Behind the cloud copy's proxy, "this laptop only" means nothing — **High** · bug
- **What could happen:** `/api/sync`, `/api/notify`, `/api/laptop-jobs` and `/api/mcp` accept only requests from
  this machine, but behind the cloud copy's proxy every request looks like it comes from this machine. They still need
  their own key, so the key is the only protection there (F24, second half).
- **Would close it:** those routes refuse any request that came through the proxy.
- **Closed 7 Dec (round 4, A35): a request through the proxy counts only from this machine or a Tailscale address; test `test_a35_lan_rejected_and_local_routes_reject_proxied_requests`.**

### R-23 Some GET pages change things — **Low** · bug
- `/push/key` and `/voice/preview` do something on a plain page load (F28 leftover); a link could trigger them.
- **Closed 8 Dec (reviewer, Q10, 7c7349f): `/push/key` and `/voice/preview` are POST with the CSRF check.**

### R-20 `prometheus init` changes the password without the old one — **Medium** · bug
- **What could happen:** anyone at a terminal on the laptop can set a new password, and nothing is recorded; a
  browser session already open survives until it expires (up to 12 hours) (F29).
- **Protects you today:** remembered devices are logged out at once when the password changes (7.6).
- **Partly fixed 8 Dec 2026 (Q9, reviewer):** `prometheus init` now needs the current password (or `--reset`, which says what it does) and every change is recorded. Still open: a browser session already open stays logged in until it expires (up to 12 hours).
- **Closed 8 Dec (reviewer, Q9 + Q41, 94781f1): the old password is needed (or --reset), every change is recorded, the new password works at once and open sessions end.**

### R-19 The webhook token isn't in the key store — **Low** · 7.2
- **What could happen:** it sits in `settings.json` (and can sit in a URL), not with the other keys (F28 leftover).
- **Would close it:** it moves with the keys to Windows Credential Manager in 7.2.
- **Closed 8 Dec (reviewer): the token is kept as WEBHOOK_TOKEN with the other keys (Windows Credential Manager on the laptop); an old one in settings.json moves there at the next start; tests `test_r19_*`.**
