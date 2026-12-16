import { useEffect, useState } from 'react'
import { Calendar, Plus, Save, Trash2 } from 'lucide-react'
import type { InterviewStage, InterviewStageStatus, InterviewStageType } from '../../types'
import { MarkdownWorkspacePanel } from './MarkdownWorkspacePanel'

interface StageEditorPanelProps {
  stage: InterviewStage
  isStreaming: boolean
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  onUpdate: (patch: Partial<InterviewStage>) => Promise<void>
  onGeneratePrep: (extraInstruction: string) => void
  onStopStreaming: () => void
  onStartMock: () => void
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none'

export function StageEditorPanel({
  stage,
  isStreaming,
  streamingContent,
  streamingStatus,
  apiKeyConfigured,
  onUpdate,
  onGeneratePrep,
  onStopStreaming,
  onStartMock,
}: StageEditorPanelProps) {
  const [name, setName] = useState(stage.name)
  const [status, setStatus] = useState<InterviewStageStatus>(stage.status)
  const [scheduledAt, setScheduledAt] = useState(stage.scheduled_at)
  const [interviewerInfo, setInterviewerInfo] = useState(stage.interviewer_info)
  const [debrief, setDebrief] = useState(stage.debrief_notes_md)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setName(stage.name)
    setStatus(stage.status)
    setScheduledAt(stage.scheduled_at)
    setInterviewerInfo(stage.interviewer_info)
    setDebrief(stage.debrief_notes_md)
  }, [stage])

  const dirty =
    name !== stage.name ||
    status !== stage.status ||
    scheduledAt !== stage.scheduled_at ||
    interviewerInfo !== stage.interviewer_info ||
    debrief !== stage.debrief_notes_md

  const saveMeta = async () => {
    setSaving(true)
    try {
      await onUpdate({
        name: name.trim() || stage.name,
        status,
        scheduled_at: scheduledAt,
        interviewer_info: interviewerInfo,
        debrief_notes_md: debrief,
      })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-sm font-semibold text-slate-100 focus:border-sky-500/60 focus:outline-none" />
            <select value={status} onChange={(e) => setStatus(e.target.value as InterviewStageStatus)} className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200">
              <option value="upcoming">Upcoming</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={onStartMock} className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-2.5 py-1.5 text-xs font-medium text-violet-300 hover:bg-violet-500/20">
              Mock Interview in Coach
            </button>
            {dirty && (
              <button type="button" disabled={saving} onClick={saveMeta} className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-emerald-400">
                <Save className="h-3.5 w-3.5" />
                {saving ? 'Saving...' : 'Save'}
              </button>
            )}
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <input type="text" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} placeholder="Date / Time (e.g. Thu 10am GMT)" className={inputCls} />
          <input type="text" value={interviewerInfo} onChange={(e) => setInterviewerInfo(e.target.value)} placeholder="Interviewer(s), LinkedIn, format notes..." className={inputCls} />
        </div>
      </div>

      <MarkdownWorkspacePanel
        title={`${stage.name} — Prep Pack`}
        subtitle="Uses JD, your projects, interviewer notes, and debriefs from earlier stages."
        value={stage.prep_notes_md}
        placeholder="Click 'Generate Stage Prep' for likely questions, answer frameworks, and questions to ask."
        generateLabel="Generate Stage Prep"
        isStreaming={isStreaming}
        streamingContent={streamingContent}
        streamingStatus={streamingStatus}
        apiKeyConfigured={apiKeyConfigured}
        extraInstructionPlaceholder="Optional prep focus (e.g. 'Focus on latency/evals tradeoffs and system architecture')"
        onSave={(next) => onUpdate({ prep_notes_md: next })}
        onGenerate={onGeneratePrep}
        onStopStreaming={onStopStreaming}
      />

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-2 flex items-center justify-between">
          <div>
            <h4 className="text-xs font-semibold text-slate-200">Post-Interview Debrief Notes</h4>
            <p className="text-[11px] text-slate-400">Notes here feed automatically into prep for later interview stages.</p>
          </div>
          {debrief !== stage.debrief_notes_md && (
            <button type="button" disabled={saving} onClick={saveMeta} className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1 text-xs font-medium text-slate-950">
              <Save className="h-3 w-3" />
              Save Debrief
            </button>
          )}
        </div>
        <textarea rows={5} value={debrief} onChange={(e) => setDebrief(e.target.value)} placeholder="What went well, what they probed deeply on, follow-ups for next round..." className={`${inputCls} leading-relaxed`} />
      </div>
    </div>
  )
}
