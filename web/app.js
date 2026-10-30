// Context Engine web UI: a Mimir-style chat front end over /api/ask.
"use strict";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (p) => `${Math.round(Math.max(0, Math.min(1, p ?? 0)) * 100)}%`;
const fmt = (p, d = 2) => (p == null ? "–" : Number(p).toFixed(d));

const OUTCOME = {
  answered: "Answered",
  answered_with_conflict: "Answered · sources disagree",
  clarify: "Needs clarification",
  withheld: "Withheld · not enough evidence",
};
const STAGES = ["Checking the question…", "Ranking sources…", "Searching the best source…", "Scoring evidence…", "Checking for conflicts…", "Deciding…"];
const COLORS = ["#810100", "#1e5aaa", "#a05f0a", "#16783c", "#6b4fa3", "#b0457a", "#2f7f86"];

const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage full or blocked */ } },
};

const state = {
  meta: null,
  chats: store.get("cse.chats", []),
  chatId: null,
  current: null, // data of the answer shown in the panel
  tab: "overview",
  busy: false,
};

// ---------- theme ----------
function applyTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("#theme").innerHTML = `<span class="i ${dark ? "i-sun" : "i-moon"}"></span>`;
  store.set("cse.dark", dark);
}

// ---------- settings ----------
function settings() {
  const compare = [];
  if ($("#cmp-b1").checked) compare.push("B1");
  if ($("#cmp-b0").checked) compare.push("B0");
  return { budget: Number($("#budget").value), compare, adaptive: $("#adaptive").checked };
}
function saveSettings() {
  const s = settings();
  store.set("cse.settings", s);
  $("#budget-val").textContent = s.budget;
  $("#composer-hint").textContent = `Budget ${s.budget}` + (s.compare.length ? ` · compare ${s.compare.join(", ")}` : "") + (s.adaptive ? " · adaptive" : "");
}
function loadSettings() {
  const s = store.get("cse.settings", null);
  if (s) {
    $("#budget").value = s.budget;
    $("#cmp-b1").checked = s.compare.includes("B1");
    $("#cmp-b0").checked = s.compare.includes("B0");
    $("#adaptive").checked = !!s.adaptive;
  }
  saveSettings();
}

// ---------- sidebar ----------
function renderSources(priors) {
  const byName = Object.fromEntries((priors || state.meta.priors || []).map((p) => [p.source, p]));
  $("#sources").innerHTML = state.meta.sources.map((s) => {
    const p = byName[s.name];
    const prior = p && p.n > 0 ? `<div class="prior">Learned usefulness ${fmt(p.mean)} · ${p.n} obs.</div>` : "";
    return `<div class="source"><b>${esc(s.name)}</b><p>${esc(s.description)}</p>${prior}</div>`;
  }).join("");
}
function renderHistory() {
  const box = $("#history");
  if (!state.chats.length) { box.innerHTML = `<div class="none">No conversations yet</div>`; return; }
  box.innerHTML = state.chats.slice().reverse().map((c) =>
    `<button data-chat="${esc(c.id)}" class="${c.id === state.chatId ? "active" : ""}" title="${esc(c.title)}">${esc(c.title)}</button>`).join("");
}
function setStatus(disabled) {
  $("#status").classList.toggle("warn", !!disabled);
  $("#status-text").textContent = disabled ? "Jev unavailable · rule-based fallback" : `Decisions: ${state.meta.jev_model}`;
}

// ---------- chats ----------
function newChat() {
  state.chatId = null;
  state.current = null;
  $("#thread").innerHTML = "";
  $("#thread").classList.add("hidden");
  $("#composer").classList.add("hidden");
  $("#idle").classList.remove("hidden");
  $("#chat-title").textContent = "New conversation";
  $("#idle-q").value = "";
  $("#idle-send").disabled = true;
  renderPanel();
  renderHistory();
  $("#idle-q").focus();
}
function chat() { return state.chats.find((c) => c.id === state.chatId); }
function saveChats() { store.set("cse.chats", state.chats.slice(-30)); }
function openChat(id) {
  state.chatId = id;
  const c = chat();
  if (!c) return newChat();
  showThread();
  $("#chat-title").textContent = c.title;
  $("#thread").innerHTML = "";
  let last = null;
  for (const m of c.messages) {
    if (m.role === "user") addUser(m.text);
    else { addBot(m.data); last = m.data; }
  }
  state.current = last;
  renderPanel();
  renderHistory();
}
function showThread() {
  $("#idle").classList.add("hidden");
  $("#thread").classList.remove("hidden");
  $("#composer").classList.remove("hidden");
}

// ---------- messages ----------
function addUser(text) {
  const el = document.createElement("div");
  el.className = "msg user";
  el.innerHTML = `<div class="bubble-user">${esc(text)}</div>`;
  $("#thread").appendChild(el);
  scrollDown();
}
function addThinking() {
  const el = document.createElement("div");
  el.className = "msg";
  el.innerHTML = `<span class="emblem md"></span><div class="bot"><div class="thinking"><span class="dots"><span></span><span></span><span></span></span><span class="stage">${STAGES[0]}</span></div></div>`;
  $("#thread").appendChild(el);
  let i = 0;
  el._timer = setInterval(() => { i = Math.min(i + 1, STAGES.length - 1); el.querySelector(".stage").textContent = STAGES[i]; }, 900);
  scrollDown();
  return el;
}
function answerHTML(r) {
  const cites = new Set(r.citations || []);
  return esc(r.answer).replace(/\[([A-Za-z0-9_.:-]+)\]/g, (m, id) => (cites.has(id) ? `<button class="cite" data-cite="${id}">${id}</button>` : m));
}
function addBot(d, el) {
  const r = d.result;
  el = el || document.createElement("div");
  el.className = "msg";
  const chips = [
    `<span class="chip">${r.calls_used}/${r.budget} retrievals</span>`,
    `<span class="chip">${fmt(r.latency_s, 1)}s</span>`,
    `<span class="chip">$${fmt(r.cost_usd, 5)}</span>`,
    d.fallbacks ? `<span class="chip warn">${d.fallbacks} fallback decisions</span>` : "",
    ...(d.comparisons || []).map((c) => `<span class="chip">${esc(c.system)}: ${esc(OUTCOME[c.result.action] || c.result.action)} · ${c.result.calls_used} calls</span>`),
  ].join("");
  el.innerHTML = `<span class="emblem md"></span>
    <div class="bot">
      <span class="outcome o-${esc(r.action)}">${esc(OUTCOME[r.action] || r.action)}</span>
      <div class="answer">${answerHTML(r)}</div>
      ${r.explanation ? `<div class="why">${esc(r.explanation)}</div>` : ""}
      <div class="meta">${chips}</div>
      <div class="actions">
        <button class="ghost" data-inspect><span class="i i-search"></span>Inspect decisions</button>
        <button class="ghost" data-fb="1" title="Helpful"><span class="i i-up"></span></button>
        <button class="ghost" data-fb="0" title="Not helpful"><span class="i i-down"></span></button>
      </div>
    </div>`;
  el._data = d;
  if (!el.parentNode) $("#thread").appendChild(el);
  scrollDown();
  return el;
}
function scrollDown() { const t = $("#thread"); t.scrollTop = t.scrollHeight; }

async function ask(question) {
  question = question.trim();
  if (!question || state.busy) return;
  state.busy = true;
  setSendState();
  if (!state.chatId) {
    state.chatId = `c${Date.now()}`;
    state.chats.push({ id: state.chatId, title: question.slice(0, 60), messages: [] });
    $("#chat-title").textContent = question.slice(0, 60);
    $("#thread").innerHTML = "";
  }
  showThread();
  chat().messages.push({ role: "user", text: question });
  addUser(question);
  const thinking = addThinking();
  try {
    const res = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, ...settings() }) });
    const data = await res.json();
    clearInterval(thinking._timer);
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    addBot(data, thinking);
    const stored = { ...data, trace: undefined };
    chat().messages.push({ role: "bot", data: stored });
    saveChats();
    state.current = data;
    setStatus(data.jev_disabled);
    openPanel("overview");
  } catch (err) {
    clearInterval(thinking._timer);
    thinking.querySelector(".bot").innerHTML = `<div class="error">Something went wrong: ${esc(err.message)}. Is the server running?</div>`;
  } finally {
    state.busy = false;
    renderHistory();
    setSendState();
  }
}

// ---------- panel ----------
function openPanel(tab) {
  if (tab) state.tab = tab;
  $("#app").classList.add("panel-open");
  renderPanel();
}
function closePanel() { $("#app").classList.remove("panel-open"); }
function renderPanel(focusId) {
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === state.tab));
  const d = state.current;
  const body = $("#panel-body");
  if (!d) { $("#panel-sub").textContent = "Ask a question to see how it was answered"; body.innerHTML = `<div class="empty">No answer selected yet.</div>`; return; }
  $("#panel-sub").textContent = d.result.question;
  const view = { overview, evidence, rounds, compare, trace }[state.tab];
  body.innerHTML = view(d);
  if (state.tab === "trace" && !d.trace) loadTrace(d);
  if (focusId) {
    const card = body.querySelector(`[data-ev="${CSS.escape(focusId)}"]`);
    if (card) { card.scrollIntoView({ block: "center" }); card.classList.add("flash"); setTimeout(() => card.classList.remove("flash"), 1400); }
  }
}

function barRow(label, p, { tick, dim, tag } = {}) {
  return `<div class="bar-row"><span>${esc(label)}${tag ? `<span class="tag">${esc(tag)}</span>` : ""}</span>
    <span class="bar ${dim ? "dim" : ""}"><i style="width:${pct(p)}"></i>${tick != null ? `<span class="tick" style="left:${pct(tick)}"></span>` : ""}</span>
    <span class="num">${fmt(p)}</span></div>`;
}

function overview(d) {
  let h = "";
  if (d.ambiguity != null) {
    h += `<div><div class="block-title">1 · Is the question clear?</div>${barRow("P(too vague)", d.ambiguity, { tick: d.thresholds.ambiguity })}
      <div class="note">Red mark: asks for clarification before searching at ${fmt(d.thresholds.ambiguity, 1)} or above.</div></div>`;
  }
  if (d.ranking && d.ranking.length) {
    h += `<div><div class="block-title">2 · Where to look</div>` +
      d.ranking.map((r) => barRow(r.source, r.p_useful, { tick: d.thresholds.floor, dim: !r.searched, tag: r.searched ? "searched" : r.skipped ? "skipped" : "not reached" })).join("") +
      `<div class="note">P(source is useful), from the question and each source’s description. Red mark: sources below ${d.thresholds.floor} are skipped.</div></div>`;
  } else if (d.result.action === "clarify" && d.result.calls_used === 0) {
    h += `<div class="empty">Stopped before ranking sources: the question was too vague to search.</div>`;
  }
  if (d.history && new Set(d.history.map((x) => x.step)).size > 1) h += `<div><div class="block-title">3 · How evidence weights changed</div>${spark(d.history)}</div>`;
  if (d.conflicts && d.conflicts.length) {
    h += `<div><div class="block-title">Contradictions found</div>` +
      d.conflicts.map((c) => `<div class="note"><b>${esc(c.a)}</b> vs <b>${esc(c.b)}</b> · contradiction score ${fmt(c.contradiction_score)}</div>`).join("") + `</div>`;
  }
  return h || `<div class="empty">Nothing to show for this answer.</div>`;
}

function spark(history) {
  const steps = [...new Set(history.map((x) => x.step))].sort((a, b) => a - b);
  const ids = [...new Set(history.map((x) => x.id))];
  const W = 400, H = 130, px = (s) => 20 + ((s - steps[0]) / Math.max(1, steps.length - 1)) * (W - 40), py = (p) => 10 + (1 - p) * (H - 20);
  const lines = ids.map((id, i) => {
    const pts = history.filter((x) => x.id === id).map((x) => `${px(x.step).toFixed(1)},${py(x.p_support).toFixed(1)}`);
    const c = COLORS[i % COLORS.length];
    const dots = history.filter((x) => x.id === id).map((x) => `<circle cx="${px(x.step).toFixed(1)}" cy="${py(x.p_support).toFixed(1)}" r="3" fill="${c}"/>`).join("");
    return `<polyline fill="none" stroke="${c}" stroke-width="2" points="${pts.join(" ")}"/>${dots}`;
  }).join("");
  const legend = ids.map((id, i) => `<span style="--c:${COLORS[i % COLORS.length]}">${esc(id)}</span>`).join("");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-label="P(supports) per record across scoring steps">
    <line x1="20" x2="${W - 20}" y1="${py(0.5)}" y2="${py(0.5)}" stroke="currentColor" stroke-opacity=".15" stroke-dasharray="4 4"/>${lines}</svg>
    <div class="legend">${legend}</div><div class="note">P(supports) for each record after each scoring step, ${steps.length} steps.</div>`;
}

function evidence(d) {
  if (!d.evidence || !d.evidence.length) return `<div class="empty">No evidence was retrieved for this answer.</div>`;
  return `<div class="note" style="margin-top:0">Relevance and directness come from Jev (0–3). Credibility = authority × freshness, and settles conflicts.</div>` +
    d.evidence.map((e) => {
      const cls = e.status === "cited" ? "s-cited" : e.status.startsWith("lost") ? "s-lost" : e.status.startsWith("outdated") ? "s-old" : "s-unused";
      return `<div class="ev ${e.status === "cited" ? "cited" : ""}" data-ev="${esc(e.id)}">
        <div class="ev-head"><span class="ev-id">${esc(e.id)}</span><span class="ev-src">${esc(e.source)} · ${esc(e.date)}</span><span class="ev-status ${cls}">${esc(e.status)}</span></div>
        <div class="ev-text">${esc(e.text)}</div>
        <div class="ev-grid">
          ${barRow("relevance", e.relevance / 3)}${barRow("directness", e.directness / 3)}
          ${barRow("authority", e.authority)}${barRow("freshness", e.freshness)}
          ${barRow("credibility", e.credibility)}${barRow("P(supports)", e.p_support)}
        </div></div>`;
    }).join("");
}

function rounds(d) {
  if (!d.rounds || !d.rounds.length) return `<div class="empty">No retrieval rounds: the engine stopped before searching.</div>`;
  return d.rounds.map((r) => `<div class="round"><span class="round-n">${r.round}</span><div>
      <b>${esc(r.source)}</b> · new: ${esc(r.new)}
      <p>${r.p_sufficient != null ? `P(sufficient) ${fmt(r.p_sufficient)} · ` : ""}${r.p_underspecified != null ? `P(two meanings) ${fmt(r.p_underspecified)} · ` : ""}${esc(r.decision)}</p>
    </div></div>`).join("");
}

function compare(d) {
  const rows = [{ system: "Engine", result: d.result }, ...(d.comparisons || [])];
  if (rows.length === 1) return `<div class="empty">Turn on a baseline in Settings to compare on the same question and budget.</div>`;
  return rows.map(({ system, result: r }) => `<div class="cmp"><h4>${esc(system)} <span class="outcome o-${esc(r.action)}">${esc(OUTCOME[r.action] || r.action)}</span></h4>
      <div class="meta"><span class="chip">${r.calls_used}/${r.budget} retrievals</span><span class="chip">${fmt(r.latency_s, 1)}s</span>${r.citations.length ? `<span class="chip">cites ${esc(r.citations.join(", "))}</span>` : ""}</div>
      <p>${esc(r.answer)}</p></div>`).join("") +
    `<div class="note">B1 is the engine with only query-aware source ranking removed. B0 searches every source and checks nothing.</div>`;
}

function trace(d) {
  if (!d.trace) return `<div class="empty">Loading trace…</div>`;
  return `<div class="note" style="margin-top:0">Trace ${esc(d.result.trace_id)}: every decision is an event with an id and a parent.</div>` +
    d.trace.map((e) => {
      const body = Object.fromEntries(Object.entries(e).filter(([k]) => !["seq", "id", "parent", "type"].includes(k)));
      return `<details class="ev-log ${e.parent ? "child" : ""}"><summary><code>${esc(e.id)}</code> ${esc(e.type)}${e.parent ? ` <code>in ${esc(e.parent)}</code>` : ""}</summary>
        <pre>${esc(JSON.stringify(body, null, 2))}</pre></details>`;
    }).join("");
}
async function loadTrace(d) {
  try {
    const res = await fetch(`/api/trace/${encodeURIComponent(d.result.trace_id)}`);
    if (!res.ok) throw new Error();
    const t = await res.json();
    d.trace = t.events;
  } catch { d.trace = []; }
  if (state.current === d && state.tab === "trace") renderPanel();
}

// ---------- input ----------
function autosize(t) { t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 160) + "px"; }
function setSendState() {
  $("#idle-send").disabled = state.busy || !$("#idle-q").value.trim();
  $("#send").disabled = state.busy || !$("#q").value.trim();
}
function bindInput(ta, btn) {
  ta.addEventListener("input", () => { autosize(ta); setSendState(); });
  ta.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!btn.disabled) { const q = ta.value; ta.value = ""; autosize(ta); ask(q); } }
  });
  btn.addEventListener("click", () => { const q = ta.value; ta.value = ""; autosize(ta); ask(q); });
}

// ---------- events ----------
document.addEventListener("click", async (e) => {
  const t = e.target.closest("button");
  if (!t) return;
  if (t.dataset.chat) { openChat(t.dataset.chat); $("#app").classList.remove("menu-open"); return; }
  if (t.dataset.example) { ask(t.dataset.example); return; }
  const msg = t.closest(".msg");
  if (t.dataset.cite && msg) { state.current = msg._data; state.tab = "evidence"; openPanel(); renderPanel(t.dataset.cite); return; }
  if (t.hasAttribute("data-inspect") && msg) { state.current = msg._data; openPanel("overview"); return; }
  if (t.dataset.fb && msg && msg._data) {
    const helpful = t.dataset.fb === "1";
    try {
      const res = await fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ trace_id: msg._data.result.trace_id, helpful }) });
      const out = await res.json();
      if (res.ok) {
        msg.querySelectorAll("[data-fb]").forEach((b) => b.classList.toggle("on", b === t));
        renderSources(out.priors);
      }
    } catch { /* ignore */ }
    return;
  }
  if (t.dataset.tab) { state.tab = t.dataset.tab; renderPanel(); }
});

async function init() {
  applyTheme(store.get("cse.dark", window.matchMedia("(prefers-color-scheme: dark)").matches));
  $("#theme").addEventListener("click", () => applyTheme(!document.documentElement.classList.contains("dark")));
  $("#new-chat").addEventListener("click", newChat);
  $("#panel-toggle").addEventListener("click", () => ($("#app").classList.contains("panel-open") ? closePanel() : openPanel()));
  $("#panel-close").addEventListener("click", closePanel);
  $("#menu").addEventListener("click", () => $("#app").classList.toggle("menu-open"));
  ["#budget", "#cmp-b1", "#cmp-b0", "#adaptive"].forEach((s) => $(s).addEventListener("input", saveSettings));
  bindInput($("#idle-q"), $("#idle-send"));
  bindInput($("#q"), $("#send"));
  loadSettings();
  try {
    state.meta = await (await fetch("/api/meta")).json();
  } catch {
    $("#sources").innerHTML = `<div class="error">Server not reachable.</div>`;
    return;
  }
  renderSources();
  $("#models").innerHTML = `<div>Decisions: ${esc(state.meta.jev_model)}</div><div>Answers: ${esc(state.meta.answer_model)}</div>`;
  setStatus(state.meta.jev_disabled);
  $("#suggestions").innerHTML = state.meta.examples.map((x) =>
    `<button class="suggestion" data-example="${esc(x.question)}"><b>${esc(x.title)}</b><span>${esc(x.question)}</span></button>`).join("");
  renderHistory();
  $("#idle-q").focus();
}
init();
