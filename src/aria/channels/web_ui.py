"""Static chat UI served by the web channel (Phase 1).

Zero external dependencies (no CDN) to keep ARIA fully self-hosted. It POSTs to
`/api/message` with the bearer token and renders the streamed SSE response.
Richer rendering (markdown, tool-call cards) arrives in Phase 2.
"""

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ARIA</title>
<style>
  :root { color-scheme: light dark; }
  body { font-family: system-ui, sans-serif; max-width: 48rem; margin: 0 auto; padding: 1rem; }
  #log { white-space: pre-wrap; line-height: 1.5; margin: 1rem 0; min-height: 12rem; }
  .you { font-weight: 600; }
  .tool { opacity: 0.7; font-style: italic; }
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

function append(text, cls) {
  const span = document.createElement('span');
  if (cls) span.className = cls;
  span.textContent = text;
  log.appendChild(span);
  window.scrollTo(0, document.body.scrollHeight);
}

function handleBlock(block) {
  let event = 'message';
  const data = [];
  for (const line of block.split('\\n')) {
    if (line.startsWith('event: ')) event = line.slice(7);
    else if (line.startsWith('data: ')) data.push(line.slice(6));
  }
  const text = data.join('\\n');
  if (event === 'text') append(text);
  else if (event === 'tool_call') append('\\n[tool: ' + text + ']\\n', 'tool');
  else if (event === 'error') append('\\n[error: ' + text + ']\\n', 'tool');
}

document.getElementById('chat').addEventListener('submit', async (e) => {
  e.preventDefault();
  const input = document.getElementById('text');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  append('\\nyou: ', 'you');
  append(text + '\\n');

  const res = await fetch('/api/message', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer ' + tokenInput.value,
    },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) { append('\\n[error ' + res.status + ']\\n', 'tool'); return; }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split('\\n\\n');
    buffer = blocks.pop();
    for (const block of blocks) handleBlock(block);
  }
});
</script>
</body>
</html>
"""
