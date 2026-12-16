import { useCallback, useEffect, useRef, useState } from 'react'
import { api, sendMessageStream, startTriageStream, triageDiscoveredJobStream } from './api'
import { ChatView } from './components/ChatView'
import { DiscoverView } from './components/DiscoverView'
import { NewTriageComposer } from './components/NewTriageComposer'
import { PursuitsView } from './components/pursuits/PursuitsView'
import { SettingsModal } from './components/SettingsModal'
import { Sidebar } from './components/Sidebar'
import type {
  AppSettings,
  ContextDoc,
  DiscoveredJob,
  DiscoverSummary,
  DiscoveryConfig,
  OpenRouterModel,
  ReasoningEffortType,
  SessionDetail,
  SessionSummary,
  StatusType,
  VerdictType,
} from './types'

export default function App() {
  const [mode, setMode] = useState<'triage' | 'discover' | 'pursuits'>('triage')
  const [discoverNewCount, setDiscoverNewCount] = useState(0)
  const [pursuitActiveCount, setPursuitActiveCount] = useState(0)
  const [initialPursuitId, setInitialPursuitId] = useState<string | null>(null)
  const [apiKeyConfigured, setApiKeyConfigured] = useState(true)
  const [settings, setSettings] = useState<AppSettings | null>(null)
  const [contextDocs, setContextDocs] = useState<ContextDoc[]>([])
  const [models, setModels] = useState<OpenRouterModel[]>([])
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [activeSession, setActiveSession] = useState<SessionDetail | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [verdictFilter, setVerdictFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [showSettings, setShowSettings] = useState(false)

  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingContent, setStreamingContent] = useState('')
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const refreshSessions = useCallback(async () => {
    const list = await api.listSessions({
      q: searchQuery || undefined,
      verdict: verdictFilter || undefined,
      status: statusFilter || undefined,
    })
    setSessions(list)
  }, [searchQuery, verdictFilter, statusFilter])

  const refreshDocs = useCallback(async () => {
    setContextDocs(await api.listContextDocs())
  }, [])

  const refreshDiscoverSummary = useCallback(async () => {
    try {
      const sum = await api.discoverSummary()
      setDiscoverNewCount(sum.new_high_fit_count || sum.new_total_count)
    } catch {
      // ignore
    }
  }, [])

  useEffect(() => {
    Promise.all([
      api.health(),
      api.getSettings(),
      api.listContextDocs(),
      api.models(),
      api.discoverSummary(),
      api.pursuitsSummary(),
    ]).then(([health, cfg, docs, modelResp, discSum, purSum]) => {
      setApiKeyConfigured(health.api_key_configured)
      setSettings(cfg)
      setContextDocs(docs)
      setModels(modelResp.models)
      setDiscoverNewCount(discSum.new_high_fit_count || discSum.new_total_count)
      setPursuitActiveCount(purSum.active_count)
    })
  }, [])

  useEffect(() => {
    refreshSessions()
  }, [refreshSessions])

  const handleSelectSession = async (id: string) => {
    if (isStreaming) return
    setErrorMessage(null)
    setMode('triage')
    setActiveSession(await api.getSession(id))
  }

  const handleNewTriage = () => {
    if (isStreaming) abortRef.current?.abort()
    setMode('triage')
    setActiveSession(null)
    setErrorMessage(null)
    setStreamingContent('')
    setStreamingStatus(null)
  }

  const handleDeleteSession = async (id: string) => {
    await api.deleteSession(id)
    if (activeSession?.id === id) setActiveSession(null)
    await refreshSessions()
  }

  const handleStopStreaming = () => {
    abortRef.current?.abort()
    setIsStreaming(false)
    setStreamingStatus(null)
  }

  const streamCallbacks = {
    onSession: (sess: SessionDetail) => {
      setActiveSession(sess)
      refreshSessions()
    },
    onUserMessage: (msg: SessionDetail['messages'][number]) => {
      setActiveSession((prev) => (prev ? { ...prev, messages: [...prev.messages, msg] } : prev))
    },
    onStatus: (st: string) => setStreamingStatus(st),
    onDelta: (delta: string) => {
      setStreamingStatus(null)
      setStreamingContent((prev) => prev + delta)
    },
    onDone: ({ session }: { session: SessionDetail | null }) => {
      if (session) setActiveSession(session)
      setStreamingContent('')
      setStreamingStatus(null)
      refreshSessions()
    },
    onError: (msg: string) => {
      setErrorMessage(msg)
      setStreamingStatus(null)
    },
  }

  const runStream = async (runner: (signal: AbortSignal) => Promise<void>, initialStatus: string) => {
    const ctrl = new AbortController()
    abortRef.current = ctrl
    setIsStreaming(true)
    setStreamingContent('')
    setStreamingStatus(initialStatus)
    setErrorMessage(null)
    try {
      await runner(ctrl.signal)
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setErrorMessage(err instanceof Error ? err.message : 'Stream failed')
      }
    } finally {
      setIsStreaming(false)
      abortRef.current = null
    }
  }

  const handleStartTriage = (payload: {
    recruiter_message: string
    job_description: string
    urls: string[]
    extra_note: string
    model: string
    enable_web_search: boolean
    enable_web_fetch: boolean
    reasoning_effort: ReasoningEffortType
    active_doc_ids: string[]
  }) =>
    runStream((signal) => startTriageStream(payload, streamCallbacks, signal), 'Starting triage...')

  const handleSendMessage = (payload: {
    content: string
    model: string
    enable_web_search: boolean
    enable_web_fetch: boolean
    reasoning_effort: ReasoningEffortType
    active_doc_ids: string[]
  }) => {
    if (!activeSession) return
    return runStream(
      (signal) => sendMessageStream(activeSession.id, payload, streamCallbacks, signal),
      'Thinking...',
    )
  }

  const handleUpdateSession = async (patch: {
    title?: string
    company?: string | null
    verdict?: VerdictType | null
    fit_score?: number | null
    status?: StatusType
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    active_doc_ids?: string[]
  }) => {
    if (!activeSession) return
    const updated = await api.updateSession(activeSession.id, patch)
    setActiveSession((prev) => (prev ? { ...prev, ...updated } : prev))
    await refreshSessions()
  }

  const handleSaveDiscoveryConfig = async (next: DiscoveryConfig) => {
    if (!settings) return
    const saved = await api.saveSettings({ ...settings, discovery: next })
    setSettings(saved)
  }

  const handleDeepTriageJob = (job: DiscoveredJob) => {
    setMode('triage')
    runStream(
      (signal) => triageDiscoveredJobStream(job.id, streamCallbacks, signal),
      `Triaging ${job.company} — ${job.title}...`,
    ).then(() => {
      refreshDiscoverSummary()
    })
  }

  const handleSummaryChange = useCallback((sum: DiscoverSummary) => {
    setDiscoverNewCount(sum.new_high_fit_count || sum.new_total_count)
  }, [])

  const handlePromoteSessionToPursuit = async (sessionId: string) => {
    const pursuit = await api.promoteSessionToPursuit(sessionId)
    setInitialPursuitId(pursuit.id)
    setMode('pursuits')
    const purSum = await api.pursuitsSummary()
    setPursuitActiveCount(purSum.active_count)
  }

  const handlePursueDiscoveredJob = async (job: DiscoveredJob) => {
    const pursuit = await api.promoteDiscoveredJobToPursuit(job.id)
    setInitialPursuitId(pursuit.id)
    setMode('pursuits')
    const purSum = await api.pursuitsSummary()
    setPursuitActiveCount(purSum.active_count)
  }

  if (!settings) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-950 text-sm text-slate-400">
        Loading Role Triage...
      </div>
    )
  }

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-950 text-slate-100">
      <div className="no-print flex h-full">
        <Sidebar
          profileLabel={settings.profile_label}
          mode={mode}
          discoverNewCount={discoverNewCount}
          pursuitActiveCount={pursuitActiveCount}
          onChangeMode={setMode}
          sessions={sessions}
          activeSessionId={mode === 'triage' ? (activeSession?.id ?? null) : null}
          searchQuery={searchQuery}
          verdictFilter={verdictFilter}
          statusFilter={statusFilter}
          apiKeyConfigured={apiKeyConfigured}
          onSearchChange={setSearchQuery}
          onVerdictFilterChange={setVerdictFilter}
          onStatusFilterChange={setStatusFilter}
          onSelectSession={handleSelectSession}
          onNewTriage={handleNewTriage}
          onDeleteSession={handleDeleteSession}
          onOpenSettings={() => setShowSettings(true)}
        />
      </div>

      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {mode === 'discover' ? (
          <DiscoverView
            settings={settings}
            models={models}
            apiKeyConfigured={apiKeyConfigured}
            onSaveDiscoveryConfig={handleSaveDiscoveryConfig}
            onDeepTriageJob={handleDeepTriageJob}
            onPursueJob={handlePursueDiscoveredJob}
            onOpenSession={handleSelectSession}
            onSummaryChange={handleSummaryChange}
          />
        ) : mode === 'pursuits' ? (
          <PursuitsView
            settings={settings}
            models={models}
            contextDocs={contextDocs}
            apiKeyConfigured={apiKeyConfigured}
            initialPursuitId={initialPursuitId}
            onOpenSession={handleSelectSession}
            onActiveCountChange={setPursuitActiveCount}
          />
        ) : activeSession ? (
          <ChatView
            session={activeSession}
            models={models}
            contextDocs={contextDocs}
            defaultReasoningEffort={settings.model_config_settings.reasoning_effort}
            isStreaming={isStreaming}
            streamingContent={streamingContent}
            streamingStatus={streamingStatus}
            errorMessage={errorMessage}
            onSendMessage={handleSendMessage}
            onStopStreaming={handleStopStreaming}
            onPromoteToPursuit={handlePromoteSessionToPursuit}
            onUpdateSession={handleUpdateSession}
          />
        ) : (
          <NewTriageComposer
            key={`${settings.model_config_settings.default_model}-${contextDocs.length}`}
            models={models}
            defaultModel={settings.model_config_settings.default_model}
            defaultWebSearch={settings.model_config_settings.enable_web_search}
            defaultWebFetch={settings.model_config_settings.enable_web_fetch}
            defaultReasoningEffort={settings.model_config_settings.reasoning_effort}
            contextDocs={contextDocs}
            isStreaming={isStreaming}
            apiKeyConfigured={apiKeyConfigured}
            onStartTriage={handleStartTriage}
            onOpenSettings={() => setShowSettings(true)}
          />
        )}
      </main>

      {showSettings && (
        <SettingsModal
          settings={settings}
          contextDocs={contextDocs}
          models={models}
          apiKeyConfigured={apiKeyConfigured}
          onClose={() => setShowSettings(false)}
          onSavedSettings={setSettings}
          onRefreshDocs={refreshDocs}
        />
      )}
    </div>
  )
}
