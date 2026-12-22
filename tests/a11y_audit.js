// M9 9.3: Prometheus's own small accessibility audit (test-only, MIT, no outside code). It checks the parts of WCAG 2.2
// level A/AA that a script can check honestly. What it can't judge (meaning, reading order, screen-reader speech) is
// left to the NVDA pass on the laptop (docs/m9/ANTIGRAVITY_PROMPTS.md). Returns a list of {rule, where, text}.
() => {
  const out = [];
  const where = (el) => {
    let s = el.localName;
    if (el.id) s += "#" + el.id;
    const c = (el.getAttribute("class") || "").trim().split(/\s+/).filter(Boolean).slice(0, 2).join(".");
    if (c) s += "." + c;
    return s;
  };
  const add = (rule, el, text) => out.push({ rule, where: where(el), text: (text || "").slice(0, 80) });
  const visible = (el) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && !el.closest("[hidden]");
  };
  const text = (el) => (el.textContent || "").replace(/\s+/g, " ").trim();
  const labelledBy = (el) => (el.getAttribute("aria-labelledby") || "").split(/\s+/).map((i) => document.getElementById(i)).filter(Boolean).map(text).join(" ").trim();
  function name(el) {
    const al = (el.getAttribute("aria-label") || "").trim();
    if (al) return al;
    const lb = labelledBy(el);
    if (lb) return lb;
    if (el.labels && el.labels.length) { const t = Array.from(el.labels).map(text).join(" ").trim(); if (t) return t; }
    if (el.closest("label") && text(el.closest("label"))) return text(el.closest("label"));
    const t = text(el);
    if (t) return t;
    const img = el.querySelector("img[alt]"); if (img && img.alt.trim()) return img.alt.trim();
    const sr = el.querySelector(".sr"); if (sr && text(sr)) return text(sr);
    const ti = (el.getAttribute("title") || "").trim();
    if (ti) return ti;
    if (el.localName === "input" && ["submit", "button", "reset"].includes(el.type) && el.value) return el.value;
    return "";
  }

  // page level
  if (!document.documentElement.lang) add("html-lang", document.documentElement, "");
  if (!document.title.trim()) add("page-title", document.documentElement, "");
  if (!document.querySelector("main, [role=main]")) add("landmark-main", document.body, "");
  const vp = document.querySelector("meta[name=viewport]");
  if (vp && /user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b/i.test(vp.content)) add("zoom-blocked", vp, vp.content);
  const h1s = Array.from(document.querySelectorAll("h1")).filter((h) => !h.closest("[hidden]"));
  if (h1s.length === 0) add("heading-h1", document.body, "no h1");
  // duplicate ids
  const seen = new Map();
  document.querySelectorAll("[id]").forEach((el) => { seen.set(el.id, (seen.get(el.id) || 0) + 1); });
  seen.forEach((n, id) => { if (n > 1) out.push({ rule: "duplicate-id", where: "#" + id, text: n + " elements" }); });
  // aria references that point nowhere
  document.querySelectorAll("[aria-controls],[aria-labelledby],[aria-describedby]").forEach((el) => {
    ["aria-controls", "aria-labelledby", "aria-describedby"].forEach((a) => {
      (el.getAttribute(a) || "").split(/\s+/).filter(Boolean).forEach((id) => { if (!document.getElementById(id)) add("aria-broken-ref", el, a + "=" + id); });
    });
  });
  // images
  document.querySelectorAll("img").forEach((el) => {
    if (!visible(el)) return;
    if (el.getAttribute("alt") === null && el.getAttribute("role") !== "presentation" && el.getAttribute("aria-hidden") !== "true") add("img-alt", el, el.src.slice(-40));
  });
  document.querySelectorAll("svg").forEach((el) => {
    if (!visible(el) || el.closest("[aria-hidden=true]") || el.getAttribute("aria-hidden") === "true") return;
    if (el.closest("button, a, [role=button]")) return;                  // named by its button
    if (!(el.getAttribute("role") === "img" && (el.getAttribute("aria-label") || el.querySelector("title")))) {
      if (!el.getAttribute("aria-label") && !el.querySelector("title")) add("svg-hidden-or-named", el.parentElement || el, el.outerHTML.slice(0, 60));
    }
  });
  // controls with no name
  document.querySelectorAll("button, a[href], [role=button], [role=tab], [role=menuitem], summary, input:not([type=hidden]), select, textarea").forEach((el) => {
    if (!visible(el)) return;
    if (!name(el)) add(el.matches("input, select, textarea") ? "form-label" : "control-name", el, el.outerHTML.slice(0, 90));
  });
  // focusable things inside aria-hidden
  document.querySelectorAll("[aria-hidden=true]").forEach((h) => {
    h.querySelectorAll("a[href], button, input, select, textarea, [tabindex]").forEach((el) => {
      if (el.getAttribute("tabindex") === "-1" || el.disabled) return;
      if (visible(el)) add("aria-hidden-focusable", el, "");
    });
  });
  // positive tabindex
  document.querySelectorAll("[tabindex]").forEach((el) => { if (parseInt(el.getAttribute("tabindex"), 10) > 0) add("tabindex-positive", el, ""); });
  // things that act like buttons but can't be reached by keyboard
  document.querySelectorAll("div[onclick], span[onclick], li[onclick], [data-act]:not(button):not(a):not(input):not(select)").forEach((el) => {
    if (!visible(el)) return;
    if (el.tabIndex < 0 && !el.hasAttribute("role")) add("click-without-keyboard", el, text(el));
  });
  // roles that need things
  document.querySelectorAll("[role=tablist]").forEach((tl) => { if (!tl.querySelector("[role=tab]")) add("tablist-empty", tl, ""); });
  document.querySelectorAll("[role=dialog]:not([hidden])").forEach((d) => { if (visible(d) && !name(d)) add("dialog-name", d, ""); });
  // table headers
  document.querySelectorAll("table").forEach((t) => { if (visible(t) && !t.querySelector("th")) add("table-header", t, ""); });

  // colour contrast (text only): the real colours after blending, against the nearest solid background
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const over = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  function backdrop(el) {
    let layers = [], node = el;
    while (node && node.nodeType === 1) {
      const cs = getComputedStyle(node);
      if (cs.backgroundImage && cs.backgroundImage !== "none") return null;     // gradients/images: can't be judged here
      const bg = parse(cs.backgroundColor);
      if (bg && bg.a > 0) { layers.push(bg); if (bg.a >= 1) break; }
      node = node.parentElement;
    }
    let base = { r: 11, g: 11, b: 16, a: 1 };                                  // the page's #0B0B10
    for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base);
    return base;
  }
  let unjudged = 0;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const done = new Set();
  let n;
  while ((n = walker.nextNode())) {
    const el = n.parentElement;
    if (!el || done.has(el) || !n.textContent.trim() || !visible(el)) continue;
    if (el.closest("script, style, [aria-hidden=true], .sr, option, canvas, svg")) continue;
    if (el.disabled || el.closest(":disabled")) continue;                      // disabled controls are exempt
    done.add(el);
    const cs = getComputedStyle(el);
        const fg0 = parse(cs.color); if (!fg0) continue;
    { let q = el, hidden = false; while (q && q.nodeType === 1) { if (parseFloat(getComputedStyle(q).opacity) === 0) { hidden = true; break; } q = q.parentElement; } if (hidden) continue; }   // shown only on hover or focus
    const bg = backdrop(el);
    if (!bg) { unjudged++; continue; }
    let op = 1, p = el; while (p && p.nodeType === 1) { op *= parseFloat(getComputedStyle(p).opacity); p = p.parentElement; }
    const fg = over({ ...fg0, a: fg0.a * op }, bg);
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    const large = size >= 24 || (size >= 18.66 && bold);
    const r = ratio(fg, bg);
    if (r < (large ? 3 : 4.5)) add("contrast", el, r.toFixed(2) + ":1 " + text(el).slice(0, 30));
  }
  out.push({ rule: "_info", where: "contrast-unjudged", text: String(unjudged) });

  // target size, WCAG 2.2 AA 2.5.8: at least 24 x 24 CSS pixels (links inside sentences are exempt)
  document.querySelectorAll("button, [role=button], [role=tab], input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=range]), select, summary, a.chip, a.pill, a[role=menuitem], [role=menuitem]").forEach((el) => {
    if (!visible(el) || el.disabled) return;
    const r = el.getBoundingClientRect();
    if (r.width < 24 || r.height < 24) add("target-size", el, Math.round(r.width) + "x" + Math.round(r.height) + " " + el.outerHTML.slice(0, 80));
  });
  return out;
}
