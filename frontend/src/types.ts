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
export type AtsProviderType =
  | 'ashby'
  | 'greenhouse'
  | 'lever'
  | 'google'
  | 'workday'
  | 'smartrecruiters'
  | 'web'

export interface DiscoveryConfig {
  enabled_on_startup: boolean
  scan_interval_hours: number
  queries: string[]
  include_broad_web: boolean
  include_google_careers: boolean
  include_workday: boolean
  include_science_boards: boolean
  location_keywords: string[]
  exclude_title_keywords: string[]
  screening_model: string
  max_results_per_query: number
  min_badge_score: number
}

export interface AppSettings {
  profile_label: string
  candidate_domain: string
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
  ats_type: 'ashby' | 'greenhouse' | 'lever' | 'google' | 'workday' | 'smartrecruiters'
  board_slug: string
  careers_url: string
  enabled: boolean
  created_at: string
}

export type PursuitStageType =
  | 'Preparing'
  | 'Applied'
  | 'Screening'
  | 'Interviewing'
  | 'Offer'
  | 'Closed'

export type InterviewStageType =
  | 'recruiter'
  | 'hiring_manager'
  | 'technical'
  | 'system_design'
  | 'case_study'
  | 'behavioral'
  | 'final'
  | 'other'

export type InterviewStageStatus = 'upcoming' | 'completed' | 'cancelled'
export type StudyPriorityType = 'high' | 'medium' | 'low'
export type StudyConfidenceType = 'not_started' | 'reviewing' | 'confident'

export interface InterviewStage {
  id: string
  pursuit_id: string
  name: string
  stage_type: InterviewStageType
  position: number
  status: InterviewStageStatus
  scheduled_at: string
  interviewer_info: string
  prep_notes_md: string
  debrief_notes_md: string
  created_at: string
  updated_at: string
}

export interface PursuitStudyTopic {
  id: string
  pursuit_id: string
  title: string
  category: string
  priority: StudyPriorityType
  confidence: StudyConfidenceType
  why_it_matters: string
  guide_md: string
  created_at: string
  updated_at: string
}

export interface PursuitMessage {
  id: string
  pursuit_id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  model: string | null
  usage: Record<string, unknown> | null
  created_at: string
}

export interface PursuitReference {
  id: string
  pursuit_id: string
  title: string
  url: string
  content: string
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface PursuitSummary {
  id: string
  company: string
  role_title: string
  job_url: string
  location: string
  stage: PursuitStageType
  fit_score: number | null
  triage_session_id: string | null
  discovered_job_id: string | null
  model: string
  enable_web_search: boolean
  enable_web_fetch: boolean
  active_doc_ids: string[]
  stage_count: number
  topic_count: number
  message_count: number
  total_input_tokens: number
  total_output_tokens: number
  total_cost: number
  created_at: string
  updated_at: string
}

export interface PursuitDetail extends PursuitSummary {
  compensation_notes: string
  contacts_notes: string
  job_description: string
  triage_summary: string
  positioning_md: string
  cv_review_md: string
  tailored_cv_md: string
  cover_letter_md: string
  stages: InterviewStage[]
  study_topics: PursuitStudyTopic[]
  references: PursuitReference[]
  messages: PursuitMessage[]
}


