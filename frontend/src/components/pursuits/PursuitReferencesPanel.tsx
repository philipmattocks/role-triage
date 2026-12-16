import { useState } from 'react'
import { ChevronDown, ChevronRight, ExternalLink, Loader2, Plus, Trash2 } from 'lucide-react'
import type { PursuitReference } from '../../types'

interface Props {
  references: PursuitReference[]
  onCreateReference: (payload: { title?: string; url?: string; content?: string; fetch_from_url?: boolean }) => Promise<void>
  onUpdateReference: (refId: string, patch: Partial<PursuitReference>) => Promise<void>
  onDeleteReference: (refId: string) => Promise<void>
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none'

export function PursuitReferencesPanel(p: Props) {
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [content, setContent] = useState('')
  const [fetchFromUrl, setFetchFromUrl] = useState(true)
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim() && !url.trim() && !content.trim()) return
    setAdding(true)
    setError(null)
    try {
      await p.onCreateReference({
        title: title.trim(),
        url: url.trim(),
        content: content.trim(),
        fetch_from_url: fetchFromUrl && Boolean(url.trim()) && !content.trim(),
      })
      setTitle('')
      setUrl('')
      setContent('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add reference')
    } finally {
      setAdding(false)
    }
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-slate-100">Reference Materials & Guides ({p.references.length})</h3>
        <p className="text-[11px] text-slate-400">Add hiring manager guides, GitHub repos, or notes. Enabled items feed automatically into AI prompts for this role.</p>
      </div>
      <form onSubmit={handleAdd} className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
        <div className="grid gap-2 md:grid-cols-2">
          <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title (optional if fetching URL)" className={inputCls} />
          <input type="text" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="URL (e.g. https://github.com/pierpaolo28/Awesome-FDE-Roadmap)" className={inputCls} />
        </div>
        <textarea rows={3} value={content} onChange={(e) => setContent(e.target.value)} placeholder="Paste notes/markdown here (or leave blank to fetch from URL)" className={`${inputCls} leading-relaxed`} />
        {error && <p className="text-xs text-rose-300">{error}</p>}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-400">
            <input type="checkbox" checked={fetchFromUrl} onChange={(e) => setFetchFromUrl(e.target.checked)} className="accent-sky-500" />
            Fetch page/README text from URL
          </label>
          <button type="submit" disabled={adding || (!title.trim() && !url.trim() && !content.trim())} className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40">
            {adding ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            {adding ? 'Adding...' : 'Add Reference'}
          </button>
        </div>
      </form>
      {p.references.length > 0 && (
        <ul className="mt-3 space-y-2">
          {p.references.map((ref) => {
            const expanded = expandedId === ref.id
            return (
              <li key={ref.id} className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <input type="checkbox" checked={ref.enabled} onChange={() => p.onUpdateReference(ref.id, { enabled: !ref.enabled })} title="Include in AI prompts" className="accent-sky-500" />
                    <button type="button" onClick={() => setExpandedId(expanded ? null : ref.id)} className="flex min-w-0 items-center gap-1 text-left text-xs font-semibold text-slate-100 hover:text-sky-300">
                      {expanded ? <ChevronDown className="h-3.5 w-3.5 shrink-0" /> : <ChevronRight className="h-3.5 w-3.5 shrink-0" />}
                      <span className="truncate">{ref.title}</span>
                    </button>
                    {ref.content && <span className="shrink-0 text-[10px] text-slate-500">{ref.content.length.toLocaleString()} chars</span>}
                  </div>
                  <div className="flex items-center gap-2">
                    {ref.url && (
                      <a href={ref.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-[11px] text-sky-400 hover:underline"><ExternalLink className="h-3 w-3" /> Link</a>
                    )}
                    <button type="button" onClick={() => p.onDeleteReference(ref.id)} className="rounded p-1 text-slate-500 hover:text-rose-400"><Trash2 className="h-3.5 w-3.5" /></button>
                  </div>
                </div>
                {expanded && ref.content && <pre className="mt-2 max-h-60 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-950 p-2.5 text-[11px] leading-relaxed text-slate-300">{ref.content}</pre>}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
