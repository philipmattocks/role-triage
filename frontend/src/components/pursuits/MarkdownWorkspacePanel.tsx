import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Edit3, Eye, Loader2, Save, Sparkles, Square } from 'lucide-react'

interface MarkdownWorkspacePanelProps {
  title: string
  subtitle?: string
  value: string
  placeholder: string
  generateLabel: string
  isStreaming: boolean
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  extraInstructionPlaceholder?: string
  onSave: (nextValue: string) => Promise<void> | void
  onGenerate: (extraInstruction: string) => void
  onStopStreaming: () => void
  headerActions?: React.ReactNode
}

export function MarkdownWorkspacePanel({
  title,
  subtitle,
  value,
  placeholder,
  generateLabel,
  isStreaming,
  streamingContent,
  streamingStatus,
  apiKeyConfigured,
  extraInstructionPlaceholder,
  onSave,
  onGenerate,
  onStopStreaming,
  headerActions,
}: MarkdownWorkspacePanelProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value)
  const [extraInstruction, setExtraInstruction] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setDraft(value)
  }, [value])

  const hasUnsaved = draft !== value

  const handleSave = async () => {
    setSaving(true)
    try {
      await onSave(draft)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  const displayContent = isStreaming ? streamingContent : value

  return (
    <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/60">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
          {subtitle && <p className="text-[11px] text-slate-400">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {headerActions}
          {!isStreaming && (
            <button
              type="button"
              onClick={() => setEditing((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-300 hover:border-slate-700"
            >
              {editing ? <Eye className="h-3.5 w-3.5" /> : <Edit3 className="h-3.5 w-3.5" />}
              {editing ? 'Preview' : 'Edit'}
            </button>
          )}
          {editing && hasUnsaved && (
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          )}
          {isStreaming ? (
            <button
              type="button"
              onClick={onStopStreaming}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/25"
            >
              <Square className="h-3 w-3 fill-current" />
              Stop
            </button>
          ) : (
            <button
              type="button"
              disabled={!apiKeyConfigured}
              onClick={() => {
                setEditing(false)
                onGenerate(extraInstruction.trim())
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {value.trim() ? `Regenerate` : generateLabel}
            </button>
          )}
        </div>
      </div>

      {extraInstructionPlaceholder && (
        <div className="border-b border-slate-800/80 bg-slate-950/40 px-4 py-2">
          <input
            type="text"
            value={extraInstruction}
            onChange={(e) => setExtraInstruction(e.target.value)}
            placeholder={extraInstructionPlaceholder}
            className="w-full bg-transparent text-xs text-slate-200 placeholder-slate-500 focus:outline-none"
          />
        </div>
      )}

      <div className="p-4">
        {isStreaming && streamingStatus && (
          <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs text-sky-300">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            {streamingStatus}
          </div>
        )}

        {editing && !isStreaming ? (
          <textarea
            rows={16}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={placeholder}
            className="w-full rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-xs leading-relaxed text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
          />
        ) : displayContent.trim() ? (
          <div className="markdown-body">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                a: ({ ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
              }}
            >
              {displayContent}
            </ReactMarkdown>
          </div>
        ) : isStreaming ? (
          <div className="flex items-center gap-2 py-6 text-xs text-slate-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Generating...
          </div>
        ) : (
          <p className="py-6 text-center text-xs text-slate-500">{placeholder}</p>
        )}
      </div>
    </div>
  )
}
