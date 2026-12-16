import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Building2,
  Calendar,
  Compass,
  Loader2,
  RefreshCw,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import { api, runDiscoveryScanStream } from '../api'
import type {
  AppSettings,
  DiscoveredJob,
  DiscoveredJobStatus,
  DiscoverSummary,
  DiscoveryConfig,
  OpenRouterModel,
  WatchlistCompany,
} from '../types'
import { formatDiscoveredDateLabel, groupDiscoveredJobsByDate } from '../utils/discoverDates'
import { DiscoverJobDetail } from './DiscoverJobDetail'
import { DiscoverySettingsPanel } from './DiscoverySettingsPanel'

interface DiscoverViewProps {
  settings: AppSettings
  models: OpenRouterModel[]
  apiKeyConfigured: boolean
  onSaveDiscoveryConfig: (next: DiscoveryConfig) => Promise<void>
  onDeepTriageJob: (job: DiscoveredJob) => void
  onPursueJob: (job: DiscoveredJob) => void
  onOpenSession: (sessionId: string) => void
  onSummaryChange: (summary: DiscoverSummary) => void
}

function scoreTone(score: number | null): string {
  if (score === null) return 'bg-slate-800 text-slate-400 border-slate-700'
  if (score >= 7.5) return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
  if (score >= 5.5) return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
}

function formatRunCost(cost: number): string {
  if (cost <= 0) return '$0.00'
  return cost < 0.01 ? `$${cost.toFixed(4)}` : `$${cost.toFixed(3)}`
}

function DiscoverJobCard({
  job,
  active,
  dateBadge,
  onSelect,
}: {
  job: DiscoveredJob
  active: boolean
  dateBadge?: string
  onSelect: () => void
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
        className={`cursor-pointer rounded-xl border p-3 transition ${
          active
            ? 'border-sky-500/40 bg-slate-800/90'
            : 'border-slate-800/70 bg-slate-900/40 hover:border-slate-700'
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 truncate text-xs font-semibold text-slate-100">
              <Building2 className="h-3.5 w-3.5 shrink-0 text-sky-400" />
              <span className="truncate">{job.company}</span>
            </p>
            <p className="mt-0.5 line-clamp-1 text-xs text-slate-300">{job.title}</p>
          </div>
          <span
            className={`shrink-0 rounded border px-1.5 py-0.5 text-[11px] font-semibold ${scoreTone(
              job.quick_score,
            )}`}
          >
            {job.quick_score !== null ? `${job.quick_score}/10` : '—'}
          </span>
        </div>

        {job.one_line_summary && (
          <p className="mt-1.5 line-clamp-2 text-[11px] text-slate-400">
            {job.one_line_summary}
          </p>
        )}

        <div className="mt-2 flex flex-wrap items-center gap-1 text-[10px] text-slate-500">
          <span className="rounded bg-slate-950 px-1.5 py-0.5 uppercase">
            {job.source_type}
          </span>
          {job.location && (
            <span className="truncate rounded bg-slate-950 px-1.5 py-0.5">
              {job.location}
            </span>
          )}
          {job.salary && (
            <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-emerald-300">
              {job.salary}
            </span>
          )}
          {dateBadge && <span className="ml-auto text-[10px] text-slate-500">{dateBadge}</span>}
        </div>
      </div>
    </li>
  )
}

export function DiscoverView({
  settings,
  models,
  apiKeyConfigured,
  onSaveDiscoveryConfig,
  onDeepTriageJob,
  onPursueJob,
  onOpenSession,
  onSummaryChange,
}: DiscoverViewProps) {
  const [jobs, setJobs] = useState<DiscoveredJob[]>([])
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [summary, setSummary] = useState<DiscoverSummary | null>(null)
  const [watchlist, setWatchlist] = useState<WatchlistCompany[]>([])

  const [statusFilter, setStatusFilter] = useState<string>('new')
  const [minScore, setMinScore] = useState<string>('')
  const [sortMode, setSortMode] = useState<'date' | 'score'>('date')
  const [searchText, setSearchText] = useState('')
  const [titleFilter, setTitleFilter] = useState('')
  const [showConfig, setShowConfig] = useState(false)

  const [isScanning, setIsScanning] = useState(false)
  const [scanStatus, setScanStatus] = useState<string | null>(null)
  const [scanError, setScanError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    const [jobList, sum, wl] = await Promise.all([
      api.listDiscoveredJobs({
        status: statusFilter || undefined,
        min_score: minScore ? Number(minScore) : undefined,
        q: searchText || undefined,
        title: titleFilter || undefined,
      }),
      api.discoverSummary(),
      api.listWatchlist(),
    ])
    setJobs(jobList)
    setSummary(sum)
    onSummaryChange(sum)
    setWatchlist(wl)
  }, [statusFilter, minScore, searchText, titleFilter, onSummaryChange])

  useEffect(() => {
    refresh()
  }, [refresh])

  const dateGroups = useMemo(() => groupDiscoveredJobsByDate(jobs), [jobs])
  const orderedJobs = useMemo(
    () => (sortMode === 'date' ? dateGroups.flatMap((g) => g.jobs) : jobs),
    [sortMode, dateGroups, jobs],
  )

  useEffect(() => {
    setSelectedJobId((prev) =>
      prev && orderedJobs.some((j) => j.id === prev) ? prev : (orderedJobs[0]?.id ?? null),
    )
  }, [orderedJobs])

  const selectedJob = orderedJobs.find((j) => j.id === selectedJobId) ?? null

  const handleScanNow = async () => {
    if (isScanning) return
    setIsScanning(true)
    setScanStatus('Starting discovery scan...')
    setScanError(null)
    try {
      await runDiscoveryScanStream({
        onStatus: (s) => setScanStatus(s),
        onJobAdded: () => {
          refresh()
        },
        onRunCompleted: () => {
          setScanStatus(null)
          refresh()
        },
        onRunFailed: (msg) => {
          setScanError(msg)
          setScanStatus(null)
          refresh()
        },
      })
    } finally {
      setIsScanning(false)
    }
  }

  const handleSetJobStatus = async (job: DiscoveredJob, status: DiscoveredJobStatus) => {
    await api.updateDiscoveredJob(job.id, { status })
    await refresh()
  }

  const handlePinJobBoard = async (job: DiscoveredJob) => {
    if (!job.board_slug || job.source_type === 'web') return
    await api.addWatchlistCompany({ url: job.url, name: job.company })
    await refresh()
  }

  const toggleStartupAutoScan = async () => {
    await onSaveDiscoveryConfig({
      ...settings.discovery,
      enabled_on_startup: !settings.discovery.enabled_on_startup,
    })
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/60 px-6 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <Compass className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Discover Roles</h2>
            <p className="text-[11px] text-slate-400">
              {summary?.last_run
                ? `Last scan: ${new Date(summary.last_run.started_at).toLocaleString()} · ${summary.last_run.new_jobs_added} new · ${formatRunCost(summary.last_run.total_cost)}`
                : `${settings.discovery.queries.length} search queries configured`}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={toggleStartupAutoScan}
            title="Automatically run a daily catch-up scan on app startup"
            className={`rounded-lg border px-2.5 py-1.5 text-xs transition ${
              settings.discovery.enabled_on_startup
                ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-800 bg-slate-950 text-slate-400'
            }`}
          >
            Auto-scan: {settings.discovery.enabled_on_startup ? 'ON' : 'OFF'}
          </button>

          <button
            type="button"
            onClick={() => setShowConfig((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-200 hover:border-slate-700"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            Queries & Filters
          </button>

          <button
            type="button"
            disabled={isScanning || !apiKeyConfigured}
            onClick={handleScanNow}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
          >
            {isScanning ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            {isScanning ? 'Scanning...' : 'Scan Now'}
          </button>
        </div>
      </header>

      {(scanStatus || scanError) && (
        <div
          className={`border-b px-6 py-2 text-xs ${
            scanError
              ? 'border-rose-500/30 bg-rose-500/10 text-rose-200'
              : 'border-sky-500/20 bg-sky-500/10 text-sky-200'
          }`}
        >
          <span className="inline-flex items-center gap-2">
            {isScanning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {scanError || scanStatus}
          </span>
        </div>
      )}
      {showConfig && (
        <DiscoverySettingsPanel
          config={settings.discovery}
          models={models}
          watchlist={watchlist}
          onSaveConfig={onSaveDiscoveryConfig}
          onAddWatchlist={async (url, name) => {
            await api.addWatchlistCompany({ url, name })
            await refresh()
          }}
          onRemoveWatchlist={async (id) => {
            await api.deleteWatchlistCompany(id)
            await refresh()
          }}
          onClose={() => setShowConfig(false)}
        />
      )}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div className="flex w-96 shrink-0 flex-col border-r border-slate-800 bg-slate-950/40">
          <div className="space-y-2 border-b border-slate-800 p-3">
            <input
              type="text"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Filter discovered jobs..."
              className="w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
            />
            <div className="relative">
              <input
                type="text"
                value={titleFilter}
                onChange={(e) => setTitleFilter(e.target.value)}
                placeholder="Filter by role title..."
                aria-label="Filter by role title"
                className="w-full rounded-lg border border-slate-800 bg-slate-950 py-1.5 pr-7 pl-2.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
              />
              {titleFilter && (
                <button
                  type="button"
                  onClick={() => setTitleFilter('')}
                  aria-label="Clear role title filter"
                  className="absolute top-2 right-2 text-slate-500 hover:text-slate-300"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300"
              >
                <option value="new">New</option>
                <option value="saved">Saved</option>
                <option value="triaged">Triaged</option>
                <option value="dismissed">Dismissed</option>
                <option value="all">All</option>
              </select>
              <select
                value={minScore}
                onChange={(e) => setMinScore(e.target.value)}
                aria-label="Filter by minimum score"
                className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300"
              >
                <option value="">Any score</option>
                <option value="8">Score ≥ 8</option>
                <option value="7">Score ≥ 7</option>
                <option value="6">Score ≥ 6</option>
              </select>
              <select
                value={sortMode}
                onChange={(e) => setSortMode(e.target.value as 'date' | 'score')}
                aria-label="Group or sort discovered roles"
                className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-300"
              >
                <option value="date">By date</option>
                <option value="score">By score</option>
              </select>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2">
            {orderedJobs.length === 0 ? (
              <div className="px-4 py-10 text-center text-xs text-slate-500">
                No jobs in this view yet.
                <br />
                Click <strong className="text-slate-300">Scan Now</strong> to search live ATS
                boards & career pages.
              </div>
            ) : sortMode === 'date' ? (
              <div className="space-y-3">
                {dateGroups.map((group) => {
                  const isToday = group.label === 'Today'
                  return (
                    <section key={group.dateKey} aria-label={`Discovered ${group.label}`}>
                      <div className="sticky top-0 z-10 mb-1.5 flex items-center gap-2 bg-slate-950/95 px-1 py-1 backdrop-blur-xs">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase ${
                            isToday
                              ? 'border-sky-500/40 bg-sky-500/15 text-sky-300'
                              : 'border-slate-700/80 bg-slate-900 text-slate-300'
                          }`}
                        >
                          <Calendar className="h-2.5 w-2.5" />
                          {group.label}
                        </span>
                        {group.dateText && (group.label === 'Today' || group.label === 'Yesterday') && (
                          <span className="text-[10px] text-slate-500">{group.dateText}</span>
                        )}
                        <div className="h-px flex-1 bg-slate-800/80" />
                        <span className="text-[10px] font-medium tabular-nums text-slate-500">
                          {group.jobs.length}
                        </span>
                      </div>

                      <ul className="space-y-1.5">
                        {group.jobs.map((job) => (
                          <DiscoverJobCard
                            key={job.id}
                            job={job}
                            active={job.id === selectedJob?.id}
                            onSelect={() => setSelectedJobId(job.id)}
                          />
                        ))}
                      </ul>
                    </section>
                  )
                })}
              </div>
            ) : (
              <ul className="space-y-1.5">
                {orderedJobs.map((job) => (
                  <DiscoverJobCard
                    key={job.id}
                    job={job}
                    active={job.id === selectedJob?.id}
                    dateBadge={formatDiscoveredDateLabel(job.first_seen_at).label}
                    onSelect={() => setSelectedJobId(job.id)}
                  />
                ))}
              </ul>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {!selectedJob ? (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              Select a role on the left to inspect its job description and quick-screen notes.
            </div>
          ) : (
            <DiscoverJobDetail
              job={selectedJob}
              onDeepTriage={onDeepTriageJob}
              onPursueJob={onPursueJob}
              onOpenSession={onOpenSession}
              onSetStatus={handleSetJobStatus}
              onPinBoard={handlePinJobBoard}
            />
          )}
        </div>
      </div>
    </div>
  )
}
