/* ── State ─────────────────────────────────────────────────────────── */
const chatArea = document.getElementById('chatArea');
const chatForm = document.getElementById('chatForm');
const userInput = document.getElementById('userInput');
const sendBtn = document.getElementById('sendBtn');

let history = []; // [{role: 'user'|'assistant', content: '...'}]

/* ── Helpers ────────────────────────────────────────────────────────── */

/**
 * Auto-grow textarea up to its CSS max-height.
 */
function autoResize() {
  userInput.style.height = 'auto';
  userInput.style.height = Math.min(userInput.scrollHeight, 120) + 'px';
}

/**
 * Scroll the chat window to the bottom.
 */
function scrollToBottom() {
  chatArea.scrollTop = chatArea.scrollHeight;
}

/**
 * Convert plain text (with URLs) into HTML with clickable links.
 * All other characters are HTML-escaped to prevent XSS.
 */
function renderText(text) {
  // Escape HTML special characters
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  // Convert bare URLs to <a> links
  const linked = escaped.replace(
    /(https?:\/\/[^\s<>"]+)/g,
    '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>'
  );

  return linked;
}

/**
 * Append a message bubble to the chat area.
 * @param {'user'|'assistant'|'error'} role
 * @param {string} text
 * @returns {HTMLElement} the appended message element
 */
function appendMessage(role, text) {
  const msgDiv = document.createElement('div');
  msgDiv.className = `message ${role}`;

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.innerHTML = renderText(text);

  msgDiv.appendChild(bubble);
  chatArea.appendChild(msgDiv);
  scrollToBottom();
  return msgDiv;
}

/**
 * Show the typing indicator and return it so it can be removed later.
 */
function showTypingIndicator() {
  const msgDiv = document.createElement('div');
  msgDiv.className = 'message assistant typing';
  msgDiv.setAttribute('aria-label', 'Agent is typing');

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  for (let i = 0; i < 3; i++) {
    const dot = document.createElement('span');
    dot.className = 'dot';
    bubble.appendChild(dot);
  }

  msgDiv.appendChild(bubble);
  chatArea.appendChild(msgDiv);
  scrollToBottom();
  return msgDiv;
}

/* ── Send message ───────────────────────────────────────────────────── */

async function sendMessage(text) {
  // Disable input while waiting
  userInput.disabled = true;
  sendBtn.disabled = true;

  appendMessage('user', text);
  history.push({ role: 'user', content: text });

  const typingEl = showTypingIndicator();

  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, history: history.slice(0, -1) }),
    });

    const data = await res.json();

    typingEl.remove();

    if (!res.ok || data.error) {
      const errText = data.error || 'An unexpected error occurred. Please try again.';
      appendMessage('error', errText);
    } else {
      appendMessage('assistant', data.reply);
      history.push({ role: 'assistant', content: data.reply });

      // Cap history at 40 entries (20 turns) to avoid unbounded growth
      if (history.length > 40) {
        history = history.slice(history.length - 40);
      }
    }
  } catch (_err) {
    typingEl.remove();
    appendMessage('error', 'Could not reach the help agent. Please check your connection and try again.');
  } finally {
    userInput.disabled = false;
    sendBtn.disabled = false;
    userInput.focus();
  }
}

/* ── Event listeners ────────────────────────────────────────────────── */

userInput.addEventListener('input', autoResize);

// Allow Shift+Enter for newlines; Enter alone submits
userInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    chatForm.dispatchEvent(new Event('submit'));
  }
});

chatForm.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = userInput.value.trim();
  if (!text) return;
  userInput.value = '';
  autoResize();
  sendMessage(text);
});
