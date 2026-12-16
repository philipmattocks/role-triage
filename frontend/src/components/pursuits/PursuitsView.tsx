import { useCallback, useEffect, useRef, useState } from 'react'
import { Building2, Plus, Rocket, Trash2 } from 'lucide-react'
import { api, type PursuitStreamCallbacks } from '../../api'
import type {
  AppSettings,
  ContextDoc,
  OpenRouterModel,
  PursuitDetail,
  PursuitStageType,
  PursuitSummary,
  ReasoningEffortType,
} from '../../types'
import { NewPursuitModal } from './NewPursuitModal'
import { PursuitDetailPane } from './PursuitDetailPane'

interface PursuitsViewProps {
  settings: AppSettings
  models: OpenRouterModel[]
  contextDocs: ContextDoc[]
  apiKeyConfigured: boolean
  initialPursuitId: string | null
  onOpenSession: (sessionId: string) => void
  onActiveCountChange: (count: number) => void
}

const STAGE_STYLE: Record<PursuitStageType, string> = {
  Preparing: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  Applied: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300',
  Screening: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  Interviewing: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  Offer: 'border-teal-400/40 bg-teal-500/20 text-teal-200',
  Closed: 'border-slate-700 bg-slate-800 text-slate-400',
}

export function PursuitsView(p: PursuitsViewProps) {
  const [pursuits, setPursuits] = useState<PursuitSummary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(p.initialPursuitId)
  const [activePursuit, setActivePursuit] = useState<PursuitDetail | null>(null)
  const [stageFilter, setStageFilter] = useState('active')
  const [searchText, setSearchText] = useState('')
  const [showNewModal, setShowNewModal] = useState(false)
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffortType>(
    p.settings.model_config_settings.reasoning_effort,
  )
  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingKey, setStreamingKey] = useState<string | null>(null)
  const [streamingContent, setStreamingContent] = useState('')
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const refreshList = useCallback(async () => {
    const [list, sum] = await Promise.all([
      api.listPursuits({ stage: stageFilter || undefined, q: searchText || undefined }),
      api.pursuitsSummary(),
    ])
    setPursuits(list)
    p.onActiveCountChange(sum.active_count)
    setSelectedId((prev) => (prev && list.some((x) => x.id === prev) ? prev : (list[0]?.id ?? null)))
  }, [stageFilter, searchText, p.onActiveCountChange])

  useEffect(() => {
    if (p.initialPursuitId) setSelectedId(p.initialPursuitId)
  }, [p.initialPursuitId])

  useEffect(() => {
    refreshList()
  }, [refreshList])

  useEffect(() => {
    if (!selectedId) {
      setActivePursuit(null)
      return
    }
    api.getPursuit(selectedId).then(setActivePursuit).catch(() => setActivePursuit(null))
  }, [selectedId])

  const handleStopStreaming = () => {
    abortRef.current?.abort()
    setIsStreaming(false)
    setStreamingKey(null)
    setStreamingStatus(null)
  }

  const runStream = async (
    key: string,
    runner: (callbacks: PursuitStreamCallbacks, signal: AbortSignal) => Promise<void>,
    initialStatus: string,
  ) => {
    if (isStreaming) abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    setIsStreaming(true)
    setStreamingKey(key)
    setStreamingContent('')
    setStreamingStatus(initialStatus)
    setErrorMessage(null)
    try {
      await runner(
        {
          onUserMessage: (msg) =>
            setActivePursuit((prev) => (prev ? { ...prev, messages: [...prev.messages, msg] } : prev)),
          onStatus: (s) => setStreamingStatus(s),
          onDelta: (d) => {
            setStreamingStatus(null)
            setStreamingContent((prev) => prev + d)
          },
          onDone: ({ pursuit }) => {
            if (pursuit) setActivePursuit(pursuit)
            setStreamingContent('')
            setStreamingStatus(null)
            refreshList()
          },
          onError: (msg) => {
            setErrorMessage(msg)
            setStreamingStatus(null)
          },
        },
        ctrl.signal,
      )
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setErrorMessage(err instanceof Error ? err.message : 'Stream failed')
      }
    } finally {
      setIsStreaming(false)
      setStreamingKey(null)
      abortRef.current = null
    }
  }

  const reloadActive = async () => {
    if (!activePursuit) return
    setActivePursuit(await api.getPursuit(activePursuit.id))
    await refreshList()
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div className="no-print flex w-80 shrink-0 flex-col border-r border-slate-800 bg-slate-950/40">
          <div className="space-y-2 border-b border-slate-800 p-3">
            <button type="button" onClick={() => setShowNewModal(true)} className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400">
              <Plus className="h-3.5 w-3.5" />
              New Active Pursuit
            </button>
            <input type="text" value={searchText} onChange={(e) => setSearchText(e.target.value)} placeholder="Filter active roles..." className="w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none" />
            <select value={stageFilter} onChange={(e) => setStageFilter(e.target.value)} className="w-full rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300">
              <option value="active">Active (non-closed)</option>
              <option value="all">All stages</option>
              <option value="Preparing">Preparing</option>
              <option value="Applied">Applied</option>
              <option value="Screening">Screening</option>
              <option value="Interviewing">Interviewing</option>
              <option value="Offer">Offer</option>
              <option value="Closed">Closed</option>
            </select>
          </div>
          <div className="flex-1 overflow-y-auto p-2">
            {pursuits.length === 0 ? (
              <div className="px-4 py-10 text-center text-xs text-slate-500">
                No active pursuits yet. Click <strong className="text-slate-300">Track Pursuit</strong> on any triage or add one above.
              </div>
            ) : (
              <ul className="space-y-1.5">
                {pursuits.map((pr) => (
                  <li key={pr.id}>
                    <div onClick={() => setSelectedId(pr.id)} className={`group cursor-pointer rounded-xl border p-3 transition ${pr.id === activePursuit?.id ? 'border-sky-500/40 bg-slate-800/90' : 'border-slate-800/70 bg-slate-900/40 hover:border-slate-700'}`}>
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="flex items-center gap-1.5 truncate text-xs font-semibold text-slate-100">
                            <Building2 className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                            <span className="truncate">{pr.company}</span>
                          </p>
                          <p className="mt-0.5 truncate text-xs text-slate-300">{pr.role_title}</p>
                        </div>
                        <button type="button" onClick={(e) => { e.stopPropagation(); api.deletePursuit(pr.id).then(() => { if (selectedId === pr.id) setSelectedId(null); refreshList() }) }} className="rounded p-1 text-slate-500 opacity-0 hover:text-rose-400 group-hover:opacity-100">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className={`rounded border px-1.5 py-0.5 font-medium ${STAGE_STYLE[pr.stage]}`}>{pr.stage}</span>
                        {pr.stage_count > 0 && <span className="text-slate-400">{pr.stage_count} stages</span>}
                        {pr.topic_count > 0 && <span className="text-slate-400">· {pr.topic_count} topics</span>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {!activePursuit ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center text-sm text-slate-500">
              <Rocket className="h-6 w-6 text-slate-600" />
              Select an active pursuit on the left, or promote one from Triages / Discover.
            </div>
          ) : (
            <PursuitDetailPane
              pursuit={activePursuit}
              settings={p.settings}
              models={p.models}
              contextDocs={p.contextDocs}
              apiKeyConfigured={p.apiKeyConfigured}
              reasoningEffort={reasoningEffort}
              onReasoningEffortChange={setReasoningEffort}
              isStreaming={isStreaming}
              streamingKey={streamingKey}
              streamingContent={streamingContent}
              streamingStatus={streamingStatus}
              errorMessage={errorMessage}
              onSetErrorMessage={setErrorMessage}
              onRunStream={runStream}
              onStopStreaming={handleStopStreaming}
              onUpdatePursuit={async (patch) => {
                const updated = await api.updatePursuit(activePursuit.id, patch)
                setActivePursuit(updated)
                await refreshList()
              }}
              onReloadPursuit={reloadActive}
              onOpenSession={p.onOpenSession}
            />
          )}
        </div>
      </div>

      {showNewModal && (
        <NewPursuitModal
          onClose={() => setShowNewModal(false)}
          onCreate={async (payload) => {
            const created = await api.createPursuit(payload)
            setSelectedId(created.id)
            setActivePursuit(created)
            await refreshList()
          }}
        />
      )}
    </div>
  )
}
