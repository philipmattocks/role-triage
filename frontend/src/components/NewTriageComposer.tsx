import { useState } from 'react'
import { FileText, Globe, Link2, Send, Sparkles } from 'lucide-react'
import type { ContextDoc, OpenRouterModel, ReasoningEffortType } from '../types'

interface NewTriageComposerProps {
  models: OpenRouterModel[]
  defaultModel: string
  defaultWebSearch: boolean
  defaultWebFetch: boolean
  defaultReasoningEffort: ReasoningEffortType
  contextDocs: ContextDoc[]
  isStreaming: boolean
  apiKeyConfigured: boolean
  onStartTriage: (payload: {
    recruiter_message: string
    job_description: string
    urls: string[]
    extra_note: string
    model: string
    enable_web_search: boolean
    enable_web_fetch: boolean
    reasoning_effort: ReasoningEffortType
    active_doc_ids: string[]
  }) => void
  onOpenSettings: () => void
}

export function NewTriageComposer({
  models,
  defaultModel,
  defaultWebSearch,
  defaultWebFetch,
  defaultReasoningEffort,
  contextDocs,
  isStreaming,
  apiKeyConfigured,
  onStartTriage,
  onOpenSettings,
}: NewTriageComposerProps) {
  const [recruiterMessage, setRecruiterMessage] = useState('')
  const [jobDescription, setJobDescription] = useState('')
  const [urlsText, setUrlsText] = useState('')
  const [extraNote, setExtraNote] = useState('')
  const [showExtraFields, setShowExtraFields] = useState(false)

  const [model, setModel] = useState(defaultModel)
  const [webSearch, setWebSearch] = useState(defaultWebSearch)
  const [webFetch, setWebFetch] = useState(defaultWebFetch)
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffortType>(defaultReasoningEffort)
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(() =>
    contextDocs.filter((d) => d.enabled_by_default).map((d) => d.id),
  )

  const toggleDoc = (id: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const urls = urlsText.split(/\n+/).map((u) => u.trim()).filter(Boolean)
    if (!recruiterMessage.trim() && !jobDescription.trim() && urls.length === 0) return

    onStartTriage({
      recruiter_message: recruiterMessage,
      job_description: jobDescription,
      urls,
      extra_note: extraNote,
      model,
      enable_web_search: webSearch,
      enable_web_fetch: webFetch,
      reasoning_effort: reasoningEffort,
      active_doc_ids: selectedDocIds,
    })
  }

  const canSubmit =
    !isStreaming &&
    (recruiterMessage.trim().length > 0 ||
      jobDescription.trim().length > 0 ||
      urlsText.trim().length > 0)

  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center overflow-y-auto px-6 py-8">
      <div className="mb-6">
        <div className="inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
          <Sparkles className="h-3.5 w-3.5" />
          Job & Recruiter Triage
        </div>
        <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-50">
          Paste a recruiter message or job description
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          Searches the web for unnamed companies & live JDs, scores fit against your CV & project
          notes, checks your preferences, and drafts a reply.
        </p>
      </div>

      {!apiKeyConfigured && (
        <div className="mb-5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          <strong className="font-semibold">OpenRouter API key not found.</strong> Copy{' '}
          <code className="rounded bg-slate-900 px-1.5 py-0.5">.env.example</code> to{' '}
          <code className="rounded bg-slate-900 px-1.5 py-0.5">.env</code> and set{' '}
          <code className="rounded bg-slate-900 px-1.5 py-0.5">OPENROUTER_API_KEY</code>.
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-lg">
          <label className="mb-1.5 block text-xs font-medium text-slate-300">
            Recruiter message or job description
          </label>
          <textarea
            rows={8}
            value={recruiterMessage}
            onChange={(e) => setRecruiterMessage(e.target.value)}
            placeholder="Paste LinkedIn InMail, recruiter email, or full JD here..."
            className="w-full resize-y rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
          />

          <div className="mt-3 flex items-center justify-between">
            <button
              type="button"
              onClick={() => setShowExtraFields((v) => !v)}
              className="text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              {showExtraFields
                ? 'Hide separate JD / URL fields'
                : '+ Add separate JD, links, or notes'}
            </button>
            <button
              type="button"
              onClick={onOpenSettings}
              className="text-xs text-slate-400 hover:text-slate-200"
            >
              Edit preferences / CV
            </button>
          </div>
          {showExtraFields && (
            <div className="mt-4 space-y-3 border-t border-slate-800 pt-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Separate Job Description (optional)
                </label>
                <textarea
                  rows={5}
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  placeholder="If the recruiter sent a separate JD PDF/text, paste it here..."
                  className="w-full resize-y rounded-lg border border-slate-800 bg-slate-950/80 p-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                    <Link2 className="h-3.5 w-3.5 text-slate-400" />
                    URLs to fetch (one per line)
                  </label>
                  <textarea
                    rows={2}
                    value={urlsText}
                    onChange={(e) => setUrlsText(e.target.value)}
                    placeholder="https://company.com/careers/..."
                    className="w-full resize-none rounded-lg border border-slate-800 bg-slate-950/80 p-2 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Your extra note for this role
                  </label>
                  <textarea
                    rows={2}
                    value={extraNote}
                    onChange={(e) => setExtraNote(e.target.value)}
                    placeholder="e.g. Recruiter mentioned £130k verbally..."
                    className="w-full resize-none rounded-lg border border-slate-800 bg-slate-950/80 p-2 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
                  />
                </div>
              </div>
            </div>
          )}
          {contextDocs.length > 0 && (
            <div className="mt-4 border-t border-slate-800 pt-3">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
                <FileText className="h-3.5 w-3.5" />
                Supplemental project notes included
              </div>
              <div className="flex flex-wrap gap-1.5">
                {contextDocs.map((doc) => {
                  const active = selectedDocIds.includes(doc.id)
                  return (
                    <button
                      type="button"
                      key={doc.id}
                      onClick={() => toggleDoc(doc.id)}
                      className={`rounded-full border px-2.5 py-1 text-xs transition ${
                        active
                          ? 'border-sky-500/40 bg-sky-500/15 text-sky-200'
                          : 'border-slate-800 bg-slate-950 text-slate-400 hover:border-slate-700'
                      }`}
                    >
                      {active ? '✓ ' : '+ '}
                      {doc.title}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="max-w-[230px] rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500/60 focus:outline-none"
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
                title="Reasoning effort"
                className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1.5 text-xs text-slate-300 focus:border-sky-500/60 focus:outline-none"
              >
                <option value="low">Reasoning: Low</option>
                <option value="medium">Reasoning: Medium</option>
                <option value="high">Reasoning: High</option>
              </select>

              <button
                type="button"
                onClick={() => setWebSearch((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                  webSearch
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                    : 'border-slate-800 bg-slate-950 text-slate-500'
                }`}
              >
                <Globe className="h-3.5 w-3.5" />
                Web Search
              </button>

              <button
                type="button"
                onClick={() => setWebFetch((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                  webFetch
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                    : 'border-slate-800 bg-slate-950 text-slate-500'
                }`}
              >
                <Link2 className="h-3.5 w-3.5" />
                Web Fetch
              </button>
            </div>

            <button
              type="submit"
              disabled={!canSubmit}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
              Run Triage
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
