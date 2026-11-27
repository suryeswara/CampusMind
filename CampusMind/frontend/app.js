"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};
const ls = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const mode = "hybrid";
// Random per-browser id: keeps your chats separate from other visitors (not a login).
let CID = ls.get("cgpt.cid", "");
if (!/^[a-z0-9]{8,40}$/.test(CID)) {
  CID = (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(36).slice(2) + Date.now().toString(36)).slice(0, 32);
  ls.set("cgpt.cid", CID);
}

let chats = [];   // summaries {id, title}; full chats load from the server
let cur = null, docs = [], ctl = null, user = null, authMode = "login";
const picked = new Set();

async function save() {
  const s = chats.find((k) => k.id === cur.id);
  if (s) s.title = cur.title;
  try {
    await api(`/api/chats/${cur.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: cur.title, msgs: cur.msgs }),
    });
  } catch {}
}
async function loadChats() {
  chats = await (await api("/api/chats")).json();
  renderChats();
}
const toBottom = () => { const s = $("scroll"); s.scrollTop = s.scrollHeight; };

// ---------- network ----------

async function api(path, opt) {
  const r = await fetch(path, { ...opt, headers: { ...(opt && opt.headers), "X-Client-Id": CID } });
  if (!r.ok) {
    let m = r.statusText;
    try { const d = (await r.json()).detail; m = typeof d === "string" ? d : "The request was rejected."; } catch {}
    throw new Error(m);
  }
  return r;
}

// Reads a Server-Sent Events stream from a fetch() response.
async function* sse(res) {
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split("\n\n");
    buf = parts.pop();
    for (const part of parts) {
      let event = "message", data = "";
      for (const line of part.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) yield { event, data: JSON.parse(data) };
    }
  }
}

// ---------- safe markdown (DOM only, never innerHTML) ----------

function inline(parent, s, src) {
  for (const t of s.split(/(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g)) {
    if (!t) continue;
    const m = t.match(/^\[(\d+)\]$/);
    if (t.length > 4 && t.startsWith("**") && t.endsWith("**")) parent.append(el("strong", "", t.slice(2, -2)));
    else if (t.length > 2 && t.startsWith("`") && t.endsWith("`")) parent.append(el("code", "", t.slice(1, -1)));
    else if (m && src[m[1] - 1]) {
      const i = m[1] - 1, b = el("button", "cite", m[1]);
      b.type = "button";
      b.title = `${src[i].source}, page ${src[i].page}`;
      b.onclick = () => openSrc(src, i);
      parent.append(b);
    } else parent.append(document.createTextNode(t));
  }
}

function md(box, text, src = []) {
  box.textContent = "";
  let list = null;
  const lines = text.split("\n");
  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx];
    // Render GitHub-flavored Markdown tables
    if (
      line.trim().startsWith("|") &&
      idx + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[idx + 1])
    ) {
      list = null;
      const parseRow = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const tbl = el("table", "md-table");
      const thead = el("thead"), trh = el("tr");
      for (const cell of parseRow(line)) { const th = el("th"); inline(th, cell, src); trh.append(th); }
      thead.append(trh);
      tbl.append(thead);
      const tbody = el("tbody");
      idx += 2;
      while (idx < lines.length && lines[idx].trim().startsWith("|")) {
        const tr = el("tr");
        for (const cell of parseRow(lines[idx])) { const td = el("td"); inline(td, cell, src); tr.append(td); }
        tbody.append(tr);
        idx++;
      }
      idx--;
      tbl.append(tbody);
      box.append(tbl);
      continue;
    }
    const li = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (li) {
      const tag = /^\s*\d/.test(line) ? "ol" : "ul";
      if (!list || list.tagName.toLowerCase() !== tag) { list = el(tag); box.append(list); }
      const item = el("li");
      inline(item, li[1], src);
      list.append(item);
      continue;
    }
    list = null;
    if (line.trim()) { const p = el("p"); inline(p, line, src); box.append(p); }
  }
}

// ---------- source drawer ----------

function openSrc(src, i) {
  const s = src[i];
  if (!s) return;
  $("src").hidden = false;
  $("s-title").textContent = `${s.source}, page ${s.page}`;
  const metaParts = [`Match score ${s.score}`];
  if (s.section_title) metaParts.push(s.section_title);
  if (s.block_type && s.block_type !== "text") metaParts.push(s.block_type);
  $("s-meta").textContent = metaParts.join(" · ");
  const tabs = $("s-tabs");
  tabs.textContent = "";
  src.forEach((x, j) => {
    const b = el("button", j === i ? "on" : "", String(j + 1));
    b.type = "button";
    b.title = `${x.source}, page ${x.page}`;
    b.onclick = () => openSrc(src, j);
    tabs.append(b);
  });
  const p = $("s-text");
  p.textContent = "";
  p.append(el("mark", "", s.text));
  const fileUrl = `/api/files/${encodeURIComponent(s.source)}`;
  const isPdf = s.source.toLowerCase().endsWith(".pdf");
  $("s-open").hidden = isPdf;
  if (!isPdf) $("s-open").href = fileUrl;
  $("s-pdf").hidden = !isPdf;
  $("s-text").style.maxHeight = isPdf ? "28%" : "none";
  if (isPdf) {
    const url = `${fileUrl}#page=${s.page}`;
    if ($("s-pdf").dataset.u !== url) { $("s-pdf").dataset.u = url; $("s-pdf").src = url; }
  } else {
    $("s-pdf").dataset.u = "";
    $("s-pdf").src = "about:blank";
  }
}
const closeSrc = () => { $("src").hidden = true; $("s-pdf").dataset.u = ""; $("s-pdf").src = "about:blank"; };

// ---------- chats ----------

function fresh() {
  cur = { id: Date.now().toString(36), title: "New chat", msgs: [] };
  closeSrc();
  draw();
}

async function open(c) {
  try { cur = await (await api(`/api/chats/${c.id}`)).json(); } catch { return; }
  closeSrc();
  draw();
  $("side").classList.remove("open");
}

function draw() {
  renderChats();
  renderMsgs();
}

function renderChats() {
  const f = $("find").value.trim().toLowerCase(), box = $("chats");
  box.textContent = "";
  for (const c of chats.filter((k) => k.title.toLowerCase().includes(f))) {
    const row = el("div", "chat" + (c.id === cur.id ? " on" : ""));
    const b = el("button", "open", c.title);
    b.type = "button";
    b.onclick = () => open(c);
    const x = el("button", "x", "×");
    x.type = "button";
    x.setAttribute("aria-label", `Delete chat: ${c.title}`);
    x.onclick = () => {
      api(`/api/chats/${c.id}`, { method: "DELETE" }).catch(() => {});
      chats = chats.filter((k) => k !== c);
      if (c.id === cur.id) fresh(); else renderChats();
    };
    row.append(b, x);
    box.append(row);
  }
}

function emptyState() {
  const d = el("div", "empty");
  d.append(el("h2", "", "Ask about your documents"));
  d.append(el("p", "", docs.length ? "Every answer cites the page it came from." : "Upload a document (PDF, DOCX, CSV, XLSX, or HTML) in the sidebar to get started."));
  const tips = el("div", "tips");
  for (const q of ["What is the minimum attendance to sit for exams?", "How do I apply for a fee refund?", "What are the hostel rules?"]) {
    const b = el("button", "", q);
    b.type = "button";
    b.onclick = () => ask(q);
    tips.append(b);
  }
  d.append(tips);
  return d;
}

function assistantNode(m, last) {
  const w = el("div", "a"), body = el("div", "body");
  if (m.rw) w.append(el("div", "rw", `Searched for: ${m.rw}`));
  md(body, m.content, m.sources || []);
  w.append(body);
  if (m.issue) w.append(el("div", "rw err", m.issue === "missing" ? "This answer has no citations. Check it against the documents." : "Some citation numbers do not match a source. Check this answer."));
  actions(w, m, last);
  return w;
}

function renderMsgs() {
  const box = $("msgs");
  box.textContent = "";
  $("title").textContent = cur.title;
  if (!cur.msgs.length) { box.append(emptyState()); return; }
  cur.msgs.forEach((m, i) => {
    box.append(m.role === "user" ? el("div", "u", m.content) : assistantNode(m, i === cur.msgs.length - 1));
  });
  toBottom();
}

function actions(w, m, last) {
  const bar = el("div", "acts");
  const add = (label, fn) => {
    const b = el("button", "ghost", label);
    b.type = "button";
    b.onclick = () => fn(b);
    bar.append(b);
    return b;
  };
  add("Copy", async (b) => {
    try { await navigator.clipboard.writeText(m.content); b.textContent = "Copied"; }
    catch { b.textContent = "Copy failed"; }
  });
  if (last) add("Regenerate", regenerate);
  if (m.trace) add("How this was made", () => showTrace(m));
  const q = cur.msgs[cur.msgs.indexOf(m) - 1]?.content || "";
  for (const [label, rating] of [["Helpful", 1], ["Not helpful", -1]]) {
    add(label, async (b) => {
      try {
        await api("/api/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: q, answer: m.content, rating, mode }),
        });
        bar.querySelectorAll("[data-f]").forEach((x) => { x.disabled = true; });
        b.textContent = "Thanks";
      } catch { b.textContent = "Could not send"; }
    }).dataset.f = "1";
  }
  if (m.ms) bar.append(el("span", "ms", `${(m.ms / 1000).toFixed(1)} s`));
  w.append(bar);
}

function regenerate() {
  if (ctl || cur.msgs.length < 2) return;
  const q = cur.msgs[cur.msgs.length - 2].content;
  cur.msgs.splice(-2);
  save();
  renderMsgs();
  ask(q);
}

// ---------- how an answer was made ----------

function section(title, child) {
  const s = el("section");
  s.append(el("h3", "", title), child);
  return s;
}
function rows(list) {
  if (!list || !list.length) return el("p", "note", "No results.");
  const ol = el("ol");
  list.forEach((r) => ol.append(el("li", "", `${r.label} (score ${r.score})`)));
  return ol;
}
function showTrace(m) {
  const t = m.trace, b = $("tr-b"), g = t.gate || {};
  b.textContent = "";
  b.append(section("Search query", el("p", "", m.rw || "Your question, unchanged.")));
  b.append(section("Vector search, by meaning (lower score is closer)", rows(t.vector)));
  b.append(section("Relevance check", el("p", "", g.passed
    ? `Closest chunk distance ${g.best_distance}, limit ${g.limit}: passed.`
    : `Closest chunk distance ${g.best_distance ?? "none"}, limit ${g.limit}: nothing relevant, so no answer was generated.`)));
  if (t.keyword) b.append(section("Keyword search", rows(t.keyword)));
  if (t.fused) b.append(section("Vector and keyword results merged", rows(t.fused)));
  if (t.reranked) b.append(section("After reranking (higher is better, low scores are dropped)", rows(t.reranked)));
  if (t.context) b.append(section("Text given to the model", el("pre", "", t.context)));
  b.append(section("Timing", el("p", "", `Rewrite ${t.rewrite_ms} ms, search ${t.retrieve_ms} ms, total ${m.ms} ms. Model ${t.model}, prompt ${t.prompt}.`)));
  $("tr").showModal();
}

// ---------- asking ----------

function busy(on) {
  $("send").hidden = on;
  $("stop").hidden = !on;
}

async function ask(q) {
  if (ctl) return;
  if (!chats.some((k) => k.id === cur.id)) {
    cur.title = q.length > 48 ? q.slice(0, 48) + "…" : q;
    chats.unshift({ id: cur.id, title: cur.title });
  }
  const history = cur.msgs.slice(-6).map(({ role, content }) => ({ role, content }));
  $("msgs").querySelector(".empty")?.remove();
  $("msgs").append(el("div", "u", q));
  const w = el("div", "a"), body = el("div", "body"), st = el("div", "rw", "Starting…");
  w.append(st, body);
  $("msgs").append(w);
  $("title").textContent = cur.title;
  renderChats();
  toBottom();

  let text = "", sources = [], rw = "", trace = null, issue = null, ms = 0, failed = false, stopped = false, raf = 0;
  const paint = () => { raf = 0; md(body, text, sources); toBottom(); };
  busy(true);
  ctl = new AbortController();
  try {
    const res = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: ctl.signal,
      body: JSON.stringify({ question: q, history, sources: [...picked], mode }),
    });
    for await (const { event, data } of sse(res)) {
      if (event === "rewrite" && data !== q) { rw = data; w.prepend(el("div", "rw", `Searched for: ${data}`)); }
      else if (event === "sources") sources = data;
      else if (event === "trace") trace = data;
      else if (event === "status") st.textContent = data;
      else if (event === "token") {
        text += data;
        body.classList.remove("wait");
        if (!raf) raf = requestAnimationFrame(paint);
      } else if (event === "error") {
        failed = true;
        body.classList.remove("wait");
        body.classList.add("err");
        body.textContent = data;
      } else if (event === "done") { ms = data.latency_ms || 0; issue = data.citation_issue || null; }
    }
  } catch (e) {
    body.classList.remove("wait");
    if (e.name === "AbortError") stopped = true;
    else { failed = true; body.classList.add("err"); body.textContent = e.message; }
  } finally {
    busy(false);
    ctl = null;
    cancelAnimationFrame(raf);
    st.remove();
  }

  if (failed) return;
  if (!text) { if (stopped) w.append(el("div", "rw", "Stopped before any answer arrived.")); return; }
  cur.msgs.push({ role: "user", content: q }, { role: "assistant", content: text, sources, rw, trace, issue, ms });
  await save();
  renderMsgs();   // redraws once so only the newest answer shows Regenerate
}

// ---------- documents ----------

const scope = () => { $("scope").textContent = picked.size ? `${picked.size} selected` : "All documents"; };

async function loadDocs() {
  docs = await (await api("/api/docs")).json();
  for (const n of [...picked]) if (!docs.some((d) => d.name === n)) picked.delete(n);
  renderDocs();
  if (!cur.msgs.length) renderMsgs();   // refresh the empty-state hint
}

function renderDocs() {
  const ul = $("docs");
  ul.textContent = "";
  if (!docs.length) ul.append(el("li", "note", "No documents yet."));
  for (const d of docs) {
    const li = el("li"), lab = el("label"), cb = el("input");
    cb.type = "checkbox";
    cb.checked = picked.has(d.name);
    cb.onchange = () => { cb.checked ? picked.add(d.name) : picked.delete(d.name); scope(); };
    const ext = (d.name.split(".").pop() || "doc").toUpperCase();
    lab.append(cb, el("span", "ext", ext), el("span", "n", d.name));
    lab.title = `${d.name} (${ext}), ${d.chunks} chunks. Tick to search only this document.`;
    const x = el("button", "x", "×");
    x.type = "button";
    x.setAttribute("aria-label", `Delete ${d.name}`);
    x.onclick = () => removeDoc(d.name);
    li.append(lab, x);
    ul.append(li);
  }
  scope();
}

async function removeDoc(name) {
  if (!confirm(`Delete "${name}" and its indexed chunks?`)) return;
  try {
    await api(`/api/docs/${encodeURIComponent(name)}`, { method: "DELETE" });
    if (!$("src").hidden && $("s-title").textContent.startsWith(`${name},`)) closeSrc();
    await loadDocs();
  } catch (e) { $("note").textContent = e.message; }
}

async function uploadFiles(files) {
  const list = [...files];
  if (!list.length) return;
  let totalChunks = 0, okCount = 0;
  const failed = [];
  for (let i = 0; i < list.length; i++) {
    const f = list[i];
    $("note").textContent = `Uploading ${i + 1}/${list.length}: ${f.name}…`;
    const form = new FormData();
    form.append("file", f);
    try {
      const d = await (await api("/api/upload", { method: "POST", body: form })).json();
      totalChunks += d.chunks;
      okCount++;
      $("note").textContent = `Indexed ${d.name} (${d.chunks} chunks).`;
    } catch (err) {
      failed.push(`${f.name} (${err.message})`);
    }
  }
  if (list.length > 1 || failed.length) {
    const msg = [];
    if (okCount) msg.push(`Indexed ${okCount}/${list.length} files (${totalChunks} chunks)`);
    if (failed.length) msg.push(`Failed: ${failed.join("; ")}`);
    $("note").textContent = msg.join(". ");
  }
  await loadDocs();
}

$("file").onchange = async (e) => {
  await uploadFiles(e.target.files);
  e.target.value = "";
};

const dz = $("dropzone");
dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("drag"); };
dz.ondragleave = () => dz.classList.remove("drag");
dz.ondrop = async (e) => {
  e.preventDefault();
  dz.classList.remove("drag");
  if (e.dataTransfer?.files?.length) await uploadFiles(e.dataTransfer.files);
};

// ---------- controls ----------

const themeLabel = () => { $("theme").textContent = document.documentElement.dataset.theme === "dark" ? "Light mode" : "Dark mode"; };
const grow = () => { const t = $("q"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 160) + "px"; };

$("theme").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("cgpt.theme", t); } catch {}
  themeLabel();
};
$("new").onclick = () => { if (!ctl) { fresh(); $("side").classList.remove("open"); $("q").focus(); } };
$("find").oninput = renderChats;
$("menu").onclick = () => $("side").classList.toggle("open");
$("main").addEventListener("click", () => $("side").classList.remove("open"));
$("s-x").onclick = closeSrc;
$("tr-x").onclick = () => $("tr").close();
$("in-x").onclick = () => $("in").close();
$("insights").onclick = async () => {
  const b = $("in-b");
  b.textContent = "";
  try {
    const s = await (await api("/api/stats")).json();
    for (const [k, v] of [["Questions asked", s.questions], ["Average answer time", `${(s.avg_latency_ms / 1000).toFixed(1)} s`],
      ["Answered with not found", s.not_found], ["Marked helpful", s.helpful], ["Marked not helpful", s.not_helpful]]) b.append(el("p", "", `${k}: ${v}`));
  } catch (e) { b.append(el("p", "err", e.message)); }
  $("in").showModal();
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeSrc();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("new").click(); }
});
$("stop").onclick = () => ctl && ctl.abort();
$("q").oninput = grow;
$("q").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form").requestSubmit(); }
};
$("form").onsubmit = (e) => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (!q || ctl) return;
  $("q").value = "";
  grow();
  ask(q);
};

// ---------- account & profile ----------

function renderProfile() {
  if (user) {
    const initials = (user.name || user.email || "U").trim().split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    $("prof-av").textContent = initials || "U";
    $("prof-name").textContent = user.name || user.email;
    const parts = [user.role, user.department, user.year].filter(Boolean);
    $("prof-sub").textContent = parts.join(" · ") || user.email;
  } else {
    $("prof-av").textContent = "G";
    $("prof-name").textContent = "Guest";
    $("prof-sub").textContent = "Sign in or set profile";
  }
}

function openAuthModal() {
  $("auth-err").textContent = "";
  if (user) {
    $("auth-title").textContent = "Profile specifications";
    $("auth-tabs").hidden = true;
    $("f-email-wrap").hidden = false;
    $("a-email").value = user.email;
    $("a-email").disabled = true;
    $("f-pass-wrap").hidden = true;
    $("a-pass").required = false;
    $("f-prof-fields").hidden = false;
    $("a-name").required = true;
    $("a-name").value = user.name || "";
    $("a-role").value = user.role || "student";
    $("a-dept").value = user.department || "";
    $("a-year").value = user.year || "";
    $("auth-submit").textContent = "Save profile";
    $("auth-logout").hidden = false;
  } else {
    $("auth-title").textContent = authMode === "login" ? "Sign in to CampusMind" : "Create your profile";
    $("auth-tabs").hidden = false;
    $("f-email-wrap").hidden = false;
    $("a-email").disabled = false;
    $("a-email").value = "";
    $("f-pass-wrap").hidden = false;
    $("a-pass").required = true;
    $("a-pass").value = "";
    $("f-prof-fields").hidden = authMode === "login";
    $("a-name").required = authMode === "register";
    $("auth-submit").textContent = authMode === "login" ? "Sign in" : "Create account";
    $("auth-logout").hidden = true;
    document.querySelectorAll("#auth-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === authMode));
  }
  $("auth-dlg").showModal();
}

$("profile-btn").onclick = openAuthModal;
$("auth-x").onclick = () => $("auth-dlg").close();
$("auth-tabs").onclick = (e) => {
  const b = e.target.closest("button[data-tab]");
  if (!b) return;
  authMode = b.dataset.tab;
  openAuthModal();
};
$("auth-logout").onclick = async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  user = null;
  renderProfile();
  $("auth-dlg").close();
  fresh();
  loadChats().catch(() => {});
};
$("auth-form").onsubmit = async (e) => {
  e.preventDefault();
  $("auth-err").textContent = "";
  try {
    if (user) {
      user = await (await api("/api/auth/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("a-name").value,
          role: $("a-role").value,
          department: $("a-dept").value,
          year: $("a-year").value,
        }),
      })).json();
    } else if (authMode === "login") {
      user = await (await api("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: $("a-email").value, password: $("a-pass").value }),
      })).json();
      fresh();
      loadChats().catch(() => {});
    } else {
      user = await (await api("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("a-email").value,
          password: $("a-pass").value,
          name: $("a-name").value,
          role: $("a-role").value,
          department: $("a-dept").value,
          year: $("a-year").value,
        }),
      })).json();
      fresh();
      loadChats().catch(() => {});
    }
    renderProfile();
    $("auth-dlg").close();
  } catch (err) {
    $("auth-err").textContent = err.message;
  }
};

// ---------- start ----------

themeLabel();
renderProfile();
fresh();
fetch("/api/auth/me").then((r) => (r.ok ? r.json() : null)).then((u) => {
  if (u) { user = u; renderProfile(); }
  loadChats().catch(() => {});
}).catch(() => loadChats().catch(() => {}));
loadDocs().catch((e) => { $("note").textContent = e.message; });
