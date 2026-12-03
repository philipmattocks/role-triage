import type {
  FetchEngineType,
  ModelConfigSettings,
  OpenRouterModel,
  ReasoningEffortType,
  SearchEngineType,
} from '../types'

interface ModelTabProps {
  cfg: ModelConfigSettings
  models: OpenRouterModel[]
  apiKeyConfigured: boolean
  onChange: (next: ModelConfigSettings) => void
}

const cls =
  'w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500/60 focus:outline-none'

export function ModelTab({ cfg, models, apiKeyConfigured, onChange }: ModelTabProps) {
  const set = <K extends keyof ModelConfigSettings>(k: K, v: ModelConfigSettings[K]) =>
    onChange({ ...cfg, [k]: v })

  return (
    <div className="space-y-4">
      <div
        className={`rounded-xl border px-4 py-3 text-xs ${
          apiKeyConfigured
            ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
            : 'border-amber-500/30 bg-amber-500/10 text-amber-200'
        }`}
      >
        {apiKeyConfigured
          ? 'OPENROUTER_API_KEY is loaded from your local .env file.'
          : 'OPENROUTER_API_KEY is not configured. Copy .env.example to .env and add your OpenRouter API key.'}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            Default OpenRouter Model
          </label>
          <select value={cfg.default_model} onChange={(e) => set('default_model', e.target.value)} className={cls}>
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} ({m.id})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Reasoning Effort</label>
          <select
            value={cfg.reasoning_effort}
            onChange={(e) => set('reasoning_effort', e.target.value as ReasoningEffortType)}
            className={cls}
          >
            <option value="low">Low (fastest)</option>
            <option value="medium">Medium (recommended)</option>
            <option value="high">High (deeper analysis)</option>
            <option value="xhigh">Extra High</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Web Search Engine</label>
          <select
            value={cfg.search_engine}
            onChange={(e) => set('search_engine', e.target.value as SearchEngineType)}
            className={cls}
          >
            <option value="native">Native (Google Search grounding for Gemini)</option>
            <option value="auto">Auto (Provider native, or Exa for Gemini)</option>
            <option value="exa">Exa</option>
            <option value="perplexity">Perplexity</option>
            <option value="parallel">Parallel</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Web Fetch Engine</label>
          <select
            value={cfg.fetch_engine}
            onChange={(e) => set('fetch_engine', e.target.value as FetchEngineType)}
            className={cls}
          >
            <option value="auto">Auto (recommended)</option>
            <option value="exa">Exa</option>
            <option value="openrouter">OpenRouter direct HTTP</option>
            <option value="parallel">Parallel</option>
            <option value="native">Native</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            Search Location Bias (City / Country)
          </label>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              value={cfg.user_location_city}
              onChange={(e) => set('user_location_city', e.target.value)}
              placeholder="London"
              className={cls}
            />
            <input
              type="text"
              value={cfg.user_location_country}
              onChange={(e) => set('user_location_country', e.target.value)}
              placeholder="GB"
              className={cls}
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            Max Output Tokens (512–65536)
          </label>
          <input
            type="number"
            min={512}
            max={65536}
            step={1024}
            value={cfg.max_output_tokens ?? 16384}
            onChange={(e) =>
              set(
                'max_output_tokens',
                Math.max(512, Math.min(65536, Number(e.target.value) || 16384)),
              )
            }
            className={cls}
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            Max Tool Steps per Turn (1–30)
          </label>
          <input
            type="number"
            min={1}
            max={30}
            value={cfg.max_tool_calls}
            onChange={(e) =>
              set('max_tool_calls', Math.max(1, Math.min(30, Number(e.target.value) || 12)))
            }
            className={cls}
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-5 pt-1 text-xs text-slate-300">
        <label className="flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={cfg.enable_web_search}
            onChange={(e) => set('enable_web_search', e.target.checked)}
            className="accent-sky-500"
          />
          Enable Web Search by default
        </label>
        <label className="flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={cfg.enable_web_fetch}
            onChange={(e) => set('enable_web_fetch', e.target.checked)}
            className="accent-sky-500"
          />
          Enable Web Fetch by default
        </label>
      </div>
    </div>
  )
}
