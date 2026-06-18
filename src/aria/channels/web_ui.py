"""Static chat UI served by the web channel.

Zero external dependencies (no CDN, no build step) to keep ARIA fully
self-hosted: a small inline markdown renderer plus collapsible tool-call cards.
It POSTs to `/api/message` with the bearer token and renders the streamed SSE
response incrementally. Interactive tool approval posts decisions back to
`/api/permission`.

Security: assistant text is HTML-escaped *before* any markdown formatting and
only a safe subset is emitted (no raw-HTML passthrough), so streamed content
cannot inject markup. Tool args/results render via `textContent`, and links are
restricted to http(s) hrefs.
"""

INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff" />
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0b0b0b" />
<link rel="manifest" href="/manifest.json" />
<link rel="icon" href="/icon.svg" />
<title>ARIA</title>
<style>
  :root { color-scheme: light dark; --line: color-mix(in srgb, currentColor 16%, transparent); }
  body {
    font-family: system-ui, sans-serif; max-width: 48rem;
    margin: 0 auto; padding: 1rem; line-height: 1.5;
  }
  #log { margin: 1rem 0; min-height: 12rem; }
  .msg { margin: 0.5rem 0; }
  .msg.you { font-weight: 600; white-space: pre-wrap; }
  .msg.assistant > :first-child { margin-top: 0; }
  .msg.assistant > :last-child { margin-bottom: 0; }
  .msg.assistant pre {
    background: var(--line); padding: 0.6rem 0.8rem;
    border-radius: 6px; overflow-x: auto;
  }
  .msg.assistant code { font-family: ui-monospace, monospace; font-size: 0.92em; }
  .msg.assistant :not(pre) > code {
    background: var(--line); padding: 0.1rem 0.3rem; border-radius: 4px;
  }
  .tool-card {
    margin: 0.5rem 0; border: 1px solid var(--line);
    border-radius: 8px; padding: 0.3rem 0.7rem;
  }
  .tool-card summary { cursor: pointer; font-size: 0.9rem; opacity: 0.85; }
  .tool-card pre {
    margin: 0.4rem 0 0.2rem; font-size: 0.85rem;
    white-space: pre-wrap; word-break: break-word;
  }
  .tool-card .tool-result.pending { opacity: 0.6; }
  .tool-card .tool-result.error { color: #c0392b; }
  .perm {
    display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap;
    margin-top: 0.5rem; font-size: 0.9rem;
  }
  .perm button { padding: 0.2rem 0.7rem; }
  .perm .perm-status { opacity: 0.8; }
  .err { color: #c0392b; white-space: pre-wrap; margin: 0.5rem 0; }
  #chat { display: flex; gap: 0.5rem; }
  #chat input[type=text] { flex: 1; padding: 0.5rem; }
  button { padding: 0.5rem 1rem; }
  #token { width: 100%; margin-bottom: 0.5rem; padding: 0.4rem; box-sizing: border-box; }
  .topbar { display: flex; align-items: baseline; gap: 1rem; }
  .topbar h1 { margin: 0; }
  button.link {
    background: none; border: none; color: inherit; cursor: pointer;
    padding: 0; font-size: 0.95rem; text-decoration: underline;
  }
  #settings {
    border: 1px solid var(--line); border-radius: 8px;
    padding: 0.8rem 1rem; margin: 0.8rem 0;
  }
  #settings h2 { margin: 0 0 0.6rem; font-size: 1.1rem; }
  #settings label { display: block; margin: 0.5rem 0; font-size: 0.9rem; }
  #settings select, #settings input {
    display: block; margin-top: 0.2rem; padding: 0.35rem;
    min-width: 14rem; max-width: 100%; box-sizing: border-box;
  }
  #settings fieldset {
    border: 1px solid var(--line); border-radius: 8px;
    margin: 0.8rem 0 0; padding: 0.3rem 0.9rem 0.7rem;
  }
  #settings fieldset legend { font-size: 0.9rem; opacity: 0.85; padding: 0 0.3rem; }
  .key-status { font-size: 0.85rem; opacity: 0.8; margin: 0.6rem 0; }
  .settings-actions { display: flex; gap: 0.7rem; align-items: center; margin-top: 0.5rem; }
  .settings-msg { font-size: 0.9rem; opacity: 0.85; }
</style>
</head>
<body>
<div class="topbar">
  <h1>ARIA</h1>
  <button id="settings-toggle" type="button" class="link">Settings</button>
</div>
<input id="token" type="password" placeholder="bearer token (ARIA_WEB_TOKEN)" />
<section id="settings" hidden>
  <h2>Settings</h2>
  <form id="settings-form">
    <label>Provider
      <select name="provider">
        <option value="openai">openai</option>
        <option value="anthropic">anthropic</option>
      </select>
    </label>
    <label>Model
      <input name="model" type="text" autocomplete="off"
             placeholder="e.g. gpt-4o-mini or claude-sonnet-4-6" />
    </label>
    <label>Temperature
      <input name="temperature" type="number" min="0" max="2" step="0.1"
             placeholder="0.0 to 2.0 (default 0.7)" />
    </label>
    <label>Permission mode
      <select name="permission_mode">
        <option value="ask_each">ask_each</option>
        <option value="allow_readonly">allow_readonly</option>
        <option value="allow_all">allow_all</option>
      </select>
    </label>
    <label>Timezone
      <input name="timezone" type="text" autocomplete="off"
             placeholder="IANA name, e.g. Europe/Vienna (blank = UTC)" />
    </label>
    <label>Daily briefing (UTC)
      <input name="scheduler_daily_briefing" type="text"
             placeholder="e.g. 06:00 (blank = off)" />
    </label>
    <label>Weekly review (UTC)
      <input name="scheduler_weekly_review" type="text"
             placeholder="e.g. Monday 07:00 (blank = off)" />
    </label>
    <label>Max iterations
      <input name="max_iterations" type="text" disabled
             title="Configured in .aria.toml; takes effect at startup" />
    </label>
    <div class="settings-actions">
      <button type="submit">Save</button>
      <span id="settings-msg" class="settings-msg"></span>
    </div>
  </form>
  <fieldset class="keys">
    <legend>API keys</legend>
    <div id="key-status" class="key-status"></div>
    <label>OpenAI
      <input id="openai-key" type="password" autocomplete="off" placeholder="keep if blank" />
    </label>
    <label>Anthropic
      <input id="anthropic-key" type="password" autocomplete="off" placeholder="keep if blank" />
    </label>
    <div class="settings-actions">
      <button id="save-keys" type="button">Save keys</button>
      <span id="keys-msg" class="settings-msg"></span>
    </div>
  </fieldset>
</section>
<div id="log"></div>
<form id="chat">
  <input id="text" type="text" placeholder="Message ARIA..." autocomplete="off" />
  <button type="submit">Send</button>
</form>
<script>
const log = document.getElementById('log');
const tokenInput = document.getElementById('token');
tokenInput.value = localStorage.getItem('aria_token') || '';
tokenInput.addEventListener('change', () => localStorage.setItem('aria_token', tokenInput.value));

function scrollDown() { window.scrollTo(0, document.body.scrollHeight); }

// --- Markdown: escape FIRST, then emit a safe subset (no raw-HTML passthrough) ---
function escapeHtml(s) {
  // Escape quotes too: a " in a markdown link URL would otherwise break out of
  // the href="..." attribute and inject event handlers (DOM XSS).
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function inlineMd(s) {
  return s
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
             '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>');
}
function renderMd(src) {
  const lines = escapeHtml(src).split('\n');
  let html = '', para = [], listType = null, listBuf = [], inCode = false, code = [];
  const flushPara = () => {
    if (para.length) { html += '<p>' + inlineMd(para.join(' ')) + '</p>'; para = []; }
  };
  const flushList = () => {
    if (listType) {
      html += '<' + listType + '>' + listBuf.join('') + '</' + listType + '>';
      listBuf = []; listType = null;
    }
  };
  for (const line of lines) {
    if (/^```/.test(line)) {
      if (inCode) {
        html += '<pre><code>' + code.join('\n') + '</code></pre>';
        code = []; inCode = false;
      }
      else { flushPara(); flushList(); inCode = true; }
      continue;
    }
    if (inCode) { code.push(line); continue; }
    let m;
    if (m = line.match(/^(#{1,3}) (.*)$/)) {
      flushPara(); flushList();
      const n = m[1].length;
      html += '<h' + n + '>' + inlineMd(m[2]) + '</h' + n + '>';
    } else if (m = line.match(/^\s*[-*] (.*)$/)) {
      flushPara();
      if (listType !== 'ul') { flushList(); listType = 'ul'; }
      listBuf.push('<li>' + inlineMd(m[1]) + '</li>');
    } else if (m = line.match(/^\s*\d+\. (.*)$/)) {
      flushPara();
      if (listType !== 'ol') { flushList(); listType = 'ol'; }
      listBuf.push('<li>' + inlineMd(m[1]) + '</li>');
    } else if (line.trim() === '') {
      flushPara(); flushList();
    } else {
      flushList(); para.push(line);
    }
  }
  if (inCode) html += '<pre><code>' + code.join('\n') + '</code></pre>';
  flushPara(); flushList();
  return html;
}

// --- Incremental streaming render ---
let textEl = null, textBuf = '';
const cards = {};  // tool_call id -> { card, result }

function appendUser(text) {
  endTextRun();
  const el = document.createElement('div');
  el.className = 'msg you';
  el.textContent = 'you: ' + text;
  log.appendChild(el);
  scrollDown();
}
function appendText(t) {
  if (!textEl) {
    textEl = document.createElement('div');
    textEl.className = 'msg assistant';
    log.appendChild(textEl);
    textBuf = '';
  }
  textBuf += t;
  textEl.innerHTML = renderMd(textBuf);  // re-render only the live message; no full-log reflow
  scrollDown();
}
function endTextRun() { textEl = null; textBuf = ''; }

function toolCall(o) {
  endTextRun();
  const card = document.createElement('details');
  card.className = 'tool-card';
  const summary = document.createElement('summary');
  summary.textContent = 'tool: ' + o.name;
  const args = document.createElement('pre');
  args.className = 'tool-args';
  args.textContent = o.arguments;
  const result = document.createElement('pre');
  result.className = 'tool-result pending';
  result.textContent = 'waiting...';
  card.append(summary, args, result);
  log.appendChild(card);
  cards[o.id] = { card, result };
  scrollDown();
}
function toolStarted(o) { const c = cards[o.id]; if (c) c.result.textContent = 'running...'; }
function toolResult(o) {
  const c = cards[o.tool_call_id];
  if (!c) return;
  c.result.textContent = o.content || '(no output)';
  c.result.classList.remove('pending');
  if (o.is_error) { c.result.classList.add('error'); c.card.open = true; }
}
function showError(text) {
  endTextRun();
  const el = document.createElement('div');
  el.className = 'err';
  el.textContent = '[' + text + ']';
  log.appendChild(el);
  scrollDown();
}

// Approve/deny a tool the agent is blocked on; the decision POSTs to
// /api/permission, which unblocks the streaming turn server-side.
function permissionRequest(o) {
  const c = cards[o.id];
  const host = c ? c.card : log;
  if (c) c.card.open = true;
  const perm = document.createElement('div');
  perm.className = 'perm';
  const q = document.createElement('span');
  q.textContent = 'Run ' + o.name + '?';
  const allow = document.createElement('button');
  allow.type = 'button';
  allow.textContent = 'Approve';
  const deny = document.createElement('button');
  deny.type = 'button';
  deny.textContent = 'Deny';
  const status = document.createElement('span');
  status.className = 'perm-status';
  async function decide(decision) {
    allow.disabled = true;
    deny.disabled = true;
    try {
      const res = await fetch('/api/permission', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + tokenInput.value,
        },
        body: JSON.stringify({ id: o.id, decision }),
      });
      if (!res.ok) {
        console.error('permission POST failed', res.status);
        status.textContent = '(error ' + res.status + ', tap to retry)';
        allow.disabled = false; deny.disabled = false;
        return;
      }
      status.textContent = '-> ' + decision;
    } catch (err) {
      console.error('permission POST error', err);
      status.textContent = '(failed to send, tap to retry)';
      allow.disabled = false; deny.disabled = false;
    }
  }
  allow.addEventListener('click', () => decide('allow'));
  deny.addEventListener('click', () => decide('deny'));
  perm.append(q, allow, deny, status);
  host.appendChild(perm);
  scrollDown();
}

function handleBlock(block) {
  let event = 'message';
  const data = [];
  for (const line of block.split('\n')) {
    if (line.startsWith('event: ')) event = line.slice(7);
    else if (line.startsWith('data: ')) data.push(line.slice(6));
  }
  const text = data.join('\n');
  if (event === 'text') appendText(text);
  else if (event === 'tool_call') toolCall(JSON.parse(text));
  else if (event === 'tool_started') toolStarted(JSON.parse(text));
  else if (event === 'tool_result') toolResult(JSON.parse(text));
  else if (event === 'permission_request') permissionRequest(JSON.parse(text));
  else if (event === 'turn_complete') endTextRun();
  else if (event === 'error') showError(text);
}

document.getElementById('chat').addEventListener('submit', async (e) => {
  e.preventDefault();
  const input = document.getElementById('text');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  appendUser(text);

  const res = await fetch('/api/message', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + tokenInput.value },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) { showError('error ' + res.status); return; }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split('\n\n');
    buffer = blocks.pop();
    for (const block of blocks) handleBlock(block);
  }
  endTextRun();
});

// --- Settings panel ---
const settingsToggle = document.getElementById('settings-toggle');
const settingsSection = document.getElementById('settings');
const settingsForm = document.getElementById('settings-form');
const settingsMsg = document.getElementById('settings-msg');
const keyStatusEl = document.getElementById('key-status');
const SETTING_FIELDS =
  ['provider', 'model', 'permission_mode', 'timezone',
   'scheduler_daily_briefing', 'scheduler_weekly_review'];
let settingsLoaded = {};  // last server values, so Save sends only what changed

function authHeaders(extra) {
  return Object.assign({ 'Authorization': 'Bearer ' + tokenInput.value }, extra || {});
}
function renderKeyStatus(keys) {
  keyStatusEl.textContent = 'Source: ' +
    Object.entries(keys).map(([p, s]) => p + ' (' + s + ')').join(', ');
}
function formatValidationError(body) {
  if (body && Array.isArray(body.detail)) {
    return body.detail.map((d) => {
      const field = d.loc && d.loc.length ? d.loc[d.loc.length - 1] : 'value';
      return field + ': ' + d.msg;
    }).join('; ');
  }
  return 'check your values';
}

async function loadSettings() {
  settingsMsg.textContent = 'loading...';
  try {
    const res = await fetch('/api/settings', { headers: authHeaders() });
    if (!res.ok) { settingsMsg.textContent = 'failed to load (' + res.status + ')'; return; }
    const data = await res.json();
    settingsLoaded = data;
    for (const name of SETTING_FIELDS) {
      const field = settingsForm.elements[name];
      if (field) field.value = data[name] == null ? '' : data[name];
    }
    const temp = settingsForm.elements['temperature'];
    if (temp) temp.value = data.temperature == null ? '' : data.temperature;
    const maxIter = settingsForm.elements['max_iterations'];
    if (maxIter) maxIter.value = data.max_iterations == null ? '' : data.max_iterations;
    renderKeyStatus(data.keys || {});
    settingsMsg.textContent = '';
  } catch (err) {
    console.error('settings load failed', err);
    settingsMsg.textContent = 'failed to load';
  }
}

settingsToggle.addEventListener('click', () => {
  const opening = settingsSection.hidden;
  settingsSection.hidden = !opening;
  if (opening) loadSettings();
});

settingsForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  // Send only changed fields: unchanged provider/permission/scheduler would
  // otherwise trigger a spurious "restart required" notice from the server.
  const payload = {};
  for (const name of SETTING_FIELDS) {
    const field = settingsForm.elements[name];
    if (!field) continue;
    const value = field.value.trim();
    const original = settingsLoaded[name] == null ? '' : String(settingsLoaded[name]);
    if (value !== '' && value !== original) payload[name] = value;
  }
  const temp = settingsForm.elements['temperature'];
  if (temp && temp.value !== '') {
    const parsed = parseFloat(temp.value);
    if (!Number.isNaN(parsed) && parsed !== Number(settingsLoaded.temperature)) {
      payload.temperature = parsed;
    }
  }
  if (Object.keys(payload).length === 0) { settingsMsg.textContent = 'no changes'; return; }

  settingsMsg.textContent = 'saving...';
  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (res.status === 422) {
      const body = await res.json().catch(() => null);
      settingsMsg.textContent = 'invalid — ' + formatValidationError(body);
      return;
    }
    if (!res.ok) { settingsMsg.textContent = 'error ' + res.status; return; }
    const data = await res.json();
    settingsLoaded = data;
    renderKeyStatus(data.keys || {});
    settingsMsg.textContent = data.restart_required ? 'saved — restart ARIA to apply' : 'saved';
  } catch (err) {
    console.error('settings save failed', err);
    settingsMsg.textContent = 'failed to save';
  }
});

// --- API keys (stored server-side; never read back) ---
const saveKeysBtn = document.getElementById('save-keys');
const keysMsg = document.getElementById('keys-msg');
const KEY_INPUTS = {
  openai: document.getElementById('openai-key'),
  anthropic: document.getElementById('anthropic-key'),
};

saveKeysBtn.addEventListener('click', async () => {
  const entries = Object.entries(KEY_INPUTS)
    .map(([provider, el]) => [provider, el.value.trim()])
    .filter(([, value]) => value !== '');
  if (entries.length === 0) { keysMsg.textContent = 'enter a key first'; return; }

  keysMsg.textContent = 'saving...';
  try {
    for (const [provider, key] of entries) {
      const res = await fetch('/api/settings/keys', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ provider, key }),
      });
      if (!res.ok) { keysMsg.textContent = provider + ': error ' + res.status; return; }
    }
    for (const el of Object.values(KEY_INPUTS)) el.value = '';  // don't keep keys in the DOM
    keysMsg.textContent = 'saved — restart ARIA to apply';
    loadSettings();  // refresh env/file/unset status
  } catch (err) {
    console.error('keys save failed', err);
    keysMsg.textContent = 'failed to save';
  }
});

// --- PWA: register the service worker (app-shell cache + offline shell) ---
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch((err) =>
      console.error('service worker registration failed', err));
  });
}
</script>
</body>
</html>
"""


# PWA web app manifest (served at /manifest.json) — makes ARIA installable.
MANIFEST: dict[str, object] = {
    "name": "ARIA",
    "short_name": "ARIA",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "background_color": "#0b0b0b",
    "theme_color": "#0b0b0b",
    "icons": [
        {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
    ],
}


# App-shell service worker (served at /sw.js): precache the shell so it loads
# offline; network-first for /api/* so auth'd/streamed responses are never stale.
SERVICE_WORKER_JS = r"""const CACHE = 'aria-shell-v2';
const SHELL = ['/', '/manifest.json', '/icon.svg'];
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))));
  self.clients.claim();
});
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
    return;
  }
  // Network-first for the app shell so code changes appear without a manual cache
  // bump; refresh the cache on each hit and fall back to it only when offline.
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request)));
});
"""


# Inline SVG app icon (scalable, so no binary asset ships with the app).
ICON_SVG = r"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192">
  <rect width="192" height="192" rx="36" fill="#0b0b0b" />
  <text x="96" y="134" font-family="system-ui, sans-serif" font-size="120"
        font-weight="700" fill="#ffffff" text-anchor="middle">A</text>
</svg>
"""
