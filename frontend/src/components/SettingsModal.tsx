import { useState } from 'react'
import { Eye, RotateCcw, Save, X } from 'lucide-react'
import { api } from '../api'
import type { AppSettings, ContextDoc, OpenRouterModel } from '../types'
import { ContextDocsTab } from './ContextDocsTab'
import { ModelTab } from './ModelTab'
import { PreferencesTab } from './PreferencesTab'

interface SettingsModalProps {
  settings: AppSettings
  contextDocs: ContextDoc[]
  models: OpenRouterModel[]
  apiKeyConfigured: boolean
  onClose: () => void
  onSavedSettings: (settings: AppSettings) => void
  onRefreshDocs: () => Promise<void>
}

type TabKey = 'preferences' | 'cv' | 'notes' | 'instructions' | 'model'

export function SettingsModal({
  settings,
  contextDocs,
  models,
  apiKeyConfigured,
  onClose,
  onSavedSettings,
  onRefreshDocs,
}: SettingsModalProps) {
  const [tab, setTab] = useState<TabKey>('preferences')
  const [draft, setDraft] = useState<AppSettings>(settings)
  const [saving, setSaving] = useState(false)
  const [statusMsg, setStatusMsg] = useState<string | null>(null)
  const [preview, setPreview] = useState<{
    compiled_prompt: string
    approx_tokens: number
  } | null>(null)

  const handleSave = async () => {
    setSaving(true)
    setStatusMsg(null)
    try {
      const saved = await api.saveSettings(draft)
      onSavedSettings(saved)
      setStatusMsg('Settings saved')
      setTimeout(() => setStatusMsg(null), 2000)
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    const reset = await api.resetInstructions()
    setDraft(reset)
    onSavedSettings(reset)
    setStatusMsg('Reloaded prompt & CV from INSTRUCTIONS.md')
  }

  const handlePreview = async () => {
    if (preview) {
      setPreview(null)
      return
    }
    await api.saveSettings(draft)
    onSavedSettings(draft)
    const res = await api.previewPrompt()
    setPreview({ compiled_prompt: res.compiled_prompt, approx_tokens: res.approx_tokens })
  }

  const tabs: { key: TabKey; label: string }[] = [
    { key: 'preferences', label: 'Preferences' },
    { key: 'cv', label: 'CV' },
    { key: 'notes', label: `Project Notes (${contextDocs.length})` },
    { key: 'instructions', label: 'Prompt Rubric' },
    { key: 'model', label: 'Model & Search' },
  ]

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Settings & Context</h2>
            <p className="text-xs text-slate-400">
              Configure your job-search criteria, CV, supplemental project notes, and OpenRouter
              defaults.
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex gap-1 overflow-x-auto border-b border-slate-800 bg-slate-950/40 px-6 pt-2">
          {tabs.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`border-b-2 px-3 py-2 text-xs font-medium whitespace-nowrap transition ${
                tab === t.key
                  ? 'border-sky-400 text-sky-300'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {tab === 'preferences' && (
            <div className="space-y-5">
              <div className="grid gap-4 rounded-xl border border-slate-800/80 bg-slate-950/40 p-3.5 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Workspace label (sidebar subtitle)
                  </label>
                  <input
                    type="text"
                    value={draft.profile_label || ''}
                    onChange={(e) => setDraft({ ...draft, profile_label: e.target.value })}
                    placeholder="e.g. R&D, Polymers & Formulation"
                    className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Candidate domain (for coach, cover letters & study guides)
                  </label>
                  <input
                    type="text"
                    value={draft.candidate_domain || ''}
                    onChange={(e) => setDraft({ ...draft, candidate_domain: e.target.value })}
                    placeholder="e.g. Chemical Engineer & R&D Formulation Scientist"
                    className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500/60 focus:outline-none"
                  />
                </div>
              </div>
              <PreferencesTab
                prefs={draft.preferences}
                onChange={(preferences) => setDraft({ ...draft, preferences })}
              />
            </div>
          )}
          {tab === 'cv' && (
            <div className="space-y-2">
              <p className="text-xs text-slate-400">
                Markdown CV seeded from <code>INSTRUCTIONS.md</code>. Edits are saved to your local
                SQLite database.
              </p>
              <textarea
                rows={18}
                value={draft.cv_markdown}
                onChange={(e) => setDraft({ ...draft, cv_markdown: e.target.value })}
                className="w-full resize-y rounded-xl border border-slate-800 bg-slate-950 p-3.5 font-mono text-xs text-slate-100 focus:border-sky-500/60 focus:outline-none"
              />
            </div>
          )}

          {tab === 'notes' && (
            <ContextDocsTab
              docs={contextDocs}
              onCreate={async (payload) => {
                await api.createContextDoc(payload)
                await onRefreshDocs()
              }}
              onUpdate={async (id, payload) => {
                await api.updateContextDoc(id, payload)
                await onRefreshDocs()
              }}
              onDelete={async (id) => {
                await api.deleteContextDoc(id)
                await onRefreshDocs()
              }}
            />
          )}

          {tab === 'instructions' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-slate-400">
                  Core triage rubric. Your CV, active Project Notes, and structured Preferences are
                  appended automatically.
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handlePreview}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    {preview ? 'Hide Compiled Prompt' : 'Preview Compiled Prompt'}
                  </button>
                  <button
                    type="button"
                    onClick={handleReset}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Reset from INSTRUCTIONS.md
                  </button>
                </div>
              </div>

              <textarea
                rows={13}
                value={draft.base_instructions}
                onChange={(e) => setDraft({ ...draft, base_instructions: e.target.value })}
                className="w-full resize-y rounded-xl border border-slate-800 bg-slate-950 p-3.5 font-mono text-xs text-slate-100 focus:border-sky-500/60 focus:outline-none"
              />

              {preview && (
                <div className="rounded-xl border border-sky-500/30 bg-slate-950 p-3.5">
                  <div className="mb-2 flex items-center justify-between text-[11px] text-sky-300">
                    <span>Compiled system prompt sent to OpenRouter</span>
                    <span>~{preview.approx_tokens.toLocaleString()} tokens</span>
                  </div>
                  <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap font-mono text-[11px] text-slate-300">
                    {preview.compiled_prompt}
                  </pre>
                </div>
              )}
            </div>
          )}

          {tab === 'model' && (
            <ModelTab
              cfg={draft.model_config_settings}
              models={models}
              apiKeyConfigured={apiKeyConfigured}
              onChange={(model_config_settings) => setDraft({ ...draft, model_config_settings })}
            />
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-800 bg-slate-950/60 px-6 py-3">
          <span className="text-xs text-emerald-400">{statusMsg ?? ''}</span>
          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="rounded-lg border border-slate-800 px-3.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Close
            </button>
            {tab !== 'notes' && (
              <button
                onClick={handleSave}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-40"
              >
                <Save className="h-3.5 w-3.5" />
                {saving ? 'Saving...' : 'Save Settings'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
