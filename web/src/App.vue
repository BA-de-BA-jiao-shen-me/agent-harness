<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  useHarnessStream,
  type PluginAdminTab,
  type PluginTabField,
} from './composables/useHarnessStream'

type AppView = 'chat' | 'admin'
type AdminTab =
  | 'overview'
  | 'knowledge'
  | 'skills'
  | 'security'
  | 'memories'
  | 'tasks'
  | 'plugins'

type ThemePref = 'light' | 'dark' | 'system'
type ResolvedTheme = 'light' | 'dark'
type StylePreset = 'obsidian' | 'dopamine' | 'ink' | 'editorial' | 'control-room'
type AgentOrbState = 'idle' | 'thinking' | 'tool' | 'approval' | 'verified'

type ViewTransitionDoc = Document & {
  startViewTransition?: (updateCallback: () => void) => { finished: Promise<void> }
}

interface StylePresetOption {
  id: StylePreset
  name: string
  tagline: string
  swatches: [string, string, string]
}

interface PresetCardItem {
  id: string
  tag: string
  title: string
  desc: string
  prompt: string
  tint: 1 | 2 | 3 | 4
  spanClass: string
}

interface CmdkItem {
  id: string
  group: string
  title: string
  subtitle: string
  keywords: string
  swatches?: [string, string, string]
  active?: boolean
  action: () => void
}

const STYLE_PRESETS: StylePresetOption[] = [
  {
    id: 'obsidian',
    name: '黑曜磨砂',
    tagline: 'Linear × 液态玻璃',
    swatches: ['#f3f5fa', '#4f46e5', '#0b1120'],
  },
  {
    id: 'dopamine',
    name: '多巴胺磨砂',
    tagline: '暖桃冰蓝 × 墨黑胶囊',
    swatches: ['#f9ebd7', '#dcecff', '#18181b'],
  },
  {
    id: 'ink',
    name: '中国水墨',
    tagline: '宣纸淡墨 × 朱砂印泥',
    swatches: ['#f4efe6', '#b83b2a', '#3f5e5a'],
  },
  {
    id: 'editorial',
    name: '暖纸杂志',
    tagline: '温润衬线 × 陶土暖棕',
    swatches: ['#faf8f5', '#c2593f', '#1f1d1a'],
  },
  {
    id: 'control-room',
    name: '极客驾驶舱',
    tagline: '精密点阵 × 电光青紫',
    swatches: ['#060913', '#06b6d4', '#8b5cf6'],
  },
]

const META_THEME_COLORS: Record<ResolvedTheme, Record<StylePreset, string>> = {
  light: {
    obsidian: '#f3f5fa',
    dopamine: '#f9ebd7',
    ink: '#f4efe6',
    editorial: '#faf8f5',
    'control-room': '#f1f5f9',
  },
  dark: {
    obsidian: '#080a10',
    dopamine: '#0d0b16',
    ink: '#111314',
    editorial: '#161513',
    'control-room': '#060913',
  },
}

const PRESET_CARDS: PresetCardItem[] = [
  {
    id: 'rag-sf6',
    tag: 'Hybrid RAG',
    title: '变电规程精准检索',
    desc: '穿透企业知识库与父子分块索引，精准定位 SF6 断路器闭锁压力阈值',
    prompt: 'SF6 高压断路器闭锁压力阈值是多少 MPa？',
    tint: 1,
    spanClass: 'bento-span-7',
  },
  {
    id: 'sql-faults',
    tag: 'SQL Sandbox',
    title: '多维故障指标分析',
    desc: '在只读受控 SQL 沙箱中聚合统计各区域故障次数与总停机时长',
    prompt: '用 SQL 统计各区域故障数和总停机时长',
    tint: 2,
    spanClass: 'bento-span-5',
  },
  {
    id: 'hitl-approval',
    tag: 'Four-Eyes HITL',
    title: '高危告警人工审批流',
    desc: '触发 ACP 动态策略拦截与主管跨账号四眼复核审批卡片',
    prompt: '立即向值班群发送 INC-2026-01 高危紧急告警（测试人工审批）',
    tint: 3,
    spanClass: 'bento-span-5',
  },
  {
    id: 'subagent-orch',
    tag: 'Multi-Agent',
    title: '多子代理协同排障',
    desc: '编排 researcher 与 analyst 子代理并行排查高危隐患并汇总停机数据',
    prompt: '委派 researcher 和 analyst 子代理排查高危隐患并统计停机时长',
    tint: 4,
    spanClass: 'bento-span-7',
  },
]

const presets = PRESET_CARDS.map((card) => card.prompt)

function isValidThemePref(val: string | undefined | null): val is ThemePref {
  return val === 'light' || val === 'dark' || val === 'system'
}

function isValidStylePreset(val: string | undefined | null): val is StylePreset {
  return (
    val === 'obsidian' ||
    val === 'dopamine' ||
    val === 'ink' ||
    val === 'editorial' ||
    val === 'control-room'
  )
}

function resolveThemeFromPref(pref: ThemePref): ResolvedTheme {
  if (pref === 'light' || pref === 'dark') return pref
  const prefersDark =
    typeof window !== 'undefined' &&
    Boolean(window.matchMedia?.('(prefers-color-scheme: dark)').matches)
  return prefersDark ? 'dark' : 'light'
}

function readInitialThemePref(): ThemePref {
  if (typeof document !== 'undefined') {
    const attr = document.documentElement.dataset.themePref
    if (isValidThemePref(attr)) return attr
  }
  try {
    const saved = window.localStorage.getItem('pyharness_theme')
    if (isValidThemePref(saved)) return saved
  } catch {
    // Ignore storage access errors
  }
  return 'system'
}

function readInitialStylePreset(): StylePreset {
  if (typeof document !== 'undefined') {
    const attr = document.documentElement.dataset.style
    if (isValidStylePreset(attr)) return attr
  }
  try {
    const saved = window.localStorage.getItem('pyharness_style')
    if (isValidStylePreset(saved)) return saved
  } catch {
    // Ignore storage access errors
  }
  return 'obsidian'
}

const themePref = ref<ThemePref>(readInitialThemePref())
const resolvedTheme = ref<ResolvedTheme>(resolveThemeFromPref(themePref.value))
const stylePreset = ref<StylePreset>(readInitialStylePreset())
const showStyleMenu = ref(false)
const styleMenuRef = ref<HTMLElement | null>(null)

// Global Command Palette (⌘K / Ctrl+K)
const showCmdk = ref(false)
const cmdkQuery = ref('')
const cmdkIndex = ref(0)
const cmdkInputRef = ref<HTMLInputElement | null>(null)

const initialSessionId = `web_${Math.random().toString(36).slice(2, 8)}`
const appView = ref<AppView>('chat')
const adminTab = ref<AdminTab>('overview')
const input = ref('')
const sidebarTab = ref<'waterfall' | 'inbox'>('waterfall')
const inboxNotes = ref<Record<string, string>>({})
const selectedQuestionOptions = ref<string[]>([])
const questionFreeText = ref('')
const newBranchInput = ref('')
const showBranchInput = ref(false)

// Multi-session sidebar state
const sessionSidebarCollapsed = ref(false)
const sessionSearch = ref('')
const editingSessionId = ref<string | null>(null)
const editingSessionTitle = ref('')

// Auth modal state
const showAuthModal = ref(false)
const loginUsername = ref('')
const loginPassword = ref('')
const loginError = ref('')
const authBusy = ref(false)

// Document upload state
const chatFileInput = ref<HTMLInputElement | null>(null)
const adminFileInput = ref<HTMLInputElement | null>(null)
const uploadVisibility = ref<'private' | 'public'>('private')
const uploadBusy = ref(false)
const uploadNotice = ref('')

// Admin forms state
const memoryInput = ref('')
const memoryScope = ref<'project' | 'global'>('project')
const taskNameInput = ref('')
const taskPromptInput = ref('')
const taskCronInput = ref('*/30 * * * *')
const taskRunNotice = ref('')

// Dynamic Plugin Extension Tabs state
const selectedPluginTabId = ref('')
const pluginItems = ref<Record<string, any>[]>([])
const pluginFormValues = ref<Record<string, any>>({})
const pluginNotice = ref('')
const pluginBusy = ref(false)

const {
  sessionId,
  authToken,
  lastSeq,
  isRunning,
  answerText,
  reasoningSteps,
  activeSkills,
  events,
  pendingApproval,
  approvalInbox,
  lastTurnUsage,
  auditVerification,
  policyAlerts,
  subagentEvents,
  pendingQuestion,
  artifacts,
  selectedArtifact,
  activeBranch,
  branches,
  steeringNotices,
  currentUser,
  demoAccounts,
  sessions,
  chatMessages,
  knowledgeDocs,
  skillReadiness,
  adminOverview,
  memories,
  scheduledTasks,
  policyRules,
  topicRules,
  uiManifest,
  sendMessage,
  reconnectStream,
  cancelTurn,
  forkSession,
  resolveApproval,
  fetchApprovalInbox,
  resolveInboxApproval,
  verifyAuditChain,
  sendSteer,
  sendFollowup,
  answerQuestion,
  inspectArtifact,
  closeArtifactViewer,
  fetchSessionTree,
  createBranch,
  switchBranch,
  fetchAuthMe,
  fetchDemoAccounts,
  loginWithPassword,
  logoutAuth,
  fetchSessions,
  selectSession,
  createNewSession,
  renameSession,
  deleteSession,
  uploadKnowledgeFile,
  fetchKnowledgeDocs,
  deleteKnowledgeDoc,
  fetchAdminOverview,
  fetchSkillReadiness,
  updateSkillStatus,
  fetchPolicies,
  fetchTopics,
  fetchMemories,
  createMemory,
  deleteMemory,
  fetchScheduledTasks,
  createScheduledTask,
  runScheduledTaskNow,
  fetchUiManifest,
  fetchPluginItems,
  createPluginItem,
  testPluginItem,
  deletePluginItem,
} = useHarnessStream(initialSessionId)

const adminTabs: { id: AdminTab; label: string }[] = [
  { id: 'overview', label: '总览 & FinOps' },
  { id: 'knowledge', label: '知识库管理' },
  { id: 'skills', label: 'Skill 治理' },
  { id: 'security', label: '安全策略 & 审批' },
  { id: 'memories', label: '长期记忆' },
  { id: 'tasks', label: '定时任务' },
]

const displayVersion = computed(() => {
  const raw = uiManifest.value?.version || adminOverview.value?.version || '0.6.0'
  const clean = String(raw).trim()
  return clean.startsWith('v') ? clean : `v${clean}`
})

const currentStyleOption = computed<StylePresetOption>(() => {
  return STYLE_PRESETS.find((s) => s.id === stylePreset.value) || STYLE_PRESETS[0]
})

const totalPendingApprovals = computed<number>(() => {
  const fromInbox = approvalInbox.value.length
  const fromOverview = adminOverview.value?.pending_approvals_count ?? 0
  const fromInline = pendingApproval.value ? 1 : 0
  return Math.max(fromInbox, fromOverview, fromInline)
})

const agentOrbState = computed<AgentOrbState>(() => {
  if (pendingApproval.value) return 'approval'
  if (isRunning.value) {
    const latest = events.value[events.value.length - 1]
    const evType = latest?.eventType || ''
    if (
      evType.includes('tool') ||
      evType.includes('subagent') ||
      evType.includes('artifact') ||
      evType.includes('sandbox')
    ) {
      return 'tool'
    }
    return 'thinking'
  }
  if (auditVerification.value?.valid) return 'verified'
  return 'idle'
})

const agentOrbLabel = computed<string>(() => {
  const labels: Record<AgentOrbState, string> = {
    idle: '就绪 · Idle',
    thinking: '深度推理中 · Thinking',
    tool: '受控工具执行 · Tooling',
    approval: '待人工审批 · Approval',
    verified: '审计哈希链已验签 · Verified',
  }
  return labels[agentOrbState.value]
})

const pluginAdminTabs = computed<PluginAdminTab[]>(() => uiManifest.value?.admin_tabs || [])

const visibleAdminTabs = computed<{ id: AdminTab; label: string }[]>(() => {
  if (pluginAdminTabs.value.length > 0) {
    return [...adminTabs, { id: 'plugins', label: `扩展插件 (${pluginAdminTabs.value.length})` }]
  }
  return adminTabs
})

const activePluginTab = computed<PluginAdminTab | null>(() => {
  const tabs = pluginAdminTabs.value
  if (!tabs.length) return null
  return tabs.find((t) => t.id === selectedPluginTabId.value) || tabs[0]
})

const departmentUsageEntries = computed(() => {
  const byDept = adminOverview.value?.usage_summary?.by_department
  if (!byDept) return []
  return Object.entries(byDept).map(([department, stats]) => ({
    department,
    prompt_tokens: stats.prompt_tokens,
    completion_tokens: stats.completion_tokens,
    tokens: stats.tokens,
    cost_usd: stats.cost_usd,
  }))
})

const allCmdkItems = computed<CmdkItem[]>(() => {
  const items: CmdkItem[] = [
    {
      id: 'act-new-chat',
      group: '快捷操作',
      title: '新建对话会话',
      subtitle: '创建干净会话并切换至对话工作台',
      keywords: 'new chat session 新对话 新建',
      action: () => {
        appView.value = 'chat'
        handleCreateNewSession()
      },
    },
    {
      id: 'act-view-chat',
      group: '快捷操作',
      title: '切换至对话工作台',
      subtitle: '多轮推理、子代理协同、Event Waterfall 与审批收件箱',
      keywords: 'chat workbench 对话 工作台',
      active: appView.value === 'chat',
      action: () => {
        void switchAppView('chat')
      },
    },
    {
      id: 'act-view-admin',
      group: '快捷操作',
      title: '切换至企业管理台',
      subtitle: 'FinOps 成本归因、知识库、Skill 治理、安全策略与定时任务',
      keywords: 'admin console 管理台 finops 治理',
      active: appView.value === 'admin',
      action: () => {
        void switchAppView('admin')
      },
    },
    {
      id: 'act-audit',
      group: '快捷操作',
      title: '执行 SHA-256 审计链验签',
      subtitle: `校验当前会话 (${sessionId.value}) 事件防篡改哈希链`,
      keywords: 'audit verify sha256 审计 验签',
      action: () => {
        void verifyAuditChain()
      },
    },
    {
      id: 'act-reconnect',
      group: '快捷操作',
      title: '断线重连 SSE 事件流',
      subtitle: `从 seq #${lastSeq.value} 续传当前会话增量事件`,
      keywords: 'reconnect sse stream 断线重连 续传',
      action: () => {
        appView.value = 'chat'
        void reconnectStream()
      },
    },
    {
      id: 'act-fork',
      group: '快捷操作',
      title: 'Fork 分叉当前会话',
      subtitle: '基于当前状态派生独立实验分支会话',
      keywords: 'fork branch 分叉 分支',
      action: () => {
        appView.value = 'chat'
        void forkSession()
      },
    },
    {
      id: 'act-upload',
      group: '快捷操作',
      title: '上传企业知识文档',
      subtitle: '支持 MD / TXT / CSV / JSON / DOCX / XLSX / PDF 自动解析入库',
      keywords: 'upload knowledge rag doc 上传 文档 知识库',
      action: () => {
        appView.value = 'chat'
        void nextTick(() => triggerChatFileUpload())
      },
    },
    {
      id: 'act-auth',
      group: '快捷操作',
      title: '身份认证与多角色切号',
      subtitle: `当前账号：${currentUser.value?.user_id || '未认证'} · 支持演示账号一键切换`,
      keywords: 'auth login switch user jwt api key 登录 切号 账号',
      action: () => {
        openAuthModal()
      },
    },
    {
      id: 'theme-light',
      group: '明暗主题',
      title: '浅色模式 (Light)',
      subtitle: '高透明瓷白与柔和日光阅读质感',
      keywords: 'theme light 浅色 明亮 日间',
      active: themePref.value === 'light',
      action: () => setThemePref('light'),
    },
    {
      id: 'theme-dark',
      group: '明暗主题',
      title: '深色模式 (Dark)',
      subtitle: '低眩光沉浸式暗夜终端质感',
      keywords: 'theme dark 深色 暗黑 夜间',
      active: themePref.value === 'dark',
      action: () => setThemePref('dark'),
    },
    {
      id: 'theme-system',
      group: '明暗主题',
      title: '跟随系统外观 (Auto)',
      subtitle: `自动同步操作系统偏好（当前解析：${resolvedTheme.value}）`,
      keywords: 'theme system auto 自动 跟随系统',
      active: themePref.value === 'system',
      action: () => setThemePref('system'),
    },
  ]

  for (const preset of STYLE_PRESETS) {
    items.push({
      id: `style-${preset.id}`,
      group: '五款高定皮肤',
      title: `皮肤：${preset.name}`,
      subtitle: preset.tagline,
      keywords: `style skin 皮肤 ${preset.id} ${preset.name} ${preset.tagline}`,
      swatches: preset.swatches,
      active: stylePreset.value === preset.id,
      action: () => setStylePreset(preset.id),
    })
  }

  for (const card of PRESET_CARDS) {
    items.push({
      id: `preset-${card.id}`,
      group: '业务场景',
      title: card.title,
      subtitle: card.prompt,
      keywords: `preset scenario 场景 ${card.tag} ${card.title} ${card.prompt}`,
      action: () => {
        appView.value = 'chat'
        submit(card.prompt)
      },
    })
  }

  for (const tab of visibleAdminTabs.value) {
    items.push({
      id: `admin-${tab.id}`,
      group: '企业管理台',
      title: `打开管理台：${tab.label}`,
      subtitle: `跳转至企业控制面「${tab.label}」面板`,
      keywords: `admin tab 管理台 ${tab.id} ${tab.label}`,
      active: appView.value === 'admin' && adminTab.value === tab.id,
      action: () => {
        appView.value = 'admin'
        void switchAdminTab(tab.id)
      },
    })
  }

  for (const s of sessions.value.slice(0, 8)) {
    items.push({
      id: `session-${s.session_id}`,
      group: '近期会话',
      title: s.title || s.session_id,
      subtitle: `${s.session_id} · 分支 ${s.active_branch} · ${s.event_count} 条事件`,
      keywords: `session 会话 ${s.session_id} ${s.title || ''} ${s.active_branch}`,
      active: appView.value === 'chat' && s.session_id === sessionId.value,
      action: () => {
        appView.value = 'chat'
        void selectSession(s.session_id)
      },
    })
  }

  return items
})

const filteredCmdkItems = computed<CmdkItem[]>(() => {
  const q = cmdkQuery.value.trim().toLowerCase()
  if (!q) return allCmdkItems.value
  return allCmdkItems.value.filter(
    (item) =>
      item.title.toLowerCase().includes(q) ||
      item.subtitle.toLowerCase().includes(q) ||
      item.group.toLowerCase().includes(q) ||
      item.keywords.toLowerCase().includes(q)
  )
})

function syncDomThemeAndStyle() {
  if (typeof document === 'undefined') return
  const resolved = resolveThemeFromPref(themePref.value)
  resolvedTheme.value = resolved
  const root = document.documentElement
  root.dataset.themePref = themePref.value
  root.dataset.theme = resolved
  root.dataset.style = stylePreset.value
  root.style.colorScheme = resolved

  const meta = document.getElementById('meta-theme-color')
  if (meta) {
    meta.setAttribute('content', META_THEME_COLORS[resolved][stylePreset.value])
  }
}

function setThemePref(pref: ThemePref, event?: MouseEvent) {
  // Update reactive state synchronously before async ViewTransition so rapid clicks never race
  themePref.value = pref
  try {
    window.localStorage.setItem('pyharness_theme', pref)
  } catch {
    // Ignore storage access errors
  }

  const update = () => {
    syncDomThemeAndStyle()
  }

  if (typeof document === 'undefined') {
    update()
    return
  }

  const vtDoc = document as ViewTransitionDoc
  const reducedMotion =
    typeof window !== 'undefined' &&
    Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)

  if (
    vtDoc.startViewTransition &&
    !reducedMotion &&
    event?.isTrusted &&
    document.visibilityState === 'visible'
  ) {
    const x = event.clientX || window.innerWidth - 140
    const y = event.clientY || 28
    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    )
    document.documentElement.style.setProperty('--vt-x', `${Math.round(x)}px`)
    document.documentElement.style.setProperty('--vt-y', `${Math.round(y)}px`)
    document.documentElement.style.setProperty('--vt-r', `${Math.ceil(endRadius)}px`)
    let committed = false
    const commitOnce = () => {
      if (committed) return
      committed = true
      update()
    }
    const timer = window.setTimeout(commitOnce, 120)
    try {
      vtDoc.startViewTransition(() => {
        window.clearTimeout(timer)
        commitOnce()
      })
    } catch {
      window.clearTimeout(timer)
      commitOnce()
    }
  } else {
    update()
  }
}

function setStylePreset(style: StylePreset) {
  stylePreset.value = style
  showStyleMenu.value = false
  try {
    window.localStorage.setItem('pyharness_style', style)
  } catch {
    // Ignore storage access errors
  }
  syncDomThemeAndStyle()
}

function openCmdk() {
  showStyleMenu.value = false
  showCmdk.value = true
  cmdkQuery.value = ''
  cmdkIndex.value = 0
  void nextTick(() => {
    cmdkInputRef.value?.focus()
  })
}

function closeCmdk() {
  showCmdk.value = false
}

function runCmdkItem(item: CmdkItem | undefined) {
  if (!item) return
  showCmdk.value = false
  item.action()
}

function scrollActiveCmdkIntoView() {
  void nextTick(() => {
    const el = document.getElementById(`cmdk-opt-${cmdkIndex.value}`)
    el?.scrollIntoView({ block: 'nearest' })
  })
}

function handleSpotlightMove(event: MouseEvent) {
  const target = event.currentTarget as HTMLElement | null
  if (!target) return
  const rect = target.getBoundingClientRect()
  target.style.setProperty('--mx', `${Math.round(event.clientX - rect.left)}px`)
  target.style.setProperty('--my', `${Math.round(event.clientY - rect.top)}px`)
}

let colorSchemeMql: MediaQueryList | null = null

function handleSystemColorSchemeChange() {
  if (themePref.value === 'system') {
    syncDomThemeAndStyle()
  }
}

function handleDocumentClick(event: MouseEvent) {
  if (!showStyleMenu.value) return
  const target = event.target as Node | null
  if (styleMenuRef.value && target && !styleMenuRef.value.contains(target)) {
    showStyleMenu.value = false
  }
}

function handleGlobalKeydown(event: KeyboardEvent) {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    if (showCmdk.value) {
      closeCmdk()
    } else {
      openCmdk()
    }
    return
  }

  if (showCmdk.value) {
    const count = filteredCmdkItems.value.length
    if (event.key === 'Escape') {
      event.preventDefault()
      closeCmdk()
    } else if (event.key === 'ArrowDown') {
      event.preventDefault()
      if (count > 0) {
        cmdkIndex.value = (cmdkIndex.value + 1) % count
        scrollActiveCmdkIntoView()
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      if (count > 0) {
        cmdkIndex.value = (cmdkIndex.value - 1 + count) % count
        scrollActiveCmdkIntoView()
      }
    } else if (event.key === 'Enter') {
      event.preventDefault()
      runCmdkItem(filteredCmdkItems.value[cmdkIndex.value])
    }
    return
  }

  if (event.key === 'Escape') {
    if (showStyleMenu.value) showStyleMenu.value = false
    if (showAuthModal.value) showAuthModal.value = false
  }
}

watch(cmdkQuery, () => {
  cmdkIndex.value = 0
})

watch(filteredCmdkItems, (list) => {
  if (cmdkIndex.value >= list.length) {
    cmdkIndex.value = Math.max(0, list.length - 1)
  }
})

watch(
  () => pendingQuestion.value?.question_id,
  () => {
    selectedQuestionOptions.value = []
    questionFreeText.value = ''
  }
)

watch(
  pluginAdminTabs,
  (tabs) => {
    if (!tabs.length) {
      selectedPluginTabId.value = ''
      pluginItems.value = []
      if (adminTab.value === 'plugins') {
        adminTab.value = 'overview'
      }
      return
    }
    if (!tabs.some((t) => t.id === selectedPluginTabId.value)) {
      selectedPluginTabId.value = tabs[0].id
      initPluginForm(tabs[0])
    }
  },
  { immediate: true }
)

onMounted(async () => {
  syncDomThemeAndStyle()
  colorSchemeMql = window.matchMedia?.('(prefers-color-scheme: dark)') ?? null
  colorSchemeMql?.addEventListener('change', handleSystemColorSchemeChange)
  window.addEventListener('keydown', handleGlobalKeydown)
  document.addEventListener('click', handleDocumentClick)
  await Promise.all([fetchAuthMe(), fetchDemoAccounts(), fetchSessions(), fetchUiManifest()])
})

onUnmounted(() => {
  colorSchemeMql?.removeEventListener('change', handleSystemColorSchemeChange)
  window.removeEventListener('keydown', handleGlobalKeydown)
  document.removeEventListener('click', handleDocumentClick)
})

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function formatInlineMarkdown(escapedLine: string): string {
  const inlineCodes: string[] = []
  const withCodePlaceholders = escapedLine.replace(/`([^`\n]+)`/g, (_match, code: string) => {
    const idx = inlineCodes.length
    inlineCodes.push(`<code class="md-inline-code">${code}</code>`)
    return `\u0000IC${idx}\u0000`
  })
  const formatted = withCodePlaceholders
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*\n]+)\*/g, '<em>$1</em>')
  return formatted.replace(/\u0000IC(\d+)\u0000/g, (_match, idxStr: string) => {
    return inlineCodes[Number(idxStr)] || ''
  })
}

function renderSimpleMarkdown(text: string): string {
  if (!text) return ''
  const escaped = escapeHtml(text.replace(/\r\n/g, '\n').replace(/\r/g, '\n'))
  const codeBlocks: string[] = []
  const withBlockPlaceholders = escaped.replace(
    /```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g,
    (_match, lang: string, code: string) => {
      const idx = codeBlocks.length
      const langBadge = lang ? `<span class="md-code-lang">${lang}</span>` : ''
      codeBlocks.push(
        `<div class="md-code-wrap">${langBadge}<pre class="md-pre"><code>${code.replace(/\n$/, '')}</code></pre></div>`
      )
      return `\n\u0000CB${idx}\u0000\n`
    }
  )

  const lines = withBlockPlaceholders.split('\n')
  const htmlParts: string[] = []
  let listType: 'ul' | 'ol' | null = null
  let paraBuffer: string[] = []

  const flushParagraph = () => {
    if (paraBuffer.length > 0) {
      htmlParts.push(`<p class="md-p">${paraBuffer.join('<br />')}</p>`)
      paraBuffer = []
    }
  }

  const flushList = () => {
    if (listType) {
      htmlParts.push(`</${listType}>`)
      listType = null
    }
  }

  for (const rawLine of lines) {
    const trimmed = rawLine.trim()
    const cbMatch = /^\u0000CB(\d+)\u0000$/.exec(trimmed)
    if (cbMatch) {
      flushParagraph()
      flushList()
      htmlParts.push(codeBlocks[Number(cbMatch[1])] || '')
      continue
    }
    if (!trimmed) {
      flushParagraph()
      flushList()
      continue
    }
    const h3 = /^###\s+(.+)$/.exec(trimmed)
    if (h3) {
      flushParagraph()
      flushList()
      htmlParts.push(`<h4 class="md-h4">${formatInlineMarkdown(h3[1])}</h4>`)
      continue
    }
    const h2 = /^##\s+(.+)$/.exec(trimmed)
    if (h2) {
      flushParagraph()
      flushList()
      htmlParts.push(`<h3 class="md-h3">${formatInlineMarkdown(h2[1])}</h3>`)
      continue
    }
    const h1 = /^#\s+(.+)$/.exec(trimmed)
    if (h1) {
      flushParagraph()
      flushList()
      htmlParts.push(`<h2 class="md-h2">${formatInlineMarkdown(h1[1])}</h2>`)
      continue
    }
    const ulMatch = /^[-*]\s+(.+)$/.exec(trimmed)
    if (ulMatch) {
      flushParagraph()
      if (listType !== 'ul') {
        flushList()
        listType = 'ul'
        htmlParts.push('<ul class="md-list">')
      }
      htmlParts.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`)
      continue
    }
    const olMatch = /^\d+\.\s+(.+)$/.exec(trimmed)
    if (olMatch) {
      flushParagraph()
      if (listType !== 'ol') {
        flushList()
        listType = 'ol'
        htmlParts.push('<ol class="md-list">')
      }
      htmlParts.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`)
      continue
    }
    flushList()
    paraBuffer.push(formatInlineMarkdown(rawLine))
  }

  flushParagraph()
  flushList()
  return htmlParts.join('')
}

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : ''
      const commaIdx = result.indexOf(',')
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result)
    }
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsDataURL(file)
  })
}

function formatTimestamp(ms?: number | null): string {
  if (!ms) return '—'
  try {
    return new Date(ms).toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return '—'
  }
}

function initPluginForm(tab: PluginAdminTab | null) {
  const next: Record<string, any> = {}
  if (tab && Array.isArray(tab.fields)) {
    for (const f of tab.fields) {
      const t = String(f.type || 'text').toLowerCase()
      if (t === 'checkbox' || t === 'boolean' || t === 'bool') {
        next[f.name] = f.default === true || f.default === 'true' || f.default === 1
      } else if (Array.isArray(f.default)) {
        next[f.name] = f.default.join(', ')
      } else if (f.default !== undefined && f.default !== null) {
        next[f.name] = String(f.default)
      } else {
        next[f.name] = ''
      }
    }
  }
  pluginFormValues.value = next
}

async function loadActivePluginItems() {
  const tab = activePluginTab.value
  if (!tab) {
    pluginItems.value = []
    return
  }
  pluginBusy.value = true
  try {
    pluginItems.value = await fetchPluginItems(tab)
  } finally {
    pluginBusy.value = false
  }
}

async function selectPluginSubTab(tabId: string) {
  selectedPluginTabId.value = tabId
  pluginNotice.value = ''
  initPluginForm(activePluginTab.value)
  await loadActivePluginItems()
}

function getPluginItemId(item: Record<string, any>, tab: PluginAdminTab): string {
  if (tab.id_field && item[tab.id_field] !== undefined && item[tab.id_field] !== null) {
    return String(item[tab.id_field])
  }
  const fallback =
    item.id ?? item.webhook_id ?? item.target_id ?? item.rule_id ?? item.key ?? item.name ?? ''
  return String(fallback)
}

function getPluginColumns(tab: PluginAdminTab): { key: string; label: string }[] {
  if (Array.isArray(tab.columns) && tab.columns.length > 0) {
    return tab.columns.map((c) =>
      typeof c === 'object' && c !== null
        ? { key: String(c.key || ''), label: String(c.label || c.key || '') }
        : { key: String(c), label: String(c) }
    )
  }
  const cols: { key: string; label: string }[] = []
  const seen = new Set<string>()
  const addCol = (key: string, label: string) => {
    if (!key || seen.has(key) || /secret|password|token/i.test(key)) return
    seen.add(key)
    cols.push({ key, label: label || key })
  }
  if (tab.id_field) addCol(tab.id_field, 'ID')
  for (const f of tab.fields || []) {
    addCol(f.name, f.label || f.name)
  }
  const first = pluginItems.value[0]
  if (first && typeof first === 'object') {
    for (const key of Object.keys(first)) {
      if (cols.length >= 6) break
      addCol(key, key)
    }
  }
  if (!cols.length) cols.push({ key: 'id', label: 'ID' })
  return cols
}

function formatPluginCell(key: string, val: any): string {
  if (/secret|password|token/i.test(key)) {
    return val ? '••••••' : '—'
  }
  if (val === null || val === undefined || val === '') return '—'
  if (typeof val === 'boolean') return val ? '启用' : '停用'
  if (Array.isArray(val)) return val.length ? val.join(', ') : '—'
  if (typeof val === 'object') return JSON.stringify(val)
  if (/_at_ms$/i.test(key)) return formatTimestamp(Number(val))
  return String(val)
}

function isCheckboxField(field: PluginTabField): boolean {
  const t = String(field.type || 'text').toLowerCase()
  return t === 'checkbox' || t === 'boolean' || t === 'bool'
}

function isSelectField(field: PluginTabField): boolean {
  return String(field.type || '').toLowerCase() === 'select' && Array.isArray(field.options)
}

function pluginOptionValue(opt: string | { value: string; label: string }): string {
  return typeof opt === 'object' && opt !== null ? String(opt.value) : String(opt)
}

function pluginOptionLabel(opt: string | { value: string; label: string }): string {
  return typeof opt === 'object' && opt !== null ? String(opt.label || opt.value) : String(opt)
}

function inputTypeForField(field: PluginTabField): string {
  const t = String(field.type || 'text').toLowerCase()
  if (t === 'password' || t === 'secret') return 'password'
  if (t === 'url') return 'url'
  if (t === 'number' || t === 'integer' || t === 'int' || t === 'float') return 'number'
  return 'text'
}

function pluginSupportsTest(tab: PluginAdminTab): boolean {
  return (
    tab.supports_test !== false &&
    (Boolean(tab.test_endpoint) || !tab.actions || tab.actions.includes('test'))
  )
}

function pluginSupportsDelete(tab: PluginAdminTab): boolean {
  return tab.supports_delete !== false && (!tab.actions || tab.actions.includes('delete'))
}

async function handleCreatePluginItem() {
  const tab = activePluginTab.value
  if (!tab || pluginBusy.value) return
  const payload: Record<string, any> = {}
  for (const field of tab.fields || []) {
    const raw = pluginFormValues.value[field.name]
    const t = String(field.type || 'text').toLowerCase()
    if (isCheckboxField(field)) {
      payload[field.name] = Boolean(raw)
    } else if (t === 'number' || t === 'integer' || t === 'int' || t === 'float') {
      const s = String(raw ?? '').trim()
      if (s !== '') payload[field.name] = Number(s)
    } else if (t === 'array' || t === 'list' || t === 'tags' || t === 'csv' || t === 'multiselect') {
      const s = String(raw ?? '').trim()
      payload[field.name] = s
        ? s
            .split(',')
            .map((item) => item.trim())
            .filter(Boolean)
        : []
    } else {
      const s = String(raw ?? '').trim()
      if (field.required && !s) {
        pluginNotice.value = `请填写必填字段：${field.label || field.name}`
        return
      }
      if (s !== '' || field.required) {
        payload[field.name] = s
      }
    }
  }
  pluginBusy.value = true
  pluginNotice.value = ''
  try {
    const ok = await createPluginItem(tab, payload)
    if (ok) {
      pluginNotice.value = `已成功创建 ${tab.title} 条目`
      initPluginForm(tab)
      await loadActivePluginItems()
    }
  } finally {
    pluginBusy.value = false
  }
}

async function handleTestPluginItem(itemId: string) {
  const tab = activePluginTab.value
  if (!tab || !itemId || pluginBusy.value) return
  pluginBusy.value = true
  pluginNotice.value = ''
  try {
    const res = await testPluginItem(tab, itemId)
    pluginNotice.value = `测试 ${itemId}：${res.ok ? '成功' : '异常'} — ${res.detail}`
    await loadActivePluginItems()
  } finally {
    pluginBusy.value = false
  }
}

async function handleDeletePluginItem(itemId: string) {
  const tab = activePluginTab.value
  if (!tab || !itemId || pluginBusy.value) return
  pluginBusy.value = true
  pluginNotice.value = ''
  try {
    const ok = await deletePluginItem(tab, itemId)
    if (ok) {
      pluginNotice.value = `已删除 ${itemId}`
      await loadActivePluginItems()
    }
  } finally {
    pluginBusy.value = false
  }
}

async function loadAdminTabData(tab: AdminTab) {
  if (tab === 'overview') {
    await fetchAdminOverview()
  } else if (tab === 'knowledge') {
    await fetchKnowledgeDocs()
  } else if (tab === 'skills') {
    await fetchSkillReadiness()
  } else if (tab === 'security') {
    await Promise.all([fetchPolicies(), fetchTopics(), fetchApprovalInbox()])
  } else if (tab === 'memories') {
    await fetchMemories()
  } else if (tab === 'tasks') {
    await fetchScheduledTasks()
  } else if (tab === 'plugins') {
    if (!Object.keys(pluginFormValues.value).length) {
      initPluginForm(activePluginTab.value)
    }
    await loadActivePluginItems()
  }
}

async function switchAppView(view: AppView) {
  appView.value = view
  if (view === 'admin') {
    await loadAdminTabData(adminTab.value)
  } else {
    await fetchSessions(sessionSearch.value)
  }
}

async function switchAdminTab(tab: AdminTab) {
  adminTab.value = tab
  await loadAdminTabData(tab)
}

function openAuthModal() {
  loginError.value = ''
  showAuthModal.value = true
  void fetchDemoAccounts()
  void fetchAuthMe()
}

async function handlePasswordLogin() {
  if (authBusy.value) return
  authBusy.value = true
  loginError.value = ''
  try {
    const res = await loginWithPassword(loginUsername.value, loginPassword.value)
    if (!res.ok) {
      loginError.value = res.error || '登录失败，请检查账号或密码'
      return
    }
    loginPassword.value = ''
    showAuthModal.value = false
    if (appView.value === 'admin') {
      await loadAdminTabData(adminTab.value)
    }
  } finally {
    authBusy.value = false
  }
}

async function handleDemoSwitch(username: string, password?: string) {
  if (authBusy.value) return
  authBusy.value = true
  loginError.value = ''
  try {
    const res = await loginWithPassword(username, password || '')
    if (!res.ok) {
      loginError.value = res.error || `切换账号 ${username} 失败`
      return
    }
    showAuthModal.value = false
    if (appView.value === 'admin') {
      await loadAdminTabData(adminTab.value)
    }
  } finally {
    authBusy.value = false
  }
}

async function handleApplyRawToken() {
  if (authBusy.value) return
  authBusy.value = true
  loginError.value = ''
  try {
    const me = await fetchAuthMe()
    if (!me && authToken.value.trim()) {
      loginError.value = '凭证校验未通过，请确认 Bearer JWT 或 X-API-Key 是否有效'
      return
    }
    await fetchSessions(sessionSearch.value)
    await fetchApprovalInbox()
    await fetchUiManifest()
    showAuthModal.value = false
    if (appView.value === 'admin') {
      await loadAdminTabData(adminTab.value)
    }
  } finally {
    authBusy.value = false
  }
}

async function handleLogout() {
  if (authBusy.value) return
  authBusy.value = true
  loginError.value = ''
  try {
    await logoutAuth()
    if (appView.value === 'admin') {
      await loadAdminTabData(adminTab.value)
    }
  } finally {
    authBusy.value = false
  }
}

function handleSessionSearch() {
  void fetchSessions(sessionSearch.value)
}

function handleCreateNewSession() {
  if (isRunning.value) return
  createNewSession()
}

function startRenameSession(sid: string, currentTitle: string) {
  editingSessionId.value = sid
  editingSessionTitle.value = currentTitle || sid
}

async function submitRenameSession(sid: string) {
  const title = editingSessionTitle.value.trim()
  if (!title) {
    editingSessionId.value = null
    return
  }
  await renameSession(sid, title)
  editingSessionId.value = null
}

function cancelRenameSession() {
  editingSessionId.value = null
}

async function handleDeleteSession(sid: string) {
  if (isRunning.value) return
  await deleteSession(sid)
}

function triggerChatFileUpload() {
  chatFileInput.value?.click()
}

function triggerAdminFileUpload() {
  adminFileInput.value?.click()
}

async function processFileUpload(file: File, visibility?: string) {
  uploadBusy.value = true
  uploadNotice.value = ''
  try {
    const b64 = await readFileAsBase64(file)
    const res = await uploadKnowledgeFile(file.name, b64, visibility)
    if (res) {
      const fmt = res.format ? String(res.format).toUpperCase() : 'DOC'
      const chunks = Number(res.children_indexed ?? 0)
      uploadNotice.value = `已成功解析并入库：${file.name}（${fmt}，切分 ${chunks} 个检索分块）`
    }
  } catch (err: any) {
    policyAlerts.value.push(`[Upload Error] ${err?.message || err}`)
  } finally {
    uploadBusy.value = false
  }
}

async function handleChatFileChange(event: Event) {
  const target = event.target as HTMLInputElement | null
  const file = target?.files?.[0]
  if (!file) return
  try {
    await processFileUpload(file)
  } finally {
    if (target) target.value = ''
  }
}

async function handleAdminFileChange(event: Event) {
  const target = event.target as HTMLInputElement | null
  const file = target?.files?.[0]
  if (!file) return
  try {
    await processFileUpload(file, uploadVisibility.value)
  } finally {
    if (target) target.value = ''
  }
}

async function handleCreateMemory() {
  const text = memoryInput.value.trim()
  if (!text) return
  const created = await createMemory(text, memoryScope.value)
  if (created) {
    memoryInput.value = ''
  }
}

async function handleCreateTask() {
  const name = taskNameInput.value.trim()
  const prompt = taskPromptInput.value.trim()
  if (!name || !prompt) return
  const created = await createScheduledTask(name, prompt, taskCronInput.value)
  if (created) {
    taskNameInput.value = ''
    taskPromptInput.value = ''
    taskRunNotice.value = `已创建定时任务「${created.name}」(${created.task_id})`
  }
}

async function handleRunTaskNow(taskId: string) {
  taskRunNotice.value = ''
  const run = await runScheduledTaskNow(taskId)
  if (run) {
    taskRunNotice.value = `任务 ${taskId} 已执行完成：status=${run.status || 'completed'} — ${String(run.final_answer_preview || '').slice(0, 140)}`
  }
}

function submit(text?: string) {
  const q = (text ?? input.value).trim()
  if (!q || isRunning.value) return
  input.value = ''
  void sendMessage(q)
}

function handleComposerEnter() {
  if (isRunning.value) {
    void handleSteer()
  } else {
    submit()
  }
}

async function handleSteer() {
  const msg = input.value.trim()
  if (!msg || !isRunning.value) return
  input.value = ''
  await sendSteer(msg)
}

async function handleFollowup() {
  const msg = input.value.trim()
  if (!msg || !isRunning.value) return
  input.value = ''
  await sendFollowup(msg)
}

function toggleQuestionOption(optionId: string) {
  if (!pendingQuestion.value) return
  if (pendingQuestion.value.multi_select) {
    const idx = selectedQuestionOptions.value.indexOf(optionId)
    if (idx >= 0) {
      selectedQuestionOptions.value.splice(idx, 1)
    } else {
      selectedQuestionOptions.value.push(optionId)
    }
  } else {
    selectedQuestionOptions.value =
      selectedQuestionOptions.value[0] === optionId ? [] : [optionId]
  }
}

async function handleAnswerQuestion() {
  if (!pendingQuestion.value) return
  const freeText = questionFreeText.value.trim()
  const selected = [...selectedQuestionOptions.value]
  if (!selected.length && !freeText) return
  const ok = await answerQuestion(selected, freeText)
  if (ok) {
    selectedQuestionOptions.value = []
    questionFreeText.value = ''
  }
}

async function handleBranchChange(event: Event) {
  const target = event.target as HTMLSelectElement | null
  if (!target || !target.value) return
  await switchBranch(target.value)
}

async function handleCreateBranch() {
  const name = newBranchInput.value.trim()
  if (!name) return
  const ok = await createBranch(name)
  if (ok) {
    newBranchInput.value = ''
    showBranchInput.value = false
  }
}

function switchTab(tab: 'waterfall' | 'inbox') {
  sidebarTab.value = tab
  if (tab === 'inbox') {
    void fetchApprovalInbox()
  }
}

async function handleInboxAction(approvalId: string, approved: boolean) {
  const note =
    inboxNotes.value[approvalId] ||
    (approved ? 'Approved by supervisor' : 'Rejected by supervisor')
  await resolveInboxApproval(approvalId, approved, note)
  delete inboxNotes.value[approvalId]
}

function eventAccent(eventType: string): string {
  if (eventType.includes('approval')) return 'var(--amber)'
  if (eventType.includes('question')) return 'var(--cyan)'
  if (eventType.includes('plugin')) return 'var(--cyan)'
  if (eventType.includes('steered') || eventType.includes('followup')) return 'var(--orange)'
  if (eventType.includes('artifact')) return 'var(--emerald)'
  if (eventType.includes('branch') || eventType.includes('compaction')) return 'var(--violet)'
  if (eventType.includes('security') || eventType.includes('policy') || eventType === 'error')
    return 'var(--rose)'
  if (eventType.includes('subagent')) return 'var(--violet)'
  if (eventType === 'turn_complete') return 'var(--emerald)'
  return 'var(--accent-primary)'
}
</script>

<template>
  <div class="workbench-shell">
    <!-- ===================================================================== -->
    <!-- 顶部全局导航栏 (Global Topbar: Brand + Mode + ⌘K + Theme + 5-Skin + User) -->
    <!-- ===================================================================== -->
    <header class="topbar">
      <div class="brand-group">
        <div class="brand-heading">
          <div class="brand-logo" aria-hidden="true">
            <svg
              class="ui-icon ui-icon--lg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polygon points="12 2 21 7 21 17 12 22 3 17 3 7 12 2" />
              <polyline points="3.3 7.2 12 12.2 20.7 7.2" />
              <line x1="12" y1="22" x2="12" y2="12.2" />
            </svg>
          </div>
          <span
            class="agent-orb agent-orb--sm"
            :data-state="agentOrbState"
            :title="agentOrbLabel"
          ></span>
          <h1 class="brand-title">PyHarness</h1>
          <span class="version-pill">{{ displayVersion }}</span>
        </div>

        <!-- 弹性模式切换器 -->
        <nav class="mode-switcher" aria-label="Workbench Mode">
          <button
            type="button"
            class="mode-btn"
            :class="{ active: appView === 'chat' }"
            @click="switchAppView('chat')"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
            <span>对话工作台</span>
          </button>
          <button
            type="button"
            class="mode-btn"
            :class="{ active: appView === 'admin' }"
            @click="switchAppView('admin')"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="3" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="14" width="7" height="7" rx="1.5" />
              <rect x="3" y="14" width="7" height="7" rx="1.5" />
            </svg>
            <span>企业管理台</span>
            <span v-if="totalPendingApprovals > 0" class="mode-badge">
              {{ totalPendingApprovals }}
            </span>
          </button>
        </nav>
      </div>

      <div class="controls-group">
        <!-- ⌘K 全局命令面板入口 -->
        <button
          type="button"
          class="cmdk-trigger"
          title="打开全局命令面板 (Ctrl+K / ⌘K)"
          @click="openCmdk()"
        >
          <svg
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <span class="cmdk-trigger-label">搜索或跳转</span>
          <kbd class="kbd-chip">⌘K</kbd>
        </button>

        <!-- 3态明暗主题切换器 (Light / Dark / Auto) -->
        <div class="theme-segmented" role="group" aria-label="明暗主题切换">
          <button
            type="button"
            class="theme-seg-btn"
            :class="{ active: themePref === 'light' }"
            title="浅色模式 (Light)"
            @click="setThemePref('light', $event)"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2" />
              <path d="M12 20v2" />
              <path d="m4.93 4.93 1.41 1.41" />
              <path d="m17.66 17.66 1.41 1.41" />
              <path d="M2 12h2" />
              <path d="M20 12h2" />
              <path d="m6.34 17.66-1.41 1.41" />
              <path d="m19.07 4.93-1.41 1.41" />
            </svg>
          </button>
          <button
            type="button"
            class="theme-seg-btn"
            :class="{ active: themePref === 'dark' }"
            title="深色模式 (Dark)"
            @click="setThemePref('dark', $event)"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
            </svg>
          </button>
          <button
            type="button"
            class="theme-seg-btn"
            :class="{ active: themePref === 'system' }"
            title="跟随系统 (Auto)"
            @click="setThemePref('system', $event)"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="2" y="3" width="20" height="14" rx="2" />
              <line x1="8" y1="21" x2="16" y2="21" />
              <line x1="12" y1="17" x2="12" y2="21" />
            </svg>
          </button>
        </div>

        <!-- 5-Skin StyleKit 下拉选择器 -->
        <div ref="styleMenuRef" class="stylekit-wrap">
          <button
            type="button"
            class="stylekit-trigger"
            :aria-expanded="showStyleMenu"
            title="切换五款高定皮肤风格"
            @click.stop="showStyleMenu = !showStyleMenu"
          >
            <span class="swatch-trio" aria-hidden="true">
              <span
                v-for="(hex, sIdx) in currentStyleOption.swatches"
                :key="sIdx"
                class="swatch-dot"
                :style="{ backgroundColor: hex }"
              ></span>
            </span>
            <span class="stylekit-name">{{ currentStyleOption.name }}</span>
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>

          <div v-if="showStyleMenu" class="stylekit-menu" role="menu">
            <div class="stylekit-menu-head">
              <span>StyleKit 视觉风格</span>
              <span class="stylekit-menu-mode">{{ resolvedTheme === 'dark' ? '暗色' : '浅色' }}</span>
            </div>
            <button
              v-for="skin in STYLE_PRESETS"
              :key="skin.id"
              type="button"
              class="stylekit-option"
              :class="{ active: stylePreset === skin.id }"
              role="menuitem"
              @click="setStylePreset(skin.id)"
            >
              <span class="swatch-trio swatch-trio--lg" aria-hidden="true">
                <span
                  v-for="(hex, hIdx) in skin.swatches"
                  :key="hIdx"
                  class="swatch-dot"
                  :style="{ backgroundColor: hex }"
                ></span>
              </span>
              <span class="stylekit-option-text">
                <strong>{{ skin.name }}</strong>
                <span>{{ skin.tagline }}</span>
              </span>
              <svg
                v-if="stylePreset === skin.id"
                class="ui-icon ui-icon--sm stylekit-check"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2.1"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <polyline points="20 6 9 17 4 12" />
              </svg>
            </button>
          </div>
        </div>

        <!-- 用户身份徽章 & 登录/切号入口 -->
        <button
          type="button"
          class="user-badge-btn"
          title="点击登录、切换演示账号或设置 Bearer JWT / API-Key"
          @click="openAuthModal()"
        >
          <span class="user-avatar" aria-hidden="true">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
          </span>
          <span class="user-info">
            <strong>{{ currentUser?.user_id || '未认证' }}</strong>
            <span class="user-meta">
              {{ currentUser ? `${currentUser.tenant_id} · ${currentUser.roles.join(',')}` : '点击登录' }}
            </span>
          </span>
          <span class="user-switch-tag">切号</span>
        </button>
      </div>
    </header>

    <!-- 对话会话与分支工具条（对话视图显示，保持顶部栏极简清爽） -->
    <div v-if="appView === 'chat'" class="chat-subbar">
      <div class="subbar-left">
        <span class="session-pill" title="Current active session & latest SSE sequence">
          <span class="orb-status-text">{{ agentOrbLabel }}</span>
          <span class="pill-divider"></span>
          <code>{{ sessionId }}</code>
          <span class="seq-badge">seq #{{ lastSeq }}</span>
        </span>

        <div class="branch-switcher">
          <svg
            class="ui-icon ui-icon--sm branch-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <line x1="6" y1="3" x2="6" y2="15" />
            <circle cx="18" cy="6" r="3" />
            <circle cx="6" cy="18" r="3" />
            <path d="M18 9a9 9 0 0 1-9 9" />
          </svg>
          <select
            class="branch-select"
            :value="activeBranch"
            :disabled="isRunning"
            title="切换会话分支"
            @change="handleBranchChange"
          >
            <option v-for="b in branches" :key="b.branch_name" :value="b.branch_name">
              {{ b.branch_name }} ({{ b.event_count }})
            </option>
          </select>
          <button
            type="button"
            class="btn btn-slate btn-sm"
            :disabled="isRunning"
            title="创建新会话分支"
            @click="showBranchInput = !showBranchInput"
          >
            + 分支
          </button>
          <template v-if="showBranchInput">
            <input
              v-model="newBranchInput"
              class="branch-input"
              placeholder="分支名称..."
              @keyup.enter="handleCreateBranch()"
            />
            <button
              type="button"
              class="btn btn-indigo btn-sm"
              :disabled="isRunning || !newBranchInput.trim()"
              @click="handleCreateBranch()"
            >
              创建
            </button>
          </template>
          <button
            type="button"
            class="btn btn-slate btn-sm"
            :disabled="isRunning"
            title="刷新分支树"
            @click="fetchSessionTree()"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M21 12a9 9 0 1 1-2.64-6.36" />
              <polyline points="21 3 21 9 15 9" />
            </svg>
            <span>树</span>
          </button>
        </div>
      </div>

      <div class="subbar-right">
        <button
          type="button"
          class="btn btn-slate btn-sm"
          :disabled="isRunning"
          @click="forkSession()"
        >
          <svg
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <circle cx="12" cy="18" r="3" />
            <circle cx="6" cy="6" r="3" />
            <circle cx="18" cy="6" r="3" />
            <path d="M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9" />
            <path d="M12 12v3" />
          </svg>
          <span>Fork 分叉</span>
        </button>
        <button
          type="button"
          class="btn btn-slate btn-sm"
          :disabled="isRunning"
          @click="reconnectStream()"
        >
          <svg
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M5 12.55a11 11 0 0 1 14.08 0" />
            <path d="M1.42 9a16 16 0 0 1 21.16 0" />
            <path d="M8.53 16.11a6 6 0 0 1 6.95 0" />
            <line x1="12" y1="20" x2="12.01" y2="20" />
          </svg>
          <span>断线重连</span>
        </button>
        <button type="button" class="btn btn-indigo btn-sm" @click="verifyAuditChain()">
          <svg
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <polyline points="9 12 11 14 15 10" />
          </svg>
          <span>审计验签</span>
        </button>
      </div>
    </div>

    <!-- SHA-256 审计链验签结果栏 -->
    <div
      v-if="auditVerification"
      class="audit-banner"
      :class="auditVerification.valid ? 'audit-valid' : 'audit-invalid'"
    >
      <svg
        v-if="auditVerification.valid"
        class="ui-icon"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
        <polyline points="22 4 12 14.01 9 11.01" />
      </svg>
      <svg
        v-else
        class="ui-icon"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <circle cx="12" cy="12" r="10" />
        <line x1="15" y1="9" x2="9" y2="15" />
        <line x1="9" y1="9" x2="15" y2="15" />
      </svg>
      <strong>
        {{ auditVerification.valid ? 'SHA-256 审计哈希链验签通过' : 'SHA-256 审计哈希链验签失败' }}
      </strong>
      <span>（已校验 {{ auditVerification.event_count }} 条事件）— {{ auditVerification.detail }}</span>
    </div>

    <!-- ===================================================================== -->
    <!-- 视图 1：对话工作台 (Chat Workbench)                                    -->
    <!-- ===================================================================== -->
    <div
      v-if="appView === 'chat'"
      class="chat-layout"
      :class="{ 'sessions-collapsed': sessionSidebarCollapsed }"
    >
      <!-- 左侧：可折叠多会话列表侧栏 -->
      <aside class="panel sessions-sidebar">
        <div class="sessions-head">
          <strong v-if="!sessionSidebarCollapsed" class="sessions-title">会话列表</strong>
          <button
            type="button"
            class="btn btn-slate btn-icon"
            :title="sessionSidebarCollapsed ? '展开会话侧栏' : '折叠会话侧栏'"
            @click="sessionSidebarCollapsed = !sessionSidebarCollapsed"
          >
            <svg
              v-if="sessionSidebarCollapsed"
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="9 18 15 12 9 6" />
            </svg>
            <svg
              v-else
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="15 18 9 12 15 6" />
            </svg>
          </button>
        </div>

        <template v-if="!sessionSidebarCollapsed">
          <button
            type="button"
            class="btn btn-primary new-session-btn"
            :disabled="isRunning"
            @click="handleCreateNewSession()"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            <span>新对话</span>
          </button>

          <div class="session-search-row">
            <input
              v-model="sessionSearch"
              class="session-search-input"
              placeholder="搜索会话标题或 ID..."
              @input="handleSessionSearch()"
              @keyup.enter="handleSessionSearch()"
            />
          </div>

          <div class="sessions-list">
            <div v-if="!sessions.length" class="empty-hint">
              暂无历史会话，发送首条消息后将自动持久化。
            </div>

            <div
              v-for="s in sessions"
              :key="s.session_id"
              class="session-item"
              :class="{ active: s.session_id === sessionId }"
              @click="selectSession(s.session_id)"
            >
              <template v-if="editingSessionId === s.session_id">
                <div class="session-edit-row" @click.stop>
                  <input
                    v-model="editingSessionTitle"
                    class="session-rename-input"
                    @keyup.enter="submitRenameSession(s.session_id)"
                    @keyup.esc="cancelRenameSession()"
                  />
                  <button
                    type="button"
                    class="btn btn-green btn-xs"
                    @click="submitRenameSession(s.session_id)"
                  >
                    ✓
                  </button>
                  <button
                    type="button"
                    class="btn btn-slate btn-xs"
                    @click="cancelRenameSession()"
                  >
                    ✕
                  </button>
                </div>
              </template>
              <template v-else>
                <div class="session-item-top">
                  <span class="session-item-title" :title="s.title || s.session_id">
                    {{ s.title || s.session_id }}
                  </span>
                  <div class="session-item-actions" @click.stop>
                    <button
                      type="button"
                      class="icon-btn"
                      title="重命名会话"
                      @click="startRenameSession(s.session_id, s.title)"
                    >
                      <svg
                        class="ui-icon ui-icon--sm"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.85"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      >
                        <path d="M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" />
                      </svg>
                    </button>
                    <button
                      type="button"
                      class="icon-btn icon-btn-danger"
                      :disabled="isRunning"
                      title="删除会话"
                      @click="handleDeleteSession(s.session_id)"
                    >
                      <svg
                        class="ui-icon ui-icon--sm"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.85"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      >
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />
                        <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                      </svg>
                    </button>
                  </div>
                </div>
                <div class="session-item-meta">
                  <span class="session-branch-tag">
                    <svg
                      class="ui-icon ui-icon--sm"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.85"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    >
                      <line x1="6" y1="3" x2="6" y2="15" />
                      <circle cx="18" cy="6" r="3" />
                      <circle cx="6" cy="18" r="3" />
                      <path d="M18 9a9 9 0 0 1-9 9" />
                    </svg>
                    {{ s.active_branch }}
                  </span>
                  <span>{{ s.event_count }} ev</span>
                  <span>{{ formatTimestamp(s.updated_at_ms) }}</span>
                </div>
              </template>
            </div>
          </div>
        </template>
      </aside>

      <!-- 中央：多轮对话、策略告警、子代理、产物与审批主面板 -->
      <section class="panel main-panel">
        <!-- 对话开始后保留精简快捷场景胶囊栏 -->
        <div v-if="chatMessages.length || answerText" class="presets-bar">
          <button
            v-for="p in presets"
            :key="p"
            type="button"
            class="preset-btn"
            :disabled="isRunning"
            @click="submit(p)"
          >
            {{ p }}
          </button>
        </div>

        <!-- 激活 Skills 徽章 -->
        <div v-if="activeSkills.length" class="skills-row">
          <span class="row-label">Activated Skills:</span>
          <span v-for="sk in activeSkills" :key="sk" class="skill-chip">{{ sk }}</span>
        </div>

        <!-- Mid-Turn Steering / Follow-Up 通知条 -->
        <div v-if="steeringNotices.length" class="steering-row">
          <span v-for="(notice, idx) in steeringNotices" :key="idx" class="steering-pill">
            {{ notice }}
          </span>
        </div>

        <!-- Offloaded Artifacts 产物芯片条 -->
        <div v-if="artifacts.length" class="artifacts-row">
          <span class="row-label">Artifacts:</span>
          <button
            v-for="art in artifacts"
            :key="art.artifact_id"
            type="button"
            class="artifact-chip"
            :class="{ active: selectedArtifact?.artifact_id === art.artifact_id }"
            :title="art.preview || art.artifact_id"
            @click="inspectArtifact(art.artifact_id)"
          >
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z" />
              <path d="m3.3 7 8.7 5 8.7-5" />
              <path d="M12 22V12" />
            </svg>
            <span>{{ art.tool_name }} ({{ art.char_count }} chars)</span>
          </button>
        </div>

        <!-- 内联可展开 Artifact Inspector 查看面板 -->
        <div v-if="selectedArtifact" class="artifact-inspector">
          <div class="artifact-inspector-head">
            <div class="artifact-meta">
              <strong class="inline-label">
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z" />
                  <path d="m3.3 7 8.7 5 8.7-5" />
                  <path d="M12 22V12" />
                </svg>
                {{ selectedArtifact.tool_name }}
              </strong>
              <code class="artifact-id">{{ selectedArtifact.artifact_id }}</code>
              <span class="artifact-chars">
                {{ selectedArtifact.total_chars }} chars
                <template v-if="selectedArtifact.has_more">
                  （仅显示前 {{ selectedArtifact.limit }} 字符）
                </template>
              </span>
            </div>
            <button type="button" class="btn btn-slate btn-sm" @click="closeArtifactViewer()">
              关闭
            </button>
          </div>
          <pre class="code-block artifact-content">{{ selectedArtifact.content }}</pre>
        </div>

        <!-- Policy / Security Alert 横幅 -->
        <div v-if="policyAlerts.length" class="alerts-stack">
          <div v-for="(alert, idx) in policyAlerts" :key="idx" class="alert-banner">
            <span class="inline-label">
              <svg
                class="ui-icon ui-icon--sm"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="1.85"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              {{ alert }}
            </span>
          </div>
        </div>

        <!-- Subagent Delegation 委派徽章 -->
        <div v-if="subagentEvents.length" class="subagents-row">
          <div
            v-for="(sub, idx) in subagentEvents"
            :key="sub.subagent_session_id || idx"
            class="subagent-badge"
            :class="sub.status === 'running' ? 'sub-running' : 'sub-done'"
          >
            <div class="subagent-head">
              <strong class="inline-label">
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <rect x="4" y="4" width="16" height="16" rx="2" />
                  <rect x="9" y="9" width="6" height="6" />
                  <line x1="9" y1="1" x2="9" y2="4" />
                  <line x1="15" y1="1" x2="15" y2="4" />
                  <line x1="9" y1="20" x2="9" y2="23" />
                  <line x1="15" y1="20" x2="15" y2="23" />
                </svg>
                Subagent: {{ sub.profile || 'worker' }}
              </strong>
              <span class="sub-tag">{{ sub.mode || 'one_shot' }}</span>
              <span class="sub-tag">depth {{ sub.depth ?? 1 }}</span>
              <span class="sub-status">{{ sub.status || 'completed' }}</span>
            </div>
            <div class="subagent-meta">
              <span v-if="sub.steps !== undefined">steps={{ sub.steps }}</span>
              <span v-if="sub.usage_tokens !== undefined">tokens={{ sub.usage_tokens }}</span>
              <span v-if="sub.subagent_session_id">id={{ sub.subagent_session_id }}</span>
            </div>
            <div v-if="sub.summary || sub.task" class="subagent-text">
              {{ sub.summary || sub.task }}
            </div>
          </div>
        </div>

        <!-- 可折叠 Thinking / Planning 步骤 -->
        <details v-if="reasoningSteps.length" open class="thinking-box">
          <summary class="thinking-summary">
            Thinking / Planning Steps ({{ reasoningSteps.length }})
          </summary>
          <ul class="thinking-list">
            <li v-for="(s, idx) in reasoningSteps" :key="idx">{{ s }}</li>
          </ul>
        </details>

        <!-- Human-in-the-Loop 高危操作内联审批卡片 -->
        <div v-if="pendingApproval" class="approval-card">
          <div class="approval-title inline-label">
            <svg
              class="ui-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" />
              <line x1="12" y1="9" x2="12" y2="13" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
            高危操作待人工审批：{{ pendingApproval.tool_name }}
          </div>
          <div class="approval-reason">{{ pendingApproval.reason }}</div>
          <pre class="code-block">{{ JSON.stringify(pendingApproval.arguments, null, 2) }}</pre>
          <div class="action-row">
            <button
              type="button"
              class="btn btn-green"
              @click="resolveApproval(true, 'Approved in UI')"
            >
              批准执行
            </button>
            <button
              type="button"
              class="btn btn-red"
              @click="resolveApproval(false, 'Rejected by operator')"
            >
              拒绝拦截
            </button>
          </div>
        </div>

        <!-- Interactive Clarification 交互式澄清卡片 -->
        <div v-if="pendingQuestion" class="question-card">
          <div class="question-title inline-label">
            <svg
              class="ui-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10" />
              <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
            Agent 请求业务澄清：{{ pendingQuestion.question }}
          </div>
          <div v-if="pendingQuestion.options.length" class="question-options">
            <button
              v-for="opt in pendingQuestion.options"
              :key="opt.id"
              type="button"
              class="option-pill"
              :class="{ selected: selectedQuestionOptions.includes(opt.id) }"
              @click="toggleQuestionOption(opt.id)"
            >
              <span class="option-label">{{ opt.label }}</span>
              <span v-if="opt.description" class="option-desc">{{ opt.description }}</span>
            </button>
          </div>
          <div
            v-if="pendingQuestion.multi_select && pendingQuestion.options.length"
            class="question-hint"
          >
            支持多选（已选 {{ selectedQuestionOptions.length }} 项）
          </div>
          <input
            v-if="pendingQuestion.allow_free_text"
            v-model="questionFreeText"
            class="question-input"
            placeholder="补充说明或自由输入回答..."
            @keyup.enter="handleAnswerQuestion()"
          />
          <div class="action-row">
            <button
              type="button"
              class="btn btn-cyan"
              :disabled="!selectedQuestionOptions.length && !questionFreeText.trim()"
              @click="handleAnswerQuestion()"
            >
              提交澄清回答
            </button>
          </div>
        </div>

        <!-- 多轮对话主区域 / 非对称 Bento 欢迎工作室 -->
        <main class="answer-box chat-feed">
          <template v-if="chatMessages.length">
            <div
              v-for="(msg, idx) in chatMessages"
              :key="idx"
              class="chat-bubble"
              :class="`bubble-${msg.role}`"
            >
              <div class="bubble-role">
                {{
                  msg.role === 'user'
                    ? '你'
                    : msg.role === 'assistant'
                      ? 'PyHarness Agent'
                      : '系统上下文摘要'
                }}
              </div>
              <div
                v-if="msg.content"
                class="bubble-body"
                v-html="renderSimpleMarkdown(msg.content)"
              ></div>
              <div v-else-if="isRunning && msg.role === 'assistant'" class="bubble-typing">
                正在推理并调度受控工具链...
              </div>
            </div>
          </template>
          <div v-else-if="answerText" class="chat-bubble bubble-assistant">
            <div class="bubble-role">PyHarness Agent</div>
            <div class="bubble-body" v-html="renderSimpleMarkdown(answerText)"></div>
          </div>

          <!-- 非对称 Bento Welcome Studio -->
          <div v-else class="bento-studio">
            <div class="studio-hero">
              <div class="studio-orb-wrap">
                <span
                  class="agent-orb agent-orb--lg"
                  :data-state="agentOrbState"
                  :title="agentOrbLabel"
                ></span>
              </div>
              <div class="studio-hero-copy">
                <div class="studio-eyebrow">
                  <span class="eyebrow-dot"></span>
                  <span>PyHarness {{ displayVersion }} · {{ agentOrbLabel }}</span>
                </div>
                <h2 class="studio-title">企业级 Agent 双工作台指挥室</h2>
                <p class="studio-desc">
                  集 Hybrid RAG 知识检索、SQL/Python 沙箱、多子代理协同、四眼人工审批与 SHA-256
                  防篡改审计于一体。选择下方场景即刻启动，或按 <kbd class="kbd-chip">⌘K</kbd> 全局跳转。
                </p>
                <div class="studio-hero-actions">
                  <button
                    type="button"
                    class="btn btn-primary"
                    :disabled="uploadBusy"
                    @click="triggerChatFileUpload()"
                  >
                    <svg
                      class="ui-icon ui-icon--sm"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.85"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    >
                      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                      <polyline points="17 8 12 3 7 8" />
                      <line x1="12" y1="3" x2="12" y2="15" />
                    </svg>
                    <span>上传文档入库</span>
                  </button>
                  <button type="button" class="btn btn-slate" @click="openCmdk()">
                    <svg
                      class="ui-icon ui-icon--sm"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.85"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    >
                      <circle cx="11" cy="11" r="8" />
                      <line x1="21" y1="21" x2="16.65" y2="16.65" />
                    </svg>
                    <span>打开命令面板</span>
                  </button>
                </div>
              </div>
            </div>

            <div class="bento-grid">
              <button
                v-for="card in PRESET_CARDS"
                :key="card.id"
                type="button"
                class="spotlight-card bento-preset-card"
                :class="[`bento-tint-${card.tint}`, card.spanClass]"
                :disabled="isRunning"
                @mousemove="handleSpotlightMove"
                @click="submit(card.prompt)"
              >
                <div class="bento-card-top">
                  <span class="bento-tag" :class="`bento-tag-${card.tint}`">{{ card.tag }}</span>
                  <svg
                    class="ui-icon ui-icon--sm bento-arrow"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.85"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <line x1="7" y1="17" x2="17" y2="7" />
                    <polyline points="7 7 17 7 17 17" />
                  </svg>
                </div>
                <strong class="bento-card-title">{{ card.title }}</strong>
                <p class="bento-card-desc">{{ card.desc }}</p>
                <span class="bento-card-prompt">{{ card.prompt }}</span>
              </button>
            </div>
          </div>
        </main>

        <!-- 文档上传成功提示条 -->
        <div v-if="uploadNotice" class="success-banner">
          <span class="inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
            </svg>
            {{ uploadNotice }}
          </span>
          <button type="button" class="btn btn-slate btn-xs" @click="uploadNotice = ''">关闭</button>
        </div>

        <!-- 流光环绕输入与上传/发送/纠偏/追加/停止控制栏 -->
        <footer class="composer-box" :class="{ 'is-streaming': isRunning }">
          <div class="composer-box-inner">
            <input
              ref="chatFileInput"
              type="file"
              class="hidden-file-input"
              accept=".md,.markdown,.txt,.log,.csv,.json,.docx,.xlsx,.pdf"
              @change="handleChatFileChange"
            />
            <button
              type="button"
              class="btn btn-slate"
              :disabled="uploadBusy"
              title="上传企业文档并自动解析入库到知识库"
              @click="triggerChatFileUpload()"
            >
              <svg
                class="ui-icon ui-icon--sm"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="1.85"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
              <span>{{ uploadBusy ? '上传中...' : '上传文档' }}</span>
            </button>
            <input
              v-model="input"
              class="composer-input composer-input--borderless"
              :placeholder="
                isRunning
                  ? '运行中：输入指令可点击「纠偏」立即转向，或「追加」轮后自动执行...'
                  : '输入业务问题、SQL 分析指令或安全审计需求...'
              "
              @keyup.enter="handleComposerEnter()"
            />
            <button v-if="!isRunning" type="button" class="btn btn-primary" @click="submit()">
              <span>发送</span>
              <svg
                class="ui-icon ui-icon--sm"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
            <template v-else>
              <button
                type="button"
                class="btn btn-amber"
                :disabled="!input.trim()"
                title="立即中断当前执行计划并按新指令纠偏"
                @click="handleSteer()"
              >
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                </svg>
                <span>纠偏</span>
              </button>
              <button
                type="button"
                class="btn btn-indigo"
                :disabled="!input.trim()"
                title="排队等待本轮完成后自动执行追加任务"
                @click="handleFollowup()"
              >
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <polyline points="22 12 16 12 14 15 10 15 8 12 2 12" />
                  <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
                </svg>
                <span>追加</span>
              </button>
              <button type="button" class="btn btn-red" @click="cancelTurn()">
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
                <span>停止</span>
              </button>
            </template>
          </div>
        </footer>
      </section>

      <!-- 右侧：Event Waterfall 与 主管审批收件箱 (Inbox) 双标签侧栏 -->
      <aside class="panel sidebar-panel">
        <div class="tabs-bar">
          <button
            type="button"
            class="tab-btn"
            :class="{ active: sidebarTab === 'waterfall' }"
            @click="switchTab('waterfall')"
          >
            Event Waterfall ({{ events.length }})
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: sidebarTab === 'inbox' }"
            @click="switchTab('inbox')"
          >
            审批收件箱
            <span v-if="approvalInbox.length" class="inbox-count">{{ approvalInbox.length }}</span>
          </button>
        </div>

        <!-- Tab 1: Event Waterfall -->
        <div v-if="sidebarTab === 'waterfall'" class="tab-body">
          <div v-if="lastTurnUsage" class="usage-card">
            Tokens: Prompt={{ lastTurnUsage.prompt_tokens }} / Completion={{
              lastTurnUsage.completion_tokens
            }}
            <span v-if="lastTurnUsage.prompt_cache_hit_tokens">
              / Cache={{ lastTurnUsage.prompt_cache_hit_tokens }}
            </span>
            | Est. Cost=${{ lastTurnUsage.estimated_cost_usd }}
          </div>

          <div v-if="!events.length" class="empty-hint">
            暂无事件流。发送消息或点击「断线重连」后，此处将实时展示 Event Journal 瀑布流。
          </div>

          <div
            v-for="ev in events"
            :key="ev.id"
            class="event-card"
            :style="{ borderLeftColor: eventAccent(ev.eventType) }"
          >
            <div class="event-header">
              <strong>
                {{ ev.eventType }}
                <span v-if="ev.seq !== undefined" class="ev-seq">#{{ ev.seq }}</span>
              </strong>
              <span>{{ ev.timestamp }}</span>
            </div>
            <pre class="event-payload">{{ JSON.stringify(ev.payload).slice(0, 260) }}</pre>
          </div>
        </div>

        <!-- Tab 2: 主管审批收件箱 (跨用户 SoD 复核) -->
        <div v-else class="tab-body">
          <div class="inbox-toolbar">
            <span class="inbox-hint">
              租户级待审队列（支持通过右上角切号切换主管进行跨用户 SoD 审批）
            </span>
            <button type="button" class="btn btn-slate btn-sm" @click="fetchApprovalInbox()">
              刷新 Inbox
            </button>
          </div>

          <div v-if="!approvalInbox.length" class="empty-hint">
            当前无待审批的高危工具请求。
          </div>

          <div v-for="item in approvalInbox" :key="item.approval_id" class="inbox-card">
            <div class="inbox-card-head">
              <strong>{{ item.tool_name }}</strong>
              <code class="inbox-id">{{ item.approval_id }}</code>
            </div>
            <div class="inbox-meta">
              <span v-if="item.session_id">Session: {{ item.session_id }}</span>
              <span v-if="item.requester_id || item.requester">
                Requester: {{ item.requester_id || item.requester }}
              </span>
            </div>
            <div class="approval-reason">{{ item.reason }}</div>
            <pre class="code-block">{{ JSON.stringify(item.arguments, null, 2) }}</pre>
            <input
              v-model="inboxNotes[item.approval_id]"
              class="note-input"
              placeholder="审批意见（可选）..."
            />
            <div class="action-row">
              <button
                type="button"
                class="btn btn-green btn-sm"
                @click="handleInboxAction(item.approval_id, true)"
              >
                批准 (Approve)
              </button>
              <button
                type="button"
                class="btn btn-red btn-sm"
                @click="handleInboxAction(item.approval_id, false)"
              >
                拒绝 (Reject)
              </button>
            </div>
          </div>
        </div>
      </aside>
    </div>

    <!-- ===================================================================== -->
    <!-- 视图 2：企业管理台 (Enterprise Admin Console)                          -->
    <!-- ===================================================================== -->
    <div v-else class="admin-shell">
      <div class="admin-tabs-bar">
        <button
          v-for="tab in visibleAdminTabs"
          :key="tab.id"
          type="button"
          class="admin-tab-btn"
          :class="{ active: adminTab === tab.id }"
          @click="switchAdminTab(tab.id)"
        >
          <svg
            v-if="tab.id === 'overview'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <line x1="18" y1="20" x2="18" y2="10" />
            <line x1="12" y1="20" x2="12" y2="4" />
            <line x1="6" y1="20" x2="6" y2="14" />
          </svg>
          <svg
            v-else-if="tab.id === 'knowledge'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
            <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
          </svg>
          <svg
            v-else-if="tab.id === 'skills'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="m2 17 10 5 10-5" />
            <path d="m2 12 10 5 10-5" />
          </svg>
          <svg
            v-else-if="tab.id === 'security'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          </svg>
          <svg
            v-else-if="tab.id === 'memories'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <ellipse cx="12" cy="5" rx="9" ry="3" />
            <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
            <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
          </svg>
          <svg
            v-else-if="tab.id === 'tasks'"
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <circle cx="12" cy="12" r="10" />
            <polyline points="12 6 12 12 16 14" />
          </svg>
          <svg
            v-else
            class="ui-icon ui-icon--sm"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M12 22v-5" />
            <path d="M9 8V2" />
            <path d="M15 8V2" />
            <path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z" />
          </svg>
          <span>{{ tab.label }}</span>
        </button>
      </div>

      <!-- 管理台全局告警提示 -->
      <div v-if="policyAlerts.length" class="alerts-stack">
        <div
          v-for="(alert, idx) in policyAlerts"
          :key="idx"
          class="alert-banner alert-banner-row"
        >
          <span class="inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            {{ alert }}
          </span>
          <button
            v-if="idx === 0"
            type="button"
            class="btn btn-slate btn-xs"
            @click="policyAlerts = []"
          >
            清空提示
          </button>
        </div>
      </div>

      <!-- Admin Tab 1: 总览 & FinOps (Bento Dashboard) -->
      <section v-if="adminTab === 'overview'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">平台运行总览 &amp; FinOps 成本归因</h2>
            <p class="admin-sub">
              实时观测多租户会话、知识库索引、Skill/工具生态、安全治理与 Token/USD 成本消耗
            </p>
          </div>
          <button type="button" class="btn btn-indigo" @click="fetchAdminOverview()">
            ↻ 刷新总览
          </button>
        </div>

        <template v-if="adminOverview">
          <div class="kpi-grid">
            <div
              class="spotlight-card bento-tint-1 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">会话总数</span>
              <strong class="kpi-val">{{ adminOverview.sessions_count }}</strong>
              <span class="kpi-foot">Active Sessions</span>
            </div>
            <div
              class="spotlight-card bento-tint-2 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">知识库文档</span>
              <strong class="kpi-val">{{ adminOverview.documents_count }}</strong>
              <span class="kpi-foot">Hybrid RAG Docs</span>
            </div>
            <div
              class="spotlight-card bento-tint-4 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">已挂载 Tools</span>
              <strong class="kpi-val">{{ adminOverview.tools_count }}</strong>
              <span class="kpi-foot">Governed Tools</span>
            </div>
            <div
              class="spotlight-card bento-tint-1 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">已加载 Skills</span>
              <strong class="kpi-val">{{ adminOverview.skills_count }}</strong>
              <span class="kpi-foot">SKILL.md Modules</span>
            </div>
            <div
              class="spotlight-card bento-tint-3 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">待审批请求</span>
              <strong class="kpi-val kpi-amber">{{ adminOverview.pending_approvals_count }}</strong>
              <span class="kpi-foot">Four-Eyes Queue</span>
            </div>
            <div
              class="spotlight-card bento-tint-2 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">定时任务</span>
              <strong class="kpi-val">{{ adminOverview.scheduled_tasks_count }}</strong>
              <span class="kpi-foot">Cron / Interval</span>
            </div>
            <div
              class="spotlight-card bento-tint-4 kpi-card"
              @mousemove="handleSpotlightMove"
            >
              <span class="kpi-label">凭证中继目标</span>
              <strong class="kpi-val">{{ adminOverview.credential_targets_count }}</strong>
              <span class="kpi-foot">Vault Relays</span>
            </div>
          </div>

          <div class="admin-two-col">
            <div class="spotlight-card sub-card" @mousemove="handleSpotlightMove">
              <h3 class="sub-card-title">运行时引擎与治理基座</h3>
              <dl class="kv-grid">
                <dt>版本 / Profile</dt>
                <dd>{{ adminOverview.version }} / {{ adminOverview.profile }}</dd>
                <dt>认证模式</dt>
                <dd>{{ adminOverview.auth_mode }}</dd>
                <dt>四眼审批 (SoD)</dt>
                <dd>{{ adminOverview.enforce_four_eyes ? '强制开启' : '开发宽松模式' }}</dd>
                <dt>事件日志后端</dt>
                <dd>{{ adminOverview.journal_backend }}</dd>
                <dt>产物存储 Seam</dt>
                <dd>{{ adminOverview.artifact_store }}</dd>
                <dt>向量检索引擎</dt>
                <dd>{{ adminOverview.vector_store }}</dd>
                <dt>代码沙箱 Provider</dt>
                <dd>{{ adminOverview.sandbox_provider }}</dd>
              </dl>
              <div class="chips-wrap">
                <span
                  v-for="plg in adminOverview.mounted_plugins"
                  :key="plg"
                  class="skill-chip"
                >
                  {{ plg }}
                </span>
              </div>
            </div>

            <div class="spotlight-card sub-card" @mousemove="handleSpotlightMove">
              <h3 class="sub-card-title">
                FinOps Token &amp; USD 消耗统计（{{ adminOverview.usage_summary?.date || '今日' }}）
              </h3>
              <div class="finops-metrics">
                <div class="finops-stat">
                  <span>总 Tokens</span>
                  <strong>{{ adminOverview.usage_summary?.total_tokens ?? 0 }}</strong>
                </div>
                <div class="finops-stat">
                  <span>Prompt / Completion</span>
                  <strong>
                    {{ adminOverview.usage_summary?.total_prompt_tokens ?? 0 }} /
                    {{ adminOverview.usage_summary?.total_completion_tokens ?? 0 }}
                  </strong>
                </div>
                <div class="finops-stat">
                  <span>估算成本 (USD)</span>
                  <strong class="kpi-green">
                    ${{ (adminOverview.usage_summary?.total_cost_usd ?? 0).toFixed(4) }}
                  </strong>
                </div>
                <div class="finops-stat">
                  <span>RPM 限流阈值</span>
                  <strong>{{ adminOverview.usage_summary?.rpm_limit ?? '—' }}/min</strong>
                </div>
              </div>

              <div class="table-scroll">
                <table v-if="departmentUsageEntries.length" class="data-table">
                  <thead>
                    <tr>
                      <th>部门</th>
                      <th>Prompt</th>
                      <th>Completion</th>
                      <th>总 Tokens</th>
                      <th>成本 (USD)</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="row in departmentUsageEntries" :key="row.department">
                      <td>{{ row.department }}</td>
                      <td>{{ row.prompt_tokens }}</td>
                      <td>{{ row.completion_tokens }}</td>
                      <td>{{ row.tokens }}</td>
                      <td>${{ row.cost_usd.toFixed(4) }}</td>
                    </tr>
                  </tbody>
                </table>
                <div v-else class="empty-hint">今日暂无部门级 Token 计费记录。</div>
              </div>
            </div>
          </div>
        </template>
        <div v-else class="empty-hint">
          暂无总览数据（需要 <code>admin</code> 或 <code>auditor</code> 角色权限，可通过右上角切号登录 admin）。
        </div>
      </section>

      <!-- Admin Tab 2: 知识库管理 -->
      <section v-else-if="adminTab === 'knowledge'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">企业知识库文档管理 (Hybrid RAG)</h2>
            <p class="admin-sub">
              支持多格式企业文档解析入库（MD / TXT / CSV / JSON / DOCX / XLSX / PDF）与多租户 ACL 隔离
            </p>
          </div>
          <div class="admin-toolbar">
            <select v-model="uploadVisibility" class="branch-select" title="文档可见性">
              <option value="private">租户私有 (private)</option>
              <option value="public">全租户公开 (public，需 admin)</option>
            </select>
            <input
              ref="adminFileInput"
              type="file"
              class="hidden-file-input"
              accept=".md,.markdown,.txt,.log,.csv,.json,.docx,.xlsx,.pdf"
              @change="handleAdminFileChange"
            />
            <button
              type="button"
              class="btn btn-primary"
              :disabled="uploadBusy"
              @click="triggerAdminFileUpload()"
            >
              <svg
                class="ui-icon ui-icon--sm"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="1.85"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
              <span>{{ uploadBusy ? '解析入库中...' : '上传企业文档' }}</span>
            </button>
            <button type="button" class="btn btn-slate" @click="fetchKnowledgeDocs()">
              ↻ 刷新
            </button>
          </div>
        </div>

        <div v-if="uploadNotice" class="success-banner">
          <span class="inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
            </svg>
            {{ uploadNotice }}
          </span>
          <button type="button" class="btn btn-slate btn-xs" @click="uploadNotice = ''">关闭</button>
        </div>

        <div class="table-scroll">
          <table v-if="knowledgeDocs.length" class="data-table">
            <thead>
              <tr>
                <th>文档来源</th>
                <th>Doc ID</th>
                <th>可见性 / 租户</th>
                <th>父/子分块</th>
                <th>内容预览</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="doc in knowledgeDocs" :key="doc.doc_id">
                <td><strong>{{ doc.source }}</strong></td>
                <td><code>{{ doc.doc_id }}</code></td>
                <td>
                  <span class="status-pill" :class="doc.visibility === 'public' ? 'pill-green' : 'pill-blue'">
                    {{ doc.visibility }}
                  </span>
                  <span v-if="doc.tenant_id" class="muted-text"> {{ doc.tenant_id }}</span>
                </td>
                <td>{{ doc.parent_count }} / {{ doc.chunk_count }}</td>
                <td class="preview-cell">{{ doc.preview || '—' }}</td>
                <td>
                  <button
                    type="button"
                    class="btn btn-red btn-sm"
                    @click="deleteKnowledgeDoc(doc.doc_id)"
                  >
                    删除
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
          <div v-else class="empty-hint">当前租户视图下暂无已索引文档。</div>
        </div>
      </section>

      <!-- Admin Tab 3: Skill 治理 -->
      <section v-else-if="adminTab === 'skills'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">Skill 生命周期治理与就绪诊断</h2>
            <p class="admin-sub">
              检查每个 SKILL.md 依赖工具是否就绪，并热切换草稿 (draft) / 发布 (published) / 弃用 (deprecated) 状态
            </p>
          </div>
          <button type="button" class="btn btn-indigo" @click="fetchSkillReadiness()">
            ↻ 刷新诊断
          </button>
        </div>

        <div v-if="skillReadiness.length" class="cards-grid">
          <div v-for="sk in skillReadiness" :key="sk.skill_name" class="sub-card">
            <div class="skill-card-head">
              <strong class="inline-label">
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="M12 2L2 7l10 5 10-5-10-5z" />
                  <path d="m2 17 10 5 10-5" />
                  <path d="m2 12 10 5 10-5" />
                </svg>
                {{ sk.skill_name }}
              </strong>
              <div class="chips-wrap">
                <span class="status-pill" :class="sk.ready ? 'pill-green' : 'pill-red'">
                  {{ sk.ready ? 'Ready' : 'Not Ready' }}
                </span>
                <span
                  class="status-pill"
                  :class="
                    sk.status === 'published'
                      ? 'pill-blue'
                      : sk.status === 'draft'
                        ? 'pill-amber'
                        : 'pill-red'
                  "
                >
                  {{ sk.status }}
                </span>
              </div>
            </div>
            <div class="muted-text">累计触发次数：{{ sk.invocations ?? 0 }}</div>
            <div v-if="sk.declared_tools.length" class="chips-wrap">
              <span class="row-label">声明工具：</span>
              <span v-for="tool in sk.declared_tools" :key="tool" class="skill-chip">
                {{ tool }}
              </span>
            </div>
            <div v-if="sk.missing_tools.length" class="alert-banner">
              缺失工具：{{ sk.missing_tools.join(', ') }}
            </div>
            <ul v-if="sk.warnings.length" class="warning-list">
              <li v-for="(w, idx) in sk.warnings" :key="idx">{{ w }}</li>
            </ul>
            <div class="action-row">
              <button
                type="button"
                class="btn btn-green btn-sm"
                :disabled="sk.status === 'published'"
                @click="updateSkillStatus(sk.skill_name, 'published')"
              >
                发布 (published)
              </button>
              <button
                type="button"
                class="btn btn-amber btn-sm"
                :disabled="sk.status === 'draft'"
                @click="updateSkillStatus(sk.skill_name, 'draft')"
              >
                草稿 (draft)
              </button>
              <button
                type="button"
                class="btn btn-red btn-sm"
                :disabled="sk.status === 'deprecated'"
                @click="updateSkillStatus(sk.skill_name, 'deprecated')"
              >
                弃用 (deprecated)
              </button>
            </div>
          </div>
        </div>
        <div v-else class="empty-hint">暂未加载到 Skill 诊断信息。</div>
      </section>

      <!-- Admin Tab 4: 安全策略 & 审批 -->
      <section v-else-if="adminTab === 'security'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">安全策略引擎 (ACP)、话题守卫与租户审批队列</h2>
            <p class="admin-sub">
              查看实时生效的工具访问控制策略、Topic 准入拦截规则，并集中处理待审批高危操作
            </p>
          </div>
          <button
            type="button"
            class="btn btn-indigo"
            @click="loadAdminTabData('security')"
          >
            ↻ 刷新全部
          </button>
        </div>

        <div class="sub-card">
          <h3 class="sub-card-title">ACP 动态访问控制规则 ({{ policyRules.length }})</h3>
          <div class="table-scroll">
            <table v-if="policyRules.length" class="data-table">
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>模式</th>
                  <th>动作</th>
                  <th>作用工具</th>
                  <th>角色限制</th>
                  <th>说明 / 原因</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="rule in policyRules" :key="rule.id">
                  <td><code>{{ rule.id }}</code></td>
                  <td><span class="status-pill pill-slate">{{ rule.mode }}</span></td>
                  <td>
                    <span
                      class="status-pill"
                      :class="
                        rule.action === 'deny'
                          ? 'pill-red'
                          : rule.action === 'ask'
                            ? 'pill-amber'
                            : 'pill-green'
                      "
                    >
                      {{ rule.action }}
                    </span>
                  </td>
                  <td>{{ rule.tools.join(', ') || '*' }}</td>
                  <td>{{ rule.roles.length ? rule.roles.join(', ') : 'All' }}</td>
                  <td>{{ rule.reason || rule.description || '—' }}</td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-hint">当前无 ACP 策略规则或无权限查看。</div>
          </div>
        </div>

        <div class="sub-card">
          <h3 class="sub-card-title">Topic 话题准入守卫规则 ({{ topicRules.length }})</h3>
          <div class="table-scroll">
            <table v-if="topicRules.length" class="data-table">
              <thead>
                <tr>
                  <th>Rule ID</th>
                  <th>动作</th>
                  <th>关键词 / 正则</th>
                  <th>状态</th>
                  <th>说明</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="tr in topicRules" :key="tr.rule_id">
                  <td><code>{{ tr.rule_id }}</code></td>
                  <td>
                    <span
                      class="status-pill"
                      :class="tr.action === 'block' ? 'pill-red' : 'pill-amber'"
                    >
                      {{ tr.action }}
                    </span>
                  </td>
                  <td>
                    {{ tr.keywords.join(', ') }}
                    <code v-if="tr.regex"> /{{ tr.regex }}/</code>
                  </td>
                  <td>{{ tr.enabled ? '启用' : '停用' }}</td>
                  <td>{{ tr.reason || tr.redirect_message || '—' }}</td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-hint">当前未配置 Topic 话题拦截规则。</div>
          </div>
        </div>

        <div class="sub-card">
          <h3 class="sub-card-title">待处理四眼审批请求 ({{ approvalInbox.length }})</h3>
          <div v-if="!approvalInbox.length" class="empty-hint">当前无待审批的高危操作请求。</div>
          <div v-for="item in approvalInbox" :key="item.approval_id" class="inbox-card">
            <div class="inbox-card-head">
              <strong>{{ item.tool_name }}</strong>
              <code class="inbox-id">{{ item.approval_id }}</code>
            </div>
            <div class="inbox-meta">
              <span v-if="item.session_id">Session: {{ item.session_id }}</span>
              <span v-if="item.requester_id || item.requester">
                Requester: {{ item.requester_id || item.requester }}
              </span>
            </div>
            <div class="approval-reason">{{ item.reason }}</div>
            <pre class="code-block">{{ JSON.stringify(item.arguments, null, 2) }}</pre>
            <input
              v-model="inboxNotes[item.approval_id]"
              class="note-input"
              placeholder="审批意见（可选）..."
            />
            <div class="action-row">
              <button
                type="button"
                class="btn btn-green btn-sm"
                @click="handleInboxAction(item.approval_id, true)"
              >
                批准 (Approve)
              </button>
              <button
                type="button"
                class="btn btn-red btn-sm"
                @click="handleInboxAction(item.approval_id, false)"
              >
                拒绝 (Reject)
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Admin Tab 5: 长期记忆 -->
      <section v-else-if="adminTab === 'memories'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">跨会话长期记忆管理 (Project / Global Memory)</h2>
            <p class="admin-sub">管理面向项目或用户全局自动召回的持久业务事实与约束偏好</p>
          </div>
          <button type="button" class="btn btn-slate" @click="fetchMemories()">↻ 刷新</button>
        </div>

        <div class="admin-form-row">
          <input
            v-model="memoryInput"
            class="composer-input"
            placeholder="输入需要持久记住的业务规则、设备阈值或项目偏好..."
            @keyup.enter="handleCreateMemory()"
          />
          <select v-model="memoryScope" class="branch-select">
            <option value="project">项目级 (project)</option>
            <option value="global">全局级 (global)</option>
          </select>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="!memoryInput.trim()"
            @click="handleCreateMemory()"
          >
            保存记忆
          </button>
        </div>

        <div v-if="memories.length" class="cards-grid">
          <div v-for="mem in memories" :key="mem.memory_id" class="sub-card">
            <div class="skill-card-head">
              <div class="chips-wrap">
                <span
                  class="status-pill"
                  :class="mem.scope === 'global' ? 'pill-amber' : 'pill-blue'"
                >
                  {{ mem.scope }}
                </span>
                <span class="status-pill pill-slate">{{ mem.category }}</span>
                <code class="inbox-id">{{ mem.project_id }}</code>
              </div>
              <button
                type="button"
                class="btn btn-red btn-xs"
                @click="deleteMemory(mem.memory_id)"
              >
                删除
              </button>
            </div>
            <div class="memory-content">{{ mem.content }}</div>
            <div class="muted-text">
              ID: {{ mem.memory_id }} · 用户: {{ mem.user_id }} ·
              {{ formatTimestamp(mem.created_at_ms) }}
            </div>
          </div>
        </div>
        <div v-else class="empty-hint">暂无长期记忆条目，可在上方新建。</div>
      </section>

      <!-- Admin Tab 6: 定时任务 -->
      <section v-else-if="adminTab === 'tasks'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">自治定时任务调度 (Cron / Interval Scheduler)</h2>
            <p class="admin-sub">配置周期性巡检或日报 Agent 任务，并支持随时手动触发执行</p>
          </div>
          <button type="button" class="btn btn-slate" @click="fetchScheduledTasks()">
            ↻ 刷新
          </button>
        </div>

        <div class="task-form-grid">
          <input
            v-model="taskNameInput"
            class="composer-input"
            placeholder="任务名称（如：每日故障巡检汇总）"
          />
          <input
            v-model="taskCronInput"
            class="composer-input"
            placeholder="5段 Cron 表达式（如 */30 * * * *，留空按 3600s）"
          />
          <input
            v-model="taskPromptInput"
            class="composer-input task-prompt-input"
            placeholder="定时自动执行的 Agent 指令 Prompt..."
            @keyup.enter="handleCreateTask()"
          />
          <button
            type="button"
            class="btn btn-primary"
            :disabled="!taskNameInput.trim() || !taskPromptInput.trim()"
            @click="handleCreateTask()"
          >
            + 创建定时任务
          </button>
        </div>

        <div v-if="taskRunNotice" class="success-banner">
          <span class="inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10" />
              <polyline points="12 6 12 12 16 14" />
            </svg>
            {{ taskRunNotice }}
          </span>
          <button type="button" class="btn btn-slate btn-xs" @click="taskRunNotice = ''">
            关闭
          </button>
        </div>

        <div v-if="scheduledTasks.length" class="cards-grid">
          <div v-for="t in scheduledTasks" :key="t.task_id" class="sub-card">
            <div class="skill-card-head">
              <strong class="inline-label">
                <svg
                  class="ui-icon ui-icon--sm"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.85"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <circle cx="12" cy="12" r="10" />
                  <polyline points="12 6 12 12 16 14" />
                </svg>
                {{ t.name }}
              </strong>
              <span class="status-pill" :class="t.enabled ? 'pill-green' : 'pill-slate'">
                {{ t.enabled ? '启用中' : '已停用' }}
              </span>
            </div>
            <div class="muted-text">
              <code>{{ t.task_id }}</code> · 调度：
              <code>{{ t.cron_expr || `${t.interval_seconds ?? 3600}s` }}</code>
            </div>
            <div class="memory-content">{{ t.prompt }}</div>
            <div class="muted-text">
              累计运行 {{ t.run_count ?? 0 }} 次 · 最近状态：{{ t.last_status || '尚未运行' }}
              <span v-if="t.last_run_at_ms"> · {{ formatTimestamp(t.last_run_at_ms) }}</span>
            </div>
            <div class="action-row">
              <button
                type="button"
                class="btn btn-indigo btn-sm"
                @click="handleRunTaskNow(t.task_id)"
              >
                ▶ 立即执行
              </button>
            </div>
          </div>
        </div>
        <div v-else class="empty-hint">暂无已注册的定时任务。</div>
      </section>

      <!-- Admin Tab 7: 扩展插件 (Manifest-Driven Plugin UI Registry) -->
      <section v-else-if="adminTab === 'plugins'" class="panel admin-panel">
        <div class="admin-section-head">
          <div>
            <h2 class="admin-heading">扩展插件控制面 (Plugin UI Registry)</h2>
            <p class="admin-sub">
              由 <code>/api/v1/ui/manifest</code> 动态声明的已挂载企业插件管理面板，无需硬编码前端页面
            </p>
          </div>
          <button
            type="button"
            class="btn btn-slate"
            :disabled="pluginBusy"
            @click="loadActivePluginItems()"
          >
            ↻ 刷新
          </button>
        </div>

        <div v-if="pluginAdminTabs.length > 1" class="plugin-subtabs">
          <button
            v-for="pt in pluginAdminTabs"
            :key="pt.id"
            type="button"
            class="admin-tab-btn"
            :class="{ active: activePluginTab?.id === pt.id }"
            @click="selectPluginSubTab(pt.id)"
          >
            {{ pt.icon || '' }} {{ pt.title }}
          </button>
        </div>

        <div v-if="pluginNotice" class="success-banner">
          <span class="inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 22v-5" />
              <path d="M9 8V2" />
              <path d="M15 8V2" />
              <path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z" />
            </svg>
            {{ pluginNotice }}
          </span>
          <button type="button" class="btn btn-slate btn-xs" @click="pluginNotice = ''">
            关闭
          </button>
        </div>

        <template v-if="activePluginTab">
          <div class="sub-card">
            <div class="skill-card-head">
              <strong>{{ activePluginTab.title }}</strong>
              <code class="inbox-id">{{ activePluginTab.endpoint }}</code>
            </div>
            <div v-if="activePluginTab.subtitle" class="muted-text">
              {{ activePluginTab.subtitle }}
            </div>

            <div v-if="activePluginTab.fields.length" class="plugin-form-grid">
              <div
                v-for="field in activePluginTab.fields"
                :key="field.name"
                class="plugin-field"
              >
                <label class="muted-text">{{ field.label || field.name }}</label>
                <label v-if="isCheckboxField(field)" class="plugin-check-label">
                  <input v-model="pluginFormValues[field.name]" type="checkbox" />
                  <span>{{ field.description || '启用' }}</span>
                </label>
                <select
                  v-else-if="isSelectField(field)"
                  v-model="pluginFormValues[field.name]"
                  class="branch-select"
                >
                  <option
                    v-for="opt in field.options || []"
                    :key="pluginOptionValue(opt)"
                    :value="pluginOptionValue(opt)"
                  >
                    {{ pluginOptionLabel(opt) }}
                  </option>
                </select>
                <input
                  v-else
                  v-model="pluginFormValues[field.name]"
                  :type="inputTypeForField(field)"
                  class="composer-input"
                  :placeholder="field.placeholder || ''"
                />
              </div>
            </div>

            <div v-if="activePluginTab.fields.length" class="action-row">
              <button
                type="button"
                class="btn btn-primary"
                :disabled="pluginBusy"
                @click="handleCreatePluginItem()"
              >
                + 新增 {{ activePluginTab.title }}
              </button>
            </div>
          </div>

          <div class="table-scroll">
            <table v-if="pluginItems.length" class="data-table">
              <thead>
                <tr>
                  <th v-for="col in getPluginColumns(activePluginTab)" :key="col.key">
                    {{ col.label }}
                  </th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(item, idx) in pluginItems"
                  :key="getPluginItemId(item, activePluginTab) || idx"
                >
                  <td v-for="col in getPluginColumns(activePluginTab)" :key="col.key">
                    {{ formatPluginCell(col.key, item[col.key]) }}
                  </td>
                  <td>
                    <div class="action-row">
                      <button
                        v-if="pluginSupportsTest(activePluginTab) && getPluginItemId(item, activePluginTab)"
                        type="button"
                        class="btn btn-indigo btn-xs"
                        :disabled="pluginBusy"
                        @click="handleTestPluginItem(getPluginItemId(item, activePluginTab))"
                      >
                        ▶ 测试
                      </button>
                      <button
                        v-if="pluginSupportsDelete(activePluginTab) && getPluginItemId(item, activePluginTab)"
                        type="button"
                        class="btn btn-red btn-xs"
                        :disabled="pluginBusy"
                        @click="handleDeletePluginItem(getPluginItemId(item, activePluginTab))"
                      >
                        删除
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-else class="empty-hint">当前插件暂无已配置条目。</div>
          </div>
        </template>
        <div v-else class="empty-hint">未检测到已声明管理台界面的扩展插件。</div>
      </section>
    </div>

    <!-- ===================================================================== -->
    <!-- 全局 ⌘K / Ctrl+K 命令面板 (Command Palette)                           -->
    <!-- ===================================================================== -->
    <div v-if="showCmdk" class="modal-backdrop" @click.self="closeCmdk()">
      <div class="cmdk-card" role="dialog" aria-modal="true" aria-label="全局命令面板">
        <div class="cmdk-input-row">
          <svg
            class="ui-icon cmdk-search-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.85"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            ref="cmdkInputRef"
            v-model="cmdkQuery"
            class="cmdk-input"
            placeholder="搜索操作、明暗主题、5 款皮肤、场景预设、管理台或近期会话..."
          />
          <kbd class="kbd-chip">ESC</kbd>
        </div>

        <div class="cmdk-list">
          <div v-if="!filteredCmdkItems.length" class="empty-hint">
            未找到匹配「{{ cmdkQuery }}」的命令或会话。
          </div>
          <button
            v-for="(item, idx) in filteredCmdkItems"
            :id="`cmdk-opt-${idx}`"
            :key="item.id"
            type="button"
            class="cmdk-item"
            :class="{ selected: idx === cmdkIndex }"
            @mouseenter="cmdkIndex = idx"
            @click="runCmdkItem(item)"
          >
            <div class="cmdk-item-main">
              <span class="cmdk-group-tag">{{ item.group }}</span>
              <span class="cmdk-item-copy">
                <strong>{{ item.title }}</strong>
                <span>{{ item.subtitle }}</span>
              </span>
            </div>
            <div class="cmdk-item-right">
              <span v-if="item.swatches" class="swatch-trio" aria-hidden="true">
                <span
                  v-for="(hex, swIdx) in item.swatches"
                  :key="swIdx"
                  class="swatch-dot"
                  :style="{ backgroundColor: hex }"
                ></span>
              </span>
              <span v-if="item.active" class="cmdk-active-pill">当前</span>
            </div>
          </button>
        </div>

        <div class="cmdk-footer">
          <span><kbd class="kbd-chip">↑</kbd> <kbd class="kbd-chip">↓</kbd> 选择</span>
          <span><kbd class="kbd-chip">↵</kbd> 执行</span>
          <span><kbd class="kbd-chip">ESC</kbd> 关闭</span>
        </div>
      </div>
    </div>

    <!-- ===================================================================== -->
    <!-- 登录 / 切换账号 / 凭证配置弹窗 (Auth Modal)                             -->
    <!-- ===================================================================== -->
    <div v-if="showAuthModal" class="modal-backdrop" @click.self="showAuthModal = false">
      <div class="modal-card">
        <div class="modal-head">
          <h3 class="modal-title inline-label">
            <svg
              class="ui-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
            身份认证与多角色切号
          </h3>
          <button type="button" class="btn btn-slate btn-sm" @click="showAuthModal = false">
            关闭
          </button>
        </div>

        <!-- 当前身份状态 -->
        <div class="auth-current-box">
          <div>
            <strong>当前身份：</strong>
            <code>{{ currentUser?.user_id || 'anonymous' }}</code>
            <span v-if="currentUser" class="muted-text">
              （租户: {{ currentUser.tenant_id }} · 部门: {{ currentUser.department }} · 角色:
              {{ currentUser.roles.join(', ') }} · 方式: {{ currentUser.auth_method }}）
            </span>
          </div>
          <button
            v-if="authToken"
            type="button"
            class="btn btn-red btn-sm"
            :disabled="authBusy"
            @click="handleLogout()"
          >
            退出当前登录
          </button>
        </div>

        <div v-if="loginError" class="alert-banner">{{ loginError }}</div>

        <!-- 一键切换演示账号 -->
        <div v-if="demoAccounts.length" class="auth-section">
          <div class="auth-section-label inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
            </svg>
            演示账号一键切换（体验 admin 管理台 &amp; analyst/supervisor 四眼审批）
          </div>
          <div class="demo-accounts-grid">
            <button
              v-for="acct in demoAccounts"
              :key="acct.username"
              type="button"
              class="demo-acct-card"
              :disabled="authBusy"
              @click="handleDemoSwitch(acct.username, acct.password)"
            >
              <div class="demo-acct-head">
                <strong>{{ acct.display_name }}</strong>
                <span class="status-pill pill-blue">{{ acct.username }}</span>
              </div>
              <div class="demo-acct-meta">
                租户: {{ acct.tenant_id }} · 角色: {{ acct.roles.join(', ') }}
              </div>
              <div class="demo-acct-desc">{{ acct.description }}</div>
            </button>
          </div>
        </div>

        <!-- 用户名 / 密码登录 -->
        <div class="auth-section">
          <div class="auth-section-label inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="7.5" cy="15.5" r="5.5" />
              <path d="m21 2-9.6 9.6" />
              <path d="m15.5 7.5 3 3L22 7l-3-3" />
            </svg>
            账号密码登录（签发 HS256 JWT）
          </div>
          <div class="auth-form-grid">
            <input
              v-model="loginUsername"
              class="composer-input"
              placeholder="用户名（如 admin / supervisor / analyst）"
              autocomplete="username"
            />
            <input
              v-model="loginPassword"
              type="password"
              class="composer-input"
              placeholder="密码"
              autocomplete="current-password"
              @keyup.enter="handlePasswordLogin()"
            />
            <button
              type="button"
              class="btn btn-primary"
              :disabled="authBusy || !loginUsername.trim() || !loginPassword"
              @click="handlePasswordLogin()"
            >
              {{ authBusy ? '登录中...' : '登录获取 JWT' }}
            </button>
          </div>
        </div>

        <!-- 原始 Bearer JWT / X-API-Key 输入 -->
        <div class="auth-section">
          <div class="auth-section-label inline-label">
            <svg
              class="ui-icon ui-icon--sm"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.85"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
              <path d="M7 11V7a5 5 0 0 1 10 0v4" />
            </svg>
            手动配置 Bearer JWT / X-API-Key
          </div>
          <div class="auth-token-row">
            <input
              v-model="authToken"
              type="password"
              autocomplete="off"
              class="composer-input"
              placeholder="Bearer JWT (eyJ...) 或 X-API-Key"
              @keyup.enter="handleApplyRawToken()"
            />
            <button
              type="button"
              class="btn btn-indigo"
              :disabled="authBusy"
              @click="handleApplyRawToken()"
            >
              应用凭证
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ============================================================================
 * Workbench Shell & Floating Glass Ambiance
 * ============================================================================ */
.workbench-shell {
  min-height: 100vh;
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background-color: var(--bg-root);
  background-image: var(--bg-ambient);
  background-size: var(--bg-ambient-size);
  background-attachment: fixed;
  color: var(--text-primary);
  font-family: var(--font-sans);
  transition: background-color 260ms ease, color 220ms ease;
}

.inline-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

/* ============================================================================
 * Global Topbar
 * ============================================================================ */
.topbar {
  background: var(--bg-surface);
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  border: 1px solid var(--border-default);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-sm);
  padding: 9px 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  position: relative;
  z-index: 40;
}

.brand-group {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.brand-heading {
  display: inline-flex;
  align-items: center;
  gap: 9px;
}

.brand-logo {
  width: 30px;
  height: 30px;
  border-radius: var(--radius-control);
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-sm);
}

.brand-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.version-pill {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-pill);
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
  font-family: var(--font-mono);
}

.mode-switcher {
  display: inline-flex;
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 3px;
  gap: 3px;
}

.mode-btn {
  background: transparent;
  color: var(--text-muted);
  border: none;
  border-radius: var(--radius-pill);
  padding: 6px 13px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition:
    background 220ms var(--ease-spring),
    color 180ms ease,
    transform 200ms var(--ease-spring),
    box-shadow 220ms ease;
}

.mode-btn:hover:not(.active) {
  color: var(--text-primary);
  background: var(--bg-hover);
}

.mode-btn.active {
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  box-shadow: var(--shadow-sm);
}

.mode-badge {
  background: var(--amber);
  color: #ffffff;
  border-radius: var(--radius-pill);
  padding: 0 6px;
  font-size: 10px;
  line-height: 16px;
  font-weight: 700;
}

.controls-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* ⌘K Trigger */
.cmdk-trigger {
  background: var(--bg-input);
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 6px 10px 6px 12px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  transition:
    border-color 180ms ease,
    background 180ms ease,
    color 180ms ease,
    box-shadow 220ms ease;
}

.cmdk-trigger:hover {
  border-color: var(--accent-border);
  color: var(--text-primary);
  background: var(--bg-card);
  box-shadow: var(--shadow-sm);
}

.kbd-chip {
  background: var(--bg-card);
  color: var(--text-muted);
  border: 1px solid var(--border-default);
  border-radius: 5px;
  padding: 1px 5px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.4;
}

/* 3-State Theme Segmented Control */
.theme-segmented {
  display: inline-flex;
  align-items: center;
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 3px;
  gap: 2px;
}

.theme-seg-btn {
  width: 28px;
  height: 26px;
  border-radius: var(--radius-pill);
  border: none;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background 200ms var(--ease-spring), color 180ms ease, box-shadow 200ms ease;
}

.theme-seg-btn:hover:not(.active) {
  color: var(--text-primary);
  background: var(--bg-hover);
}

.theme-seg-btn.active {
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  box-shadow: var(--shadow-sm);
}

/* 5-Skin StyleKit Dropdown */
.stylekit-wrap {
  position: relative;
}

.stylekit-trigger {
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 5px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  transition: border-color 180ms ease, background 180ms ease, box-shadow 200ms ease;
}

.stylekit-trigger:hover {
  border-color: var(--accent-border);
  background: var(--bg-card);
  box-shadow: var(--shadow-sm);
}

.swatch-trio {
  display: inline-flex;
  align-items: center;
}

.swatch-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1.5px solid var(--bg-elevated);
  margin-left: -3px;
  box-shadow: 0 0 0 1px var(--border-subtle);
}

.swatch-dot:first-child {
  margin-left: 0;
}

.swatch-trio--lg .swatch-dot {
  width: 12px;
  height: 12px;
}

.stylekit-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  width: 248px;
  background: var(--bg-elevated);
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  border: 1px solid var(--border-default);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-lg);
  padding: 6px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  z-index: 120;
}

.stylekit-menu-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 8px 5px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.stylekit-menu-mode {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border-radius: var(--radius-pill);
  padding: 1px 7px;
  font-size: 10px;
}

.stylekit-option {
  width: 100%;
  background: transparent;
  color: var(--text-primary);
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  padding: 8px 9px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  transition: background 160ms ease, border-color 160ms ease;
}

.stylekit-option:hover {
  background: var(--bg-hover);
}

.stylekit-option.active {
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.stylekit-option-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.stylekit-option-text strong {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.stylekit-option-text span {
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stylekit-check {
  color: var(--accent-primary);
}

/* User Identity Badge */
.user-badge-btn {
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 4px 8px 4px 6px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  text-align: left;
  transition: border-color 180ms ease, background 180ms ease, box-shadow 200ms ease;
}

.user-badge-btn:hover {
  border-color: var(--accent-border);
  background: var(--bg-card);
  box-shadow: var(--shadow-sm);
}

.user-avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.user-info {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  font-size: 12px;
}

.user-meta {
  font-size: 10px;
  color: var(--text-muted);
}

.user-switch-tag {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-pill);
  padding: 2px 7px;
  font-size: 10px;
  font-weight: 600;
}

/* ============================================================================
 * Chat Session & Branch Control Strip (.chat-subbar)
 * ============================================================================ */
.chat-subbar {
  background: var(--bg-surface);
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  border: 1px solid var(--border-default);
  border-radius: var(--radius-card);
  padding: 7px 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  box-shadow: var(--shadow-sm);
}

.subbar-left,
.subbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.session-pill {
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 4px 10px;
  font-size: 12px;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.orb-status-text {
  font-size: 11px;
  font-weight: 600;
  color: var(--accent-primary);
}

.pill-divider {
  width: 1px;
  height: 11px;
  background: var(--border-default);
}

.seq-badge {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-pill);
  padding: 1px 7px;
  font-size: 11px;
  font-weight: 600;
  font-family: var(--font-mono);
}

.branch-switcher {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 3px 7px;
}

.branch-icon {
  color: var(--accent-secondary);
}

.branch-select {
  background: var(--bg-card);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 4px 8px;
  font-size: 12px;
  font-family: var(--font-mono);
}

.branch-input {
  width: 120px;
  background: var(--bg-card);
  color: var(--text-primary);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  padding: 4px 8px;
  font-size: 12px;
}

/* Audit Banner */
.audit-banner {
  border-radius: var(--radius-card);
  padding: 9px 14px;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.audit-valid {
  background: var(--emerald-soft);
  border: 1px solid var(--emerald-border);
  color: var(--emerald-text);
}

.audit-invalid {
  background: var(--rose-soft);
  border: 1px solid var(--rose-border);
  color: var(--rose-text);
}

/* ============================================================================
 * 3-Column Chat Layout & Glass Panels
 * ============================================================================ */
.chat-layout {
  flex: 1;
  display: grid;
  grid-template-columns: 256px minmax(0, 1fr) 340px;
  gap: 14px;
  min-height: 0;
  transition: grid-template-columns 260ms var(--ease-spring);
}

.chat-layout.sessions-collapsed {
  grid-template-columns: 56px minmax(0, 1fr) 340px;
}

.panel {
  background: var(--bg-canvas);
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  border: 1px solid var(--border-default);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-md);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.sessions-sidebar {
  background: var(--bg-sidebar);
  max-height: calc(100vh - 156px);
  overflow: hidden;
}

.sidebar-panel,
.main-panel {
  max-height: calc(100vh - 156px);
  overflow: hidden;
}

.sessions-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
}

.sessions-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
}

.new-session-btn {
  width: 100%;
  justify-content: center;
  padding: 8px 12px;
}

.session-search-row {
  display: flex;
}

.session-search-input,
.session-rename-input {
  width: 100%;
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 7px 10px;
  font-size: 12px;
  outline: none;
  transition: border-color 180ms ease;
}

.session-search-input:focus,
.session-rename-input:focus {
  border-color: var(--accent-primary);
}

.sessions-list {
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.session-item {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 9px 10px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition:
    background 180ms ease,
    border-color 180ms ease,
    transform 180ms var(--ease-spring),
    box-shadow 180ms ease;
}

.session-item:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
  transform: translateY(-1px);
}

.session-item.active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  box-shadow: var(--shadow-sm);
}

.session-item-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
}

.session-item-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item-actions {
  display: inline-flex;
  gap: 2px;
  flex-shrink: 0;
}

.icon-btn {
  background: transparent;
  color: var(--text-muted);
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 3px 4px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background 160ms ease, color 160ms ease;
}

.icon-btn:hover:not(:disabled) {
  background: var(--bg-hover);
  color: var(--text-primary);
}

.icon-btn-danger:hover:not(:disabled) {
  background: var(--rose-soft);
  color: var(--rose-text);
}

.session-edit-row {
  display: flex;
  align-items: center;
  gap: 4px;
}

.session-item-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  font-size: 10px;
  color: var(--text-muted);
}

.session-branch-tag {
  color: var(--accent-primary);
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-family: var(--font-mono);
}

/* Presets Bar (Compact when chat active) */
.presets-bar {
  display: flex;
  gap: 7px;
  flex-wrap: wrap;
}

.preset-btn {
  background: var(--bg-card);
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  padding: 5px 11px;
  cursor: pointer;
  font-size: 11px;
  font-weight: 500;
  transition:
    background 180ms ease,
    border-color 180ms ease,
    color 180ms ease,
    transform 180ms var(--ease-spring);
}

.preset-btn:hover:not(:disabled) {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  color: var(--text-primary);
  transform: translateY(-1px);
}

/* Status Chips, Alerts, Artifacts & Subagents */
.skills-row,
.steering-row,
.artifacts-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12px;
}

.row-label {
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 500;
}

.skill-chip {
  background: var(--cyan-soft);
  color: var(--cyan-text);
  border: 1px solid var(--cyan-border);
  border-radius: var(--radius-pill);
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 600;
}

.steering-pill {
  background: var(--orange-soft);
  color: var(--orange-text);
  border: 1px solid var(--orange-border);
  border-radius: var(--radius-pill);
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 600;
}

.artifact-chip {
  background: var(--emerald-soft);
  color: var(--emerald-text);
  border: 1px solid var(--emerald-border);
  border-radius: var(--radius-pill);
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  transition: transform 180ms var(--ease-spring), box-shadow 180ms ease;
}

.artifact-chip:hover,
.artifact-chip.active {
  box-shadow: var(--shadow-sm);
  transform: translateY(-1px);
}

.artifact-inspector {
  background: var(--emerald-soft);
  border: 1px solid var(--emerald-border);
  border-radius: var(--radius-card);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.artifact-inspector-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.artifact-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--emerald-text);
}

.artifact-id {
  background: var(--bg-card);
  color: var(--emerald-text);
  border: 1px solid var(--emerald-border);
  border-radius: 5px;
  padding: 2px 6px;
  font-size: 11px;
}

.artifact-chars {
  color: var(--text-muted);
  font-size: 11px;
}

.artifact-content {
  max-height: 240px;
  white-space: pre-wrap;
  word-break: break-word;
}

.alerts-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alert-banner {
  background: var(--rose-soft);
  border: 1px solid var(--rose-border);
  color: var(--rose-text);
  border-radius: var(--radius-control);
  padding: 8px 12px;
  font-size: 12px;
}

.alert-banner-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.success-banner {
  background: var(--emerald-soft);
  border: 1px solid var(--emerald-border);
  color: var(--emerald-text);
  border-radius: var(--radius-control);
  padding: 7px 12px;
  font-size: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.subagents-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.subagent-badge {
  background: var(--violet-soft);
  border: 1px solid var(--violet-border);
  border-radius: var(--radius-card);
  padding: 9px 12px;
  font-size: 12px;
}

.sub-running {
  border-color: var(--violet);
}

.sub-done {
  border-color: var(--emerald-border);
}

.subagent-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  color: var(--violet-text);
}

.sub-tag {
  background: var(--bg-card);
  color: var(--violet-text);
  border: 1px solid var(--violet-border);
  border-radius: var(--radius-pill);
  padding: 1px 7px;
  font-size: 10px;
  font-weight: 600;
}

.sub-status {
  margin-left: auto;
  font-size: 11px;
  font-weight: 700;
  color: var(--emerald-text);
  text-transform: uppercase;
}

.subagent-meta {
  display: flex;
  gap: 10px;
  color: var(--text-muted);
  font-size: 11px;
  margin-top: 4px;
  font-family: var(--font-mono);
}

.subagent-text {
  margin-top: 4px;
  color: var(--text-secondary);
  white-space: pre-wrap;
}

.thinking-box {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  padding: 9px 12px;
  border-radius: var(--radius-card);
}

.thinking-summary {
  cursor: pointer;
  color: var(--amber-text);
  font-size: 12px;
  font-weight: 700;
}

.thinking-list {
  margin: 8px 0 0 18px;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.55;
}

.approval-card,
.inbox-card {
  background: var(--amber-soft);
  border: 1px solid var(--amber-border);
  border-radius: var(--radius-card);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.inbox-card {
  background: var(--bg-card);
  border-color: var(--amber-border);
}

.approval-title {
  font-weight: 700;
  color: var(--amber-text);
  font-size: 13px;
}

.approval-reason {
  font-size: 12px;
  color: var(--text-secondary);
}

.code-block {
  margin: 0;
  background: var(--bg-code);
  color: var(--text-code);
  border: 1px solid var(--border-subtle);
  padding: 8px 10px;
  border-radius: var(--radius-control);
  font-size: 11px;
  overflow: auto;
}

/* Clarification Card */
.question-card {
  background: var(--cyan-soft);
  border: 1px solid var(--cyan-border);
  border-radius: var(--radius-card);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.question-title {
  font-weight: 700;
  color: var(--cyan-text);
  font-size: 13px;
}

.question-options {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.option-pill {
  background: var(--bg-card);
  color: var(--text-primary);
  border: 1px solid var(--cyan-border);
  border-radius: var(--radius-control);
  padding: 7px 12px;
  cursor: pointer;
  font-size: 12px;
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  text-align: left;
  transition: background 160ms ease, border-color 160ms ease;
}

.option-pill:hover {
  border-color: var(--cyan);
  background: var(--bg-elevated);
}

.option-pill.selected {
  background: var(--cyan);
  border-color: var(--cyan);
  color: #ffffff;
}

.option-label {
  font-weight: 600;
}

.option-desc {
  font-size: 11px;
  opacity: 0.85;
}

.question-hint {
  font-size: 11px;
  color: var(--cyan-text);
}

.question-input {
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--cyan-border);
  border-radius: var(--radius-control);
  padding: 7px 10px;
  font-size: 12px;
}

/* ============================================================================
 * Chat Feed, Bubbles & Asymmetric Bento Welcome Studio
 * ============================================================================ */
.answer-box {
  flex: 1;
  min-height: 200px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 16px;
  line-height: 1.65;
  font-size: 14px;
  overflow: auto;
}

.chat-feed {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.chat-bubble {
  max-width: 90%;
  border-radius: var(--radius-card);
  padding: 11px 15px;
  border: 1px solid var(--border-default);
  word-break: break-word;
  box-shadow: var(--shadow-sm);
}

.bubble-user {
  align-self: flex-end;
  background: var(--bubble-user-bg);
  border-color: var(--bubble-user-border);
  color: var(--bubble-user-text);
}

.bubble-user .bubble-role {
  color: var(--bubble-user-role);
}

.bubble-assistant {
  align-self: flex-start;
  background: var(--bubble-ai-bg);
  border-color: var(--bubble-ai-border);
  color: var(--bubble-ai-text);
}

.bubble-assistant .bubble-role {
  color: var(--bubble-ai-role);
}

.bubble-system {
  align-self: stretch;
  max-width: 100%;
  background: var(--bubble-sys-bg);
  border-color: var(--bubble-sys-border);
  color: var(--bubble-sys-text);
  font-size: 12px;
}

.bubble-role {
  font-size: 11px;
  font-weight: 700;
  margin-bottom: 4px;
  letter-spacing: 0.01em;
}

.bubble-typing {
  font-size: 12px;
  color: var(--text-muted);
  font-style: italic;
}

.bubble-body :deep(.md-p) {
  margin: 0 0 8px;
}

.bubble-body :deep(.md-p:last-child) {
  margin-bottom: 0;
}

.bubble-body :deep(.md-h2),
.bubble-body :deep(.md-h3),
.bubble-body :deep(.md-h4) {
  margin: 10px 0 6px;
  font-family: var(--font-display);
  color: inherit;
  line-height: 1.35;
}

.bubble-body :deep(.md-h2) {
  font-size: 16px;
}

.bubble-body :deep(.md-h3) {
  font-size: 15px;
}

.bubble-body :deep(.md-h4) {
  font-size: 14px;
}

.bubble-body :deep(.md-list) {
  margin: 6px 0 8px 20px;
  padding: 0;
}

.bubble-body :deep(.md-inline-code) {
  background: var(--bg-code);
  color: var(--text-code);
  border: 1px solid var(--border-subtle);
  padding: 1px 5px;
  border-radius: 5px;
  font-size: 12px;
  font-family: var(--font-mono);
}

.bubble-body :deep(.md-code-wrap) {
  margin: 8px 0;
  background: var(--bg-code);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  overflow: hidden;
}

.bubble-body :deep(.md-code-lang) {
  display: block;
  background: var(--bg-code-header);
  color: var(--text-muted);
  font-size: 10px;
  font-weight: 600;
  padding: 3px 10px;
  border-bottom: 1px solid var(--border-subtle);
  text-transform: uppercase;
}

.bubble-body :deep(.md-pre) {
  margin: 0;
  padding: 10px 12px;
  overflow: auto;
  font-size: 12px;
  color: var(--text-code);
  font-family: var(--font-mono);
}

/* Asymmetric Bento Welcome Studio */
.bento-studio {
  margin: auto 0;
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 10px 4px;
}

.studio-hero {
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 20px 22px;
  border-radius: var(--radius-panel);
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  box-shadow: var(--shadow-sm);
}

.studio-orb-wrap {
  padding: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.studio-hero-copy {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
}

.studio-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  font-weight: 600;
  color: var(--accent-primary);
  letter-spacing: 0.02em;
}

.eyebrow-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent-primary);
}

.studio-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text-primary);
  line-height: 1.25;
}

.studio-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.65;
  max-width: 640px;
}

.studio-hero-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 4px;
}

.bento-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 12px;
}

.bento-span-7 {
  grid-column: span 7;
}

.bento-span-5 {
  grid-column: span 5;
}

.bento-preset-card {
  padding: 16px 18px;
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 7px;
  color: var(--text-primary);
}

.bento-preset-card:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.bento-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.bento-tag {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}

.bento-tag-1 {
  color: var(--bento-1-accent);
}

.bento-tag-2 {
  color: var(--bento-2-accent);
}

.bento-tag-3 {
  color: var(--bento-3-accent);
}

.bento-tag-4 {
  color: var(--bento-4-accent);
}

.bento-arrow {
  color: var(--text-muted);
  transition: transform 200ms var(--ease-spring), color 180ms ease;
}

.bento-preset-card:hover .bento-arrow {
  color: var(--text-primary);
  transform: translate(2px, -2px);
}

.bento-card-title {
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}

.bento-card-desc {
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.bento-card-prompt {
  margin-top: auto;
  padding-top: 6px;
  font-size: 11px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Composer Inputs */
.hidden-file-input {
  display: none;
}

.composer-input {
  flex: 1;
  min-width: 0;
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 9px 12px;
  font-size: 13px;
  outline: none;
  transition: border-color 180ms ease;
}

.composer-input:focus {
  border-color: var(--accent-primary);
}

.composer-input--borderless {
  border-color: transparent;
  background: transparent;
  padding: 7px 6px;
}

.composer-input--borderless:focus {
  border-color: transparent;
}

/* ============================================================================
 * Right Sidebar: Event Waterfall & Approval Inbox
 * ============================================================================ */
.tabs-bar {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  padding: 3px;
}

.tab-btn {
  background: transparent;
  color: var(--text-muted);
  border: none;
  border-radius: calc(var(--radius-control) - 2px);
  padding: 7px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: background 180ms ease, color 180ms ease, box-shadow 180ms ease;
}

.tab-btn:hover:not(.active) {
  color: var(--text-primary);
  background: var(--bg-hover);
}

.tab-btn.active {
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  box-shadow: var(--shadow-sm);
}

.inbox-count {
  background: var(--amber);
  color: #ffffff;
  border-radius: var(--radius-pill);
  padding: 0 6px;
  font-size: 10px;
  font-weight: 700;
}

.tab-body {
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding-right: 2px;
}

.usage-card {
  background: var(--emerald-soft);
  border: 1px solid var(--emerald-border);
  padding: 8px 10px;
  border-radius: var(--radius-control);
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--emerald-text);
}

.event-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--accent-primary);
  padding: 8px 10px;
  border-radius: var(--radius-control);
  font-size: 12px;
}

.event-header {
  display: flex;
  justify-content: space-between;
  color: var(--text-primary);
  font-size: 12px;
}

.ev-seq {
  color: var(--text-muted);
  font-weight: 400;
  margin-left: 4px;
  font-family: var(--font-mono);
}

.event-payload {
  margin: 4px 0 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--text-secondary);
  font-size: 11px;
}

.inbox-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.inbox-hint {
  font-size: 11px;
  color: var(--text-muted);
}

.inbox-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: var(--amber-text);
  font-size: 13px;
}

.inbox-id {
  font-size: 11px;
  color: var(--text-muted);
}

.inbox-meta {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 11px;
  color: var(--text-muted);
}

.note-input {
  background: var(--bg-input);
  color: var(--text-primary);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 6px 8px;
  font-size: 12px;
}

.action-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.empty-hint {
  color: var(--text-muted);
  font-size: 12px;
  text-align: center;
  padding: 22px 12px;
}

/* ============================================================================
 * Enterprise Admin Console & Bento Overview Dashboard
 * ============================================================================ */
.admin-shell {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.admin-tabs-bar {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  background: var(--bg-surface);
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--panel-saturate));
  border: 1px solid var(--border-default);
  border-radius: var(--radius-panel);
  padding: 7px 10px;
  box-shadow: var(--shadow-sm);
}

.admin-tab-btn {
  background: transparent;
  color: var(--text-secondary);
  border: 1px solid transparent;
  border-radius: var(--radius-pill);
  padding: 7px 14px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: background 180ms ease, color 180ms ease, border-color 180ms ease, box-shadow 180ms ease;
}

.admin-tab-btn:hover:not(.active) {
  background: var(--bg-hover);
  color: var(--text-primary);
}

.admin-tab-btn.active {
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  box-shadow: var(--shadow-sm);
}

.admin-panel {
  flex: 1;
  gap: 16px;
}

.admin-section-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 12px;
}

.admin-heading {
  margin: 0;
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--text-primary);
}

.admin-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-muted);
}

.admin-toolbar,
.admin-form-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.task-form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 2fr auto;
  gap: 8px;
  align-items: center;
}

.task-prompt-input {
  min-width: 220px;
}

.plugin-subtabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.plugin-form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}

.plugin-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.plugin-check-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-primary);
  padding: 6px 0;
  cursor: pointer;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
}

.kpi-card {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.kpi-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
}

.kpi-val {
  font-family: var(--font-display);
  font-size: 26px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.15;
  color: var(--text-primary);
}

.kpi-foot {
  font-size: 10px;
  color: var(--text-muted);
  font-family: var(--font-mono);
}

.kpi-amber {
  color: var(--amber);
}

.kpi-green {
  color: var(--emerald);
}

.admin-two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 14px;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 12px;
}

.sub-card {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-card);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: var(--shadow-sm);
}

.sub-card-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}

.kv-grid {
  margin: 0;
  display: grid;
  grid-template-columns: 130px 1fr;
  gap: 7px 10px;
  font-size: 12px;
}

.kv-grid dt {
  color: var(--text-muted);
}

.kv-grid dd {
  margin: 0;
  color: var(--text-primary);
  font-family: var(--font-mono);
}

.finops-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 8px;
}

.finops-stat {
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  padding: 9px 11px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11px;
  color: var(--text-muted);
}

.finops-stat strong {
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}

.table-scroll {
  width: 100%;
  overflow-x: auto;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.data-table th,
.data-table td {
  border-bottom: 1px solid var(--border-subtle);
  padding: 9px 10px;
  text-align: left;
  vertical-align: top;
}

.data-table th {
  color: var(--text-muted);
  font-weight: 600;
  background: var(--bg-input);
}

.data-table tbody tr:hover {
  background: var(--bg-hover);
}

.preview-cell {
  max-width: 280px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.chips-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.status-pill {
  border-radius: var(--radius-pill);
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 600;
}

.pill-green {
  background: var(--emerald-soft);
  color: var(--emerald-text);
  border: 1px solid var(--emerald-border);
}

.pill-blue {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border: 1px solid var(--accent-border);
}

.pill-amber {
  background: var(--amber-soft);
  color: var(--amber-text);
  border: 1px solid var(--amber-border);
}

.pill-red {
  background: var(--rose-soft);
  color: var(--rose-text);
  border: 1px solid var(--rose-border);
}

.pill-slate {
  background: var(--bg-input);
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
}

.muted-text {
  font-size: 11px;
  color: var(--text-muted);
}

.memory-content {
  font-size: 13px;
  color: var(--text-primary);
  white-space: pre-wrap;
  line-height: 1.55;
}

.warning-list {
  margin: 0 0 0 18px;
  padding: 0;
  font-size: 12px;
  color: var(--amber-text);
}

/* ============================================================================
 * Command Palette Modal & Auth Modal
 * ============================================================================ */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: var(--bg-backdrop);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1000;
}

.cmdk-card {
  width: 100%;
  max-width: 600px;
  max-height: 78vh;
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.cmdk-input-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
}

.cmdk-search-icon {
  color: var(--text-muted);
}

.cmdk-input {
  flex: 1;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 14px;
  outline: none;
}

.cmdk-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.cmdk-item {
  width: 100%;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-primary);
  border-radius: var(--radius-control);
  padding: 9px 11px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  text-align: left;
  transition: background 140ms ease, border-color 140ms ease;
}

.cmdk-item.selected {
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.cmdk-item-main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}

.cmdk-group-tag {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 700;
  color: var(--text-muted);
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-pill);
  padding: 2px 8px;
}

.cmdk-item-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.cmdk-item-copy strong {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cmdk-item-copy span {
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cmdk-item-right {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.cmdk-active-pill {
  background: var(--pill-active-bg);
  color: var(--pill-active-text);
  border-radius: var(--radius-pill);
  padding: 2px 7px;
  font-size: 10px;
  font-weight: 600;
}

.cmdk-footer {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 8px 14px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-input);
  font-size: 11px;
  color: var(--text-muted);
}

.modal-card {
  width: 100%;
  max-width: 680px;
  max-height: 90vh;
  overflow: auto;
  background: var(--bg-elevated);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-lg);
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.modal-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
}

.auth-current-box {
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-control);
  padding: 10px 12px;
  font-size: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.auth-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.auth-section-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.demo-accounts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 8px;
}

.demo-acct-card {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-card);
  padding: 10px 12px;
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: border-color 180ms ease, background 180ms ease, transform 180ms var(--ease-spring);
}

.demo-acct-card:hover:not(:disabled) {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  transform: translateY(-1px);
}

.demo-acct-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.demo-acct-meta {
  font-size: 11px;
  color: var(--accent-primary);
}

.demo-acct-desc {
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.4;
}

.auth-form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
}

.auth-token-row {
  display: flex;
  gap: 8px;
}

/* ============================================================================
 * Semantic Buttons & Controls (Theme-Adaptive across All 5 Skins × Light/Dark)
 * ============================================================================ */
.btn {
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  padding: 7px 13px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  white-space: nowrap;
  transition:
    background 180ms ease,
    border-color 180ms ease,
    color 180ms ease,
    transform 180ms var(--ease-spring),
    box-shadow 180ms ease;
}

.btn:hover:not(:disabled) {
  transform: translateY(-1px);
}

.btn:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}

.btn-sm {
  padding: 5px 10px;
  font-size: 11px;
}

.btn-xs {
  padding: 3px 7px;
  font-size: 11px;
}

.btn-icon {
  padding: 5px 6px;
}

.btn-primary {
  background: var(--accent-primary);
  color: var(--accent-contrast);
  padding: 8px 15px;
  font-size: 13px;
  box-shadow: var(--shadow-sm);
}

.btn-primary:hover:not(:disabled) {
  background: var(--accent-primary-hover);
  box-shadow: var(--shadow-glow);
}

.btn-slate {
  background: var(--bg-card);
  color: var(--text-primary);
  border-color: var(--border-default);
}

.btn-slate:hover:not(:disabled) {
  background: var(--bg-hover);
  border-color: var(--border-strong);
}

.btn-indigo {
  background: var(--accent-soft);
  color: var(--accent-primary);
  border-color: var(--accent-border);
}

.btn-indigo:hover:not(:disabled) {
  background: var(--accent-primary);
  color: var(--accent-contrast);
}

.btn-green {
  background: var(--emerald-soft);
  color: var(--emerald-text);
  border-color: var(--emerald-border);
}

.btn-green:hover:not(:disabled) {
  background: var(--emerald);
  color: #ffffff;
}

.btn-red {
  background: var(--rose-soft);
  color: var(--rose-text);
  border-color: var(--rose-border);
}

.btn-red:hover:not(:disabled) {
  background: var(--rose);
  color: #ffffff;
}

.btn-amber {
  background: var(--amber-soft);
  color: var(--amber-text);
  border-color: var(--amber-border);
}

.btn-amber:hover:not(:disabled) {
  background: var(--amber);
  color: #ffffff;
}

.btn-cyan {
  background: var(--cyan-soft);
  color: var(--cyan-text);
  border-color: var(--cyan-border);
}

.btn-cyan:hover:not(:disabled) {
  background: var(--cyan);
  color: #ffffff;
}

/* ============================================================================
 * Responsive Breakpoints
 * ============================================================================ */
@media (max-width: 1180px) {
  .chat-layout,
  .chat-layout.sessions-collapsed {
    grid-template-columns: 1fr;
  }

  .sessions-sidebar,
  .sidebar-panel,
  .main-panel {
    max-height: none;
  }

  .bento-span-7,
  .bento-span-5 {
    grid-column: span 12;
  }

  .studio-hero {
    flex-direction: column;
    align-items: flex-start;
  }

  .task-form-grid,
  .auth-form-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .cmdk-trigger-label,
  .stylekit-name {
    display: none;
  }
}
</style>
