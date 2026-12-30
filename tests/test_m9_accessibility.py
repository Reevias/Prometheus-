"""M9 9.3: automatic accessibility checks on every page, at laptop and phone size, in a real browser.

Uses Prometheus's own small audit (tests/a11y_audit.js), not outside code: the well-known axe-core is MPL-2.0 and
AGENTS.md wants the owner's sign-off for anything beyond MIT/Apache/BSD/ISC. What a script can't judge (does it make
sense read aloud, is the order natural) is left to the NVDA pass on the laptop; this file never claims that.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_v3_clickthrough import PASSWORD, browser, live  # noqa: F401  (fixtures)

AUDIT = (Path(__file__).parent / "a11y_audit.js").read_text(encoding="utf-8")
SIZES = {"laptop": {"width": 1280, "height": 800}, "phone": {"width": 390, "height": 844}}
PAGES = ["/", "/v3/tasks", "/v3/agents", "/v3/skills", "/v3/projects", "/v3/memory", "/v3/automations", "/v3/research",
         "/v3/approvals", "/v3/chats", "/v3/system", "/v3/system?tab=health", "/v3/system?tab=devices",
         "/v3/system?tab=activity", "/settings", "/v3/connections", "/v3/abilities", "/v3/candidates",
         "/v3/automations/new", "/phone", "/v3/projects/1", "/v3/skills/{skill}", "/c/{chat}"]
# Findings the owner has accepted as known limits (each one explained). Empty on purpose: fix, don't hide.
ACCEPTED: set[tuple[str, str]] = set()


def login(page, base):
    page.goto(base + "/login")
    page.fill("input[type=password]", PASSWORD)
    page.keyboard.press("Enter")
    page.wait_for_url(lambda u: "/login" not in u, timeout=10000)


def audit_pages(browser, live, size):
    base, chat = live
    phone = size == "phone"
    ctx = browser.new_context(viewport=SIZES[size], has_touch=phone, is_mobile=phone)
    page = ctx.new_page()
    login(page, base)
    found = {}
    for path in PAGES:
        url = path.format(chat=chat, skill="web-research")
        resp = page.goto(base + url)
        if resp is None or resp.status >= 400:
            continue                                   # a page that doesn't exist in this fixture isn't judged
        page.wait_for_timeout(300)
        found[path] = [f for f in page.evaluate(AUDIT) if f["rule"] != "_info"
                       and (f["rule"], f["where"]) not in ACCEPTED]
    ctx.close()
    return found


@pytest.mark.parametrize("size", ["laptop", "phone"])
def test_no_page_has_an_accessibility_problem_the_script_can_find(browser, live, size):
    found = audit_pages(browser, live, size)
    assert found, "no page was audited"
    bad = {p: f for p, f in found.items() if f}
    lines = [f"{p}: " + "; ".join(sorted({f"{x['rule']} {x['where']} {x['text']}".strip() for x in f}))[:600]
             for p, f in bad.items()]
    assert not bad, "\n".join(lines)


# ---- keyboard, focus, motion, reflow ---------------------------------------------------------------------------------
def signed_in(browser, live, size="laptop", **ctx):
    base, chat = live
    c = browser.new_context(viewport=SIZES[size], **ctx)
    page = c.new_page()
    login(page, base)
    return c, page, base, chat


FOCUS_LOOK = """() => { const el = document.activeElement; if (!el || el === document.body) return null;
  const ring = (e) => { const c = getComputedStyle(e); return (c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0) || (c.boxShadow && c.boxShadow !== 'none'); };
  const cs = getComputedStyle(el); let o = ring(el), sh = false, bd = el.matches(':focus-visible');
  if (!o) { for (let p = el.parentElement, n = 0; p && n < 3; p = p.parentElement, n++) if (p.matches(':focus-within') && getComputedStyle(p).outlineStyle !== 'none' && parseFloat(getComputedStyle(p).outlineWidth) > 0) { o = true; break; } }   // a frame round the field
  return {tag: el.localName + (el.id ? '#' + el.id : '') + (el.className && el.className.baseVal === undefined ? '.' + String(el.className).split(' ')[0] : ''),
          seen: o || sh, fv: bd, ring: cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor, shadow: cs.boxShadow.slice(0, 60)}; }"""


def test_the_first_tab_stop_is_a_skip_link_that_jumps_to_the_page(browser, live):
    c, page, base, chat = signed_in(browser, live)
    page.goto(base + "/v3/tasks")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip-link"
    assert page.evaluate("document.activeElement.getBoundingClientRect().top") >= 0       # visible while focused
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main"
    c.close()


@pytest.mark.parametrize("path", ["/", "/v3/tasks", "/settings", "/v3/approvals", "/v3/system?tab=health", "/c/{chat}"])
def test_every_tab_stop_shows_where_the_focus_is(browser, live, path):
    c, page, base, chat = signed_in(browser, live)
    page.goto(base + path.format(chat=chat))
    page.wait_for_timeout(300)
    unseen = []
    for _ in range(45):                                         # the first 45 stops of each page
        page.keyboard.press("Tab")
        look = page.evaluate(FOCUS_LOOK)
        if look and not look["seen"]:
            unseen.append(f"{look['tag']} ring={look['ring']} shadow={look['shadow']}")
    c.close()
    assert not unseen, "focus is invisible on: " + "; ".join(sorted(set(unseen)))


def test_the_slash_list_works_by_keyboard_and_tells_assistive_technology(browser, live):
    c, page, base, chat = signed_in(browser, live)
    page.goto(base + "/")
    box = page.locator("#command-input")
    box.focus()
    assert box.get_attribute("aria-expanded") == "false"
    page.keyboard.type("/")
    page.wait_for_selector("#slash:not([hidden])")
    assert box.get_attribute("aria-expanded") == "true" and box.get_attribute("aria-controls") == "slash"
    first = box.get_attribute("aria-activedescendant")
    assert first and page.locator("#" + first).get_attribute("aria-selected") == "true"
    page.keyboard.press("ArrowDown")
    second = box.get_attribute("aria-activedescendant")
    assert second and second != first
    page.keyboard.press("Escape")
    assert box.get_attribute("aria-expanded") == "false" and box.get_attribute("aria-activedescendant") is None
    assert page.evaluate("document.activeElement.id") == "command-input"                 # focus stays where the typing is
    c.close()


def test_search_everything_opens_with_ctrl_k_takes_focus_and_closes_with_escape(browser, live):
    c, page, base, chat = signed_in(browser, live)
    page.goto(base + "/v3/tasks")
    page.keyboard.press("Control+k")
    page.wait_for_selector("#palette:not([hidden])")
    assert page.evaluate("document.activeElement.id") == "palette-input"
    page.keyboard.press("ArrowDown")
    assert page.locator("#palette-input").get_attribute("aria-activedescendant")
    page.keyboard.press("Escape")
    assert page.evaluate("document.getElementById('palette').hidden") is True
    c.close()


def test_with_reduce_motion_nothing_keeps_moving(browser, live):
    c, page, base, chat = signed_in(browser, live, reduced_motion="reduce")
    for path in ("/", "/v3/tasks", "/c/{chat}"):
        page.goto(base + path.format(chat=chat))
        page.wait_for_timeout(500)
        running = page.evaluate("""() => document.getAnimations().filter(a => a.playState === 'running'
            && (a.effect.getComputedTiming().iterations === Infinity)).map(a => a.animationName || a.id || 'animation')""")
        assert running == [], f"{path} still animates: {running}"
    c.close()


def test_the_sphere_does_not_animate_when_the_computer_asks_for_less_motion(browser, live):
    c, page, base, chat = signed_in(browser, live, reduced_motion="reduce")
    page.goto(base + "/")
    page.wait_for_timeout(300)
    a = page.evaluate("document.getElementById('hero-sphere').toDataURL()")
    page.wait_for_timeout(900)
    b = page.evaluate("document.getElementById('hero-sphere').toDataURL()")
    assert a == b, "the orbital core is still moving with reduce-motion on"
    c.close()


@pytest.mark.parametrize("path", ["/", "/v3/tasks", "/v3/agents", "/v3/memory", "/v3/approvals", "/v3/system", "/settings", "/c/{chat}"])
def test_pages_reflow_at_320_pixels_without_sideways_scrolling(browser, live, path):
    base, chat = live
    c = browser.new_context(viewport={"width": 320, "height": 700}, has_touch=True, is_mobile=True)
    page = c.new_page()
    login(page, base)
    page.goto(base + path.format(chat=chat))
    page.wait_for_timeout(400)
    over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    c.close()
    assert over <= 1, f"{path} is {over}px wider than a 320px screen"


def test_text_can_be_made_bigger_and_the_page_still_works(browser, live):
    c, page, base, chat = signed_in(browser, live)
    page.goto(base + "/v3/tasks")
    page.add_style_tag(content="html { font-size: 30px !important; }")          # twice the normal 15px
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    c.close()
