import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Building2, FileText, Globe, Link2, Loader2, Pencil, Rocket, Send, Square } from 'lucide-react'
import type {
  ContextDoc,
  OpenRouterModel,
  ReasoningEffortType,
  SessionDetail,
  StatusType,
  VerdictType,
} from '../types'
import { MessageCard } from './MessageCard'

interface ChatViewProps {
  session: SessionDetail
  models: OpenRouterModel[]
  contextDocs: ContextDoc[]
  defaultReasoningEffort: ReasoningEffortType
  isStreaming: boolean
  streamingContent: string
  streamingStatus: string | null
  errorMessage: string | null
  onSendMessage: (payload: {
    content: string
    model: string
    enable_web_search: boolean
    enable_web_fetch: boolean
    reasoning_effort: ReasoningEffortType
    active_doc_ids: string[]
  }) => void
  onStopStreaming: () => void
  onPromoteToPursuit: (sessionId: string) => void
  onUpdateSession: (patch: {
    title?: string
    company?: string | null
    verdict?: VerdictType | null
    fit_score?: number | null
    status?: StatusType
    model?: string
    enable_web_search?: boolean
    enable_web_fetch?: boolean
    active_doc_ids?: string[]
  }) => void
}

export function ChatView(p: ChatViewProps) {
  const { session, models, contextDocs, isStreaming, streamingContent, streamingStatus, errorMessage } = p
  const [input, setInput] = useState('')
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState(session.title)
  const [editingCompany, setEditingCompany] = useState(false)
  const [companyDraft, setCompanyDraft] = useState(session.company ?? '')
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffortType>(p.defaultReasoningEffort)
  const [showDocsPopover, setShowDocsPopover] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setTitleDraft(session.title)
    setEditingTitle(false)
    setCompanyDraft(session.company ?? '')
    setEditingCompany(false)
  }, [session.id, session.title, session.company])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [session.messages.length, streamingContent, streamingStatus])

  const submitFollowUp = (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!input.trim() || isStreaming) return
    p.onSendMessage({
      content: input.trim(),
      model: session.model,
      enable_web_search: session.enable_web_search,
      enable_web_fetch: session.enable_web_fetch,
      reasoning_effort: reasoningEffort,
      active_doc_ids: session.active_doc_ids,
    })
    setInput('')
  }

  const toggleDoc = (docId: string) => {
    const next = session.active_doc_ids.includes(docId)
      ? session.active_doc_ids.filter((id) => id !== docId)
      : [...session.active_doc_ids, docId]
    p.onUpdateSession({ active_doc_ids: next })
  }

  const saveTitle = () => {
    setEditingTitle(false)
    if (titleDraft.trim() && titleDraft.trim() !== session.title) {
      p.onUpdateSession({ title: titleDraft.trim() })
    } else {
      setTitleDraft(session.title)
    }
  }

  const saveCompany = () => {
    setEditingCompany(false)
    const trimmed = companyDraft.trim()
    const nextVal = trimmed || null
    if (nextVal !== (session.company ?? null)) {
      p.onUpdateSession({ company: nextVal })
    }
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/60 px-6 py-3">
        <div className="min-w-0 flex-1">
          {editingTitle ? (
            <input
              autoFocus
              value={titleDraft}
              onChange={(e) => setTitleDraft(e.target.value)}
              onBlur={saveTitle}
              onKeyDown={(e) => {
                if (e.key === 'Enter') saveTitle()
                if (e.key === 'Escape') {
                  setTitleDraft(session.title)
                  setEditingTitle(false)
                }
              }}
              className="w-full max-w-lg rounded border border-sky-500/50 bg-slate-950 px-2 py-0.5 text-sm font-semibold text-slate-100 focus:outline-none"
            />
          ) : (
            <div className="flex items-center gap-2">
              <h2 className="truncate text-sm font-semibold text-slate-100">{session.title}</h2>
              <button
                onClick={() => setEditingTitle(true)}
                title="Rename session"
                className="rounded p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-300"
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
            {editingCompany ? (
              <input
                autoFocus
                value={companyDraft}
                onChange={(e) => setCompanyDraft(e.target.value)}
                onBlur={saveCompany}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') saveCompany()
                  if (e.key === 'Escape') {
                    setCompanyDraft(session.company ?? '')
                    setEditingCompany(false)
                  }
                }}
                placeholder="Company name..."
                className="w-48 rounded border border-sky-500/50 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-100 focus:outline-none"
              />
            ) : (
              <button
                type="button"
                onClick={() => setEditingCompany(true)}
                title="Edit company name"
                className="inline-flex items-center gap-1 rounded border border-slate-800 bg-slate-950/70 px-1.5 py-0.5 text-[11px] text-sky-300 hover:border-sky-500/40"
              >
                <Building2 className="h-3 w-3" />
                {session.company || '+ Set company'}
              </button>
            )}
            {session.role_title && <span>{session.role_title}</span>}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={session.verdict ?? ''}
            onChange={(e) =>
              p.onUpdateSession({ verdict: (e.target.value || null) as VerdictType | null })
            }
            className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-sky-500/60 focus:outline-none"
          >
            <option value="">Verdict: —</option>
            <option value="Pursue">Pursue</option>
            <option value="Ask more">Ask more</option>
            <option value="Decline">Decline</option>
          </select>

          <select
            value={session.status}
            onChange={(e) => p.onUpdateSession({ status: e.target.value as StatusType })}
            className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-sky-500/60 focus:outline-none"
          >
            <option value="New">Status: New</option>
            <option value="Replied">Status: Replied</option>
            <option value="Interviewing">Status: Interviewing</option>
            <option value="Archived">Status: Archived</option>
          </select>

          <button
            type="button"
            onClick={() => p.onPromoteToPursuit(session.id)}
            title="Track and prep this role in Active Pursuits"
            className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-300 transition hover:bg-emerald-500/25"
          >
            <Rocket className="h-3.5 w-3.5" />
            Track Pursuit
          </button>

          {session.fit_score !== null && session.fit_score !== undefined && (
            <span className="rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-semibold text-sky-300">
              Fit {session.fit_score}/10
            </span>
          )}

          {(session.total_cost > 0 ||
            session.total_input_tokens + session.total_output_tokens > 0) && (
            <span
              title={`Total tokens: ${session.total_input_tokens.toLocaleString()} input / ${session.total_output_tokens.toLocaleString()} output${
                session.total_reasoning_tokens > 0
                  ? ` (${session.total_reasoning_tokens.toLocaleString()} reasoning)`
                  : ''
              }`}
              className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-300"
            >
              {(session.total_input_tokens + session.total_output_tokens).toLocaleString()} tok
              {session.total_cost > 0 &&
                ` · $${session.total_cost < 0.01 ? session.total_cost.toFixed(4) : session.total_cost.toFixed(3)}`}
            </span>
          )}
        </div>
      </header>
      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {session.messages.map((m) => (
            <MessageCard key={m.id} message={m} />
          ))}

          {isStreaming && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-sm">
              {streamingStatus && (
                <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs text-sky-300">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {streamingStatus}
                </div>
              )}
              {streamingContent ? (
                <div className="markdown-body">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamingContent}</ReactMarkdown>
                </div>
              ) : (
                !streamingStatus && (
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Contacting OpenRouter...
                  </div>
                )
              )}
            </div>
          )}

          {errorMessage && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              {errorMessage}
            </div>
          )}
          <div ref={endRef} />
        </div>
      </div>
      <form
        onSubmit={submitFollowUp}
        className="border-t border-slate-800 bg-slate-900/70 px-6 py-3"
      >
        <div className="mx-auto max-w-3xl space-y-2.5">
          <div className="relative flex flex-wrap items-center gap-2 text-xs">
            <select
              value={session.model}
              onChange={(e) => p.onUpdateSession({ model: e.target.value })}
              className="max-w-[215px] rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-sky-500/60 focus:outline-none"
            >
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>

            <select
              value={reasoningEffort}
              onChange={(e) => setReasoningEffort(e.target.value as ReasoningEffortType)}
              className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-300 focus:border-sky-500/60 focus:outline-none"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>

            <button
              type="button"
              onClick={() => p.onUpdateSession({ enable_web_search: !session.enable_web_search })}
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 ${
                session.enable_web_search
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : 'border-slate-800 bg-slate-950 text-slate-500'
              }`}
            >
              <Globe className="h-3 w-3" />
              Search
            </button>

            <button
              type="button"
              onClick={() => p.onUpdateSession({ enable_web_fetch: !session.enable_web_fetch })}
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 ${
                session.enable_web_fetch
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : 'border-slate-800 bg-slate-950 text-slate-500'
              }`}
            >
              <Link2 className="h-3 w-3" />
              Fetch
            </button>

            {contextDocs.length > 0 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setShowDocsPopover((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-slate-300 hover:border-slate-700"
                >
                  <FileText className="h-3 w-3 text-sky-400" />
                  Notes ({session.active_doc_ids.length}/{contextDocs.length})
                </button>
                {showDocsPopover && (
                  <div className="absolute bottom-8 left-0 z-20 w-72 rounded-xl border border-slate-700 bg-slate-900 p-2.5 shadow-xl">
                    <p className="mb-1.5 text-[11px] font-medium text-slate-400">
                      Included in this conversation
                    </p>
                    <div className="space-y-1">
                      {contextDocs.map((doc) => {
                        const checked = session.active_doc_ids.includes(doc.id)
                        return (
                          <label
                            key={doc.id}
                            className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleDoc(doc.id)}
                              className="accent-sky-500"
                            />
                            <span className="truncate">{doc.title}</span>
                          </label>
                        )
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="flex items-end gap-2">
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  submitFollowUp()
                }
              }}
              placeholder="Continue the thread... (e.g. 'They replied with £130k + 2 days in Soho — draft my response' or 'Prep interview talking points from my Allianz work')"
              className="flex-1 resize-none rounded-xl border border-slate-800 bg-slate-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
            />
            {isStreaming ? (
              <button
                type="button"
                onClick={p.onStopStreaming}
                className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </form>
    </div>
  )
}
