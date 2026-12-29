// Demo UI of the Research Assistant API (same file in Sessions 03 and 04).
// The browser's EventSource only sends GET without headers, so a run (POST + Authorization header) is read with
// fetch() + ReadableStream and the text/event-stream body is parsed here.
const $ = (id) => document.getElementById(id);
const state = { token: sessionStorage.getItem("token") || "", auth: null, mode: "signin", sessionId: null, busy: false,
  me: null };

// ── HTTP ──────────────────────────────────────────────────────────────────────
// Every error body is application/problem+json: {title, status, detail, request_id}
function problemText(p, fallback) {
  const detail = Array.isArray(p.errors) ? p.errors.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join("; ") : p.detail;
  return `${p.title || fallback}: ${detail}${p.request_id ? ` (request_id ${p.request_id})` : ""}`;
}

async function api(path, options = {}) {
  const res = await fetch(path, { ...options, headers: { Authorization: `Bearer ${state.token}`,
    "Content-Type": "application/json", ...(options.headers || {}) } });
  if (res.status === 401) { signOut("Please sign in again."); throw new Error("Unauthorized"); }
  if (!res.ok) throw new Error(problemText(await res.json().catch(() => ({})), res.statusText));
  return res;
}
const getJSON = async (path) => (await api(path)).json();

async function* sseEvents(res) {
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer = (buffer + value).replace(/\r\n?/g, "\n");
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {  // one event ends with a blank line
      const block = buffer.slice(0, cut); buffer = buffer.slice(cut + 2);
      const ev = { event: "message", data: "" };
      for (const line of block.split("\n")) {
        if (!line || line.startsWith(":")) continue;  // ": ping" keep-alive comments
        const i = line.indexOf(":");
        const field = i < 0 ? line : line.slice(0, i), val = i < 0 ? "" : line.slice(i + 1).replace(/^ /, "");
        if (field === "data") ev.data += (ev.data ? "\n" : "") + val; else ev[field] = val;
      }
      if (ev.data) yield { event: ev.event, data: JSON.parse(ev.data) };
    }
  }
}

// ── Rendering (text is escaped before the small Markdown subset is applied) ──────
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; };
const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function markdown(src) {
  const inline = (s) => esc(s)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s)<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  let html = "", list = false;
  for (const line of src.split("\n")) {
    const item = line.match(/^\s*[-*] (.*)$/);
    if (item) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(item[1])}</li>`; continue; }
    if (list) { html += "</ul>"; list = false; }
    const head = line.match(/^#{1,3} (.*)$/);
    if (head) html += `<h3>${inline(head[1])}</h3>`;
    else if (line.trim()) html += `<p>${inline(line)}</p>`;
  }
  return html + (list ? "</ul>" : "");
}

const conversation = $("conversation");
const scroll = () => { conversation.scrollTop = conversation.scrollHeight; };
function showConversation() { $("empty").hidden = true; conversation.hidden = false; }

// One agent turn: a collapsible activity log, the streamed answer, a line with what the run used.
function agentTurn() {
  const turn = el("div", "msg-agent");
  const activity = el("details", "activity"), summary = el("summary"), steps = el("ol");
  activity.append(summary, steps);
  const answer = el("div", "typing");
  turn.append(activity, answer);
  conversation.append(turn);
  let tools = 0, text = "", meta = {};
  summary.textContent = "Working…";
  return {
    metadata(m) { meta = m; },  // Session 06: the prompt version and the Langfuse trace of this run
    step(kind, detail) {
      const li = el("li"); li.append(el("span", "kind", kind), detail); steps.append(li);
      if (kind === "tool_call") tools += 1;
      summary.textContent = `Working… ${tools} tool call${tools === 1 ? "" : "s"}`; scroll();
    },
    token(t) { text += t; answer.innerHTML = markdown(text); scroll(); },
    done(d) {
      answer.className = ""; answer.innerHTML = markdown(d.answer || text);
      summary.textContent = `Done · ${tools} tool call${tools === 1 ? "" : "s"} · ${d.seconds} s`;
      turn.append(el("div", "stats", `${d.model_calls} model calls · ${d.input_tokens.toLocaleString()} input / ` +
        `${d.output_tokens.toLocaleString()} output tokens` + (meta.prompt ? ` · ${meta.prompt} · trace ${meta.trace_id.slice(0, 8)}` : "")));
      if (!tools) activity.remove();
      scroll();
    },
    error(message) { answer.className = ""; if (!tools) activity.remove(); turn.append(el("div", "notice error", message)); scroll(); },
  };
}

// ── Sessions ────────────────────────────────────────────────────────────────────
function setSession(session) {
  state.sessionId = session ? session.session_id : null;
  $("session-title").textContent = session ? session.title : "New session";
  $("session-id").hidden = !session;
  if (session) $("session-id").textContent = session.session_id.slice(0, 8);
  history.replaceState(null, "", session ? `#session=${session.session_id}` : location.pathname);  // refresh reopens it
}

async function loadSessions() {
  const sessions = await getJSON("/v1/sessions");  // newest first
  const nav = $("sessions"); nav.replaceChildren();
  for (const s of sessions) {
    const b = el("button", `session${s.session_id === state.sessionId ? " active" : ""}`);
    b.type = "button";
    b.append(el("span", "t", s.title), el("span", "id", s.session_id.slice(0, 8)));
    b.onclick = () => openSession(s.session_id);
    nav.append(b);
  }
}

async function openSession(id) {
  if (state.busy) return;
  const s = await getJSON(`/v1/sessions/${id}`);
  setSession(s); conversation.replaceChildren(); showConversation();
  for (const m of s.messages) {
    if (m.role === "user") conversation.append(el("div", "msg-user", m.content));
    else { const div = el("div", "msg-agent"); div.innerHTML = markdown(m.content); conversation.append(div); }
  }
  scroll(); loadSessions();
}

function newSession() {
  if (state.busy) return;
  setSession(null); conversation.replaceChildren(); conversation.hidden = true; $("empty").hidden = false;
  loadSessions(); $("input").focus();
}

// ── One run: each event of the stream updates the turn ───────────────────────────
function setBusy(on) { state.busy = on; $("send").disabled = on || !$("input").value.trim(); }

async function send(text) {
  setBusy(true);  // before the first await: a second Enter must not start a second run
  showConversation(); conversation.append(el("div", "msg-user", text)); scroll();
  const me = state.me;
  if (me && me.runs_per_day && me.runs_today >= me.runs_per_day) {  // the server checks too; this avoids an empty session
    conversation.append(el("div", "notice error", "Daily limit reached. It resets at 00:00 UTC.")); setBusy(false); return;
  }
  const turn = agentTurn();
  try {
    if (!state.sessionId) {
      setSession(await (await api("/v1/sessions", { method: "POST" })).json());
      $("session-title").textContent = text.length > 60 ? `${text.slice(0, 60)}…` : text;  // the server names it the same way
    }
    const res = await api(`/v1/sessions/${state.sessionId}/runs`, { method: "POST", body: JSON.stringify({ message: text }) });
    for await (const { event, data } of sseEvents(res)) {
      if (event === "metadata") turn.metadata(data);
      else if (event === "token") turn.token(data.text);
      else if (event === "tool_call") turn.step("tool_call", `${data.name}(${JSON.stringify(data.args).slice(0, 90)})`);
      else if (event === "tool_result") turn.step("tool_result", `${data.name} → ${data.status}`);
      else if (event === "done") turn.done(data);
      else if (event === "error") turn.error(problemText(data, "Error"));
    }
  } catch (err) { if (err.message !== "Unauthorized") turn.error(err.message); }
  setBusy(false);
  if (state.token) { loadSessions(); loadMe(); }
}

// ── Sign in ─────────────────────────────────────────────────────────────────────
// Accounts (Session 04) if the server has GET /auth/config, demo tokens otherwise (Sessions 02-03).
async function detectAuth() {
  const res = await fetch("/auth/config");
  state.auth = res.ok ? await res.json() : null;
  const accounts = !!state.auth;
  $("tabs").hidden = !accounts;
  for (const id of ["username", "password"]) { $(id).hidden = !accounts; $(id).required = accounts; }
  $("token").hidden = accounts; $("token").required = !accounts;
  $("signin-hint").textContent = accounts
    ? "Usernames: lowercase letters, digits, _ · passwords: 8+ characters."
    : "Demo tokens are in data/users.json (alice-dev-token, bob-dev-token).";
  setMode("signin");
}

function setMode(mode) {
  state.mode = mode;
  const signup = mode === "signup";
  $("tab-signin").classList.toggle("active", !signup);
  $("tab-signup").classList.toggle("active", signup);
  $("name").hidden = !signup; $("name").required = signup;
  const code = signup && state.auth && state.auth.invite_code_required;
  $("code").hidden = !code; $("code").required = !!code;
  $("auth-submit").textContent = signup ? "Create account" : "Sign in";
  $("password").autocomplete = signup ? "new-password" : "current-password";
  $("signin-error").textContent = signup && state.auth && !state.auth.signup_open ? "Sign-up is closed." : "";
}

async function login(username, password) {  // OAuth2 password flow: form fields, not JSON
  const res = await fetch("/auth/token", { method: "POST", body: new URLSearchParams({ username, password }) });
  const body = await res.json();
  if (!res.ok) throw new Error(problemText(body, "Sign-in failed"));
  return body.access_token;
}

async function submitAuth(e) {
  e.preventDefault();
  try {
    if (!state.auth) return await enter($("token").value.trim());
    const username = $("username").value.trim().toLowerCase(), password = $("password").value;
    if (state.mode === "signup") {
      const res = await fetch("/auth/signup", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password, name: $("name").value.trim(), invite_code: $("code").value.trim() || null }) });
      if (!res.ok) throw new Error(problemText(await res.json(), "Sign-up failed"));
    }
    await enter(await login(username, password));
  } catch (err) { if (err.message !== "Unauthorized") $("signin-error").textContent = err.message; }
}

async function loadMe() {
  const me = state.me = await getJSON("/v1/me");
  $("who").textContent = me.name; $("avatar").textContent = me.name[0].toUpperCase();
  $("usage").textContent = me.runs_per_day ? `${me.runs_today} / ${me.runs_per_day} runs today` : "";
  return me;
}

async function enter(token) {
  state.token = token;
  const me = await loadMe();  // 401 here -> back to the sign-in form
  sessionStorage.setItem("token", token);
  $("signin").hidden = true; $("app").hidden = false;
  $("greeting").textContent = `Hello, ${me.name}`;
  getJSON("/v1/info").then((i) => { $("info").textContent = [`v${i.version}`, i.model, i.prompt, i.revision, i.git_sha && i.git_sha.slice(0, 7)].filter(Boolean).join(" · "); });
  const fromUrl = new URLSearchParams(location.hash.slice(1)).get("session");
  if (fromUrl) await openSession(fromUrl).catch(() => newSession()); else newSession();
}

function signOut(message = "") {
  sessionStorage.removeItem("token"); state.token = "";
  $("app").hidden = true; $("signin").hidden = false; $("signin-error").textContent = message;
  $("password").value = ""; $("token").value = "";
}

$("tab-signin").onclick = () => setMode("signin");
$("tab-signup").onclick = () => setMode("signup");
$("auth-form").onsubmit = submitAuth;
// Accounts: tell the server, so this token (and every other one of the user) stops working, not only in this tab.
$("signout").onclick = () => { if (state.auth) api("/auth/logout", { method: "POST" }).catch(() => {}); signOut(); };
$("new").onclick = newSession;
$("session-id").onclick = () => navigator.clipboard?.writeText(state.sessionId);

// Composer. Vietnamese Telex (and CJK) input methods compose a word before committing it: Enter must wait for the
// commit, otherwise the message is sent without its last word.
const input = $("input");
let composing = false, sendAfterComposition = false;
input.addEventListener("compositionstart", () => { composing = true; });
input.addEventListener("compositionend", () => {
  composing = false;
  if (sendAfterComposition) { sendAfterComposition = false; setTimeout(submitInput, 0); }
});
input.oninput = () => { input.style.height = "auto"; input.style.height = `${input.scrollHeight}px`; setBusy(state.busy); };
input.onkeydown = (e) => {
  if (!(e.key === "Enter" || e.code === "NumpadEnter") || e.shiftKey) return;
  e.preventDefault();
  if (composing || e.isComposing || e.keyCode === 229) { sendAfterComposition = true; return; }
  setTimeout(submitInput, 0);  // next tick: a late commit from the input method lands in the box first
};
$("composer").onsubmit = (e) => { e.preventDefault(); submitInput(); };

function submitInput() {
  const text = input.value.trim();
  if (!text || state.busy) return;
  input.value = ""; input.style.height = "auto"; send(text);
}

detectAuth().then(() => { if (state.token) enter(state.token).catch(() => signOut()); });
