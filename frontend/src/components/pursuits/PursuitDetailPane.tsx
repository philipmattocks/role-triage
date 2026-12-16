import { useState } from 'react'
import {
  BookOpen,
  CalendarCheck,
  ExternalLink,
  FileText,
  Globe,
  Link2,
  MessageSquare,
  Sparkles,
} from 'lucide-react'
import {
  api,
  generatePursuitArtifactStream,
  generateStagePrepStream,
  generateStudyGuideStream,
  pursuitChatStream,
  type PursuitStreamCallbacks,
} from '../../api'
import type {
  AppSettings,
  ContextDoc,
  InterviewStage,
  OpenRouterModel,
  PursuitDetail,
  PursuitStageType,
  PursuitStudyTopic,
  ReasoningEffortType,
} from '../../types'
import { PursuitCoachTab } from './PursuitCoachTab'
import { PursuitCvTab } from './PursuitCvTab'
import { PursuitInterviewsTab } from './PursuitInterviewsTab'
import { PursuitOverviewTab } from './PursuitOverviewTab'
import { PursuitStudyTab } from './PursuitStudyTab'

type PursuitTabType = 'overview' | 'cv' | 'interviews' | 'study' | 'coach'

interface PursuitDetailPaneProps {
  pursuit: PursuitDetail
  settings: AppSettings
  models: OpenRouterModel[]
  contextDocs: ContextDoc[]
  apiKeyConfigured: boolean
  reasoningEffort: ReasoningEffortType
  onReasoningEffortChange: (v: ReasoningEffortType) => void
  isStreaming: boolean
  streamingKey: string | null
  streamingContent: string
  streamingStatus: string | null
  errorMessage: string | null
  onSetErrorMessage: (msg: string | null) => void
  onRunStream: (
    key: string,
    runner: (callbacks: PursuitStreamCallbacks, signal: AbortSignal) => Promise<void>,
    initialStatus: string,
  ) => Promise<void>
  onStopStreaming: () => void
  onUpdatePursuit: (patch: Partial<PursuitDetail>) => Promise<void>
  onReloadPursuit: () => Promise<void>
  onOpenSession: (sessionId: string) => void
}

export function PursuitDetailPane(p: PursuitDetailPaneProps) {
  const { pursuit } = p
  const [tab, setTab] = useState<PursuitTabType>('overview')
  const [showDocsPopover, setShowDocsPopover] = useState(false)
  const [isSuggestingTopics, setIsSuggestingTopics] = useState(false)
  const [coachDraftPrompt, setCoachDraftPrompt] = useState('')

  const commonOpts = {
    model: pursuit.model,
    enable_web_search: pursuit.enable_web_search,
    enable_web_fetch: pursuit.enable_web_fetch,
    reasoning_effort: p.reasoningEffort,
    active_doc_ids: pursuit.active_doc_ids,
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="no-print border-b border-slate-800 bg-slate-900/60 px-6 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="truncate text-base font-semibold text-slate-50">
                {pursuit.company} — {pursuit.role_title}
              </h2>
              {pursuit.job_url && (
                <a href={pursuit.job_url} target="_blank" rel="noopener noreferrer" className="text-sky-400 hover:text-sky-300" title="Open posting">
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              {pursuit.triage_session_id && (
                <button type="button" onClick={() => p.onOpenSession(pursuit.triage_session_id!)} className="text-sky-400 hover:underline">
                  View original triage
                </button>
              )}
              {pursuit.total_cost > 0 && (
                <span className="font-mono text-slate-400">
                  ${pursuit.total_cost < 0.01 ? pursuit.total_cost.toFixed(4) : pursuit.total_cost.toFixed(3)}
                </span>
              )}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select value={pursuit.stage} onChange={(e) => p.onUpdatePursuit({ stage: e.target.value as PursuitStageType })} className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200">
              <option value="Preparing">Stage: Preparing</option>
              <option value="Applied">Stage: Applied</option>
              <option value="Screening">Stage: Screening</option>
              <option value="Interviewing">Stage: Interviewing</option>
              <option value="Offer">Stage: Offer</option>
              <option value="Closed">Stage: Closed</option>
            </select>
            <select value={pursuit.model} onChange={(e) => p.onUpdatePursuit({ model: e.target.value })} className="max-w-[180px] rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200">
              {p.models.map((m) => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
            <select value={p.reasoningEffort} onChange={(e) => p.onReasoningEffortChange(e.target.value as ReasoningEffortType)} className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-300">
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
            <button type="button" onClick={() => p.onUpdatePursuit({ enable_web_search: !pursuit.enable_web_search })} className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 ${pursuit.enable_web_search ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-slate-800 bg-slate-950 text-slate-500'}`}>
              <Globe className="h-3 w-3" /> Search
            </button>
            <button type="button" onClick={() => p.onUpdatePursuit({ enable_web_fetch: !pursuit.enable_web_fetch })} className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 ${pursuit.enable_web_fetch ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-slate-800 bg-slate-950 text-slate-500'}`}>
              <Link2 className="h-3 w-3" /> Fetch
            </button>
            {p.contextDocs.length > 0 && (
              <div className="relative">
                <button type="button" onClick={() => setShowDocsPopover((v) => !v)} className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-slate-300">
                  <FileText className="h-3 w-3 text-sky-400" />
                  Notes ({pursuit.active_doc_ids.length}/{p.contextDocs.length})
                </button>
                {showDocsPopover && (
                  <div className="absolute top-8 right-0 z-20 w-64 rounded-xl border border-slate-700 bg-slate-900 p-2.5 shadow-xl">
                    {p.contextDocs.map((doc) => {
                      const checked = pursuit.active_doc_ids.includes(doc.id)
                      return (
                        <label key={doc.id} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-xs text-slate-200 hover:bg-slate-800">
                          <input type="checkbox" checked={checked} onChange={() => { const next = checked ? pursuit.active_doc_ids.filter((id) => id !== doc.id) : [...pursuit.active_doc_ids, doc.id]; p.onUpdatePursuit({ active_doc_ids: next }) }} className="accent-sky-500" />
                          <span className="truncate">{doc.title}</span>
                        </label>
                      )
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {(
            [
              { id: 'overview', label: 'Overview & Positioning', icon: Sparkles },
              { id: 'cv', label: 'CV & Cover Letter', icon: FileText },
              { id: 'interviews', label: `Interviews (${pursuit.stages.length})`, icon: CalendarCheck },
              { id: 'study', label: `Study Guide (${pursuit.study_topics.length})`, icon: BookOpen },
              { id: 'coach', label: `Coach Chat (${pursuit.messages.length})`, icon: MessageSquare },
            ] as const
          ).map((t) => {
            const Icon = t.icon
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  tab === t.id ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/40' : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            )
          })}
        </div>
      </header>

      {p.errorMessage && (
        <div className="no-print border-b border-rose-500/30 bg-rose-500/10 px-6 py-2 text-xs text-rose-200">
          {p.errorMessage}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-6">
        {tab === 'overview' && (
          <PursuitOverviewTab
            pursuit={pursuit}
            isStreaming={p.isStreaming}
            streamingKey={p.streamingKey}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            apiKeyConfigured={p.apiKeyConfigured}
            onUpdatePursuit={p.onUpdatePursuit}
            onCreateReference={async (payload) => {
              await api.createPursuitReference(pursuit.id, payload)
              await p.onReloadPursuit()
            }}
            onUpdateReference={async (refId, patch) => {
              await api.updatePursuitReference(pursuit.id, refId, patch)
              await p.onReloadPursuit()
            }}
            onDeleteReference={async (refId) => {
              await api.deletePursuitReference(pursuit.id, refId)
              await p.onReloadPursuit()
            }}
            onGeneratePositioning={(extra) =>
              p.onRunStream(
                'positioning',
                (cb, sig) => generatePursuitArtifactStream(pursuit.id, 'positioning', { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Building positioning & project stories...',
              )
            }
            onStopStreaming={p.onStopStreaming}
          />
        )}

        {tab === 'cv' && (
          <PursuitCvTab
            pursuit={pursuit}
            masterCvMarkdown={p.settings.cv_markdown}
            isStreaming={p.isStreaming}
            streamingKey={p.streamingKey}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            apiKeyConfigured={p.apiKeyConfigured}
            onUpdatePursuit={p.onUpdatePursuit}
            onGenerateCvReview={(extra) =>
              p.onRunStream(
                'cv-review',
                (cb, sig) => generatePursuitArtifactStream(pursuit.id, 'cv-review', { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Analyzing CV vs JD...',
              )
            }
            onGenerateTailoredCv={(extra) =>
              p.onRunStream(
                'tailored-cv',
                (cb, sig) => generatePursuitArtifactStream(pursuit.id, 'tailored-cv', { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Drafting tailored CV...',
              )
            }
            onGenerateCoverLetter={(extra) =>
              p.onRunStream(
                'cover-letter',
                (cb, sig) => generatePursuitArtifactStream(pursuit.id, 'cover-letter', { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Drafting tailored cover letter...',
              )
            }
            onStopStreaming={p.onStopStreaming}
          />
        )}

        {tab === 'interviews' && (
          <PursuitInterviewsTab
            stages={pursuit.stages}
            isStreaming={p.isStreaming}
            streamingKey={p.streamingKey}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            apiKeyConfigured={p.apiKeyConfigured}
            onCreateStage={async (payload) => {
              const created = await api.createInterviewStage(pursuit.id, payload)
              await p.onReloadPursuit()
              return created
            }}
            onUpdateStage={async (stageId, patch) => {
              await api.updateInterviewStage(pursuit.id, stageId, patch)
              await p.onReloadPursuit()
            }}
            onDeleteStage={async (stageId) => {
              await api.deleteInterviewStage(pursuit.id, stageId)
              await p.onReloadPursuit()
            }}
            onGenerateStagePrep={(stageId, extra) =>
              p.onRunStream(
                `stage:${stageId}`,
                (cb, sig) => generateStagePrepStream(pursuit.id, stageId, { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Preparing stage brief...',
              )
            }
            onStopStreaming={p.onStopStreaming}
            onStartMockInCoach={(st: InterviewStage) => {
              setCoachDraftPrompt(
                `Run a realistic mock interview for my "${st.name}" (${st.stage_type}) stage at ${pursuit.company}. Ask one question at a time, wait for my answer, and give candid feedback.`,
              )
              setTab('coach')
            }}
          />
        )}

        {tab === 'study' && (
          <PursuitStudyTab
            topics={pursuit.study_topics}
            isStreaming={p.isStreaming}
            streamingKey={p.streamingKey}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            isSuggesting={isSuggestingTopics}
            apiKeyConfigured={p.apiKeyConfigured}
            onCreateTopic={async (payload) => {
              const created = await api.createStudyTopic(pursuit.id, payload)
              await p.onReloadPursuit()
              return created
            }}
            onUpdateTopic={async (topicId, patch) => {
              await api.updateStudyTopic(pursuit.id, topicId, patch)
              await p.onReloadPursuit()
            }}
            onDeleteTopic={async (topicId) => {
              await api.deleteStudyTopic(pursuit.id, topicId)
              await p.onReloadPursuit()
            }}
            onSuggestTopics={async () => {
              setIsSuggestingTopics(true)
              p.onSetErrorMessage(null)
              try {
                await api.suggestStudyTopics(pursuit.id, {
                  model: pursuit.model,
                  reasoning_effort: p.reasoningEffort,
                  active_doc_ids: pursuit.active_doc_ids,
                })
                await p.onReloadPursuit()
              } catch (err) {
                p.onSetErrorMessage(err instanceof Error ? err.message : 'Failed to suggest topics')
              } finally {
                setIsSuggestingTopics(false)
              }
            }}
            onGenerateGuide={(topicId, extra) =>
              p.onRunStream(
                `topic:${topicId}`,
                (cb, sig) => generateStudyGuideStream(pursuit.id, topicId, { ...commonOpts, extra_instruction: extra }, cb, sig),
                'Building study guide...',
              )
            }
            onStopStreaming={p.onStopStreaming}
            onQuizInCoach={(topic: PursuitStudyTopic) => {
              setCoachDraftPrompt(
                `Quiz me on "${topic.title}" for the ${pursuit.role_title} role at ${pursuit.company}. Ask one question at a time, evaluate my answer, and help sharpen how I explain it in an interview.`,
              )
              setTab('coach')
            }}
          />
        )}

        {tab === 'coach' && (
          <PursuitCoachTab
            pursuit={pursuit}
            draftPrompt={coachDraftPrompt}
            onClearDraftPrompt={() => setCoachDraftPrompt('')}
            isStreaming={p.isStreaming && p.streamingKey === 'coach'}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            apiKeyConfigured={p.apiKeyConfigured}
            onSendMessage={(content) =>
              p.onRunStream(
                'coach',
                (cb, sig) => pursuitChatStream(pursuit.id, { content, ...commonOpts }, cb, sig),
                'Thinking...',
              )
            }
            onStopStreaming={p.onStopStreaming}
          />
        )}
      </div>
    </div>
  )
}
