import type { PreferencesConfig, WorkModeType } from '../types'

interface PreferencesTabProps {
  prefs: PreferencesConfig
  onChange: (next: PreferencesConfig) => void
}

const inputCls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500/60 focus:outline-none'

export function PreferencesTab({ prefs, onChange }: PreferencesTabProps) {
  const update = <K extends keyof PreferencesConfig>(key: K, val: PreferencesConfig[K]) => {
    onChange({ ...prefs, [key]: val })
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Currency">
          <input
            type="text"
            value={prefs.currency}
            onChange={(e) => update('currency', e.target.value)}
            className={inputCls}
          />
        </Field>
        <Field label="Current salary">
          <input
            type="text"
            value={prefs.current_salary}
            onChange={(e) => update('current_salary', e.target.value)}
            placeholder="e.g. £90,000"
            className={inputCls}
          />
        </Field>
        <Field label="Target salary (minimum)">
          <input
            type="text"
            value={prefs.target_salary_min}
            onChange={(e) => update('target_salary_min', e.target.value)}
            placeholder="e.g. £115,000"
            className={inputCls}
          />
        </Field>
        <Field label="Target salary (ideal)">
          <input
            type="text"
            value={prefs.target_salary_ideal}
            onChange={(e) => update('target_salary_ideal', e.target.value)}
            placeholder="e.g. £135,000+"
            className={inputCls}
          />
        </Field>
      </div>

      <Field label="Compensation notes (equity, bonus, positioning)">
        <textarea
          rows={2}
          value={prefs.salary_notes}
          onChange={(e) => update('salary_notes', e.target.value)}
          className={`${inputCls} resize-none`}
        />
      </Field>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Remote / Hybrid preference">
          <select
            value={prefs.work_mode}
            onChange={(e) => update('work_mode', e.target.value as WorkModeType)}
            className={inputCls}
          >
            <option value="remote_only">Remote only</option>
            <option value="hybrid_or_remote">Hybrid or remote</option>
            <option value="avoid_onsite_only">Avoid on-site only</option>
            <option value="flexible">Flexible (any arrangement)</option>
          </select>
        </Field>

        <Field label="Max office days / week (for hybrid)">
          <input
            type="number"
            min={0}
            max={5}
            value={prefs.max_office_days ?? ''}
            onChange={(e) =>
              update('max_office_days', e.target.value === '' ? null : Number(e.target.value))
            }
            placeholder="e.g. 2"
            className={inputCls}
          />
        </Field>

        <Field label="Preferred location(s)">
          <input
            type="text"
            value={prefs.preferred_locations}
            onChange={(e) => update('preferred_locations', e.target.value)}
            placeholder="e.g. London, UK"
            className={inputCls}
          />
        </Field>

        <Field label="Commute notes">
          <input
            type="text"
            value={prefs.commute_notes}
            onChange={(e) => update('commute_notes', e.target.value)}
            placeholder="e.g. Central London / Zone 1-2 preferred"
            className={inputCls}
          />
        </Field>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Dealbreakers (one per line)">
          <textarea
            rows={4}
            value={prefs.dealbreakers.join('\n')}
            onChange={(e) => update('dealbreakers', e.target.value.split('\n'))}
            placeholder={'On-site only\nCrypto/gambling\nHeavy travel'}
            className={`${inputCls} resize-y text-xs`}
          />
        </Field>

        <Field label="Nice-to-haves / Strong positives (one per line)">
          <textarea
            rows={4}
            value={prefs.nice_to_haves.join('\n')}
            onChange={(e) => update('nice_to_haves', e.target.value.split('\n'))}
            placeholder={'Production LLM / agentic systems\nForward deployed / customer-facing'}
            className={`${inputCls} resize-y text-xs`}
          />
        </Field>
      </div>

      <Field label="Additional preference notes">
        <textarea
          rows={2}
          value={prefs.extra_notes}
          onChange={(e) => update('extra_notes', e.target.value)}
          placeholder="Anything else the analyst should weigh when giving a verdict..."
          className={`${inputCls} resize-none`}
        />
      </Field>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="mb-1 block text-xs font-medium text-slate-300">{label}</label>
      {children}
    </div>
  )
}
