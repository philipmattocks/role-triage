import { Bookmark, Building2, Calendar, ExternalLink, MapPin, Pin, Rocket, Sparkles, Trash2 } from 'lucide-react'
import type { DiscoveredJob, DiscoveredJobStatus } from '../types'
import { formatDiscoveredDateLabel } from '../utils/discoverDates'

function scoreTone(score: number | null): string {
  if (score === null) return 'bg-slate-800 text-slate-400 border-slate-700'
  if (score >= 7.5) return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
  if (score >= 5.5) return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
}

function formatCost(cost: number): string {
  if (cost <= 0) return '$0.00'
  return cost < 0.01 ? `$${cost.toFixed(4)}` : `$${cost.toFixed(3)}`
}

export function DiscoverJobDetail({
  job,
  onDeepTriage,
  onPursueJob,
  onOpenSession,
  onSetStatus,
  onPinBoard,
}: {
  job: DiscoveredJob
  onDeepTriage: (job: DiscoveredJob) => void
  onPursueJob: (job: DiscoveredJob) => void
  onOpenSession: (sessionId: string) => void
  onSetStatus: (job: DiscoveredJob, status: DiscoveredJobStatus) => void
  onPinBoard: (job: DiscoveredJob) => void
}) {
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-sky-400">
            <Building2 className="h-4 w-4" />
            <span>{job.company}</span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
              {job.source_type}
            </span>
          </div>
          <h3 className="mt-1 text-xl font-semibold text-slate-50">{job.title}</h3>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            {job.location && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {job.location}
              </span>
            )}
            {job.remote_policy && (
              <span className="rounded-md border border-slate-800 bg-slate-900 px-2 py-0.5 text-slate-300">
                {job.remote_policy}
              </span>
            )}
            {job.salary && (
              <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                {job.salary}
              </span>
            )}
            <span
              title={`First seen: ${new Date(job.first_seen_at).toLocaleString()}`}
              className="inline-flex items-center gap-1 text-slate-500"
            >
              <Calendar className="h-3.5 w-3.5" />
              Discovered {formatDiscoveredDateLabel(job.first_seen_at).label}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {job.triage_session_id ? (
            <button
              type="button"
              onClick={() => onOpenSession(job.triage_session_id!)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Open Triage
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onDeepTriage(job)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Deep Triage
            </button>
          )}
          <button
            type="button"
            onClick={() => onPursueJob(job)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-2 text-xs font-medium text-emerald-300 hover:bg-emerald-500/25"
          >
            <Rocket className="h-3.5 w-3.5" />
            Pursue
          </button>
          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200 hover:border-slate-700"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Posting
          </a>
          {job.source_type !== 'web' && job.board_slug && (
            <button
              type="button"
              onClick={() => onPinBoard(job)}
              title="Pin this company's ATS board for future scans"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-2 text-xs text-slate-300 hover:border-slate-700"
            >
              <Pin className="h-3.5 w-3.5" />
              Pin
            </button>
          )}
          {job.status !== 'saved' && (
            <button
              type="button"
              onClick={() => onSetStatus(job, 'saved')}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-2 text-xs text-slate-300 hover:border-slate-700"
            >
              <Bookmark className="h-3.5 w-3.5" />
              Save
            </button>
          )}
          {job.status !== 'dismissed' && (
            <button
              type="button"
              onClick={() => onSetStatus(job, 'dismissed')}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-2 text-xs text-slate-400 hover:border-rose-500/40 hover:text-rose-300"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Dismiss
            </button>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className={`rounded border px-2 py-0.5 text-xs font-semibold ${scoreTone(job.quick_score)}`}>
              Quick Screen: {job.quick_score !== null ? `${job.quick_score}/10` : 'N/A'}
            </span>
            {job.matched_query && (
              <span className="text-[11px] text-slate-500">Matched: {job.matched_query}</span>
            )}
          </div>
          {(job.screening_cost > 0 || job.screening_tokens > 0) && (
            <span className="font-mono text-[11px] text-slate-500">
              {job.screening_tokens.toLocaleString()} tok · {formatCost(job.screening_cost)}
            </span>
          )}
        </div>
        {job.one_line_summary && <p className="mt-2.5 text-sm text-slate-200">{job.one_line_summary}</p>}
        {job.flags.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {job.flags.map((flag) => (
              <span key={flag} className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[11px] text-slate-300">
                {flag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5">
        <h4 className="mb-3 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Job Description
        </h4>
        <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
          {job.description || 'No description text extracted.'}
        </div>
      </div>
    </div>
  )
}
