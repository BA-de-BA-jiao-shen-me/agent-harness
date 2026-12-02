<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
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

const presets = [
  'SF6 高压断路器闭锁压力阈值是多少 MPa？',
  '用 SQL 统计各区域故障数和总停机时长',
  '立即向值班群发送 INC-2026-01 高危紧急告警（测试人工审批）',
  '委派 researcher 和 analyst 子代理排查高危隐患并统计停机时长',
]

const adminTabs: { id: AdminTab; label: string }[] = [
  { id: 'overview', label: '📊 总览 & FinOps' },
  { id: 'knowledge', label: '📚 知识库管理' },
  { id: 'skills', label: '🧩 Skill 治理' },
  { id: 'security', label: '🛡️ 安全策略 & 审批' },
  { id: 'memories', label: '🧠 长期记忆' },
  { id: 'tasks', label: '⏰ 定时任务' },
]

const displayVersion = computed(() => {
  const raw = uiManifest.value?.version || adminOverview.value?.version || '0.6.0'
  const clean = String(raw).trim()
  return clean.startsWith('v') ? clean : `v${clean}`
})

const pluginAdminTabs = computed<PluginAdminTab[]>(() => uiManifest.value?.admin_tabs || [])

const visibleAdminTabs = computed<{ id: AdminTab; label: string }[]>(() => {
  if (pluginAdminTabs.value.length > 0) {
    return [...adminTabs, { id: 'plugins', label: `🔌 扩展插件 (${pluginAdminTabs.value.length})` }]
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
  await Promise.all([fetchAuthMe(), fetchDemoAccounts(), fetchSessions(), fetchUiManifest()])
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
        ? s.split(',').map((item) => item.trim()).filter(Boolean)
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
  if (eventType.includes('approval')) return '#f59e0b'
  if (eventType.includes('question')) return '#06b6d4'
  if (eventType.includes('plugin')) return '#06b6d4'
  if (eventType.includes('steered') || eventType.includes('followup')) return '#f97316'
  if (eventType.includes('artifact')) return '#22c55e'
  if (eventType.includes('branch') || eventType.includes('compaction')) return '#8b5cf6'
  if (eventType.includes('security') || eventType.includes('policy') || eventType === 'error')
    return '#ef4444'
  if (eventType.includes('subagent')) return '#a855f7'
  if (eventType === 'turn_complete') return '#10b981'
  return '#38bdf8'
}
</script>

<template>
  <div class="workbench-shell">
    <!-- 顶部企业双工作台导航栏 -->
    <header class="topbar">
      <div class="brand-group">
        <div class="brand-heading">
          <h1 class="brand-title">PyHarness</h1>
          <span class="version-pill">{{ displayVersion }} Enterprise</span>
        </div>

        <!-- 双工作台切换器 -->
        <nav class="mode-switcher" aria-label="Workbench Mode">
          <button
            type="button"
            class="mode-btn"
            :class="{ active: appView === 'chat' }"
            @click="switchAppView('chat')"
          >
            💬 对话工作台
          </button>
          <button
            type="button"
            class="mode-btn"
            :class="{ active: appView === 'admin' }"
            @click="switchAppView('admin')"
          >
            🛠️ 企业管理台
          </button>
        </nav>

        <!-- 对话会话与分支控件（对话视图显示） -->
        <template v-if="appView === 'chat'">
          <span class="session-pill" title="Current active session & latest SSE sequence">
            Session: <code>{{ sessionId }}</code>
            <span class="seq-badge">seq #{{ lastSeq }}</span>
          </span>

          <div class="branch-switcher">
            <span class="branch-label" title="当前会话分支">🌿</span>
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
              ↻ 树
            </button>
          </div>
        </template>
      </div>

      <div class="controls-group">
        <template v-if="appView === 'chat'">
          <button
            type="button"
            class="btn btn-slate"
            :disabled="isRunning"
            @click="forkSession()"
          >
            Fork 分叉
          </button>
          <button
            type="button"
            class="btn btn-slate"
            :disabled="isRunning"
            @click="reconnectStream()"
          >
            断线重连
          </button>
          <button type="button" class="btn btn-indigo" @click="verifyAuditChain()">
            审计验签
          </button>
        </template>

        <!-- 用户身份徽章 & 登录/切号入口 -->
        <button
          type="button"
          class="user-badge-btn"
          title="点击登录、切换演示账号或设置 Bearer JWT / API-Key"
          @click="openAuthModal()"
        >
          <span class="user-avatar">👤</span>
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

    <!-- SHA-256 审计链验签结果栏 -->
    <div
      v-if="auditVerification"
      class="audit-banner"
      :class="auditVerification.valid ? 'audit-valid' : 'audit-invalid'"
    >
      <strong>
        {{ auditVerification.valid ? '✓ SHA-256 审计哈希链验签通过' : '✗ SHA-256 审计哈希链验签失败' }}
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
            class="btn btn-slate btn-sm"
            :title="sessionSidebarCollapsed ? '展开会话侧栏' : '折叠会话侧栏'"
            @click="sessionSidebarCollapsed = !sessionSidebarCollapsed"
          >
            {{ sessionSidebarCollapsed ? '▶' : '◀' }}
          </button>
        </div>

        <template v-if="!sessionSidebarCollapsed">
          <button
            type="button"
            class="btn btn-primary new-session-btn"
            :disabled="isRunning"
            @click="handleCreateNewSession()"
          >
            + 新对话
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
                      ✏️
                    </button>
                    <button
                      type="button"
                      class="icon-btn icon-btn-danger"
                      :disabled="isRunning"
                      title="删除会话"
                      @click="handleDeleteSession(s.session_id)"
                    >
                      🗑️
                    </button>
                  </div>
                </div>
                <div class="session-item-meta">
                  <span class="session-branch-tag">🌿 {{ s.active_branch }}</span>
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
        <div class="presets-bar">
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
            📦 {{ art.tool_name }} ({{ art.char_count }} chars)
          </button>
        </div>

        <!-- 内联可展开 Artifact Inspector 查看面板 -->
        <div v-if="selectedArtifact" class="artifact-inspector">
          <div class="artifact-inspector-head">
            <div class="artifact-meta">
              <strong>📦 {{ selectedArtifact.tool_name }}</strong>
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
            <span>🛡️ {{ alert }}</span>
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
              <strong>🤖 Subagent: {{ sub.profile || 'worker' }}</strong>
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
          <div class="approval-title">
            ⚠️ 高危操作待人工审批：{{ pendingApproval.tool_name }}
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
          <div class="question-title">
            ❓ Agent 请求业务澄清：{{ pendingQuestion.question }}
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

        <!-- 多轮对话主区域（XSS 安全 Markdown 渲染） -->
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
          <div
            v-else-if="answerText"
            class="chat-bubble bubble-assistant"
          >
            <div class="bubble-role">PyHarness Agent</div>
            <div class="bubble-body" v-html="renderSimpleMarkdown(answerText)"></div>
          </div>
          <div v-else class="chat-welcome">
            <div class="welcome-title">欢迎使用 PyHarness 企业级 Agent 双工作台</div>
            <p class="welcome-desc">
              请输入业务问题、点击上方快捷场景，或通过左下角「📎 上传文档」将企业 MD/TXT/CSV/DOCX/XLSX/PDF
              导入 Hybrid RAG 知识库，体验多轮对话、SQL/Python 沙箱、子代理委派、四眼审批与 SHA-256 审计验签。
            </p>
          </div>
        </main>

        <!-- 文档上传成功提示条 -->
        <div v-if="uploadNotice" class="success-banner">
          <span>📎 {{ uploadNotice }}</span>
          <button type="button" class="btn btn-slate btn-xs" @click="uploadNotice = ''">关闭</button>
        </div>

        <!-- 输入与上传/发送/纠偏/追加/停止控制栏 -->
        <footer class="composer">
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
            {{ uploadBusy ? '上传中...' : '📎 上传文档' }}
          </button>
          <input
            v-model="input"
            class="composer-input"
            :placeholder="
              isRunning
                ? '运行中：输入指令可点击「⚡ 纠偏」立即转向，或「📥 追加」轮后自动执行...'
                : '输入业务问题或分析指令...'
            "
            @keyup.enter="handleComposerEnter()"
          />
          <button v-if="!isRunning" type="button" class="btn btn-primary" @click="submit()">
            发送
          </button>
          <template v-else>
            <button
              type="button"
              class="btn btn-amber"
              :disabled="!input.trim()"
              title="立即中断当前执行计划并按新指令纠偏"
              @click="handleSteer()"
            >
              ⚡ 纠偏
            </button>
            <button
              type="button"
              class="btn btn-indigo"
              :disabled="!input.trim()"
              title="排队等待本轮完成后自动执行追加任务"
              @click="handleFollowup()"
            >
              📥 追加
            </button>
            <button type="button" class="btn btn-red" @click="cancelTurn()">停止</button>
          </template>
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
            主管审批收件箱 (Inbox)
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
          {{ tab.label }}
        </button>
      </div>

      <!-- 管理台全局告警提示 -->
      <div v-if="policyAlerts.length" class="alerts-stack">
        <div
          v-for="(alert, idx) in policyAlerts"
          :key="idx"
          class="alert-banner alert-banner-row"
        >
          <span>🛡️ {{ alert }}</span>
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

      <!-- Admin Tab 1: 总览 & FinOps -->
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
            <div class="kpi-card">
              <span class="kpi-label">会话总数</span>
              <strong class="kpi-val">{{ adminOverview.sessions_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">知识库文档</span>
              <strong class="kpi-val">{{ adminOverview.documents_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">已挂载 Tools</span>
              <strong class="kpi-val">{{ adminOverview.tools_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">已加载 Skills</span>
              <strong class="kpi-val">{{ adminOverview.skills_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">待审批请求</span>
              <strong class="kpi-val kpi-amber">{{ adminOverview.pending_approvals_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">定时任务</span>
              <strong class="kpi-val">{{ adminOverview.scheduled_tasks_count }}</strong>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">凭证中继目标</span>
              <strong class="kpi-val">{{ adminOverview.credential_targets_count }}</strong>
            </div>
          </div>

          <div class="admin-two-col">
            <div class="sub-card">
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

            <div class="sub-card">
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
              {{ uploadBusy ? '解析入库中...' : '📤 上传企业文档' }}
            </button>
            <button type="button" class="btn btn-slate" @click="fetchKnowledgeDocs()">
              ↻ 刷新
            </button>
          </div>
        </div>

        <div v-if="uploadNotice" class="success-banner">
          <span>📎 {{ uploadNotice }}</span>
          <button type="button" class="btn btn-slate btn-xs" @click="uploadNotice = ''">关闭</button>
        </div>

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
              <strong>🧩 {{ sk.skill_name }}</strong>
              <div class="chips-wrap">
                <span
                  class="status-pill"
                  :class="sk.ready ? 'pill-green' : 'pill-red'"
                >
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

        <div class="sub-card">
          <h3 class="sub-card-title">Topic 话题准入守卫规则 ({{ topicRules.length }})</h3>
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
          <span>⏰ {{ taskRunNotice }}</span>
          <button type="button" class="btn btn-slate btn-xs" @click="taskRunNotice = ''">
            关闭
          </button>
        </div>

        <div v-if="scheduledTasks.length" class="cards-grid">
          <div v-for="t in scheduledTasks" :key="t.task_id" class="sub-card">
            <div class="skill-card-head">
              <strong>⏰ {{ t.name }}</strong>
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
            {{ pt.icon || '🧩' }} {{ pt.title }}
          </button>
        </div>

        <div v-if="pluginNotice" class="success-banner">
          <span>🔌 {{ pluginNotice }}</span>
          <button type="button" class="btn btn-slate btn-xs" @click="pluginNotice = ''">
            关闭
          </button>
        </div>

        <template v-if="activePluginTab">
          <div class="sub-card">
            <div class="skill-card-head">
              <strong>{{ activePluginTab.icon || '🧩' }} {{ activePluginTab.title }}</strong>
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
        </template>
        <div v-else class="empty-hint">未检测到已声明管理台界面的扩展插件。</div>
      </section>
    </div>

    <!-- ===================================================================== -->
    <!-- 登录 / 切换账号 / 凭证配置弹窗 (Auth Modal)                             -->
    <!-- ===================================================================== -->
    <div v-if="showAuthModal" class="modal-backdrop" @click.self="showAuthModal = false">
      <div class="modal-card">
        <div class="modal-head">
          <h3 class="modal-title">👤 身份认证与多角色切号</h3>
          <button
            type="button"
            class="btn btn-slate btn-sm"
            @click="showAuthModal = false"
          >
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
          <div class="auth-section-label">
            ⚡ 演示账号一键切换（体验 admin 管理台 &amp; analyst/supervisor 四眼审批）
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
          <div class="auth-section-label">🔑 账号密码登录（签发 HS256 JWT）</div>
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
          <div class="auth-section-label">🪪 手动配置 Bearer JWT / X-API-Key</div>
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
.workbench-shell {
  min-height: 100vh;
  padding: 14px 18px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: #0b1120;
  color: #f8fafc;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

.topbar {
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  padding: 10px 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.brand-group {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.brand-heading {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.brand-title {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: #f8fafc;
}

.version-pill {
  background: #1e3a8a;
  color: #bfdbfe;
  border: 1px solid #2563eb;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
}

.mode-switcher {
  display: inline-flex;
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 9px;
  padding: 3px;
  gap: 4px;
}

.mode-btn {
  background: transparent;
  color: #94a3b8;
  border: none;
  border-radius: 7px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.mode-btn.active {
  background: #2563eb;
  color: #ffffff;
}

.session-pill {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  color: #cbd5e1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.seq-badge {
  background: #1d4ed8;
  color: #eff6ff;
  border-radius: 999px;
  padding: 1px 7px;
  font-size: 11px;
}

.controls-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.user-badge-btn {
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 10px;
  padding: 5px 10px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}

.user-badge-btn:hover {
  border-color: #3b82f6;
  background: #172554;
}

.user-avatar {
  font-size: 15px;
}

.user-info {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  font-size: 12px;
}

.user-meta {
  font-size: 10px;
  color: #94a3b8;
}

.user-switch-tag {
  background: #1d4ed8;
  color: #eff6ff;
  border-radius: 6px;
  padding: 2px 6px;
  font-size: 11px;
  font-weight: 600;
}

.audit-banner {
  border-radius: 8px;
  padding: 8px 14px;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.audit-valid {
  background: #052e16;
  border: 1px solid #16a34a;
  color: #86efac;
}

.audit-invalid {
  background: #450a0a;
  border: 1px solid #dc2626;
  color: #fca5a5;
}

/* 对话工作台三栏网格 */
.chat-layout {
  flex: 1;
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr) 340px;
  gap: 14px;
  min-height: 0;
}

.chat-layout.sessions-collapsed {
  grid-template-columns: 54px minmax(0, 1fr) 340px;
}

.panel {
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.sessions-sidebar,
.sidebar-panel {
  max-height: calc(100vh - 108px);
  overflow: hidden;
}

.main-panel {
  max-height: calc(100vh - 108px);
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
  color: #e2e8f0;
}

.new-session-btn {
  width: 100%;
  padding: 8px 12px;
}

.session-search-row {
  display: flex;
}

.session-search-input,
.session-rename-input {
  width: 100%;
  box-sizing: border-box;
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 7px;
  padding: 6px 9px;
  font-size: 12px;
}

.sessions-list {
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.session-item {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 8px 9px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.session-item:hover {
  border-color: #475569;
  background: #172033;
}

.session-item.active {
  border-color: #3b82f6;
  background: #172554;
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
  color: #f1f5f9;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item-actions {
  display: inline-flex;
  gap: 3px;
  flex-shrink: 0;
}

.icon-btn {
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  padding: 2px 4px;
  font-size: 11px;
  cursor: pointer;
}

.icon-btn:hover:not(:disabled) {
  background: #334155;
}

.icon-btn-danger:hover:not(:disabled) {
  background: #7f1d1d;
}

.session-edit-row {
  display: flex;
  align-items: center;
  gap: 4px;
}

.session-item-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 10px;
  color: #94a3b8;
}

.session-branch-tag {
  color: #a5b4fc;
}

.presets-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.preset-btn {
  background: #334155;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 5px 9px;
  cursor: pointer;
  font-size: 12px;
}

.preset-btn:hover:not(:disabled) {
  background: #475569;
}

.skills-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12px;
}

.row-label {
  color: #94a3b8;
  font-size: 12px;
}

.skill-chip {
  background: #0c4a6e;
  color: #7dd3fc;
  border: 1px solid #0284c7;
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11px;
}

.alerts-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alert-banner {
  background: #450a0a;
  border: 1px solid #ef4444;
  color: #fecaca;
  border-radius: 8px;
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
  background: #052e16;
  border: 1px solid #22c55e;
  color: #bbf7d0;
  border-radius: 8px;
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
  background: #1e1b4b;
  border: 1px solid #6366f1;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12px;
}

.sub-running {
  border-color: #a855f7;
}

.sub-done {
  border-color: #10b981;
}

.subagent-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  color: #e0e7ff;
}

.sub-tag {
  background: #312e81;
  color: #c7d2fe;
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 11px;
}

.sub-status {
  margin-left: auto;
  font-size: 11px;
  color: #6ee7b7;
  text-transform: uppercase;
}

.subagent-meta {
  display: flex;
  gap: 10px;
  color: #94a3b8;
  font-size: 11px;
  margin-top: 4px;
}

.subagent-text {
  margin-top: 4px;
  color: #cbd5e1;
  white-space: pre-wrap;
}

.thinking-box {
  background: #0f172a;
  border: 1px solid #334155;
  padding: 9px 12px;
  border-radius: 8px;
}

.thinking-summary {
  cursor: pointer;
  color: #fbbf24;
  font-size: 13px;
  font-weight: 600;
}

.thinking-list {
  margin: 8px 0 0 18px;
  font-size: 13px;
  color: #cbd5e1;
}

.approval-card,
.inbox-card {
  background: #451a03;
  border: 1px solid #f59e0b;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.inbox-card {
  background: #0f172a;
  border-color: #d97706;
}

.approval-title {
  font-weight: 700;
  color: #fcd34d;
  font-size: 14px;
}

.approval-reason {
  font-size: 12px;
  color: #fde68a;
}

.code-block {
  margin: 0;
  background: #020617;
  color: #e2e8f0;
  padding: 8px;
  border-radius: 6px;
  font-size: 11px;
  overflow: auto;
}

/* 多轮对话气泡区与 Markdown 样式 */
.answer-box {
  flex: 1;
  min-height: 200px;
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 10px;
  padding: 14px;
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
  max-width: 92%;
  border-radius: 10px;
  padding: 10px 14px;
  border: 1px solid #334155;
  word-break: break-word;
}

.bubble-user {
  align-self: flex-end;
  background: #1e3a8a;
  border-color: #3b82f6;
  color: #f8fafc;
}

.bubble-assistant {
  align-self: flex-start;
  background: #172033;
  border-color: #334155;
  color: #e2e8f0;
}

.bubble-system {
  align-self: stretch;
  max-width: 100%;
  background: #1e1b4b;
  border-color: #4f46e5;
  color: #c7d2fe;
  font-size: 12px;
}

.bubble-role {
  font-size: 11px;
  font-weight: 700;
  color: #93c5fd;
  margin-bottom: 4px;
}

.bubble-typing {
  font-size: 12px;
  color: #94a3b8;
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
  color: #f8fafc;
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
  background: #020617;
  color: #7dd3fc;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.bubble-body :deep(.md-code-wrap) {
  margin: 8px 0;
  background: #020617;
  border: 1px solid #334155;
  border-radius: 7px;
  overflow: hidden;
}

.bubble-body :deep(.md-code-lang) {
  display: block;
  background: #0f172a;
  color: #94a3b8;
  font-size: 10px;
  padding: 3px 10px;
  border-bottom: 1px solid #1e293b;
  text-transform: uppercase;
}

.bubble-body :deep(.md-pre) {
  margin: 0;
  padding: 10px;
  overflow: auto;
  font-size: 12px;
  color: #e2e8f0;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.chat-welcome {
  margin: auto;
  max-width: 560px;
  text-align: center;
  padding: 36px 16px;
  color: #94a3b8;
}

.welcome-title {
  font-size: 16px;
  font-weight: 700;
  color: #e2e8f0;
  margin-bottom: 8px;
}

.welcome-desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
}

.hidden-file-input {
  display: none;
}

.composer {
  display: flex;
  gap: 8px;
  align-items: center;
}

.composer-input {
  flex: 1;
  min-width: 0;
  background: #0f172a;
  color: #fff;
  border: 1px solid #475569;
  border-radius: 8px;
  padding: 9px 12px;
  font-size: 13px;
}

.tabs-bar {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}

.tab-btn {
  background: #0f172a;
  color: #94a3b8;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.tab-btn.active {
  background: #1d4ed8;
  border-color: #3b82f6;
  color: #ffffff;
}

.inbox-count {
  background: #f59e0b;
  color: #0f172a;
  border-radius: 999px;
  padding: 0 6px;
  font-size: 11px;
  font-weight: 700;
}

.tab-body {
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-right: 2px;
}

.usage-card {
  background: #0f172a;
  border: 1px solid #1e3a8a;
  padding: 8px 10px;
  border-radius: 8px;
  font-size: 12px;
  color: #34d399;
}

.event-card {
  background: #0f172a;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 12px;
  border-left: 3px solid #38bdf8;
}

.event-header {
  display: flex;
  justify-content: space-between;
  color: #93c5fd;
  font-size: 12px;
}

.ev-seq {
  color: #64748b;
  font-weight: 400;
  margin-left: 4px;
}

.event-payload {
  margin: 4px 0 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: #cbd5e1;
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
  color: #94a3b8;
}

.inbox-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #fbbf24;
  font-size: 13px;
}

.inbox-id {
  font-size: 11px;
  color: #94a3b8;
}

.inbox-meta {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 11px;
  color: #94a3b8;
}

.note-input {
  background: #1e293b;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 12px;
}

.action-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.empty-hint {
  color: #64748b;
  font-size: 12px;
  text-align: center;
  padding: 20px 12px;
}

/* 企业管理台样式 */
.admin-shell {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.admin-tabs-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 10px;
  padding: 8px 10px;
}

.admin-tab-btn {
  background: #0f172a;
  color: #94a3b8;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 7px 14px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.admin-tab-btn.active {
  background: #2563eb;
  border-color: #3b82f6;
  color: #ffffff;
}

.admin-panel {
  flex: 1;
  gap: 14px;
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
  font-size: 17px;
  color: #f8fafc;
}

.admin-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: #94a3b8;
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
  color: #e2e8f0;
  padding: 6px 0;
  cursor: pointer;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
}

.kpi-card {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.kpi-label {
  font-size: 11px;
  color: #94a3b8;
}

.kpi-val {
  font-size: 22px;
  color: #f8fafc;
}

.kpi-amber {
  color: #fbbf24;
}

.kpi-green {
  color: #34d399;
}

.admin-two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 12px;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 12px;
}

.sub-card {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sub-card-title {
  margin: 0;
  font-size: 14px;
  color: #e2e8f0;
}

.kv-grid {
  margin: 0;
  display: grid;
  grid-template-columns: 130px 1fr;
  gap: 6px 10px;
  font-size: 12px;
}

.kv-grid dt {
  color: #94a3b8;
}

.kv-grid dd {
  margin: 0;
  color: #f1f5f9;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.finops-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 8px;
}

.finops-stat {
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11px;
  color: #94a3b8;
}

.finops-stat strong {
  font-size: 14px;
  color: #f8fafc;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.data-table th,
.data-table td {
  border-bottom: 1px solid #334155;
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
}

.data-table th {
  color: #94a3b8;
  font-weight: 600;
  background: #0f172a;
}

.preview-cell {
  max-width: 280px;
  color: #cbd5e1;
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
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
}

.pill-green {
  background: #052e16;
  color: #86efac;
  border: 1px solid #16a34a;
}

.pill-blue {
  background: #1e3a8a;
  color: #bfdbfe;
  border: 1px solid #2563eb;
}

.pill-amber {
  background: #451a03;
  color: #fcd34d;
  border: 1px solid #d97706;
}

.pill-red {
  background: #450a0a;
  color: #fca5a5;
  border: 1px solid #dc2626;
}

.pill-slate {
  background: #1e293b;
  color: #cbd5e1;
  border: 1px solid #475569;
}

.muted-text {
  font-size: 11px;
  color: #94a3b8;
}

.memory-content {
  font-size: 13px;
  color: #e2e8f0;
  white-space: pre-wrap;
  line-height: 1.5;
}

.warning-list {
  margin: 0 0 0 18px;
  padding: 0;
  font-size: 12px;
  color: #fcd34d;
}

/* 弹窗样式 */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(2, 6, 23, 0.78);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1000;
}

.modal-card {
  width: 100%;
  max-width: 680px;
  max-height: 90vh;
  overflow: auto;
  background: #1e293b;
  border: 1px solid #475569;
  border-radius: 14px;
  padding: 18px;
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
  font-size: 16px;
  color: #f8fafc;
}

.auth-current-box {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 9px;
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
  color: #cbd5e1;
}

.demo-accounts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 8px;
}

.demo-acct-card {
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 9px;
  padding: 10px;
  color: #f8fafc;
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.demo-acct-card:hover:not(:disabled) {
  border-color: #3b82f6;
  background: #172554;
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
  color: #93c5fd;
}

.demo-acct-desc {
  font-size: 11px;
  color: #94a3b8;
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

/* 按钮与通用控件 */
.btn {
  border: none;
  border-radius: 7px;
  padding: 7px 14px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  color: #ffffff;
}

.btn:disabled {
  opacity: 0.5;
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

.btn-primary {
  background: #2563eb;
  padding: 9px 16px;
  font-size: 13px;
}

.btn-slate {
  background: #334155;
  border: 1px solid #475569;
}

.btn-indigo {
  background: #4f46e5;
}

.btn-green {
  background: #16a34a;
}

.btn-red {
  background: #dc2626;
}

.btn-amber {
  background: #d97706;
}

.btn-cyan {
  background: #0891b2;
}

.branch-switcher {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  background: #0f172a;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 4px 8px;
}

.branch-label {
  font-size: 13px;
}

.branch-select {
  background: #1e293b;
  color: #e2e8f0;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 5px 8px;
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.branch-input {
  width: 120px;
  background: #1e293b;
  color: #f8fafc;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
}

.steering-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.steering-pill {
  background: #431407;
  color: #fdba74;
  border: 1px solid #f97316;
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 500;
}

.artifacts-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12px;
}

.artifact-chip {
  background: #052e16;
  color: #86efac;
  border: 1px solid #22c55e;
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.artifact-chip:hover,
.artifact-chip.active {
  background: #14532d;
  border-color: #4ade80;
  color: #dcfce7;
}

.artifact-inspector {
  background: #022c22;
  border: 1px solid #22c55e;
  border-radius: 10px;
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
  color: #bbf7d0;
}

.artifact-id {
  background: #0f172a;
  color: #86efac;
  border-radius: 4px;
  padding: 2px 6px;
  font-size: 11px;
}

.artifact-chars {
  color: #94a3b8;
  font-size: 11px;
}

.artifact-content {
  max-height: 240px;
  white-space: pre-wrap;
  word-break: break-word;
}

.question-card {
  background: #083344;
  border: 1px solid #06b6d4;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.question-title {
  font-weight: 700;
  color: #67e8f9;
  font-size: 14px;
}

.question-options {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.option-pill {
  background: #0f172a;
  color: #e0f2fe;
  border: 1px solid #0891b2;
  border-radius: 8px;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 12px;
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  text-align: left;
}

.option-pill:hover {
  border-color: #22d3ee;
  background: #164e63;
}

.option-pill.selected {
  background: #0e7490;
  border-color: #67e8f9;
  color: #ffffff;
}

.option-label {
  font-weight: 600;
}

.option-desc {
  font-size: 11px;
  color: #bae6fd;
}

.question-hint {
  font-size: 11px;
  color: #a5f3fc;
}

.question-input {
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid #0891b2;
  border-radius: 6px;
  padding: 7px 10px;
  font-size: 12px;
}

@media (max-width: 1120px) {
  .chat-layout,
  .chat-layout.sessions-collapsed {
    grid-template-columns: 1fr;
  }

  .sessions-sidebar,
  .sidebar-panel,
  .main-panel {
    max-height: none;
  }

  .task-form-grid,
  .auth-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
