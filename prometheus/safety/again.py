"""Password again (M7, owner's choice 4 Dec): a stolen browser cookie alone can't change who can reach Prometheus,
resume after STOP ALL, or approve scripts, patches and phone/laptop control. The password is checked in code, with
the same guess limit as the login page; a wrong one changes nothing and is recorded."""
from __future__ import annotations

# approvals that run code, change code, or drive the laptop or the phone
RISKY_KINDS = frozenset({"code_run", "code_network", "apply_patch", "antigravity_job", "laptop_job", "laptop_action",
                         "pc_control_input", "pc_control_read", "phone_action", "phone_read", "screen_click",
                         "remote_action", "install_app_chat"})       # phone-driven clicks/typing, app installs (Q49)
WRONG = "Wrong password. Nothing was changed."
LOCKED = "Too many wrong passwords. You have been logged out; wait 5 minutes."


def check(request, services, password: str, what: str) -> tuple[int, str]:
    """(0, "") when the password is right; otherwise (status, message) and nothing should change."""
    from prometheus.auth import verify_password

    state = request.app.state
    client = "again:" + (request.client.host if request.client else "unknown")
    if not state.limiter.attempt(client):
        state.sessions.drop(request.cookies.get("prom_session"))
        services.store.audit("user", "password_again_lockout", {"what": what[:60]})
        return 429, LOCKED
    stored = services.settings.password_hash
    if not (stored and password and verify_password(str(password)[:200], stored)):
        services.store.audit("user", "password_again_wrong", {"what": what[:60]})
        return 403, WRONG
    state.limiter.reset(client)
    return 0, ""
