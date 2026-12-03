/* ============================================================================
 * PyHarness Enterprise v0.7.0 — Embedded Dual-Workbench SPA (Zero-Node / Zero-CDN)
 * ============================================================================ */

const TOKEN_STORAGE_KEY = 'pyharness_token';
const THEME_STORAGE_KEY = 'pyharness_theme';
const STYLE_STORAGE_KEY = 'pyharness_style';
const MAX_SEEN_EVENT_IDS = 2000;

const SKIN_CATALOG = [
  {
    id: 'obsidian',
    name: '黑曜磨砂',
    subtitle: 'Linear × Apple Liquid Glass',
    keywords: 'obsidian linear glass dark porcelain 黑曜 瓷白 磨砂 默认',
    dots: ['#f4f6fb', '#4f46e5', '#09090b'],
    themeColorLight: '#f4f6fb',
    themeColorDark: '#09090b',
  },
  {
    id: 'dopamine',
    name: '多巴胺磨砂',
    subtitle: '柔光糖果渐变 × 极简黑胶囊',
    keywords: 'dopamine pastel peach sky mint aurora 多巴胺 糖果 柔光 磨砂 彩',
    dots: ['#f9d6b8', '#b8dcff', '#18181b'],
    themeColorLight: '#f6efe8',
    themeColorDark: '#0d0b16',
  },
  {
    id: 'ink',
    name: '中国水墨',
    subtitle: '宣纸墨韵 × 朱砂印 / 夜墨松烟',
    keywords: 'ink chinese wash sumi xuan vermilion 水墨 宣纸 朱砂 国风 松烟',
    dots: ['#f4efe6', '#b83b2a', '#3f5e5a'],
    themeColorLight: '#f4efe6',
    themeColorDark: '#111314',
  },
  {
    id: 'editorial',
    name: '暖纸杂志',
    subtitle: 'Claude.ai × Swiss Warm Paper',
    keywords: 'editorial paper warm serif terracotta claude 暖纸 杂志 排版',
    dots: ['#faf8f5', '#c2593f', '#2d6a4f'],
    themeColorLight: '#faf8f5',
    themeColorDark: '#161513',
  },
  {
    id: 'control-room',
    name: '极客驾驶舱',
    subtitle: 'Dot-Grid × Cyber Telemetry',
    keywords: 'control-room cyber neon dotgrid telemetry 极客 驾驶舱 赛博 监控',
    dots: ['#050811', '#06b6d4', '#8b5cf6'],
    themeColorLight: '#eef2f7',
    themeColorDark: '#050811',
  },
];

const SVG_ICONS = {
  book: '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  chart: '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
  barChart: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  help: '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
  cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
  plug: '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
  puzzle: '<path d="M19.439 7.85c-.049.322.059.648.289.878l1.568 1.568c.47.47.706 1.087.706 1.704s-.235 1.233-.706 1.704l-1.611 1.611a.98.98 0 0 1-.837.276c-.47-.07-.802-.48-.968-.925a2.501 2.501 0 1 0-3.214 3.214c.446.166.855.497.925.968a.979.979 0 0 1-.276.837l-1.61 1.61a2.404 2.404 0 0 1-1.705.707 2.402 2.402 0 0 1-1.704-.706l-1.568-1.568a1.026 1.026 0 0 0-.877-.29c-.493.074-.84.504-1.02.968a2.5 2.5 0 1 1-3.237-3.237c.464-.18.894-.527.967-1.02a1.026 1.026 0 0 0-.289-.877l-1.568-1.568A2.402 2.402 0 0 1 1.998 12c0-.617.236-1.234.706-1.704L4.23 8.77c.24-.24.581-.353.917-.303.515.077.877.528 1.073 1.01a2.5 2.5 0 1 0 3.259-3.259c-.482-.196-.933-.558-1.01-1.073-.05-.336.062-.676.303-.917l1.525-1.525A2.402 2.402 0 0 1 12 1.998c.617 0 1.234.236 1.704.706l1.568 1.568c.23.23.556.338.877.29.493-.074.84-.504 1.02-.968a2.5 2.5 0 1 1 3.237 3.237c-.464.18-.894.527-.967 1.02Z"/>',
  zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
  inbox: '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  box: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>',
  edit: '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>',
  trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  branch: '<line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
  brain: '<path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96.44 2.5 2.5 0 0 1-2.96-3.08 3 3 0 0 1-.34-5.58 2.5 2.5 0 0 1 1.32-4.24 2.5 2.5 0 0 1 1.98-3A2.5 2.5 0 0 1 9.5 2Z"/><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96.44 2.5 2.5 0 0 0 2.96-3.08 3 3 0 0 0 .34-5.58 2.5 2.5 0 0 0-1.32-4.24 2.5 2.5 0 0 0-1.98-3A2.5 2.5 0 0 0 14.5 2Z"/>',
  scale: '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
  search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
  refresh: '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  play: '<polygon points="5 3 19 12 5 21 5 3"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  list: '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
  server: '<rect x="2" y="2" width="20" height="8" rx="2" ry="2"/><rect x="2" y="14" width="20" height="8" rx="2" ry="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/>',
  activity: '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  monitor: '<rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>',
  palette: '<circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>',
  message: '<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/>',
  arrowUpRight: '<line x1="7" y1="17" x2="17" y2="7"/><polyline points="7 7 17 7 17 17"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  dollar: '<line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
  filter: '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
  sparkles: '<path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/>',
};

function iconSvg(name, size = 15, extraClass = '') {
  const body = SVG_ICONS[name] || SVG_ICONS.sparkles;
  const cls = extraClass ? `ui-ico ${extraClass}` : 'ui-ico';
  return `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

const PRESET_SCENARIOS = [
  {
    iconName: 'book',
    slot: 1,
    badgeCls: 'badge-indigo',
    badge: 'Hybrid RAG',
    title: 'RAG 规程检索',
    desc: '混合检索 + 精排，带引用溯源核查安全规程与闭锁阈值',
    prompt: 'SF6 高压断路器闭锁压力阈值是多少 MPa？请给出巡检处置规程与引用依据。',
  },
  {
    iconName: 'barChart',
    slot: 2,
    badgeCls: 'badge-blue',
    badge: 'SQL Sandbox',
    title: 'SQL 并发统计',
    desc: '只读 SQL 沙箱并发查表结构与各区域停机时长聚合分析',
    prompt: '用 SQL 统计各区域故障数和总停机时长，并分析重点风险区域。',
  },
  {
    iconName: 'shield',
    slot: 3,
    badgeCls: 'badge-amber',
    badge: 'HITL + SoD',
    title: '高危人工审批',
    desc: '触发 MCP 高危告警挂起，支持行内审批与四眼原则 (SoD)',
    prompt: '立即向值班群发送 INC-2026-01 高危紧急告警（测试人工审批）',
  },
  {
    iconName: 'help',
    slot: 4,
    badgeCls: 'badge-cyan',
    badge: 'Clarification',
    title: '交互式追问澄清',
    desc: '触发 ask_user_question 结构化选项卡片，确认后继续执行',
    prompt: '请先澄清统计口径并帮我排查近期设备隐患情况',
  },
  {
    iconName: 'cpu',
    slot: 5,
    badgeCls: 'badge-violet',
    badge: 'Subagents',
    title: '子代理隔离委派',
    desc: '通过 ctx.subagents 委派最小权限 researcher 子代理并行调查',
    prompt: '委派 researcher 子代理排查当前高危运维隐患与安全规程',
  },
];

const ADMIN_TAB_META = {
  overview: {
    iconName: 'chart',
    title: '运行总览 & FinOps',
    subtitle: '平台基础设施拓扑、多模型路由健康度与部门级 Token / 成本核算',
  },
  rag: {
    iconName: 'book',
    title: '知识库管理',
    subtitle: '多格式文档上传解析（MD / TXT / CSV / JSON / DOCX / XLSX / PDF）与 Hybrid RAG 检索测试',
  },
  skills: {
    iconName: 'puzzle',
    title: 'Skill 生命周期',
    subtitle: 'Skill 就绪诊断（缺失工具告警）、调用统计、热重载与 draft / published / deprecated 状态切换',
  },
  mcp: {
    iconName: 'plug',
    title: 'MCP 与工具目录',
    subtitle: '已注册工具风险分级清单与 Streamable HTTP 外部 MCP 服务器动态挂载',
  },
  governance: {
    iconName: 'shield',
    title: '安全治理中心',
    subtitle: 'Supervisor 人工审批队列（四眼原则 SoD）、动态 ACP 策略、话题准入与零信任凭证中继',
  },
  memories: {
    iconName: 'brain',
    title: '长期记忆管理',
    subtitle: '按项目与全局作用域检索、新增或清理跨会话持久记忆',
  },
  scheduler: {
    iconName: 'clock',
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
  themePref: 'system',
  resolvedTheme: 'light',
  style: 'obsidian',
  orbState: 'idle',

  cmdkOpen: false,
  cmdkQuery: '',
  cmdkSelectedIdx: 0,
  cmdkItems: [],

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
  seenEventIds: new Set(),
  lastSeq: 0,
  isRunning: false,
  streamAbort: null,
  drawerOpen: window.innerWidth >= 1180,
  lastTurnUsage: null,
  auditVerification: null,

  uiManifest: null,
  pluginTabs: [],
  pluginTabData: {},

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
let sessionLoadSeq = 0;
let adminLoadSeq = 0;
let waterfallEventCounter = 0;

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
    return `\u0000ICODE${idx}\u0000`;
  });

  // Safe HTTP(S) links only — blocks javascript: / data: / vbscript:
  // Tokenize generated <a> tags BEFORE emphasis regexes so URLs with __init__.py, *, or ~~ stay intact.
  const linkTokens = [];
  text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, url) => {
    const idx = linkTokens.length;
    linkTokens.push(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
    return `\u0000ILINK${idx}\u0000`;
  });

  // Bold + Italic, Bold, Italic, Strikethrough
  text = text.replace(/\*\*\*([^*\n]+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  text = text.replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/__([^_\n]+?)__/g, '<strong>$1</strong>');
  text = text.replace(/(^|[^\w*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');
  text = text.replace(/~~([^~\n]+?)~~/g, '<del>$1</del>');

  text = text.replace(/\u0000ILINK(\d+)\u0000/g, (_m, idx) => linkTokens[Number(idx)] || '');
  return text.replace(/\u0000ICODE(\d+)\u0000/g, (_m, idx) => inlineCodeTokens[Number(idx)] || '');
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

function formatCharCount(chars) {
  const n = Number(chars);
  if (!Number.isFinite(n) || n <= 0) return '';
  if (n < 1000) return `${n} 字符`;
  if (n < 1000000) return `${(n / 1000).toFixed(1)}K 字符`;
  return `${(n / 1000000).toFixed(2)}M 字符`;
}

function syncVersionBadge(version) {
  if (!version) return;
  const verEl = document.getElementById('header-version-badge');
  if (!verEl) return;
  const text = String(version).trim();
  if (!text) return;
  verEl.textContent = text.startsWith('v') ? text : `v${text}`;
}

function rememberEventId(eventId) {
  if (!eventId) return;
  const key = String(eventId);
  state.seenEventIds.add(key);
  while (state.seenEventIds.size > MAX_SEEN_EVENT_IDS) {
    const oldest = state.seenEventIds.values().next().value;
    if (oldest === undefined) break;
    state.seenEventIds.delete(oldest);
  }
}

function prettyJson(obj) {
  try {
    return JSON.stringify(obj ?? {}, null, 2);
  } catch {
    return String(obj ?? '');
  }
}

/* ============================================================================
 * Lightweight Frontend Plugin CardRendererRegistry
 * ============================================================================ */

function defaultPluginEventCardRenderer(evt, context = {}) {
  const pluginName = String(evt?.plugin || evt?.plugin_name || evt?.source || 'plugin');
  const eventName = String(evt?.event || evt?.event_name || evt?.kind || evt?.type || 'plugin_event');
  const status = String(evt?.status || evt?.severity || 'info').toLowerCase();
  const badgeCls =
    status === 'error' || status === 'failed' || status === 'critical'
      ? 'badge-rose'
      : status === 'warning' || status === 'warn'
        ? 'badge-amber'
        : status === 'ok' || status === 'success' || status === 'delivered'
          ? 'badge-emerald'
          : 'badge-cyan';
  const summaryText = String(evt?.message || evt?.summary || evt?.title || '');
  const payloadObj = evt?.data !== undefined ? evt.data : evt;
  const detailKey = `plugin:${context.msgId || 'msg'}:${context.idx ?? 0}`;

  return (
    `<div class="plugin-event-card">` +
      `<div class="plugin-event-header">` +
        `<div class="plugin-event-title">` +
          `${iconSvg('plug', 14)}` +
          `<span>${escapeHtml(pluginName)}</span>` +
          `<span class="badge ${badgeCls}">${escapeHtml(eventName)}</span>` +
        `</div>` +
        (evt?.timestamp ? `<span class="muted-text">${escapeHtml(evt.timestamp)}</span>` : '') +
      `</div>` +
      (summaryText ? `<div class="plugin-event-msg">${escapeHtml(summaryText)}</div>` : '') +
      `<details class="plugin-card-details" data-detail-key="${escapeHtml(detailKey)}">` +
        `<summary>查看插件事件载荷</summary>` +
        `<pre class="plugin-event-payload">${escapeHtml(prettyJson(payloadObj))}</pre>` +
      `</details>` +
    `</div>`
  );
}

export const CardRendererRegistry = (() => {
  const renderers = new Map();

  function register(key, rendererFn) {
    if (!key || typeof rendererFn !== 'function') return;
    renderers.set(String(key), rendererFn);
  }

  function unregister(key) {
    renderers.delete(String(key));
  }

  function has(key) {
    return renderers.has(String(key));
  }

  function render(evt, context = {}) {
    const pluginName = String(evt?.plugin || evt?.plugin_name || evt?.source || 'plugin');
    const eventName = String(evt?.event || evt?.event_name || evt?.kind || evt?.type || 'plugin_event');
    const fn =
      renderers.get(`${pluginName}:${eventName}`) ||
      renderers.get(pluginName) ||
      renderers.get(eventName) ||
      renderers.get('*') ||
      defaultPluginEventCardRenderer;
    try {
      return fn(evt, context);
    } catch {
      return defaultPluginEventCardRenderer(evt, context);
    }
  }

  return { register, unregister, has, render };
})();

if (typeof window !== 'undefined') {
  window.PyHarnessUI = {
    CardRendererRegistry,
    registerCardRenderer: CardRendererRegistry.register,
  };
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
 * Dual Theme (Light / Dark / System) + 5 Curated Skins + View Transitions
 * ============================================================================ */

function resolveThemePreference(pref) {
  const clean = pref === 'light' || pref === 'dark' || pref === 'system' ? pref : 'system';
  if (clean === 'system') {
    const prefersDark =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-color-scheme: dark)').matches;
    return prefersDark ? 'dark' : 'light';
  }
  return clean;
}

function getSkinById(styleId) {
  return SKIN_CATALOG.find((s) => s.id === styleId) || SKIN_CATALOG[0];
}

function syncThemeAndStyleControls() {
  const switcher = document.getElementById('theme-switcher');
  if (switcher) {
    switcher.querySelectorAll('[data-theme-choice]').forEach((btn) => {
      const isAct = btn.dataset.themeChoice === state.themePref;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
    });
  }

  const skin = getSkinById(state.style);
  const labelEl = document.getElementById('style-picker-label');
  if (labelEl) labelEl.textContent = skin.name;

  const dotsEl = document.getElementById('style-picker-dots');
  if (dotsEl) {
    dotsEl.innerHTML = skin.dots
      .map((hex) => `<span class="swatch-dot" style="background:${hex}"></span>`)
      .join('');
  }

  const popover = document.getElementById('style-picker-popover');
  if (popover) {
    popover.querySelectorAll('[data-style-choice]').forEach((opt) => {
      opt.classList.toggle('active', opt.dataset.styleChoice === skin.id);
    });
  }

  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    metaTheme.setAttribute(
      'content',
      state.resolvedTheme === 'dark' ? skin.themeColorDark : skin.themeColorLight
    );
  }
}

function commitThemeAndStyleDom(nextPref, nextStyle, persist = true) {
  const validPref = nextPref === 'light' || nextPref === 'dark' || nextPref === 'system' ? nextPref : 'system';
  const skin = getSkinById(nextStyle);
  const resolved = resolveThemePreference(validPref);

  state.themePref = validPref;
  state.resolvedTheme = resolved;
  state.style = skin.id;

  const root = document.documentElement;
  root.dataset.theme = resolved;
  root.dataset.themePref = validPref;
  root.dataset.style = skin.id;
  root.style.colorScheme = resolved;

  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, validPref);
      localStorage.setItem(STYLE_STORAGE_KEY, skin.id);
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }

  syncThemeAndStyleControls();
}

function applyThemeAndStyle(options = {}) {
  const nextPref = options.themePref !== undefined ? options.themePref : state.themePref;
  const nextStyle = options.style !== undefined ? options.style : state.style;
  const persist = options.persist !== false;
  const sourceEvent = options.event || null;

  // Commit desired reactive state synchronously BEFORE async ViewTransition callback
  // so rapid consecutive clicks (e.g. theme + skin) never read stale state.
  const validPref = nextPref === 'light' || nextPref === 'dark' || nextPref === 'system' ? nextPref : 'system';
  const skin = getSkinById(nextStyle);
  state.themePref = validPref;
  state.resolvedTheme = resolveThemePreference(validPref);
  state.style = skin.id;

  const reducedMotion =
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const canReveal =
    !reducedMotion &&
    sourceEvent &&
    sourceEvent.isTrusted === true &&
    document.visibilityState === 'visible' &&
    typeof document.startViewTransition === 'function';

  if (!canReveal) {
    commitThemeAndStyleDom(state.themePref, state.style, persist);
    return;
  }

  const x = typeof sourceEvent.clientX === 'number' && sourceEvent.clientX > 0
    ? sourceEvent.clientX
    : window.innerWidth / 2;
  const y = typeof sourceEvent.clientY === 'number' && sourceEvent.clientY > 0
    ? sourceEvent.clientY
    : 28;
  const maxRadius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y)
  );

  let committed = false;
  const commitOnce = () => {
    if (committed) return;
    committed = true;
    commitThemeAndStyleDom(state.themePref, state.style, persist);
  };
  const fallbackTimer = window.setTimeout(commitOnce, 120);

  try {
    const transition = document.startViewTransition(() => {
      window.clearTimeout(fallbackTimer);
      commitOnce();
    });
    transition.ready.then(() => {
      document.documentElement.animate(
        {
          clipPath: [
            `circle(0px at ${x}px ${y}px)`,
            `circle(${maxRadius}px at ${x}px ${y}px)`,
          ],
        },
        {
          duration: 460,
          easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
          pseudoElement: '::view-transition-new(root)',
        }
      );
    }).catch(() => {});
  } catch {
    window.clearTimeout(fallbackTimer);
    commitOnce();
  }
}

function initThemeAndStyleEngine() {
  const root = document.documentElement;
  const initialPref = root.dataset.themePref || 'system';
  const initialStyle = root.dataset.style || 'obsidian';
  commitThemeAndStyleDom(initialPref, initialStyle, false);

  if (typeof window !== 'undefined' && window.matchMedia) {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onSchemeChange = () => {
      if (state.themePref === 'system') {
        commitThemeAndStyleDom('system', state.style, false);
      }
    };
    if (typeof media.addEventListener === 'function') {
      media.addEventListener('change', onSchemeChange);
    } else if (typeof media.addListener === 'function') {
      media.addListener(onSchemeChange);
    }
  }
}

/* ============================================================================
 * Liquid Breathing Agent Status Orb Controller
 * ============================================================================ */

const ORB_STATE_LABELS = {
  idle: '智能体实时状态：就绪待命',
  thinking: '智能体实时状态：深度推理中',
  tool: '智能体实时状态：沙箱 / 工具调用中',
  approval: '智能体实时状态：等待人工审批 (HITL)',
  verified: '智能体实时状态：SHA-256 审计链已验签',
};

function deriveAgentOrbState() {
  const lastMsg = state.messages[state.messages.length - 1];
  if (lastMsg && lastMsg.role === 'assistant') {
    const hasPendingApproval = (lastMsg.approvals || []).some((a) => !a.resolved);
    if (hasPendingApproval) return 'approval';
    if (state.isRunning) {
      const hasRunningTool = (lastMsg.toolCalls || []).some((tc) => tc.status === 'running');
      if (hasRunningTool) return 'tool';
      return 'thinking';
    }
  }
  if (state.isRunning) return 'thinking';
  if (state.pendingApprovalsCount > 0) return 'approval';
  if (state.auditVerification && state.auditVerification.valid) return 'verified';
  return 'idle';
}

function syncAgentOrbState(explicitState = null) {
  const next = explicitState && ORB_STATE_LABELS[explicitState]
    ? explicitState
    : deriveAgentOrbState();
  state.orbState = next;
  const label = ORB_STATE_LABELS[next] || ORB_STATE_LABELS.idle;
  document.querySelectorAll('.agent-orb').forEach((el) => {
    el.dataset.orbState = next;
    el.setAttribute('title', label);
  });
}

/* ============================================================================
 * Global Command Palette (⌘K / Ctrl+K)
 * ============================================================================ */

function buildCmdkCatalog() {
  const items = [];

  // 1. Quick Actions
  items.push(
    {
      group: '快捷操作',
      icon: 'plus',
      title: '新建对话',
      sub: '清空当前上下文并开启新的 Agent 会话',
      keywords: 'new chat session 新建 对话 会话',
      run: () => {
        switchMode('chat');
        startNewSession();
      },
    },
    {
      group: '快捷操作',
      icon: state.mode === 'chat' ? 'shield' : 'message',
      title: state.mode === 'chat' ? '切换到企业管理台' : '切换到对话工作台',
      sub: state.mode === 'chat' ? '进入治理、FinOps、RAG 与插件管理' : '返回流式对话与工具调用工作台',
      keywords: 'switch mode admin chat 工作台 管理台 切换',
      run: () => switchMode(state.mode === 'chat' ? 'admin' : 'chat'),
    },
    {
      group: '快捷操作',
      icon: 'sun',
      title: '切换浅色模式 (Light)',
      sub: state.themePref === 'light' ? '当前已启用' : '切换到高对比度明亮表面',
      keywords: 'theme light day 浅色 亮色 主题 白天',
      run: () => applyThemeAndStyle({ themePref: 'light' }),
    },
    {
      group: '快捷操作',
      icon: 'moon',
      title: '切换深色模式 (Dark)',
      sub: state.themePref === 'dark' ? '当前已启用' : '切换到护眼深色沉浸界面',
      keywords: 'theme dark night 深色 暗色 夜间 主题',
      run: () => applyThemeAndStyle({ themePref: 'dark' }),
    },
    {
      group: '快捷操作',
      icon: 'monitor',
      title: '跟随系统主题 (System)',
      sub: `当前自动解析为 ${state.resolvedTheme === 'dark' ? '深色' : '浅色'}`,
      keywords: 'theme system auto 跟随系统 自动 主题',
      run: () => applyThemeAndStyle({ themePref: 'system' }),
    },
    {
      group: '快捷操作',
      icon: 'shield',
      title: 'SHA-256 审计链验签',
      sub: `验证当前会话 (${state.activeSessionId}) 的事件完整性`,
      keywords: 'audit verify sha256 审计 验签 哈希链',
      run: () => {
        switchMode('chat');
        handleVerifyAudit();
      },
    },
    {
      group: '快捷操作',
      icon: 'activity',
      title: state.drawerOpen ? '收起实时事件流抽屉' : '展开实时事件流抽屉',
      sub: `当前已捕获 ${state.events.length} 条 SSE 轨迹事件`,
      keywords: 'drawer events sse waterfall 事件 抽屉 瀑布',
      run: () => {
        switchMode('chat');
        state.drawerOpen = !state.drawerOpen;
        applyDrawerVisibility();
      },
    },
    {
      group: '快捷操作',
      icon: 'users',
      title: '打开登录 / 账号切换',
      sub: `当前身份：${state.auth?.principal?.user_id || 'anonymous'} (${state.auth?.principal?.tenant_id || 'default'})`,
      keywords: 'auth login account switch sod supervisor 登录 切换 账号 认证',
      run: () => {
        renderAuthModalCurrent();
        openModal('modal-auth');
        loadDemoAccounts();
      },
    }
  );

  // 2. All 5 StyleKit Skins
  for (const skin of SKIN_CATALOG) {
    items.push({
      group: '切换皮肤 (StyleKit)',
      icon: 'palette',
      dots: skin.dots,
      title: `切换皮肤：${skin.name}`,
      sub: `${skin.subtitle}${state.style === skin.id ? ' · 当前使用中' : ''}`,
      keywords: `skin style 皮肤 风格 ${skin.keywords}`,
      run: () => {
        applyThemeAndStyle({ style: skin.id });
        showToast(`已切换至「${skin.name}」皮肤`, 'success', 2200);
      },
    });
  }

  // 3. All 5 Preset AI Scenarios
  PRESET_SCENARIOS.forEach((p) => {
    items.push({
      group: '预设 AI 场景',
      icon: p.iconName,
      title: `${p.title} (${p.badge})`,
      sub: p.desc,
      keywords: `preset scenario 场景 演示 ${p.title} ${p.badge} ${p.desc}`,
      run: () => {
        switchMode('chat');
        if (state.isRunning) {
          showToast('当前会话正在执行中，请稍候或新建对话', 'warning');
          return;
        }
        sendChatMessage(p.prompt);
      },
    });
  });

  // 4. Built-in Admin Console Tabs + Dynamic Plugin Tabs
  for (const [key, meta] of Object.entries(ADMIN_TAB_META)) {
    items.push({
      group: '企业管理台分区',
      icon: meta.iconName || 'sliders',
      title: meta.title,
      sub: meta.subtitle,
      keywords: `admin tab 管理台 ${key} ${meta.title} ${meta.subtitle}`,
      run: () => {
        switchMode('admin');
        switchAdminTab(key);
      },
    });
  }
  for (const tab of state.pluginTabs || []) {
    items.push({
      group: '企业管理台分区',
      icon: 'puzzle',
      title: `插件：${tab.title}`,
      sub: tab.subtitle || tab.endpoint || tab.plugin,
      keywords: `plugin admin 插件 ${tab.title} ${tab.plugin} ${tab.id}`,
      run: () => {
        switchMode('admin');
        switchAdminTab(tab.tabKey);
      },
    });
  }

  // 5. Recent Historical Sessions
  for (const s of (state.sessions || []).slice(0, 8)) {
    const title = s.title || s.session_id;
    items.push({
      group: '近期历史会话',
      icon: 'message',
      title,
      sub: `${s.session_id} · 分支 ${s.active_branch || 'main'} · ${Number(s.event_count ?? 0)} 事件`,
      keywords: `session history 会话 历史 ${title} ${s.session_id} ${s.active_branch || ''}`,
      run: () => {
        switchMode('chat');
        selectSession(s.session_id);
      },
    });
  }

  return items;
}

function filterCmdkItems(query) {
  const all = buildCmdkCatalog();
  const q = String(query || '').trim().toLowerCase();
  if (!q) return all;
  const tokens = q.split(/\s+/).filter(Boolean);
  return all.filter((item) => {
    const hay = `${item.group} ${item.title} ${item.sub || ''} ${item.keywords || ''}`.toLowerCase();
    return tokens.every((tok) => hay.includes(tok));
  });
}

function renderCmdkResults() {
  const listEl = document.getElementById('cmdk-results');
  const countEl = document.getElementById('cmdk-count');
  if (!listEl) return;

  const filtered = filterCmdkItems(state.cmdkQuery);
  state.cmdkItems = filtered;
  if (state.cmdkSelectedIdx >= filtered.length) {
    state.cmdkSelectedIdx = Math.max(0, filtered.length - 1);
  }
  if (countEl) countEl.textContent = `${filtered.length} 项`;

  if (filtered.length === 0) {
    listEl.innerHTML = '<div class="empty-mini">未匹配到相关命令、皮肤或会话。</div>';
    return;
  }

  let html = '';
  let lastGroup = '';
  filtered.forEach((item, idx) => {
    if (item.group !== lastGroup) {
      html += `<div class="cmdk-group-label">${escapeHtml(item.group)}</div>`;
      lastGroup = item.group;
    }
    const selCls = idx === state.cmdkSelectedIdx ? 'selected' : '';
    const dotsHtml = Array.isArray(item.dots)
      ? `<span class="swatch-dots">${item.dots.map((hex) => `<span class="swatch-dot" style="background:${hex}"></span>`).join('')}</span>`
      : '';
    html +=
      `<button type="button" class="cmdk-item ${selCls}" role="option" aria-selected="${idx === state.cmdkSelectedIdx ? 'true' : 'false'}" data-cmdk-idx="${idx}">` +
        `<span class="cmdk-item-left">` +
          `<span class="cmdk-item-ico">${iconSvg(item.icon, 14)}</span>` +
          `<span class="cmdk-item-text">` +
            `<span class="cmdk-item-title">${escapeHtml(item.title)}</span>` +
            (item.sub ? `<span class="cmdk-item-sub">${escapeHtml(item.sub)}</span>` : '') +
          `</span>` +
        `</span>` +
        dotsHtml +
      `</button>`;
  });

  listEl.innerHTML = html;
  const activeEl = listEl.querySelector('.cmdk-item.selected');
  if (activeEl && typeof activeEl.scrollIntoView === 'function') {
    activeEl.scrollIntoView({ block: 'nearest' });
  }
}

function openCmdk() {
  state.cmdkOpen = true;
  state.cmdkQuery = '';
  state.cmdkSelectedIdx = 0;
  closeStylePickerPopover();
  const modal = document.getElementById('modal-cmdk');
  const input = document.getElementById('cmdk-input');
  if (modal) modal.classList.remove('hidden');
  if (input) {
    input.value = '';
    window.setTimeout(() => input.focus(), 10);
  }
  renderCmdkResults();
}

function closeCmdk() {
  state.cmdkOpen = false;
  document.getElementById('modal-cmdk')?.classList.add('hidden');
}

function executeCmdkItem(idx) {
  const item = state.cmdkItems[idx];
  if (!item) return;
  closeCmdk();
  try {
    item.run();
  } catch (err) {
    showToast(`执行失败: ${err.message}`, 'error');
  }
}

function closeStylePickerPopover() {
  const pop = document.getElementById('style-picker-popover');
  const btn = document.getElementById('btn-style-picker');
  if (pop) pop.classList.add('hidden');
  if (btn) btn.setAttribute('aria-expanded', 'false');
}

/* ============================================================================
 * Auth & Identity Control
 * ============================================================================ */

function createDefaultAuthState() {
  return {
    auth_mode: state.auth?.auth_mode || 'dev',
    enforce_four_eyes: Boolean(state.auth?.enforce_four_eyes),
    principal: {
      user_id: 'anonymous',
      tenant_id: 'default',
      department: 'default',
      roles: ['member'],
      is_admin: false,
      auth_method: 'dev_anonymous',
    },
  };
}

function clearUserSessionData() {
  state.auth = createDefaultAuthState();
  state.sessions = [];
  state.projects = [];
  state.selectedProjectId = '';
  state.messages = [];
  state.events = [];
  state.stagedFiles = [];
  state.seenEventIds.clear();
  state.pendingApprovalsCount = 0;
  state.adminData.overview = null;
  state.adminData.usage = null;
  state.adminData.approvals = [];
  ['header-approval-badge', 'tab-badge-approvals'].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.textContent = '0';
      el.classList.add('hidden');
    }
  });
  renderHeaderAuth();
  renderAuthModalCurrent();
  renderProjectSelects();
  startNewSession();
}

async function loadAuthMe() {
  try {
    const data = await apiFetch('/api/v1/auth/me');
    state.auth = data;
    renderHeaderAuth();
    renderAuthModalCurrent();
  } catch (err) {
    if (err.status === 401) {
      setStoredToken('');
      clearUserSessionData();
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
  clearUserSessionData();
  showToast(`已切换为 ${data.principal?.user_id || username}`, 'success');
  closeModal('modal-auth');
  await refreshAllAfterAuthChange();
}

async function handleLogout() {
  try {
    await apiFetch('/api/v1/auth/logout', { method: 'POST' });
  } catch {
    // Best-effort server logout
  }
  setStoredToken('');
  const rawEl = document.getElementById('raw-token-input');
  if (rawEl) {
    rawEl.value = '';
    rawEl.type = 'password';
  }
  const visBtn = document.getElementById('btn-toggle-token-vis');
  if (visBtn) visBtn.textContent = '显示';
  clearUserSessionData();
  showToast('已退出登录并清除本地凭证', 'info');
  await refreshAllAfterAuthChange();
}

async function refreshAllAfterAuthChange() {
  await loadAuthMe();
  await Promise.allSettled([
    loadUiManifest(),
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
    rawTokenEl.type = 'password';
    rawTokenEl.value = getStoredToken();
  }
  const visBtn = document.getElementById('btn-toggle-token-vis');
  if (visBtn) {
    visBtn.textContent = '显示';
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
            `data-action="demo-login" data-username="${escapeHtml(acc.username)}">` +
            (isCurrent ? `${iconSvg('check', 13)}<span>当前已登录（重新签发）</span>` : `${iconSvg('zap', 13)}<span>一键切换登录</span>`) +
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
    syncAgentOrbState();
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
              `<span class="heading-with-ico">${iconSvg('branch', 11)}<span>${escapeHtml(branch)}</span></span>` +
              `<span class="tabular-nums">· ${evCount} 事件</span>` +
              (timeLabel ? `<span>· ${escapeHtml(timeLabel)}</span>` : '') +
            `</div>` +
          `</div>` +
          `<div class="session-item-actions">` +
            `<button type="button" class="session-action-btn" data-action="rename-session" data-sid="${escapeHtml(s.session_id)}" title="重命名 / 调整项目" aria-label="重命名">${iconSvg('edit', 13)}</button>` +
            `<button type="button" class="session-action-btn delete" data-action="delete-session" data-sid="${escapeHtml(s.session_id)}" title="删除会话" aria-label="删除">${iconSvg('trash', 13)}</button>` +
          `</div>` +
        `</div>`
      );
    })
    .join('');
}

function startNewSession() {
  sessionLoadSeq += 1;
  if (state.streamAbort) {
    const prev = state.streamAbort;
    state.streamAbort = null;
    prev.abort();
  }
  state.activeSessionId = generateSessionId();
  state.activeSessionTitle = '新对话';
  state.activeBranch = 'main';
  state.branches = [{ branch_name: 'main', event_count: 0, is_active: true }];
  state.stagedFiles = [];
  state.messages = [];
  state.events = [];
  state.seenEventIds.clear();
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
  const myLoadSeq = ++sessionLoadSeq;
  if (state.streamAbort) {
    const prev = state.streamAbort;
    state.streamAbort = null;
    prev.abort();
  }
  state.isRunning = false;

  state.activeSessionId = sid;
  const meta = state.sessions.find((s) => s.session_id === sid);
  state.activeSessionTitle = meta?.title || sid;
  state.auditVerification = null;
  state.lastTurnUsage = null;
  state.events = [];
  state.seenEventIds.clear();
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

  if (myLoadSeq !== sessionLoadSeq || state.activeSessionId !== sid) {
    return;
  }

  if (msgRes.status === 'fulfilled' && msgRes.value) {
    state.messages = buildUiMessagesFromHistory(msgRes.value.messages || []);
    if (msgRes.value.active_branch) {
      state.activeBranch = msgRes.value.active_branch;
    }
    if (msgRes.value.last_seq !== undefined && msgRes.value.last_seq !== null) {
      const parsedLastSeq = Number(msgRes.value.last_seq);
      if (Number.isFinite(parsedLastSeq) && parsedLastSeq >= 0) {
        state.lastSeq = parsedLastSeq;
      }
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
      const sizeText =
        typeof f === 'object' && f !== null && f.char_count !== undefined && f.char_count !== null
          ? formatCharCount(f.char_count)
          : formatBytes(f?.size_bytes ?? f?.size);
      return (
        `<span class="file-chip">` +
          `<span class="heading-with-ico">${iconSvg('file', 13)}<span>${escapeHtml(name)}</span></span>` +
          (sizeText ? `<span class="muted-text">${escapeHtml(sizeText)}</span>` : '') +
        `</span>`
      );
    })
    .join('');
}

async function refreshSessionTree() {
  const targetSid = state.activeSessionId;
  try {
    const tree = await apiFetch(`/api/v1/sessions/${encodeURIComponent(targetSid)}/tree`);
    if (state.activeSessionId !== targetSid) return;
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
  const targetSid = state.activeSessionId;
  try {
    const data = await apiFetch(`/api/v1/sessions/${encodeURIComponent(targetSid)}/files`);
    if (state.activeSessionId !== targetSid) return;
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
      const forkLastSeq = Number(res.last_seq ?? 0);
      if (state.lastSeq === 0 && Number.isFinite(forkLastSeq) && forkLastSeq > 0) {
        state.lastSeq = forkLastSeq;
        renderEventWaterfallNow();
      }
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
    syncAgentOrbState();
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
    if (res?.rag_warning) {
      showToast(
        `文件「${file.name}」已挂载至会话沙箱工作区，但 RAG 入库告警: ${res.rag_warning}`,
        'warning',
        5500
      );
    } else if (res?.rag_stats) {
      const chunks = res.rag_stats.children_indexed ?? res.rag_stats.chunks_indexed;
      const chunkNote = chunks != null ? `，切分 ${chunks} 块` : '';
      showToast(`文件「${file.name}」已挂载至会话沙箱工作区（并已同步入库 RAG 知识库${chunkNote}）`, 'success');
    } else {
      showToast(`文件「${file.name}」已挂载至会话沙箱工作区`, 'success');
    }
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
    pluginEvents: [],
    notices: [],
    usage: null,
    ...overrides,
  };
}

function getOrCreateActiveAssistantMessage(allowFinished = false) {
  const last = state.messages[state.messages.length - 1];
  if (last && last.role === 'assistant' && (last.streaming || allowFinished)) {
    return last;
  }
  const created = createAssistantMessageObj({ streaming: true });
  state.messages.push(created);
  return created;
}

async function consumeSSEStream(response, onFrame) {
  if (!response.body) return;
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

  try {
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
      for (const part of buffer.split(/\r?\n\r?\n/)) {
        if (part.trim()) dispatchBlock(part);
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // Ignore if reader lock is already released
    }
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
    uid: `evt_${++waterfallEventCounter}`,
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

function handleSSEFrame(frame, options = {}) {
  const { isReplay = false } = options;
  const data = frame.data && typeof frame.data === 'object' ? frame.data : {};
  const evtType = data.event_type || frame.event || 'message';
  const payload = data.payload && typeof data.payload === 'object' ? data.payload : data;
  const rawSeq = data.seq ?? frame.id;
  const seqNum = rawSeq !== undefined && rawSeq !== null && rawSeq !== '' ? Number(rawSeq) : NaN;
  const eventId = data.event_id ? String(data.event_id) : '';

  if (eventId && state.seenEventIds.has(eventId)) {
    return;
  }
  if (isReplay && Number.isFinite(seqNum) && seqNum > 0 && seqNum <= state.lastSeq) {
    return;
  }
  if (eventId) {
    rememberEventId(eventId);
  }
  if (Number.isFinite(seqNum) && seqNum > state.lastSeq) {
    state.lastSeq = seqNum;
  }

  pushWaterfallEvent(evtType, Number.isFinite(seqNum) ? seqNum : state.lastSeq, payload);

  if (evtType === 'turn_start') {
    const last = state.messages[state.messages.length - 1];
    if (
      isReplay &&
      payload.user_input &&
      (!last || (last.role !== 'user' && !(last.role === 'assistant' && last.streaming && !last.content)))
    ) {
      state.messages.push({
        id: `usr_replay_${Date.now()}_${Math.random().toString(36).slice(2, 5)}`,
        role: 'user',
        content: String(payload.user_input),
      });
    }
    const tail = state.messages[state.messages.length - 1];
    if (!tail || tail.role !== 'assistant' || !tail.streaming || tail.content) {
      if (tail && tail.role === 'assistant') {
        tail.streaming = false;
      }
      state.messages.push(createAssistantMessageObj({ streaming: true }));
    }
    scheduleChatRender();
    return;
  }

  const allowFinished = [
    'turn_complete',
    'turn_cancelled',
    'approval_resolved',
    'question_answered',
    'plugin_event',
    'error',
  ].includes(evtType);
  const msg = getOrCreateActiveAssistantMessage(allowFinished);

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
        text: `已注入运行中纠偏指令：${payload.content || ''}`,
      });
      break;
    }

    case 'followup_enqueued': {
      msg.notices.push({
        kind: 'steer',
        text: `自动接续执行追加任务：${payload.content || ''}`,
      });
      break;
    }

    case 'policy_evaluated': {
      msg.policyAlerts.push({
        tool_name: payload.tool_name || '',
        decision: payload.action || payload.decision || payload.would_action || 'allow',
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
        text: `执行已取消 (${payload.reason || 'cancelled'})`,
      });
      break;
    }

    case 'plugin_event': {
      if (!Array.isArray(msg.pluginEvents)) msg.pluginEvents = [];
      msg.pluginEvents.push({
        plugin: payload.plugin || payload.plugin_name || payload.source || 'plugin',
        event: payload.event || payload.event_name || payload.kind || payload.type || 'plugin_event',
        title: payload.title || '',
        message: payload.message || payload.summary || '',
        status: payload.status || payload.severity || 'info',
        data: payload.data !== undefined ? payload.data : payload,
        timestamp: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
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

  syncAgentOrbState();
  scheduleChatRender();
}

async function sendChatMessage(rawText) {
  const text = (rawText || '').trim();
  if (!text || state.isRunning) return;

  const targetSid = state.activeSessionId;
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

  const myController = new AbortController();
  state.isRunning = true;
  state.streamAbort = myController;
  updateComposerState();
  renderChatMessagesNow(true);

  try {
    const res = await fetch('/api/v1/chat/stream', {
      method: 'POST',
      headers: buildAuthHeaders(true),
      signal: myController.signal,
      body: JSON.stringify({
        session_id: targetSid,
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
        setStoredToken('');
        clearUserSessionData();
        openModal('modal-auth');
        loadDemoAccounts();
      }
      showToast(`发送失败 (${res.status}): ${detail}`, 'error', 5000);
      return;
    }

    await consumeSSEStream(res, (frame) => handleSSEFrame(frame, { isReplay: false }));
  } catch (err) {
    if (err.name === 'AbortError') {
      assistantMsg.notices.push({ kind: 'policy', text: '连接已中止' });
    } else {
      assistantMsg.notices.push({ kind: 'security', text: `流式连接异常: ${err.message}` });
      showToast(`流式连接异常: ${err.message}`, 'error');
    }
  } finally {
    assistantMsg.streaming = false;
    if (state.streamAbort === myController) {
      state.isRunning = false;
      state.streamAbort = null;
      updateComposerState();
      renderChatMessagesNow();
      renderEventWaterfallNow();
      if (state.activeSessionId === targetSid) {
        await Promise.allSettled([
          loadSessions(),
          refreshSessionTree(),
          refreshSessionFiles(),
          refreshPendingApprovalsBadge(),
        ]);
      } else {
        await Promise.allSettled([loadSessions(), refreshPendingApprovalsBadge()]);
      }
    }
  }
}

async function reconnectCurrentStream() {
  if (state.isRunning) {
    showToast('当前已有活动流连接', 'info');
    return;
  }
  const myController = new AbortController();
  const targetSid = state.activeSessionId;
  state.isRunning = true;
  state.streamAbort = myController;
  updateComposerState();
  showToast(`正在从 seq #${state.lastSeq} 断线重连...`, 'info');

  try {
    const url = `/api/v1/sessions/${encodeURIComponent(targetSid)}/stream?after_seq=${state.lastSeq}`;
    const res = await fetch(url, {
      method: 'GET',
      headers: buildAuthHeaders(false),
      signal: myController.signal,
    });
    if (!res.ok) {
      const detail = await extractErrorDetail(res);
      if (res.status === 401) {
        setStoredToken('');
        clearUserSessionData();
        openModal('modal-auth');
        loadDemoAccounts();
      }
      showToast(`断线重连失败 (${res.status}): ${detail}`, 'error');
      return;
    }
    await consumeSSEStream(res, (frame) => handleSSEFrame(frame, { isReplay: true }));
    showToast('事件流重放 / 重连完成', 'success');
  } catch (err) {
    if (err.name !== 'AbortError') {
      showToast(`断线重连异常: ${err.message}`, 'error');
    }
  } finally {
    if (state.streamAbort === myController) {
      const last = state.messages[state.messages.length - 1];
      if (last && last.role === 'assistant') last.streaming = false;
      state.isRunning = false;
      state.streamAbort = null;
      updateComposerState();
      renderChatMessagesNow();
      renderEventWaterfallNow();
    }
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
    showToast('纠偏指令已高优先级注入当前轮次', 'success');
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
    showToast('追加任务已排入队尾，待当前轮次完成后自动执行', 'success');
  } catch (err) {
    showToast(`追加任务失败: ${err.message}`, 'error');
  }
}

async function cancelActiveTurn() {
  const activeAbort = state.streamAbort;
  let fallbackTimer = null;
  if (activeAbort) {
    fallbackTimer = window.setTimeout(() => {
      if (state.streamAbort === activeAbort && state.isRunning) {
        activeAbort.abort();
      }
    }, 1500);
  }
  try {
    await apiFetch(`/api/v1/sessions/${encodeURIComponent(state.activeSessionId)}/cancel`, {
      method: 'POST',
    });
    showToast('已发送取消指令', 'warning');
  } catch (err) {
    if (fallbackTimer !== null) window.clearTimeout(fallbackTimer);
    if (activeAbort && state.streamAbort === activeAbort) {
      activeAbort.abort();
    } else if (state.isRunning) {
      state.isRunning = false;
      state.streamAbort = null;
      updateComposerState();
    }
    showToast(`取消失败，已本地中止连接: ${err.message}`, 'error');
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
  const composerCard = document.getElementById('composer-card');

  const running = state.isRunning;
  btnSend?.classList.toggle('hidden', running);
  btnSteer?.classList.toggle('hidden', !running);
  btnFollowup?.classList.toggle('hidden', !running);
  btnCancel?.classList.toggle('hidden', !running);
  composerCard?.classList.toggle('is-streaming', running);

  if (statusEl) {
    statusEl.textContent = running
      ? '智能体执行中 · 按 Enter 立即纠偏 (Steer)，或点击追加排入队尾'
      : '就绪 · Enter 发送 · Shift+Enter 换行 · ⌘K 命令面板';
  }
  if (liveDot) {
    liveDot.className = `status-dot ${running ? 'dot-live' : 'dot-idle'}`;
  }
  syncAgentOrbState();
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
  const cards = PRESET_SCENARIOS.map((p, idx) => {
    const isFeatured = p.slot === 1;
    const previewHtml = isFeatured
      ? `<div class="preset-prompt-preview">` +
          `<span>${escapeHtml(p.prompt)}</span>` +
          `${iconSvg('arrowUpRight', 13)}` +
        `</div>`
      : '';
    return (
      `<button type="button" class="preset-card spotlight-card" data-bento-slot="${p.slot}" data-action="run-preset" data-preset-idx="${idx}">` +
        `<div class="preset-head">` +
          `<span class="preset-ico-box">${iconSvg(p.iconName, 16)}</span>` +
          `<span class="badge ${escapeHtml(p.badgeCls || 'badge-indigo')}">${escapeHtml(p.badge)}</span>` +
        `</div>` +
        `<div class="preset-title">${escapeHtml(p.title)}</div>` +
        `<div class="preset-desc">${escapeHtml(p.desc)}</div>` +
        previewHtml +
      `</button>`
    );
  }).join('');

  const orbState = escapeHtml(state.orbState || 'idle');
  const orbTitle = escapeHtml(ORB_STATE_LABELS[state.orbState] || ORB_STATE_LABELS.idle);

  return (
    `<div class="welcome-hero">` +
      `<div class="welcome-hero-top">` +
        `<div class="hero-orb-stage">` +
          `<span class="hero-orb-ring" aria-hidden="true"></span>` +
          `<span class="agent-orb hero-orb" data-orb-state="${orbState}" title="${orbTitle}">` +
            `<span class="orb-halo"></span>` +
            `<span class="orb-core"></span>` +
            `<span class="orb-specular"></span>` +
          `</span>` +
        `</div>` +
        `<div class="welcome-badge-row">` +
          `<span class="badge badge-indigo">${iconSvg('sparkles', 11)} Zero-Node Offline Ready</span>` +
          `<span class="badge badge-emerald">${iconSvg('shield', 11)} SHA-256 Audit Chain</span>` +
          `<span class="badge badge-amber">${iconSvg('lock', 11)} Four-Eyes SoD &amp; ACP</span>` +
          `<span class="badge badge-cyan">${iconSvg('layers', 11)} Hybrid RAG + Sandboxes</span>` +
        `</div>` +
        `<h2>欢迎使用 PyHarness 企业智能体工作台</h2>` +
        `<p>选择一个企业场景卡片立即启动智能体协同，或在下方输入指令、挂载多格式文档（MD / CSV / DOCX / XLSX / PDF）到会话沙箱与知识库。</p>` +
      `</div>` +
      `<div class="bento-preset-grid">${cards}</div>` +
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
    .map((s) => `<span class="badge badge-violet">${iconSvg('puzzle', 11)} ${escapeHtml(s)}</span>`)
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
      `<details class="trace-details" data-detail-key="think:${escapeHtml(msg.id)}" ${msg.streaming ? 'open' : ''}>` +
        `<summary>${iconSvg('brain', 14)}<span>推理与规划过程（${msg.thinkingSteps.length} 步）</span></summary>` +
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
        `${iconSvg('scale', 15)}` +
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
        `${iconSvg('alert', 15)}` +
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
            `${iconSvg('cpu', 12)} 子代理 ${escapeHtml(sa.profile)} (D${escapeHtml(sa.depth)}): ${escapeHtml(stats)}` +
          `</span>`
        );
      })
      .join('');
    parts.push(`<div class="chips-row">${subChips}</div>`);
  }

  // Tool Calls & Results
  if (msg.toolCalls && msg.toolCalls.length > 0) {
    const tcHtml = msg.toolCalls
      .map((tc, idx) => {
        const statusBadge =
          tc.status === 'running'
            ? '<span class="badge badge-blue">执行中</span>'
            : tc.is_error
              ? '<span class="badge badge-rose">异常</span>'
              : '<span class="badge badge-emerald">完成</span>';
        const dur = tc.duration_ms != null ? `<span class="muted-text tabular-nums">${Number(tc.duration_ms).toFixed(0)} ms</span>` : '';
        const bodyLines = [];
        if (tc.arguments !== null && tc.arguments !== undefined) {
          bodyLines.push(`// Arguments\n${prettyJson(tc.arguments)}`);
        }
        if (tc.output) {
          bodyLines.push(`// Output\n${tc.output}`);
        }
        const detailKey = `tool:${msg.id}:${tc.tool_call_id || idx}`;
        return (
          `<details class="tool-item" data-detail-key="${escapeHtml(detailKey)}">` +
            `<summary>` +
              `<div class="tool-item-left">` +
                `${iconSvg('wrench', 13)}` +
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
            `${iconSvg('box', 13)}` +
            `<span>${escapeHtml(a.artifact_id)}</span>` +
            `<span class="muted-text">${escapeHtml(a.tool_name)} · ${formatNumber(a.char_count)} 字符</span>` +
            `${iconSvg('arrowUpRight', 12)}` +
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
            `<div class="inline-gov-title">${iconSvg(ok ? 'check' : 'x', 15)}<span>${ok ? '已批准执行' : '已拒绝执行'} · <code>${escapeHtml(ap.tool_name)}</code></span></div>` +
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
            `<div class="inline-gov-title">${iconSvg('shield', 15)}<span>高危操作等待人工审批 · <code>${escapeHtml(ap.tool_name)}</code></span></div>` +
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
            `<button type="button" class="btn btn-emerald btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="true">${iconSvg('check', 13)}<span>批准执行</span></button>` +
            `<button type="button" class="btn btn-danger btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="false">${iconSvg('x', 13)}<span>拒绝</span></button>` +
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
          `<div class="question-title">${iconSvg('message', 15)}<span>已确认澄清：${escapeHtml(q.question)}</span></div>` +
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
          `<div class="question-title">${iconSvg('help', 15)}<span>智能体请求澄清：${escapeHtml(q.question)}</span></div>` +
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

  // Plugin Event Cards (CardRendererRegistry)
  if (msg.pluginEvents && msg.pluginEvents.length > 0) {
    msg.pluginEvents.forEach((pe, idx) => {
      parts.push(CardRendererRegistry.render(pe, { msgId: msg.id, idx }));
    });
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

  const prevScrollTop = container.scrollTop;
  const isNearBottom =
    forceScroll || container.scrollHeight - container.scrollTop - container.clientHeight <= 80;

  if (state.messages.length === 0) {
    container.innerHTML = renderWelcomeHeroHtml();
    return;
  }

  // Preserve open/closed state of <details> blocks across streaming re-renders
  const detailStates = new Map();
  container.querySelectorAll('details[data-detail-key]').forEach((el) => {
    detailStates.set(el.dataset.detailKey, el.open);
  });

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

  if (detailStates.size > 0) {
    container.querySelectorAll('details[data-detail-key]').forEach((el) => {
      const key = el.dataset.detailKey;
      if (detailStates.has(key)) {
        el.open = Boolean(detailStates.get(key));
      }
    });
  }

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
  } else {
    container.scrollTop = prevScrollTop;
  }
}

function eventAccentColor(eventType) {
  if (!eventType) return '#3b82f6';
  if (eventType.includes('approval')) return '#f59e0b';
  if (eventType.includes('question')) return '#06b6d4';
  if (eventType.includes('plugin')) return '#06b6d4';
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

  const prevScrollTop = listEl.scrollTop;
  const isNearBottom = listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight <= 80;
  const openDetailKeys = new Set();
  listEl.querySelectorAll('details[data-detail-key][open]').forEach((el) => {
    openDetailKeys.add(el.dataset.detailKey);
  });

  listEl.innerHTML = state.events
    .map((ev, idx) => {
      const detailKey = `evt:${ev.uid || `${ev.seq}_${ev.eventType}_${idx}`}`;
      const openAttr = openDetailKeys.has(detailKey) ? ' open' : '';
      return (
        `<details class="evt-card" data-detail-key="${escapeHtml(detailKey)}" style="border-left-color:${eventAccentColor(ev.eventType)}"${openAttr}>` +
          `<summary>` +
            `<span class="evt-type-name">${escapeHtml(ev.eventType)}</span>` +
            `<span class="evt-meta">#${escapeHtml(ev.seq)} · ${escapeHtml(ev.time)}</span>` +
          `</summary>` +
          `<pre class="evt-payload">${escapeHtml(prettyJson(ev.payload))}</pre>` +
        `</details>`
      );
    })
    .join('');

  if (isNearBottom) {
    listEl.scrollTop = listEl.scrollHeight;
  } else {
    listEl.scrollTop = prevScrollTop;
  }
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
 * VIEW 2: ENTERPRISE ADMIN CONSOLE (7 BUILT-IN + DYNAMIC PLUGIN TABS)
 * ============================================================================ */

function normalizeManifestTab(raw, idx) {
  if (!raw || typeof raw !== 'object') return null;
  const id = String(raw.id || raw.tab_id || raw.key || raw.plugin || `plugin_${idx}`).trim();
  if (!id) return null;
  const endpoint = String(raw.endpoint || raw.api_endpoint || raw.base_url || '').trim();
  return {
    id,
    tabKey: `plugin:${id}`,
    plugin: String(raw.plugin || raw.plugin_name || id),
    title: String(raw.title || raw.label || raw.name || id),
    subtitle: String(raw.subtitle || raw.description || `插件扩展管理 (${endpoint || id})`),
    icon: raw.icon ? String(raw.icon) : '',
    endpoint,
    test_endpoint: raw.test_endpoint ? String(raw.test_endpoint).trim() : '',
    delete_endpoint: raw.delete_endpoint ? String(raw.delete_endpoint).trim() : '',
    id_field: raw.id_field ? String(raw.id_field).trim() : '',
    items_key: raw.items_key ? String(raw.items_key).trim() : '',
    supports_test: raw.supports_test !== false,
    supports_delete: raw.supports_delete !== false,
    actions: Array.isArray(raw.actions) ? raw.actions.map((a) => String(a).toLowerCase()) : null,
    fields: Array.isArray(raw.fields) ? raw.fields : [],
    columns: Array.isArray(raw.columns) ? raw.columns : null,
  };
}

function getPluginTabByKey(tabKey) {
  if (!tabKey) return null;
  const clean = String(tabKey).startsWith('plugin:') ? String(tabKey).slice(7) : String(tabKey);
  return state.pluginTabs.find((t) => t.id === clean || t.tabKey === tabKey) || null;
}

function renderPluginSidebarTabs() {
  const host = document.getElementById('admin-plugin-tabs');
  if (!host) return;
  if (!state.pluginTabs || state.pluginTabs.length === 0) {
    host.innerHTML = '';
    host.classList.add('hidden');
    return;
  }
  host.classList.remove('hidden');
  const buttonsHtml = state.pluginTabs
    .map(
      (tab) =>
        `<button type="button" class="admin-tab-btn ${state.adminTab === tab.tabKey ? 'active' : ''}" data-admin-tab="${escapeHtml(tab.tabKey)}">` +
          `<span class="tab-ico" aria-hidden="true">${iconSvg('puzzle', 16)}</span>` +
          `<span class="tab-label">${escapeHtml(tab.title)}</span>` +
        `</button>`
    )
    .join('');
  host.innerHTML = `<div class="admin-plugin-divider">扩展插件</div>${buttonsHtml}`;
}

function extractManifestTabs(manifest) {
  const collected = [];
  if (!manifest || typeof manifest !== 'object') return collected;

  const pushTab = (rawTab, fallbackPlugin) => {
    if (!rawTab || typeof rawTab !== 'object') return;
    collected.push(fallbackPlugin && !rawTab.plugin ? { ...rawTab, plugin: fallbackPlugin } : rawTab);
  };

  for (const key of ['admin_tabs', 'tabs', 'ui_tabs']) {
    if (Array.isArray(manifest[key])) {
      manifest[key].forEach((t) => pushTab(t, manifest.plugin));
    }
  }
  if (manifest.tab && typeof manifest.tab === 'object') {
    pushTab(manifest.tab, manifest.plugin);
  }
  if (manifest.admin_tab && typeof manifest.admin_tab === 'object') {
    pushTab(manifest.admin_tab, manifest.plugin);
  }

  for (const listKey of ['plugins', 'manifests']) {
    if (Array.isArray(manifest[listKey])) {
      for (const entry of manifest[listKey]) {
        if (!entry || typeof entry !== 'object') continue;
        const pName = entry.plugin || entry.name || '';
        const nested = extractManifestTabs(entry);
        if (nested.length > 0) {
          nested.forEach((t) => pushTab(t, pName));
        } else if (entry.endpoint || entry.api_endpoint || Array.isArray(entry.fields)) {
          pushTab(entry, pName);
        }
      }
    }
  }

  const seen = new Set();
  return collected.filter((t, idx) => {
    const key = String(t.id || t.tab_id || t.endpoint || idx);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function registerManifestAdminTabs(manifest) {
  const rawTabs = extractManifestTabs(manifest);
  state.pluginTabs = rawTabs.map((t, idx) => normalizeManifestTab(t, idx)).filter(Boolean);
  renderPluginSidebarTabs();
  if (state.adminTab.startsWith('plugin:') && !getPluginTabByKey(state.adminTab)) {
    state.adminTab = 'overview';
  }
}

async function loadUiManifest() {
  try {
    const res = await fetch('/api/v1/ui/manifest', {
      method: 'GET',
      headers: buildAuthHeaders(false),
    });
    if (!res.ok) {
      return null;
    }
    const manifest = await res.json();
    state.uiManifest = manifest && typeof manifest === 'object' ? manifest : null;
    if (manifest?.version) {
      syncVersionBadge(manifest.version);
    }
    registerManifestAdminTabs(manifest);
    return state.uiManifest;
  } catch {
    // Gracefully ignore 404 or network errors when manifest endpoint is unavailable
    return null;
  }
}

function switchMode(mode) {
  state.mode = mode;
  document.getElementById('view-chat')?.classList.toggle('hidden', mode !== 'chat');
  document.getElementById('view-admin')?.classList.toggle('hidden', mode !== 'admin');
  document.getElementById('nav-mode-chat')?.classList.toggle('active', mode === 'chat');
  document.getElementById('nav-mode-admin')?.classList.toggle('active', mode === 'admin');

  if (mode === 'admin') {
    loadCurrentAdminTab();
  } else {
    adminLoadSeq += 1;
  }
}

function switchAdminTab(tab) {
  const builtInMeta = ADMIN_TAB_META[tab];
  const pluginTab = builtInMeta ? null : getPluginTabByKey(tab);
  if (!builtInMeta && !pluginTab) return;

  state.adminTab = builtInMeta ? tab : pluginTab.tabKey;
  document.querySelectorAll('.admin-tab-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.adminTab === state.adminTab);
  });
  const titleEl = document.getElementById('admin-page-title');
  const subEl = document.getElementById('admin-page-subtitle');
  if (titleEl) titleEl.textContent = builtInMeta ? builtInMeta.title : pluginTab.title;
  if (subEl) subEl.textContent = builtInMeta ? builtInMeta.subtitle : pluginTab.subtitle;

  loadCurrentAdminTab();
}

async function loadCurrentAdminTab() {
  const myAdminSeq = ++adminLoadSeq;
  const container = document.getElementById('admin-content');
  if (container) {
    container.innerHTML = '<div class="empty-mini">正在加载企业控制面数据...</div>';
  }
  if (state.adminTab.startsWith('plugin:')) {
    await loadPluginTab(state.adminTab, myAdminSeq);
    return;
  }
  switch (state.adminTab) {
    case 'overview':
      await loadOverviewTab(myAdminSeq);
      break;
    case 'rag':
      await loadRagTab(myAdminSeq);
      break;
    case 'skills':
      await loadSkillsTab(myAdminSeq);
      break;
    case 'mcp':
      await loadMcpTab(myAdminSeq);
      break;
    case 'governance':
      await loadGovernanceTab(myAdminSeq);
      break;
    case 'memories':
      await loadMemoriesTab(myAdminSeq);
      break;
    case 'scheduler':
      await loadSchedulerTab(myAdminSeq);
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

async function loadOverviewTab(expectedSeq = ++adminLoadSeq) {
  const [ovRes, usageRes] = await Promise.allSettled([
    apiFetch('/api/v1/admin/overview'),
    apiFetch('/api/v1/admin/usage'),
  ]);
  if (expectedSeq !== adminLoadSeq || state.adminTab !== 'overview') return;

  if (ovRes.status === 'fulfilled') {
    state.adminData.overview = ovRes.value;
    syncVersionBadge(ovRes.value?.version);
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

  let totalPromptTok = 0;
  let totalCompTok = 0;
  for (const [, stats] of byDept) {
    totalPromptTok += Number(stats?.prompt_tokens || 0);
    totalCompTok += Number(stats?.completion_tokens || 0);
  }
  const totalTok = Number(usage?.total_tokens || totalPromptTok + totalCompTok || 0);
  const promptPct = totalTok > 0
    ? Math.min(100, Math.round((totalPromptTok / totalTok) * 100))
    : 0;
  const compPct = totalTok > 0
    ? Math.min(100 - promptPct, Math.round((totalCompTok / totalTok) * 100))
    : 0;
  const healthyRoutes = routes.filter((r) => r.state !== 'open').length;

  container.innerHTML =
    `<div class="kpi-grid">` +
      `<div class="kpi-card kpi-featured spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('dollar', 14)}<span>今日 FinOps 费用</span></span>` +
          `<span class="badge badge-emerald"><span class="status-dot dot-live"></span>实时核算</span>` +
        `</div>` +
        `<span class="kpi-value text-emerald tabular-nums">$${Number(usage?.total_cost_usd || 0).toFixed(4)}</span>` +
        `<div class="finops-bar-wrap">` +
          `<div class="finops-bar-track">` +
            `<span class="finops-bar-seg-prompt" style="width:${promptPct}%"></span>` +
            `<span class="finops-bar-seg-comp" style="width:${compPct}%"></span>` +
          `</div>` +
          `<div class="finops-bar-legend">` +
            `<span>${formatNumber(totalTok)} Tokens</span>` +
            `<span>P ${promptPct}% / C ${compPct}%</span>` +
          `</div>` +
        `</div>` +
      `</div>` +

      `<div class="kpi-card spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('message', 14)}<span>会话总数</span></span>` +
          `<span class="badge badge-slate">${escapeHtml(ov.journal_backend)}</span>` +
        `</div>` +
        `<span class="kpi-value tabular-nums">${formatNumber(ov.sessions_count)}</span>` +
        `<span class="kpi-sub">事件日志后端: ${escapeHtml(ov.journal_backend)}</span>` +
      `</div>` +

      `<div class="kpi-card spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('shield', 14)}<span>待人工审批</span></span>` +
          `<span class="badge ${Number(ov.pending_approvals_count) > 0 ? 'badge-amber' : 'badge-emerald'}">${ov.enforce_four_eyes ? '4-Eyes SoD' : 'Dev'}</span>` +
        `</div>` +
        `<span class="kpi-value tabular-nums ${Number(ov.pending_approvals_count) > 0 ? 'text-amber' : ''}">${formatNumber(ov.pending_approvals_count)}</span>` +
        `<span class="kpi-sub">四眼原则 SoD: ${ov.enforce_four_eyes ? '强制启用' : '开发模式'}</span>` +
      `</div>` +

      `<div class="kpi-card spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('book', 14)}<span>知识库文档</span></span>` +
          `<span class="badge badge-cyan">${escapeHtml(ov.vector_store)}</span>` +
        `</div>` +
        `<span class="kpi-value tabular-nums">${formatNumber(ov.documents_count)}</span>` +
        `<span class="kpi-sub">Hybrid RAG 检索引擎</span>` +
      `</div>` +

      `<div class="kpi-card spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('puzzle', 14)}<span>已注册工具 / Skills</span></span>` +
          `<span class="badge badge-violet">${escapeHtml(ov.sandbox_provider)}</span>` +
        `</div>` +
        `<span class="kpi-value tabular-nums">${formatNumber(ov.tools_count)} / ${formatNumber(ov.skills_count)}</span>` +
        `<span class="kpi-sub">沙箱执行层: ${escapeHtml(ov.sandbox_provider)}</span>` +
      `</div>` +

      `<div class="kpi-card spotlight-card">` +
        `<div class="kpi-card-top">` +
          `<span class="kpi-label">${iconSvg('clock', 14)}<span>定时任务 / 凭证目标</span></span>` +
          `<span class="badge badge-indigo">${escapeHtml(ov.profile)}</span>` +
        `</div>` +
        `<span class="kpi-value tabular-nums">${formatNumber(ov.scheduled_tasks_count)} / ${formatNumber(ov.credential_targets_count)}</span>` +
        `<span class="kpi-sub">模型路由健康: ${routes.length ? `${healthyRoutes}/${routes.length}` : '默认路由'}</span>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">${iconSvg('server', 15)}<span>基础设施拓扑 &amp; 插件状态</span></h3>` +
        `<div class="btn-row">` +
          `<a href="/metrics" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-xs">Prometheus /metrics ${iconSvg('arrowUpRight', 12)}</a>` +
          `<a href="/health" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-xs">/health JSON ${iconSvg('arrowUpRight', 12)}</a>` +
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
          `<span class="muted-text">已挂载插件 (${plugins.length}):</span>` +
          (plugins.length
            ? plugins.map((pl) => `<span class="badge badge-blue">${iconSvg('plug', 11)} ${escapeHtml(pl)}</span>`).join('')
            : '<span class="muted-text">无</span>') +
        `</div>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('activity', 15)}<span>多模型路由健康度与熔断器</span></h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>路由名</th><th>层级</th><th>优先级 / 权重</th><th>熔断状态</th><th>成功 / 失败</th><th>最近错误</th></tr></thead>` +
          `<tbody>${routeRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">${iconSvg('dollar', 15)}<span>部门级 FinOps 用量核算 (${escapeHtml(usage?.date || '今日')})</span></h3>` +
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

async function loadRagTab(expectedSeq = ++adminLoadSeq) {
  try {
    const data = await apiFetch('/api/v1/rag/documents');
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'rag') return;
    state.adminData.ragDocs = Array.isArray(data?.documents) ? data.documents : [];
    const badge = document.getElementById('tab-badge-rag');
    if (badge) {
      badge.textContent = String(state.adminData.ragDocs.length);
      badge.classList.toggle('hidden', state.adminData.ragDocs.length === 0);
    }
  } catch (err) {
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'rag') return;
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
        `<h3 class="panel-title">${iconSvg('upload', 15)}<span>上传文档到企业知识库</span></h3>` +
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('book', 15)}<span>已索引文档列表 (${docs.length})</span></h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>Doc ID</th><th>文档来源</th><th>租户</th><th>可见性</th><th>Parent / Chunks</th><th>摘要预览</th><th>操作</th></tr></thead>` +
          `<tbody>${docRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('search', 15)}<span>Hybrid RAG 混合检索调试台</span></h3></div>` +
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

async function loadSkillsTab(expectedSeq = ++adminLoadSeq) {
  try {
    const data = await apiFetch('/api/v1/skills/readiness');
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'skills') return;
    state.adminData.skills = Array.isArray(data?.skills) ? data.skills : [];
    state.adminData.skillStats = data?.invocation_stats || {};
    const badge = document.getElementById('tab-badge-skills');
    if (badge) {
      badge.textContent = String(state.adminData.skills.length);
      badge.classList.toggle('hidden', state.adminData.skills.length === 0);
    }
  } catch (err) {
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'skills') return;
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
        `<h3 class="panel-title">${iconSvg('puzzle', 15)}<span>Skill 就绪诊断与生命周期管理 (${skills.length})</span></h3>` +
        `<button type="button" class="btn btn-primary btn-sm" data-action="reload-skills">${iconSvg('refresh', 13)}<span>热重载磁盘 Skills</span></button>` +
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

async function loadMcpTab(expectedSeq = ++adminLoadSeq) {
  const [toolsRes, mcpRes] = await Promise.allSettled([
    apiFetch('/api/v1/admin/tools'),
    apiFetch('/api/v1/admin/mcp/servers'),
  ]);
  if (expectedSeq !== adminLoadSeq || state.adminTab !== 'mcp') return;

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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('plug', 15)}<span>动态挂载外部 Streamable HTTP MCP 服务器</span></h3></div>` +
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('server', 15)}<span>已挂载 MCP 服务器 (${state.adminData.mcpServers.length})</span></h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>名称</th><th>传输协议</th><th>Endpoint</th><th>命名空间前缀</th><th>状态</th><th>挂载工具</th></tr></thead>` +
          `<tbody>${serverRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">${iconSvg('wrench', 15)}<span>已注册工具目录 (${filteredTools.length} / ${state.adminData.tools.length})</span></h3>` +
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

async function loadGovernanceTab(expectedSeq = ++adminLoadSeq) {
  const [apRes, polRes, topRes, credRes] = await Promise.allSettled([
    apiFetch('/api/v1/approvals'),
    apiFetch('/api/v1/admin/policies'),
    apiFetch('/api/v1/admin/topics'),
    apiFetch('/api/v1/admin/credentials/targets'),
  ]);
  if (expectedSeq !== adminLoadSeq || state.adminTab !== 'governance') return;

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
                  `<div class="inline-gov-title">${iconSvg('shield', 15)}<span>${escapeHtml(ap.tool_name)}</span><span class="badge badge-amber">${escapeHtml(ap.approval_id)}</span></div>` +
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
                  `<button type="button" class="btn btn-emerald btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="true">${iconSvg('check', 13)}<span>批准 (Approve)</span></button>` +
                  `<button type="button" class="btn btn-danger btn-sm" data-action="resolve-approval" data-aid="${escapeHtml(ap.approval_id)}" data-approved="false">${iconSvg('x', 13)}<span>拒绝 (Reject)</span></button>` +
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
        `<h3 class="panel-title">${iconSvg('inbox', 15)}<span>Supervisor 人工审批队列 (${approvals.length})</span></h3>` +
        `<span class="badge ${state.auth?.enforce_four_eyes ? 'badge-amber' : 'badge-slate'}">四眼原则 SoD: ${state.auth?.enforce_four_eyes ? '已强制启用（申请人不可自批）' : '开发模式'}</span>` +
      `</div>` +
      `<div class="panel-body">${approvalsHtml}</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">${iconSvg('scale', 15)}<span>动态访问控制策略 (ACP)</span></h3>` +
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
            `<div class="section-head"><h4 class="heading-with-ico">${iconSvg('plus', 14)}<span>热新增 ACP 策略规则</span></h4></div>` +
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('filter', 15)}<span>前置话题准入护栏 (Topic Admission Guard)</span></h3></div>` +
      (state.adminData.topicsError
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.topicsError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>Rule ID</th><th>动作</th><th>关键词</th><th>正则</th><th>拦截/引导文案</th><th>操作</th></tr></thead>` +
              `<tbody>${topicRows}</tbody>` +
            `</table>` +
          `</div>` +
          `<form id="form-add-topic" class="panel-body" style="border-top:1px solid var(--border-subtle)">` +
            `<div class="section-head"><h4 class="heading-with-ico">${iconSvg('plus', 14)}<span>新增话题准入规则</span></h4></div>` +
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('lock', 15)}<span>零信任凭证中继目标 (Zero-Trust Credential Relay)</span></h3></div>` +
      (state.adminData.credentialsError
        ? `<div class="panel-body">${renderRbacNotice(state.adminData.credentialsError)}</div>`
        : `<div class="table-scroll">` +
            `<table class="data-table">` +
              `<thead><tr><th>目标名</th><th>白名单域名 (SSRF 防护)</th><th>注入 Header</th><th>租户</th><th>密钥状态</th></tr></thead>` +
              `<tbody>${targetRows}</tbody>` +
            `</table>` +
          `</div>` +
          `<form id="form-add-cred" class="panel-body" style="border-top:1px solid var(--border-subtle)">` +
            `<div class="section-head"><h4 class="heading-with-ico">${iconSvg('plus', 14)}<span>注册零信任凭证目标（明文仅存宿主机，永不下发沙箱）</span></h4></div>` +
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

async function loadMemoriesTab(expectedSeq = ++adminLoadSeq) {
  const params = new URLSearchParams();
  if (state.adminData.memoryProjectFilter) params.set('project_id', state.adminData.memoryProjectFilter);
  if (state.adminData.memoryQuery.trim()) params.set('query', state.adminData.memoryQuery.trim());
  const qs = params.toString() ? `?${params.toString()}` : '';
  try {
    const data = await apiFetch(`/api/v1/memories${qs}`);
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'memories') return;
    state.adminData.memories = Array.isArray(data?.memories) ? data.memories : [];
  } catch (err) {
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'memories') return;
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('plus', 15)}<span>写入长期项目 / 全局记忆</span></h3></div>` +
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
        `<h3 class="panel-title">${iconSvg('brain', 15)}<span>已存储长期记忆 (${memories.length})</span></h3>` +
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

async function loadSchedulerTab(expectedSeq = ++adminLoadSeq) {
  try {
    const data = await apiFetch('/api/v1/tasks/scheduled');
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'scheduler') return;
    state.adminData.scheduledTasks = Array.isArray(data?.tasks) ? data.tasks : [];
    state.adminData.scheduledRuns = Array.isArray(data?.recent_runs) ? data.recent_runs : [];
    const badge = document.getElementById('tab-badge-tasks');
    if (badge) {
      badge.textContent = String(state.adminData.scheduledTasks.length);
      badge.classList.toggle('hidden', state.adminData.scheduledTasks.length === 0);
    }
  } catch (err) {
    if (expectedSeq !== adminLoadSeq || state.adminTab !== 'scheduler') return;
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
            ? `<button type="button" class="btn btn-emerald btn-xs" data-action="inspect-artifact" data-aid="${escapeHtml(t.last_artifact_id)}">${iconSvg('box', 12)}<span>${escapeHtml(t.last_artifact_id)}</span></button>`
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
                  `<button type="button" class="btn btn-primary btn-xs" data-action="run-task-now" data-tid="${escapeHtml(t.task_id)}">${iconSvg('play', 11)}<span>立即执行</span></button>` +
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
            ? `<button type="button" class="btn btn-emerald btn-xs" data-action="inspect-artifact" data-aid="${escapeHtml(r.artifact_id)}">${iconSvg('box', 12)}<span>查看产物</span></button>`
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('plus', 15)}<span>创建定时自治巡检任务</span></h3></div>` +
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
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('clock', 15)}<span>定时自治任务列表 (${tasks.length})</span></h3></div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr><th>任务名称</th><th>调度策略</th><th>Prompt</th><th>运行统计</th><th>最新产物</th><th>操作</th></tr></thead>` +
          `<tbody>${taskRows}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>` +

    `<div class="panel-card">` +
      `<div class="panel-header"><h3 class="panel-title">${iconSvg('list', 15)}<span>最近执行日志 (${runs.length})</span></h3></div>` +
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

/* --- Dynamic Plugin Admin Tabs (Manifest-Driven, Zero Hardcoding) --- */

function extractPluginListItems(res, tab) {
  if (Array.isArray(res)) return res;
  if (!res || typeof res !== 'object') return [];
  if (tab.items_key && Array.isArray(res[tab.items_key])) return res[tab.items_key];
  if (Array.isArray(res.items)) return res.items;
  if (Array.isArray(res[tab.id])) return res[tab.id];
  if (Array.isArray(res.data)) return res.data;
  for (const val of Object.values(res)) {
    if (Array.isArray(val)) return val;
  }
  return [];
}

function extractPluginItemId(item, tab) {
  if (!item || typeof item !== 'object') return '';
  if (tab.id_field && item[tab.id_field] !== undefined && item[tab.id_field] !== null) {
    return String(item[tab.id_field]);
  }
  const fallback =
    item.id ?? item.webhook_id ?? item.target_id ?? item.rule_id ?? item.key ?? item.name ?? '';
  return String(fallback);
}

function formatPluginCellValue(key, val) {
  if (/secret|password|token/i.test(String(key))) {
    return val ? '<span class="muted-text">••••••</span>' : '<span class="muted-text">—</span>';
  }
  if (val === null || val === undefined || val === '') {
    return '<span class="muted-text">—</span>';
  }
  if (typeof val === 'boolean') {
    return `<span class="badge ${val ? 'badge-emerald' : 'badge-slate'}">${val ? '启用' : '停用'}</span>`;
  }
  if (Array.isArray(val)) {
    if (val.length === 0) return '<span class="muted-text">—</span>';
    return `<div class="chips-row">${val.map((v) => `<span class="mono-chip">${escapeHtml(v)}</span>`).join('')}</div>`;
  }
  if (typeof val === 'object') {
    return `<span class="mono-cell preview-cell">${escapeHtml(JSON.stringify(val))}</span>`;
  }
  if (/_at_ms$/i.test(String(key))) {
    return `<span class="muted-text">${escapeHtml(formatDateTime(val))}</span>`;
  }
  return escapeHtml(String(val));
}

function renderPluginFormFieldHtml(field, idx) {
  const name = String(field?.name || `field_${idx}`);
  const label = String(field?.label || name);
  const type = String(field?.type || 'text').toLowerCase();
  const req = field?.required ? 'required' : '';
  const placeholder = escapeHtml(field?.placeholder || '');
  const defVal = field?.default !== undefined && field?.default !== null ? field.default : '';
  const inputId = `plugin-field-${escapeHtml(name)}-${idx}`;

  if (type === 'checkbox' || type === 'boolean' || type === 'bool') {
    const checked = defVal === true || defVal === 'true' || defVal === 1 ? 'checked' : '';
    return (
      `<div class="form-group">` +
        `<label for="${inputId}">${escapeHtml(label)}</label>` +
        `<label class="plugin-checkbox-row">` +
          `<input type="checkbox" id="${inputId}" data-plugin-field="${escapeHtml(name)}" data-field-type="boolean" ${checked} />` +
          `<span>${escapeHtml(field?.description || '启用')}</span>` +
        `</label>` +
      `</div>`
    );
  }

  if (type === 'select' && Array.isArray(field?.options)) {
    const optsHtml = field.options
      .map((opt) => {
        const v = typeof opt === 'object' && opt !== null ? String(opt.value ?? opt.id ?? '') : String(opt);
        const l = typeof opt === 'object' && opt !== null ? String(opt.label ?? opt.value ?? '') : String(opt);
        const sel = String(defVal) === v ? 'selected' : '';
        return `<option value="${escapeHtml(v)}" ${sel}>${escapeHtml(l)}</option>`;
      })
      .join('');
    return (
      `<div class="form-group">` +
        `<label for="${inputId}">${escapeHtml(label)}</label>` +
        `<select id="${inputId}" class="select-input" data-plugin-field="${escapeHtml(name)}" data-field-type="select" ${req}>${optsHtml}</select>` +
      `</div>`
    );
  }

  if (type === 'textarea' || type === 'json') {
    const valStr = typeof defVal === 'object' ? JSON.stringify(defVal) : String(defVal);
    return (
      `<div class="form-group">` +
        `<label for="${inputId}">${escapeHtml(label)}</label>` +
        `<textarea id="${inputId}" class="text-input" rows="2" data-plugin-field="${escapeHtml(name)}" data-field-type="${escapeHtml(type)}" placeholder="${placeholder}" ${req}>${escapeHtml(valStr)}</textarea>` +
      `</div>`
    );
  }

  const htmlType =
    type === 'password' || type === 'secret'
      ? 'password'
      : type === 'url'
        ? 'url'
        : type === 'number' || type === 'integer' || type === 'int' || type === 'float'
          ? 'number'
          : 'text';
  const valStr = Array.isArray(defVal) ? defVal.join(', ') : String(defVal);
  const autoComp = htmlType === 'password' ? 'autocomplete="off"' : '';
  return (
    `<div class="form-group">` +
      `<label for="${inputId}">${escapeHtml(label)}</label>` +
      `<input type="${htmlType}" id="${inputId}" class="text-input" data-plugin-field="${escapeHtml(name)}" data-field-type="${escapeHtml(type)}" value="${escapeHtml(valStr)}" placeholder="${placeholder}" ${autoComp} ${req} />` +
    `</div>`
  );
}

async function loadPluginTab(tabKey, expectedSeq = ++adminLoadSeq) {
  const tab = getPluginTabByKey(tabKey);
  if (!tab) return;
  if (!tab.endpoint) {
    state.pluginTabData[tab.id] = { items: [], error: '该插件未声明 API endpoint' };
    renderPluginTab(tab);
    return;
  }
  try {
    const res = await apiFetch(tab.endpoint);
    if (expectedSeq !== adminLoadSeq || state.adminTab !== tab.tabKey) return;
    state.pluginTabData[tab.id] = {
      items: extractPluginListItems(res, tab),
      error: null,
    };
  } catch (err) {
    if (expectedSeq !== adminLoadSeq || state.adminTab !== tab.tabKey) return;
    state.pluginTabData[tab.id] = {
      items: [],
      error: err.message || '加载插件数据失败',
    };
  }
  renderPluginTab(tab);
}

function renderPluginTab(tab) {
  const container = document.getElementById('admin-content');
  if (!container) return;

  const store = state.pluginTabData[tab.id] || { items: [], error: null };
  const items = Array.isArray(store.items) ? store.items : [];
  const fields = Array.isArray(tab.fields) ? tab.fields : [];

  const allowTest =
    tab.supports_test !== false &&
    (Boolean(tab.test_endpoint) || !tab.actions || tab.actions.includes('test'));
  const allowDelete =
    tab.supports_delete !== false && (!tab.actions || tab.actions.includes('delete'));

  // Derive table columns cleanly without hardcoding specific plugins
  let columns = [];
  if (Array.isArray(tab.columns) && tab.columns.length > 0) {
    columns = tab.columns.map((c) =>
      typeof c === 'object' && c !== null
        ? { key: String(c.key || c.name || ''), label: String(c.label || c.title || c.key || '') }
        : { key: String(c), label: String(c) }
    );
  } else {
    const seen = new Set();
    const addCol = (key, label) => {
      if (!key || seen.has(key) || /secret|password|token/i.test(key)) return;
      seen.add(key);
      columns.push({ key, label: label || key });
    };
    if (tab.id_field) addCol(tab.id_field, 'ID');
    for (const f of fields) {
      addCol(f.name, f.label || f.name);
    }
    if (items.length > 0 && typeof items[0] === 'object' && items[0] !== null) {
      for (const key of Object.keys(items[0])) {
        if (columns.length >= 7) break;
        addCol(key, key);
      }
    }
    if (columns.length === 0) {
      columns.push({ key: 'id', label: 'ID' });
    }
  }

  const thCells = columns.map((c) => `<th>${escapeHtml(c.label)}</th>`).join('') + '<th>操作</th>';
  const rowsHtml = items.length
    ? items
        .map((item) => {
          const itemId = extractPluginItemId(item, tab);
          const tds = columns
            .map((c) => `<td>${formatPluginCellValue(c.key, item?.[c.key])}</td>`)
            .join('');
          const actionBtns = [];
          if (allowTest && itemId) {
            actionBtns.push(
              `<button type="button" class="btn btn-secondary btn-xs" data-action="plugin-test-item" data-tab-id="${escapeHtml(tab.id)}" data-item-id="${escapeHtml(itemId)}">${iconSvg('play', 11)}<span>测试</span></button>`
            );
          }
          if (allowDelete && itemId) {
            actionBtns.push(
              `<button type="button" class="btn btn-danger-ghost btn-xs" data-action="plugin-delete-item" data-tab-id="${escapeHtml(tab.id)}" data-item-id="${escapeHtml(itemId)}">删除</button>`
            );
          }
          return `<tr>${tds}<td><div class="btn-row">${actionBtns.join('') || '<span class="muted-text">—</span>'}</div></td></tr>`;
        })
        .join('')
    : `<tr><td colspan="${columns.length + 1}" class="muted-text">暂无记录，可通过上方表单新增。</td></tr>`;

  const formCardHtml =
    fields.length > 0
      ? `<div class="panel-card">` +
          `<div class="panel-header">` +
            `<h3 class="panel-title">${iconSvg('plus', 15)}<span>新增 ${escapeHtml(tab.title)}</span></h3>` +
            `<span class="mono-chip">${escapeHtml(tab.endpoint)}</span>` +
          `</div>` +
          `<form id="form-plugin-create" class="panel-body" data-plugin-tab-id="${escapeHtml(tab.id)}">` +
            `<div class="form-grid-2">${fields.map((f, idx) => renderPluginFormFieldHtml(f, idx)).join('')}</div>` +
            `<div class="btn-row" style="margin-top:8px">` +
              `<button type="submit" class="btn btn-primary btn-sm">创建并保存</button>` +
            `</div>` +
          `</form>` +
        `</div>`
      : '';

  container.innerHTML =
    (store.error ? renderRbacNotice(store.error) : '') +
    formCardHtml +
    `<div class="panel-card">` +
      `<div class="panel-header">` +
        `<h3 class="panel-title">${iconSvg('puzzle', 15)}<span>${escapeHtml(tab.title)}列表 (${items.length})</span></h3>` +
        `<span class="badge badge-indigo">Plugin: ${escapeHtml(tab.plugin)}</span>` +
      `</div>` +
      `<div class="table-scroll">` +
        `<table class="data-table">` +
          `<thead><tr>${thCells}</tr></thead>` +
          `<tbody>${rowsHtml}</tbody>` +
        `</table>` +
      `</div>` +
    `</div>`;

  const createForm = document.getElementById('form-plugin-create');
  if (createForm) {
    createForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handlePluginCreateSubmit(tab, createForm);
    });
  }
}

async function handlePluginCreateSubmit(tab, formEl) {
  const body = {};
  const fields = Array.isArray(tab.fields) ? tab.fields : [];
  for (const field of fields) {
    const name = String(field?.name || '');
    if (!name) continue;
    const el = formEl.querySelector(`[data-plugin-field="${CSS.escape(name)}"]`);
    if (!el) continue;
    const type = String(el.dataset.fieldType || field.type || 'text').toLowerCase();
    if (type === 'boolean' || type === 'checkbox' || type === 'bool') {
      body[name] = Boolean(el.checked);
    } else if (type === 'number' || type === 'integer' || type === 'int' || type === 'float') {
      const raw = String(el.value || '').trim();
      if (raw !== '') body[name] = Number(raw);
    } else if (type === 'array' || type === 'list' || type === 'tags' || type === 'csv' || type === 'multiselect') {
      const raw = String(el.value || '').trim();
      body[name] = raw
        ? raw.split(',').map((s) => s.trim()).filter(Boolean)
        : [];
    } else if (type === 'json') {
      const raw = String(el.value || '').trim();
      if (raw) {
        try {
          body[name] = JSON.parse(raw);
        } catch {
          showToast(`字段「${field.label || name}」必须是合法 JSON`, 'warning');
          return;
        }
      }
    } else {
      const raw = String(el.value || '').trim();
      if (raw !== '' || field.required) {
        body[name] = raw;
      }
    }
  }

  try {
    await apiFetch(tab.endpoint, { method: 'POST', body });
    showToast(`${tab.title}已创建`, 'success');
    await loadPluginTab(tab.tabKey);
  } catch (err) {
    showToast(`创建失败: ${err.message}`, 'error', 5000);
  }
}

async function handlePluginTestItem(tabId, itemId) {
  const tab = getPluginTabByKey(tabId);
  if (!tab || !itemId) return;
  const base = tab.endpoint.replace(/\/$/, '');
  let url = `${base}/${encodeURIComponent(itemId)}/test`;
  let body;
  if (tab.test_endpoint) {
    if (/\{[^}]+\}/.test(tab.test_endpoint)) {
      url = tab.test_endpoint.replace(/\{[^}]+\}/g, encodeURIComponent(itemId));
    } else {
      url = tab.test_endpoint;
      body = { id: itemId };
      if (tab.id_field) body[tab.id_field] = itemId;
    }
  }
  showToast(`正在测试「${itemId}」...`, 'info');
  try {
    const res = await apiFetch(url, { method: 'POST', body });
    const ok = res?.delivered !== false && res?.ok !== false && res?.success !== false;
    const summary = res?.message || res?.detail || (res?.status_code ? `HTTP ${res.status_code}` : '已发送');
    showToast(`测试结果 (${itemId}): ${summary}`, ok ? 'success' : 'warning', 4500);
    await loadPluginTab(tab.tabKey);
  } catch (err) {
    showToast(`测试触发失败: ${err.message}`, 'error', 5000);
  }
}

async function handlePluginDeleteItem(tabId, itemId) {
  const tab = getPluginTabByKey(tabId);
  if (!tab || !itemId) return;
  if (!window.confirm(`确定删除 ${tab.title}「${itemId}」吗？`)) return;
  const base = tab.endpoint.replace(/\/$/, '');
  const url = tab.delete_endpoint && /\{[^}]+\}/.test(tab.delete_endpoint)
    ? tab.delete_endpoint.replace(/\{[^}]+\}/g, encodeURIComponent(itemId))
    : `${base}/${encodeURIComponent(itemId)}`;
  try {
    await apiFetch(url, { method: 'DELETE' });
    showToast(`已删除「${itemId}」`, 'success');
    await loadPluginTab(tab.tabKey);
  } catch (err) {
    showToast(`删除失败: ${err.message}`, 'error');
  }
}

/* ============================================================================
 * Modal Helpers & Event Wiring
 * ============================================================================ */

function openModal(id) {
  if (id === 'modal-auth') {
    const rawEl = document.getElementById('raw-token-input');
    const visBtn = document.getElementById('btn-toggle-token-vis');
    if (rawEl) rawEl.type = 'password';
    if (visBtn) visBtn.textContent = '显示';
  }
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

  // Dual Theme Switcher (Light / Dark / System with View Transitions reveal)
  document.getElementById('theme-switcher')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-theme-choice]');
    if (!btn) return;
    applyThemeAndStyle({ themePref: btn.dataset.themeChoice, event: e });
  });

  // StyleKit 5-Skin Switcher Popover
  const styleBtn = document.getElementById('btn-style-picker');
  const stylePop = document.getElementById('style-picker-popover');
  const styleWrap = document.getElementById('style-picker-wrap');
  styleBtn?.addEventListener('click', (e) => {
    e.stopPropagation();
    if (!stylePop) return;
    const willOpen = stylePop.classList.contains('hidden');
    stylePop.classList.toggle('hidden', !willOpen);
    styleBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  });
  stylePop?.addEventListener('click', (e) => {
    const opt = e.target.closest('[data-style-choice]');
    if (!opt) return;
    const styleId = opt.dataset.styleChoice;
    closeStylePickerPopover();
    applyThemeAndStyle({ style: styleId, event: e });
    const skin = getSkinById(styleId);
    showToast(`已切换至「${skin.name}」皮肤`, 'success', 2000);
  });
  document.addEventListener('click', (e) => {
    if (stylePop && !stylePop.classList.contains('hidden') && styleWrap && !styleWrap.contains(e.target)) {
      closeStylePickerPopover();
    }
  });

  // Global Command Palette (⌘K / Ctrl+K)
  document.getElementById('btn-open-cmdk')?.addEventListener('click', openCmdk);
  const cmdkInput = document.getElementById('cmdk-input');
  const cmdkResults = document.getElementById('cmdk-results');
  cmdkInput?.addEventListener('input', (e) => {
    state.cmdkQuery = e.target.value;
    state.cmdkSelectedIdx = 0;
    renderCmdkResults();
  });
  cmdkInput?.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (state.cmdkItems.length > 0) {
        state.cmdkSelectedIdx = (state.cmdkSelectedIdx + 1) % state.cmdkItems.length;
        renderCmdkResults();
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (state.cmdkItems.length > 0) {
        state.cmdkSelectedIdx = (state.cmdkSelectedIdx - 1 + state.cmdkItems.length) % state.cmdkItems.length;
        renderCmdkResults();
      }
    } else if (e.key === 'Enter') {
      e.preventDefault();
      executeCmdkItem(state.cmdkSelectedIdx);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      closeCmdk();
    }
  });
  cmdkResults?.addEventListener('click', (e) => {
    const itemBtn = e.target.closest('[data-cmdk-idx]');
    if (!itemBtn) return;
    executeCmdkItem(Number(itemBtn.dataset.cmdkIdx));
  });
  cmdkResults?.addEventListener('pointermove', (e) => {
    const itemBtn = e.target.closest('[data-cmdk-idx]');
    if (!itemBtn) return;
    const idx = Number(itemBtn.dataset.cmdkIdx);
    if (idx !== state.cmdkSelectedIdx) {
      state.cmdkSelectedIdx = idx;
      cmdkResults.querySelectorAll('.cmdk-item').forEach((el, i) => {
        const isSel = i === idx;
        el.classList.toggle('selected', isSel);
        el.setAttribute('aria-selected', isSel ? 'true' : 'false');
      });
    }
  });

  // Mouse-tracking Radial Spotlight Hover on Bento Cards
  document.addEventListener('pointermove', (e) => {
    const card = e.target?.closest?.('.spotlight-card');
    if (!card) return;
    const rect = card.getBoundingClientRect();
    card.style.setProperty('--mx', `${(e.clientX - rect.left).toFixed(1)}px`);
    card.style.setProperty('--my', `${(e.clientY - rect.top).toFixed(1)}px`);
  }, { passive: true });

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

  document.getElementById('btn-toggle-token-vis')?.addEventListener('click', () => {
    const rawEl = document.getElementById('raw-token-input');
    const btn = document.getElementById('btn-toggle-token-vis');
    if (!rawEl || !btn) return;
    const isHidden = rawEl.type === 'password';
    rawEl.type = isHidden ? 'text' : 'password';
    btn.textContent = isHidden ? '隐藏' : '显示';
  });

  document.getElementById('form-token-login')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const rawEl = document.getElementById('raw-token-input');
    const token = rawEl?.value.trim() || '';
    if (!token) {
      await handleLogout();
      closeModal('modal-auth');
      return;
    }
    setStoredToken(token);
    if (rawEl) rawEl.type = 'password';
    clearUserSessionData();
    showToast('已保存凭证并刷新身份', 'success');
    closeModal('modal-auth');
    await refreshAllAfterAuthChange();
  });

  document.getElementById('btn-logout-token')?.addEventListener('click', async () => {
    await handleLogout();
  });

  // Close modals via [data-close-modal], backdrop click, or Escape; toggle ⌘K / Ctrl+K
  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) {
        if (backdrop.id === 'modal-cmdk') {
          closeCmdk();
        } else {
          backdrop.classList.add('hidden');
        }
      }
    });
  });
  document.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      if (state.cmdkOpen) closeCmdk();
      else openCmdk();
      return;
    }
    if (e.key === 'Escape') {
      if (state.cmdkOpen) closeCmdk();
      document.querySelectorAll('.modal-backdrop:not(.hidden)').forEach((m) => m.classList.add('hidden'));
      document.getElementById('branch-create-popover')?.classList.add('hidden');
      closeStylePickerPopover();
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

  // Admin Console Tab Switcher (delegated to support dynamic plugin tabs) & Refresh
  document.querySelector('.admin-tab-list')?.addEventListener('click', (e) => {
    const btn = e.target.closest('.admin-tab-btn');
    if (btn && btn.dataset.adminTab) {
      switchAdminTab(btn.dataset.adminTab);
    }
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
        if (!username) return;
        const acct = (state.demoAccounts?.accounts || []).find((a) => a.username === username);
        const password = acct?.password || '';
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
        const localContainer = target.closest('.inline-gov-controls, .approval-card, .card-sub');
        const noteInput =
          localContainer?.querySelector(`input[data-approval-note="${CSS.escape(aid)}"]`) ||
          localContainer?.querySelector('input[data-approval-note]');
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

      case 'plugin-test-item': {
        await handlePluginTestItem(target.dataset.tabId, target.dataset.itemId);
        break;
      }

      case 'plugin-delete-item': {
        await handlePluginDeleteItem(target.dataset.tabId, target.dataset.itemId);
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
  initThemeAndStyleEngine();
  wireGlobalEventHandlers();
  applyDrawerVisibility();
  renderChatToolbar();
  renderChatMessagesNow();
  renderEventWaterfallNow();
  updateComposerState();
  syncAgentOrbState();

  await loadAuthMe();
  await Promise.allSettled([
    loadUiManifest(),
    loadProjects(),
    loadSessions(),
    refreshPendingApprovalsBadge(),
  ]);
  syncAgentOrbState();
}

bootstrap();
