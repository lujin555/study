const $ = (id) => document.getElementById(id);

let currentSessionId = null;
let isLoading = false;
let abortController = null;
let ragEnabled = localStorage.getItem('ragEnabled') === 'true';

let sidebarEl = null;
let sidebarOverlay = null;

marked.setOptions({
  breaks: true,
  gfm: true,
  highlight: function (code, lang) {
    try {
      if (lang && hljs.getLanguage(lang)) {
        return hljs.highlight(code, { language: lang }).value;
      }
      return hljs.highlightAuto(code).value;
    } catch (e) {
      return code;
    }
  }
});

document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  initSidebar();
  loadSessions();
  bindEvents();
  loadRagState();
  autoResizeTextarea();
});

function initTheme() {
  const saved = localStorage.getItem('theme');
  if (saved === 'dark' || (!saved && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    document.documentElement.setAttribute('data-theme', 'dark');
    $('themeLabel').textContent = '浅色模式';
    $('hljs-light').disabled = true;
    $('hljs-dark').disabled = false;
  }
}

function initSidebar() {
  sidebarEl = document.querySelector('.sidebar');
  sidebarOverlay = document.createElement('div');
  sidebarOverlay.className = 'sidebar-overlay';
  document.body.appendChild(sidebarOverlay);
  sidebarOverlay.addEventListener('click', closeSidebar);
}

function closeSidebar() {
  if (window.innerWidth <= 768) {
    sidebarEl.classList.remove('open');
    sidebarOverlay.classList.remove('show');
  }
}

function openSidebar() {
  sidebarEl.classList.add('open');
  sidebarOverlay.classList.add('show');
}

function bindEvents() {
  $('themeToggle').addEventListener('click', toggleTheme);
  $('newChatBtn').addEventListener('click', createNewSession);
  $('toggleSidebar').addEventListener('click', () => {
    sidebarEl.classList.contains('open') ? closeSidebar() : openSidebar();
  });
  $('chatForm').addEventListener('submit', handleSend);
  $('messageInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend(e);
    }
  });

  // 设置面板事件
  $('settingsBtn').addEventListener('click', openSettings);
  $('modalOverlay').addEventListener('click', closeSettings);
  $('cancelSettingsBtn').addEventListener('click', closeSettings);
  $('saveSettingsBtn').addEventListener('click', saveSettings);
}

function toggleTheme() {
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  if (isDark) {
    document.documentElement.removeAttribute('data-theme');
    $('themeLabel').textContent = '深色模式';
    $('hljs-light').disabled = false;
    $('hljs-dark').disabled = true;
    localStorage.setItem('theme', 'light');
  } else {
    document.documentElement.setAttribute('data-theme', 'dark');
    $('themeLabel').textContent = '浅色模式';
    $('hljs-light').disabled = true;
    $('hljs-dark').disabled = false;
    localStorage.setItem('theme', 'dark');
  }
}

async function loadSessions() {
  try {
    const res = await fetch('/api/sessions');
    const json = await res.json();
    if (json.code === 200) {
      renderSessions(json.data);
    }
  } catch (e) {
    console.error('加载会话失败:', e);
  }
}

function renderSessions(sessions) {
  const list = $('sessionsList');
  list.innerHTML = '';
  if (!sessions.length) {
    list.innerHTML = '<div style="padding:20px;color:var(--text-tertiary);text-align:center;font-size:13px;">暂无对话</div>';
    return;
  }
  sessions.forEach((s) => {
    const item = document.createElement('div');
    item.className = 'session-item' + (s.id === currentSessionId ? ' active' : '');
    item.dataset.sessionId = s.id;
    item.innerHTML = `
      <span class="session-title"></span>
      <button class="session-delete" title="删除">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-2 14a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
      </button>
    `;
    item.querySelector('.session-title').textContent = s.title;
    item.addEventListener('click', (e) => {
      if (e.target.closest('.session-delete')) return;
      selectSession(s.id);
    });
    item.querySelector('.session-delete').addEventListener('click', async (e) => {
      e.stopPropagation();
      await deleteSession(s.id);
    });
    list.appendChild(item);
  });
}

async function selectSession(sessionId) {
  currentSessionId = sessionId;
  const json = await fetchJson(`/api/sessions/${sessionId}/messages`);
  if (!json) return;

  document.querySelectorAll('.session-item').forEach((el) => el.classList.remove('active'));
  const activeItem = document.querySelector(`.session-item[data-session-id="${sessionId}"]`);
  if (activeItem) activeItem.classList.add('active');

  clearMessages();

  const messages = json.data || [];
  messages.forEach((m) => appendMessage(m.role, m.content, false));

  const sessionsRes = await fetch('/api/sessions');
  const sessionsJson = await sessionsRes.json();
  const session = sessionsJson.data.find((s) => s.id === sessionId);
  if (session) {
    $('chatTitle').textContent = session.title;
  }

  scrollToBottom();
  closeSidebar();
}

async function createNewSession() {
  try {
    const res = await fetch('/api/sessions', { method: 'POST' });
    const json = await res.json();
    if (json.code === 200) {
      currentSessionId = json.data.id;
      $('chatTitle').textContent = json.data.title;
      clearMessages();
      const w = $('welcome');
      if (w) w.style.display = 'flex';
      loadSessions();
      closeSidebar();
    }
  } catch (e) {
    console.error('创建会话失败:', e);
  }
}

async function deleteSession(sessionId) {
  if (!confirm('确定删除这个会话吗？')) return;
  try {
    await fetch(`/api/sessions/${sessionId}`, { method: 'DELETE' });
    if (sessionId === currentSessionId) {
      currentSessionId = null;
      $('chatTitle').textContent = '新对话';
      clearMessages();
      const w = $('welcome');
      if (w) w.style.display = 'flex';
    }
    loadSessions();
  } catch (e) {
    console.error('删除会话失败:', e);
  }
}

async function fetchJson(url, opts = {}) {
  try {
    const res = await fetch(url, opts);
    return await res.json();
  } catch (e) {
    console.error('请求失败:', e);
    return null;
  }
}

async function handleSend(e) {
  if (e) e.preventDefault();
  const input = $('messageInput');
  const message = input.value.trim();
  if (!message || isLoading) return;

  if (!currentSessionId) {
    await createNewSession();
    if (!currentSessionId) return;
  }

  sendMessage(message);

  input.value = '';
  autoResizeTextarea();
}

async function sendMessage(message) {
  if (!currentSessionId) return;

  isLoading = true;
  setSendButtonState(true);
  const w = $('welcome');
  if (w) w.style.display = 'none';

  appendMessage('user', message, true);
  scrollToBottom();

  await streamAssistantReply(message, false);
}

async function streamAssistantReply(message, regenerate) {
  const assistantEl = appendMessage('assistant', '', true);
  const bubbleContent = assistantEl.querySelector('.bubble-content');
  bubbleContent.classList.add('typing-cursor');
  let fullContent = '';

  try {
    abortController = new AbortController();

    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: currentSessionId,
        message,
        regenerate,
        use_rag: ragEnabled
      }),
      signal: abortController.signal
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        try {
          const data = JSON.parse(line.slice(6));
          if (data.content) {
            fullContent += data.content;
            bubbleContent.textContent = fullContent;
            scrollToBottom();
          }
          if (data.done) {
            currentSessionId = data.session_id || currentSessionId;
            if (fullContent.trim()) {
              bubbleContent.innerHTML = DOMPurify.sanitize(marked.parse(fullContent));
            }
            loadSessions();
          }
          if (data.title_update) {
            const sid = data.session_id;
            const item = document.querySelector(`.session-item[data-session-id="${sid}"]`);
            if (item) item.querySelector('.session-title').textContent = data.title_update;
            if (sid === currentSessionId) $('chatTitle').textContent = data.title_update;
          }
          if (data.code === 500) {
            bubbleContent.textContent = '⚠️ 出错了：' + (data.msg || '未知错误');
          }
        } catch (e) {
          // 忽略异常帧
        }
      }
    }

    if (fullContent.trim()) {
      bubbleContent.innerHTML = DOMPurify.sanitize(marked.parse(fullContent));
    } else if (!bubbleContent.textContent.includes('出错了')) {
      bubbleContent.textContent = '未收到回复';
    }
  } catch (err) {
    if (err.name === 'AbortError') {
      if (fullContent.trim()) {
        bubbleContent.innerHTML = DOMPurify.sanitize(marked.parse(fullContent));
        const note = document.createElement('div');
        note.className = 'stop-note';
        note.textContent = '已停止生成，已生成的部分已保存';
        bubbleContent.appendChild(note);
      } else {
        bubbleContent.textContent = '已停止生成';
      }
    } else {
      bubbleContent.textContent = '⚠️ 网络错误：' + err.message;
    }
  } finally {
    bubbleContent.classList.remove('typing-cursor');
    abortController = null;
    isLoading = false;
    setSendButtonState(false);
  }
}

function stopGeneration() {
  if (abortController) {
    abortController.abort();
    abortController = null;
    isLoading = false;
    setSendButtonState(false);
  }
}

async function editMessage(msgIndex) {
  if (isLoading || !currentSessionId) return;
  const messagesEl = $('messages');
  const allMsgEls = Array.from(messagesEl.querySelectorAll('.message'));
  const targetMsg = allMsgEls[msgIndex];
  if (!targetMsg) return;

  const content = targetMsg.querySelector('.bubble-content').textContent;
  $('messageInput').value = content;
  $('messageInput').focus();
  autoResizeTextarea();

  await fetch(`/api/sessions/${currentSessionId}/messages?from_index=${msgIndex}`, { method: 'DELETE' });

  for (let i = allMsgEls.length - 1; i >= msgIndex; i--) {
    allMsgEls[i].remove();
  }

  if (messagesEl.querySelectorAll('.message').length === 0) {
    const w = $('welcome');
    if (w) w.style.display = 'flex';
  }
}

async function regenerateMessage(idx) {
  if (isLoading || !currentSessionId) return;
  const messagesEl = $('messages');
  const allMsgEls = Array.from(messagesEl.querySelectorAll('.message'));
  const target = allMsgEls[idx];
  if (!target || !target.classList.contains('assistant')) return;

  // 找到这条 AI 回复前面的用户消息作为重新生成的输入
  let userMsg = null;
  for (let i = idx - 1; i >= 0; i--) {
    if (allMsgEls[i].classList.contains('user')) {
      userMsg = allMsgEls[i];
      break;
    }
  }
  if (!userMsg) return;
  const content = userMsg.querySelector('.bubble-content').textContent;

  // 截断该条回复及之后的内容
  for (let i = allMsgEls.length - 1; i >= idx; i--) {
    allMsgEls[i].remove();
  }
  const res = await fetch(`/api/sessions/${currentSessionId}/messages?from_index=${idx}`, { method: 'DELETE' });
  if (!res.ok) return;

  await streamAssistantReply(content, true);
}

function clearMessages() {
  const messagesEl = $('messages');
  const welcomeEl = $('welcome');
  messagesEl.innerHTML = '';
  if (welcomeEl) messagesEl.appendChild(welcomeEl);
}

function appendMessage(role, content, showAvatar) {
  const messagesEl = $('messages');
  const msgEl = document.createElement('div');
  msgEl.className = `message ${role}`;

  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  avatar.textContent = role === 'user' ? '我' : 'AI';
  msgEl.appendChild(avatar);

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  const bubbleContent = document.createElement('div');
  bubbleContent.className = 'bubble-content';
  bubbleContent.textContent = content;
  bubble.appendChild(bubbleContent);
  msgEl.appendChild(bubble);

  // 当前消息在 DOM 中的索引（追加前计算）
  const msgCount = messagesEl.querySelectorAll('.message').length;

  // 用户消息：添加编辑按钮
  if (role === 'user') {
    const actionsDiv = document.createElement('div');
    actionsDiv.className = 'message-actions';
    const editBtn = document.createElement('button');
    editBtn.className = 'msg-action-btn';
    editBtn.textContent = '编辑';
    editBtn.title = '编辑后重新发送';
    editBtn.onclick = () => editMessage(msgCount);
    actionsDiv.appendChild(editBtn);
    msgEl.appendChild(actionsDiv);
  }

  // AI 消息：新生成的回复，添加重新生成按钮（绑定到本条消息的索引）
  if (role === 'assistant' && showAvatar) {
    const actionsDiv = document.createElement('div');
    actionsDiv.className = 'message-actions';
    const regenBtn = document.createElement('button');
    regenBtn.className = 'msg-action-btn';
    regenBtn.textContent = '重新生成';
    regenBtn.title = '重新生成回复';
    regenBtn.onclick = () => regenerateMessage(msgCount);
    actionsDiv.appendChild(regenBtn);
    msgEl.appendChild(actionsDiv);
  }

  messagesEl.appendChild(msgEl);
  scrollToBottom();
  return msgEl;
}

function scrollToBottom() {
  const messages = $('messages');
  messages.scrollTop = messages.scrollHeight;
}

function autoResizeTextarea() {
  const input = $('messageInput');
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 200) + 'px';
}

function setSendButtonState(disabled) {
  const sendBtn = $('sendBtn');
  const stopBtn = $('stopBtn');
  sendBtn.disabled = disabled;
  if (stopBtn) {
    stopBtn.style.display = disabled ? '' : 'none';
    sendBtn.style.display = disabled ? 'none' : '';
  }
  const input = $('messageInput');
  input.disabled = disabled;
  input.placeholder = disabled ? '正在回复中...' : '输入消息，Enter 发送，Shift+Enter 换行...';
}

$('messageInput').addEventListener('input', autoResizeTextarea);

// ============ 设置面板（AI 人设 + 知识库） ============
function loadRagState() {
  const toggle = $('ragToggle');
  if (toggle) toggle.checked = ragEnabled;
}

async function openSettings() {
  $('settingsModal').style.display = 'flex';
  loadRagState();
  if (currentSessionId) {
    try {
      const res = await fetch(`/api/sessions/${currentSessionId}/system_prompt`);
      const json = await res.json();
      if (json.code === 200 && json.data.system_prompt) {
        $('systemPromptInput').value = json.data.system_prompt;
      }
    } catch (e) {}
  }
  try {
    const res = await fetch('/api/documents');
    const json = await res.json();
    if (json.code === 200) {
      $('ragDocCount').textContent = json.data.count;
    }
  } catch (e) {}
  $('systemPromptInput').focus();
}

function closeSettings() {
  $('settingsModal').style.display = 'none';
}

async function saveSettings() {
  if (!currentSessionId) {
    alert('请先开始一个对话');
    return;
  }
  const systemPrompt = $('systemPromptInput').value.trim();
  ragEnabled = $('ragToggle').checked;
  localStorage.setItem('ragEnabled', ragEnabled);
  try {
    await fetch(`/api/sessions/${currentSessionId}/system_prompt`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ system_prompt: systemPrompt })
    });
    closeSettings();
  } catch (e) {
    alert('保存失败：' + e.message);
  }
}
