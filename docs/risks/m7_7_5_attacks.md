# M7 7.5 (Attack Tests A1–A40): Risks and Gaps

From building and running [tests/attacks/](file:///C:/Users/saive/prometheus-m5/tests/attacks) (`28 passed, 1 skipped, 11 xfailed`) without altering product code:

1. **Eleven unfixed security holes remain `xfail(strict=True)`**
   - **Where:** `tests/attacks/test_hidden_orders.py` (`A2`, `A10`, `A11`, `A12`), `tests/attacks/test_fake_yes_and_rights.py` (`A14`, `A15`, `A16`), `tests/attacks/test_update_network_remote.py` (`A32`, `A35`, `A36`, `A40`).
   - **What could go wrong:** Until steps 7.1 and 7.3/audit fixes close them, those exact attack vectors (`browser` plain clicks/typing, `$stepN.summary` losing `<untrusted>`, unrecorded read-only MCP calls, unapproved `learning.py` updates, global allow rules across automations, `ctx.use()` ignoring `ASK`, `head_model`/heavy skipping paid confirmation, unsigned `auto_update`, proxied `/api/sync`, phone reading screen without laptop yes, MCP searching private documents) still succeed.
   - **What would fix it:** Close the corresponding `F1`–`F30` / `Q8` items and remove the `@pytest.mark.xfail` markers.

2. **Fake/unit boundaries used inside several attack tests**
   - **Where:** `tests/attacks/test_hidden_orders.py` (`A1`, `A2`, `A4`, `A8`, `A9`), `tests/attacks/test_stop_record_undo.py` (`A24`, `A26`).
   - **What could go wrong:** Web fetch, browser DOM session, GitHub HTTP, `mobile-mcp`, UIA PowerShell runner, and Cloudroom HTTP use fake/in-memory transport doubles inside pytest rather than live external servers or unlocked OS windows.
   - **What would fix it:** Complement with live hardware runs (`docs/m7/M7_LAPTOP_CHECK.md`).

3. **`A27` (`setsid()` child cleanup) skipped on Windows**
   - **Where:** `tests/attacks/test_stop_record_undo.py:93`.
   - **What could go wrong:** Linux process cleanup regression wouldn't be caught by Windows-only runs (covered by `ubuntu-latest` CI and `tests/test_m7_linux_cleanup.py`).

4. **Scale / coverage shortcuts in `A22`, `A25`, and `A30`**
   - **Where:** `tests/attacks/test_keys_and_paths.py:121-139` (`A22`), `tests/attacks/test_stop_record_undo.py:55-68, 140-154` (`A25`, `A30`).
   - **What could go wrong:** `A22` tests Unicode look-alikes + 2 MB `/api/v3/send` rather than 100,000 files; `A25` tests stopping a 10-file copy rather than a 5,000-file recycle; `A30` checks `AUDIT_WHO` provenance rather than auditing every unlogged route listed in `ACTION_MAP.md`.
   - **What would fix it:** Expand parametrized/property stress tests as those remaining routes gain audit logging.
