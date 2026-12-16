import { useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, Save } from 'lucide-react'
import type { PursuitDetail, PursuitReference } from '../../types'
import { MarkdownWorkspacePanel } from './MarkdownWorkspacePanel'
import { PursuitReferencesPanel } from './PursuitReferencesPanel'

interface PursuitOverviewTabProps {
  pursuit: PursuitDetail
  isStreaming: boolean
  streamingKey: string | null
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  onUpdatePursuit: (patch: Partial<PursuitDetail>) => Promise<void>
  onCreateReference: (payload: {
    title?: string
    url?: string
    content?: string
    fetch_from_url?: boolean
  }) => Promise<void>
  onUpdateReference: (refId: string, patch: Partial<PursuitReference>) => Promise<void>
  onDeleteReference: (refId: string) => Promise<void>
  onGeneratePositioning: (extraInstruction: string) => void
  onStopStreaming: () => void
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none'

export function PursuitOverviewTab({
  pursuit,
  isStreaming,
  streamingKey,
  streamingContent,
  streamingStatus,
  apiKeyConfigured,
  onUpdatePursuit,
  onCreateReference,
  onUpdateReference,
  onDeleteReference,
  onGeneratePositioning,
  onStopStreaming,
}: PursuitOverviewTabProps) {
  const [jobUrl, setJobUrl] = useState(pursuit.job_url)
  const [location, setLocation] = useState(pursuit.location)
  const [compNotes, setCompNotes] = useState(pursuit.compensation_notes)
  const [contactsNotes, setContactsNotes] = useState(pursuit.contacts_notes)
  const [jd, setJd] = useState(pursuit.job_description)
  const [triageSummary, setTriageSummary] = useState(pursuit.triage_summary)
  const [showJdEditor, setShowJdEditor] = useState(!pursuit.job_description.trim())
  const [savingMeta, setSavingMeta] = useState(false)

  useEffect(() => {
    setJobUrl(pursuit.job_url)
    setLocation(pursuit.location)
    setCompNotes(pursuit.compensation_notes)
    setContactsNotes(pursuit.contacts_notes)
    setJd(pursuit.job_description)
    setTriageSummary(pursuit.triage_summary)
  }, [pursuit])

  const metaDirty =
    jobUrl !== pursuit.job_url ||
    location !== pursuit.location ||
    compNotes !== pursuit.compensation_notes ||
    contactsNotes !== pursuit.contacts_notes ||
    jd !== pursuit.job_description ||
    triageSummary !== pursuit.triage_summary

  const saveMeta = async () => {
    setSavingMeta(true)
    try {
      await onUpdatePursuit({
        job_url: jobUrl,
        location,
        compensation_notes: compNotes,
        contacts_notes: contactsNotes,
        job_description: jd,
        triage_summary: triageSummary,
      })
    } finally {
      setSavingMeta(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Role Details & Context</h3>
            <p className="text-[11px] text-slate-400">Used across CV, stage prep, study guides, and coach chat.</p>
          </div>
          {metaDirty && (
            <button type="button" disabled={savingMeta} onClick={saveMeta} className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-50">
              <Save className="h-3.5 w-3.5" />
              {savingMeta ? 'Saving...' : 'Save Details'}
            </button>
          )}
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <input type="text" value={jobUrl} onChange={(e) => setJobUrl(e.target.value)} placeholder="Posting URL (https://...)" className={inputCls} />
          <input type="text" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Location / Hybrid" className={inputCls} />
          <input type="text" value={compNotes} onChange={(e) => setCompNotes(e.target.value)} placeholder="Compensation notes" className={inputCls} />
          <input type="text" value={contactsNotes} onChange={(e) => setContactsNotes(e.target.value)} placeholder="Recruiter / Hiring Manager contacts" className={inputCls} />
        </div>
        <div className="mt-3 border-t border-slate-800/80 pt-3">
          <button type="button" onClick={() => setShowJdEditor((v) => !v)} className="flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-slate-100">
            {showJdEditor ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            Job Description & Triage Notes ({jd.trim() ? `${jd.length.toLocaleString()} chars` : 'empty'})
          </button>
          {showJdEditor && (
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <textarea rows={8} value={jd} onChange={(e) => setJd(e.target.value)} placeholder="Paste the full JD here..." className={`${inputCls} p-2.5 leading-relaxed`} />
              <textarea rows={8} value={triageSummary} onChange={(e) => setTriageSummary(e.target.value)} placeholder="Initial triage summary & background notes..." className={`${inputCls} p-2.5 leading-relaxed`} />
            </div>
          )}
        </div>
      </div>

      <PursuitReferencesPanel
        references={pursuit.references}
        onCreateReference={onCreateReference}
        onUpdateReference={onUpdateReference}
        onDeleteReference={onDeleteReference}
      />

      <MarkdownWorkspacePanel
        title="Positioning, Presentation & Example Projects"
        subtitle="Tailored 2-minute pitch, requirement → evidence map, gap bridges, and best project stories."
        value={pursuit.positioning_md}
        placeholder="Click 'Generate Positioning' to build your pitch, relevant example projects, and gap strategy."
        generateLabel="Generate Positioning"
        isStreaming={isStreaming && streamingKey === 'positioning'}
        streamingContent={streamingContent}
        streamingStatus={streamingStatus}
        apiKeyConfigured={apiKeyConfigured}
        extraInstructionPlaceholder="Optional focus (e.g. 'Emphasise forward-deployed customer ownership and evals')"
        onSave={(next) => onUpdatePursuit({ positioning_md: next })}
        onGenerate={onGeneratePositioning}
        onStopStreaming={onStopStreaming}
      />
    </div>
  )
}
