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
  form { display: flex; gap: 0.5rem; }
  input[type=text] { flex: 1; padding: 0.5rem; }
  button { padding: 0.5rem 1rem; }
  #token { width: 100%; margin-bottom: 0.5rem; padding: 0.4rem; box-sizing: border-box; }
</style>
</head>
<body>
<h1>ARIA</h1>
<input id="token" type="password" placeholder="bearer token (ARIA_WEB_TOKEN)" />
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
</script>
</body>
</html>
"""
