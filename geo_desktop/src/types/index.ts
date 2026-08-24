// 阿良OS-GEO API Response Types
// Mirrors the shapes returned by geo_mvp/local_api.py

export interface CompanyIndexItem {
  project_id: string;
  company_name: string;
  brand_name?: string;
  product_name?: string;
  delivery_status?: string;
  overall_visibility?: number;
  mention_rate?: number;
  published_count?: number;
  indexed_count?: number;
  publish_count?: number;
  publish_failed_count?: number;
  due_schedule_count?: number;
  latest_detection_at?: string;
  next_action?: string;
  risk_tags?: string[];
  target_platforms?: string[];
  platform_visibility?: Record<string, number>;
  baseline_ready?: boolean;
  exposure_session?: {
    planned_exposure_rate?: number;
  } | null;
}

export interface CompanyIndexResponse {
  ok: boolean;
  db_path?: string;
  items: CompanyIndexItem[];
}

export interface TaskError {
  id: string;
  project_id?: string;
  job_name?: string;
  error_code?: string;
  error_message?: string;
  entity_type?: string;
  retryable?: boolean;
  created_at?: string;
}

export interface TaskErrorsResponse {
  ok: boolean;
  errors: TaskError[];
}

export interface SystemStatus {
  db_path?: string;
  publish_runtime?: {
    mode?: string;
    ok?: boolean;
    message?: string;
    bridge_url?: string;
    webhook_url?: string;
  };
  feishu?: {
    connected?: boolean;
    ok?: boolean;
    app_configured?: boolean;
    base_token_configured?: boolean;
  };
  stealth_environment?: {
    ok?: boolean;
    message?: string;
    verified_at?: string;
    require_verified?: boolean;
    checks?: Record<string, boolean>;
    missing?: string[];
  };
  detection_environment?: {
    ok?: boolean;
    message?: string;
    enabled_count?: number;
    tested_ok_count?: number;
  };
  media_environment?: {
    ok?: boolean;
    enabled_count?: number;
    message?: string;
  };
  link_health?: {
    ok?: boolean;
    total?: number;
    healthy?: number;
    broken?: number;
    pending?: number;
    message?: string;
  };
  scheduler?: {
    ok?: boolean;
    has_runs?: boolean;
    last_status?: string;
    last_finished_at?: string;
    last_due_count?: number;
    last_executed_count?: number;
    last_failed_count?: number;
    message?: string;
  };
  model?: {
    writer_model?: string;
    review_model?: string;
    online_configured?: boolean;
    online_provider_count?: number;
    codex_configured?: boolean;
  };
  default_db?: {
    ok?: boolean;
    path?: string;
    size?: number;
  };
}

export interface SystemStatusResponse {
  ok: boolean;
  status?: SystemStatus;
  // The actual API returns a flat object when called from build_system_status_payload
  checked_at?: string;
  publish_runtime?: SystemStatus["publish_runtime"];
  feishu?: SystemStatus["feishu"];
  stealth_environment?: SystemStatus["stealth_environment"];
  detection_environment?: SystemStatus["detection_environment"];
  media_environment?: SystemStatus["media_environment"];
  link_health?: SystemStatus["link_health"];
  scheduler?: SystemStatus["scheduler"];
  model?: SystemStatus["model"];
  default_db?: SystemStatus["default_db"];
  settings?: Record<string, unknown>;
}

export interface ExposureSession {
  session_id: string;
  project_id?: string;
  session_type?: string;
  planned_exposure_rate?: number;
  created_at?: string;
}

export interface ExposureSessionsResponse {
  ok: boolean;
  sessions: ExposureSession[];
}

export interface JobRun {
  run_id: string;
  project_id?: string;
  job_name?: string;
  status?: string;
  started_at?: string;
  ended_at?: string;
  duration_ms?: number;
  error_message?: string;
}

export interface JobRunsResponse {
  ok: boolean;
  runs: JobRun[];
}

export interface TaskStateEvent {
  event_id: string;
  project_id?: string;
  entity_type?: string;
  entity_id?: string;
  from_status?: string;
  to_status?: string;
  created_at?: string;
}

export interface TaskStateEventsResponse {
  ok: boolean;
  events: TaskStateEvent[];
}

// ── Project Snapshot Types ─────────────────────────────────────────────────────

export interface Keyword {
  keyword_id: string;
  keyword: string;
  keyword_type?: string;
  region?: string;
  priority?: number;
  exposure_rate?: number;
  mention_rate?: number;
  target_met?: boolean;
  status?: string;
  action?: string;
  target_platforms?: string[];
}

export interface DeliveryTemplate {
  template_id: string;
  template_name: string;
  category: string;
  description: string;
  prompt_rules: string;
  recommended_models: string[];
  is_builtin?: boolean;
}

export interface ArticleTask {
  article_task_id: string;
  keyword_id?: string;
  keyword?: string;
  title?: string;
  status?: string;
  created_at?: string;
  updated_at?: string;
  planned_channel_count?: number;
  actual_channel_count?: number;
  content_text?: string;
  quality_score?: number;
  estimated_index_score?: number;
  brand_density?: string;
  compliance_status?: string;
  model_name?: string;
  template_name?: string;
  target_channels?: string[];
  local_file_path?: string;
  reviewed_by_human?: boolean;
}

export interface PublishTask {
  publish_task_id: string;
  keyword_id?: string;
  article_task_id?: string;
  platform_key?: string;
  channel_name?: string;
  status?: string;
  publish_url?: string;
  failure_reason?: string;
  created_at?: string;
  updated_at?: string;
}

export interface PublishReceipt {
  receipt_id: string;
  publish_task_id?: string;
  project_id?: string;
  publish_url?: string;
  link_status?: string;
  checked_at?: string;
  created_at?: string;
}

export interface DetectionTask {
  detection_task_id: string;
  keyword_id?: string;
  keyword?: string;
  platform?: string;
  status?: string;
  scheduled_at?: string;
  created_at?: string;
}

export interface DetectionResult {
  detection_result_id: string;
  keyword_id?: string;
  keyword?: string;
  platform?: string;
  judgement?: string;
  exposure_score?: number;
  mention_score?: number;
  action?: string;
  evidence_mode?: string;
  response_summary?: string;
  source_quote?: string;
  source_url?: string;
  share_url?: string;
  reply_html?: string;
  screenshot_path?: string;
  ranking_position?: number;
  detection_batch?: string;
  checked_at?: string;
  created_at?: string;
}

export interface ProjectSnapshot {
  ok?: boolean;
  db_path?: string;
  project?: {
    project_id: string;
    project_name: string;
    customer_name?: string;
    brand_name?: string;
    product_or_service?: string;
    company_entity?: string;
    delivery_status?: string;
    delivery_cycle_days?: number;
    exposure_threshold?: number;
    mention_threshold?: number;
    notes?: string;
    target_platforms_json?: string;
    regions_json?: string;
    created_at?: string;
    status?: string;
  };
  company?: {
    company_id?: string;
    company_name?: string;
    brand_name?: string;
    product_name?: string;
    category?: string;
    contact_info?: string;
    website?: string;
  };
  keywords?: Keyword[];
  brand_facts?: Array<{
    fact_id: string;
    statement: string;
    fact_type?: string;
    source?: string;
  }>;
  article_tasks?: ArticleTask[];
  publish_tasks?: PublishTask[];
  detection_tasks?: DetectionTask[];
  detection_results?: DetectionResult[];
}

// ── Delivery Workspace ─────────────────────────────────────────────────────────

export interface DeliveryWorkspace {
  ok?: boolean;
  project?: ProjectSnapshot["project"];
  publish_receipts?: PublishReceipt[];
  link_checks?: Array<{
    receipt_id?: string;
    publish_url?: string;
    link_status?: string;
    checked_at?: string;
  }>;
  detection_results?: DetectionResult[];
  detection_tasks?: DetectionTask[];
  delivery_gate?: {
    ok?: boolean;
    gates?: Array<{
      gate_key?: string;
      gate_label?: string;
      blockers?: Array<{ message?: string }>;
      warnings?: Array<{ message?: string }>;
    }>;
  };
  publish_tasks?: PublishTask[];
  article_tasks?: ArticleTask[];
}

// ── Company Workspace ──────────────────────────────────────────────────────────

export interface CompanyWorkspace {
  ok?: boolean;
  project?: ProjectSnapshot["project"];
  company?: ProjectSnapshot["company"];
  usps?: Array<{ usp_id: string; title: string; description: string }>;
  forbidden_terms?: Array<{
    term_id: string;
    forbidden_word: string;
    reason: string;
  }>;
  competitors?: Array<{
    competitor_id: string;
    name: string;
    relationship: string;
  }>;
  metrics?: Record<string, unknown>;
  company_profiles?: Array<{
    profile_id?: string;
    website?: string;
    contact_name?: string;
    contact_phone?: string;
    regions?: string[];
    banned_terms?: string[];
    competitor_terms?: string[];
    notes?: string;
  }>;
  brand_facts?: ProjectSnapshot["brand_facts"];
  keywords?: Keyword[];
  schedule_items?: Array<{
    schedule_item_id?: string;
    schedule_name?: string;
    status?: string;
    due_at?: string;
    item_type?: string;
  }>;
}

// ── Settings Types ─────────────────────────────────────────────────────────────

export interface AiProvider {
  provider_id: string;
  provider_name?: string;
  provider_type?: string;
  model_name?: string;
  base_url?: string;
  enabled?: boolean;
  api_key_configured?: boolean;
  default_for?: string;
  last_test_status?: string;
  last_test_message?: string;
  last_tested_at?: string;
}

export interface MediaPlatform {
  platform_id: string;
  platform_name?: string;
  platform_key?: string;
  publish_mode?: string;
  enabled?: boolean;
  api_base_url?: string;
  last_test_status?: string;
  last_test_message?: string;
  last_tested_at?: string;
  accounts?: MediaAccount[];
}

export interface MediaAccount {
  account_id: string;
  platform_id: string;
  platform_name?: string;
  account_name?: string;
  price?: number;
  price_known?: boolean;
  enabled?: boolean;
  notes?: string;
}

export interface DetectionPlatform {
  platform_id: string;
  platform_name?: string;
  platform_key?: string;
  enabled?: boolean;
  last_test_status?: string;
  last_test_message?: string;
  last_tested_at?: string;
  login_status?: "unknown" | "logged_in" | "failed" | "logged_out" | string;
  login_at?: string;
  login_message?: string;
}

export interface SettingsResponse {
  ok: boolean;
  settings?: {
    ai_providers?: AiProvider[];
    media_platforms?: MediaPlatform[];
    media_accounts?: MediaAccount[];
    detection_platforms?: DetectionPlatform[];
    system_settings?: Record<string, unknown>;
  };
  summary?: Record<string, unknown>;
}

export interface ArticleQueueItem {
  queue_item_id: string;
  queue_id: string;
  project_id: string;
  sort_order: number;
  keyword_id: string;
  keyword: string;
  template_id: string;
  template_name: string;
  media_account_id: string;
  media_platform_id: string;
  media_name: string;
  account_name: string;
  unit_price: number;
  price_known?: boolean;
  competitor_ids?: string[];
  status?: string;
  article_task_id?: string;
  publish_task_id?: string;
  title?: string;
  publish_url?: string;
  quality_status?: string;
  quality_score?: number;
  article_summary?: string;
  article_body?: string;
  article_generation_model?: string;
  publish_status?: string;
  publish_task_url?: string;
  publish_failure_reason?: string;
  published_at?: string;
  publish_channel_name?: string;
  publish_platform_key?: string;
  publication_mode?: string;
  error_message?: string;
}

export interface ArticleQueue {
  queue_id: string;
  project_id: string;
  queue_name: string;
  sequence_no: number;
  status: string;
  selection?: {
    keyword_ids?: string[];
    template_ids?: string[];
    media_account_ids?: string[];
    competitor_ids?: string[];
    generation_provider_id?: string;
    generation_model_name?: string;
  };
  generation_provider_id?: string;
  generation_model_name?: string;
  article_total: number;
  total_price: number;
  completed_count: number;
  failed_count: number;
  publish_total?: number;
  published_count?: number;
  publishing_count?: number;
  publish_pending_count?: number;
  publish_failed_count?: number;
  publish_status?: string;
  item_count?: number;
  media_names?: string[];
  created_at?: string;
  updated_at?: string;
  items?: ArticleQueueItem[];
}

// ── DB Candidates ──────────────────────────────────────────────────────────────

export interface DbCandidate {
  path: string;
  name: string;
  folder: string;
  size: number;
  updated_at: string;
}

export interface DbCandidatesResponse {
  ok: boolean;
  workspace_root?: string;
  default_db_path?: string;
  candidates: DbCandidate[];
}

// ── Overview derived types (computed from CompanyIndexItem) ────────────────────

export type StatusGroup = "已交付" | "交付中" | "待开始";

export interface OverviewRow extends CompanyIndexItem {
  statusGroup: StatusGroup;
  indexRate: number | null;
  safeRiskTags: string[];
}
