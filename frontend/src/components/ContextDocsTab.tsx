import { useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import type { ContextDoc } from '../types'

interface ContextDocsTabProps {
  docs: ContextDoc[]
  onCreate: (payload: {
    title: string
    description: string
    content: string
    enabled_by_default: boolean
  }) => Promise<void>
  onUpdate: (
    id: string,
    payload: Partial<{
      title: string
      description: string
      content: string
      enabled_by_default: boolean
    }>,
  ) => Promise<void>
  onDelete: (id: string) => Promise<void>
}

export function ContextDocsTab({ docs, onCreate, onUpdate, onDelete }: ContextDocsTabProps) {
  const [selectedId, setSelectedId] = useState<string | 'new'>(docs[0]?.id ?? 'new')
  const selectedDoc = docs.find((d) => d.id === selectedId) ?? null

  const [title, setTitle] = useState(selectedDoc?.title ?? '')
  const [description, setDescription] = useState(selectedDoc?.description ?? '')
  const [content, setContent] = useState(selectedDoc?.content ?? '')
  const [enabledByDefault, setEnabledByDefault] = useState(selectedDoc?.enabled_by_default ?? true)
  const [saving, setSaving] = useState(false)
  const [savedNotice, setSavedNotice] = useState<string | null>(null)

  const selectDoc = (doc: ContextDoc | null) => {
    if (doc) {
      setSelectedId(doc.id)
      setTitle(doc.title)
      setDescription(doc.description)
      setContent(doc.content)
      setEnabledByDefault(doc.enabled_by_default)
    } else {
      setSelectedId('new')
      setTitle('')
      setDescription('')
      setContent('')
      setEnabledByDefault(true)
    }
    setSavedNotice(null)
  }

  const handleSave = async () => {
    if (!title.trim()) return
    setSaving(true)
    setSavedNotice(null)
    try {
      if (selectedId === 'new') {
        await onCreate({
          title: title.trim(),
          description: description.trim(),
          content,
          enabled_by_default: enabledByDefault,
        })
        setSavedNotice('Project note added')
      } else {
        await onUpdate(selectedId, {
          title: title.trim(),
          description: description.trim(),
          content,
          enabled_by_default: enabledByDefault,
        })
        setSavedNotice('Project note saved')
      }
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: string) => {
    await onDelete(id)
    const remaining = docs.filter((d) => d.id !== id)
    selectDoc(remaining[0] ?? null)
  }

  return (
    <div className="grid gap-4 md:grid-cols-[220px_1fr]">
      <div className="space-y-2">
        <button
          type="button"
          onClick={() => selectDoc(null)}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-xs font-medium text-sky-300 hover:bg-sky-500/20"
        >
          <Plus className="h-3.5 w-3.5" />
          New Project Note
        </button>

        <div className="space-y-1">
          {docs.map((doc) => (
            <div
              key={doc.id}
              role="button"
              tabIndex={0}
              onClick={() => selectDoc(doc)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') selectDoc(doc)
              }}
              className={`group flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs transition ${
                selectedId === doc.id
                  ? 'border-sky-500/40 bg-slate-800 text-slate-100'
                  : 'border-slate-800/80 bg-slate-950/50 text-slate-300 hover:border-slate-700'
              }`}
            >
              <div className="min-w-0">
                <p className="truncate font-medium">{doc.title}</p>
                <p className="text-[10px] text-slate-500">
                  {doc.enabled_by_default ? 'Default: ON' : 'Default: OFF'}
                </p>
              </div>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  handleDelete(doc.id)
                }}
                title="Delete note"
                className="rounded p-1 text-slate-500 opacity-0 hover:bg-slate-700 hover:text-rose-400 group-hover:opacity-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
      <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
        <p className="text-xs text-slate-400">
          Add detailed case studies or project write-ups (beyond what fits on your CV). Toggle
          which notes are included by default or per triage session.
        </p>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Title</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Allianz Claims Automation Project"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-slate-100 focus:border-sky-500/60 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Short description
            </label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="When should the analyst use this?"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-slate-100 focus:border-sky-500/60 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            Project details (Markdown / text)
          </label>
          <textarea
            rows={12}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Context, stakes, technical challenges, architecture, measurable outcomes..."
            className="w-full resize-y rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-xs text-slate-100 focus:border-sky-500/60 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={enabledByDefault}
              onChange={(e) => setEnabledByDefault(e.target.checked)}
              className="accent-sky-500"
            />
            Include by default in new triage sessions
          </label>

          <div className="flex items-center gap-2">
            {savedNotice && <span className="text-xs text-emerald-400">{savedNotice}</span>}
            <button
              type="button"
              disabled={saving || !title.trim()}
              onClick={handleSave}
              className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
            >
              {saving ? 'Saving...' : selectedId === 'new' ? 'Add Note' : 'Save Note'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
