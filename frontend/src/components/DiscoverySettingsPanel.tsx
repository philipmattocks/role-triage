import { useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import type { DiscoveryConfig, OpenRouterModel, WatchlistCompany } from '../types'

interface DiscoverySettingsPanelProps {
  config: DiscoveryConfig
  models: OpenRouterModel[]
  watchlist: WatchlistCompany[]
  onSaveConfig: (next: DiscoveryConfig) => Promise<void>
  onAddWatchlist: (url: string, name?: string) => Promise<void>
  onRemoveWatchlist: (id: string) => Promise<void>
  onClose: () => void
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none'

export function DiscoverySettingsPanel({
  config,
  models,
  watchlist,
  onSaveConfig,
  onAddWatchlist,
  onRemoveWatchlist,
  onClose,
}: DiscoverySettingsPanelProps) {
  const [draft, setDraft] = useState<DiscoveryConfig>(config)
  const [pinUrl, setPinUrl] = useState('')
  const [pinName, setPinName] = useState('')
  const [pinError, setPinError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const handleSave = async () => {
    setSaving(true)
    try {
      await onSaveConfig({
        ...draft,
        queries: draft.queries.map((q) => q.trim()).filter(Boolean),
        location_keywords: draft.location_keywords.map((x) => x.trim()).filter(Boolean),
        exclude_title_keywords: draft.exclude_title_keywords.map((x) => x.trim()).filter(Boolean),
      })
      onClose()
    } finally {
      setSaving(false)
    }
  }

  const handleAddPin = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!pinUrl.trim()) return
    setPinError(null)
    try {
      await onAddWatchlist(pinUrl.trim(), pinName.trim() || undefined)
      setPinUrl('')
      setPinName('')
    } catch (err) {
      setPinError(err instanceof Error ? err.message : 'Failed to add board')
    }
  }

  return (
    <div className="border-b border-slate-800 bg-slate-900/90 px-6 py-4">
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Discovery Queries & Filters</h3>
            <p className="text-xs text-slate-400">
              Searches Ashby, Greenhouse, Lever, SmartRecruiters, Workday, specialist chemistry &
              science boards, Google Careers, and company career pages, then screens new roles
              against your CV.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-800 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
            >
              {saving ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Search queries (one per line)
            </label>
            <textarea
              rows={5}
              value={draft.queries.join('\n')}
              onChange={(e) => setDraft({ ...draft, queries: e.target.value.split('\n') })}
              placeholder={'"Forward Deployed Engineer" London\n"Applied AI Engineer" London'}
              className={`${inputCls} resize-y font-mono`}
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Location keywords (comma-separated)
            </label>
            <input
              type="text"
              value={draft.location_keywords.join(', ')}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  location_keywords: e.target.value.split(',').map((x) => x.trim()),
                })
              }
              className={inputCls}
            />

            <label className="mt-3 mb-1 block text-xs font-medium text-slate-300">
              Exclude title keywords (comma-separated)
            </label>
            <input
              type="text"
              value={draft.exclude_title_keywords.join(', ')}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  exclude_title_keywords: e.target.value.split(',').map((x) => x.trim()),
                })
              }
              className={inputCls}
            />
          </div>

          <div className="space-y-2.5">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Fast screening model
              </label>
              <select
                value={draft.screening_model}
                onChange={(e) => setDraft({ ...draft, screening_model: e.target.value })}
                className={inputCls}
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Interval (hrs)
                </label>
                <input
                  type="number"
                  min={1}
                  max={168}
                  value={draft.scan_interval_hours}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      scan_interval_hours: Math.max(1, Number(e.target.value) || 24),
                    })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Badge min score
                </label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  step={0.5}
                  value={draft.min_badge_score}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      min_badge_score: Math.max(1, Math.min(10, Number(e.target.value) || 7)),
                    })
                  }
                  className={inputCls}
                />
              </div>
            </div>

            <div className="space-y-1.5 pt-1 text-xs text-slate-300">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.enabled_on_startup}
                  onChange={(e) => setDraft({ ...draft, enabled_on_startup: e.target.checked })}
                  className="accent-sky-500"
                />
                Auto-scan on startup (daily catch-up)
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.include_broad_web}
                  onChange={(e) => setDraft({ ...draft, include_broad_web: e.target.checked })}
                  className="accent-sky-500"
                />
                Also search custom company career pages
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.include_workday ?? false}
                  onChange={(e) => setDraft({ ...draft, include_workday: e.target.checked })}
                  className="accent-sky-500"
                />
                Also search Workday boards (Pharma, FMCG, Chemicals)
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.include_science_boards ?? false}
                  onChange={(e) => setDraft({ ...draft, include_science_boards: e.target.checked })}
                  className="accent-sky-500"
                />
                Also search specialist Chemistry & Science boards
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.include_google_careers ?? true}
                  onChange={(e) => setDraft({ ...draft, include_google_careers: e.target.checked })}
                  className="accent-sky-500"
                />
                Also search Google & DeepMind Careers
              </label>
            </div>
          </div>
        </div>
        <div className="border-t border-slate-800 pt-3">
          <p className="mb-2 text-xs font-medium text-slate-300">
            Optional: Pinned Company ATS Boards ({watchlist.length})
          </p>
          <form onSubmit={handleAddPin} className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={pinUrl}
              onChange={(e) => setPinUrl(e.target.value)}
              placeholder="Workday (*.myworkdayjobs.com), Greenhouse, Ashby, Lever, or SmartRecruiters URL"
              className="min-w-[280px] flex-1 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
            />
            <input
              type="text"
              value={pinName}
              onChange={(e) => setPinName(e.target.value)}
              placeholder="Display name (optional)"
              className="w-44 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20"
            >
              <Plus className="h-3.5 w-3.5" />
              Pin Board
            </button>
          </form>
          {pinError && <p className="mt-1 text-xs text-rose-400">{pinError}</p>}
          {watchlist.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {watchlist.map((w) => (
                <span
                  key={w.id}
                  className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300"
                >
                  <span className="font-medium text-slate-100">{w.name}</span>
                  <span className="text-[10px] uppercase text-slate-500">{w.ats_type}</span>
                  <button
                    type="button"
                    onClick={() => onRemoveWatchlist(w.id)}
                    className="text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
