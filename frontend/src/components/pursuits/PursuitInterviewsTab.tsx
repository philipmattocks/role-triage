import { useEffect, useState } from 'react'
import { Calendar, Plus, Trash2 } from 'lucide-react'
import type { InterviewStage, InterviewStageStatus, InterviewStageType } from '../../types'
import { StageEditorPanel } from './StageEditorPanel'

interface Props {
  stages: InterviewStage[]
  isStreaming: boolean
  streamingKey: string | null
  streamingContent: string
  streamingStatus: string | null
  apiKeyConfigured: boolean
  onCreateStage: (payload: { name: string; stage_type: InterviewStageType }) => Promise<InterviewStage>
  onUpdateStage: (stageId: string, patch: Partial<InterviewStage>) => Promise<void>
  onDeleteStage: (stageId: string) => Promise<void>
  onGenerateStagePrep: (stageId: string, extraInstruction: string) => void
  onStopStreaming: () => void
  onStartMockInCoach: (stage: InterviewStage) => void
}

const PRESETS: { name: string; type: InterviewStageType }[] = [
  { name: 'Recruiter Screen', type: 'recruiter' },
  { name: 'Hiring Manager', type: 'hiring_manager' },
  { name: 'Technical', type: 'technical' },
  { name: 'System Design', type: 'system_design' },
  { name: 'Final', type: 'final' },
]

const STATUS_BADGE: Record<InterviewStageStatus, string> = {
  upcoming: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  completed: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  cancelled: 'border-slate-700 bg-slate-800 text-slate-400',
}

export function PursuitInterviewsTab(p: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(p.stages[0]?.id ?? null)
  const [newName, setNewName] = useState('')
  const [newType, setNewType] = useState<InterviewStageType>('technical')

  useEffect(() => {
    setSelectedId((prev) => (prev && p.stages.some((s) => s.id === prev) ? prev : (p.stages[0]?.id ?? null)))
  }, [p.stages])

  const active = p.stages.find((s) => s.id === selectedId) ?? null
  const handleAdd = async (name: string, stage_type: InterviewStageType) => {
    if (!name.trim()) return
    const created = await p.onCreateStage({ name: name.trim(), stage_type })
    setSelectedId(created.id)
    setNewName('')
  }

  return (
    <div className="mx-auto grid max-w-5xl gap-5 lg:grid-cols-[270px_1fr]">
      <div className="space-y-3">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3">
          <p className="mb-2 text-xs font-semibold text-slate-200">Add Stage</p>
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((pr) => (
              <button key={pr.name} type="button" onClick={() => handleAdd(pr.name, pr.type)} className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300 hover:border-sky-500/40">
                + {pr.name}
              </button>
            ))}
          </div>
          <div className="mt-2.5 flex gap-1.5">
            <input type="text" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Custom stage..." className="min-w-0 flex-1 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:outline-none" />
            <button type="button" disabled={!newName.trim()} onClick={() => handleAdd(newName, newType)} className="inline-flex items-center rounded-lg bg-sky-500 px-2.5 py-1 text-xs font-medium text-slate-950 disabled:opacity-40"><Plus className="h-3.5 w-3.5" /></button>
          </div>
          <select value={newType} onChange={(e) => setNewType(e.target.value as InterviewStageType)} className="mt-1.5 w-full rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300">
            <option value="recruiter">Recruiter</option>
            <option value="hiring_manager">Hiring Manager</option>
            <option value="technical">Technical</option>
            <option value="system_design">System Design</option>
            <option value="case_study">Case Study</option>
            <option value="behavioral">Behavioral</option>
            <option value="final">Final</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div className="space-y-1.5">
          {p.stages.map((st, idx) => (
            <div key={st.id} onClick={() => setSelectedId(st.id)} className={`group flex cursor-pointer items-start justify-between gap-2 rounded-xl border p-3 ${active?.id === st.id ? 'border-sky-500/40 bg-slate-800/90' : 'border-slate-800 bg-slate-900/40'}`}>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-slate-100">{idx + 1}. {st.name}</p>
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <span className={`rounded border px-1.5 py-0.5 text-[10px] ${STATUS_BADGE[st.status]}`}>{st.status}</span>
                  {st.scheduled_at && <span className="inline-flex items-center gap-1 text-[10px] text-slate-400"><Calendar className="h-2.5 w-2.5" />{st.scheduled_at}</span>}
                </div>
              </div>
              <button type="button" onClick={(e) => { e.stopPropagation(); p.onDeleteStage(st.id) }} className="rounded p-1 text-slate-500 opacity-0 hover:text-rose-400 group-hover:opacity-100"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </div>
      </div>
      <div>
        {active ? (
          <StageEditorPanel stage={active} isStreaming={p.isStreaming && p.streamingKey === `stage:${active.id}`} streamingContent={p.streamingContent} streamingStatus={p.streamingStatus} apiKeyConfigured={p.apiKeyConfigured} onUpdate={(patch) => p.onUpdateStage(active.id, patch)} onGeneratePrep={(extra) => p.onGenerateStagePrep(active.id, extra)} onStopStreaming={p.onStopStreaming} onStartMock={() => p.onStartMockInCoach(active)} />
        ) : (
          <div className="flex h-64 items-center justify-center rounded-2xl border border-dashed border-slate-800 text-xs text-slate-500">Select or add a stage.</div>
        )}
      </div>
    </div>
  )
}
