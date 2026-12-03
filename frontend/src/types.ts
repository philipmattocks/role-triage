export type VerdictType = 'Pursue' | 'Ask more' | 'Decline'
export type StatusType = 'New' | 'Replied' | 'Interviewing' | 'Archived'
export type WorkModeType =
  | 'remote_only'
  | 'hybrid_or_remote'
  | 'avoid_onsite_only'
  | 'flexible'
export type SearchEngineType =
  | 'native'
  | 'auto'
  | 'exa'
  | 'perplexity'
  | 'parallel'
  | 'firecrawl'
export type FetchEngineType =
  | 'auto'
  | 'native'
  | 'exa'
  | 'openrouter'
  | 'firecrawl'
  | 'parallel'
export type ReasoningEffortType = 'low' | 'medium' | 'high' | 'xhigh'

export interface PreferencesConfig {
  currency: string
  current_salary: string
  target_salary_min: string
  target_salary_ideal: string
  salary_notes: string
  work_mode: WorkModeType
  max_office_days: number | null
  preferred_locations: string
  commute_notes: string
  dealbreakers: string[]
  nice_to_haves: string[]
  extra_notes: string
}

export interface ModelConfigSettings {
  default_model: string
  enable_web_search: boolean
  enable_web_fetch: boolean
  search_engine: SearchEngineType
  fetch_engine: FetchEngineType
  reasoning_effort: ReasoningEffortType
  max_output_tokens: number
  max_tool_calls: number
  user_location_city: string
  user_location_country: string
}

export type DiscoveredJobStatus = 'new' | 'saved' | 'triaged' | 'dismissed'
export type AtsProviderType = 'ashby' | 'greenhouse' | 'lever' | 'web'

export interface DiscoveryConfig {
  enabled_on_startup: boolean
  scan_interval_hours: number
  queries: string[]
  include_broad_web: boolean
  location_keywords: string[]
  exclude_title_keywords: string[]
  screening_model: string
  max_results_per_query: number
  min_badge_score: number
}

export interface AppSettings {
  base_instructions: string
  cv_markdown: string
  preferences: PreferencesConfig
  model_config_settings: ModelConfigSettings
  discovery: DiscoveryConfig
}

export interface ContextDoc {
  id: string
  title: string
  description: string
  content: string
  enabled_by_default: boolean
  source_path: string | null
  created_at: string
  updated_at: string
}

export interface Citation {
  title: string
  url: string
}

export interface MessageRecord {
  id: string
  session_id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  model: string | null
  usage: Record<string, unknown> | null
  created_at: string
}

export interface SessionSummary {
  id: string
  title: string
  company: string | null
  role_title: string | null
  verdict: VerdictType | null
  fit_score: number | null
  status: StatusType
  model: string
  enable_web_search: boolean
  enable_web_fetch: boolean
  active_doc_ids: string[]
  message_count: number
  total_input_tokens: number
  total_output_tokens: number
  total_reasoning_tokens: number
  total_cost: number
  created_at: string
  updated_at: string
}

export interface SessionDetail extends SessionSummary {
  messages: MessageRecord[]
}

export interface OpenRouterModel {
  id: string
  name: string
  context_length?: number | null
}

export interface DiscoveredJob {
  id: string
  dedupe_key: string
  source_type: AtsProviderType
  board_slug: string | null
  external_id: string | null
  company: string
  title: string
  location: string
  remote_policy: string
  salary: string
  url: string
  description: string
  quick_score: number | null
  one_line_summary: string
  flags: string[]
  matched_query: string
  status: DiscoveredJobStatus
  triage_session_id: string | null
  screening_cost: number
  screening_tokens: number
  first_seen_at: string
  last_seen_at: string
}

export interface DiscoveryRun {
  id: string
  trigger: 'manual' | 'startup'
  status: 'running' | 'completed' | 'failed'
  queries_run: number
  candidates_found: number
  new_jobs_added: number
  jobs_screened: number
  total_cost: number
  total_tokens: number
  error_message: string | null
  started_at: string
  finished_at: string | null
}

export interface DiscoverSummary {
  new_high_fit_count: number
  new_total_count: number
  scanning: boolean
  last_run: DiscoveryRun | null
  recent_runs: DiscoveryRun[]
}

export interface WatchlistCompany {
  id: string
  name: string
  ats_type: 'ashby' | 'greenhouse' | 'lever'
  board_slug: string
  careers_url: string
  enabled: boolean
  created_at: string
}

