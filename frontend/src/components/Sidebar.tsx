import { Briefcase, Building2, Compass, Plus, Rocket, Search, Settings, Trash2, X } from 'lucide-react'
import type { SessionSummary, StatusType, VerdictType } from '../types'

interface SidebarProps {
  profileLabel?: string
  mode: 'triage' | 'discover' | 'pursuits'
  discoverNewCount: number
  pursuitActiveCount: number
  onChangeMode: (mode: 'triage' | 'discover' | 'pursuits') => void
  sessions: SessionSummary[]
  activeSessionId: string | null
  searchQuery: string
  verdictFilter: string
  statusFilter: string
  apiKeyConfigured: boolean
  onSearchChange: (q: string) => void
  onVerdictFilterChange: (v: string) => void
  onStatusFilterChange: (s: string) => void
  onSelectSession: (id: string) => void
  onNewTriage: () => void
  onDeleteSession: (id: string) => void
  onOpenSettings: () => void
}

const VERDICT_STYLE: Record<VerdictType, string> = {
  Pursue: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  'Ask more': 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  Decline: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
}

const STATUS_DOT: Record<StatusType, string> = {
  New: 'bg-sky-400',
  Replied: 'bg-violet-400',
  Interviewing: 'bg-emerald-400',
  Archived: 'bg-slate-500',
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  } catch {
    return ''
  }
}

function formatCost(cost: number): string {
  if (cost <= 0) return '$0.00'
  if (cost < 0.01) return `$${cost.toFixed(4)}`
  return `$${cost.toFixed(3)}`
}

function formatTokensCompact(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`
  return `${n}`
}

export function Sidebar(p: SidebarProps) {
  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-r border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <Briefcase className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-slate-100">Role Triage</h1>
            <p className="text-[11px] text-slate-400">
              {p.profileLabel?.trim() || 'Local Job Analyst'}
            </p>
          </div>
        </div>
        <button
          onClick={p.onOpenSettings}
          title="Settings, CV & Preferences"
          className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
        >
          <Settings className="h-4 w-4" />
        </button>
      </div>

      <div className="grid grid-cols-3 gap-1 border-b border-slate-800 px-2.5 py-2">
        <button
          type="button"
          onClick={() => p.onChangeMode('triage')}
          className={`flex items-center justify-center gap-1 rounded-lg px-2 py-1.5 text-[11px] font-medium transition ${
            p.mode === 'triage'
              ? 'bg-slate-800 text-slate-100 ring-1 ring-slate-700'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          <Briefcase className="h-3.5 w-3.5" />
          Triages
        </button>
        <button
          type="button"
          onClick={() => p.onChangeMode('discover')}
          className={`flex items-center justify-center gap-1 rounded-lg px-2 py-1.5 text-[11px] font-medium transition ${
            p.mode === 'discover'
              ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/40'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          <Compass className="h-3.5 w-3.5" />
          Discover
          {p.discoverNewCount > 0 && (
            <span className="rounded-full bg-sky-500 px-1.5 py-0.2 text-[10px] font-semibold text-slate-950">
              {p.discoverNewCount}
            </span>
          )}
        </button>
        <button
          type="button"
          onClick={() => p.onChangeMode('pursuits')}
          className={`flex items-center justify-center gap-1 rounded-lg px-2 py-1.5 text-[11px] font-medium transition ${
            p.mode === 'pursuits'
              ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/40'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          <Rocket className="h-3.5 w-3.5" />
          Pursuits
          {p.pursuitActiveCount > 0 && (
            <span className="rounded-full bg-emerald-500 px-1.5 py-0.2 text-[10px] font-semibold text-slate-950">
              {p.pursuitActiveCount}
            </span>
          )}
        </button>
      </div>

      <div className="space-y-2.5 border-b border-slate-800 p-3">
        <button
          onClick={p.onNewTriage}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-3 py-2 text-sm font-medium text-slate-950 transition hover:bg-sky-400"
        >
          <Plus className="h-4 w-4" />
          New Triage
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={p.searchQuery}
            onChange={(e) => p.onSearchChange(e.target.value)}
            placeholder="Search roles, companies..."
            className="w-full rounded-lg border border-slate-800 bg-slate-950/70 py-1.5 pr-7 pl-8 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
          />
          {p.searchQuery && (
            <button
              onClick={() => p.onSearchChange('')}
              className="absolute top-2 right-2 text-slate-500 hover:text-slate-300"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 gap-1.5">
          <select
            value={p.verdictFilter}
            onChange={(e) => p.onVerdictFilterChange(e.target.value)}
            className="rounded-md border border-slate-800 bg-slate-950/70 px-2 py-1 text-[11px] text-slate-300 focus:border-sky-500/60 focus:outline-none"
          >
            <option value="">All verdicts</option>
            <option value="Pursue">Pursue</option>
            <option value="Ask more">Ask more</option>
            <option value="Decline">Decline</option>
          </select>
          <select
            value={p.statusFilter}
            onChange={(e) => p.onStatusFilterChange(e.target.value)}
            className="rounded-md border border-slate-800 bg-slate-950/70 px-2 py-1 text-[11px] text-slate-300 focus:border-sky-500/60 focus:outline-none"
          >
            <option value="">All statuses</option>
            <option value="New">New</option>
            <option value="Replied">Replied</option>
            <option value="Interviewing">Interviewing</option>
            <option value="Archived">Archived</option>
          </select>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {p.sessions.length === 0 ? (
          <div className="px-3 py-8 text-center text-xs text-slate-500">
            No triage sessions yet.
            <br />
            Paste a recruiter message to start.
          </div>
        ) : (
          <ul className="space-y-1">
            {p.sessions.map((s) => (
              <SidebarItem
                key={s.id}
                session={s}
                active={s.id === p.activeSessionId}
                onSelect={() => p.onSelectSession(s.id)}
                onDelete={() => p.onDeleteSession(s.id)}
              />
            ))}
          </ul>
        )}
      </div>

      <div className="border-t border-slate-800 px-3 py-2.5 text-[11px]">
        <div className="flex items-center justify-between text-slate-400">
          <span className="flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${p.apiKeyConfigured ? 'bg-emerald-400' : 'bg-amber-400'}`} />
            {p.apiKeyConfigured ? 'OpenRouter key ready' : 'API key missing (.env)'}
          </span>
          <span className="text-slate-500">
            {p.sessions.length} saved
            {p.sessions.reduce((sum, s) => sum + (s.total_cost || 0), 0) > 0 &&
              ` · ${formatCost(p.sessions.reduce((sum, s) => sum + (s.total_cost || 0), 0))}`}
          </span>
        </div>
      </div>
    </aside>
  )
}


function SidebarItem({
  session: s,
  active,
  onSelect,
  onDelete,
}: {
  session: SessionSummary
  active: boolean
  onSelect: () => void
  onDelete: () => void
}) {
  return (
    <li>
      <div
        role="button"
        tabIndex={0}
        onClick={onSelect}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') onSelect()
        }}
        className={`group relative cursor-pointer rounded-lg border px-3 py-2.5 transition ${
          active
            ? 'border-sky-500/40 bg-slate-800/90'
            : 'border-transparent hover:border-slate-800 hover:bg-slate-800/40'
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            {s.company ? (
              <>
                <p className="flex items-center gap-1.5 truncate text-xs font-semibold text-slate-100">
                  <Building2 className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                  <span className="truncate">{s.company}</span>
                </p>
                <p className="mt-0.5 truncate text-[11px] text-slate-400">
                  {s.role_title || s.title}
                </p>
              </>
            ) : (
              <>
                <p className="line-clamp-2 text-xs font-medium text-slate-100">{s.title}</p>
                <p className="mt-0.5 text-[10px] italic text-slate-500">Company unnamed</p>
              </>
            )}
          </div>
          <button
            onClick={(e) => {
              e.stopPropagation()
              onDelete()
            }}
            title="Delete session"
            className="shrink-0 rounded p-1 text-slate-500 opacity-0 transition hover:bg-slate-700 hover:text-rose-400 group-hover:opacity-100"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          {s.verdict && (
            <span
              className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${VERDICT_STYLE[s.verdict]}`}
            >
              {s.verdict}
            </span>
          )}
          {s.fit_score !== null && s.fit_score !== undefined && (
            <span className="inline-flex items-center rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
              {s.fit_score}/10
            </span>
          )}
          {(s.total_cost > 0 || s.total_input_tokens + s.total_output_tokens > 0) && (
            <span
              title={`${s.total_input_tokens.toLocaleString()} in / ${s.total_output_tokens.toLocaleString()} out tokens${
                s.total_reasoning_tokens > 0
                  ? ` (${s.total_reasoning_tokens.toLocaleString()} reasoning)`
                  : ''
              }`}
              className="inline-flex items-center rounded bg-slate-950/80 px-1.5 py-0.5 font-mono text-[10px] text-slate-400"
            >
              {s.total_cost > 0
                ? formatCost(s.total_cost)
                : `${formatTokensCompact(s.total_input_tokens + s.total_output_tokens)} tok`}
            </span>
          )}
          <span className="ml-auto inline-flex items-center gap-1 text-[10px] text-slate-500">
            <span className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT[s.status]}`} />
            {formatDate(s.updated_at)}
          </span>
        </div>
      </div>
    </li>
  )
}
