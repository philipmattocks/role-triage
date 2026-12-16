import { useEffect, useState } from 'react'
import { BookOpen, Loader2, Plus, Sparkles, Trash2 } from 'lucide-react'
import type { PursuitStudyTopic, StudyConfidenceType, StudyPriorityType } from '../../types'
import { MarkdownWorkspacePanel } from './MarkdownWorkspacePanel'

interface Props {
  topics: PursuitStudyTopic[]
  isStreaming: boolean
  streamingKey: string | null
  streamingContent: string
  streamingStatus: string | null
  isSuggesting: boolean
  apiKeyConfigured: boolean
  onCreateTopic: (payload: {
    title: string
    category?: string
    priority?: StudyPriorityType
    why_it_matters?: string
  }) => Promise<PursuitStudyTopic>
  onUpdateTopic: (topicId: string, patch: Partial<PursuitStudyTopic>) => Promise<void>
  onDeleteTopic: (topicId: string) => Promise<void>
  onSuggestTopics: () => Promise<void>
  onGenerateGuide: (topicId: string, extraInstruction: string) => void
  onStopStreaming: () => void
  onQuizInCoach: (topic: PursuitStudyTopic) => void
}

const CONF_LABEL: Record<StudyConfidenceType, string> = {
  not_started: 'Not Started',
  reviewing: 'Reviewing',
  confident: 'Confident',
}

const CONF_STYLE: Record<StudyConfidenceType, string> = {
  not_started: 'border-slate-700 bg-slate-800 text-slate-300',
  reviewing: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  confident: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
}

export function PursuitStudyTab(p: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(p.topics[0]?.id ?? null)
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('AI / LLM')
  const [priority, setPriority] = useState<StudyPriorityType>('high')
  const [why, setWhy] = useState('')

  useEffect(() => {
    setSelectedId((prev) => (prev && p.topics.some((t) => t.id === prev) ? prev : (p.topics[0]?.id ?? null)))
  }, [p.topics])

  const active = p.topics.find((t) => t.id === selectedId) ?? null

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return
    const created = await p.onCreateTopic({ title: title.trim(), category: category.trim() || 'Technical', priority, why_it_matters: why.trim() })
    setSelectedId(created.id)
    setTitle('')
    setWhy('')
  }

  return (
    <div className="mx-auto grid max-w-5xl gap-5 lg:grid-cols-[290px_1fr]">
      <div className="space-y-3">
        <div className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-900/60 p-3">
          <button type="button" disabled={p.isSuggesting || !p.apiKeyConfigured} onClick={p.onSuggestTopics} className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40">
            {p.isSuggesting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            {p.isSuggesting ? 'Scanning JD for gaps...' : 'Suggest Topics from JD'}
          </button>
          <form onSubmit={handleAdd} className="space-y-1.5 border-t border-slate-800 pt-2.5">
            <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add topic (e.g. Production RAG)" className="w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none" />
            <div className="grid grid-cols-2 gap-1.5">
              <input type="text" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Category" className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200" />
              <select value={priority} onChange={(e) => setPriority(e.target.value as StudyPriorityType)} className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300">
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <input type="text" value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Why it matters (optional)" className="w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-200 focus:outline-none" />
            <button type="submit" disabled={!title.trim()} className="flex w-full items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40">
              <Plus className="h-3.5 w-3.5" />
              Add Study Topic
            </button>
          </form>
        </div>
        <div className="space-y-1.5">
          {p.topics.map((t) => (
            <div key={t.id} onClick={() => setSelectedId(t.id)} className={`group cursor-pointer rounded-xl border p-3 ${active?.id === t.id ? 'border-sky-500/40 bg-slate-800/90' : 'border-slate-800 bg-slate-900/40'}`}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-slate-100">{t.title}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px]">
                    <span className="rounded bg-slate-950 px-1.5 py-0.5 text-slate-400">{t.category}</span>
                    <span className={`rounded border px-1.5 py-0.5 ${CONF_STYLE[t.confidence]}`}>{CONF_LABEL[t.confidence]}</span>
                  </div>
                </div>
                <button type="button" onClick={(e) => { e.stopPropagation(); p.onDeleteTopic(t.id) }} className="rounded p-1 text-slate-500 opacity-0 hover:text-rose-400 group-hover:opacity-100"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
              {t.why_it_matters && <p className="mt-1.5 line-clamp-2 text-[11px] text-slate-400">{t.why_it_matters}</p>}
            </div>
          ))}
        </div>
      </div>
      <div>
        {!active ? (
          <div className="flex h-64 flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
            <BookOpen className="h-5 w-5 text-slate-600" />
            Add a topic like &ldquo;Production RAG&rdquo; or click &ldquo;Suggest Topics from JD&rdquo;.
          </div>
        ) : (
          <MarkdownWorkspacePanel
            title={active.title}
            subtitle={active.why_it_matters || `${active.category} · ${active.priority} priority`}
            value={active.guide_md}
            placeholder="Click 'Generate Study Guide' to get a structured deep-dive connecting this topic to your background, production tradeoffs, and interview Q&A."
            generateLabel="Generate Study Guide"
            isStreaming={p.isStreaming && p.streamingKey === `topic:${active.id}`}
            streamingContent={p.streamingContent}
            streamingStatus={p.streamingStatus}
            apiKeyConfigured={p.apiKeyConfigured}
            extraInstructionPlaceholder="Optional focus (e.g. 'Focus on hybrid search, reranking, and RAG eval metrics')"
            onSave={(next) => p.onUpdateTopic(active.id, { guide_md: next })}
            onGenerate={(extra) => p.onGenerateGuide(active.id, extra)}
            onStopStreaming={p.onStopStreaming}
            headerActions={
              <>
                <select value={active.confidence} onChange={(e) => p.onUpdateTopic(active.id, { confidence: e.target.value as StudyConfidenceType })} className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1.5 text-xs text-slate-200">
                  <option value="not_started">Not Started</option>
                  <option value="reviewing">Reviewing</option>
                  <option value="confident">Confident</option>
                </select>
                <button type="button" onClick={() => p.onQuizInCoach(active)} className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-2.5 py-1.5 text-xs font-medium text-violet-300 hover:bg-violet-500/20">Quiz Me</button>
              </>
            }
          />
        )}
      </div>
    </div>
  )
}
