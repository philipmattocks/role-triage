import type {
  AppSettings,
  ContextDoc,
  DiscoveredJob,
  DiscoveredJobStatus,
  DiscoverSummary,
  DiscoveryRun,
  InterviewStage,
  InterviewStageStatus,
  InterviewStageType,
  MessageRecord,
  OpenRouterModel,
  PursuitDetail,
  PursuitMessage,
  PursuitReference,
  PursuitStageType,
  PursuitStudyTopic,
  PursuitSummary,
  ReasoningEffortType,
  SessionDetail,
  SessionSummary,
  StatusType,
  StudyConfidenceType,
  StudyPriorityType,
  VerdictType,
  WatchlistCompany,
} from './types'

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    const text = await res.text()
    let message = text || `HTTP ${res.status}`
    try {
      const parsed = JSON.parse(text)
      if (parsed.detail) {
        message = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail)
      }
    } catch {
      // ignore
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => jsonFetch<{ ok: boolean; api_key_configured: boolean }>('/api/health'),
  models: () => jsonFetch<{ models: OpenRouterModel[] }>('/api/models'),

  getSettings: () => jsonFetch<AppSettings>('/api/settings'),
  saveSettings: (settings: AppSettings) =>
    jsonFetch<AppSettings>('/api/settings', { method: 'PUT', body: JSON.stringify(settings) }),
  resetInstructions: () =>
    jsonFetch<AppSettings>('/api/settings/reset-instructions', { method: 'POST' }),
  previewPrompt: (docIds?: string[]) =>
    jsonFetch<{
      compiled_prompt: string
      char_count: number
      approx_tokens: number
      included_docs: { id: string; title: string }[]
    }>('/api/settings/preview-prompt', {
      method: 'POST',
      body: JSON.stringify(docIds ? { doc_ids: docIds } : {}),
    }),

  listContextDocs: () => jsonFetch<ContextDoc[]>('/api/context-docs'),
  createContextDoc: (payload: {
    title: string
    description: string
    content: string
    enabled_by_default: boolean
  }) =>
    jsonFetch<ContextDoc>('/api/context-docs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateContextDoc: (
    id: string,
    payload: Partial<{
      title: string
      description: string
      content: string
      enabled_by_default: boolean
    }>,
  ) =>
    jsonFetch<ContextDoc>(`/api/context-docs/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteContextDoc: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/context-docs/${id}`, { method: 'DELETE' }),

  listSessions: (params?: { q?: string; verdict?: string; status?: string }) => {
    const sp = new URLSearchParams()
    if (params?.q) sp.set('q', params.q)
    if (params?.verdict) sp.set('verdict', params.verdict)
    if (params?.status) sp.set('status', params.status)
    const qs = sp.toString()
    return jsonFetch<SessionSummary[]>(`/api/sessions${qs ? `?${qs}` : ''}`)
  },
  getSession: (id: string) => jsonFetch<SessionDetail>(`/api/sessions/${id}`),
  updateSession: (
    id: string,
    payload: Partial<{
      title: string
      company: string | null
      role_title: string | null
      verdict: VerdictType | null
      fit_score: number | null
      status: StatusType
      model: string
      enable_web_search: boolean
      enable_web_fetch: boolean
      active_doc_ids: string[]
    }>,
  ) =>
    jsonFetch<SessionSummary>(`/api/sessions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSession: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/sessions/${id}`, { method: 'DELETE' }),

  listDiscoveredJobs: (params?: { status?: string; min_score?: number; q?: string; title?: string }) => {
    const sp = new URLSearchParams()
    if (params?.status) sp.set('status', params.status)
    if (params?.min_score !== undefined) sp.set('min_score', String(params.min_score))
    if (params?.q) sp.set('q', params.q)
    if (params?.title) sp.set('title', params.title)
    const qs = sp.toString()
    return jsonFetch<DiscoveredJob[]>(`/api/discover/jobs${qs ? `?${qs}` : ''}`)
  },
  discoverSummary: () => jsonFetch<DiscoverSummary>('/api/discover/summary'),
  updateDiscoveredJob: (
    id: string,
    payload: { status?: DiscoveredJobStatus; triage_session_id?: string | null },
  ) =>
    jsonFetch<DiscoveredJob>(`/api/discover/jobs/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listWatchlist: () => jsonFetch<WatchlistCompany[]>('/api/discover/watchlist'),
  addWatchlistCompany: (payload: { url: string; name?: string }) =>
    jsonFetch<WatchlistCompany>('/api/discover/watchlist', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteWatchlistCompany: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/discover/watchlist/${id}`, { method: 'DELETE' }),

  listPursuits: (params?: { stage?: string; q?: string }) => {
    const sp = new URLSearchParams()
    if (params?.stage) sp.set('stage', params.stage)
    if (params?.q) sp.set('q', params.q)
    const qs = sp.toString()
    return jsonFetch<PursuitSummary[]>(`/api/pursuits${qs ? `?${qs}` : ''}`)
  },
  pursuitsSummary: () => jsonFetch<{ active_count: number }>('/api/pursuits/summary'),
  createPursuit: (payload: {
    company: string
    role_title: string
    job_url?: string
    location?: string
    stage?: PursuitStageType
    compensation_notes?: string
    contacts_notes?: string
    job_description?: string
    triage_summary?: string
  }) =>
    jsonFetch<PursuitDetail>('/api/pursuits', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getPursuit: (id: string) => jsonFetch<PursuitDetail>(`/api/pursuits/${id}`),
  updatePursuit: (
    id: string,
    payload: Partial<{
      company: string
      role_title: string
      job_url: string
      location: string
      stage: PursuitStageType
      fit_score: number | null
      compensation_notes: string
      contacts_notes: string
      job_description: string
      triage_summary: string
      positioning_md: string
      cv_review_md: string
      tailored_cv_md: string
      cover_letter_md: string
      model: string
      enable_web_search: boolean
      enable_web_fetch: boolean
      active_doc_ids: string[]
    }>,
  ) =>
    jsonFetch<PursuitDetail>(`/api/pursuits/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deletePursuit: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/pursuits/${id}`, { method: 'DELETE' }),

  promoteSessionToPursuit: (sessionId: string) =>
    jsonFetch<PursuitDetail>(`/api/sessions/${sessionId}/promote-pursuit`, { method: 'POST' }),
  promoteDiscoveredJobToPursuit: (jobId: string) =>
    jsonFetch<PursuitDetail>(`/api/discover/jobs/${jobId}/promote-pursuit`, { method: 'POST' }),

  createInterviewStage: (
    pursuitId: string,
    payload: {
      name: string
      stage_type: InterviewStageType
      status?: InterviewStageStatus
      scheduled_at?: string
      interviewer_info?: string
    },
  ) =>
    jsonFetch<InterviewStage>(`/api/pursuits/${pursuitId}/stages`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateInterviewStage: (
    pursuitId: string,
    stageId: string,
    payload: Partial<{
      name: string
      stage_type: InterviewStageType
      position: number
      status: InterviewStageStatus
      scheduled_at: string
      interviewer_info: string
      prep_notes_md: string
      debrief_notes_md: string
    }>,
  ) =>
    jsonFetch<InterviewStage>(`/api/pursuits/${pursuitId}/stages/${stageId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteInterviewStage: (pursuitId: string, stageId: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/pursuits/${pursuitId}/stages/${stageId}`, {
      method: 'DELETE',
    }),

  createStudyTopic: (
    pursuitId: string,
    payload: {
      title: string
      category?: string
      priority?: StudyPriorityType
      why_it_matters?: string
    },
  ) =>
    jsonFetch<PursuitStudyTopic>(`/api/pursuits/${pursuitId}/study-topics`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateStudyTopic: (
    pursuitId: string,
    topicId: string,
    payload: Partial<{
      title: string
      category: string
      priority: StudyPriorityType
      confidence: StudyConfidenceType
      why_it_matters: string
      guide_md: string
    }>,
  ) =>
    jsonFetch<PursuitStudyTopic>(`/api/pursuits/${pursuitId}/study-topics/${topicId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteStudyTopic: (pursuitId: string, topicId: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/pursuits/${pursuitId}/study-topics/${topicId}`, {
      method: 'DELETE',
    }),
  suggestStudyTopics: (
    pursuitId: string,
    payload?: { model?: string; reasoning_effort?: ReasoningEffortType; active_doc_ids?: string[] },
  ) =>
    jsonFetch<PursuitStudyTopic[]>(`/api/pursuits/${pursuitId}/study-topics/suggest`, {
      method: 'POST',
      body: JSON.stringify(payload ?? {}),
    }),

  createPursuitReference: (
    pursuitId: string,
    payload: { title?: string; url?: string; content?: string; fetch_from_url?: boolean },
  ) =>
    jsonFetch<PursuitReference>(`/api/pursuits/${pursuitId}/references`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updatePursuitReference: (
    pursuitId: string,
    refId: string,
    payload: Partial<{ title: string; url: string; content: string; enabled: boolean }>,
  ) =>
    jsonFetch<PursuitReference>(`/api/pursuits/${pursuitId}/references/${refId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deletePursuitReference: (pursuitId: string, refId: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/pursuits/${pursuitId}/references/${refId}`, {
      method: 'DELETE',
    }),
}

export interface StreamCallbacks {
  onSession?: (session: SessionDetail) => void
  onUserMessage?: (msg: MessageRecord) => void
  onDelta?: (delta: string) => void
  onStatus?: (status: string) => void
  onDone?: (payload: { message: MessageRecord; session: SessionDetail | null }) => void
  onError?: (message: string) => void
}

async function consumeSse(
  url: string,
  body: Record<string, unknown>,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!res.ok) {
    const text = await res.text()
    let message = text || `HTTP ${res.status}`
    try {
      const parsed = JSON.parse(text)
      if (parsed.detail) message = String(parsed.detail)
    } catch {
      // ignore
    }
    callbacks.onError?.(message)
    return
  }

  const reader = res.body?.getReader()
  if (!reader) {
    callbacks.onError?.('Streaming not supported by browser')
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')

      let eventType = 'message'
      const dataLines: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim())
        }
      }
      if (!dataLines.length) continue
      const rawData = dataLines.join('\n')
      try {
        const parsed = JSON.parse(rawData)
        if (eventType === 'session') callbacks.onSession?.(parsed)
        else if (eventType === 'user_message') callbacks.onUserMessage?.(parsed)
        else if (eventType === 'delta') callbacks.onDelta?.(parsed.delta ?? '')
        else if (eventType === 'status') callbacks.onStatus?.(parsed.status ?? '')
        else if (eventType === 'done') callbacks.onDone?.(parsed)
        else if (eventType === 'error') callbacks.onError?.(parsed.message ?? 'Unknown error')
      } catch {
        // ignore malformed chunk
      }
    }
  }
}

export function startTriageStream(
  payload: {
    recruiter_message: string
    job_description: string
    urls: string[]
    extra_note: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumeSse('/api/triage/stream', payload, callbacks, signal)
}

export function sendMessageStream(
  sessionId: string,
  payload: {
    content: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumeSse(`/api/sessions/${sessionId}/messages/stream`, payload, callbacks, signal)
}

export function triageDiscoveredJobStream(
  jobId: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumeSse(`/api/discover/jobs/${jobId}/triage/stream`, {}, callbacks, signal)
}

export interface DiscoverScanCallbacks {
  onRunStarted?: (run: DiscoveryRun) => void
  onStatus?: (status: string) => void
  onJobAdded?: (job: DiscoveredJob) => void
  onRunCompleted?: (run: DiscoveryRun) => void
  onRunFailed?: (message: string, run?: DiscoveryRun) => void
}

export async function runDiscoveryScanStream(
  callbacks: DiscoverScanCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch('/api/discover/scan/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal,
  })
  if (!res.ok) {
    const text = await res.text()
    let message = text || `HTTP ${res.status}`
    try {
      const parsed = JSON.parse(text)
      if (parsed.detail) message = String(parsed.detail)
    } catch {
      // ignore
    }
    callbacks.onRunFailed?.(message)
    return
  }

  const reader = res.body?.getReader()
  if (!reader) {
    callbacks.onRunFailed?.('Streaming not supported')
    return
  }
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')

      let eventType = 'message'
      const dataLines: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) eventType = line.slice(6).trim()
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      if (!dataLines.length) continue
      try {
        const parsed = JSON.parse(dataLines.join('\n'))
        if (eventType === 'run_started') callbacks.onRunStarted?.(parsed.run)
        else if (eventType === 'status') callbacks.onStatus?.(parsed.status ?? '')
        else if (eventType === 'job_added') callbacks.onJobAdded?.(parsed.job)
        else if (eventType === 'run_completed') callbacks.onRunCompleted?.(parsed.run)
        else if (eventType === 'run_failed') callbacks.onRunFailed?.(parsed.message ?? 'Scan failed', parsed.run)
      } catch {
        // ignore
      }
    }
  }
}

export interface PursuitStreamCallbacks {
  onUserMessage?: (msg: PursuitMessage) => void
  onDelta?: (delta: string) => void
  onStatus?: (status: string) => void
  onDone?: (payload: { content?: string; message?: PursuitMessage; pursuit: PursuitDetail | null }) => void
  onError?: (message: string) => void
}

async function consumePursuitSse(
  url: string,
  body: Record<string, unknown>,
  callbacks: PursuitStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) {
    const text = await res.text()
    let message = text || `HTTP ${res.status}`
    try {
      const parsed = JSON.parse(text)
      if (parsed.detail) message = String(parsed.detail)
    } catch {
      // ignore
    }
    callbacks.onError?.(message)
    return
  }
  const reader = res.body?.getReader()
  if (!reader) {
    callbacks.onError?.('Streaming not supported by browser')
    return
  }
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')
      let eventType = 'message'
      const dataLines: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) eventType = line.slice(6).trim()
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      if (!dataLines.length) continue
      try {
        const parsed = JSON.parse(dataLines.join('\n'))
        if (eventType === 'user_message') callbacks.onUserMessage?.(parsed)
        else if (eventType === 'delta') callbacks.onDelta?.(parsed.delta ?? '')
        else if (eventType === 'status') callbacks.onStatus?.(parsed.status ?? '')
        else if (eventType === 'done') callbacks.onDone?.(parsed)
        else if (eventType === 'error') callbacks.onError?.(parsed.message ?? 'Unknown error')
      } catch {
        // ignore malformed chunk
      }
    }
  }
}

export function generatePursuitArtifactStream(
  pursuitId: string,
  artifact: 'positioning' | 'cv-review' | 'tailored-cv' | 'cover-letter',
  payload: {
    extra_instruction?: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: PursuitStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumePursuitSse(
    `/api/pursuits/${pursuitId}/generate/${artifact}/stream`,
    payload,
    callbacks,
    signal,
  )
}

export function generateStagePrepStream(
  pursuitId: string,
  stageId: string,
  payload: {
    extra_instruction?: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: PursuitStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumePursuitSse(
    `/api/pursuits/${pursuitId}/stages/${stageId}/prep/stream`,
    payload,
    callbacks,
    signal,
  )
}

export function generateStudyGuideStream(
  pursuitId: string,
  topicId: string,
  payload: {
    extra_instruction?: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: PursuitStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumePursuitSse(
    `/api/pursuits/${pursuitId}/study-topics/${topicId}/generate/stream`,
    payload,
    callbacks,
    signal,
  )
}

export function pursuitChatStream(
  pursuitId: string,
  payload: {
    content: string
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    reasoning_effort?: ReasoningEffortType
    active_doc_ids?: string[]
  },
  callbacks: PursuitStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumePursuitSse(`/api/pursuits/${pursuitId}/chat/stream`, payload, callbacks, signal)
}
