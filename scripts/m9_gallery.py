"""M9 9.5: screenshots of every page, laptop size and phone size, with pretend (made-up) data, plus one gallery page.

    python scripts/m9_gallery.py --out gallery            # needs: pip install -e ".[browser]" ; playwright install chromium
    python scripts/m9_gallery.py --out gallery --browser "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"

Nothing real is shown: it uses its own empty data folder (a temporary one, deleted at the end), a stand-in AI and
invented chats, tasks and memories. It never touches your real Prometheus data. Open <out>/index.html afterwards.
The pictures show how the pages look on THIS computer's fonts: run it on the laptop for the real look.
"""
from __future__ import annotations

import argparse
import html
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

SIZES = {"laptop": {"width": 1366, "height": 768}, "phone": {"width": 390, "height": 844}}
PAGES = [("Home", "/"), ("Chat", "/c/{chat}"), ("Agents", "/v3/agents"), ("Skills", "/v3/skills"),
         ("Tasks", "/v3/tasks"), ("A task", "/v3/tasks/{task}"), ("Projects", "/v3/projects"),
         ("Memory", "/v3/memory"), ("Automations", "/v3/automations"), ("Research", "/v3/research"),
         ("Approvals", "/v3/approvals"), ("Chats", "/v3/chats"), ("System: overview", "/v3/system"),
         ("System: health", "/v3/system?tab=health"), ("System: devices", "/v3/system?tab=devices"),
         ("System: activity", "/v3/system?tab=activity"), ("Settings", "/settings"),
         ("Connections", "/v3/connections"), ("Phone", "/phone")]
PASSWORD = "gallery password 123"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def build(tmp: Path):
    os.environ["PROMETHEUS_HOME"] = str(tmp / "data")
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "home")
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    from prometheus.app import build_services
    from prometheus.auth import hash_password
    from prometheus.config import Settings
    from prometheus.models.fake import FakeProvider

    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "A stand-in answer for the gallery."}', name="fake")
    settings = Settings(password_hash=hash_password(PASSWORD),
                        routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]})
    services = build_services(settings, providers={"fake": fake}, home=tmp / "home")
    st = services.store
    chat = st.create_chat("Plan my exam week")
    st.add_message(chat, "user", "Plan my exam week: physics on Monday, maths on Wednesday.")
    tid = st.create_task(chat, "Plan my exam week")
    sid = st.add_step(tid, "exams", "Make a revision timetable", {"days": 5})
    st.finish_step(sid, "done", "Made a 5-day timetable")
    st.set_task_status(tid, "done", "Here is your week: Monday physics, Tuesday rest, Wednesday maths.")
    st.add_message(chat, "assistant", "Here is your week:\n\n| Day | Plan |\n|---|---|\n| Mon | Physics |\n| Wed | Maths |", "fake")
    other = st.create_chat("Sort my Downloads")
    st.add_message(other, "user", "sort my downloads")
    st.add_message(other, "assistant", "Done: 12 files sorted.", "fake")
    st.add_memory("My physics exam is on 12 March", source="chat")
    st.add_memory("I like short answers", source="chat")
    services.approvals.register("gallery", lambda p: "ok")
    services.approvals.request("gallery", "Move 3 old files to the Recycle Bin", {})
    return services, chat, tid


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="gallery")
    ap.add_argument("--browser", default=os.environ.get("PROMETHEUS_CHROMIUM", ""))
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    import uvicorn
    from playwright.sync_api import sync_playwright

    from prometheus.server import create_app

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        services, chat, task = build(Path(t))
        port = free_port()
        server = uvicorn.Server(uvicorn.Config(create_app(services), host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        base = f"http://127.0.0.1:{port}"
        shots = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.browser) if args.browser else pw.chromium.launch()
            for size, view in SIZES.items():
                phone = size == "phone"
                ctx = browser.new_context(viewport=view, device_scale_factor=2 if phone else 1, has_touch=phone, is_mobile=phone)
                page = ctx.new_page()
                page.goto(base + "/login")
                page.fill("input[type=password]", PASSWORD)
                page.keyboard.press("Enter")
                page.wait_for_url(lambda u: "/login" not in u, timeout=15000)
                for name, path in PAGES:
                    resp = page.goto(base + path.format(chat=chat, task=task))
                    page.wait_for_timeout(700)
                    file = f"{size}-{len(shots) % len(PAGES) + 1:02d}-{''.join(c if c.isalnum() else '-' for c in name.lower())}.png"
                    page.screenshot(path=str(out / file), full_page=False)
                    shots.append((size, name, file, resp.status if resp else 0))
                ctx.close()
            browser.close()
        server.should_exit = True
    rows = []
    for size in SIZES:
        cells = "".join(f'<figure><a href="{f}"><img src="{f}" alt="{html.escape(n)} ({size})" loading="lazy"></a>'
                        f"<figcaption>{html.escape(n)}{' — HTTP ' + str(code) if code != 200 else ''}</figcaption></figure>"
                        for s, n, f, code in shots if s == size)
        rows.append(f"<h2>{size.title()}</h2><div class='grid {size}'>{cells}</div>")
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Prometheus gallery</title><style>body{background:#0B0B10;color:#F4F1ED;"
        "font:16px system-ui;margin:24px}.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(340px,1fr))}"
        ".grid.phone{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}img{width:100%;border:1px solid #333;border-radius:8px}"
        "figure{margin:0}figcaption{color:#AAA5A0;padding:4px 0}a{color:#FFC06A}</style>"
        "<h1>Prometheus: every page, laptop and phone</h1><p>Made-up data. Fonts are those of the computer that made it.</p>"
        + "".join(rows), encoding="utf-8")
    bad = [s for s in shots if s[3] != 200]
    print(f"{len(shots)} screenshots in {out}; open {out / 'index.html'}")
    if bad:
        print("Pages that did not answer 200:", ", ".join(f"{s[1]} ({s[0]}) {s[3]}" for s in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
