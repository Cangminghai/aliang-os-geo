import type {
  CompanyIndexResponse,
  SystemStatusResponse,
  TaskErrorsResponse,
  ExposureSessionsResponse,
  JobRunsResponse,
  TaskStateEventsResponse,
  ProjectSnapshot,
  DeliveryWorkspace,
  CompanyWorkspace,
  SettingsResponse,
  DbCandidatesResponse,
  ArticleQueue,
} from '../types';

const isDevProxy = typeof window !== 'undefined' && ['1420', '5173'].includes(window.location.port);
const API_BASE = isDevProxy ? '' : 'http://127.0.0.1:8789';
const REQUEST_TIMEOUT_MS = 15_000;

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status?: number,
    public readonly path?: string,
    public readonly code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

type ApiEnvelope = { ok?: boolean; error?: string | { message?: string; code?: string }; request_id?: string };

function messageFrom(payload: ApiEnvelope, response: Response): string {
  if (typeof payload.error === 'string') return payload.error;
  if (payload.error?.message) return payload.error.message;
  return `请求失败：${response.status} ${response.statusText}`;
}

async function fetchJson<T>(url: string, options?: RequestInit, retries = 2, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  let lastError: unknown;
  for (let attempt = 0; attempt <= retries; attempt += 1) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(`${API_BASE}${url}`, {
        ...options,
        signal: controller.signal,
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json; charset=utf-8',
          ...(options?.headers ?? {}),
        },
      });
      let payload: T & ApiEnvelope;
      try {
        payload = await response.json();
      } catch {
        throw new ApiError(`响应解析失败：${response.status} ${response.statusText}`, response.status, url);
      }
      if (!response.ok || payload.ok === false) {
        const code = typeof payload.error === 'object' ? payload.error.code : undefined;
        throw new ApiError(messageFrom(payload, response), response.status, url, code);
      }
      return payload;
    } catch (error) {
      lastError = error;
      const retryable = !(error instanceof ApiError) || error.status === undefined || error.status >= 500;
      if (!retryable || attempt >= retries) break;
      await new Promise((resolve) => window.setTimeout(resolve, 250 * (attempt + 1)));
    } finally {
      window.clearTimeout(timer);
    }
  }
  if (lastError instanceof DOMException && lastError.name === 'AbortError') {
    throw new ApiError(`请求超时（>${timeoutMs / 1000}s）：${url}`, undefined, url);
  }
  if (lastError instanceof TypeError) {
    throw new ApiError(`网络连接失败（API 服务可能未启动）：${lastError.message}`, undefined, url);
  }
  throw lastError instanceof Error ? lastError : new ApiError(String(lastError), undefined, url);
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  return fetchJson<T>(url, { method: 'POST', body: JSON.stringify(body) });
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value));
  });
  const text = search.toString();
  return text ? `?${text}` : '';
}

export interface ApiQueryOptions { dbPath?: string }

export const api = {
  async health(): Promise<{ ok: boolean }> { return fetchJson('/health'); },
  async companyIndex(opts?: ApiQueryOptions & { q?: string; limit?: number }): Promise<CompanyIndexResponse> {
    return fetchJson(`/api/company-index${query({ db_path: opts?.dbPath, q: opts?.q, limit: opts?.limit })}`);
  },
  async systemStatus(opts?: ApiQueryOptions): Promise<SystemStatusResponse> {
    return fetchJson(`/api/system-status${query({ db_path: opts?.dbPath })}`);
  },
  async taskErrors(opts?: ApiQueryOptions & { status?: string; project_id?: string }): Promise<TaskErrorsResponse> {
    return fetchJson(`/api/task-errors${query({ db_path: opts?.dbPath, status: opts?.status, project_id: opts?.project_id })}`);
  },
  async exposureSessions(opts?: ApiQueryOptions & { project_id?: string; limit?: number }): Promise<ExposureSessionsResponse> {
    return fetchJson(`/api/exposure-sessions${query({ db_path: opts?.dbPath, project_id: opts?.project_id, limit: opts?.limit })}`);
  },
  async jobRuns(opts?: ApiQueryOptions & { limit?: number; project_id?: string }): Promise<JobRunsResponse> {
    return fetchJson(`/api/job-runs${query({ db_path: opts?.dbPath, limit: opts?.limit, project_id: opts?.project_id })}`);
  },
  async taskStateEvents(opts?: ApiQueryOptions & { project_id?: string; limit?: number }): Promise<TaskStateEventsResponse> {
    return fetchJson(`/api/task-state-events${query({ db_path: opts?.dbPath, project_id: opts?.project_id, limit: opts?.limit })}`);
  },
  async projectSnapshot(projectId: string, opts?: ApiQueryOptions): Promise<Record<string, unknown>> {
    return fetchJson(`/api/project-snapshot${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async deliveryWorkspace(projectId: string, opts?: ApiQueryOptions): Promise<Record<string, unknown>> {
    return fetchJson(`/api/delivery-workspace${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async companyWorkspace(projectId: string, opts?: ApiQueryOptions): Promise<Record<string, unknown>> {
    return fetchJson(`/api/company-workspace${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async companyKnowledge(projectId: string, opts?: ApiQueryOptions): Promise<Record<string, unknown>> {
    return fetchJson(`/api/company-knowledge${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async contentWorkspace(projectId: string, opts?: ApiQueryOptions): Promise<Record<string, unknown>> {
    return fetchJson(`/api/content-workspace${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async articleQueues(projectId: string, opts?: ApiQueryOptions): Promise<{ ok: boolean; queues: ArticleQueue[] }> {
    return fetchJson(`/api/article-queues${query({ project_id: projectId, db_path: opts?.dbPath })}`);
  },
  async articleQueue(queueId: string, opts?: ApiQueryOptions): Promise<{ ok: boolean; queue: ArticleQueue }> {
    return fetchJson(`/api/article-queue${query({ queue_id: queueId, db_path: opts?.dbPath })}`);
  },
  async settings(opts?: ApiQueryOptions): Promise<SettingsResponse> {
    return fetchJson(`/api/settings${query({ db_path: opts?.dbPath })}`);
  },
  async dbCandidates(limit = 30): Promise<DbCandidatesResponse> {
    return fetchJson(`/api/db-candidates${query({ limit })}`);
  },
  async saveCompany(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/companies', payload); },
  async saveCompanyKnowledge(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/company-knowledge', payload); },
  async runProjectCampaign(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/projects/run-campaign', payload); },
  async createArticleQueue(payload: Record<string, unknown>): Promise<{ ok: boolean; queue: ArticleQueue }> { return postJson('/api/article-queues', payload); },
  async runArticleQueue(payload: Record<string, unknown>): Promise<{ ok: boolean; queue: ArticleQueue; run?: Record<string, unknown> }> { return postJson('/api/article-queues/run', payload); },
  async publishArticleQueue(payload: Record<string, unknown>): Promise<{ ok: boolean; queue: ArticleQueue; processed?: Record<string, unknown>[]; blocked?: Array<{ blockers?: Array<{ message?: string }> }> }> { return postJson('/api/article-queues/publish', payload); },
  async deleteArticleQueue(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/article-queues/delete', payload); },
  async saveArticleContent(payload: Record<string, unknown>): Promise<{ ok: boolean; queue: ArticleQueue }> { return postJson('/api/article-content', payload); },
  async qualityCheck(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/article-quality-checks', payload); },
  async confirmPublish(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/publish-confirmations', payload); },
  async publishPending(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/publish-pending-tasks', payload); },
  async savePublishReceipt(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/publish-receipts', payload); },
  async runDetection(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/run-detection-cycle', payload); },
  async buildBranchDecision(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/build-branch-decision', payload); },
  async prepareRegeneration(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/prepare-regeneration-bootstrap', payload); },
  async buildDeliveryReport(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/build-delivery-report', payload); },
  async verifyStealth(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings/verify-stealth', payload); },
  async runLinkHealthCheck(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/run-link-health-check', payload); },
  async saveSettings(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings', payload); },
  async testAi(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings/test-ai', payload); },
  async testMediaPlatform(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings/test-media-platform', payload); },
  async testDetectionPlatform(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings/test-detection-platform', payload); },
  async prepareDetectionSession(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    return fetchJson('/api/exposure-prepare-session', { method: 'POST', body: JSON.stringify(payload) }, 0, 210_000);
  },
  async testDatabase(payload: Record<string, unknown>): Promise<Record<string, unknown>> { return postJson('/api/settings/test-database', payload); },
  async resolveTaskError(errorId: string, status: 'resolved' | 'ignored', dbPath?: string): Promise<{ ok: boolean }> {
    return postJson('/api/task-errors/status', { error_id: errorId, status, db_path: dbPath });
  },
  async retryTaskErrorAndRun(errorId: string, dbPath?: string): Promise<Record<string, unknown>> {
    return postJson('/api/task-errors/retry-run', { error_id: errorId, db_path: dbPath });
  },
};

export type { ProjectSnapshot, DeliveryWorkspace, CompanyWorkspace };
