import { ref } from 'vue'

export interface StreamEventItem {
  id: string
  seq?: number
  eventType: string
  payload: Record<string, any>
  timestamp: string
}

export interface PendingApprovalCard {
  approval_id: string
  session_id?: string
  turn_id?: string
  tool_name: string
  arguments: Record<string, any>
  reason: string
  requester?: string
  requester_id?: string
}

export interface AuditVerificationResult {
  valid: boolean
  detail: string
  event_count: number
}

export interface QuestionOptionItem {
  id: string
  label: string
  description?: string
}

export interface PendingQuestionCard {
  question_id: string
  session_id: string
  turn_id?: string
  question: string
  options: QuestionOptionItem[]
  allow_free_text: boolean
  multi_select: boolean
}

export interface ArtifactSummary {
  artifact_id: string
  session_id?: string
  tool_name: string
  char_count: number
  preview: string
  created_at_ms?: number
}

export interface ArtifactDetail {
  artifact_id: string
  tool_name: string
  offset: number
  limit: number
  total_chars: number
  has_more: boolean
  content: string
}

export interface BranchInfo {
  branch_name: string
  base_event_id?: string | null
  head_event_id?: string | null
  event_count: number
  is_active: boolean
}

export interface PrincipalInfo {
  user_id: string
  tenant_id: string
  department: string
  roles: string[]
  daily_token_quota?: number
  daily_cost_limit_usd?: number
  auth_method: string
  is_admin: boolean
  auth_mode?: string
  enforce_four_eyes?: boolean
}

export interface DemoAccountItem {
  username: string
  password?: string
  display_name: string
  description: string
  user_id: string
  tenant_id: string
  department: string
  roles: string[]
}

export interface SessionSummaryItem {
  session_id: string
  title: string
  project_id: string
  tenant_id: string
  owner_user_id: string
  active_branch: string
  event_count: number
  created_at_ms: number
  updated_at_ms: number
}

export interface ChatMessageItem {
  role: string
  content: string
  name?: string | null
  tool_call_id?: string | null
}

export interface KnowledgeDocItem {
  doc_id: string
  source: string
  tenant_id?: string | null
  visibility: string
  chunk_count: number
  parent_count: number
  preview?: string
  metadata?: Record<string, string>
}

export interface SkillReadinessItem {
  skill_name: string
  status: string
  ready: boolean
  declared_tools: string[]
  missing_tools: string[]
  warnings: string[]
  invocations?: number
  last_invoked_at_ms?: number | null
}

export interface DepartmentUsageSummary {
  prompt_tokens: number
  completion_tokens: number
  tokens: number
  cost_usd: number
}

export interface AdminUsageSummary {
  date?: string
  tenant_id?: string | null
  enabled?: boolean
  rpm_limit?: number
  window_seconds?: number
  total_prompt_tokens?: number
  total_completion_tokens?: number
  total_tokens?: number
  total_cost_usd?: number
  by_department?: Record<string, DepartmentUsageSummary>
  entries?: Record<string, any>[]
}

export interface AdminOverviewData {
  version: string
  profile: string
  auth_mode: string
  enforce_four_eyes: boolean
  journal_backend: string
  artifact_store: string
  vector_store: string
  sandbox_provider: string
  mounted_plugins: string[]
  sessions_count: number
  documents_count: number
  tools_count: number
  skills_count: number
  pending_approvals_count: number
  scheduled_tasks_count: number
  credential_targets_count: number
  model_routes?: Record<string, any>[]
  usage_summary?: AdminUsageSummary
}

export interface MemoryItem {
  memory_id: string
  tenant_id: string
  user_id: string
  project_id: string
  scope: string
  category: string
  content: string
  tags: string[]
  created_at_ms: number
}

export interface ScheduledTaskItem {
  task_id: string
  name: string
  prompt: string
  interval_seconds?: number | null
  cron_expr?: string | null
  session_prefix?: string
  tenant_id?: string
  user_id?: string
  roles?: string[]
  enabled: boolean
  created_at_ms?: number
  last_run_at_ms?: number | null
  run_count?: number
  last_status?: string | null
  last_artifact_id?: string | null
}

export interface PolicyRuleItem {
  id: string
  description: string
  mode: string
  action: string
  tools: string[]
  roles: string[]
  exclude_roles?: string[]
  arg_patterns?: Record<string, string>
  required_approver_roles?: string[]
  reason?: string
}

export interface TopicRuleItem {
  rule_id: string
  action: string
  keywords: string[]
  regex?: string | null
  tenants?: string[]
  reason?: string
  redirect_message?: string
  enabled: boolean
}

export interface PluginTabField {
  name: string
  label?: string
  type?: string
  required?: boolean
  placeholder?: string
  default?: any
  options?: Array<string | { value: string; label: string }>
  description?: string
}

export interface PluginAdminTab {
  id: string
  plugin?: string
  title: string
  subtitle?: string
  icon?: string
  endpoint: string
  test_endpoint?: string
  delete_endpoint?: string
  id_field?: string
  items_key?: string
  supports_test?: boolean
  supports_delete?: boolean
  actions?: string[]
  fields: PluginTabField[]
  columns?: Array<string | { key: string; label: string }>
}

export interface UiManifestData {
  version?: string
  plugins?: string[]
  admin_tabs: PluginAdminTab[]
  card_renderers?: string[]
}

/**
 * Enterprise composable driving Streamable HTTP / SSE consumption and PyHarness v0.6.0
 * Dual-Workbench APIs with:
 * - Dynamic JWT Bearer / X-API-Key authentication & local account login / demo switching
 * - Multi-session CRUD, persistent multi-turn conversation history, and in-place tree branching
 * - Live incremental thinking & token streaming with SSE sequence tracking (`lastSeq`)
 * - Disconnected stream resumption (`reconnectStream`), session forking (`forkSession`)
 * - Tenant-wide supervisor approval inbox (`fetchApprovalInbox` / `resolveInboxApproval`)
 * - Tamper-evident SHA-256 audit hash-chain verification (`verifyAuditChain`)
 * - Mid-turn steering & follow-ups, interactive clarification questions, offloaded artifacts
 * - Enterprise Knowledge Base upload/CRUD and full Admin Control Plane (FinOps, Skills,
 *   ACP Policies, Topic Guard, Long-Term Memories, and Scheduled Tasks)
 */
export function useHarnessStream(initialSessionId: string) {
  const sessionId = ref(initialSessionId)
  const authToken = ref('')
  const lastSeq = ref(0)
  const isRunning = ref(false)
  const answerText = ref('')
  const reasoningSteps = ref<string[]>([])
  const activeSkills = ref<string[]>([])
  const events = ref<StreamEventItem[]>([])
  const pendingApproval = ref<PendingApprovalCard | null>(null)
  const approvalInbox = ref<PendingApprovalCard[]>([])
  const lastTurnUsage = ref<Record<string, any> | null>(null)
  const auditVerification = ref<AuditVerificationResult | null>(null)
  const policyAlerts = ref<string[]>([])
  const subagentEvents = ref<Record<string, any>[]>([])
  const pendingQuestion = ref<PendingQuestionCard | null>(null)
  const artifacts = ref<ArtifactSummary[]>([])
  const selectedArtifact = ref<ArtifactDetail | null>(null)
  const activeBranch = ref<string>('main')
  const branches = ref<BranchInfo[]>([
    { branch_name: 'main', event_count: 0, is_active: true },
  ])
  const steeringNotices = ref<string[]>([])

  // v0.5.0 Enterprise Dual-Workbench reactive state
  const currentUser = ref<PrincipalInfo | null>(null)
  const demoAccounts = ref<DemoAccountItem[]>([])
  const sessions = ref<SessionSummaryItem[]>([])
  const chatMessages = ref<ChatMessageItem[]>([])
  const knowledgeDocs = ref<KnowledgeDocItem[]>([])
  const skillReadiness = ref<SkillReadinessItem[]>([])
  const adminOverview = ref<AdminOverviewData | null>(null)
  const memories = ref<MemoryItem[]>([])
  const scheduledTasks = ref<ScheduledTaskItem[]>([])
  const policyRules = ref<PolicyRuleItem[]>([])
  const topicRules = ref<TopicRuleItem[]>([])
  const uiManifest = ref<UiManifestData | null>(null)

  const MAX_WATERFALL_EVENTS = 300
  const MAX_SEEN_EVENT_IDS = 2000

  let abortController: AbortController | null = null
  const seenEventIds = new Set<string>()

  function rememberEventId(id: string) {
    if (!id) return
    seenEventIds.add(id)
    while (seenEventIds.size > MAX_SEEN_EVENT_IDS) {
      const oldest = seenEventIds.values().next().value
      if (oldest === undefined) break
      seenEventIds.delete(oldest)
    }
  }

  function buildHeaders(extra: Record<string, string> = {}): Record<string, string> {
    const headers: Record<string, string> = { ...extra }
    const token = authToken.value.trim()
    if (token) {
      if (token.startsWith('eyJ')) {
        headers['Authorization'] = `Bearer ${token}`
      } else {
        headers['X-API-Key'] = token
      }
    }
    return headers
  }

  async function readErrorDetail(resp: Response): Promise<string> {
    let detail = `HTTP ${resp.status}`
    try {
      const err = await resp.json()
      if (err?.detail) {
        if (typeof err.detail === 'string') {
          detail += `: ${err.detail}`
        } else if (typeof err.detail === 'object') {
          const obj = err.detail as Record<string, any>
          detail += `: ${obj.reason || obj.redirect_message || JSON.stringify(obj)}`
        }
      }
    } catch {
      // Ignore non-JSON error body
    }
    return detail
  }

  function resetSessionRuntimeState() {
    lastSeq.value = 0
    seenEventIds.clear()
    events.value = []
    reasoningSteps.value = []
    activeSkills.value = []
    pendingApproval.value = null
    pendingQuestion.value = null
    steeringNotices.value = []
    artifacts.value = []
    selectedArtifact.value = null
    auditVerification.value = null
    policyAlerts.value = []
    subagentEvents.value = []
  }

  function normalizeQuestionOptions(rawOptions: unknown): QuestionOptionItem[] {
    if (!Array.isArray(rawOptions)) return []
    const normalized: QuestionOptionItem[] = []
    rawOptions.forEach((item, idx) => {
      if (typeof item === 'string') {
        const label = item.trim()
        if (label) {
          normalized.push({ id: `opt_${idx + 1}`, label })
        }
      } else if (item && typeof item === 'object') {
        const obj = item as Record<string, any>
        const id = String(obj.id || `opt_${idx + 1}`)
        const label = String(obj.label || obj.text || obj.title || id)
        const description = obj.description ? String(obj.description) : undefined
        normalized.push(description ? { id, label, description } : { id, label })
      }
    })
    return normalized
  }

  function upsertSubagentEvent(eventName: string, payload: Record<string, any>) {
    const subId = payload.subagent_session_id
    const now = new Date().toLocaleTimeString()
    if (eventName === 'subagent_start') {
      subagentEvents.value.push({
        type: 'start',
        status: 'running',
        ...payload,
        timestamp: now,
      })
      return
    }
    if (eventName === 'subagent_complete') {
      if (subId) {
        const idx = subagentEvents.value.findIndex((item) => item.subagent_session_id === subId)
        if (idx >= 0) {
          subagentEvents.value[idx] = {
            ...subagentEvents.value[idx],
            type: 'complete',
            ...payload,
            completed_at: now,
          }
          return
        }
      }
      subagentEvents.value.push({
        type: 'complete',
        ...payload,
        timestamp: now,
      })
    }
  }

  function appendAssistantDelta(delta: string) {
    if (!delta) return
    const lastMsg = chatMessages.value[chatMessages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant') {
      lastMsg.content += delta
    } else {
      chatMessages.value.push({ role: 'assistant', content: delta })
    }
  }

  function handleStreamEvent(
    eventName: string,
    parsed: Record<string, any>,
    seqNum: number | undefined,
    stepIndexMap: Map<number, number>,
    isReplay = false
  ) {
    const payload = parsed.payload || {}
    const effectiveSeq =
      typeof seqNum === 'number' && !Number.isNaN(seqNum)
        ? seqNum
        : typeof parsed.seq === 'number' && !Number.isNaN(parsed.seq)
          ? parsed.seq
          : undefined
    const eventId =
      parsed.event_id ||
      (effectiveSeq !== undefined
        ? `seq_${effectiveSeq}_${eventName}`
        : `${Date.now()}_${Math.random()}`)

    if (parsed.event_id && seenEventIds.has(String(parsed.event_id))) {
      return
    }
    if (isReplay && effectiveSeq !== undefined && effectiveSeq > 0 && effectiveSeq <= lastSeq.value) {
      return
    }
    if (parsed.event_id) {
      rememberEventId(String(parsed.event_id))
    }
    if (effectiveSeq !== undefined && effectiveSeq > lastSeq.value) {
      lastSeq.value = effectiveSeq
    }

    events.value.push({
      id: String(eventId),
      seq: effectiveSeq,
      eventType: eventName,
      payload,
      timestamp: new Date().toLocaleTimeString(),
    })
    if (events.value.length > MAX_WATERFALL_EVENTS) {
      events.value.splice(0, events.value.length - MAX_WATERFALL_EVENTS)
    }

    if (eventName === 'turn_start') {
      const lastMsg = chatMessages.value[chatMessages.value.length - 1]
      if (
        isReplay &&
        payload.user_input &&
        (!lastMsg ||
          (lastMsg.role !== 'user' && !(lastMsg.role === 'assistant' && !lastMsg.content)))
      ) {
        chatMessages.value.push({ role: 'user', content: String(payload.user_input) })
      }
      const tail = chatMessages.value[chatMessages.value.length - 1]
      if (!tail || tail.role !== 'assistant' || tail.content !== '') {
        chatMessages.value.push({ role: 'assistant', content: '' })
        answerText.value = ''
      }
      return
    }

    if (eventName === 'skills_activated') {
      activeSkills.value = payload.skills || []
    } else if (eventName === 'thinking' && payload.reasoning) {
      const stepNum = Number(payload.step || 1)
      if (payload.delta && stepIndexMap.has(stepNum)) {
        const arrIdx = stepIndexMap.get(stepNum)!
        reasoningSteps.value[arrIdx] += payload.reasoning
      } else {
        stepIndexMap.set(stepNum, reasoningSteps.value.length)
        reasoningSteps.value.push(payload.reasoning)
      }
    } else if (eventName === 'approval_required') {
      const reqActor = payload.requester_id || payload.requester
      pendingApproval.value = {
        approval_id: payload.approval_id,
        session_id: payload.session_id || sessionId.value,
        turn_id: payload.turn_id,
        tool_name: payload.tool_name,
        arguments: payload.arguments || {},
        reason: payload.reason || '',
        requester: reqActor,
        requester_id: payload.requester_id,
      }
    } else if (eventName === 'approval_resolved') {
      if (!pendingApproval.value || pendingApproval.value.approval_id === payload.approval_id) {
        pendingApproval.value = null
      }
    } else if (eventName === 'token_delta') {
      const delta = String(payload.content || '')
      answerText.value += delta
      appendAssistantDelta(delta)
    } else if (eventName === 'turn_complete') {
      lastTurnUsage.value = payload.usage || null
      if (payload.final_answer) {
        const finalText = String(payload.final_answer)
        if (!answerText.value) {
          answerText.value = finalText
        }
        const lastMsg = chatMessages.value[chatMessages.value.length - 1]
        if (lastMsg && lastMsg.role === 'assistant' && !lastMsg.content) {
          lastMsg.content = finalText
        }
      }
    } else if (eventName === 'policy_evaluated') {
      const action = String(
        payload.action ||
          payload.decision ||
          payload.would_action ||
          payload.effect ||
          (payload.allowed === false ? 'deny' : 'allow')
      )
      const ruleId = String(
        payload.rule_id || payload.rule_name || payload.rule || payload.policy || ''
      )
      const toolName = String(payload.tool_name || '')
      const mode = payload.mode ? String(payload.mode) : ''
      const reason = String(payload.reason || payload.detail || '')
      if (action !== 'allow' || payload.allowed === false) {
        const tag = mode ? `[Policy:${mode}/${action}]` : `[Policy:${action}]`
        const parts = [tag, toolName, ruleId ? `(${ruleId})` : '', reason].filter(Boolean)
        policyAlerts.value.push(parts.join(' '))
      }
    } else if (eventName === 'security_alert') {
      const toolName = String(payload.tool_name || '')
      const redactions: string[] = Array.isArray(payload.redactions)
        ? payload.redactions.map(String)
        : []
      const injectionDetected = Boolean(payload.injection_detected)
      const matchedPatterns: string[] = Array.isArray(payload.matched_injection_patterns)
        ? payload.matched_injection_patterns.map(String)
        : []
      const details: string[] = []
      if (redactions.length > 0) {
        details.push(`DLP 脱敏: ${redactions.join(', ')}`)
      }
      if (injectionDetected) {
        details.push(
          matchedPatterns.length > 0
            ? `疑似提示注入: ${matchedPatterns.join(', ')}`
            : '疑似间接提示注入'
        )
      }
      if (details.length > 0) {
        const prefix = toolName ? `[Security Alert:${toolName}]` : '[Security Alert]'
        policyAlerts.value.push(`${prefix} ${details.join(' | ')}`)
      } else {
        const alertType = String(
          payload.alert_type || payload.category || payload.severity || toolName || 'security'
        )
        const msg = String(
          payload.message || payload.reason || payload.detail || JSON.stringify(payload)
        )
        policyAlerts.value.push(`[Security Alert:${alertType}] ${msg}`)
      }
    } else if (eventName === 'subagent_start' || eventName === 'subagent_complete') {
      upsertSubagentEvent(eventName, payload)
    } else if (eventName === 'question_required') {
      pendingQuestion.value = {
        question_id: String(payload.question_id || ''),
        session_id: String(payload.session_id || sessionId.value),
        turn_id: payload.turn_id ? String(payload.turn_id) : undefined,
        question: String(payload.question || ''),
        options: normalizeQuestionOptions(payload.options),
        allow_free_text: payload.allow_free_text !== false,
        multi_select: Boolean(payload.multi_select),
      }
    } else if (eventName === 'question_answered') {
      if (
        pendingQuestion.value &&
        (!payload.question_id || pendingQuestion.value.question_id === String(payload.question_id))
      ) {
        pendingQuestion.value = null
      }
    } else if (eventName === 'artifact_created') {
      const artId = String(payload.artifact_id || '')
      if (artId) {
        const summary: ArtifactSummary = {
          artifact_id: artId,
          session_id: payload.session_id ? String(payload.session_id) : sessionId.value,
          tool_name: String(payload.tool_name || 'tool'),
          char_count: Number(payload.char_count ?? payload.total_chars ?? 0),
          preview: String(payload.preview || ''),
          created_at_ms:
            payload.created_at_ms !== undefined ? Number(payload.created_at_ms) : undefined,
        }
        const idx = artifacts.value.findIndex((a) => a.artifact_id === artId)
        if (idx >= 0) {
          artifacts.value[idx] = { ...artifacts.value[idx], ...summary }
        } else {
          artifacts.value.push(summary)
        }
      }
    } else if (eventName === 'turn_steered') {
      steeringNotices.value.push(`[⚡ Steered] ${payload.content || ''}`)
    } else if (eventName === 'followup_enqueued') {
      steeringNotices.value.push(`[📥 Follow-up] ${payload.content || ''}`)
    } else if (eventName === 'branch_switched') {
      const nextBranch = String(payload.branch_name || 'main')
      activeBranch.value = nextBranch
      const hasBranch = branches.value.some((b) => b.branch_name === nextBranch)
      if (hasBranch) {
        branches.value = branches.value.map((b) => ({
          ...b,
          is_active: b.branch_name === nextBranch,
        }))
      } else {
        branches.value = [
          ...branches.value.map((b) => ({ ...b, is_active: false })),
          { branch_name: nextBranch, event_count: 0, is_active: true },
        ]
      }
    }
  }

  async function consumeSseResponse(
    resp: Response,
    stepIndexMap: Map<number, number>,
    isReplay = false
  ) {
    if (!resp.ok || !resp.body) {
      throw new Error(await readErrorDetail(resp))
    }

    const reader = resp.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    const processFrames = (frames: string[]) => {
      for (const frame of frames) {
        if (!frame.trim()) continue
        let eventName = 'message'
        let dataLine = ''
        let idLine = ''
        for (const rawLine of frame.split(/\r?\n/)) {
          if (rawLine.startsWith('id:')) idLine = rawLine.slice(3).trim()
          else if (rawLine.startsWith('event:')) eventName = rawLine.slice(6).trim()
          else if (rawLine.startsWith('data:')) {
            const piece = rawLine.slice(5).trimStart()
            dataLine = dataLine ? `${dataLine}\n${piece}` : piece
          }
        }
        if (!dataLine) continue
        try {
          const parsed = JSON.parse(dataLine)
          const parsedSeq = idLine ? Number(idLine) : undefined
          handleStreamEvent(eventName, parsed, parsedSeq, stepIndexMap, isReplay)
        } catch {
          // Ignore malformed keepalive/comment frames
        }
      }
    }

    try {
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split(/\r?\n\r?\n/)
        buffer = frames.pop() || ''
        processFrames(frames)
      }
      buffer += decoder.decode()
      if (buffer.trim()) {
        processFrames(buffer.split(/\r?\n\r?\n/))
      }
    } finally {
      try {
        reader.releaseLock()
      } catch {
        // Ignore if reader lock is already released
      }
    }
  }

  async function sendMessage(message: string) {
    isRunning.value = true
    answerText.value = ''
    reasoningSteps.value = []
    activeSkills.value = []
    pendingApproval.value = null
    pendingQuestion.value = null
    steeringNotices.value = []
    policyAlerts.value = []
    subagentEvents.value = []
    chatMessages.value.push({ role: 'user', content: message })
    chatMessages.value.push({ role: 'assistant', content: '' })
    const myController = new AbortController()
    abortController = myController
    const stepIndexMap = new Map<number, number>()

    let clientTz = 'UTC'
    try {
      clientTz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
    } catch {
      clientTz = 'UTC'
    }

    try {
      const resp = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ session_id: sessionId.value, message, timezone: clientTz }),
        signal: myController.signal,
      })
      await consumeSseResponse(resp, stepIndexMap, false)
    } catch (err: any) {
      if (err?.name !== 'AbortError') {
        const errText = `\n[Stream Error] ${err?.message || err}`
        answerText.value += errText
        appendAssistantDelta(errText)
      }
    } finally {
      if (abortController === myController) {
        isRunning.value = false
        abortController = null
        await fetchSessions()
      }
    }
  }

  async function reconnectStream() {
    if (isRunning.value) return
    isRunning.value = true
    const myController = new AbortController()
    abortController = myController
    const stepIndexMap = new Map<number, number>()

    try {
      const url = `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/stream?after_seq=${lastSeq.value}`
      const resp = await fetch(url, {
        method: 'GET',
        headers: buildHeaders({ Accept: 'text/event-stream' }),
        signal: myController.signal,
      })
      await consumeSseResponse(resp, stepIndexMap, true)
    } catch (err: any) {
      if (err?.name !== 'AbortError') {
        policyAlerts.value.push(`[Reconnect Error] ${err?.message || err}`)
      }
    } finally {
      if (abortController === myController) {
        isRunning.value = false
        abortController = null
      }
    }
  }

  async function cancelTurn() {
    try {
      await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId.value)}/cancel`, {
        method: 'POST',
        headers: buildHeaders(),
      })
    } finally {
      abortController?.abort()
      isRunning.value = false
    }
  }

  async function forkSession(atSeq?: number) {
    const body = atSeq !== undefined ? { at_seq: atSeq } : {}
    const resp = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId.value)}/fork`, {
      method: 'POST',
      headers: buildHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    })
    if (!resp.ok) {
      policyAlerts.value.push(`[Fork Error] ${await readErrorDetail(resp)}`)
      return null
    }
    const data = await resp.json()
    const newSid = data.new_session_id || data.session_id
    if (newSid) {
      sessionId.value = newSid
      resetSessionRuntimeState()
      lastSeq.value = Number(data.last_seq ?? 0)
      activeBranch.value = 'main'
      branches.value = [{ branch_name: 'main', event_count: 0, is_active: true }]
      const forkMsg = `[Forked] 已切换至新分支会话 ${newSid}（原会话分叉点 seq=${atSeq ?? 'latest'}）。`
      answerText.value = forkMsg
      chatMessages.value = [{ role: 'assistant', content: forkMsg }]
      await fetchSessions()
    }
    return data
  }

  async function resolveApproval(approved: boolean, note = '') {
    if (!pendingApproval.value) return
    const id = pendingApproval.value.approval_id
    const resp = await fetch(`/api/v1/approvals/${encodeURIComponent(id)}/resolve`, {
      method: 'POST',
      headers: buildHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ approved, reviewer: 'web_operator', note }),
    })
    if (!resp.ok) {
      policyAlerts.value.push(`[Approval Blocked] ${await readErrorDetail(resp)}`)
      return
    }
    pendingApproval.value = null
  }

  async function fetchApprovalInbox() {
    try {
      const resp = await fetch('/api/v1/approvals', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Inbox Error] ${await readErrorDetail(resp)}`)
        return []
      }
      const data = await resp.json()
      const rawItems: PendingApprovalCard[] = data.pending || data.approvals || []
      approvalInbox.value = rawItems.map((item) => ({
        ...item,
        requester: item.requester_id || item.requester,
        requester_id: item.requester_id || item.requester,
      }))
      return approvalInbox.value
    } catch (err: any) {
      policyAlerts.value.push(`[Inbox Error] ${err?.message || err}`)
      return []
    }
  }

  async function resolveInboxApproval(approvalId: string, approved: boolean, note = '') {
    const resp = await fetch(`/api/v1/approvals/${encodeURIComponent(approvalId)}/resolve`, {
      method: 'POST',
      headers: buildHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ approved, reviewer: 'web_supervisor', note }),
    })
    if (!resp.ok) {
      policyAlerts.value.push(`[Inbox Approval Error] ${await readErrorDetail(resp)}`)
      return false
    }
    approvalInbox.value = approvalInbox.value.filter((a) => a.approval_id !== approvalId)
    if (pendingApproval.value?.approval_id === approvalId) {
      pendingApproval.value = null
    }
    return true
  }

  async function verifyAuditChain() {
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/audit/verify`,
        {
          method: 'GET',
          headers: buildHeaders(),
        }
      )
      if (!resp.ok) {
        const detail = await readErrorDetail(resp)
        auditVerification.value = { valid: false, detail, event_count: 0 }
        return auditVerification.value
      }
      const data = await resp.json()
      auditVerification.value = {
        valid: Boolean(data.valid),
        detail: String(
          data.detail ||
            data.message ||
            (data.valid ? 'SHA-256 hash chain intact' : 'Hash chain mismatch')
        ),
        event_count: Number(data.event_count ?? data.checked_events ?? 0),
      }
      return auditVerification.value
    } catch (err: any) {
      auditVerification.value = {
        valid: false,
        detail: String(err?.message || err),
        event_count: 0,
      }
      return auditVerification.value
    }
  }

  async function sendSteer(message: string): Promise<boolean> {
    const content = message.trim()
    if (!content) return false
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/steer`,
        {
          method: 'POST',
          headers: buildHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ message: content }),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Steer Error] ${await readErrorDetail(resp)}`)
        return false
      }
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Steer Error] ${err?.message || err}`)
      return false
    }
  }

  async function sendFollowup(message: string): Promise<boolean> {
    const content = message.trim()
    if (!content) return false
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/followup`,
        {
          method: 'POST',
          headers: buildHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ message: content }),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Follow-up Error] ${await readErrorDetail(resp)}`)
        return false
      }
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Follow-up Error] ${err?.message || err}`)
      return false
    }
  }

  async function answerQuestion(selectedOptions: string[], freeText = ''): Promise<boolean> {
    const qid = pendingQuestion.value?.question_id
    if (!qid) return false
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/questions/${encodeURIComponent(qid)}/answer`,
        {
          method: 'POST',
          headers: buildHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            selected_options: selectedOptions,
            free_text: freeText,
          }),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Question Error] ${await readErrorDetail(resp)}`)
        return false
      }
      pendingQuestion.value = null
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Question Error] ${err?.message || err}`)
      return false
    }
  }

  async function inspectArtifact(artifactId: string): Promise<ArtifactDetail | null> {
    if (!artifactId) return null
    try {
      const resp = await fetch(
        `/api/v1/artifacts/${encodeURIComponent(artifactId)}?offset=0&limit=8000`,
        {
          method: 'GET',
          headers: buildHeaders(),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Artifact Error] ${await readErrorDetail(resp)}`)
        return null
      }
      const data = await resp.json()
      const detail: ArtifactDetail = {
        artifact_id: String(data.artifact_id || artifactId),
        tool_name: String(data.tool_name || 'tool'),
        offset: Number(data.offset ?? 0),
        limit: Number(data.limit ?? 8000),
        total_chars: Number(
          data.total_chars ?? data.char_count ?? String(data.content || '').length
        ),
        has_more: Boolean(data.has_more),
        content: String(data.content ?? ''),
      }
      selectedArtifact.value = detail
      return detail
    } catch (err: any) {
      policyAlerts.value.push(`[Artifact Error] ${err?.message || err}`)
      return null
    }
  }

  function closeArtifactViewer(): void {
    selectedArtifact.value = null
  }

  async function loadSessionMessages(sid: string): Promise<ChatMessageItem[]> {
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sid)}/messages`,
        {
          method: 'GET',
          headers: buildHeaders(),
        }
      )
      if (!resp.ok) {
        chatMessages.value = []
        answerText.value = ''
        return []
      }
      const data = await resp.json()
      const rawMessages: unknown[] = Array.isArray(data.messages) ? data.messages : []
      const normalized: ChatMessageItem[] = rawMessages
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          role: String(item.role || 'assistant'),
          content: String(item.content || ''),
          name: item.name ?? null,
          tool_call_id: item.tool_call_id ?? null,
        }))
      chatMessages.value = normalized
      if (data.active_branch) {
        activeBranch.value = String(data.active_branch)
      }
      if (data.last_seq !== undefined && data.last_seq !== null) {
        const parsedLastSeq = Number(data.last_seq)
        if (Number.isFinite(parsedLastSeq) && parsedLastSeq >= 0) {
          lastSeq.value = parsedLastSeq
        }
      }
      const lastAssistant = [...normalized].reverse().find((m) => m.role === 'assistant')
      answerText.value = lastAssistant ? lastAssistant.content : ''
      return normalized
    } catch {
      chatMessages.value = []
      answerText.value = ''
      return []
    }
  }

  async function fetchSessionTree(): Promise<BranchInfo[]> {
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/tree`,
        {
          method: 'GET',
          headers: buildHeaders(),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Tree Error] ${await readErrorDetail(resp)}`)
        return branches.value
      }
      const data = await resp.json()
      const active = String(data.active_branch || activeBranch.value || 'main')
      const rawBranches: unknown[] = Array.isArray(data.branches) ? data.branches : []
      const normalized: BranchInfo[] = rawBranches
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => {
          const name = String(item.branch_name || item.name || 'main')
          return {
            branch_name: name,
            base_event_id: item.base_event_id ?? null,
            head_event_id: item.head_event_id ?? null,
            event_count: Number(item.event_count ?? 0),
            is_active: item.is_active !== undefined ? Boolean(item.is_active) : name === active,
          }
        })
      activeBranch.value = active
      branches.value =
        normalized.length > 0
          ? normalized
          : [{ branch_name: active, event_count: 0, is_active: true }]
      return branches.value
    } catch (err: any) {
      policyAlerts.value.push(`[Tree Error] ${err?.message || err}`)
      return branches.value
    }
  }

  async function createBranch(branchName: string): Promise<boolean> {
    const trimmed = branchName.trim()
    if (!trimmed) return false
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/branches`,
        {
          method: 'POST',
          headers: buildHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ branch_name: trimmed, switch: true }),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Branch Create Error] ${await readErrorDetail(resp)}`)
        return false
      }
      activeBranch.value = trimmed
      await fetchSessionTree()
      await loadSessionMessages(sessionId.value)
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Branch Create Error] ${err?.message || err}`)
      return false
    }
  }

  async function switchBranch(branchName: string): Promise<boolean> {
    const trimmed = branchName.trim()
    if (!trimmed) return false
    try {
      const resp = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId.value)}/branches/${encodeURIComponent(trimmed)}/switch`,
        {
          method: 'POST',
          headers: buildHeaders({ 'Content-Type': 'application/json' }),
        }
      )
      if (!resp.ok) {
        policyAlerts.value.push(`[Branch Switch Error] ${await readErrorDetail(resp)}`)
        return false
      }
      activeBranch.value = trimmed
      await fetchSessionTree()
      await loadSessionMessages(sessionId.value)
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Branch Switch Error] ${err?.message || err}`)
      return false
    }
  }

  // -------------------------------------------------------------------------
  // v0.5.0 Auth & Account Switching APIs
  // -------------------------------------------------------------------------

  async function fetchAuthMe(): Promise<PrincipalInfo | null> {
    try {
      const resp = await fetch('/api/v1/auth/me', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        currentUser.value = null
        return null
      }
      const data = await resp.json()
      const p = (data.principal || data) as Record<string, any>
      const info: PrincipalInfo = {
        user_id: String(p.user_id || 'anonymous'),
        tenant_id: String(p.tenant_id || 'default'),
        department: String(p.department || 'default'),
        roles: Array.isArray(p.roles) ? p.roles.map(String) : [],
        daily_token_quota:
          p.daily_token_quota !== undefined ? Number(p.daily_token_quota) : undefined,
        daily_cost_limit_usd:
          p.daily_cost_limit_usd !== undefined ? Number(p.daily_cost_limit_usd) : undefined,
        auth_method: String(p.auth_method || 'dev_anonymous'),
        is_admin: Boolean(p.is_admin),
        auth_mode: data.auth_mode ? String(data.auth_mode) : undefined,
        enforce_four_eyes:
          data.enforce_four_eyes !== undefined ? Boolean(data.enforce_four_eyes) : undefined,
      }
      currentUser.value = info
      return info
    } catch {
      currentUser.value = null
      return null
    }
  }

  async function fetchDemoAccounts(): Promise<DemoAccountItem[]> {
    try {
      const resp = await fetch('/api/v1/auth/demo-accounts', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        demoAccounts.value = []
        return []
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.accounts)
        ? data.accounts
        : Array.isArray(data.demo_accounts)
          ? data.demo_accounts
          : []
      demoAccounts.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          username: String(item.username || ''),
          password: item.password ? String(item.password) : undefined,
          display_name: String(item.display_name || item.username || ''),
          description: String(item.description || ''),
          user_id: String(item.user_id || item.username || ''),
          tenant_id: String(item.tenant_id || 'default'),
          department: String(item.department || 'default'),
          roles: Array.isArray(item.roles) ? item.roles.map(String) : [],
        }))
      return demoAccounts.value
    } catch {
      demoAccounts.value = []
      return []
    }
  }

  async function loginWithPassword(
    username: string,
    password: string
  ): Promise<{ ok: boolean; error?: string }> {
    const cleanUser = username.trim()
    if (!cleanUser || !password) {
      return { ok: false, error: '请输入用户名和密码' }
    }
    try {
      const resp = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: cleanUser, password }),
      })
      if (!resp.ok) {
        return { ok: false, error: await readErrorDetail(resp) }
      }
      const data = await resp.json()
      const token = String(data.access_token || data.token || '')
      if (!token) {
        return { ok: false, error: '服务端未返回访问令牌' }
      }
      authToken.value = token
      createNewSession()
      await fetchAuthMe()
      await Promise.all([fetchSessions(), fetchApprovalInbox(), fetchUiManifest()])
      return { ok: true }
    } catch (err: any) {
      return { ok: false, error: String(err?.message || err) }
    }
  }

  async function logoutAuth(): Promise<void> {
    try {
      await fetch('/api/v1/auth/logout', {
        method: 'POST',
        headers: buildHeaders(),
      })
    } catch {
      // Best-effort server logout
    }
    authToken.value = ''
    currentUser.value = null
    approvalInbox.value = []
    adminOverview.value = null
    createNewSession()
    await fetchAuthMe()
    await Promise.all([fetchSessions(), fetchApprovalInbox(), fetchUiManifest()])
  }

  // -------------------------------------------------------------------------
  // v0.5.0 Multi-Session CRUD APIs
  // -------------------------------------------------------------------------

  async function fetchSessions(search?: string): Promise<SessionSummaryItem[]> {
    try {
      const qs = search && search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
      const resp = await fetch(`/api/v1/sessions${qs}`, {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        return sessions.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.sessions) ? data.sessions : []
      sessions.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          session_id: String(item.session_id || ''),
          title: String(item.title || ''),
          project_id: String(item.project_id || 'default'),
          tenant_id: String(item.tenant_id || 'default'),
          owner_user_id: String(item.owner_user_id || 'anonymous'),
          active_branch: String(item.active_branch || 'main'),
          event_count: Number(item.event_count ?? 0),
          created_at_ms: Number(item.created_at_ms ?? 0),
          updated_at_ms: Number(item.updated_at_ms ?? item.created_at_ms ?? 0),
        }))
      return sessions.value
    } catch {
      return sessions.value
    }
  }

  async function selectSession(sid: string): Promise<void> {
    const cleanSid = sid.trim()
    if (!cleanSid || isRunning.value) return
    sessionId.value = cleanSid
    resetSessionRuntimeState()
    await loadSessionMessages(cleanSid)
    await fetchSessionTree()
  }

  function createNewSession(): string {
    const newSid = `web_${Math.random().toString(36).slice(2, 8)}`
    sessionId.value = newSid
    resetSessionRuntimeState()
    chatMessages.value = []
    answerText.value = ''
    activeBranch.value = 'main'
    branches.value = [{ branch_name: 'main', event_count: 0, is_active: true }]
    return newSid
  }

  async function renameSession(sid: string, title: string): Promise<boolean> {
    const cleanTitle = title.trim()
    if (!sid || !cleanTitle) return false
    try {
      const resp = await fetch(`/api/v1/sessions/${encodeURIComponent(sid)}`, {
        method: 'PATCH',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ title: cleanTitle }),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Rename Session Error] ${await readErrorDetail(resp)}`)
        return false
      }
      sessions.value = sessions.value.map((s) =>
        s.session_id === sid ? { ...s, title: cleanTitle } : s
      )
      await fetchSessions()
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Rename Session Error] ${err?.message || err}`)
      return false
    }
  }

  async function deleteSession(sid: string): Promise<boolean> {
    if (!sid) return false
    try {
      const resp = await fetch(`/api/v1/sessions/${encodeURIComponent(sid)}`, {
        method: 'DELETE',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Delete Session Error] ${await readErrorDetail(resp)}`)
        return false
      }
      sessions.value = sessions.value.filter((s) => s.session_id !== sid)
      if (sessionId.value === sid) {
        if (sessions.value.length > 0) {
          await selectSession(sessions.value[0].session_id)
        } else {
          createNewSession()
        }
      }
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Delete Session Error] ${err?.message || err}`)
      return false
    }
  }

  // -------------------------------------------------------------------------
  // v0.5.0 Knowledge Base Upload & Document CRUD APIs
  // -------------------------------------------------------------------------

  async function uploadKnowledgeFile(
    filename: string,
    base64Content: string,
    visibility?: string
  ): Promise<Record<string, any> | null> {
    const cleanName = filename.trim()
    if (!cleanName || !base64Content) return null
    try {
      const payload: Record<string, any> = {
        filename: cleanName,
        content_base64: base64Content,
      }
      if (visibility) {
        payload.visibility = visibility
      }
      const resp = await fetch('/api/v1/rag/upload', {
        method: 'POST',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Upload Error] ${await readErrorDetail(resp)}`)
        return null
      }
      const data = await resp.json()
      await fetchKnowledgeDocs()
      return data
    } catch (err: any) {
      policyAlerts.value.push(`[Upload Error] ${err?.message || err}`)
      return null
    }
  }

  async function fetchKnowledgeDocs(): Promise<KnowledgeDocItem[]> {
    try {
      const resp = await fetch('/api/v1/rag/documents', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Knowledge Docs Error] ${await readErrorDetail(resp)}`)
        return knowledgeDocs.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.documents) ? data.documents : []
      knowledgeDocs.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          doc_id: String(item.doc_id || ''),
          source: String(item.source || ''),
          tenant_id: item.tenant_id ?? null,
          visibility: String(item.visibility || 'private'),
          chunk_count: Number(item.chunk_count ?? 0),
          parent_count: Number(item.parent_count ?? 0),
          preview: item.preview ? String(item.preview) : undefined,
          metadata:
            item.metadata && typeof item.metadata === 'object'
              ? (item.metadata as Record<string, string>)
              : undefined,
        }))
      return knowledgeDocs.value
    } catch (err: any) {
      policyAlerts.value.push(`[Knowledge Docs Error] ${err?.message || err}`)
      return knowledgeDocs.value
    }
  }

  async function deleteKnowledgeDoc(docId: string): Promise<boolean> {
    if (!docId) return false
    try {
      const resp = await fetch(`/api/v1/rag/documents/${encodeURIComponent(docId)}`, {
        method: 'DELETE',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Delete Doc Error] ${await readErrorDetail(resp)}`)
        return false
      }
      knowledgeDocs.value = knowledgeDocs.value.filter((d) => d.doc_id !== docId)
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Delete Doc Error] ${err?.message || err}`)
      return false
    }
  }

  // -------------------------------------------------------------------------
  // v0.5.0 Admin Control Plane APIs
  // -------------------------------------------------------------------------

  async function fetchAdminOverview(): Promise<AdminOverviewData | null> {
    try {
      const resp = await fetch('/api/v1/admin/overview', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Admin Overview Error] ${await readErrorDetail(resp)}`)
        adminOverview.value = null
        return null
      }
      const data = (await resp.json()) as AdminOverviewData
      adminOverview.value = data
      return data
    } catch (err: any) {
      policyAlerts.value.push(`[Admin Overview Error] ${err?.message || err}`)
      adminOverview.value = null
      return null
    }
  }

  async function fetchSkillReadiness(): Promise<SkillReadinessItem[]> {
    try {
      const resp = await fetch('/api/v1/skills/readiness', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Skills Error] ${await readErrorDetail(resp)}`)
        return skillReadiness.value
      }
      const data = await resp.json()
      const statsMap: Record<string, Record<string, any>> =
        data.invocation_stats && typeof data.invocation_stats === 'object'
          ? data.invocation_stats
          : {}
      const raw: unknown[] = Array.isArray(data.skills) ? data.skills : []
      skillReadiness.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => {
          const name = String(item.skill_name || item.name || '')
          const stat = statsMap[name]
          return {
            skill_name: name,
            status: String(item.status || 'published'),
            ready: Boolean(item.ready),
            declared_tools: Array.isArray(item.declared_tools)
              ? item.declared_tools.map(String)
              : [],
            missing_tools: Array.isArray(item.missing_tools)
              ? item.missing_tools.map(String)
              : [],
            warnings: Array.isArray(item.warnings) ? item.warnings.map(String) : [],
            invocations: stat ? Number(stat.invocations ?? 0) : 0,
            last_invoked_at_ms: stat?.last_invoked_at_ms ?? null,
          }
        })
      return skillReadiness.value
    } catch (err: any) {
      policyAlerts.value.push(`[Skills Error] ${err?.message || err}`)
      return skillReadiness.value
    }
  }

  async function updateSkillStatus(name: string, status: string): Promise<boolean> {
    if (!name || !status) return false
    try {
      const resp = await fetch(`/api/v1/skills/${encodeURIComponent(name)}/status`, {
        method: 'PATCH',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ status }),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Skill Update Error] ${await readErrorDetail(resp)}`)
        return false
      }
      await fetchSkillReadiness()
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Skill Update Error] ${err?.message || err}`)
      return false
    }
  }

  async function fetchPolicies(): Promise<PolicyRuleItem[]> {
    try {
      const resp = await fetch('/api/v1/admin/policies', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Policies Error] ${await readErrorDetail(resp)}`)
        return policyRules.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.rules) ? data.rules : []
      policyRules.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          id: String(item.id || ''),
          description: String(item.description || ''),
          mode: String(item.mode || 'enforce'),
          action: String(item.action || 'allow'),
          tools: Array.isArray(item.tools) ? item.tools.map(String) : [],
          roles: Array.isArray(item.roles) ? item.roles.map(String) : [],
          exclude_roles: Array.isArray(item.exclude_roles)
            ? item.exclude_roles.map(String)
            : undefined,
          arg_patterns:
            item.arg_patterns && typeof item.arg_patterns === 'object'
              ? (item.arg_patterns as Record<string, string>)
              : undefined,
          required_approver_roles: Array.isArray(item.required_approver_roles)
            ? item.required_approver_roles.map(String)
            : undefined,
          reason: item.reason ? String(item.reason) : undefined,
        }))
      return policyRules.value
    } catch (err: any) {
      policyAlerts.value.push(`[Policies Error] ${err?.message || err}`)
      return policyRules.value
    }
  }

  async function fetchTopics(): Promise<TopicRuleItem[]> {
    try {
      const resp = await fetch('/api/v1/admin/topics', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Topics Error] ${await readErrorDetail(resp)}`)
        return topicRules.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.rules) ? data.rules : []
      topicRules.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          rule_id: String(item.rule_id || ''),
          action: String(item.action || 'block'),
          keywords: Array.isArray(item.keywords) ? item.keywords.map(String) : [],
          regex: item.regex ? String(item.regex) : null,
          tenants: Array.isArray(item.tenants) ? item.tenants.map(String) : undefined,
          reason: item.reason ? String(item.reason) : undefined,
          redirect_message: item.redirect_message ? String(item.redirect_message) : undefined,
          enabled: item.enabled !== false,
        }))
      return topicRules.value
    } catch (err: any) {
      policyAlerts.value.push(`[Topics Error] ${err?.message || err}`)
      return topicRules.value
    }
  }

  async function fetchMemories(): Promise<MemoryItem[]> {
    try {
      const resp = await fetch('/api/v1/memories', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Memories Error] ${await readErrorDetail(resp)}`)
        return memories.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.memories) ? data.memories : []
      memories.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          memory_id: String(item.memory_id || ''),
          tenant_id: String(item.tenant_id || 'default'),
          user_id: String(item.user_id || 'anonymous'),
          project_id: String(item.project_id || 'default'),
          scope: String(item.scope || 'project'),
          category: String(item.category || 'fact'),
          content: String(item.content || ''),
          tags: Array.isArray(item.tags) ? item.tags.map(String) : [],
          created_at_ms: Number(item.created_at_ms ?? 0),
        }))
      return memories.value
    } catch (err: any) {
      policyAlerts.value.push(`[Memories Error] ${err?.message || err}`)
      return memories.value
    }
  }

  async function createMemory(
    content: string,
    scope: 'project' | 'global' = 'project'
  ): Promise<MemoryItem | null> {
    const clean = content.trim()
    if (!clean) return null
    try {
      const resp = await fetch('/api/v1/memories', {
        method: 'POST',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ content: clean, scope }),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Create Memory Error] ${await readErrorDetail(resp)}`)
        return null
      }
      const created = (await resp.json()) as MemoryItem
      await fetchMemories()
      return created
    } catch (err: any) {
      policyAlerts.value.push(`[Create Memory Error] ${err?.message || err}`)
      return null
    }
  }

  async function deleteMemory(id: string): Promise<boolean> {
    if (!id) return false
    try {
      const resp = await fetch(`/api/v1/memories/${encodeURIComponent(id)}`, {
        method: 'DELETE',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Delete Memory Error] ${await readErrorDetail(resp)}`)
        return false
      }
      memories.value = memories.value.filter((m) => m.memory_id !== id)
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Delete Memory Error] ${err?.message || err}`)
      return false
    }
  }

  async function fetchScheduledTasks(): Promise<ScheduledTaskItem[]> {
    try {
      const resp = await fetch('/api/v1/tasks/scheduled', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Scheduled Tasks Error] ${await readErrorDetail(resp)}`)
        return scheduledTasks.value
      }
      const data = await resp.json()
      const raw: unknown[] = Array.isArray(data.tasks) ? data.tasks : []
      scheduledTasks.value = raw
        .filter((item): item is Record<string, any> => Boolean(item && typeof item === 'object'))
        .map((item) => ({
          task_id: String(item.task_id || ''),
          name: String(item.name || ''),
          prompt: String(item.prompt || ''),
          interval_seconds:
            item.interval_seconds !== undefined && item.interval_seconds !== null
              ? Number(item.interval_seconds)
              : null,
          cron_expr: item.cron_expr ? String(item.cron_expr) : null,
          session_prefix: item.session_prefix ? String(item.session_prefix) : undefined,
          tenant_id: item.tenant_id ? String(item.tenant_id) : undefined,
          user_id: item.user_id ? String(item.user_id) : undefined,
          roles: Array.isArray(item.roles) ? item.roles.map(String) : undefined,
          enabled: item.enabled !== false,
          created_at_ms:
            item.created_at_ms !== undefined ? Number(item.created_at_ms) : undefined,
          last_run_at_ms:
            item.last_run_at_ms !== undefined && item.last_run_at_ms !== null
              ? Number(item.last_run_at_ms)
              : null,
          run_count: item.run_count !== undefined ? Number(item.run_count) : 0,
          last_status: item.last_status ? String(item.last_status) : null,
          last_artifact_id: item.last_artifact_id ? String(item.last_artifact_id) : null,
        }))
      return scheduledTasks.value
    } catch (err: any) {
      policyAlerts.value.push(`[Scheduled Tasks Error] ${err?.message || err}`)
      return scheduledTasks.value
    }
  }

  async function createScheduledTask(
    name: string,
    prompt: string,
    cronExpr?: string
  ): Promise<ScheduledTaskItem | null> {
    const cleanName = name.trim()
    const cleanPrompt = prompt.trim()
    if (!cleanName || !cleanPrompt) return null
    try {
      const cleanCron = cronExpr ? cronExpr.trim() : ''
      const payload: Record<string, any> = {
        name: cleanName,
        prompt: cleanPrompt,
      }
      if (cleanCron) {
        payload.cron_expr = cleanCron
      } else {
        payload.interval_seconds = 3600
      }
      const resp = await fetch('/api/v1/tasks/scheduled', {
        method: 'POST',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Create Task Error] ${await readErrorDetail(resp)}`)
        return null
      }
      const created = (await resp.json()) as ScheduledTaskItem
      await fetchScheduledTasks()
      return created
    } catch (err: any) {
      policyAlerts.value.push(`[Create Task Error] ${err?.message || err}`)
      return null
    }
  }

  async function runScheduledTaskNow(taskId: string): Promise<Record<string, any> | null> {
    if (!taskId) return null
    try {
      const resp = await fetch(`/api/v1/tasks/scheduled/${encodeURIComponent(taskId)}/run`, {
        method: 'POST',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Run Task Error] ${await readErrorDetail(resp)}`)
        return null
      }
      const run = await resp.json()
      await fetchScheduledTasks()
      return run
    } catch (err: any) {
      policyAlerts.value.push(`[Run Task Error] ${err?.message || err}`)
      return null
    }
  }

  // -------------------------------------------------------------------------
  // v0.6.0 Plugin UI Manifest & Dynamic Plugin Tab APIs
  // -------------------------------------------------------------------------

  function extractManifestTabs(manifest: unknown): Record<string, any>[] {
    const collected: Record<string, any>[] = []
    if (!manifest || typeof manifest !== 'object') return collected
    const obj = manifest as Record<string, any>

    const pushTab = (rawTab: unknown, fallbackPlugin?: string) => {
      if (!rawTab || typeof rawTab !== 'object') return
      const tabObj = rawTab as Record<string, any>
      collected.push(
        fallbackPlugin && !tabObj.plugin ? { ...tabObj, plugin: fallbackPlugin } : tabObj
      )
    }

    for (const key of ['admin_tabs', 'tabs', 'ui_tabs']) {
      if (Array.isArray(obj[key])) {
        obj[key].forEach((t: unknown) => pushTab(t, obj.plugin ? String(obj.plugin) : undefined))
      }
    }
    if (obj.tab && typeof obj.tab === 'object') {
      pushTab(obj.tab, obj.plugin ? String(obj.plugin) : undefined)
    }
    if (obj.admin_tab && typeof obj.admin_tab === 'object') {
      pushTab(obj.admin_tab, obj.plugin ? String(obj.plugin) : undefined)
    }

    for (const listKey of ['plugins', 'manifests']) {
      if (Array.isArray(obj[listKey])) {
        for (const entry of obj[listKey]) {
          if (!entry || typeof entry !== 'object') continue
          const entryObj = entry as Record<string, any>
          const pName = String(entryObj.plugin || entryObj.name || '')
          const nested = extractManifestTabs(entryObj)
          if (nested.length > 0) {
            nested.forEach((t) => pushTab(t, pName || undefined))
          } else if (entryObj.endpoint || entryObj.api_endpoint || Array.isArray(entryObj.fields)) {
            pushTab(entryObj, pName || undefined)
          }
        }
      }
    }

    const seen = new Set<string>()
    return collected.filter((t, idx) => {
      const k = String(t.id || t.tab_id || t.endpoint || idx)
      if (seen.has(k)) return false
      seen.add(k)
      return true
    })
  }

  async function fetchUiManifest(): Promise<UiManifestData | null> {
    try {
      const resp = await fetch('/api/v1/ui/manifest', {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        return null
      }
      const data = await resp.json()
      const rawTabs = extractManifestTabs(data)
      const adminTabs: PluginAdminTab[] = rawTabs.map((item, idx) => ({
        id: String(item.id || item.tab_id || item.key || item.plugin || `plugin_${idx}`),
        plugin: item.plugin ? String(item.plugin) : undefined,
        title: String(item.title || item.label || item.name || item.id || `Plugin ${idx + 1}`),
        subtitle: item.subtitle
          ? String(item.subtitle)
          : item.description
            ? String(item.description)
            : undefined,
        icon: item.icon ? String(item.icon) : '🧩',
        endpoint: String(item.endpoint || item.api_endpoint || ''),
        test_endpoint: item.test_endpoint ? String(item.test_endpoint) : undefined,
        delete_endpoint: item.delete_endpoint ? String(item.delete_endpoint) : undefined,
        id_field: item.id_field ? String(item.id_field) : undefined,
        items_key: item.items_key ? String(item.items_key) : undefined,
        supports_test: item.supports_test !== false,
        supports_delete: item.supports_delete !== false,
        actions: Array.isArray(item.actions)
          ? item.actions.map((a: unknown) => String(a).toLowerCase())
          : undefined,
        fields: Array.isArray(item.fields) ? (item.fields as PluginTabField[]) : [],
        columns: Array.isArray(item.columns) ? item.columns : undefined,
      }))
      uiManifest.value = {
        version: data?.version ? String(data.version) : undefined,
        plugins: Array.isArray(data?.plugins)
          ? data.plugins.map((p: unknown) =>
              typeof p === 'object' && p !== null
                ? String((p as Record<string, any>).plugin || (p as Record<string, any>).name || '')
                : String(p)
            )
          : undefined,
        admin_tabs: adminTabs,
        card_renderers: Array.isArray(data?.card_renderers)
          ? data.card_renderers.map(String)
          : undefined,
      }
      return uiManifest.value
    } catch {
      return null
    }
  }

  function extractPluginListItems(res: unknown, tab: PluginAdminTab): Record<string, any>[] {
    if (Array.isArray(res)) {
      return res.filter((x): x is Record<string, any> => Boolean(x && typeof x === 'object'))
    }
    if (!res || typeof res !== 'object') return []
    const obj = res as Record<string, any>
    if (tab.items_key && Array.isArray(obj[tab.items_key])) return obj[tab.items_key]
    if (Array.isArray(obj.items)) return obj.items
    if (Array.isArray(obj[tab.id])) return obj[tab.id]
    if (Array.isArray(obj.data)) return obj.data
    for (const val of Object.values(obj)) {
      if (Array.isArray(val)) return val
    }
    return []
  }

  async function fetchPluginItems(tab: PluginAdminTab): Promise<Record<string, any>[]> {
    if (!tab.endpoint) return []
    try {
      const resp = await fetch(tab.endpoint, {
        method: 'GET',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Plugin ${tab.title} Error] ${await readErrorDetail(resp)}`)
        return []
      }
      const data = await resp.json()
      return extractPluginListItems(data, tab)
    } catch (err: any) {
      policyAlerts.value.push(`[Plugin ${tab.title} Error] ${err?.message || err}`)
      return []
    }
  }

  async function createPluginItem(
    tab: PluginAdminTab,
    payload: Record<string, any>
  ): Promise<boolean> {
    if (!tab.endpoint) return false
    try {
      const resp = await fetch(tab.endpoint, {
        method: 'POST',
        headers: buildHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Plugin Create Error] ${await readErrorDetail(resp)}`)
        return false
      }
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Plugin Create Error] ${err?.message || err}`)
      return false
    }
  }

  async function testPluginItem(
    tab: PluginAdminTab,
    itemId: string
  ): Promise<{ ok: boolean; detail: string }> {
    if (!tab.endpoint || !itemId) return { ok: false, detail: 'Missing endpoint or item ID' }
    const base = tab.endpoint.replace(/\/$/, '')
    let url = `${base}/${encodeURIComponent(itemId)}/test`
    let body: Record<string, any> | undefined
    if (tab.test_endpoint) {
      if (/\{[^}]+\}/.test(tab.test_endpoint)) {
        url = tab.test_endpoint.replace(/\{[^}]+\}/g, encodeURIComponent(itemId))
      } else {
        url = tab.test_endpoint
        body = { id: itemId }
        if (tab.id_field) body[tab.id_field] = itemId
      }
    }
    try {
      const resp = await fetch(url, {
        method: 'POST',
        headers: buildHeaders(body ? { 'Content-Type': 'application/json' } : {}),
        body: body ? JSON.stringify(body) : undefined,
      })
      if (!resp.ok) {
        const detail = await readErrorDetail(resp)
        policyAlerts.value.push(`[Plugin Test Error] ${detail}`)
        return { ok: false, detail }
      }
      const data = await resp.json().catch(() => ({}))
      const ok = data?.delivered !== false && data?.ok !== false && data?.success !== false
      const detail = String(
        data?.message || data?.detail || (data?.status_code ? `HTTP ${data.status_code}` : '已发送')
      )
      return { ok, detail }
    } catch (err: any) {
      const detail = String(err?.message || err)
      policyAlerts.value.push(`[Plugin Test Error] ${detail}`)
      return { ok: false, detail }
    }
  }

  async function deletePluginItem(tab: PluginAdminTab, itemId: string): Promise<boolean> {
    if (!tab.endpoint || !itemId) return false
    const base = tab.endpoint.replace(/\/$/, '')
    const url =
      tab.delete_endpoint && /\{[^}]+\}/.test(tab.delete_endpoint)
        ? tab.delete_endpoint.replace(/\{[^}]+\}/g, encodeURIComponent(itemId))
        : `${base}/${encodeURIComponent(itemId)}`
    try {
      const resp = await fetch(url, {
        method: 'DELETE',
        headers: buildHeaders(),
      })
      if (!resp.ok) {
        policyAlerts.value.push(`[Plugin Delete Error] ${await readErrorDetail(resp)}`)
        return false
      }
      return true
    } catch (err: any) {
      policyAlerts.value.push(`[Plugin Delete Error] ${err?.message || err}`)
      return false
    }
  }

  return {
    // Existing reactive state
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
    // v0.5.0 & v0.6.0 reactive state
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
    // Existing methods
    buildHeaders,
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
    // v0.5.0 & v0.6.0 methods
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
  }
}
