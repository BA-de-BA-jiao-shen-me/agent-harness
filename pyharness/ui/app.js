/* ============================================================================
 * PyHarness Enterprise v0.5.0 — Embedded Dual-Workbench SPA (Zero-Node / Zero-CDN)
 * ============================================================================ */

const TOKEN_STORAGE_KEY = 'pyharness_token';

const PRESET_SCENARIOS = [
  {
    icon: '📚',
    badge: 'Hybrid RAG',
    title: 'RAG 规程检索',
    desc: '混合检索 + 精排，带引用溯源核查安全规程与阈值',
    prompt: 'SF6 高压断路器紧急闭锁阈值是多少 MPa？请给出处置规程与引用依据。',
  },
  {
    icon: '📊',
    badge: 'SQL Sandbox',
    title: 'SQL 并发统计',
    desc: '只读 SQL 沙箱并发查表结构与各区域停机时长聚合分析',
    prompt: '用 SQL 统计各区域故障数和总停机时长，并分析重点风险区域。',
  },
  {
    icon: '🛡️',
    badge: 'HITL + SoD',
    title: '高危人工审批',
    desc: '触发 MCP 高危告警挂起，支持行内审批与四眼原则 (SoD) 切换审批',
    prompt: '立即向值班群发送 INC-2026-01 高危紧急告警（测试人工审批）',
  },
  {
    icon: '❓',
    badge: 'Clarification',
    title: '交互式追问澄清',
    desc: '触发 ask_user_question 结构化选项卡片，用户确认后继续执行',
    prompt: '请先澄清统计口径并帮我排查近期设备隐患情况',
  },
  {
    icon: '🤖',
    badge: 'Subagents',
    title: '子代理隔离委派',
    desc: '通过 ctx.subagents 委派最小权限 researcher 子代理并行调查',
    prompt: '委派 researcher 子代理排查当前高危运维隐患与安全规程',
  },
];

const ADMIN_TAB_META = {
  overview: {
    title: '运行总览 & FinOps',
    subtitle: '平台基础设施拓扑、多模型路由健康度与部门级 Token / 成本核算',
  },
  rag: {
    title: '知识库管理',
    subtitle: '多格式文档上传解析（MD / TXT / CSV / JSON / DOCX / XLSX / PDF）与 Hybrid RAG 检索测试',
  },
  skills: {
    title: 'Skill 生命周期',
    subtitle: 'Skill 就绪诊断（缺失工具告警）、调用统计、热重载与 draft / published / deprecated 状态切换',
  },
  mcp: {
    title: 'MCP 与工具目录',
    subtitle: '已注册工具风险分级清单与 Streamable HTTP 外部 MCP 服务器动态挂载',
  },
  governance: {
    title: '安全治理中心',
    subtitle: 'Supervisor 人工审批队列（四眼原则 SoD）、动态 ACP 策略、话题准入与零信任凭证中继',
  },
  memories: {
    title: '长期记忆管理',
    subtitle: '按项目与全局作用域检索、新增或清理跨会话持久记忆',
  },
  scheduler: {
    title: '定时自治任务',
    subtitle: 'Cron / 间隔周期任务编排、手动立即触发与执行产物回溯',
  },
};

function generateSessionId() {
  const rand = Math.random().toString(36).slice(2, 8);
  const ts = Date.now().toString(36).slice(-4);
  return `sess_${ts}_${rand}`;
}

function getLocalTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  } catch {
    return 'UTC';
  }
}

/* ============================================================================
 * Global Reactive State
 * ============================================================================ */

const state = {
  mode: 'chat',
  adminTab: 'overview',

  auth: {
    auth_mode: 'dev',
    enforce_four_eyes: false,
    principal: {
      user_id: 'anonymous',
      tenant_id: 'default',
      department: 'default',
      roles: ['member'],
      is_admin: false,
      auth_method: 'dev_anonymous',
    },
  },
  demoAccounts: { enabled: false, accounts: [] },

  projects: [],
  selectedProjectId: '',
  sessionSearch: '',
  sessions: [],

  activeSessionId: generateSessionId(),
  activeSessionTitle: '新对话',
  activeBranch: 'main',
  branches: [{ branch_name: 'main', event_count: 0, is_active: true }],
  stagedFiles: [],

  messages: [],
  events: [],
  lastSeq: 0,
  isRunning: false,
  streamAbort: null,
  drawerOpen: window.innerWidth >= 1180,
  lastTurnUsage: null,
  auditVerification: null,

  questionDrafts: {},
  approvalNotes: {},
  pendingApprovalsCount: 0,

  artifactViewer: {
    artifactId: '',
    toolName: '',
    totalChars: 0,
    offset: 0,
    limit: 8000,
    hasMore: false,
    content: '',
  },

  adminData: {
    overview: null,
    usage: null,
    usageError: null,
    ragDocs: [],
    ragHits: [],
    ragLastUpload: null,
    ragQuery: '',
    ragTopK: 5,
    skills: [],
    skillStats: {},
    tools: [],
    toolFilter: '',
    mcpServers: [],
    approvals: [],
    policies: { default_action: 'allow', rules: [] },
    policiesError: null,
    topics: [],
    topicsError: null,
    credentialTargets: [],
    credentialsError: null,
    memories: [],
    memoryQuery: '',
    memoryProjectFilter: '',
    scheduledTasks: [],
    scheduledRuns: [],
  },
};

let chatRenderScheduled = false;
let waterfallRenderScheduled = false;
let sessionSearchTimer = null;

/* ============================================================================
 * XSS-Safe Escaping & Built-in Markdown Renderer
 * ============================================================================ */

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function renderInlineMarkdown(escapedLine) {
  const inlineCodeTokens = [];
  let text = escapedLine.replace(/`([^`\n]+)`/g, (_m, code) => {
    const idx = inlineCodeTokens.length;
    inlineCodeTokens.push(`<code class="md-inline-code">${code}</code>`);
    return `\u0000ICODE_${idx}\u0000`;
  });

  // Safe HTTP(S) links only — blocks javascript: / data: / vbscript:
  text = text.replace(
    /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
    '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
  );

  // Bold + Italic, Bold, Italic, Strikethrough
  text = text.replace(/\*\*\*([^*\n]+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  text = text.replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/__([^_\n]+?)__/g, '<strong>$1</strong>');
  text = text.replace(/(^|[^\w*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');
  text = text.replace(/~~([^~\n]+?)~~/g, '<del>$1</del>');

  return text.replace(/\u0000ICODE_(\d+)\u0000/g, (_m, idx) => inlineCodeTokens[Number(idx)] || '');
}

function parseTableRow(line) {
  let trimmed = line.trim();
  if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
  if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1);
  return trimmed.split('|').map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const trimmed = line.trim();
  if (!trimmed.includes('|')) return false;
  const cells = parseTableRow(trimmed);
  if (cells.length === 0) return false;
  return cells.every((c) => /^:?-{3,}:?$/.test(c));
}

function parseTableAlignments(sepLine) {
  return parseTableRow(sepLine).map((cell) => {
    const left = cell.startsWith(':');
    const right = cell.endsWith(':');
    if (left && right) return 'center';
    if (right) return 'right';
    return 'left';
  });
}

export function renderMarkdown(rawText) {
  const normalized = String(rawText ?? '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  if (!normalized.trim()) return '';

  // 1. STRICTLY HTML-ESCAPE FIRST — guarantees zero raw HTML or script injection
  const escaped = escapeHtml(normalized);

  // 2. Extract fenced code blocks (including in-progress unclosed block while streaming)
  const codeBlocks = [];
  const makeCodeHtml = (langRaw, codeBody) => {
    const cleanLang = (langRaw || 'text').replace(/[^a-zA-Z0-9_+#.-]/g, '') || 'text';
    const trimmedBody = codeBody.replace(/\n$/, '');
    const idx = codeBlocks.length;
    codeBlocks.push(
      `<div class="md-code-wrap">` +
        `<div class="md-code-header">` +
          `<span class="md-code-lang">${cleanLang}</span>` +
          `<button type="button" class="code-copy-btn" data-action="copy-code">复制</button>` +
        `</div>` +
        `<pre class="md-code-pre"><code>${trimmedBody}</code></pre>` +
      `</div>`
    );
    return `\n\u0000CBLOCK_${idx}\u0000\n`;
  };

  let working = escaped.replace(/```([^\n`]*)\n([\s\S]*?)```/g, (_m, lang, body) =>
    makeCodeHtml(lang, body)
  );
  // Handle unclosed trailing fence during live token streaming
  working = working.replace(/```([^\n`]*)\n([\s\S]*)$/, (_m, lang, body) =>
    makeCodeHtml(lang, body)
  );

  // 3. Block-level parsing
  const lines = working.split('\n');
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Code block placeholder
    const cbMatch = trimmed.match(/^\u0000CBLOCK_(\d+)\u0000$/);
    if (cbMatch) {
      out.push(codeBlocks[Number(cbMatch[1])] || '');
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      out.push('<hr class="md-hr" />');
      i += 1;
      continue;
    }

    // Headings (# .. ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      out.push(`<h${level} class="md-h${level}">${renderInlineMarkdown(headingMatch[2])}</h${level}>`);
      i += 1;
      continue;
    }

    // GFM Table
    if (trimmed.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = parseTableRow(trimmed);
      const aligns = parseTableAlignments(lines[i + 1]);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes('|') && !/^\u0000CBLOCK_\d+\u0000$/.test(lines[i].trim())) {
        bodyRows.push(parseTableRow(lines[i]));
        i += 1;
      }
      const thHtml = headers
        .map((h, idx) => `<th style="text-align:${aligns[idx] || 'left'}">${renderInlineMarkdown(h)}</th>`)
        .join('');
      const tbHtml = bodyRows
        .map((row) => {
          const cols = headers.map((_h, idx) => {
            const val = row[idx] ?? '';
            return `<td style="text-align:${aligns[idx] || 'left'}">${renderInlineMarkdown(val)}</td>`;
          });
          return `<tr>${cols.join('')}</tr>`;
        })
        .join('');
      out.push(
        `<div class="md-table-wrap"><table class="md-table"><thead><tr>${thHtml}</tr></thead><tbody>${tbHtml}</tbody></table></div>`
      );
      continue;
    }

    // Blockquote (&gt; )
    if (/^&gt;\s?/.test(trimmed)) {
      const quoteLines = [];
      while (i < lines.length && /^&gt;\s?/.test(lines[i].trim())) {
        quoteLines.push(renderInlineMarkdown(lines[i].trim().replace(/^&gt;\s?/, '')));
        i += 1;
      }
      out.push(`<blockquote class="md-quote">${quoteLines.join('<br />')}</blockquote>`);
      continue;
    }

    // Unordered list (- / * / +)
    if (/^[-*+]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        const itemText = lines[i].replace(/^\s*[-*+]\s+/, '');
        items.push(`<li>${renderInlineMarkdown(itemText)}</li>`);
        i += 1;
      }
      out.push(`<ul class="md-list">${items.join('')}</ul>`);
      continue;
    }

    // Ordered list (1. )
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        const itemText = lines[i].replace(/^\s*\d+\.\s+/, '');
        items.push(`<li>${renderInlineMarkdown(itemText)}</li>`);
        i += 1;
      }
      out.push(`<ol class="md-list">${items.join('')}</ol>`);
      continue;
    }

    // Paragraph (coalesce contiguous plain text lines)
    const paraLines = [];
    while (i < lines.length) {
      const cur = lines[i];
      const curTrim = cur.trim();
      if (
        !curTrim ||
        /^\u0000CBLOCK_\d+\u0000$/.test(curTrim) ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(curTrim) ||
        /^#{1,4}\s+/.test(curTrim) ||
        /^&gt;\s?/.test(curTrim) ||
        /^[-*+]\s+/.test(curTrim) ||
        /^\d+\.\s+/.test(curTrim) ||
        (curTrim.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        break;
      }
      paraLines.push(renderInlineMarkdown(cur));
      i += 1;
    }
    if (paraLines.length > 0) {
      out.push(`<p class="md-p">${paraLines.join('<br />')}</p>`);
    } else {
      i += 1;
    }
  }

  return out.join('');
}

/* ============================================================================
 * Helpers: Auth Headers, API Fetch, Base64, Formatting, Toasts
 * ============================================================================ */

function getStoredToken() {
  try {
    return (localStorage.getItem(TOKEN_STORAGE_KEY) || '').trim();
  } catch {
    return '';
  }
}

function setStoredToken(token) {
  try {
    const clean = (token || '').trim();
    if (clean) {
      localStorage.setItem(TOKEN_STORAGE_KEY, clean);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

function buildAuthHeaders(isJson = true) {
  const headers = {};
  if (isJson) {
    headers['Content-Type'] = 'application/json';
  }
  const token = getStoredToken();
  if (token) {
    if (token.startsWith('eyJ')) {
      headers['Authorization'] = `Bearer ${token}`;
    } else {
      headers['X-API-Key'] = token;
    }
  }
  return headers;
}

async function extractErrorDetail(res) {
  const text = await res.text();
  if (!text) return `HTTP ${res.status}`;
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed.detail === 'string') return parsed.detail;
    if (parsed.detail && typeof parsed.detail === 'object') {
      return parsed.detail.redirect_message || parsed.detail.reason || JSON.stringify(parsed.detail);
    }
    return parsed.message || text;
  } catch {
    return text.slice(0, 300);
  }
}

async function apiFetch(url, options = {}) {
  const { method = 'GET', body, headers: extraHeaders = {}, signal } = options;
  const isJson = body !== undefined && !(body instanceof FormData);
  const headers = { ...buildAuthHeaders(isJson), ...extraHeaders };
  const fetchOpts = { method, headers, signal };
  if (body !== undefined) {
    fetchOpts.body = isJson ? JSON.stringify(body) : body;
  }
  const res = await fetch(url, fetchOpts);
  if (!res.ok) {
    let rawPayload = null;
    const rawText = await res.text();
    try {
      rawPayload = JSON.parse(rawText);
    } catch {
      rawPayload = null;
    }
    const detail =
      rawPayload && typeof rawPayload.detail === 'string'
        ? rawPayload.detail
        : rawPayload && rawPayload.detail && typeof rawPayload.detail === 'object'
          ? rawPayload.detail.redirect_message || rawPayload.detail.reason || JSON.stringify(rawPayload.detail)
          : rawText || `HTTP ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    err.payload = rawPayload;
    throw err;
  }
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res.text();
}

function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunkSize) {
    const slice = bytes.subarray(i, i + chunkSize);
    binary += String.fromCharCode.apply(null, slice);
  }
  return btoa(binary);
}

async function fileToBase64(file) {
  const buf = await file.arrayBuffer();
  return arrayBufferToBase64(buf);
}

function formatRelativeTime(ms) {
  if (!ms) return '';
  const diff = Math.max(0, Date.now() - Number(ms));
  const sec = Math.floor(diff / 1000);
  if (sec < 60) return '刚刚';
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}分钟前`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}小时前`;
  const day = Math.floor(hr / 24);
  if (day < 30) return `${day}天前`;
  return new Date(Number(ms)).toLocaleDateString('zh-CN');
}

function formatDateTime(ms) {
  if (!ms) return '—';
  try {
    return new Date(Number(ms)).toLocaleString('zh-CN', { hour12: false });
  } catch {
    return String(ms);
  }
}

function formatNumber(n) {
  const num = Number(n ?? 0);
  if (!Number.isFinite(num)) return '0';
  return num.toLocaleString('en-US');
}

function formatBytes(bytes) {
  const n = Number(bytes ?? 0);
  if (!Number.isFinite(n) || n <= 0) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function prettyJson(obj) {
  try {
    return JSON.stringify(obj ?? {}, null, 2);
  } catch {
    return String(obj ?? '');
  }
}

async function copyToClipboard(text, okMsg = '已复制到剪贴板') {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    showToast(okMsg, 'success');
    return true;
  } catch {
    showToast('复制失败，请手动选中复制', 'error');
    return false;
  }
}

function showToast(message, type = 'info', durationMs = 3600) {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${escapeHtml(message)}</span>`;
  container.appendChild(el);
  window.setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.2s ease';
    window.setTimeout(() => el.remove(), 220);
  }, durationMs);
}

/* ============================================================================
 * Auth & Identity Control
 * ============================================================================ */

async function loadAuthMe() {
  try {
    const data = await apiFetch('/api/v1/auth/me');
    state.auth = data;
    renderHeaderAuth();
    renderAuthModalCurrent();
  } catch (err) {
    if (err.status === 401) {
      showToast('当前会话需要身份认证，请登录或选择演示账号', 'warning', 5000);
      openModal('modal-auth');
      loadDemoAccounts();
    } else {
      showToast(`获取身份信息失败: ${err.message}`, 'error');
    }
  }
}

async function loadDemoAccounts() {
  try {
    const data = await apiFetch('/api/v1/auth/demo-accounts');
    state.demoAccounts = data || { enabled: false, accounts: [] };
  } catch {
    state.demoAccounts = { enabled: false, accounts: [] };
  }
  renderDemoAccountsGrid();
}

async function loginWithPassword(username, password) {
  const data = await apiFetch('/api/v1/auth/login', {
    method: 'POST',
    body: { username, password },
  });
  if (data && data.access_token) {
    setStoredToken(data.access_token);
  }
  showToast(`已切换为 ${data.principal?.user_id || username}`, 'success');
  closeModal('modal-auth');
  await refreshAllAfterAuthChange();
}

async function refreshAllAfterAuthChange() {
  await loadAuthMe();
  await Promise.allSettled([
    loadProjects(),
    loadSessions(),
    refreshPendingApprovalsBadge(),
  ]);
  if (state.mode === 'admin') {
    await loadCurrentAdminTab();
  }
}

function renderHeaderAuth() {
  const p = state.auth?.principal || {};
  const userId = p.user_id || 'anonymous';
  const tenantId = p.tenant_id || 'default';
  const roles = Array.isArray(p.roles) ? p.roles : [];

  const avatarEl = document.getElementById('user-avatar');
  const userIdEl = document.getElementById('user-id-label');
  const tenantEl = document.getElementById('user-tenant-label');
  const rolesEl = document.getElementById('user-roles-label');
  const modePillEl = document.getElementById('header-mode-pill');

  if (avatarEl) avatarEl.textContent = userId.slice(0, 1).toUpperCase();
  if (userIdEl) userIdEl.textContent = userId;
  if (tenantEl) tenantEl.textContent = tenantId;
  if (rolesEl) rolesEl.textContent = roles.length ? roles.join(' · ') : 'member';
  if (modePillEl) {
    const authMode = state.auth?.auth_mode || 'dev';
    const sod = state.auth?.enforce_four_eyes ? ' · 4-Eyes SoD' : '';
    modePillEl.textContent = `${authMode}${sod}`;
  }
}

function renderAuthModalCurrent() {
  const box = document.getElementById('auth-current-summary');
  if (!box) return;
  const p = state.auth?.principal || {};
  const roles = Array.isArray(p.roles) ? p.roles.join(', ') : 'member';
  box.innerHTML =
    `<strong>当前身份：</strong><code>${escapeHtml(p.user_id || 'anonymous')}</code> ` +
    `· 租户 <code>${escapeHtml(p.tenant_id || 'default')}</code> ` +
    `· 部门 <code>${escapeHtml(p.department || 'default')}</code> ` +
    `· 角色 <code>${escapeHtml(roles)}</code> ` +
    `· 认证方式 <code>${escapeHtml(p.auth_method || 'dev_anonymous')}</code> ` +
    `· 模式 <code>${escapeHtml(state.auth?.auth_mode || 'dev')}</code>` +
    (state.auth?.enforce_four_eyes ? ' · <span class="badge badge-amber">四眼原则 SoD 已启用</span>' : '');

  const rawTokenEl = document.getElementById('raw-token-input');
  if (rawTokenEl) {
    rawTokenEl.value = getStoredToken();
  }
}

function renderDemoAccountsGrid() {
  const section = document.getElementById('demo-accounts-section');
  const grid = document.getElementById('demo-accounts-grid');
  if (!section || !grid) return;

  const accounts = state.demoAccounts?.accounts || [];
  if (!state.demoAccounts?.enabled || accounts.length === 0) {
    section.classList.add('hidden');
    return;
  }
  section.classList.remove('hidden');

  const currentUid = state.auth?.principal?.user_id;
  grid.innerHTML = accounts
    .map((acc) => {
      const isCurrent = acc.user_id === currentUid;
      const roleBadges = (acc.roles || [])
        .map((r) => `<span class="badge ${r === 'admin' ? 'badge-indigo' : r === 'approver' ? 'badge-amber' : 'badge-slate'}">${escapeHtml(r)}</span>`)
        .join('');
      return (
        `<div class="demo-account-card">` +
          `<div class="demo-account-name">${escapeHtml(acc.display_name || acc.username)}</div>` +
          `<div class="chips-row">` +
            `<span class="mono-chip">${escapeHtml(acc.username)}</span>` +
            `<span class="badge badge-blue">${escapeHtml(acc.tenant_id || 'default')}</span>` +
            roleBadges +
          `</div>` +
          `<div class="demo-account-desc">${escapeHtml(acc.description || '')}</div>` +
          `<button type="button" class="btn ${isCurrent ? 'btn-emerald' : 'btn-primary'} btn-sm btn-block" ` +
            `data-action="demo-login" data-username="${escapeHtml(acc.username)}" data-password="${escapeHtml(acc.password || '')}">` +
            (isCurrent ? '✓ 当前已登录（重新签发）' : '⚡ 一键切换登录') +
          `</button>` +
        `</div>`
      );
    })
    .join('');
}

async function refreshPendingApprovalsBadge() {
  try {
    const data = await apiFetch('/api/v1/approvals');
    const count = Array.isArray(data?.pending) ? data.pending.length : 0;
    state.pendingApprovalsCount = count;
    const hBadge = document.getElementById('header-approval-badge');
    const tBadge = document.getElementById('tab-badge-approvals');
    [hBadge, tBadge].forEach((el) => {
      if (!el) return;
      el.textContent = String(count);
      el.classList.toggle('hidden', count === 0);
    });
  } catch {
    // Non-fatal
  }
}

/* ============================================================================
 * Projects & Sessions Management
 * ============================================================================ */

async function loadProjects() {
  try {
    const data = await apiFetch('/api/v1/projects');
    state.projects = Array.isArray(data?.projects) ? data.projects : [];
  } catch {
    state.projects = [];
  }
  renderProjectSelects();
}

function renderProjectSelects() {
  const filterSel = document.getElementById('project-filter');
  const renameSel = document.getElementById('rename-session-project');

  if (filterSel) {
    const currentVal = state.selectedProjectId;
    const opts = ['<option value="">全部项目</option>'];
    for (const p of state.projects) {
      opts.push(
        `<option value="${escapeHtml(p.project_id)}">${escapeHtml(p.name || p.project_id)}</option>`
      );
    }
    filterSel.innerHTML = opts.join('');
    filterSel.value = currentVal;
  }

  if (renameSel) {
    const opts = ['<option value="default">default（默认项目）</option>'];
    for (const p of state.projects) {
      if (p.project_id === 'default') continue;
      opts.push(
        `<option value="${escapeHtml(p.project_id)}">${escapeHtml(p.name || p.project_id)}</option>`
      );
    }
    renameSel.innerHTML = opts.join('');
  }
}

async function loadSessions() {
  const params = new URLSearchParams();
  if (state.selectedProjectId) params.set('project_id', state.selectedProjectId);
  if (state.sessionSearch.trim()) params.set('search', state.sessionSearch.trim());
  const qs = params.toString() ? `?${params.toString()}` : '';
  try {
    const data = await apiFetch(`/api/v1/sessions${qs}`);
    state.sessions = Array.isArray(data?.sessions) ? data.sessions : [];
  } catch (err) {
    if (err.status !== 401) {
      showToast(`加载会话列表失败: ${err.message}`, 'error');
    }
    state.sessions = [];
  }
  renderSessionList();
}

function renderSessionList() {
  const listEl = document.getElementById('session-list');
  const countEl = document.getElementById('session-count-label');
  if (!listEl) return;

  if (countEl) countEl.textContent = String(state.sessions.length);

  if (state.sessions.length === 0) {
    listEl.innerHTML = '<div class="empty-mini">暂无历史会话，点击上方「新建对话」开始。</div>';
    return;
  }

  listEl.innerHTML = state.sessions
    .map((s) => {
      const isActive = s.session_id === state.activeSessionId;
      const title = s.title || s.session_id;
      const branch = s.active_branch || 'main';
      const evCount = Number(s.event_count ?? 0);
      const timeLabel = formatRelativeTime(s.updated_at_ms || s.created_at_ms);
      return (
        `<div class="session-item ${isActive ? 'active' : ''}" role="listitem" data-action="select-session" data-sid="${escapeHtml(s.session_id)}">` +
          `<div class="session-item-main">` +
            `<div class="session-item-title" title="${escapeHtml(title)}">${escapeHtml(title)}</div>` +
            `<div class="session-item-meta">` +
              `<span>⎇ ${escapeHtml(branch)}</span>` +
              `<span>· ${evCount} 事件</span>` +
              (timeLabel ? `<span>· ${escapeHtml(timeLabel)}</span>` : '') +
            `</div>` +
          `</div>` +
          `<div class="session-item-actions">` +
            `<button type="button" class="session-action-btn" data-action="rename-session" data-sid="${escapeHtml(s.session_id)}" title="重命名 / 调整项目">✏️</button>` +
            `<button type="button" class="session-action-btn delete" data-action="delete-session" data-sid="${escapeHtml(s.session_id)}" title="删除会话">🗑️</button>` +
          `</div>` +
        `</div>`
      );
    })
    .join('');
}

function startNewSession() {
  if (state.isRunning && state.streamAbort) {
    state.streamAbort.abort();
  }
  state.activeSessionId = generateSessionId();
  state.activeSessionTitle = '新对话';
  state.activeBranch = 'main';
  state.branches = [{ branch_name: 'main', event_count: 0, is_active: true }];
  state.stagedFiles = [];
  state.messages = [];
  state.events = [];
  state.lastSeq = 0;
  state.isRunning = false;
  state.lastTurnUsage = null;
  state.auditVerification = null;
  state.questionDrafts = {};
  state.approvalNotes = {};

  renderSessionList();
  renderChatToolbar();
  renderStagedFiles();
  renderChatMessagesNow();
  renderEventWaterfallNow();
  updateComposerState();
  closeMobileSidebar();
}

function buildUiMessagesFromHistory(rawMessages) {
  const result = [];
  let lastAssistant = null;

  for (const m of rawMessages || []) {
    if (!m || m.role === 'system') continue;
    if (m.role === 'user') {
      lastAssistant = null;
      result.push({
        id: `hist_${result.length}`,
        role: 'user',
        content: m.content || '',
      });
    } else if (m.role === 'tool') {
      if (!lastAssistant) {
        lastAssistant = createAssistantMessageObj({ streaming: false });
        result.push(lastAssistant);
      }
      lastAssistant.toolCalls.push({
        tool_call_id: `hist_tc_${lastAssistant.toolCalls.length}`,
        tool_name: m.name || 'tool',
        arguments: null,
        risk_level: 'low',
        status: 'done',
        output: m.content || '',
        duration_ms: null,
        is_error: false,
      });
    } else if (m.role === 'assistant') {
      // If previous assistant message only held tool calls and no final answer yet, merge answer into it
      if (lastAssistant && !lastAssistant.content && lastAssistant.toolCalls.length > 0 && m.content) {
        lastAssistant.content = m.content;
      } else {
        lastAssistant = createAssistantMessageObj({
          content: m.content || '',
          streaming: false,
        });
        result.push(lastAssistant);
      }
    }
  }
  return result;
}

async function selectSession(sid) {
  if (!sid) return;
  if (state.isRunning && state.streamAbort) {
    state.streamAbort.abort();
    state.isRunning = false;
  }

  state.activeSessionId = sid;
  const meta = state.sessions.find((s) => s.session_id === sid);
  state.activeSessionTitle = meta?.title || sid;
  state.auditVerification = null;
  state.lastTurnUsage = null;
  state.events = [];
  state.lastSeq = 0;

  renderSessionList();
  renderChatToolbar();
  updateComposerState();
  closeMobileSidebar();

  const [msgRes, treeRes, filesRes] = await Promise.allSettled([
    apiFetch(`/api/v1/sessions/${encodeURIComponent(sid)}/messages`),
    apiFetch(`/api/v1/sessions/${encodeURIComponent(sid)}/tree`),
    apiFetch(`/api/v1/sessions/${encodeURIComponent(sid)}/files`),
  ]);

  if (msgRes.status === 'fulfilled' && msgRes.value) {
    state.messages = buildUiMessagesFromHistory(msgRes.value.messages || []);
    if (msgRes.value.active_branch) {
      state.activeBranch = msgRes.value.active_branch;
    }
  } else {
    state.messages = [];
    if (msgRes.status === 'rejected') {
      showToast(`加载会话历史失败: ${msgRes.reason?.message || '未知错误'}`, 'error');
    }
  }

  if (treeRes.status === 'fulfilled' && treeRes.value) {
    state.activeBranch = treeRes.value.active_branch || state.activeBranch || 'main';
    state.branches =
      Array.isArray(treeRes.value.branches) && treeRes.value.branches.length > 0
        ? treeRes.value.branches
        : [{ branch_name: state.activeBranch, event_count: 0, is_active: true }];
  } else {
    state.branches = [{ branch_name: state.activeBranch || 'main', event_count: 0, is_active: true }];
  }

  if (filesRes.status === 'fulfilled' && filesRes.value) {
    state.stagedFiles = Array.isArray(filesRes.value.files) ? filesRes.value.files : [];
  } else {
    state.stagedFiles = [];
  }

  renderChatToolbar();
  renderStagedFiles();
  renderChatMessagesNow();
  renderEventWaterfallNow();
}

async function deleteSessionById(sid) {
  const target = state.sessions.find((s) => s.session_id === sid);
  const label = target?.title || sid;
  if (!window.confirm(`确定删除会话「${label}」及其所有审计事件吗？`)) return;
  try {
    await apiFetch(`/api/v1/sessions/${encodeURIComponent(sid)}`, { method: 'DELETE' });
    showToast('会话已删除', 'success');
    if (state.activeSessionId === sid) {
      startNewSession();
    }
    await loadSessions();
  } catch (err) {
    showToast(`删除失败: ${err.message}`, 'error');
  }
}

function openRenameSessionModal(sid) {
  const meta = state.sessions.find((s) => s.session_id === sid);
  document.getElementById('rename-session-id').value = sid;
  document.getElementById('rename-session-title').value = meta?.title || sid;
  const projSel = document.getElementById('rename-session-project');
  if (projSel) {
    projSel.value = meta?.project_id || 'default';
  }
  openModal('modal-rename');
}

/* ============================================================================
 * Chat Toolbar, Branches, Fork, Reconnect, Audit & Session Files
 * ============================================================================ */

function renderChatToolbar() {
  const titleEl = document.getElementById('active-session-title');
  const sidEl = document.getElementById('active-session-id');
  const branchSel = document.getElementById('branch-select');
  const auditChip = document.getElementById('audit-status-chip');
  const drawerCount = document.getElementById('drawer-event-count');

  if (titleEl) titleEl.textContent = state.activeSessionTitle || '新对话';
  if (sidEl) sidEl.textContent = state.activeSessionId;

  if (branchSel) {
    const branches = state.branches.length
      ? state.branches
      : [{ branch_name: state.activeBranch || 'main', event_count: 0 }];
    branchSel.innerHTML = branches
      .map(
        (b) =>
          `<option value="${escapeHtml(b.branch_name)}">${escapeHtml(b.branch_name)} (${Number(b.event_count ?? 0)})</option>`
      )
      .join('');
    branchSel.value = state.activeBranch || 'main';
  }

  if (auditChip) {
    if (!state.auditVerification) {
      auditChip.classList.add('hidden');
    } else {
      auditChip.classList.remove('hidden');
      const ok = Boolean(state.auditVerification.valid);
      auditChip.className = `badge ${ok ? 'badge-emerald' : 'badge-rose'}`;
      auditChip.textContent = ok
        ? `✓ SHA-256 链完整 (${state.auditVerification.event_count})`
        : `✕ 哈希链异常`;
      auditChip.title = state.auditVerification.detail || '';
    }
  }

  if (drawerCount) {
    drawerCount.textContent = String(state.events.length);
  }
}

function renderStagedFiles() {
  const bar = document.getElementById('staged-files-bar');
  const list = document.getElementById('staged-files-list');
  if (!bar || !list) return;

  if (!state.stagedFiles || state.stagedFiles.length === 0) {
    bar.classList.add('hidden');
    return;
  }
  bar.classList.remove('hidden');
  list.innerHTML = state.stagedFiles
    .map((f) => {
      const name = typeof f === 'string' ? f : f.filename || f.name || f.path || 'file';
      const sizeText = formatBytes(f.size_bytes ?? f.size);
      return (
        `<span class="file-chip">` +
          `<span>📄 ${escapeHtml(name)}</span>` +
          (sizeText ? `<span class="muted-text">${escapeHtml(sizeText)}</span>` : '') +
        `</span>`
      );
    })
    .join('');
}

async function refreshSessionTree() {
  try {
    const tree = await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/tree`);
    if (tree) {
      state.activeBranch = tree.active_branch || state.activeBranch || 'main';
      state.branches =
        Array.isArray(tree.branches) && tree.branches.length > 0
          ? tree.branches
          : [{ branch_name: state.activeBranch, event_count: 0, is_active: true }];
      renderChatToolbar();
    }
  } catch {
    // Session might not exist yet in DB
  }
}

async function refreshSessionFiles() {
  try {
    const data = await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/files`);
    state.stagedFiles = Array.isArray(data?.files) ? data.files : [];
    renderStagedFiles();
  } catch {
    // Ignore for unsaved new sessions
  }
}

async function handleCreateBranch(branchName) {
  const clean = branchName.trim();
  if (!clean) return;
  try {
    const res = await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/branches`,
      { method: 'POST', body: { branch_name: clean, switch: true } }
    );
    state.activeBranch = res.branch_name || clean;
    showToast(`已创建并切换至分支「${state.activeBranch}」`, 'success');
    await selectSession(state.activeSessionId);
  } catch (err) {
    showToast(`创建分支失败: ${err.message}`, 'error');
  }
}

async function handleSwitchBranch(branchName) {
  if (!branchName || branchName === state.activeBranch) return;
  try {
    await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/branches/${encodeURIComponent(branchName)}/switch`,
      { method: 'POST' }
    );
    state.activeBranch = branchName;
    showToast(`已切换至分支「${branchName}」`, 'success');
    await selectSession(state.activeSessionId);
  } catch (err) {
    showToast(`切换分支失败: ${err.message}`, 'error');
    renderChatToolbar();
  }
}

async function handleForkSession() {
  try {
    const res = await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/fork`,
      { method: 'POST', body: {} }
    );
    showToast(`会话已 Fork -> ${res.new_session_id}（复制 ${res.copied_events ?? 0} 条事件）`, 'success');
    await loadSessions();
    if (res.new_session_id) {
      await selectSession(res.new_session_id);
    }
  } catch (err) {
    showToast(`Fork 会话失败: ${err.message}`, 'error');
  }
}

async function handleVerifyAudit() {
  try {
    const res = await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/audit/verify`
    );
    state.auditVerification = res;
    renderChatToolbar();
    renderTelemetryCard();
    if (res.valid) {
      showToast(`SHA-256 哈希链验签通过（共 ${res.event_count} 条事件）`, 'success');
    } else {
      showToast(`审计链异常: ${res.detail || '完整性校验失败'}`, 'error', 5500);
    }
  } catch (err) {
    showToast(`审计验签失败: ${err.message}`, 'error');
  }
}

async function handleUploadSessionFile(file) {
  if (!file) return;
  const ingestToRag = Boolean(document.getElementById('chk-file-rag')?.checked);
  const statusEl = document.getElementById('composer-status');
  if (statusEl) statusEl.textContent = `正在上传 ${file.name}...`;
  try {
    const content_base64 = await fileToBase64(file);
    const res = await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/files`,
      {
        method: 'POST',
        body: {
          filename: file.name,
          content_base64,
          ingest_to_rag: ingestToRag,
        },
      }
    );
    await refreshSessionFiles();
    const extra = res?.rag_indexed || ingestToRag ? '（并已同步入库 RAG 知识库）' : '';
    showToast(`文件「${file.name}」已挂载至会话沙箱工作区${extra}`, 'success');
  } catch (err) {
    showToast(`文件上传失败: ${err.message}`, 'error');
  } finally {
    updateComposerState();
  }
}

/* ============================================================================
 * SSE Streaming Engine & Chat Execution
 * ============================================================================ */

function createAssistantMessageObj(overrides = {}) {
  return {
    id: `msg_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    role: 'assistant',
    content: '',
    streaming: true,
    thinkingSteps: [],
    skills: [],
    toolCalls: [],
    artifacts: [],
    policyAlerts: [],
    securityAlerts: [],
    subagents: [],
    approvals: [],
    questions: [],
    notices: [],
    usage: null,
    ...overrides,
  };
}

function getOrCreateActiveAssistantMessage() {
  const last = state.messages[state.messages.length - 1];
  if (last && last.role === 'assistant') {
    return last;
  }
  const created = createAssistantMessageObj({ streaming: true });
  state.messages.push(created);
  return created;
}

async function consumeSSEStream(response, onFrame) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatchBlock = (block) => {
    const lines = block.split(/\r?\n/);
    let id = null;
    let eventName = 'message';
    const dataLines = [];
    for (const line of lines) {
      if (!line || line.startsWith(':')) continue;
      if (line.startsWith('id:')) {
        id = line.slice(3).trim();
      } else if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length === 0) return;
    const rawData = dataLines.join('\n');
    let parsed = rawData;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      // keep raw string
    }
    onFrame({ id, event: eventName, data: parsed });
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() || '';
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part);
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    dispatchBlock(buffer);
  }
}

function pushWaterfallEvent(evtType, seq, payload) {
  const nowStr = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  // Coalesce consecutive token_delta events so the waterfall stays crisp & fast
  if (evtType === 'token_delta' && state.events.length > 0) {
    const prev = state.events[state.events.length - 1];
    if (prev.eventType === 'token_delta') {
      prev.chunks = (prev.chunks || 1) + 1;
      prev.seq = seq || prev.seq;
      prev.time = nowStr;
      prev.payload = {
        chunks: prev.chunks,
        preview: String((prev.payload?.preview || '') + (payload?.content || '')).slice(-240),
      };
      scheduleWaterfallRender();
      return;
    }
  }

  state.events.push({
    eventType: evtType,
    seq: seq || state.lastSeq,
    time: nowStr,
    chunks: evtType === 'token_delta' ? 1 : undefined,
    payload:
      evtType === 'token_delta'
        ? { chunks: 1, preview: String(payload?.content || '').slice(-240) }
        : payload,
  });

  if (state.events.length > 260) {
    state.events.splice(0, state.events.length - 260);
  }
  scheduleWaterfallRender();
}

function handleSSEFrame(frame) {
  const data = frame.data && typeof frame.data === 'object' ? frame.data : {};
  const evtType = data.event_type || frame.event || 'message';
  const payload = data.payload && typeof data.payload === 'object' ? data.payload : data;
  const seqNum = Number(data.seq ?? frame.id ?? 0);
  if (Number.isFinite(seqNum) && seqNum > state.lastSeq) {
    state.lastSeq = seqNum;
  }

  pushWaterfallEvent(evtType, seqNum, payload);

  const msg = getOrCreateActiveAssistantMessage();

  switch (evtType) {
    case 'skills_activated': {
      const skills = Array.isArray(payload.skills) ? payload.skills : [];
      for (const s of skills) {
        if (!msg.skills.includes(s)) msg.skills.push(s);
      }
      break;
    }

    case 'thinking': {
      const stepNum = Number(payload.step ?? 1);
      const text = String(payload.reasoning ?? payload.content ?? '');
      if (!text) break;
      const existing = msg.thinkingSteps.find((s) => s.step === stepNum);
      if (existing && payload.delta) {
        existing.text += text;
      } else if (existing) {
        existing.text = existing.text ? `${existing.text}\n${text}` : text;
      } else {
        msg.thinkingSteps.push({ step: stepNum, text });
      }
      break;
    }

    case 'tool_call': {
      msg.toolCalls.push({
        tool_call_id: payload.tool_call_id || `tc_${msg.toolCalls.length}`,
        tool_name: payload.tool_name || 'tool',
        arguments: payload.arguments ?? {},
        risk_level: payload.risk_level || 'low',
        status: 'running',
        output: '',
        duration_ms: null,
        is_error: false,
      });
      break;
    }

    case 'tool_result': {
      let target = msg.toolCalls.find(
        (tc) => payload.tool_call_id && tc.tool_call_id === payload.tool_call_id
      );
      if (!target) {
        target = [...msg.toolCalls].reverse().find(
          (tc) => tc.tool_name === payload.tool_name && tc.status === 'running'
        );
      }
      if (target) {
        target.status = payload.is_error ? 'error' : 'done';
        target.output = String(payload.content ?? '');
        target.duration_ms = payload.duration_ms ?? null;
        target.is_error = Boolean(payload.is_error);
        target.error_type = payload.error_type || null;
      } else {
        msg.toolCalls.push({
          tool_call_id: payload.tool_call_id || `tc_${msg.toolCalls.length}`,
          tool_name: payload.tool_name || 'tool',
          arguments: null,
          risk_level: 'low',
          status: payload.is_error ? 'error' : 'done',
          output: String(payload.content ?? ''),
          duration_ms: payload.duration_ms ?? null,
          is_error: Boolean(payload.is_error),
        });
      }
      break;
    }

    case 'artifact_created': {
      const aid = payload.artifact_id;
      if (aid && !msg.artifacts.some((a) => a.artifact_id === aid)) {
        msg.artifacts.push({
          artifact_id: aid,
          tool_name: payload.tool_name || 'tool',
          char_count: Number(payload.char_count ?? 0),
          preview: payload.preview || '',
        });
      }
      break;
    }

    case 'approval_required': {
      const aid = payload.approval_id;
      if (aid && !msg.approvals.some((a) => a.approval_id === aid)) {
        msg.approvals.push({
          approval_id: aid,
          tool_name: payload.tool_name || 'unknown',
          arguments: payload.arguments ?? {},
          reason: payload.reason || '该高危操作需要人工审批确认',
          requester_id: payload.requester_id || 'anonymous',
          tenant_id: payload.tenant_id || 'default',
          required_roles: payload.required_roles || ['approver', 'admin'],
          policy_rule_id: payload.policy_rule_id || null,
          resolved: false,
          decision: null,
        });
      }
      refreshPendingApprovalsBadge();
      break;
    }

    case 'approval_resolved': {
      const aid = payload.approval_id;
      const card = msg.approvals.find((a) => a.approval_id === aid);
      if (card) {
        card.resolved = true;
        card.decision = {
          approved: Boolean(payload.approved),
          reviewer: payload.reviewer || 'reviewer',
          note: payload.note || '',
        };
      }
      refreshPendingApprovalsBadge();
      break;
    }

    case 'question_required': {
      const qid = payload.question_id;
      if (qid && !msg.questions.some((q) => q.question_id === qid)) {
        const opts = Array.isArray(payload.options) ? payload.options : [];
        msg.questions.push({
          question_id: qid,
          question: payload.question || '请补充澄清信息：',
          options: opts.map((o, idx) =>
            typeof o === 'string'
              ? { id: o, label: o, description: '' }
              : { id: o.id || o.label || `opt_${idx}`, label: o.label || o.id || String(idx), description: o.description || '' }
          ),
          allow_free_text: payload.allow_free_text !== false,
          multi_select: Boolean(payload.multi_select),
          answered: false,
          answerSummary: null,
        });
        state.questionDrafts[qid] = { selected: [], freeText: '' };
      }
      break;
    }

    case 'question_answered': {
      const qid = payload.question_id;
      const qCard = msg.questions.find((q) => q.question_id === qid);
      if (qCard) {
        qCard.answered = true;
        qCard.answerSummary = {
          selected_options: payload.selected_options || [],
          free_text: payload.free_text || '',
          answered_by: payload.answered_by || 'user',
          timed_out: Boolean(payload.timed_out),
        };
      }
      break;
    }

    case 'turn_steered': {
      msg.notices.push({
        kind: 'steer',
        text: `⚡ 已注入运行中纠偏指令：${payload.content || ''}`,
      });
      break;
    }

    case 'followup_enqueued': {
      msg.notices.push({
        kind: 'steer',
        text: `📥 自动接续执行追加任务：${payload.content || ''}`,
      });
      break;
    }

    case 'policy_evaluated': {
      msg.policyAlerts.push({
        tool_name: payload.tool_name || '',
        decision: payload.decision || payload.would_action || 'allow',
        mode: payload.mode || 'enforce',
        rule_id: payload.rule_id || '',
        reason: payload.reason || '',
      });
      break;
    }

    case 'security_alert': {
      msg.securityAlerts.push({
        tool_name: payload.tool_name || '',
        redactions: Array.isArray(payload.redactions) ? payload.redactions : [],
        injection_detected: Boolean(payload.injection_detected),
        matched_injection_patterns: Array.isArray(payload.matched_injection_patterns)
          ? payload.matched_injection_patterns
          : [],
      });
      break;
    }

    case 'subagent_start': {
      const subId = payload.subagent_session_id || `sub_${msg.subagents.length}`;
      if (!msg.subagents.some((s) => s.subagent_session_id === subId)) {
        msg.subagents.push({
          subagent_session_id: subId,
          profile: payload.profile || 'subagent',
          mode: payload.mode || 'one_shot',
          depth: payload.depth || 1,
          task: payload.task || '',
          status: 'running',
          steps: null,
          usage_tokens: null,
          summary: '',
        });
      }
      break;
    }

    case 'subagent_complete': {
      const subId = payload.subagent_session_id;
      const existing = msg.subagents.find((s) => s.subagent_session_id === subId);
      if (existing) {
        existing.status = payload.status || 'completed';
        existing.steps = payload.steps ?? null;
        existing.usage_tokens = payload.usage_tokens ?? null;
        existing.summary = payload.summary || '';
      } else {
        msg.subagents.push({
          subagent_session_id: subId || `sub_${msg.subagents.length}`,
          profile: payload.profile || 'subagent',
          mode: payload.mode || 'one_shot',
          depth: payload.depth || 1,
          task: '',
          status: payload.status || 'completed',
          steps: payload.steps ?? null,
          usage_tokens: payload.usage_tokens ?? null,
          summary: payload.summary || '',
        });
      }
      break;
    }

    case 'token_delta': {
      const delta = String(payload.content ?? '');
      if (delta) {
        msg.content += delta;
      }
      break;
    }

    case 'turn_complete': {
      msg.streaming = false;
      if (payload.usage) {
        msg.usage = payload.usage;
        state.lastTurnUsage = payload.usage;
      }
      if (payload.steps !== undefined) {
        msg.steps = payload.steps;
      }
      if (payload.status && payload.status !== 'completed' && payload.reason) {
        msg.notices.push({ kind: 'policy', text: `状态 ${payload.status}: ${payload.reason}` });
      }
      renderTelemetryCard();
      break;
    }

    case 'turn_cancelled': {
      msg.streaming = false;
      msg.notices.push({
        kind: 'policy',
        text: `⏹ 执行已取消 (${payload.reason || 'cancelled'})`,
      });
      break;
    }

    case 'error': {
      msg.notices.push({
        kind: 'security',
        text: `错误: ${payload.message || payload.error || prettyJson(payload)}`,
      });
      break;
    }

    default:
      break;
  }

  scheduleChatRender();
}

async function sendChatMessage(rawText) {
  const text = (rawText || '').trim();
  if (!text || state.isRunning) return;

  const isFirstMsg = state.messages.length === 0;
  if (isFirstMsg && state.activeSessionTitle === '新对话') {
    state.activeSessionTitle = text.slice(0, 32) + (text.length > 32 ? '…' : '');
    renderChatToolbar();
  }

  state.messages.push({
    id: `usr_${Date.now()}`,
    role: 'user',
    content: text,
  });
  const assistantMsg = createAssistantMessageObj({ streaming: true });
  state.messages.push(assistantMsg);

  state.isRunning = true;
  state.streamAbort = new AbortController();
  updateComposerState();
  renderChatMessagesNow(true);

  try {
    const res = await fetch('/api/v1/chat/stream', {
      method: 'POST',
      headers: buildAuthHeaders(true),
      signal: state.streamAbort.signal,
      body: JSON.stringify({
        session_id: state.activeSessionId,
        message: text,
        timezone: getLocalTimezone(),
        project_id: state.selectedProjectId || 'default',
      }),
    });

    if (!res.ok) {
      const detail = await extractErrorDetail(res);
      assistantMsg.streaming = false;
      assistantMsg.notices.push({ kind: 'security', text: `请求被拦截 (HTTP ${res.status}): ${detail}` });
      if (res.status === 401) {
        openModal('modal-auth');
        loadDemoAccounts();
      }
      showToast(`发送失败 (${res.status}): ${detail}`, 'error', 5000);
      return;
    }

    await consumeSSEStream(res, handleSSEFrame);
  } catch (err) {
    if (err.name === 'AbortError') {
      assistantMsg.notices.push({ kind: 'policy', text: '连接已中止' });
    } else {
      assistantMsg.notices.push({ kind: 'security', text: `流式连接异常: ${err.message}` });
      showToast(`流式连接异常: ${err.message}`, 'error');
    }
  } finally {
    assistantMsg.streaming = false;
    state.isRunning = false;
    state.streamAbort = null;
    updateComposerState();
    renderChatMessagesNow();
    renderEventWaterfallNow();
    await Promise.allSettled([
      loadSessions(),
      refreshSessionTree(),
      refreshSessionFiles(),
      refreshPendingApprovalsBadge(),
    ]);
  }
}

async function reconnectCurrentStream() {
  if (state.isRunning) {
    showToast('当前已有活动流连接', 'info');
    return;
  }
  state.isRunning = true;
  state.streamAbort = new AbortController();
  updateComposerState();
  showToast(`正在从 seq #${state.lastSeq} 断线重连...`, 'info');

  try {
    const url = `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/stream?after_seq=${state.lastSeq}`;
    const res = await fetch(url, {
      method: 'GET',
      headers: buildAuthHeaders(false),
      signal: state.streamAbort.signal,
    });
    if (!res.ok) {
      const detail = await extractErrorDetail(res);
      showToast(`断线重连失败 (${res.status}): ${detail}`, 'error');
      return;
    }
    await consumeSSEStream(res, handleSSEFrame);
    showToast('事件流重放 / 重连完成', 'success');
  } catch (err) {
    if (err.name !== 'AbortError') {
      showToast(`断线重连异常: ${err.message}`, 'error');
    }
  } finally {
    const last = state.messages[state.messages.length - 1];
    if (last && last.role === 'assistant') last.streaming = false;
    state.isRunning = false;
    state.streamAbort = null;
    updateComposerState();
    renderChatMessagesNow();
    renderEventWaterfallNow();
  }
}

async function sendSteerDirective() {
  const input = document.getElementById('chat-input');
  const message = (input?.value || '').trim();
  if (!message || !state.isRunning) return;
  try {
    await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/steer`, {
      method: 'POST',
      body: { message },
    });
    if (input) input.value = '';
    showToast('⚡ 纠偏指令已高优先级注入当前轮次', 'success');
  } catch (err) {
    showToast(`发送纠偏失败: ${err.message}`, 'error');
  }
}

async function sendFollowupDirective() {
  const input = document.getElementById('chat-input');
  const message = (input?.value || '').trim();
  if (!message || !state.isRunning) return;
  try {
    await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/followup`, {
      method: 'POST',
      body: { message },
    });
    if (input) input.value = '';
    showToast('📥 追加任务已排入队尾，待当前轮次完成后自动执行', 'success');
  } catch (err) {
    showToast(`追加任务失败: ${err.message}`, 'error');
  }
}

async function cancelActiveTurn() {
  try {
    await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/cancel`, {
      method: 'POST',
    });
    showToast('⏹ 已发送取消指令', 'warning');
  } catch (err) {
    showToast(`取消失败: ${err.message}`, 'error');
  }
}

async function resolveApprovalAction(approvalId, approved, noteInputVal) {
  const reviewer = state.auth?.principal?.user_id || 'web_operator';
  const note = (noteInputVal || '').trim() || (approved ? 'Approved via PyHarness UI' : 'Rejected via PyHarness UI');
  try {
    await apiFetch(`/api/v1/approvals/${encodeURIComponent(approvalId)}/resolve`, {
      method: 'POST',
      body: { approved, reviewer, note },
    });
    delete state.approvalNotes[approvalId];
    showToast(approved ? '已批准该高危操作' : '已拒绝该高危操作', approved ? 'success' : 'warning');
    await refreshPendingApprovalsBadge();
    if (state.mode === 'admin' && state.adminTab === 'governance') {
      await loadGovernanceTab();
    }
  } catch (err) {
    if (err.status === 403) {
      showToast(`审批受限 (403 / 四眼原则 SoD): ${err.message} — 请点击右上角切换 Supervisor / Admin 账号`, 'error', 6500);
    } else {
      showToast(`提交审批失败: ${err.message}`, 'error');
    }
  }
}

async function submitQuestionAnswerAction(questionId) {
  const draft = state.questionDrafts[questionId] || { selected: [], freeText: '' };
  const selected_options = Array.isArray(draft.selected) ? draft.selected : [];
  const free_text = (draft.freeText || '').trim();
  if (selected_options.length === 0 && !free_text) {
    showToast('请至少选择一个选项或输入补充说明', 'warning');
    return;
  }
  try {
    await apiFetch(
      `/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/questions/${encodeURIComponent(questionId)}/answer`,
      {
        method: 'POST',
        body: { selected_options, free_text },
      }
    );
    showToast('澄清回答已提交，智能体继续执行中', 'success');
  } catch (err) {
    showToast(`提交回答失败: ${err.message}`, 'error');
  }
}

/* ============================================================================
 * Chat Messages & Waterfall Rendering
 * ============================================================================ */

function updateComposerState() {
  const btnSend = document.getElementById('btn-send');
  const btnSteer = document.getElementById('btn-steer');
  const btnFollowup = document.getElementById('btn-followup');
  const btnCancel = document.getElementById('btn-cancel');
  const statusEl = document.getElementById('composer-status');
  const liveDot = document.getElementById('stream-live-dot');

  const running = state.isRunning;
  btnSend?.classList.toggle('hidden', running);
  btnSteer?.classList.toggle('hidden', !running);
  btnFollowup?.classList.toggle('hidden', !running);
  btnCancel?.classList.toggle('hidden', !running);

  if (statusEl) {
    statusEl.textContent = running
      ? '智能体执行中 · 输入指令后按 Enter 立即 ⚡ 纠偏，或点击 📥 追加'
      : '就绪 · Enter 发送 · Shift+Enter 换行';
  }
  if (liveDot) {
    liveDot.className = `status-dot ${running ? 'dot-live' : 'dot-idle'}`;
  }
}

function scheduleChatRender() {
  if (chatRenderScheduled) return;
  chatRenderScheduled = true;
  window.requestAnimationFrame(() => {
    chatRenderScheduled = false;
    renderChatMessagesNow();
  });
}

function scheduleWaterfallRender() {
  if (waterfallRenderScheduled) return;
  waterfallRenderScheduled = true;
  window.requestAnimationFrame(() => {
    waterfallRenderScheduled = false;
    renderEventWaterfallNow();
  });
}

function renderWelcomeHeroHtml() {
  const cards = PRESET_SCENARIOS.map(
    (p, idx) =>
      `<button type="button" class="preset-card" data-action="run-preset" data-preset-idx="${idx}">` +
        `<div class="preset-title">` +
          `<span>${p.icon}</span>` +
          `<span>${escapeHtml(p.title)}</span>` +
          `<span class="badge badge-indigo">${escapeHtml(p.badge)}</span>` +
        `</div>` +
        `<div class="preset-desc">${escapeHtml(p.desc)}</div>` +
      `</button>`
  ).join('');

  return (
    `<div class="welcome-hero">` +
      `<div class="welcome-badge-row">` +
        `<span class="badge badge-indigo">Zero-Node Offline Ready</span>` +
        `<span class="badge badge-emerald">SHA-256 Audit Chain</span>` +
        `<span class="badge badge-amber">Four-Eyes SoD &amp; Dynamic ACP</span>` +
        `<span class="badge badge-cyan">Hybrid RAG + Sandboxes</span>` +
      `</div>` +
      `<h2>欢迎使用 PyHarness 企业智能体工作台</h2>` +
      `<p>选择一个典型企业场景立即体验，或在下方输入您的指令、上传文档（支持 Markdown / CSV / DOCX / XLSX / PDF）到会话沙箱或知识库。</p>` +
      `<div class="preset-grid">${cards}</div>` +
    `</div>`
  );
}

function renderRiskBadge(risk) {
  const r = String(risk || 'low').toLowerCase();
  const cls = r === 'high' ? 'badge-rose' : r === 'medium' ? 'badge-amber' : 'badge-emerald';
  return `<span class="badge ${cls}">${escapeHtml(r)}</span>`;
}

function renderAssistantMessageHtml(msg) {
  const parts = [];

  // Header & Activated Skills chips
  const skillChips = (msg.skills || [])
    .map((s) => `<span class="badge badge-violet">🧩 ${escapeHtml(s)}</span>`)
    .join('');

  parts.push(
    `<div class="msg-assistant-header">` +
      `<div class="msg-role-tag">` +
        `<span class="status-dot ${msg.streaming ? 'dot-live' : 'dot-idle'}"></span>` +
        `<span>PyHarness Agent</span>` +
        (msg.streaming ? '<span class="badge badge-blue">执行中</span>' : '') +
      `</div>` +
      (skillChips ? `<div class="chips-row">${skillChips}</div>` : '') +
    `</div>`
  );

  // Collapsible Thinking Steps
  if (msg.thinkingSteps && msg.thinkingSteps.length > 0) {
    const stepsHtml = msg.thinkingSteps
      .map(
        (s) =>
          `<div class="thinking-step"><strong>Step ${escapeHtml(s.step)}:</strong> ${escapeHtml(s.text)}</div>`
      )
      .join('');
    parts.push(
      `<details class="trace-details" ${msg.streaming ? 'open' : ''}>` +
        `<summary>🧠 推理与规划过程（${msg.thinkingSteps.length} 步）</summary>` +
        `<div class="trace-details-body">${stepsHtml}</div>` +
      `</details>`
    );
  }

  // Policy Alerts
  for (const pa of msg.policyAlerts || []) {
    const dec = String(pa.decision || 'allow').toLowerCase();
    const cls = dec === 'deny' ? 'security' : 'policy';
    parts.push(
      `<div class="alert-banner ${cls}">` +
        `<span>⚖️</span>` +
        `<div><strong>ACP 策略 [${escapeHtml(pa.mode)} / ${escapeHtml(dec.toUpperCase())}]</strong> ` +
          `<code>${escapeHtml(pa.tool_name)}</code> (${escapeHtml(pa.rule_id || 'rule')})` +
          (pa.reason ? ` — ${escapeHtml(pa.reason)}` : '') +
        `</div>` +
      `</div>`
    );
  }

  // Security Alerts (DLP / Prompt Injection)
  for (const sa of msg.securityAlerts || []) {
    const details = [];
    if (sa.redactions && sa.redactions.length) {
      details.push(`DLP 脱敏: ${sa.redactions.join(', ')}`);
    }
    if (sa.injection_detected) {
      details.push(`疑似间接提示注入: ${(sa.matched_injection_patterns || []).join(', ')}`);
    }
    parts.push(
      `<div class="alert-banner security">` +
        `<span>🚨</span>` +
        `<div><strong>安全护栏告警</strong> <code>${escapeHtml(sa.tool_name)}</code> — ${escapeHtml(details.join(' | ') || '已触发安全扫描')}</div>` +
      `</div>`
    );
  }

  // Subagent Badges
  if (msg.subagents && msg.subagents.length > 0) {
    const subChips = msg.subagents
      .map((sa) => {
        const running = sa.status === 'running';
        const stats = running
          ? '运行中...'
          : `${sa.status}${sa.steps != null ? ` · ${sa.steps}步` : ''}${sa.usage_tokens != null ? ` · ${sa.usage_tokens} tok` : ''}`;
        return (
          `<span class="badge ${running ? 'badge-blue' : 'badge-violet'}" title="${escapeHtml(sa.summary || sa.task)}">` +
            `🤖 子代理 ${escapeHtml(sa.profile)} (D${escapeHtml(sa.depth)}): ${escapeHtml(stats)}` +
          `</span>`
        );
      })
      .join('');
    parts.push(`<div class="chips-row">${subChips}</div>`);
  }

  // Tool Calls & Results
  if (msg.toolCalls && msg.toolCalls.length > 0) {
    const tcHtml = msg.toolCalls
      .map((tc) => {
        const statusBadge =
          tc.status === 'running'
            ? '<span class="badge badge-blue">执行中</span>'
            : tc.is_error
              ? '<span class="badge badge-rose">异常</span>'
              : '<span class="badge badge-emerald">完成</span>';
        const dur = tc.duration_ms != null ? `<span class="muted-text">${Number(tc.duration_ms).toFixed(0)} ms</span>` : '';
        const bodyLines = [];
        if (tc.arguments !== null && tc.arguments !== undefined) {
          bodyLines.push(`// Arguments\n${prettyJson(tc.arguments)}`);
        }
        if (tc.output) {
          bodyLines.push(`// Output\n${tc.output}`);
        }
        return (
          `<details class="tool-item">` +
            `<summary>` +
              `<div class="tool-item-left">` +
                `<span>🔧</span>` +
                `<span class="tool-item-name">${escapeHtml(tc.tool_name)}</span>` +
                renderRiskBadge(tc.risk_level) +
              `</div>` +
              `<div class="chips-row">${dur}${statusBadge}</div>` +
            `</summary>` +
            `<div class="tool-item-body">${escapeHtml(bodyLines.join('\n\n') || '等待工具返回...')}</div>` +
          `</details>`
        );
      })
      .join('');
    parts.push(`<div class="tool-call-list">${tcHtml}</div>`);
  }

  // Offloaded Artifact Chips
  if (msg.artifacts && msg.artifacts.length > 0) {
    const artHtml = msg.artifacts
      .map(
        (a) =>
          `<button type="button" class="artifact-chip" data-action="inspect-artifact" data-aid="${escapeHtml(a.artifact_id)}">` +
            `<span>📦 ${escapeHtml(a.artifact_id)}</span>` +
            `<span class="muted-text">${escapeHtml(a.tool_name)} · ${formatNumber(a.char_count)} 字符</span>` +
            `<span>查看 ↗</span>` +
          `</button>`
      )
      .join('');
    parts.push(`<div class="chips-row">${artHtml}</div>`);
  }

  // Inline Approval Cards
  for (const ap of msg.approvals || []) {
    if (ap.resolved && ap.decision) {
      const ok = ap.decision.approved;
      parts.push(
        `<div class="inline-gov-card resolved">` +
          `<div class="inline-gov-header">` +
            `<div class="inline-gov-title">${ok ? '✅ 已批准执行' : '⛔ 已拒绝执行'} · <code>${escapeHtml(ap.tool_name)}</code></div>` +
            `<span class="badge ${ok ? 'badge-emerald' : 'badge-rose'}">审批人: ${escapeHtml(ap.decision.reviewer)}</span>` +
          `</div>` +
          (ap.decision.note ? `<div class="muted-text">备注: ${escapeHtml(ap.decision.note)}</div>` : '') +
        `</div>`
      );
    } else {
      const savedNote = state.approvalNotes[ap.approval_id] || '';
      parts.push(
        `<div class="inline-gov-card" data-approval-card="${escapeHtml(ap.approval_id)}">` +
          `<div class="inline-gov-header">` +
            `<div class="inline-gov-title">🛡️ 高危操作等待人工审批 · <code>${escapeHtml(ap.tool_name)}</code></div>` +
            `<span class="badge badge-amber">${escapeHtml(ap.approval_id)}</span>` +
          `</div>` +
          `<div class="muted-text">` +
            `申请人: <strong>${escapeHtml(ap.requester_id)}</strong> · ` +
            `需角色: <code>${escapeHtml((ap.required_roles || []).join(', '))}</code> · ` +
            `${escapeHtml(ap.reason)}` +
          `</div>` +
          `<pre class="inline-gov-args">${escapeHtml(prettyJson(ap.arguments))}</pre>` +
          `<div class="inline-gov-controls">` +
            `<input type="text" class="text-input input-xs" data-approval-note="${escapeHtml(ap.approval_id)}" value="${escapeHtml(savedNote)}" placeholder="审批意见（可选）..." />` +
            `<button type="button" class="btn btn-emerald btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="true">✓ 批准执行</button>` +
            `<button type="button" class="btn btn-danger btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="false">✕ 拒绝</button>` +
            `<button type="button" class="btn btn-ghost btn-xs" data-action="open-auth">切换审批人账号</button>` +
          `</div>` +
        `</div>`
      );
    }
  }

  // Inline Interactive Question Cards (`ask_user_question`)
  for (const q of msg.questions || []) {
    if (q.answered && q.answerSummary) {
      const picks = (q.answerSummary.selected_options || []).join(', ');
      const free = q.answerSummary.free_text || '';
      parts.push(
        `<div class="inline-question-card answered">` +
          `<div class="question-title">💬 已确认澄清：${escapeHtml(q.question)}</div>` +
          `<div class="muted-text">回答：${escapeHtml([picks, free].filter(Boolean).join(' · ') || '已提交')} (${escapeHtml(q.answerSummary.answered_by)})</div>` +
        `</div>`
      );
    } else {
      const draft = state.questionDrafts[q.question_id] || { selected: [], freeText: '' };
      const optsHtml = (q.options || [])
        .map((opt) => {
          const isSel = draft.selected.includes(opt.id);
          return (
            `<button type="button" class="option-pill ${isSel ? 'selected' : ''}" ` +
              `data-action="toggle-question-opt" data-qid="${escapeHtml(q.question_id)}" data-opt-id="${escapeHtml(opt.id)}" data-multi="${q.multi_select ? '1' : '0'}">` +
              `${escapeHtml(opt.label)}` +
            `</button>`
          );
        })
        .join('');
      parts.push(
        `<div class="inline-question-card">` +
          `<div class="question-title">❓ 智能体请求澄清：${escapeHtml(q.question)}</div>` +
          (optsHtml ? `<div class="question-options">${optsHtml}</div>` : '') +
          `<div class="inline-gov-controls">` +
            (q.allow_free_text
              ? `<input type="text" class="text-input input-xs" data-question-text="${escapeHtml(q.question_id)}" value="${escapeHtml(draft.freeText || '')}" placeholder="输入自定义补充说明（可选）..." />`
              : '') +
            `<button type="button" class="btn btn-cyan btn-sm" data-action="submit-question" data-qid="${escapeHtml(q.question_id)}">提交确认</button>` +
          `</div>` +
        `</div>`
      );
    }
  }

  // Steering / Follow-up / System Notices
  for (const n of msg.notices || []) {
    parts.push(`<div class="alert-banner ${escapeHtml(n.kind || 'steer')}">${escapeHtml(n.text)}</div>`);
  }

  // Rendered Markdown Answer
  if (msg.content) {
    parts.push(
      `<div class="markdown-body">${renderMarkdown(msg.content)}${msg.streaming ? '<span class="streaming-cursor"></span>' : ''}</div>`
    );
  } else if (msg.streaming) {
    parts.push(
      `<div class="muted-text">正在思考与调用工具中...<span class="streaming-cursor"></span></div>`
    );
  }

  // Footer with Usage & Copy
  if (!msg.streaming && (msg.content || msg.usage)) {
    const u = msg.usage;
    const usageText = u
      ? `Prompt ${formatNumber(u.prompt_tokens)} · Comp ${formatNumber(u.completion_tokens)} · Cache ${formatNumber(u.prompt_cache_hit_tokens)} · $${Number(u.estimated_cost_usd || 0).toFixed(4)}`
      : '已完成';
    parts.push(
      `<div class="msg-footer">` +
        `<span>${escapeHtml(usageText)}</span>` +
        (msg.content
          ? `<button type="button" class="btn btn-ghost btn-xs" data-action="copy-msg" data-msg-id="${escapeHtml(msg.id)}">复制回答</button>`
          : '') +
      `</div>`
    );
  }

  return `<div class="msg-card-assistant">${parts.join('')}</div>`;
}

function renderChatMessagesNow(forceScroll = false) {
  const container = document.getElementById('chat-messages');
  if (!container) return;

  const isNearBottom =
    forceScroll || container.scrollHeight - container.scrollTop - container.clientHeight < 140;

  if (state.messages.length === 0) {
    container.innerHTML = renderWelcomeHeroHtml();
    return;
  }

  // Preserve active input focus if user is typing in an inline approval/question field
  const activeEl = document.activeElement;
  let restoreFocusSelector = null;
  let selectionStart = null;
  let selectionEnd = null;
  if (activeEl && container.contains(activeEl) && activeEl.tagName === 'INPUT') {
    if (activeEl.dataset.approvalNote) {
      restoreFocusSelector = `input[data-approval-note="${CSS.escape(activeEl.dataset.approvalNote)}"]`;
    } else if (activeEl.dataset.questionText) {
      restoreFocusSelector = `input[data-question-text="${CSS.escape(activeEl.dataset.questionText)}"]`;
    }
    selectionStart = activeEl.selectionStart;
    selectionEnd = activeEl.selectionEnd;
  }

  container.innerHTML = state.messages
    .map((msg) => {
      if (msg.role === 'user') {
        return `<div class="msg-row user"><div class="msg-bubble-user">${escapeHtml(msg.content)}</div></div>`;
      }
      return `<div class="msg-row assistant">${renderAssistantMessageHtml(msg)}</div>`;
    })
    .join('');

  if (restoreFocusSelector) {
    const nextInput = container.querySelector(restoreFocusSelector);
    if (nextInput) {
      nextInput.focus();
      if (selectionStart !== null) {
        try {
          nextInput.setSelectionRange(selectionStart, selectionEnd);
        } catch {
          // Ignore
        }
      }
    }
  }

  if (isNearBottom) {
    container.scrollTop = container.scrollHeight;
  }
}

function eventAccentColor(eventType) {
  if (!eventType) return '#3b82f6';
  if (eventType.includes('approval')) return '#f59e0b';
  if (eventType.includes('question')) return '#06b6d4';
  if (eventType.includes('steered') || eventType.includes('followup')) return '#f97316';
  if (eventType.includes('artifact')) return '#10b981';
  if (eventType.includes('security') || eventType.includes('policy') || eventType === 'error') return '#f43f5e';
  if (eventType.includes('subagent') || eventType.includes('skills') || eventType === 'thinking') return '#8b5cf6';
  if (eventType === 'turn_complete') return '#10b981';
  return '#3b82f6';
}

function renderTelemetryCard() {
  const tokensEl = document.getElementById('tele-tokens');
  const cacheEl = document.getElementById('tele-cache');
  const costEl = document.getElementById('tele-cost');
  const auditEl = document.getElementById('tele-audit');

  const u = state.lastTurnUsage;
  if (tokensEl) {
    tokensEl.textContent = u
      ? `${formatNumber(u.prompt_tokens)} / ${formatNumber(u.completion_tokens)}`
      : '0 / 0';
  }
  if (cacheEl) {
    const hit = Number(u?.prompt_cache_hit_tokens || 0);
    const prompt = Number(u?.prompt_tokens || 0);
    const pct = prompt > 0 ? Math.round((hit / prompt) * 100) : 0;
    cacheEl.textContent = `${formatNumber(hit)} (${pct}%)`;
  }
  if (costEl) {
    costEl.textContent = `$${Number(u?.estimated_cost_usd || 0).toFixed(4)}`;
  }
  if (auditEl) {
    if (!state.auditVerification) {
      auditEl.textContent = '未验签';
      auditEl.className = 'tele-value muted-text';
    } else if (state.auditVerification.valid) {
      auditEl.textContent = `✓ 通过 (${state.auditVerification.event_count})`;
      auditEl.className = 'tele-value text-emerald';
    } else {
      auditEl.textContent = '✕ 异常';
      auditEl.className = 'tele-value text-rose';
    }
  }
}

function renderEventWaterfallNow() {
  const listEl = document.getElementById('event-waterfall-list');
  const seqEl = document.getElementById('drawer-seq-badge');
  const countEl = document.getElementById('drawer-event-count');

  if (seqEl) seqEl.textContent = `seq #${state.lastSeq}`;
  if (countEl) countEl.textContent = String(state.events.length);
  renderTelemetryCard();

  if (!listEl) return;
  if (state.events.length === 0) {
    listEl.innerHTML = '<div class="empty-mini">发送消息后，实时 SSE 事件将在此以时间线展示。</div>';
    return;
  }

  listEl.innerHTML = state.events
    .map(
      (ev) =>
        `<details class="evt-card" style="border-left-color:${eventAccentColor(ev.eventType)}">` +
          `<summary>` +
            `<span class="evt-type-name">${escapeHtml(ev.eventType)}</span>` +
            `<span class="evt-meta">#${escapeHtml(ev.seq)} · ${escapeHtml(ev.time)}</span>` +
          `</summary>` +
          `<pre class="evt-payload">${escapeHtml(prettyJson(ev.payload))}</pre>` +
        `</details>`
    )
    .join('');

  listEl.scrollTop = listEl.scrollHeight;
}

/* ============================================================================
 * Artifact Viewer Modal
 * ============================================================================ */

async function openArtifactViewer(artifactId, append = false) {
  if (!artifactId) return;
  const offset = append ? state.artifactViewer.offset : 0;
  const limit = 8000;
  try {
    const data = await apiFetch(
      `/api/v1/artifacts/${encodeURIComponent(artifactId)}?offset=${offset}&limit=${limit}`
    );
    const chunk = String(data.content ?? '');
    if (append && state.artifactViewer.artifactId === artifactId) {
      state.artifactViewer.content += chunk;
    } else {
      state.artifactViewer.artifactId = data.artifact_id || artifactId;
      state.artifactViewer.toolName = data.tool_name || 'artifact';
      state.artifactViewer.content = chunk;
    }
    state.artifactViewer.totalChars = Number(data.total_chars ?? state.artifactViewer.content.length);
    state.artifactViewer.hasMore = Boolean(data.has_more);
    state.artifactViewer.offset = state.artifactViewer.content.length;

    const titleEl = document.getElementById('modal-artifact-title');
    const metaEl = document.getElementById('modal-artifact-meta');
    const preEl = document.getElementById('artifact-viewer-content');
    const moreBtn = document.getElementById('btn-load-more-artifact');

    if (titleEl) titleEl.textContent = `产物查看器 · ${state.artifactViewer.artifactId}`;
    if (metaEl) {
      metaEl.textContent = `工具: ${state.artifactViewer.toolName} · 已加载 ${formatNumber(state.artifactViewer.content.length)} / ${formatNumber(state.artifactViewer.totalChars)} 字符`;
    }
    if (preEl) preEl.textContent = state.artifactViewer.content;
    if (moreBtn) moreBtn.classList.toggle('hidden', !state.artifactViewer.hasMore);

    openModal('modal-artifact');
  } catch (err) {
    showToast(`读取产物失败: ${err.message}`, 'error');
  }
}

/* ============================================================================
 * VIEW 2: ENTERPRISE ADMIN CONSOLE (7 SUB-TABS)
 * ============================================================================ */

function switchMode(mode) {
  state.mode = mode;
  document.getElementById('view-chat')?.classList.toggle('hidden', mode !== 'chat');
  document.getElementById('view-admin')?.classList.toggle('hidden', mode !== 'admin');
  document.getElementById('nav-mode-chat')?.classList.toggle('active', mode === 'chat');
  document.getElementById('nav-mode-admin')?.classList.toggle('active', mode === 'admin');

  if (mode === 'admin') {
    loadCurrentAdminTab();
  }
}

function switchAdminTab(tab) {
  if (!ADMIN_TAB_META[tab]) return;
  state.adminTab = tab;
  document.querySelectorAll('.admin-tab-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.adminTab === tab);
  });
  const meta = ADMIN_TAB_META[tab];
  const titleEl = document.getElementById('admin-page-title');
  const subEl = document.getElementById('admin-page-subtitle');
  if (titleEl) titleEl.textContent = meta.title;
  if (subEl) subEl.textContent = meta.subtitle;

  loadCurrentAdminTab();
}

async function loadCurrentAdminTab() {
  const container = document.getElementById('admin-content');
  if (container) {
    container.innerHTML = '<div class="empty-mini">正在加载企业控制面数据...</div>';
  }
  switch (state.adminTab) {
    case 'overview':
      await loadOverviewTab();
      break;
    case 'rag':
      await loadRagTab();
      break;
    case 'skills':
      await loadSkillsTab();
      break;
    case 'mcp':
      await loadMcpTab();
      break;
    case 'governance':
      await loadGovernanceTab();
      break;
    case 'memories':
      await loadMemoriesTab();
      break;
    case 'scheduler':
      await loadSchedulerTab();
      break;
    default:
      break;
  }
}

function renderRbacNotice(errMsg) {
  return (
    `<div class="warn-banner">` +
      `<strong>权限提示：</strong>${escapeHtml(errMsg)} ` +
      `<button type="button" class="btn btn-amber btn-xs" style="margin-left:8px" data-action="open-auth">切换管理员 / 主管账号</button>` +
    `</div>`
  );
}

/* --- Tab 1: Overview & FinOps --- */

async function loadOverviewTab() {
  const [ovRes, usageRes] = await Promise.allSettled([
    apiFetch('/api/v1/admin/overview'),
    apiFetch('/api/v1/admin/usage'),
  ]);

  if (ovRes.status === 'fulfilled') {
    state.adminData.overview = ovRes.value;
    const verEl = document.getElementById('header-version-badge');
    if (verEl && ovRes.value?.version) verEl.textContent = `v${ovRes.value.version}`;
    updateAdminTabBadgesFromOverview(ovRes.value);
  } else {
    state.adminData.overview = null;
  }

  if (usageRes.status === 'fulfilled') {
    state.adminData.usage = usageRes.value;
    state.adminData.usageError = null;
  } else {
    state.adminData.usage = state.adminData.overview?.usage_summary || null;
    state.adminData.usageError = usageRes.reason?.message || null;
  }

  renderOverviewTab();
}

function updateAdminTabBadgesFromOverview(ov) {
  if (!ov) return;
  const setBadge = (id, val) => {
    const el = document.getElementById(id);
    if (!el) return;
    const n = Number(val ?? 0);
    el.textContent = String(n);
    el.classList.toggle('hidden', n <= 0);
  };
  setBadge('tab-badge-rag', ov.documents_count);
  setBadge('tab-badge-skills', ov.skills_count);
  setBadge('tab-badge-approvals', ov.pending_approvals_count);
  setBadge('header-approval-badge', ov.pending_approvals_count);
  setBadge('tab-badge-tasks', ov.scheduled_tasks_count);
}

function renderOverviewTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;
  const ov = state.adminData.overview;
  if (!ov) {
    container.innerHTML = renderRbacNotice('无法加载运行总览（可能需要管理员或登录身份）');
    return;
  }

  const routes = Array.isArray(ov.model_routes) ? ov.model_routes : [];
  const plugins = Array.isArray(ov.mounted_plugins) ? ov.mounted_plugins : [];
  const usage = state.adminData.usage || ov.usage_summary || null;

  const routeRows = routes.length
    ? routes
        .map(
          (r) =>
            `<tr>` +
              `<td class="mono-cell"><strong>${escapeHtml(r.name)}</strong></td>` +
              `<td><span class="badge badge-indigo">${escapeHtml(r.tier || 'reasoning')}</span></td>` +
              `<td class="mono-cell">P${escapeHtml(r.priority ?? 0)} / W${escapeHtml(r.weight ?? 100)}</td>` +
              `<td><span class="badge ${r.state === 'open' ? 'badge-rose' : 'badge-emerald'}">${r.state === 'open' ? '熔断 OPEN' : '健康 CLOSED'}</span></td>` +
              `<td class="mono-cell">${formatNumber(r.total_successes ?? 0)} / ${formatNumber(r.total_failures ?? 0)}</td>` +
              `<td class="preview-cell">${escapeHtml(r.last_error || '—')}</td>` +
            `</tr>`
        )
        .join('')
    : `<tr><td colspan="6" class="muted-text">当前使用单模型 / 免 Key 演示路由（配置 .env 多路由后展示权重与熔断器状态）</td></tr>`;

  let deptRows = '';
  const byDept = usage?.by_department && typeof usage.by_department === 'object' ? Object.entries(usage.by_department) : [];
  if (byDept.length > 0) {
    deptRows = byDept
      .map(
        ([dept, stats]) =>
          `<tr>` +
            `<td><strong>${escapeHtml(dept)}</strong></td>` +
            `<td class="mono-cell">${formatNumber(stats.prompt_tokens)}</td>` +
            `<td class="mono-cell">${formatNumber(stats.completion_tokens)}</td>` +
            `<td class="mono-cell">${formatNumber(stats.tokens)}</td>` +
            `<td class="mono-cell text-emerald">$${Number(stats.cost_usd || 0).toFixed(5)}</td>` +
          `</tr>`
      )
      .join('');
  } else {
    deptRows = `<tr><td colspan="5" class="muted-text">今日暂无部门 Token 消耗记录</td></tr>`;
  }

  container.innerHTML =
    `<div class="kpi-grid">` +
      `<div class="kpi-card"><span class="kpi-label">会话总数</span><span class="kpi-value">${formatNumber(ov.sessions_count)}</span><span class="kpi-sub">Journal: ${escapeHtml(ov.journal_backend)}</span></div>` +
      `<div class="kpi-card"><span class="kpi-label">知识库文档</span><span class="kpi-value">${formatNumber(ov.documents_count)}</span><span class="kpi-sub">Vector: ${escapeHtml(ov.vector_store)}</span></div>` +
      `<div class="kpi-card"><span class="kpi-label">已注册工具 / Skills</span><span class="kpi-value">${formatNumber(ov.tools_count)} / ${formatNumber(ov.skills_count)}</span><span class="kpi-sub">Sandbox: ${escapeHtml(ov.sandbox_provider)}</span></div>` +
      `<div class="kpi-card"><span class="kpi-label">待人工审批</span><span class="kpi-value ${Number(ov.pending_approvals_count) > 0 ? 'text-amber' : ''}">${formatNumber(ov.pending_approvals_count)}</span><span class="kpi-sub">Four-Eyes SoD: ${ov.enforce_four_eyes ? '启用' : '关闭'}</span></div>` +
      `<div class="kpi-card"><span class="kpi-label">定时任务 / 凭证目标</span><span class="kpi-value">${formatNumber(ov.scheduled_tasks_count)} / ${formatNumber(ov.credential_targets_count)}</span><span class="kpi-sub">Profile: ${escapeHtml(ov.profile)}</span></div>` +
      `<div class="kpi-card"><span class="kpi-label">今日 FinOps 费用</span><span class="kpi-value text-emerald">$${Number(usage?.total_cost_usd || 0).toFixed(4)}</span><span class="kpi-sub">${formatNumber(usage?.total_tokens || 0)} Tokens</span></div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">🏗️ 基础设施拓扑 &amp; 插件状态</h3>` +
        `<div class="btn-row">` +
          `<a href="/metrics" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-xs">打开 Prometheus /metrics ↗</a>` +
          `<a href="/health" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-xs">/health JSON ↗</a>` +
        `</div>` +
      `</div>` +
      `<div class="panel-body">` +
        `<div class="topo-grid">` +
          `<div class="topo-item"><div class="topo-k">版本 / 运行档位</div><div class="topo-v">v${escapeHtml(ov.version)} · ${escapeHtml(ov.profile)}</div></div>` +
          `<div class="topo-item"><div class="topo-k">认证模式</div><div class="topo-v">${escapeHtml(ov.auth_mode)}</div></div>` +
          `<div class="topo-item"><div class="topo-k">审计事件日志</div><div class="topo-v">${escapeHtml(ov.journal_backend)}</div></div>` +
          `<div class="topo-item"><div class="topo-k">卸载产物存储</div><div class="topo-v">${escapeHtml(ov.artifact_store)}</div></div>` +
          `<div class="topo-item"><div class="topo-k">向量检索引擎</div><div class="topo-v">${escapeHtml(ov.vector_store)}</div></div>` +
          `<div class="topo-item"><div class="topo-k">代码执行沙箱</div><div class="topo-v">${escapeHtml(ov.sandbox_provider)}</div></div>` +
        `</div>` +
        `<div style="margin-top:12px" class="chips-row">` +
          `<span class="muted-text">已挂载插件:</span>` +
          plugins.map((pl) => `<span class="badge badge-blue">${escapeHtml(pl)}</span>`).join('') +
        `</div>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🚦 多模型路由健康度与熔断器</h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>路由名</th><th>层级</th><th>优先级 / 权重</th><th>熔断状态</th><th>成功 / 失败</th><th>最近错误</th></tr></thead>` +
          `<tbody>${routeRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">💰 部门级 FinOps 用量核算 (${escapeHtml(usage?.date || '今日')})</h3>` +
        (usage?.rpm_limit ? `<span class="badge badge-slate">RPM 限流: ${escapeHtml(usage.rpm_limit)}/min</span>` : '') +
      `</div>` +
      (state.adminData.usageError && !usage
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.usageError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>部门</th><th>Prompt Tokens</th><th>Completion Tokens</th><th>总 Tokens</th><th>估算费用 (USD)</th></tr></thead>` +
              `<tbody>${deptRows}</tbody>` +
            `</table>` +
          `</div>`) +
    `</div>`;
}

/* --- Tab 2: Knowledge Base (RAG) --- */

async function loadRagTab() {
  try {
    const data = await apiFetch('/api/v1/rag/documents');
    state.adminData.ragDocs = Array.isArray(data?.documents) ? data.documents : [];
    const badge = document.getElementById('tab-badge-rag');
    if (badge) {
      badge.textContent = String(state.adminData.ragDocs.length);
      badge.classList.toggle('hidden', state.adminData.ragDocs.length === 0);
    }
  } catch (err) {
    showToast(`加载知识库文档失败: ${err.message}`, 'error');
    state.adminData.ragDocs = [];
  }
  renderRagTab();
}

function renderRagTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const docs = state.adminData.ragDocs;
  const lastUp = state.adminData.ragLastUpload;
  const hits = state.adminData.ragHits || [];

  const docRows = docs.length
    ? docs
        .map(
          (d) =>
            `<tr>` +
              `<td class="mono-cell">${escapeHtml(d.doc_id)}</td>` +
              `<td><strong>${escapeHtml(d.source)}</strong></td>` +
              `<td class="mono-cell">${escapeHtml(d.tenant_id || '—')}</td>` +
              `<td><span class="badge ${d.visibility === 'public' ? 'badge-emerald' : 'badge-blue'}">${escapeHtml(d.visibility || 'tenant')}</span></td>` +
              `<td class="mono-cell">${formatNumber(d.parent_count ?? 0)} / ${formatNumber(d.chunk_count ?? 0)}</td>` +
              `<td class="preview-cell">${escapeHtml(d.preview || '')}</td>` +
              `<td><button type="button" class="btn btn-danger-ghost btn-xs" data-action="delete-rag-doc" data-doc-id="${escapeHtml(d.doc_id)}">删除</button></td>` +
            `</tr>`
        )
        .join('')
    : `<tr><td colspan="7" class="muted-text">知识库暂无文档，请在上方拖拽或选择文件上传。</td></tr>`;

  const hitsHtml = hits.length
    ? hits
        .map(
          (h) =>
            `<div class="rag-hit-card">` +
              `<div class="rag-hit-head">` +
                `<div class="chips-row">` +
                  `<span class="badge badge-cyan">${escapeHtml(h.citation_id)}</span>` +
                  `<strong>${escapeHtml(h.source)}</strong>` +
                  (h.section_path ? `<span class="muted-text">${escapeHtml(h.section_path)}</span>` : '') +
                `</div>` +
                `<span class="badge badge-emerald">Score ${Number(h.score || 0).toFixed(4)}</span>` +
              `</div>` +
              `<div class="rag-hit-snippet">${escapeHtml(h.snippet || '')}</div>` +
              (h.parent_context
                ? `<details class="trace-details"><summary>查看 Parent 完整上下文</summary><div class="trace-details-body" style="white-space:pre-wrap">${escapeHtml(h.parent_context)}</div></details>`
                : '') +
            `</div>`
        )
        .join('')
    : '<div class="muted-text">输入检索词后点击「执行混合检索」，验证 BM25 + 向量 + Rerank 召回效果。</div>';

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">📤 上传文档到企业知识库</h3>` +
        `<div class="btn-row">` +
          `<label class="muted-text" for="rag-visibility-select">可见范围</label>` +
          `<select id="rag-visibility-select" class="select-input select-sm">` +
            `<option value="tenant">当前租户私有 (tenant)</option>` +
            `<option value="public">全租户公开 (public · 需管理员)</option>` +
          `</select>` +
        `</div>` +
      `</div>` +
      `<div class="panel-body">` +
        `<input type="file" id="rag-file-input" class="hidden" accept=".md,.markdown,.txt,.log,.csv,.json,.docx,.xlsx,.pdf" />` +
        `<div id="rag-dropzone" class="dropzone" tabindex="0">` +
          `<div class="dropzone-title">拖拽文件到此处，或点击选择本地文档</div>` +
          `<div class="dropzone-sub">原生支持 .md / .txt / .csv / .json / .docx / .xlsx / .pdf 自动解析、父子切分与混合索引</div>` +
        `</div>` +
        (lastUp
          ? `<div class="info-banner" style="margin-top:12px;margin-bottom:0">` +
              `✓ 最近入库 <strong>${escapeHtml(lastUp.source)}</strong> (${escapeHtml(lastUp.format)}) · ` +
              `${formatNumber(lastUp.char_count)} 字符 · ${formatNumber(lastUp.page_or_sheet_count)} 页/表 · ` +
              `Parent ${formatNumber(lastUp.parents_indexed)} / Child ${formatNumber(lastUp.children_indexed)}` +
              (lastUp.warnings && lastUp.warnings.length ? ` · 提示: ${escapeHtml(lastUp.warnings.join('; '))}` : '') +
            `</div>`
          : '') +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">📑 已索引文档列表 (${docs.length})</h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>Doc ID</th><th>文档来源</th><th>租户</th><th>可见性</th><th>Parent / Chunks</th><th>摘要预览</th><th>操作</th></tr></thead>` +
          `<tbody>${docRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🔎 Hybrid RAG 混合检索调试台</h3></div>` +
      `<div class="panel-body">` +
        `<form id="form-rag-search" class="btn-row" style="margin-bottom:14px">` +
          `<input type="text" id="rag-search-query" class="text-input" style="flex:1;min-width:220px" value="${escapeHtml(state.adminData.ragQuery)}" placeholder="例如：SF6 高压断路器紧急闭锁阈值是多少？" required />` +
          `<input type="number" id="rag-search-topk" class="text-input" style="width:84px" min="1" max="20" value="${escapeHtml(state.adminData.ragTopK)}" title="Top K" />` +
          `<button type="submit" class="btn btn-primary">执行混合检索</button>` +
        `</form>` +
        `<div style="display:flex;flex-direction:column;gap:10px">${hitsHtml}</div>` +
      `</div>` +
    `</div>`;

  bindRagTabEvents();
}

function bindRagTabEvents() {
  const dropzone = document.getElementById('rag-dropzone');
  const fileInput = document.getElementById('rag-file-input');
  if (dropzone && fileInput) {
    dropzone.addEventListener('click', () => fileInput.click());
    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
    dropzone.addEventListener('dragleave', () => dropzone.classList.remove('drag-over'));
    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
      const file = e.dataTransfer?.files?.[0];
      if (file) uploadRagDocument(file);
    });
    fileInput.addEventListener('change', () => {
      const file = fileInput.files?.[0];
      fileInput.value = '';
      if (file) uploadRagDocument(file);
    });
  }

  const searchForm = document.getElementById('form-rag-search');
  if (searchForm) {
    searchForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = document.getElementById('rag-search-query')?.value.trim() || '';
      const topK = Number(document.getElementById('rag-search-topk')?.value || 5);
      if (!q) return;
      state.adminData.ragQuery = q;
      state.adminData.ragTopK = topK;
      try {
        const res = await apiFetch('/api/v1/rag/search', {
          method: 'POST',
          body: { query: q, top_k: topK },
        });
        state.adminData.ragHits = Array.isArray(res?.hits) ? res.hits : [];
        renderRagTab();
      } catch (err) {
        showToast(`知识库检索失败: ${err.message}`, 'error');
      }
    });
  }
}

async function uploadRagDocument(file) {
  const vis = document.getElementById('rag-visibility-select')?.value || 'tenant';
  showToast(`正在解析并索引 ${file.name}...`, 'info');
  try {
    const content_base64 = await fileToBase64(file);
    const body = { filename: file.name, content_base64 };
    if (vis === 'public') body.visibility = 'public';
    const res = await apiFetch('/api/v1/rag/upload', { method: 'POST', body });
    state.adminData.ragLastUpload = res;
    showToast(`文档「${file.name}」索引成功（${res.children_indexed ?? 0} 个子块）`, 'success');
    await loadRagTab();
  } catch (err) {
    showToast(`知识库上传失败: ${err.message}`, 'error', 5000);
  }
}

/* --- Tab 3: Skill Lifecycle --- */

async function loadSkillsTab() {
  try {
    const data = await apiFetch('/api/v1/skills/readiness');
    state.adminData.skills = Array.isArray(data?.skills) ? data.skills : [];
    state.adminData.skillStats = data?.invocation_stats || {};
    const badge = document.getElementById('tab-badge-skills');
    if (badge) {
      badge.textContent = String(state.adminData.skills.length);
      badge.classList.toggle('hidden', state.adminData.skills.length === 0);
    }
  } catch (err) {
    showToast(`加载 Skill 诊断失败: ${err.message}`, 'error');
  }
  renderSkillsTab();
}

function renderSkillsTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const skills = state.adminData.skills || [];
  const statsMap = state.adminData.skillStats || {};

  const rows = skills.length
    ? skills
        .map((sk) => {
          const stat = statsMap[sk.skill_name] || {};
          const declared = (sk.declared_tools || [])
            .map((t) => `<span class="mono-chip">${escapeHtml(t)}</span>`)
            .join(' ');
          const missing = (sk.missing_tools || [])
            .map((t) => `<span class="badge badge-rose">缺失: ${escapeHtml(t)}</span>`)
            .join(' ');
          const warnings = (sk.warnings || [])
            .map((w) => `<div class="muted-text text-amber">⚠ ${escapeHtml(w)}</div>`)
            .join('');
          return (
            `<tr>` +
              `<td><strong>${escapeHtml(sk.skill_name)}</strong></td>` +
              `<td><span class="badge ${sk.ready ? 'badge-emerald' : 'badge-amber'}">${sk.ready ? '✓ Ready' : '⚠ 未就绪'}</span></td>` +
              `<td>` +
                `<select class="select-input select-sm" data-action="change-skill-status" data-skill="${escapeHtml(sk.skill_name)}">` +
                  `<option value="published" ${sk.status === 'published' ? 'selected' : ''}>published</option>` +
                  `<option value="draft" ${sk.status === 'draft' ? 'selected' : ''}>draft</option>` +
                  `<option value="deprecated" ${sk.status === 'deprecated' ? 'selected' : ''}>deprecated</option>` +
                `</select>` +
              `</td>` +
              `<td><div class="chips-row">${declared || '<span class="muted-text">未限定</span>'}${missing}</div></td>` +
              `<td class="mono-cell">${formatNumber(stat.invocations ?? 0)} 次<div class="muted-text">${stat.last_invoked_at_ms ? formatRelativeTime(stat.last_invoked_at_ms) : '从未调用'}</div></td>` +
              `<td>${warnings || '<span class="muted-text">无告警</span>'}</td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="6" class="muted-text">未发现 SKILL.md 技能包</td></tr>`;

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">🧩 Skill 就绪诊断与生命周期管理 (${skills.length})</h3>` +
        `<button type="button" class="btn btn-primary btn-sm" data-action="reload-skills">↻ 热重载磁盘 Skills</button>` +
      `</div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>Skill 名称</th><th>就绪状态</th><th>生命周期状态</th><th>声明工具 / 缺失诊断</th><th>调用统计</th><th>诊断告警</th></tr></thead>` +
          `<tbody>${rows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>`;
}

/* --- Tab 4: MCP & Tools Directory --- */

async function loadMcpTab() {
  const [toolsRes, mcpRes] = await Promise.allSettled([
    apiFetch('/api/v1/admin/tools'),
    apiFetch('/api/v1/admin/mcp/servers'),
  ]);

  state.adminData.tools =
    toolsRes.status === 'fulfilled' && Array.isArray(toolsRes.value?.tools)
      ? toolsRes.value.tools
      : [];
  state.adminData.mcpServers =
    mcpRes.status === 'fulfilled' && Array.isArray(mcpRes.value?.servers)
      ? mcpRes.value.servers
      : [];

  renderMcpTab();
}

function renderMcpTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const filter = (state.adminData.toolFilter || '').toLowerCase();
  const filteredTools = (state.adminData.tools || []).filter(
    (t) => !filter || t.name.toLowerCase().includes(filter) || (t.description || '').toLowerCase().includes(filter)
  );

  const serverRows = (state.adminData.mcpServers || []).length
    ? state.adminData.mcpServers
        .map((s) => {
          const mounted = (s.tools_mounted || [])
            .map((t) => `<span class="mono-chip">${escapeHtml(t)}</span>`)
            .join(' ');
          return (
            `<tr>` +
              `<td><strong>${escapeHtml(s.name)}</strong></td>` +
              `<td><span class="badge badge-indigo">${escapeHtml(s.transport || 'http')}</span></td>` +
              `<td class="mono-cell">${escapeHtml(s.endpoint || s.http_endpoint || '—')}</td>` +
              `<td class="mono-cell">${escapeHtml(s.namespace_prefix || '')}</td>` +
              `<td><span class="badge badge-emerald">${escapeHtml(s.status || 'connected')}</span></td>` +
              `<td><div class="chips-row">${mounted || '—'}</div></td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="6" class="muted-text">暂无已挂载 MCP 服务器</td></tr>`;

  const toolRows = filteredTools.length
    ? filteredTools
        .map(
          (t) =>
            `<tr>` +
              `<td class="mono-cell"><strong>${escapeHtml(t.name)}</strong></td>` +
              `<td>${renderRiskBadge(t.risk_level)}</td>` +
              `<td class="mono-cell">${escapeHtml(t.timeout_seconds ?? 30)}s</td>` +
              `<td class="preview-cell">${escapeHtml(t.description || '')}</td>` +
            `</tr>`
        )
        .join('')
    : `<tr><td colspan="4" class="muted-text">未匹配到符合条件的工具</td></tr>`;

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🔌 动态挂载外部 Streamable HTTP MCP 服务器</h3></div>` +
      `<form id="form-mount-mcp" class="panel-body">` +
        `<div class="form-grid-2">` +
          `<div class="form-group"><label for="mcp-name">服务器名称</label><input type="text" id="mcp-name" class="text-input" placeholder="如 erp_gateway" required /></div>` +
          `<div class="form-group"><label for="mcp-endpoint">HTTP Endpoint URL</label><input type="url" id="mcp-endpoint" class="text-input" placeholder="https://mcp.internal.example/mcp" required /></div>` +
          `<div class="form-group"><label for="mcp-prefix">工具命名空间前缀（可选）</label><input type="text" id="mcp-prefix" class="text-input" placeholder="如 mcp_erp_" /></div>` +
          `<div class="form-group"><label for="mcp-token">Bearer Token（可选）</label><input type="password" id="mcp-token" class="text-input" placeholder="留空表示无需认证" /></div>` +
        `</div>` +
        `<button type="submit" class="btn btn-primary btn-sm">连接并挂载 MCP 工具</button>` +
      `</form>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🛰️ 已挂载 MCP 服务器 (${state.adminData.mcpServers.length})</h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>名称</th><th>传输协议</th><th>Endpoint</th><th>命名空间前缀</th><th>状态</th><th>挂载工具</th></tr></thead>` +
          `<tbody>${serverRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">🧰 已注册工具目录 (${filteredTools.length} / ${state.adminData.tools.length})</h3>` +
        `<input type="search" id="admin-tool-filter" class="text-input input-xs" style="width:240px" value="${escapeHtml(state.adminData.toolFilter)}" placeholder="按工具名或描述筛选..." />` +
      `</div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>工具名称</th><th>风险分级</th><th>超时</th><th>功能描述</th></tr></thead>` +
          `<tbody>${toolRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>`;

  const mountForm = document.getElementById('form-mount-mcp');
  if (mountForm) {
    mountForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const name = document.getElementById('mcp-name')?.value.trim();
      const http_endpoint = document.getElementById('mcp-endpoint')?.value.trim();
      const namespace_prefix = document.getElementById('mcp-prefix')?.value.trim() || undefined;
      const bearer_token = document.getElementById('mcp-token')?.value.trim() || undefined;
      if (!name || !http_endpoint) return;
      try {
        await apiFetch('/api/v1/admin/mcp/servers', {
          method: 'POST',
          body: { name, http_endpoint, namespace_prefix, bearer_token },
        });
        showToast(`MCP 服务器「${name}」挂载成功`, 'success');
        await loadMcpTab();
      } catch (err) {
        showToast(`挂载 MCP 失败: ${err.message}`, 'error', 5000);
      }
    });
  }

  const filterInput = document.getElementById('admin-tool-filter');
  if (filterInput) {
    filterInput.addEventListener('input', (e) => {
      state.adminData.toolFilter = e.target.value;
      renderMcpTab();
      const next = document.getElementById('admin-tool-filter');
      if (next) {
        next.focus();
        next.setSelectionRange(next.value.length, next.value.length);
      }
    });
  }
}

/* --- Tab 5: Security Governance Center --- */

async function loadGovernanceTab() {
  const [apRes, polRes, topRes, credRes] = await Promise.allSettled([
    apiFetch('/api/v1/approvals'),
    apiFetch('/api/v1/admin/policies'),
    apiFetch('/api/v1/admin/topics'),
    apiFetch('/api/v1/admin/credentials/targets'),
  ]);

  state.adminData.approvals =
    apRes.status === 'fulfilled' && Array.isArray(apRes.value?.pending) ? apRes.value.pending : [];
  state.pendingApprovalsCount = state.adminData.approvals.length;
  const hBadge = document.getElementById('header-approval-badge');
  const tBadge = document.getElementById('tab-badge-approvals');
  [hBadge, tBadge].forEach((el) => {
    if (!el) return;
    el.textContent = String(state.pendingApprovalsCount);
    el.classList.toggle('hidden', state.pendingApprovalsCount === 0);
  });

  if (polRes.status === 'fulfilled') {
    state.adminData.policies = polRes.value || { default_action: 'allow', rules: [] };
    state.adminData.policiesError = null;
  } else {
    state.adminData.policiesError = polRes.reason?.message || '无权读取策略';
  }

  if (topRes.status === 'fulfilled') {
    state.adminData.topics = Array.isArray(topRes.value?.rules) ? topRes.value.rules : [];
    state.adminData.topicsError = null;
  } else {
    state.adminData.topicsError = topRes.reason?.message || '无权读取话题规则';
  }

  if (credRes.status === 'fulfilled') {
    state.adminData.credentialTargets = Array.isArray(credRes.value?.targets)
      ? credRes.value.targets
      : [];
    state.adminData.credentialsError = null;
  } else {
    state.adminData.credentialsError = credRes.reason?.message || '无权读取零信任凭证目标';
  }

  renderGovernanceTab();
}

function renderGovernanceTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const approvals = state.adminData.approvals || [];
  const approvalsHtml = approvals.length
    ? `<div class="approval-list">` +
        approvals
          .map(
            (ap) =>
              `<div class="approval-card">` +
                `<div class="inline-gov-header">` +
                  `<div class="inline-gov-title">🛡️ ${escapeHtml(ap.tool_name)} <span class="badge badge-amber">${escapeHtml(ap.approval_id)}</span></div>` +
                  `<div class="chips-row">` +
                    `<span class="badge badge-blue">租户: ${escapeHtml(ap.tenant_id || 'default')}</span>` +
                    `<span class="badge badge-slate">申请人: ${escapeHtml(ap.requester_id || ap.requester || 'anonymous')}</span>` +
                    `<span class="badge badge-violet">需角色: ${escapeHtml((ap.required_roles || []).join(', '))}</span>` +
                  `</div>` +
                `</div>` +
                `<div class="muted-text">会话: <code>${escapeHtml(ap.session_id || '')}</code> · ${escapeHtml(ap.reason || '')}</div>` +
                `<pre class="inline-gov-args">${escapeHtml(prettyJson(ap.arguments))}</pre>` +
                `<div class="inline-gov-controls">` +
                  `<input type="text" class="text-input input-xs" data-approval-note="${escapeHtml(ap.approval_id)}" value="${escapeHtml(state.approvalNotes[ap.approval_id] || '')}" placeholder="输入审批意见..." />` +
                  `<button type="button" class="btn btn-emerald btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="true">✓ 批准 (Approve)</button>` +
                  `<button type="button" class="btn btn-danger btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="false">✕ 拒绝 (Reject)</button>` +
                `</div>` +
              `</div>`
          )
          .join('') +
      `</div>`
    : `<div class="empty-mini">当前没有待处理的高危审批请求。</div>`;

  const policies = state.adminData.policies?.rules || [];
  const policyRows = policies.length
    ? policies
        .map((r) => {
          const act = String(r.action || 'allow').toLowerCase();
          const actBadge =
            act === 'deny' ? 'badge-rose' : act === 'ask' ? 'badge-amber' : 'badge-emerald';
          return (
            `<tr>` +
              `<td class="mono-cell"><strong>${escapeHtml(r.id)}</strong></td>` +
              `<td><span class="badge ${r.mode === 'audit' ? 'badge-violet' : 'badge-blue'}">${escapeHtml(r.mode || 'enforce')}</span></td>` +
              `<td><span class="badge ${actBadge}">${escapeHtml(act.toUpperCase())}</span></td>` +
              `<td class="mono-cell">${escapeHtml((r.tools || []).join(', '))}</td>` +
              `<td class="mono-cell">${escapeHtml((r.roles || []).join(', ') || '*')}${r.exclude_roles?.length ? ` (除 ${escapeHtml(r.exclude_roles.join(','))})` : ''}</td>` +
              `<td class="preview-cell">${escapeHtml(r.reason || r.description || '')}</td>` +
              `<td><button type="button" class="btn btn-danger-ghost btn-xs" data-action="delete-policy" data-rule-id="${escapeHtml(r.id)}">删除</button></td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="7" class="muted-text">暂无动态 ACP 策略规则</td></tr>`;

  const topics = state.adminData.topics || [];
  const topicRows = topics.length
    ? topics
        .map(
          (t) =>
            `<tr>` +
              `<td class="mono-cell"><strong>${escapeHtml(t.rule_id)}</strong></td>` +
              `<td><span class="badge ${t.action === 'allow' ? 'badge-emerald' : t.action === 'redirect' ? 'badge-amber' : 'badge-rose'}">${escapeHtml(t.action)}</span></td>` +
              `<td class="mono-cell">${escapeHtml((t.keywords || []).join(', ') || '—')}</td>` +
              `<td class="mono-cell">${escapeHtml(t.regex || '—')}</td>` +
              `<td class="preview-cell">${escapeHtml(t.redirect_message || t.reason || '—')}</td>` +
              `<td><button type="button" class="btn btn-danger-ghost btn-xs" data-action="delete-topic" data-rule-id="${escapeHtml(t.rule_id)}">删除</button></td>` +
            `</tr>`
        )
        .join('')
    : `<tr><td colspan="6" class="muted-text">暂无话题准入拦截规则</td></tr>`;

  const targets = state.adminData.credentialTargets || [];
  const targetRows = targets.length
    ? targets
        .map(
          (t) =>
            `<tr>` +
              `<td class="mono-cell"><strong>${escapeHtml(t.name)}</strong></td>` +
              `<td class="mono-cell">${escapeHtml((t.allowed_hosts || []).join(', '))}</td>` +
              `<td class="mono-cell">${escapeHtml(t.inject_header || 'Authorization')} (${escapeHtml(t.inject_prefix || '')})</td>` +
              `<td class="mono-cell">${escapeHtml(t.tenant_id || 'all')}</td>` +
              `<td><span class="badge badge-emerald">Secret 托管隔离</span></td>` +
            `</tr>`
        )
        .join('')
    : `<tr><td colspan="5" class="muted-text">暂未注册零信任主机侧凭证目标</td></tr>`;

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">📥 Supervisor 人工审批队列 (${approvals.length})</h3>` +
        `<span class="badge ${state.auth?.enforce_four_eyes ? 'badge-amber' : 'badge-slate'}">四眼原则 SoD: ${state.auth?.enforce_four_eyes ? '已强制启用（申请人不可自批）' : '开发模式'}</span>` +
      `</div>` +
      `<div class="panel-body">${approvalsHtml}</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">⚖️ 动态访问控制策略 (ACP)</h3>` +
        `<span class="badge badge-slate">默认动作: ${escapeHtml(state.adminData.policies?.default_action || 'allow')}</span>` +
      `</div>` +
      (state.adminData.policiesError
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.policiesError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>Rule ID</th><th>模式</th><th>决策</th><th>匹配工具</th><th>角色约束</th><th>原因说明</th><th>操作</th></tr></thead>` +
              `<tbody>${policyRows}</tbody>` +
            `</table>` +
          `</div>` +
          `<form id="form-add-policy" class="panel-body" style="border-top:1px solid var(--border-subtle)">` +
            `<div class="section-head"><h4>＋ 热新增 ACP 策略规则</h4></div>` +
            `<div class="form-grid-3">` +
              `<div class="form-group"><label for="pol-id">规则 ID</label><input type="text" id="pol-id" class="text-input" placeholder="如 block_prod_drop" required /></div>` +
              `<div class="form-group"><label for="pol-mode">执行模式</label><select id="pol-mode" class="select-input"><option value="enforce">enforce（强制）</option><option value="audit">audit（影子审计）</option></select></div>` +
              `<div class="form-group"><label for="pol-action">策略动作</label><select id="pol-action" class="select-input"><option value="ask">ask（触发人工审批）</option><option value="deny">deny（直接拒绝）</option><option value="allow">allow（显式放行）</option></select></div>` +
              `<div class="form-group"><label for="pol-tools">工具通配（逗号分隔）</label><input type="text" id="pol-tools" class="text-input" placeholder="如 mcp_*, query_sql_*" required /></div>` +
              `<div class="form-group"><label for="pol-roles">适用角色（可选，逗号分隔）</label><input type="text" id="pol-roles" class="text-input" placeholder="如 member, analyst" /></div>` +
              `<div class="form-group"><label for="pol-reason">策略原因</label><input type="text" id="pol-reason" class="text-input" placeholder="说明命中策略时的提示理由" /></div>` +
            `</div>` +
            `<button type="submit" class="btn btn-primary btn-sm">热生效此策略</button>` +
          `</form>`) +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🚧 前置话题准入护栏 (Topic Admission Guard)</h3></div>` +
      (state.adminData.topicsError
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.topicsError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>Rule ID</th><th>动作</th><th>关键词</th><th>正则</th><th>拦截/引导文案</th><th>操作</th></tr></thead>` +
              `<tbody>${topicRows}</tbody>` +
            `</table>` +
          `</div>` +
          `<form id="form-add-topic" class="panel-body" style="border-top:1px solid var(--border-subtle)">` +
            `<div class="section-head"><h4>＋ 新增话题准入规则</h4></div>` +
            `<div class="form-grid-3">` +
              `<div class="form-group"><label for="top-id">规则 ID</label><input type="text" id="top-id" class="text-input" placeholder="如 block_stock_tips" required /></div>` +
              `<div class="form-group"><label for="top-action">动作</label><select id="top-action" class="select-input"><option value="block">block（拦截）</option><option value="redirect">redirect（引导重定向）</option><option value="allow">allow（放行白名单）</option></select></div>` +
              `<div class="form-group"><label for="top-keywords">关键词（逗号分隔）</label><input type="text" id="top-keywords" class="text-input" placeholder="如 炒股, 内幕交易" /></div>` +
              `<div class="form-group"><label for="top-regex">正则表达式（可选）</label><input type="text" id="top-regex" class="text-input" placeholder="可选正则" /></div>` +
              `<div class="form-group"><label for="top-reason">拦截原因 / 引导回复</label><input type="text" id="top-reason" class="text-input" placeholder="例如：本助手仅服务工业运维与合规分析" /></div>` +
              `<div class="form-group" style="justify-content:flex-end"><button type="submit" class="btn btn-primary btn-sm">添加话题规则</button></div>` +
            `</div>` +
          `</form>`) +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">🔐 零信任凭证中继目标 (Zero-Trust Credential Relay)</h3></div>` +
      (state.adminData.credentialsError
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.credentialsError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>目标名</th><th>白名单域名 (SSRF 防护)</th><th>注入 Header</th><th>租户</th><th>密钥状态</th></tr></thead>` +
              `<tbody>${targetRows}</tbody>` +
            `</table>` +
          `</div>` +
          `<form id="form-add-cred" class="panel-body" style="border-top:1px solid var(--border-subtle)">` +
            `<div class="section-head"><h4>＋ 注册零信任凭证目标（明文仅存宿主机，永不下发沙箱）</h4></div>` +
            `<div class="form-grid-3">` +
              `<div class="form-group"><label for="cred-name">目标名称</label><input type="text" id="cred-name" class="text-input" placeholder="如 github_api" required /></div>` +
              `<div class="form-group"><label for="cred-secret">上游密钥值</label><input type="password" id="cred-secret" class="text-input" placeholder="ghp_... / sk-..." required /></div>` +
              `<div class="form-group"><label for="cred-hosts">白名单域名（逗号分隔）</label><input type="text" id="cred-hosts" class="text-input" placeholder="api.github.com, *.internal.corp" required /></div>` +
              `<div class="form-group"><label for="cred-header">注入 Header</label><input type="text" id="cred-header" class="text-input" value="Authorization" /></div>` +
              `<div class="form-group"><label for="cred-prefix">注入前缀</label><input type="text" id="cred-prefix" class="text-input" value="Bearer " /></div>` +
              `<div class="form-group" style="justify-content:flex-end"><button type="submit" class="btn btn-primary btn-sm">注册凭证目标</button></div>` +
            `</div>` +
          `</form>`) +
    `</div>`;

  bindGovernanceForms();
}

function bindGovernanceForms() {
  const polForm = document.getElementById('form-add-policy');
  if (polForm) {
    polForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = document.getElementById('pol-id')?.value.trim();
      const mode = document.getElementById('pol-mode')?.value || 'enforce';
      const action = document.getElementById('pol-action')?.value || 'ask';
      const tools = (document.getElementById('pol-tools')?.value || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const roles = (document.getElementById('pol-roles')?.value || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const reason = document.getElementById('pol-reason')?.value.trim() || '';
      if (!id || tools.length === 0) return;
      try {
        await apiFetch('/api/v1/admin/policies/rules', {
          method: 'POST',
          body: { id, mode, action, tools, roles, reason },
        });
        showToast(`ACP 策略「${id}」已热生效`, 'success');
        await loadGovernanceTab();
      } catch (err) {
        showToast(`添加策略失败: ${err.message}`, 'error');
      }
    });
  }

  const topForm = document.getElementById('form-add-topic');
  if (topForm) {
    topForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const rule_id = document.getElementById('top-id')?.value.trim();
      const action = document.getElementById('top-action')?.value || 'block';
      const keywords = (document.getElementById('top-keywords')?.value || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const regex = document.getElementById('top-regex')?.value.trim() || null;
      const reason = document.getElementById('top-reason')?.value.trim() || '';
      if (!rule_id) return;
      try {
        await apiFetch('/api/v1/admin/topics', {
          method: 'POST',
          body: {
            rule_id,
            action,
            keywords,
            regex,
            reason,
            redirect_message: action === 'redirect' ? reason : '',
            enabled: true,
          },
        });
        showToast(`话题规则「${rule_id}」已添加`, 'success');
        await loadGovernanceTab();
      } catch (err) {
        showToast(`添加话题规则失败: ${err.message}`, 'error');
      }
    });
  }

  const credForm = document.getElementById('form-add-cred');
  if (credForm) {
    credForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const name = document.getElementById('cred-name')?.value.trim();
      const secret_value = document.getElementById('cred-secret')?.value || '';
      const allowed_hosts = (document.getElementById('cred-hosts')?.value || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const inject_header = document.getElementById('cred-header')?.value.trim() || 'Authorization';
      const inject_prefix = document.getElementById('cred-prefix')?.value ?? 'Bearer ';
      if (!name || !secret_value || allowed_hosts.length === 0) return;
      try {
        await apiFetch('/api/v1/admin/credentials/targets', {
          method: 'POST',
          body: { name, secret_value, allowed_hosts, inject_header, inject_prefix },
        });
        showToast(`零信任凭证目标「${name}」已注册`, 'success');
        await loadGovernanceTab();
      } catch (err) {
        showToast(`注册凭证目标失败: ${err.message}`, 'error');
      }
    });
  }
}

/* --- Tab 6: Long-Term Memories --- */

async function loadMemoriesTab() {
  const params = new URLSearchParams();
  if (state.adminData.memoryProjectFilter) params.set('project_id', state.adminData.memoryProjectFilter);
  if (state.adminData.memoryQuery.trim()) params.set('query', state.adminData.memoryQuery.trim());
  const qs = params.toString() ? `?${params.toString()}` : '';
  try {
    const data = await apiFetch(`/api/v1/memories${qs}`);
    state.adminData.memories = Array.isArray(data?.memories) ? data.memories : [];
  } catch (err) {
    showToast(`加载长期记忆失败: ${err.message}`, 'error');
    state.adminData.memories = [];
  }
  renderMemoriesTab();
}

function renderMemoriesTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const memories = state.adminData.memories || [];
  const rows = memories.length
    ? memories
        .map((m) => {
          const tags = (m.tags || [])
            .map((t) => `<span class="mono-chip">#${escapeHtml(t)}</span>`)
            .join(' ');
          return (
            `<tr>` +
              `<td>` +
                `<div class="chips-row">` +
                  `<span class="badge ${m.scope === 'global' ? 'badge-violet' : 'badge-blue'}">${escapeHtml(m.scope || 'project')}</span>` +
                  `<span class="badge badge-slate">${escapeHtml(m.category || 'fact')}</span>` +
                `</div>` +
                `<div class="muted-text" style="margin-top:3px">项目: ${escapeHtml(m.project_id || 'default')}</div>` +
              `</td>` +
              `<td style="max-width:440px;white-space:pre-wrap">${escapeHtml(m.content || '')}</td>` +
              `<td><div class="chips-row">${tags || '—'}</div></td>` +
              `<td class="mono-cell">${formatNumber(m.access_count ?? 0)} 次<div class="muted-text">${formatRelativeTime(m.created_at_ms)}</div></td>` +
              `<td><button type="button" class="btn btn-danger-ghost btn-xs" data-action="delete-memory" data-mid="${escapeHtml(m.memory_id)}">删除</button></td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="5" class="muted-text">暂无长期记忆条目</td></tr>`;

  const projOptions = ['<option value="default">default</option>'];
  for (const p of state.projects) {
    if (p.project_id !== 'default') {
      projOptions.push(`<option value="${escapeHtml(p.project_id)}">${escapeHtml(p.name || p.project_id)}</option>`);
    }
  }

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">➕ 写入长期项目 / 全局记忆</h3></div>` +
      `<form id="form-create-memory" class="panel-body">` +
        `<div class="form-group"><label for="mem-content">记忆内容</label><textarea id="mem-content" class="text-input" rows="2" placeholder="例如：金山石化 A 区优先使用二级降温预案，联系人值班室分机 8021" required></textarea></div>` +
        `<div class="form-grid-3">` +
          `<div class="form-group"><label for="mem-project">所属项目</label><select id="mem-project" class="select-input">${projOptions.join('')}</select></div>` +
          `<div class="form-group"><label for="mem-scope">作用域</label><select id="mem-scope" class="select-input"><option value="project">project（项目级）</option><option value="global">global（跨项目全局）</option></select></div>` +
          `<div class="form-group"><label for="mem-category">分类</label><select id="mem-category" class="select-input"><option value="fact">fact（事实）</option><option value="preference">preference（偏好）</option><option value="decision">decision（决策）</option><option value="runbook">runbook（操作手册）</option></select></div>` +
        `</div>` +
        `<div class="btn-row">` +
          `<input type="text" id="mem-tags" class="text-input" style="flex:1;min-width:180px" placeholder="标签（逗号分隔，如 safety, plant_a）" />` +
          `<button type="submit" class="btn btn-primary btn-sm">保存记忆</button>` +
        `</div>` +
      `</form>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">🧠 已存储长期记忆 (${memories.length})</h3>` +
        `<form id="form-search-memory" class="btn-row">` +
          `<input type="search" id="mem-search-input" class="text-input input-xs" style="width:220px" value="${escapeHtml(state.adminData.memoryQuery)}" placeholder="双语关键词召回..." />` +
          `<button type="submit" class="btn btn-secondary btn-xs">检索</button>` +
        `</form>` +
      `</div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>作用域 / 项目</th><th>记忆内容</th><th>标签</th><th>命中次数</th><th>操作</th></tr></thead>` +
          `<tbody>${rows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>`;

  document.getElementById('form-create-memory')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const content = document.getElementById('mem-content')?.value.trim();
    const project_id = document.getElementById('mem-project')?.value || 'default';
    const scope = document.getElementById('mem-scope')?.value || 'project';
    const category = document.getElementById('mem-category')?.value || 'fact';
    const tags = (document.getElementById('mem-tags')?.value || '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (!content) return;
    try {
      await apiFetch('/api/v1/memories', {
        method: 'POST',
        body: { content, project_id, scope, category, tags },
      });
      showToast('长期记忆已持久化写入', 'success');
      await loadMemoriesTab();
    } catch (err) {
      showToast(`写入记忆失败: ${err.message}`, 'error');
    }
  });

  document.getElementById('form-search-memory')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    state.adminData.memoryQuery = document.getElementById('mem-search-input')?.value || '';
    await loadMemoriesTab();
  });
}

/* --- Tab 7: Autonomous Scheduled Tasks --- */

async function loadSchedulerTab() {
  try {
    const data = await apiFetch('/api/v1/tasks/scheduled');
    state.adminData.scheduledTasks = Array.isArray(data?.tasks) ? data.tasks : [];
    state.adminData.scheduledRuns = Array.isArray(data?.recent_runs) ? data.recent_runs : [];
    const badge = document.getElementById('tab-badge-tasks');
    if (badge) {
      badge.textContent = String(state.adminData.scheduledTasks.length);
      badge.classList.toggle('hidden', state.adminData.scheduledTasks.length === 0);
    }
  } catch (err) {
    showToast(`加载定时任务失败: ${err.message}`, 'error');
  }
  renderSchedulerTab();
}

function renderSchedulerTab() {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const tasks = state.adminData.scheduledTasks || [];
  const runs = state.adminData.scheduledRuns || [];

  const taskRows = tasks.length
    ? tasks
        .map((t) => {
          const sched = t.cron_expr
            ? `cron: ${t.cron_expr}`
            : t.interval_seconds
              ? `每 ${t.interval_seconds}s`
              : '手动';
          const artBtn = t.last_artifact_id
            ? `<button type="button" class="btn btn-emerald btn-xs" data-action="inspect-artifact" data-aid="${escapeHtml(t.last_artifact_id)}">📦 ${escapeHtml(t.last_artifact_id)}</button>`
            : '<span class="muted-text">—</span>';
          return (
            `<tr>` +
              `<td><strong>${escapeHtml(t.name)}</strong><div class="mono-cell muted-text">${escapeHtml(t.task_id)}</div></td>` +
              `<td class="mono-cell">${escapeHtml(sched)}</td>` +
              `<td class="preview-cell">${escapeHtml(t.prompt || '')}</td>` +
              `<td class="mono-cell">${formatNumber(t.run_count ?? 0)} 次<div class="muted-text">${escapeHtml(t.last_status || '未运行')}</div></td>` +
              `<td>${artBtn}</td>` +
              `<td>` +
                `<div class="btn-row">` +
                  `<button type="button" class="btn btn-primary btn-xs" data-action="run-task-now" data-tid="${escapeHtml(t.task_id)}">▶ 立即执行</button>` +
                  `<button type="button" class="btn btn-danger-ghost btn-xs" data-action="delete-task" data-tid="${escapeHtml(t.task_id)}">删除</button>` +
                `</div>` +
              `</td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="6" class="muted-text">暂无已编排的定时自治任务</td></tr>`;

  const runRows = runs.length
    ? runs
        .map((r) => {
          const durMs = Math.max(0, Number(r.finished_at_ms || 0) - Number(r.started_at_ms || 0));
          const artBtn = r.artifact_id
            ? `<button type="button" class="btn btn-emerald btn-xs" data-action="inspect-artifact" data-aid="${escapeHtml(r.artifact_id)}">📦 查看产物</button>`
            : '—';
          return (
            `<tr>` +
              `<td class="mono-cell">${escapeHtml(r.run_id)}</td>` +
              `<td class="mono-cell">${escapeHtml(r.task_id)}</td>` +
              `<td><span class="badge ${r.status === 'completed' ? 'badge-emerald' : 'badge-rose'}">${escapeHtml(r.status)}</span></td>` +
              `<td class="mono-cell">${durMs} ms<div class="muted-text">${formatDateTime(r.finished_at_ms)}</div></td>` +
              `<td class="preview-cell">${escapeHtml(r.error || r.final_answer_preview || '')}</td>` +
              `<td>${artBtn}</td>` +
            `</tr>`
          );
        })
        .join('')
    : `<tr><td colspan="6" class="muted-text">暂无执行历史记录</td></tr>`;

  container.innerHTML =
    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">➕ 创建定时自治巡检任务</h3></div>` +
      `<form id="form-create-task" class="panel-body">` +
        `<div class="form-grid-3">` +
          `<div class="form-group"><label for="task-name">任务名称</label><input type="text" id="task-name" class="text-input" placeholder="如：每日高危故障SQL巡检" required /></div>` +
          `<div class="form-group"><label for="task-sched-mode">调度模式</label><select id="task-sched-mode" class="select-input"><option value="interval">固定间隔（秒）</option><option value="cron">5段式 Cron 表达式</option></select></div>` +
          `<div class="form-group"><label for="task-sched-val" id="task-sched-val-label">间隔秒数</label><input type="text" id="task-sched-val" class="text-input" value="300" placeholder="如 300 或 0 9 * * *" required /></div>` +
        `</div>` +
        `<div class="form-group"><label for="task-prompt">自治执行 Prompt</label><textarea id="task-prompt" class="text-input" rows="2" placeholder="例如：用 SQL 统计各区域故障数和总停机时长并汇总风险报告" required></textarea></div>` +
        `<button type="submit" class="btn btn-primary btn-sm">注册定时任务</button>` +
      `</form>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">⏱️ 定时自治任务列表 (${tasks.length})</h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>任务名称</th><th>调度策略</th><th>Prompt</th><th>运行统计</th><th>最新产物</th><th>操作</th></tr></thead>` +
          `<tbody>${taskRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">📜 最近执行日志 (${runs.length})</h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>Run ID</th><th>Task ID</th><th>状态</th><th>耗时 / 时间</th><th>输出摘要 / 错误</th><th>产物</th></tr></thead>` +
          `<tbody>${runRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>`;

  const modeSel = document.getElementById('task-sched-mode');
  const valLabel = document.getElementById('task-sched-val-label');
  const valInput = document.getElementById('task-sched-val');
  if (modeSel && valLabel && valInput) {
    modeSel.addEventListener('change', () => {
      if (modeSel.value === 'cron') {
        valLabel.textContent = 'Cron 表达式 (分 时 日 月 周)';
        valInput.value = '0 9 * * *';
      } else {
        valLabel.textContent = '间隔秒数';
        valInput.value = '300';
      }
    });
  }

  document.getElementById('form-create-task')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = document.getElementById('task-name')?.value.trim();
    const prompt = document.getElementById('task-prompt')?.value.trim();
    const schedMode = document.getElementById('task-sched-mode')?.value || 'interval';
    const schedVal = document.getElementById('task-sched-val')?.value.trim();
    if (!name || !prompt || !schedVal) return;

    const body = { name, prompt };
    if (schedMode === 'cron') {
      body.cron_expr = schedVal;
    } else {
      const secs = Number(schedVal);
      if (!Number.isFinite(secs) || secs <= 0) {
        showToast('请输入大于 0 的有效间隔秒数', 'warning');
        return;
      }
      body.interval_seconds = secs;
    }

    try {
      await apiFetch('/api/v1/tasks/scheduled', { method: 'POST', body });
      showToast(`定时任务「${name}」已创建`, 'success');
      await loadSchedulerTab();
    } catch (err) {
      showToast(`创建任务失败: ${err.message}`, 'error');
    }
  });
}

/* ============================================================================
 * Modal Helpers & Event Wiring
 * ============================================================================ */

function openModal(id) {
  document.getElementById(id)?.classList.remove('hidden');
}

function closeModal(id) {
  document.getElementById(id)?.classList.add('hidden');
}

function closeMobileSidebar() {
  document.getElementById('chat-sidebar')?.classList.remove('open-mobile');
}

function applyDrawerVisibility() {
  document.getElementById('event-drawer')?.classList.toggle('collapsed', !state.drawerOpen);
}

function wireGlobalEventHandlers() {
  // Mode switcher
  document.getElementById('nav-mode-chat')?.addEventListener('click', () => switchMode('chat'));
  document.getElementById('nav-mode-admin')?.addEventListener('click', () => switchMode('admin'));

  // Mobile sidebar toggle
  document.getElementById('btn-toggle-sidebar')?.addEventListener('click', () => {
    document.getElementById('chat-sidebar')?.classList.toggle('open-mobile');
  });

  // Auth modal open & forms
  document.getElementById('btn-open-auth')?.addEventListener('click', () => {
    renderAuthModalCurrent();
    openModal('modal-auth');
    loadDemoAccounts();
  });

  document.getElementById('form-password-login')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const u = document.getElementById('login-username')?.value.trim();
    const p = document.getElementById('login-password')?.value || '';
    if (!u || !p) return;
    try {
      await loginWithPassword(u, p);
      document.getElementById('login-password').value = '';
    } catch (err) {
      showToast(`登录失败: ${err.message}`, 'error');
    }
  });

  document.getElementById('form-token-login')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const token = document.getElementById('raw-token-input')?.value.trim() || '';
    setStoredToken(token);
    showToast(token ? '已保存凭证并刷新身份' : '已清除凭证', 'success');
    closeModal('modal-auth');
    await refreshAllAfterAuthChange();
  });

  document.getElementById('btn-logout-token')?.addEventListener('click', async () => {
    setStoredToken('');
    const rawEl = document.getElementById('raw-token-input');
    if (rawEl) rawEl.value = '';
    showToast('已清除本地凭证', 'info');
    await refreshAllAfterAuthChange();
  });

  // Close modals via [data-close-modal], backdrop click, or Escape
  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) backdrop.classList.add('hidden');
    });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      document.querySelectorAll('.modal-backdrop:not(.hidden)').forEach((m) => m.classList.add('hidden'));
      document.getElementById('branch-create-popover')?.classList.add('hidden');
    }
  });

  // Artifact Viewer modal buttons
  document.getElementById('btn-copy-artifact')?.addEventListener('click', () => {
    copyToClipboard(state.artifactViewer.content, '已复制产物内容');
  });
  document.getElementById('btn-load-more-artifact')?.addEventListener('click', () => {
    openArtifactViewer(state.artifactViewer.artifactId, true);
  });

  // Chat Sidebar controls
  document.getElementById('btn-new-chat')?.addEventListener('click', startNewSession);

  document.getElementById('project-filter')?.addEventListener('change', (e) => {
    state.selectedProjectId = e.target.value;
    loadSessions();
  });

  document.getElementById('btn-new-project')?.addEventListener('click', () => {
    document.getElementById('new-project-name').value = '';
    document.getElementById('new-project-desc').value = '';
    openModal('modal-project');
  });

  document.getElementById('form-create-project')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = document.getElementById('new-project-name')?.value.trim();
    const description = document.getElementById('new-project-desc')?.value.trim() || '';
    if (!name) return;
    try {
      const created = await apiFetch('/api/v1/projects', {
        method: 'POST',
        body: { name, description },
      });
      showToast(`项目「${created.name || name}」已创建`, 'success');
      closeModal('modal-project');
      await loadProjects();
      if (created.project_id) {
        state.selectedProjectId = created.project_id;
        renderProjectSelects();
        await loadSessions();
      }
    } catch (err) {
      showToast(`创建项目失败: ${err.message}`, 'error');
    }
  });

  document.getElementById('form-rename-session')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const sid = document.getElementById('rename-session-id')?.value;
    const title = document.getElementById('rename-session-title')?.value.trim();
    const project_id = document.getElementById('rename-session-project')?.value || undefined;
    if (!sid || !title) return;
    try {
      await apiFetch(`/api/v1/sessions/${encodeURIComponent(sid)}`, {
        method: 'PATCH',
        body: { title, project_id },
      });
      if (state.activeSessionId === sid) {
        state.activeSessionTitle = title;
        renderChatToolbar();
      }
      closeModal('modal-rename');
      showToast('会话属性已更新', 'success');
      await loadSessions();
    } catch (err) {
      showToast(`更新会话失败: ${err.message}`, 'error');
    }
  });

  document.getElementById('session-search')?.addEventListener('input', (e) => {
    state.sessionSearch = e.target.value;
    window.clearTimeout(sessionSearchTimer);
    sessionSearchTimer = window.setTimeout(() => loadSessions(), 240);
  });

  // Chat Toolbar controls
  document.getElementById('branch-select')?.addEventListener('change', (e) => {
    handleSwitchBranch(e.target.value);
  });

  const branchPopover = document.getElementById('branch-create-popover');
  const branchInput = document.getElementById('new-branch-name');
  document.getElementById('btn-toggle-branch-input')?.addEventListener('click', () => {
    branchPopover?.classList.toggle('hidden');
    if (branchPopover && !branchPopover.classList.contains('hidden')) {
      branchInput?.focus();
    }
  });
  document.getElementById('btn-create-branch-cancel')?.addEventListener('click', () => {
    branchPopover?.classList.add('hidden');
  });
  document.getElementById('btn-create-branch-confirm')?.addEventListener('click', async () => {
    const val = branchInput?.value || '';
    if (!val.trim()) return;
    branchPopover?.classList.add('hidden');
    branchInput.value = '';
    await handleCreateBranch(val);
  });
  branchInput?.addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const val = branchInput.value;
      if (!val.trim()) return;
      branchPopover?.classList.add('hidden');
      branchInput.value = '';
      await handleCreateBranch(val);
    }
  });

  document.getElementById('btn-fork-session')?.addEventListener('click', handleForkSession);
  document.getElementById('btn-reconnect-stream')?.addEventListener('click', reconnectCurrentStream);
  document.getElementById('btn-verify-audit')?.addEventListener('click', handleVerifyAudit);

  document.getElementById('btn-toggle-drawer')?.addEventListener('click', () => {
    state.drawerOpen = !state.drawerOpen;
    applyDrawerVisibility();
  });
  document.getElementById('btn-close-drawer')?.addEventListener('click', () => {
    state.drawerOpen = false;
    applyDrawerVisibility();
  });
  document.getElementById('btn-clear-events')?.addEventListener('click', () => {
    state.events = [];
    renderEventWaterfallNow();
  });

  // Composer controls
  const chatInput = document.getElementById('chat-input');
  const chatFileInput = document.getElementById('chat-file-input');

  document.getElementById('btn-attach-file')?.addEventListener('click', () => {
    chatFileInput?.click();
  });
  chatFileInput?.addEventListener('change', () => {
    const file = chatFileInput.files?.[0];
    chatFileInput.value = '';
    if (file) handleUploadSessionFile(file);
  });

  const submitComposer = () => {
    const val = chatInput?.value || '';
    if (!val.trim()) return;
    if (state.isRunning) {
      sendSteerDirective();
    } else {
      chatInput.value = '';
      chatInput.style.height = 'auto';
      sendChatMessage(val);
    }
  };

  document.getElementById('btn-send')?.addEventListener('click', submitComposer);
  document.getElementById('btn-steer')?.addEventListener('click', sendSteerDirective);
  document.getElementById('btn-followup')?.addEventListener('click', sendFollowupDirective);
  document.getElementById('btn-cancel')?.addEventListener('click', cancelActiveTurn);

  chatInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      submitComposer();
    }
  });
  chatInput?.addEventListener('input', () => {
    chatInput.style.height = 'auto';
    chatInput.style.height = `${Math.min(160, Math.max(44, chatInput.scrollHeight))}px`;
  });

  // Admin Console Tab Switcher & Refresh
  document.querySelectorAll('.admin-tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchAdminTab(btn.dataset.adminTab));
  });
  document.getElementById('btn-admin-refresh')?.addEventListener('click', loadCurrentAdminTab);

  // Delegated Click & Input Handlers across dynamic DOM
  document.addEventListener('click', async (e) => {
    const target = e.target.closest('[data-action]');
    if (!target) return;
    const action = target.dataset.action;

    switch (action) {
      case 'demo-login': {
        e.stopPropagation();
        const username = target.dataset.username;
        const password = target.dataset.password;
        if (!username) return;
        try {
          await loginWithPassword(username, password);
        } catch (err) {
          showToast(`一键登录失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'open-auth': {
        renderAuthModalCurrent();
        openModal('modal-auth');
        loadDemoAccounts();
        break;
      }

      case 'select-session': {
        await selectSession(target.dataset.sid);
        break;
      }

      case 'rename-session': {
        e.stopPropagation();
        openRenameSessionModal(target.dataset.sid);
        break;
      }

      case 'delete-session': {
        e.stopPropagation();
        await deleteSessionById(target.dataset.sid);
        break;
      }

      case 'run-preset': {
        const idx = Number(target.dataset.presetIdx);
        const preset = PRESET_SCENARIOS[idx];
        if (preset) sendChatMessage(preset.prompt);
        break;
      }

      case 'copy-code': {
        const codeEl = target.closest('.md-code-wrap')?.querySelector('code');
        if (codeEl) {
          const ok = await copyToClipboard(codeEl.textContent || '', '代码已复制');
          if (ok) {
            target.textContent = '已复制 ✓';
            window.setTimeout(() => {
              target.textContent = '复制';
            }, 1400);
          }
        }
        break;
      }

      case 'copy-msg': {
        const msg = state.messages.find((m) => m.id === target.dataset.msgId);
        if (msg?.content) {
          await copyToClipboard(msg.content, '已复制 Markdown 回答');
        }
        break;
      }

      case 'inspect-artifact': {
        await openArtifactViewer(target.dataset.aid, false);
        break;
      }

      case 'resolve-approval': {
        const aid = target.dataset.aid;
        const approved = target.dataset.approved === 'true';
        const noteInput = document.querySelector(`input[data-approval-note="${CSS.escape(aid)}"]`);
        await resolveApprovalAction(aid, approved, noteInput?.value || state.approvalNotes[aid] || '');
        break;
      }

      case 'toggle-question-opt': {
        const qid = target.dataset.qid;
        const optId = target.dataset.optId;
        const multi = target.dataset.multi === '1';
        if (!state.questionDrafts[qid]) {
          state.questionDrafts[qid] = { selected: [], freeText: '' };
        }
        const cur = state.questionDrafts[qid].selected;
        if (multi) {
          const idx = cur.indexOf(optId);
          if (idx >= 0) cur.splice(idx, 1);
          else cur.push(optId);
        } else {
          state.questionDrafts[qid].selected = cur[0] === optId ? [] : [optId];
        }
        renderChatMessagesNow();
        break;
      }

      case 'submit-question': {
        await submitQuestionAnswerAction(target.dataset.qid);
        break;
      }

      case 'delete-rag-doc': {
        const docId = target.dataset.docId;
        if (!docId || !window.confirm(`确定删除知识库文档「${docId}」吗？`)) return;
        try {
          await apiFetch(`/api/v1/rag/documents/${encodeURIComponent(docId)}`, { method: 'DELETE' });
          showToast('知识库文档已删除', 'success');
          await loadRagTab();
        } catch (err) {
          showToast(`删除文档失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'reload-skills': {
        try {
          await apiFetch('/api/v1/skills/reload', { method: 'POST' });
          showToast('Skills 已从磁盘热重载', 'success');
          await loadSkillsTab();
        } catch (err) {
          showToast(`热重载失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'delete-policy': {
        const ruleId = target.dataset.ruleId;
        if (!ruleId || !window.confirm(`确定移除 ACP 策略规则「${ruleId}」吗？`)) return;
        try {
          await apiFetch(`/api/v1/admin/policies/rules/${encodeURIComponent(ruleId)}`, { method: 'DELETE' });
          showToast(`策略「${ruleId}」已移除`, 'success');
          await loadGovernanceTab();
        } catch (err) {
          showToast(`删除策略失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'delete-topic': {
        const ruleId = target.dataset.ruleId;
        if (!ruleId || !window.confirm(`确定移除话题准入规则「${ruleId}」吗？`)) return;
        try {
          await apiFetch(`/api/v1/admin/topics/${encodeURIComponent(ruleId)}`, { method: 'DELETE' });
          showToast(`话题规则「${ruleId}」已移除`, 'success');
          await loadGovernanceTab();
        } catch (err) {
          showToast(`删除话题规则失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'delete-memory': {
        const mid = target.dataset.mid;
        if (!mid || !window.confirm('确定删除该条长期记忆吗？')) return;
        try {
          await apiFetch(`/api/v1/memories/${encodeURIComponent(mid)}`, { method: 'DELETE' });
          showToast('长期记忆已删除', 'success');
          await loadMemoriesTab();
        } catch (err) {
          showToast(`删除记忆失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'run-task-now': {
        const tid = target.dataset.tid;
        if (!tid) return;
        showToast('正在触发定时任务立即执行...', 'info');
        try {
          const run = await apiFetch(`/api/v1/tasks/scheduled/${encodeURIComponent(tid)}/run`, {
            method: 'POST',
          });
          showToast(`任务执行完成（状态: ${run.status || 'ok'}）`, 'success');
          await loadSchedulerTab();
        } catch (err) {
          showToast(`触发执行失败: ${err.message}`, 'error');
        }
        break;
      }

      case 'delete-task': {
        const tid = target.dataset.tid;
        if (!tid || !window.confirm(`确定删除定时任务「${tid}」吗？`)) return;
        try {
          await apiFetch(`/api/v1/tasks/scheduled/${encodeURIComponent(tid)}`, { method: 'DELETE' });
          showToast('定时任务已删除', 'success');
          await loadSchedulerTab();
        } catch (err) {
          showToast(`删除任务失败: ${err.message}`, 'error');
        }
        break;
      }

      default:
        break;
    }
  });

  // Track inline inputs without losing typed drafts during streaming re-renders
  document.addEventListener('input', (e) => {
    const t = e.target;
    if (t.dataset?.approvalNote) {
      state.approvalNotes[t.dataset.approvalNote] = t.value;
    } else if (t.dataset?.questionText) {
      const qid = t.dataset.questionText;
      if (!state.questionDrafts[qid]) {
        state.questionDrafts[qid] = { selected: [], freeText: '' };
      }
      state.questionDrafts[qid].freeText = t.value;
    }
  });

  // Delegated change handler for Skill lifecycle status dropdown
  document.addEventListener('change', async (e) => {
    const t = e.target;
    if (t.dataset?.action === 'change-skill-status') {
      const skillName = t.dataset.skill;
      const status = t.value;
      try {
        await apiFetch(`/api/v1/skills/${encodeURIComponent(skillName)}/status`, {
          method: 'PATCH',
          body: { status },
        });
        showToast(`Skill「${skillName}」状态已切换为 ${status}`, 'success');
        await loadSkillsTab();
      } catch (err) {
        showToast(`更新 Skill 状态失败: ${err.message}`, 'error');
        await loadSkillsTab();
      }
    }
  });
}

/* ============================================================================
 * Bootstrap
 * ============================================================================ */

async function bootstrap() {
  wireGlobalEventHandlers();
  applyDrawerVisibility();
  renderChatToolbar();
  renderChatMessagesNow();
  renderEventWaterfallNow();
  updateComposerState();

  await loadAuthMe();
  await Promise.allSettled([
    loadProjects(),
    loadSessions(),
    refreshPendingApprovalsBadge(),
  ]);
}

bootstrap();
