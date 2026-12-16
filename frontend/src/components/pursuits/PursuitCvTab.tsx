import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Copy, Edit3, Eye, Loader2, Printer, RotateCcw, Save, Sparkles, Square } from 'lucide-react'
import type { PursuitDetail } from '../../types'
import { MarkdownWorkspacePanel } from './MarkdownWorkspacePanel'

interface PursuitCvTabProps {
  pursuit: PursuitDetail
  masterCvMarkdown: string
  isStreaming: boolean
  streamingKey: string | null
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  onUpdatePursuit: (patch: Partial<PursuitDetail>) => Promise<void>
  onGenerateCvReview: (extraInstruction: string) => void
  onGenerateTailoredCv: (extraInstruction: string) => void
  onGenerateCoverLetter: (extraInstruction: string) => void
  onStopStreaming: () => void
}

const btnCls =
  'inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-300 hover:border-slate-700'

export function PursuitCvTab(p: PursuitCvTabProps) {
  const { pursuit, masterCvMarkdown, isStreaming, streamingKey, streamingContent, streamingStatus } = p
  const [cvMode, setCvMode] = useState<'preview' | 'edit'>('preview')
  const [cvDraft, setCvDraft] = useState(pursuit.tailored_cv_md || masterCvMarkdown)
  const [cvInstruction, setCvInstruction] = useState('')
  const [copied, setCopied] = useState(false)
  const [copiedCover, setCopiedCover] = useState(false)
  const [savingCv, setSavingCv] = useState(false)
  const [printTarget, setPrintTarget] = useState<'cv' | 'cover'>('cv')

  useEffect(() => {
    setCvDraft(pursuit.tailored_cv_md || masterCvMarkdown)
  }, [pursuit.id, pursuit.tailored_cv_md, masterCvMarkdown])

  const isTailoring = isStreaming && streamingKey === 'tailored-cv'
  const displayedCv = isTailoring ? streamingContent : cvDraft
  const cvDirty = cvDraft !== pursuit.tailored_cv_md

  const handleSaveCv = async () => {
    setSavingCv(true)
    try {
      await p.onUpdatePursuit({ tailored_cv_md: cvDraft })
      setCvMode('preview')
    } finally {
      setSavingCv(false)
    }
  }

  const handleCopyCv = async () => {
    try {
      await navigator.clipboard.writeText(displayedCv)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore
    }
  }

  const handleCopyCoverLetter = async () => {
    const text = isStreaming && streamingKey === 'cover-letter' ? streamingContent : pursuit.cover_letter_md
    if (!text.trim()) return
    try {
      await navigator.clipboard.writeText(text)
      setCopiedCover(true)
      setTimeout(() => setCopiedCover(false), 1800)
    } catch {
      // ignore
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="no-print">
        <MarkdownWorkspacePanel
          title="CV Review, Gaps & Bullet Rewrites"
          subtitle="Surgical comparison of your CV + project notes against the JD."
          value={pursuit.cv_review_md}
          placeholder="Click 'Analyze CV vs JD' for bullet rewrites, keyword gaps, and what to trim."
          generateLabel="Analyze CV vs JD"
          isStreaming={isStreaming && streamingKey === 'cv-review'}
          streamingContent={streamingContent}
          streamingStatus={streamingStatus}
          apiKeyConfigured={p.apiKeyConfigured}
          extraInstructionPlaceholder="Optional guidance (e.g. 'Target a 2-page CV and highlight agentic evals')"
          onSave={(next) => p.onUpdatePursuit({ cv_review_md: next })}
          onGenerate={p.onGenerateCvReview}
          onStopStreaming={p.onStopStreaming}
        />
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="no-print flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Role-Tailored CV</h3>
            <p className="text-[11px] text-slate-400">Edit manually or let AI draft from your Master CV + CV Review.</p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button type="button" onClick={() => { setCvDraft(masterCvMarkdown); p.onUpdatePursuit({ tailored_cv_md: masterCvMarkdown }) }} className={btnCls}>
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Master
            </button>
            <button type="button" onClick={() => setCvMode((m) => (m === 'preview' ? 'edit' : 'preview'))} className={btnCls}>
              {cvMode === 'preview' ? <Edit3 className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              {cvMode === 'preview' ? 'Edit' : 'Preview'}
            </button>
            {cvDirty && !isTailoring && (
              <button type="button" disabled={savingCv} onClick={handleSaveCv} className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-50">
                <Save className="h-3.5 w-3.5" />
                {savingCv ? 'Saving...' : 'Save CV'}
              </button>
            )}
            <button type="button" onClick={handleCopyCv} className={btnCls}>
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy MD'}
            </button>
            <button type="button" onClick={() => { setPrintTarget('cv'); setCvMode('preview'); setTimeout(() => window.print(), 50) }} className={btnCls}>
              <Printer className="h-3.5 w-3.5" />
              Print / PDF
            </button>
            {isTailoring ? (
              <button type="button" onClick={p.onStopStreaming} className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200">
                <Square className="h-3 w-3 fill-current" />
                Stop
              </button>
            ) : (
              <button type="button" disabled={!p.apiKeyConfigured} onClick={() => { setCvMode('preview'); p.onGenerateTailoredCv(cvInstruction.trim()) }} className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40">
                <Sparkles className="h-3.5 w-3.5" />
                Draft Tailored CV
              </button>
            )}
          </div>
        </div>
        <div className="no-print border-b border-slate-800/80 bg-slate-950/40 px-4 py-2">
          <input type="text" value={cvInstruction} onChange={(e) => setCvInstruction(e.target.value)} placeholder="Optional tailoring instructions (e.g. 'Keep concise and put Allianz/Otera eval metrics up top')" className="w-full bg-transparent text-xs text-slate-200 placeholder-slate-500 focus:outline-none" />
        </div>
        <div className={printTarget === 'cv' ? 'print-cv-sheet p-5' : 'no-print p-5'}>
          {isTailoring && streamingStatus && (
            <div className="no-print mb-3 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs text-sky-300">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              {streamingStatus}
            </div>
          )}
          {cvMode === 'edit' && !isTailoring ? (
            <textarea rows={24} value={cvDraft} onChange={(e) => setCvDraft(e.target.value)} className="w-full rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-xs leading-relaxed text-slate-200 focus:border-sky-500/60 focus:outline-none" />
          ) : (
            <div className="markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{displayedCv || 'No CV content yet.'}</ReactMarkdown>
            </div>
          )}
        </div>
      </div>

      <div className={printTarget === 'cover' ? 'print-cv-sheet' : 'no-print'}>
        <MarkdownWorkspacePanel
          title="Cover Letter"
          subtitle="Concise, role-specific cover letter grounded in your CV, project notes, and CV review."
          value={pursuit.cover_letter_md}
          placeholder="Click 'Draft Cover Letter' to generate a concise, tailored cover letter for this role."
          generateLabel="Draft Cover Letter"
          isStreaming={isStreaming && streamingKey === 'cover-letter'}
          streamingContent={streamingContent}
          streamingStatus={streamingStatus}
          apiKeyConfigured={p.apiKeyConfigured}
          extraInstructionPlaceholder="Optional guidance (e.g. 'Keep under 300 words, highlight production LLM evals and customer-facing delivery')"
          onSave={(next) => p.onUpdatePursuit({ cover_letter_md: next })}
          onGenerate={p.onGenerateCoverLetter}
          onStopStreaming={p.onStopStreaming}
          headerActions={
            (pursuit.cover_letter_md.trim() || (isStreaming && streamingKey === 'cover-letter')) ? (
              <>
                <button type="button" onClick={handleCopyCoverLetter} className={btnCls}>
                  {copiedCover ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedCover ? 'Copied' : 'Copy MD'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPrintTarget('cover')
                    setTimeout(() => window.print(), 50)
                  }}
                  className={btnCls}
                >
                  <Printer className="h-3.5 w-3.5" />
                  Print / PDF
                </button>
              </>
            ) : undefined
          }
        />
      </div>
    </div>
  )
}
