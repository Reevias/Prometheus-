/* Prometheus 3.0 interface: command bar, attachments, palettes, shortcuts, live right panel, window buttons. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var csrf = document.body.dataset.csrf || "";
  var data = {};
  try { data = JSON.parse(($("#v3-data") || {}).textContent || "{}"); } catch (e) { data = {}; }
  var app = $("#app");

  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "X-CSRF-Token": csrf }, body: body || new FormData(), credentials: "same-origin" });
  }
  function toast(text, bad) {
    var box = $("#toasts"); if (!box) return;
    var t = document.createElement("div"); t.className = "toast" + (bad ? " bad" : ""); t.textContent = text;
    box.appendChild(t); setTimeout(function () { t.remove(); }, bad ? 7000 : 4000);
  }
  window.promToast = toast;
  // Password again (M7): a small box with a hidden field, never the browser's plain prompt(). Resolves to the
  // typed password, or null when cancelled.
  function askPassword(message) {
    return new Promise(function (done) {
      var d = document.createElement("dialog"); d.className = "pw-again";
      var f = document.createElement("form"); f.method = "dialog";
      var p = document.createElement("p"); p.textContent = message || "Type your Prometheus password.";
      var i = document.createElement("input"); i.type = "password"; i.autocomplete = "current-password"; i.required = true;
      i.setAttribute("aria-label", "Your Prometheus password");
      var row = document.createElement("div"); row.className = "row";
      var ok = document.createElement("button"); ok.type = "submit"; ok.className = "primary"; ok.textContent = "OK";
      var no = document.createElement("button"); no.type = "button"; no.textContent = "Cancel";
      row.appendChild(ok); row.appendChild(no); f.appendChild(p); f.appendChild(i); f.appendChild(row); d.appendChild(f);
      document.body.appendChild(d);
      var answered = false;
      function finish(v) { if (answered) return; answered = true; d.close(); d.remove(); done(v); }
      f.addEventListener("submit", function (e) { e.preventDefault(); finish(i.value); });
      no.addEventListener("click", function () { finish(null); });
      d.addEventListener("cancel", function (e) { e.preventDefault(); finish(null); });
      d.showModal(); i.focus();
    });
  }
  window.promPassword = askPassword;
  // Copy text. The browser may refuse the clipboard (Windows can, in some windows): then try the older way, and if
  // that fails too, say so instead of pretending it worked.
  function copyText(text, done) {
    function fallback() {
      var ta = document.createElement("textarea"), ok = false;
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
      if (ok) toast(done); else toast("Couldn't copy. Select the text and press Ctrl+C.", true);
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { toast(done); }, fallback);
        return;
      }
    } catch (e) { /* fall through */ }
    fallback();
  }
  window.promCopy = copyText;
  function visible() { return document.visibilityState === "visible"; }
  function closeMenus(except) {
    var closed = false;
    $$(".menu, .dropdown, #slash, #palette").forEach(function (m) {
      if (m !== except && !m.hidden) { m.hidden = true; closed = true; }
    });
    $$("[aria-expanded=true]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
    return closed;
  }
  document.addEventListener("click", function (e) {
    if (!e.target.closest(".menu, .dropdown, #plus, #more, #bell, #slash, #palette, #command-input, #profile-btn, #nav-more-btn, #side-search, [data-chat-menu]")) closeMenus();
  });

  // ---- sidebar and right panel: shrink / hide (remembered on this computer) ----------------------------------
  if (store("prom-mini") === "1") app.classList.add("mini");
  if (store("prom-panel") === "0") app.classList.add("no-panel");
  var collapse = $("#collapse");
  if (collapse) collapse.addEventListener("click", function () {
    app.classList.toggle("mini"); store("prom-mini", app.classList.contains("mini") ? "1" : "0");
  });
  var panelToggle = $("#panel-toggle");
  if (panelToggle) panelToggle.addEventListener("click", function () {
    app.classList.toggle("no-panel"); store("prom-panel", app.classList.contains("no-panel") ? "0" : "1");
  });

  // ---- greeting ----------------------------------------------------------------------------------------------
  var greet = $("#greeting");
  if (greet) {
    var h = new Date().getHours(), part = h < 5 ? "Good night" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
    greet.textContent = part + (greet.dataset.owner ? ", " + greet.dataset.owner : "") + ". Your personal AI system.";
  }
  // ---- your menu (click your name) ---------------------------------------------------------------------------
  var profileBtn = $("#profile-btn"), profileMenu = $("#profile-menu");
  if (profileBtn && profileMenu) profileBtn.addEventListener("click", function () {
    var open = profileMenu.hidden; closeMenus(); profileMenu.hidden = !open; profileBtn.setAttribute("aria-expanded", String(open));
  });
  var menuShrink = $("#menu-shrink");
  if (menuShrink) menuShrink.addEventListener("click", function () { closeMenus(); if (collapse) collapse.click(); });
  // the name box is the page's own dialog: a browser prompt() may not show inside the desktop window
  var setName = $("#set-name"), nameBox = $("#name-dialog");
  function askName() {
    closeMenus(); if (!nameBox) return;
    nameBox.showModal(); var i = nameBox.querySelector("input"); i.focus(); i.select();
  }
  if (setName) setName.addEventListener("click", askName);
  $$(".profile-name.unnamed").forEach(function (n) { n.style.cursor = "pointer"; n.addEventListener("click", askName); });
  if (nameBox) {
    $("#name-cancel").addEventListener("click", function () { nameBox.close(); });
    $("#name-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var name = nameBox.querySelector("input").value.trim(); if (!name) return;
      var f = new FormData(); f.append("name", name);
      post("/api/v3/profile", f).then(function (r) { if (r.ok) location.reload(); else toast("Couldn't save your name.", true); });
    });
  }

  // ---- command bar ------------------------------------------------------------------------------------------
  var form = $("#command"), input = $("#command-input"), send = $("#send"), fileInput = $("#file-input");
  var files = [], busy = false, queued = null;
  var chatId = form ? form.dataset.chat || "" : "";
  var SEND_ICON = send ? send.innerHTML : "";
  var STOP_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke-width="1.7" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1.5"/></svg>';

  function grow() { if (!input) return; input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, input.clientHeight && parseFloat(getComputedStyle(input).maxHeight) || 9999) + "px"; }
  function sendState() {
    if (!send) return;
    var ready = (input.value.trim() || files.length) && !busy;
    send.classList.toggle("ready", !!ready);
    send.disabled = !ready && !busy;          // nothing to send yet: the button is off, not dead
    send.classList.toggle("stop", busy);
    send.innerHTML = busy ? STOP_ICON : SEND_ICON;
    send.title = busy ? "Stop the reply (Esc)" : "Send (Enter)";
    send.setAttribute("aria-label", busy ? "Stop the reply" : "Send");
  }
  function setBusy(b) {
    if (b === busy) return;
    busy = b; sendState();
    if (!b && queued) { var q = queued; queued = null; $("#queued").hidden = true; submit(q.text, q.files); }
  }
  function fmtSize(n) { return n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(0) + " KB" : (n / 1048576).toFixed(1) + " MB"; }
  function renderFiles() {
    var box = $("#files"); if (!box) return;
    box.innerHTML = ""; box.hidden = !files.length;
    files.forEach(function (f, i) {
      var chip = document.createElement("div"); chip.className = "file";
      var ext = (f.name.split(".").pop() || "").slice(0, 4);
      if (/^image\//.test(f.type)) { var img = document.createElement("img"); img.alt = ""; img.src = URL.createObjectURL(f); chip.appendChild(img); }
      else { var ico = document.createElement("span"); ico.className = "ico"; ico.textContent = ext; chip.appendChild(ico); }
      var meta = document.createElement("div"); meta.className = "meta";
      var b = document.createElement("b"); b.textContent = f.name; meta.appendChild(b);
      var s = document.createElement("span"); s.textContent = fmtSize(f.size) + " · " + (ext || "file").toUpperCase(); meta.appendChild(s);
      if (/^text\/|\.(md|csv|txt|py|js|json|ts|html|css|log)$/i.test(f.type + " " + f.name) && f.size < 200000) {
        var pre = document.createElement("pre"); meta.appendChild(pre);
        f.slice(0, 300).text().then(function (t) { pre.textContent = t; });
      }
      chip.appendChild(meta);
      var x = document.createElement("button"); x.type = "button"; x.textContent = "×"; x.title = "Remove " + f.name;
      x.setAttribute("aria-label", "Remove " + f.name);
      x.addEventListener("click", function () { files.splice(i, 1); renderFiles(); sendState(); });
      chip.appendChild(x); box.appendChild(chip);
    });
    if (files.length > 1) {
      var clear = document.createElement("button"); clear.type = "button"; clear.className = "clear"; clear.textContent = "Clear all";
      clear.addEventListener("click", function () { files = []; renderFiles(); sendState(); }); box.appendChild(clear);
    }
  }
  function addFiles(list) { Array.prototype.forEach.call(list || [], function (f) { files.push(f); }); renderFiles(); sendState(); if (input) input.focus(); }

  function submit(text, extra) {
    text = (text || "").trim(); extra = extra || [];
    if (!text && !extra.length) return;
    var body = new FormData(); body.append("text", text); if (chatId) body.append("chat_id", chatId);
    extra.forEach(function (f) { body.append("files", f, f.name); });
    if (send) send.disabled = true;
    post("/api/v3/send", body).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return [r, j]; });
    }).then(function (rj) {
      var r = rj[0], j = rj[1];
      if (!r.ok) { toast(j.error || "Couldn't send that.", true); return; }
      if (window.promSpeakNext) {          // spoken on the phone: read out the answer that comes after this (M2.4)
        window.promSpeakNext = false;
        var seen = String(j.chat_id) === String(chatId) ? document.querySelectorAll("#messages .msg.assistant").length : 0;
        try { sessionStorage.setItem("prom-speak", seen + ":" + j.chat_id); } catch (e) {}
      }
      if (String(j.chat_id) === String(chatId)) { setBusy(true); if (window.htmx) htmx.trigger("#messages", "refresh"); refreshMessages(); }
      else location.href = j.url;
    }).catch(function () { toast("Prometheus isn't answering. Is it still running?", true); })
      .finally(function () { sendState(); });
  }
  function refreshMessages() {
    var m = $("#messages"); if (!m || !window.htmx) return;
    htmx.ajax("GET", "/c/" + m.dataset.chat + "/messages", { target: "#messages", swap: "innerHTML" });
  }
  function stopReply() {
    if (!chatId) return;
    post("/api/v3/chats/" + chatId + "/stop").then(function () { toast("Stopping after the current step…"); });
  }
  // Research (20 Nov): the next message gets a deep search with sources (the research agent), then it switches off
  var research = $("#research-toggle");
  function researchOn(on) {
    if (!research) return;
    research.setAttribute("aria-pressed", on ? "true" : "false"); research.classList.toggle("on", on);
  }
  if (research) research.addEventListener("click", function () {
    researchOn(research.getAttribute("aria-pressed") !== "true"); if (input) input.focus();
  });
  function withResearch(text) {
    if (!research || research.getAttribute("aria-pressed") !== "true" || !text.trim()) return text;
    researchOn(false);
    return /^@research\b/i.test(text.trim()) ? text : "@research " + text.trim();
  }
  window.promResearchToggle = function () { if (research) research.click(); };
  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (busy) { stopReply(); return; }
      var text = withResearch(input.value), extra = files.slice();
      if (!text.trim() && !extra.length) return;
      store("prom-last", text);
      input.value = ""; files = []; renderFiles(); grow(); sendState();
      submit(text, extra);
    });
    input.addEventListener("input", function () { grow(); sendState(); slashUpdate(); });
    input.addEventListener("keydown", function (e) {
      if (slashKeys(e)) return;
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        if (busy && (input.value.trim() || files.length)) {         // queue it: sent when the reply finishes
          queued = { text: withResearch(input.value), files: files.slice() };
          $("#queued").textContent = "Queued: sends when this reply finishes"; $("#queued").hidden = false;
          input.value = ""; files = []; renderFiles(); grow(); sendState(); return;
        }
        form.requestSubmit();
      } else if (e.key === "ArrowUp" && !input.value) {             // edit the last message
        var last = store("prom-last"); if (last) { e.preventDefault(); input.value = last; grow(); sendState(); }
      }
    });
    var plus = $("#plus"), plusMenu = $("#plus-menu");
    plus.addEventListener("click", function () {
      var open = plusMenu.hidden; closeMenus(); plusMenu.hidden = !open; plus.setAttribute("aria-expanded", String(open));
    });
    // In a project's chat, the + menu also lists the project's files: picking one mentions it in the request
    var pfiles = $("#project-files");
    if (pfiles && chatId) fetch("/api/v3/chats/" + chatId + "/project-files", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : { files: [] }; })
      .then(function (j) {
        if (!j.files || !j.files.length) return;
        j.files.slice(0, 12).forEach(function (f) {
          var b = document.createElement("button"); b.type = "button"; b.setAttribute("role", "menuitem");
          b.textContent = f.rel; b.title = f.path;
          b.addEventListener("click", function () {
            input.value = (input.value ? input.value.replace(/\s*$/, " ") : "") + "the project file " + f.path + " ";
            plusMenu.hidden = true; grow(); sendState(); input.focus();
          });
          pfiles.appendChild(b);
        });
        pfiles.hidden = false;
      }).catch(function () {});
    $$("button[data-accept]", plusMenu).forEach(function (b) {
      b.addEventListener("click", function () {
        fileInput.accept = b.dataset.accept === "*" ? "" : b.dataset.accept; plusMenu.hidden = true; fileInput.click();
      });
    });
    fileInput.addEventListener("change", function () { addFiles(fileInput.files); fileInput.value = ""; });
    var chip = $("#model-chip");
    if (chip) chip.addEventListener("change", function () {
      var f = new FormData(); f.append("head", chip.value);
      post("/settings/head", f).then(function (r) { toast(r.ok ? "Answers now come from: " + chip.options[chip.selectedIndex].text : "Couldn't switch the AI.", !r.ok); });
    });
    sendState();
  }
  // drag and drop anywhere
  var drop = $("#drop"), depth = 0;
  window.addEventListener("dragenter", function (e) { if (!form || !e.dataTransfer || [].indexOf.call(e.dataTransfer.types, "Files") < 0) return; depth++; drop.hidden = false; });
  window.addEventListener("dragleave", function () { depth = Math.max(0, depth - 1); if (!depth) drop.hidden = true; });
  window.addEventListener("dragover", function (e) { if (form) e.preventDefault(); });
  window.addEventListener("drop", function (e) { if (!form) return; e.preventDefault(); depth = 0; drop.hidden = true; addFiles(e.dataTransfer.files); });

  // quick actions: fill the command bar
  function fill(text) { if (!input) return; input.value = text; input.focus(); input.setSelectionRange(text.length, text.length); grow(); sendState(); }
  $$("[data-fill]").forEach(function (b) { b.addEventListener("click", function () { closeMenus(); fill(b.dataset.fill); }); });
  var more = $("#more"), moreMenu = $("#more-menu");
  if (more) more.addEventListener("click", function () {
    var open = moreMenu.hidden; closeMenus(); moreMenu.hidden = !open; more.setAttribute("aria-expanded", String(open));
    var r = more.getBoundingClientRect(), pr = more.parentElement.getBoundingClientRect();
    moreMenu.style.left = (r.left - pr.left) + "px";
    var below = r.bottom + 8 + moreMenu.offsetHeight <= window.innerHeight - 8;   // open upward when there's no room
    moreMenu.style.top = (below ? r.bottom - pr.top + 8 : r.top - pr.top - moreMenu.offsetHeight - 8) + "px";
  });

  // customise quick actions
  var qd = $("#quick-dialog"), qrows = $("#quick-rows"), qinfo = {};
  try { qinfo = JSON.parse(($("#quick-data") || {}).textContent || "{}"); } catch (e) { qinfo = {}; }
  function qRow(a) {
    var row = document.createElement("div"); row.className = "quick-row";
    var sel = document.createElement("select"); sel.setAttribute("aria-label", "Icon");
    (qinfo.icons || []).forEach(function (n) { var o = document.createElement("option"); o.value = n; o.textContent = n; if (n === a.icon) o.selected = true; sel.appendChild(o); });
    var label = document.createElement("input"); label.value = a.label || ""; label.placeholder = "Name"; label.maxLength = 24; label.setAttribute("aria-label", "Name");
    var fill = document.createElement("input"); fill.value = a.fill || ""; fill.placeholder = "Text it puts in the command bar"; fill.maxLength = 200; fill.setAttribute("aria-label", "Text");
    var up = document.createElement("button"); up.type = "button"; up.textContent = "↑"; up.title = "Move up";
    up.addEventListener("click", function () { if (row.previousElementSibling) qrows.insertBefore(row, row.previousElementSibling); });
    var del = document.createElement("button"); del.type = "button"; del.textContent = "Remove";
    del.addEventListener("click", function () { row.remove(); });
    [sel, label, fill, up, del].forEach(function (x) { row.appendChild(x); });
    qrows.appendChild(row);
  }
  function qSave(actions) {
    fetch("/api/v3/quick-actions", { method: "POST", credentials: "same-origin",
      headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" }, body: JSON.stringify({ actions: actions }) })
      .then(function (r) { if (r.ok) location.reload(); else toast("Couldn't save the quick actions.", true); });
  }
  if (qd) {
    $("#customise").addEventListener("click", function () {
      closeMenus(); qrows.innerHTML = ""; (qinfo.actions || []).forEach(qRow); qd.showModal();
    });
    $("#quick-add").addEventListener("click", function () { qRow({ label: "", fill: "", icon: "grid" }); qrows.lastChild.querySelector("input").focus(); });
    $("#quick-cancel").addEventListener("click", function () { qd.close(); });
    $("#quick-reset").addEventListener("click", function () { if (confirm("Use the original quick actions again?")) qSave([]); });
    $("#quick-save").addEventListener("click", function () {
      qSave($$(".quick-row", qrows).map(function (r) {
        var f = r.querySelectorAll("input"); return { icon: r.querySelector("select").value, label: f[0].value, fill: f[1].value };
      }).filter(function (x) { return x.label.trim() && x.fill.trim(); }));
    });
  }

  // ---- "/" commands ----------------------------------------------------------------------------------------
  var slash = $("#slash"), slashList = $("#slash-list"), slashSel = 0, slashItems = [];
  function runCommand(c) {
    closeMenus();
    if (c.kind === "fill") fill(c.value);
    else if (c.kind === "mention") fill(c.value + input.value.replace(/^@\S*\s*/, ""));
    else if (c.kind === "go") location.href = c.value;
    else if (c.kind === "do" && c.value === "stop") { if (input) input.value = ""; busy ? stopReply() : toast("Nothing is running in this chat."); sendState(); }
  }
  function drawList(listEl, items, sel, onPick) {
    listEl.innerHTML = "";
    if (!items.length) { var n = document.createElement("div"); n.className = "none"; n.textContent = "No match"; listEl.appendChild(n); return; }
    var group = null;
    items.forEach(function (c, i) {
      if (c.group !== group) { group = c.group; var g = document.createElement("div"); g.className = "group"; g.textContent = group; listEl.appendChild(g); }
      var b = document.createElement("button"); b.type = "button"; b.className = "item" + (i === sel ? " sel" : "");
      b.setAttribute("role", "option"); b.setAttribute("aria-selected", String(i === sel));
      b.id = (listEl.id || "list") + "-opt-" + i; b.tabIndex = -1;           // reached with the arrow keys, not Tab (M9 9.3)
      if (c.command) { var code = document.createElement("code"); code.textContent = c.command; b.appendChild(code); }
      var bb = document.createElement("b"); bb.textContent = c.label; b.appendChild(bb);
      var sp = document.createElement("span"); sp.textContent = c.description || ""; b.appendChild(sp);
      b.addEventListener("mousedown", function (e) { e.preventDefault(); onPick(c); });
      listEl.appendChild(b);
    });
    var cur = listEl.querySelector(".sel"); if (cur) cur.scrollIntoView({ block: "nearest" });
    var owner = listEl === slashList ? input : listEl === palList ? palInput : null;
    if (owner && cur) owner.setAttribute("aria-activedescendant", cur.id);       // a screen reader hears the highlighted choice
  }
  function slashUpdate(force) {
    if (!slash || !input) return;
    var v = input.value;
    var at = /^@\S*$/.test(v);                       // "@" at the start: pick the agent for this message
    if (!force && !at && !/^\/\S*$/.test(v)) { slash.hidden = true; return; }
    var q = v.slice(1).toLowerCase();
    slashItems = (at ? (data.mentions || []) : (data.commands || [])).filter(function (c) {
      return !q || c.command.slice(1).indexOf(q) === 0 || c.label.toLowerCase().indexOf(q) >= 0;
    });
    slashSel = Math.min(slashSel, Math.max(0, slashItems.length - 1));
    slash.hidden = false; drawList(slashList, slashItems, slashSel, runCommand);
  }
  if (slash && input) {                       // M9 9.3: tell assistive technology when the "/" list is open
    input.setAttribute("aria-controls", "slash"); input.setAttribute("aria-expanded", "false"); input.setAttribute("aria-autocomplete", "list");
    new MutationObserver(function () {
      input.setAttribute("aria-expanded", String(!slash.hidden));
      if (slash.hidden) input.removeAttribute("aria-activedescendant");
    }).observe(slash, { attributes: true, attributeFilter: ["hidden"] });
  }
  function slashKeys(e) {
    if (!slash || slash.hidden) return false;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); slashSel = (slashSel + (e.key === "ArrowDown" ? 1 : -1) + slashItems.length) % Math.max(1, slashItems.length);
      drawList(slashList, slashItems, slashSel, runCommand); return true;
    }
    if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); if (slashItems[slashSel]) runCommand(slashItems[slashSel]); return true; }
    if (e.key === "Escape") { e.preventDefault(); slash.hidden = true; return true; }
    return false;
  }

  // ---- Ctrl+K: search everything --------------------------------------------------------------------------
  var pal = $("#palette"), palInput = $("#palette-input"), palList = $("#palette-list"), palSel = 0, palItems = [];
  function palAll() {
    var out = $$("#nav a").map(function (a) { return { group: "Pages", label: a.textContent.trim(), description: "Open", kind: "go", value: a.getAttribute("href") }; });
    out.push({ group: "Pages", label: "Settings", description: "Open", kind: "go", value: "/settings" });
    (data.chats || []).forEach(function (c) { out.push({ group: "Chats", label: c[1], description: "Open chat", kind: "go", value: "/c/" + c[0] }); });
    out.push({ group: "Chats", label: "Search all chats", description: "Chats page", kind: "go", value: "/v3/chats" });
    (data.commands || []).forEach(function (c) { out.push(Object.assign({}, c, { group: "Commands" })); });
    return out;
  }
  function palDraw() {
    var q = palInput.value.trim().toLowerCase();
    palItems = palAll().filter(function (c) { return !q || (c.label + " " + (c.command || "") + " " + (c.description || "")).toLowerCase().indexOf(q) >= 0; });
    palSel = Math.min(palSel, Math.max(0, palItems.length - 1));
    drawList(palList, palItems, palSel, function (c) { pal.hidden = true; if (c.kind === "fill" && !input) location.href = "/"; else runCommand(c); });
  }
  function openPalette() { closeMenus(); pal.hidden = false; palInput.value = ""; palSel = 0; palDraw(); palInput.focus(); }
  window.promOpenPalette = openPalette;
  if (pal) {
    palInput.addEventListener("input", function () { palSel = 0; palDraw(); });
    palInput.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); palSel = (palSel + (e.key === "ArrowDown" ? 1 : -1) + palItems.length) % Math.max(1, palItems.length); palDraw(); }
      else if (e.key === "Enter") { e.preventDefault(); var c = palItems[palSel]; if (c) { pal.hidden = true; runCommand(c); } }
      else if (e.key === "Escape") { e.preventDefault(); pal.hidden = true; }
    });
  }

  // ---- action buttons on the M2.2 pages: data-api="/api/..." posts, then reloads ----------------------------------
  // data-confirm: ask first · data-prompt: ask for text (sent as data-field, default "text"; data-value prefills)
  // data-type-confirm: the exact words to type · data-send='{"on":"1"}': extra fields · data-then: where to go after
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-api]"); if (!b || b.disabled) return;
    e.preventDefault();
    var d = b.dataset;
    if (d.confirm && !confirm(d.confirm)) return;
    if (d.password) {                     // data-password="why": the owner's password goes with the request (M7)
      askPassword(d.password).then(function (pw) { if (pw !== null) apiSend(b, pw); });
      return;
    }
    apiSend(b, null);
  });
  function apiSend(b, password) {
    var f = new FormData(), d = b.dataset;
    if (password !== null) f.append("password", password);
    if (d.prompt) {
      var v = prompt(d.prompt, d.value || ""); if (v === null) return;
      f.append(d.field || "text", v);
    }
    if (d.typeConfirm) {
      var t = prompt("Type “" + d.typeConfirm + "” to confirm."); if (t === null) return;
      f.append("confirm", t.trim().toLowerCase());
    }
    if (d.send) { try { var extra = JSON.parse(d.send); Object.keys(extra).forEach(function (k) { f.append(k, extra[k]); }); } catch (x) {} }
    b.disabled = true;
    post(d.api, f).then(function (r) { return r.json().then(function (j) { return [r.ok, j]; }, function () { return [r.ok, {}]; }); })
      .then(function (x) {
        b.disabled = false;
        if (!x[0]) { toast(x[1].error || "That didn't work.", true); return; }
        if (x[1].message) { try { sessionStorage.setItem("prom-said", x[1].message); } catch (z) {} }
        if (d.then) location.href = d.then; else location.reload();
      }, function () { b.disabled = false; toast("Prometheus isn't answering. Is it still running?", true); });
  }
  try { var said = sessionStorage.getItem("prom-said"); if (said) { sessionStorage.removeItem("prom-said"); toast(said); } } catch (z) {}

  // ---- keyboard shortcuts --------------------------------------------------------------------------------
  document.addEventListener("keydown", function (e) {
    var mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
    if (mod && e.key === "/") { e.preventDefault(); if (input) { input.focus(); if (!input.value) input.value = "/"; slashUpdate(true); } return; }
    if (mod && e.key.toLowerCase() === "l") { e.preventDefault(); if (input) input.focus(); return; }
    if (mod && !e.shiftKey && e.key.toLowerCase() === "r" && research) { e.preventDefault(); research.click(); return; }
    if (mod && e.key.toLowerCase() === "n") { e.preventDefault(); location.href = "/"; return; }
    if (mod && !e.shiftKey && e.key.toLowerCase() === "b" && collapse) { e.preventDefault(); collapse.click(); return; }
    if (mod && e.key === ",") { e.preventDefault(); location.href = "/settings"; return; }
    if (mod && /^[0-9]$/.test(e.key)) {
      var n = e.key === "0" ? 10 : +e.key, link = $('#nav a[data-key="' + n + '"]');
      if (link) { e.preventDefault(); location.href = link.getAttribute("href"); } return;
    }
    if (e.key === "F11") { e.preventDefault(); win("fullscreen"); fullscreen = !fullscreen; return; }
    if (e.key === "Escape") {                         // menus first, then the reply, then fullscreen
      if (closeMenus()) { e.preventDefault(); return; }
      if (busy) { e.preventDefault(); stopReply(); return; }
      if (desktop && fullscreen) { win("fullscreen"); fullscreen = false; }
    }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && document.activeElement && document.activeElement.closest("#nav")) {
      e.preventDefault(); var links = $$("#nav a").filter(function (a) { return a.offsetParent; }), i = links.indexOf(document.activeElement);
      links[(i + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length].focus();
    }
  });

  // ---- desktop window buttons (only inside the Prometheus window, never in a browser) ------------------------
  var desktop = false, fullscreen = false;   // opens maximised, above the taskbar
  // straight to the window (its own process): the server may be the background copy, which has no window
  function api() { return window.pywebview && window.pywebview.api; }
  function win(action) {
    if (!desktop) return;
    var a = api();
    if (a && a.window_action) { a.window_action(action).catch(function () { toast("The window didn't respond.", true); }); return; }
    post("/api/v3/window/" + action).then(function (r) { if (!r.ok) toast("The window didn't respond.", true); });
  }
  function desktopReady() {
    desktop = true; var w = $("#win-controls"); if (w) w.hidden = false;
    var g = $("#grips"), a = api(); if (g && a && a.resize_to) g.hidden = false;
  }
  // the frameless window has no border to drag: thin edges and corners resize it
  $$(".grip").forEach(function (g) {
    g.addEventListener("pointerdown", function (e) {
      var a = api(); if (!a || !a.resize_to || fullscreen) return;
      e.preventDefault(); g.setPointerCapture(e.pointerId);
      var edge = g.dataset.edge, sx = e.screenX, sy = e.screenY, w0 = window.outerWidth, h0 = window.outerHeight;
      var busyResize = false, next = null;
      function send() {
        if (!next) { busyResize = false; return; }
        var n = next; next = null; busyResize = true;
        a.resize_to(n[0], n[1], edge).then(send, send);
      }
      function move(ev) {
        var dx = ev.screenX - sx, dy = ev.screenY - sy, w = w0, h = h0;
        if (edge.indexOf("e") >= 0) w = w0 + dx; if (edge.indexOf("w") >= 0) w = w0 - dx;
        if (edge.indexOf("s") >= 0) h = h0 + dy; if (edge.indexOf("n") >= 0) h = h0 - dy;
        next = [Math.round(w), Math.round(h)]; if (!busyResize) send();
      }
      function up() { g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); }
      g.addEventListener("pointermove", move); g.addEventListener("pointerup", up);
    });
  });
  if (window.pywebview) desktopReady(); else window.addEventListener("pywebviewready", desktopReady);
  // the title bar: double-click maximises or restores; a drag that ends at the top edge of the screen fills it,
  // like Windows' own snap (owner, 21 Nov). Only the bare bar drags; its buttons never do.
  function onBar(t) { return t && t.matches && t.matches(".pywebview-drag-region"); }
  document.addEventListener("dblclick", function (e) { if (onBar(e.target)) win("maximize"); });
  document.addEventListener("mousedown", function (e) {
    if (e.button !== 0 || !onBar(e.target) || !desktop) return;
    var sx = e.screenX, sy = e.screenY, moved = false;
    function move(ev) {
      if (!moved && Math.abs(ev.screenX - sx) + Math.abs(ev.screenY - sy) > 6) { moved = true; win("drag_start"); }
    }
    function up(ev) {
      window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
      if (moved && ev.screenY <= 2) win("snap_top");
    }
    window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
  });
  $$("[data-win]").forEach(function (b) { b.addEventListener("click", function () { win(b.dataset.win); if (b.dataset.win === "maximize") fullscreen = false; }); });

  // ---- "?" next to a hard setting: a small bubble with the explanation (20 Nov) ---------------------------------
  var bubble = null;
  function closeHelp() { if (bubble) { bubble.remove(); bubble = null; } }
  document.addEventListener("click", function (e) {
    var q = e.target.closest(".help-q");
    var copy = e.target.closest(".copy-cmd");
    if (copy) { e.preventDefault(); if (window.promCopy) window.promCopy(copy.dataset.copy, "Command copied: paste it in PowerShell."); return; }
    if (!q) { if (!e.target.closest(".help-bubble")) closeHelp(); return; }
    e.preventDefault(); e.stopPropagation();
    var same = bubble && bubble.dataset.for === q.dataset.help; closeHelp(); if (same) return;
    bubble = document.createElement("div"); bubble.className = "help-bubble"; bubble.setAttribute("role", "tooltip");
    bubble.dataset.for = q.dataset.help; bubble.dataset.at = Date.now(); bubble.textContent = q.dataset.help;
    document.body.appendChild(bubble);
    var r = q.getBoundingClientRect(), w = Math.min(320, window.innerWidth - 24);
    bubble.style.width = w + "px";
    bubble.style.left = Math.max(12, Math.min(r.left - 12, window.innerWidth - w - 12)) + "px";
    bubble.style.top = (r.bottom + 8 + bubble.offsetHeight > window.innerHeight ? r.top - bubble.offsetHeight - 8 : r.bottom + 8) + "px";
  }, true);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeHelp(); });
  document.addEventListener("scroll", function () {          // a real scroll closes it, not the jump to the "?"
    if (bubble && Date.now() - (+bubble.dataset.at || 0) > 400) closeHelp();
  }, true);

  // ---- notifications ---------------------------------------------------------------------------------------
  var bell = $("#bell"), notes = $("#notes");
  if (bell) bell.addEventListener("click", function () {
    var open = notes.hidden; closeMenus(); if (!open) return;
    notes.hidden = false; bell.setAttribute("aria-expanded", "true");
    fetch("/api/v3/notifications", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (list) {
      var box = $("#notes-list"); box.innerHTML = "";
      if (!list.length) { box.innerHTML = '<div class="note muted">No notifications yet.</div>'; return; }
      list.forEach(function (n) {
        var d = document.createElement("div"); d.className = "note" + (n.read ? "" : " unread");
        var w = document.createElement("div"); w.className = "when"; w.textContent = new Date(n.at * 1000).toLocaleString();
        var t = document.createElement("div"); t.textContent = n.text; d.appendChild(t); d.appendChild(w); box.appendChild(d);
      });
      post("/api/v3/notifications/read"); $("#bell-badge").hidden = true;
    });
  });

  // ---- voice: mic button, global mute, live waveform ---------------------------------------------------------
  var mic = $("#mic"), mute = $("#mute"), voice = { available: false }, voiceFast = null;
  function voiceLevels(level) {
    var bars = $$("#levels i"), on = voice.state === "listening" || voice.state === "speaking";
    bars.forEach(function (b, i) {
      var h = on ? 4 + Math.round(22 * level * (0.45 + 0.55 * Math.abs(Math.sin(Date.now() / 140 + i * 1.7)))) : 4;
      b.style.height = h + "px";
    });
    if (window.PromSphere) PromSphere.level(on ? level : 0);
  }
  function showVoice(v) {
    voice = v || { available: false };
    if (mute) {
      var running = voice.available && voice.state && voice.state !== "off" && voice.state !== "setup" && voice.state !== "error";
      mute.hidden = !running;
      mute.classList.toggle("off", !!voice.muted);
      mute.setAttribute("aria-pressed", String(!!voice.muted));
      mute.title = voice.muted ? "Microphone muted: click to unmute (Ctrl+Shift+M)" : "Microphone on: click to mute (Ctrl+Shift+M)";
    }
    if (mic) mic.classList.toggle("on", voice.state === "listening");
    var live = voice.state === "listening" || voice.state === "speaking";
    if (live && !voiceFast) voiceFast = setInterval(function () {
      fetch("/api/v3/voice", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (v) {
        voice = v; voiceLevels(v.level || 0);
        // Activity comes from the shared state endpoint. Voice polling only updates the level.
        if (v.state !== "listening" && v.state !== "speaking") { clearInterval(voiceFast); voiceFast = null; voiceLevels(0); showVoice(v); }
      }).catch(function () {});
    }, 150);
    if (!live) voiceLevels(0);
  }
  function listen() {
    post("/api/v3/voice/listen").then(function (r) { return r.json().then(function (j) { return [r, j]; }); }).then(function (rj) {
      if (!rj[0].ok) { toast(rj[1].error || "Voice didn't start.", true); return; }
      toast(rj[1].starting ? "Starting voice… speak after the chime." : "Listening… speak after the chime.");
    }).catch(function () { toast("Voice didn't start.", true); });
  }
  if (mic) mic.addEventListener("click", listen);
  function toggleMute() {
    post("/api/v3/voice/mute").then(function (r) { return r.json(); }).then(function (j) {
      if (j.error) { toast(j.error, true); return; }
      voice.muted = j.muted; showVoice(voice);
      toast(j.muted ? "Microphone muted." : "Microphone on.");
    });
  }
  if (mute) mute.addEventListener("click", toggleMute);
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "m") {
      e.preventDefault();
      if (e.shiftKey) { if (mute ? !mute.hidden : voice.available) toggleMute(); } else if (mic) listen();
    }
  });

  // ---- right panel: real readings ---------------------------------------------------------------------------
  var GAUGE = 'M 8 46 A 35 35 0 0 1 78 46';
  function gauge(label, pct, text) {
    var len = 110, off = len - len * Math.max(0, Math.min(100, pct)) / 100;
    return '<div class="gauge"><svg viewBox="0 0 86 52" aria-hidden="true" focusable="false"><path class="track" d="' + GAUGE + '" fill="none" stroke-width="6" stroke-linecap="round"/>' +
      '<path class="fill" d="' + GAUGE + '" fill="none" stroke-width="6" stroke-linecap="round" stroke-dasharray="' + len + '" stroke-dashoffset="' + off.toFixed(1) + '"/></svg>' +
      '<div class="label">' + label + '</div><div class="value">' + text + '</div></div>';
  }
  function telemetry() {
    if (!visible() || !$("#gauges") || app.classList.contains("no-panel")) return;
    fetch("/api/v3/telemetry", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (t) {
      var g = [];
      if (t.cpu != null) g.push(gauge("CPU", t.cpu, Math.round(t.cpu) + "%"));
      if (t.ram) g.push(gauge("RAM", t.ram.percent, Math.round(t.ram.percent) + "%"));
      if (t.gpu) g.push(gauge("GPU", t.gpu.percent, Math.round(t.gpu.percent) + "%"));
      if (t.temp_c != null) g.push(gauge("Temp", t.temp_c, Math.round(t.temp_c) + "°"));
      if (t.disk && g.length < 6) g.push(gauge("Disk", t.disk.percent, Math.round(t.disk.percent) + "%"));
      $("#gauges").innerHTML = g.join("");
      var f = [];
      if (t.ram) f.push(["Memory", t.ram.used_gb.toFixed(1) + " / " + t.ram.total_gb.toFixed(1) + " GB"]);
      if (t.disk) f.push(["Disk free", t.disk.free_gb + " GB"]);
      var speed = function (k) { return k >= 1024 ? (k / 1024).toFixed(1) + " MB/s" : Math.round(k) + " KB/s"; };
      if (t.net) f.push(["Network", "↓ " + speed(t.net.down_kbps) + "  ↑ " + speed(t.net.up_kbps)]);
      if (t.gpu) f.push(["GPU", t.gpu.model]);
      $("#facts").innerHTML = f.map(function (x) { return "<dt>" + x[0] + "</dt><dd>" + x[1].replace(/</g, "&lt;") + "</dd>"; }).join("");
      $("#system-card").hidden = !g.length && !f.length;
    }).catch(function () {});
  }
  var lastTask = null;
  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function state() {
    if (!visible()) return;
    fetch("/api/v3/state", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (s) {
      var dot = $("#online-dot"); if (dot) { dot.className = "dot " + (s.online ? "ok" : s.status === "paused" ? "warn" : "bad"); $("#online-label").textContent = s.status_label; }
      var badge = $("#bell-badge"); if (badge) badge.hidden = !s.unread;
      showVoice(s.voice);
      var a = s.active_agent, t = s.current_task;
      if ($("#agent-box")) $("#agent-box").innerHTML = a ? '<div><div class="who">' + esc(a.name) + '</div><div class="what">' + esc(a.description) + '</div></div><span class="spinner" aria-hidden="true"></span>' : '<span class="idle">Nothing running</span>';
      if ($("#task-box")) $("#task-box").innerHTML = t ? '<div>' + esc(t.title) + '</div>' + (t.progress != null ?
        '<div class="progress"><div class="track"><i style="width:' + t.progress + '%"></i></div><span>' + Math.round(t.progress) + '%</span></div>' :
        '<div class="what muted">' + esc(t.detail) + '</div>') : '<span class="idle">No task running</span>';
      var mine = t && String(t.chat_id) === String(chatId);
      setBusy(!!mine);
      var mic = $("#mic-toggle");                    // the top-bar microphone follows what voice is really doing
      if (mic && s.voice) {
        mic.classList.toggle("listening", s.voice.state === "listening" && !s.voice.muted);
        mic.classList.toggle("failed", !!s.voice.error);          // it couldn't start: say why instead of "on"
        if (s.voice.error) mic.title = "Voice couldn't start: " + s.voice.error;
      }
      var activity = s.assistant;
      var label = $("#assistant-state");
      if (activity && label) {
        if (label.textContent !== activity.label) label.textContent = activity.label;
        label.hidden = activity.state === "idle";
        if (activity.href) label.setAttribute("href", activity.href); else label.removeAttribute("href");
      }
      if (activity && window.PromSphere) {
        var orb = { acting: "tool", answering: "speaking" }[activity.state] || activity.state;
        PromSphere.setState(orb === "idle" && lastTask && !t ? "done" : orb);
      }
      lastTask = t;
    }).catch(function () {
      var label = $("#assistant-state"); if (label) label.hidden = true;
      if (window.PromSphere) PromSphere.setState("idle");
      var dot = $("#online-dot"); if (dot) { dot.className = "dot bad"; $("#online-label").textContent = "Can't reach Prometheus"; }
    });
  }
  state(); telemetry();
  setInterval(state, 2000); setInterval(telemetry, 3000);
  document.addEventListener("visibilitychange", function () { if (visible()) { state(); telemetry(); } });

  // ---- chat page: keep the newest message in view; copy buttons ---------------------------------------------
  var msgs = $("#messages");
  if (msgs) {
    msgs.scrollTop = msgs.scrollHeight;
    document.body.addEventListener("htmx:afterSwap", function (e) { if (e.target === msgs) { msgs.scrollTop = msgs.scrollHeight; setBusy(!!$(".working", msgs)); } });
    msgs.addEventListener("click", function (e) {
      var b = e.target.closest("[data-copy]"); if (!b) return;
      var body = b.closest(".msg").querySelector(".body");
      copyText(body.innerText, "Copied.");
    });
    setBusy(!!$(".working", msgs));
    // the answer as it is being written (M3.5): shown in the "working" bubble, word by word
    var liveText = "";
    function showLive() {
      var box = $("[data-live]", msgs); if (!box) return;
      box.textContent = liveText; box.hidden = !liveText;
      if (liveText) msgs.scrollTop = msgs.scrollHeight;
    }
    setInterval(function () {
      if (!busy || !chatId || !visible()) { liveText = ""; return; }
      fetch("/api/v3/chats/" + chatId + "/live-text", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { if (j && j.text !== liveText) { liveText = j.text; showLive(); } })
        .catch(function () {});
    }, 450);
    document.body.addEventListener("htmx:afterSwap", function (e) { if (e.target === msgs) showLive(); });
  }
  // Errors from the server: a short message, never a broken page. Plain-text errors become a toast instead of
  // replacing part of the page; a lost connection says so.
  document.body.addEventListener("htmx:beforeSwap", function (e) {
    var x = e.detail.xhr;
    if (!x || x.status < 400) return;
    var text = x.responseText || "";
    if (!/^\s*</.test(text)) { e.detail.shouldSwap = false; toast(text.slice(0, 300) || "That didn't work.", true); }
  });
  document.body.addEventListener("htmx:sendError", function () { toast("Prometheus isn't answering. Is it still running?", true); });
  document.body.addEventListener("htmx:timeout", function () { toast("That took too long. Try again.", true); });

  // Settings: forms there answer with the whole page; only the settings area is replaced, so the sidebar, panel
  // and their buttons keep working. Appearance changes apply at once.
  document.body.addEventListener("htmx:beforeSwap", function (e) {
    var area = $("#v3-settings");
    if (!area || e.detail.target !== document.body || !e.detail.xhr) return;
    var doc = new DOMParser().parseFromString(e.detail.xhr.responseText || "", "text/html");
    var fresh = doc.getElementById("v3-settings");
    if (!fresh) return;
    e.detail.shouldSwap = false;
    area.replaceWith(fresh);
    if (window.htmx) htmx.process(fresh);
    if (window.promTab) promTab(true);             // the same tab stays open after a save (review, 20 Nov)
    var msg = fresh.querySelector(".set-msg"); if (msg) toast(msg.textContent, msg.classList.contains("error"));
  });
  var look = $("#appearance-form");
  if (look) look.addEventListener("change", function (e) {
    var f = new FormData(look), root = document.documentElement;
    if (e.target.name === "ui_glow") e.target.nextElementSibling.textContent = e.target.value;
    root.style.setProperty("--glow", f.get("ui_glow")); root.style.fontSize = f.get("ui_text") + "px";
    root.dataset.motion = f.get("ui_motion"); root.dataset.density = f.get("ui_density");
    if (window.PromSphere) PromSphere.setQuality(f.get("ui_sphere"));
    post("/api/v3/appearance", f).then(function (r) { if (!r.ok) toast("Couldn't save that.", true); });
  });
  if (input && input.autofocus) input.focus();
})();

// ---- phones (M2.4): the new look on a phone ------------------------------------------------------------------
// The menu slides out; the right panel is gone (device health is in System → Devices); the mic uses the phone's own
// speech recognition (hold to talk) and reads the answer out; notifications and "add to home screen" work as before.
(function () {
  var phone = window.matchMedia("(max-width: 700px)"), touch = window.matchMedia("(pointer: coarse)");
  var app = document.getElementById("app"), btn = document.getElementById("menu-btn"), shade = document.getElementById("drawer-shade");
  function drawer(open) {
    if (!app) return;
    app.classList.toggle("drawer-open", open);
    if (shade) shade.hidden = !open;
    if (btn) btn.setAttribute("aria-expanded", String(open));
  }
  window.promDrawer = drawer;
  if (btn) btn.addEventListener("click", function () { drawer(!app.classList.contains("drawer-open")); });
  if (shade) shade.addEventListener("click", function () { drawer(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") drawer(false); });
  document.querySelectorAll("#sidebar .nav a").forEach(function (a) { a.addEventListener("click", function () { drawer(false); }); });
  phone.addEventListener("change", function () { if (!phone.matches) drawer(false); });

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(function () {});
  var csrf = document.body.dataset.csrf;
  var nb = document.getElementById("notify-btn");
  if (nb && touch.matches && "PushManager" in window) {
    nb.hidden = false;
    nb.addEventListener("click", function () {
      Notification.requestPermission().then(function (perm) {
        if (perm !== "granted") { window.promToast && promToast("Notifications are off for this browser.", true); return; }
        return navigator.serviceWorker.ready.then(function (reg) {
          return fetch("/push/key", { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": csrf } }).then(function (r) { return r.text(); }).then(function (key) {
            var raw = atob(key.replace(/-/g, "+").replace(/_/g, "/") + "==".slice(0, (4 - key.length % 4) % 4));
            return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, function (c) { return c.charCodeAt(0); }) });
          }).then(function (sub) {
            return fetch("/push/subscribe", { method: "POST", credentials: "same-origin", body: JSON.stringify(sub),
                         headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf } });
          }).then(function (r) { window.promToast && promToast(r.ok ? "Notifications are on for this phone." : "Couldn't turn them on.", !r.ok); });
        });
      }).catch(function () { window.promToast && promToast("This browser can't show notifications. Add Prometheus to the home screen first.", true); });
    });
  }

  // hold to talk, on touch screens: the phone listens (the laptop's microphone is far away)
  var Rec = window.SpeechRecognition || window.webkitSpeechRecognition, talk = document.getElementById("talk");
  var lapMic = document.getElementById("mic");
  if (talk && touch.matches && Rec) {
    talk.hidden = false;
    if (lapMic) lapMic.hidden = true;
    var rec = null;
    talk.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      rec = new Rec(); rec.lang = "en-IN"; rec.interimResults = false; rec.maxAlternatives = 1;
      talk.classList.add("on");
      rec.onresult = function (ev) {
        var text = ev.results[0][0].transcript, form = document.getElementById("command"), box = document.getElementById("command-input");
        if (!form || !box) return;
        // like pressing Enter: sent now, or queued while Prometheus is still answering (never stops the answer)
        box.value = text; box.dispatchEvent(new Event("input")); window.promSpeakNext = true;
        box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
      };
      rec.onend = function () { talk.classList.remove("on"); };
      rec.start();
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach(function (n) { talk.addEventListener(n, function () { if (rec) rec.stop(); }); });
  }
  // the answer to a spoken question is read out loud on the phone
  // (only a new answer in the chat it was sent to, after it has finished; also after Home opened a new chat)
  function speakNew() {
    var want; try { want = sessionStorage.getItem("prom-speak"); } catch (e) { return; }
    if (!want || !("speechSynthesis" in window)) return;
    var m = document.getElementById("messages"), parts = want.split(":");
    if (!m || String(m.dataset.chat) !== parts[1] || m.querySelector(".working")) return;
    var msgs = m.querySelectorAll(".msg.assistant"), last = msgs[msgs.length - 1];
    if (!last || msgs.length <= +parts[0]) return;
    try { sessionStorage.removeItem("prom-speak"); } catch (e) {}
    var u = new SpeechSynthesisUtterance(last.innerText.slice(0, 600)); u.lang = "en-IN"; speechSynthesis.speak(u);
  }
  document.body.addEventListener("htmx:afterSwap", speakNew);
  speakNew();
})();
