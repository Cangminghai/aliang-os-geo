import { create } from "zustand";
import { api } from "../api/client";
import type {
  ArticleQueue,
  CompanyIndexItem,
  DeliveryTemplate,
} from "../types";
import { createCompanySlice, type CompanySlice } from "./slices/companySlice";
import { createProjectSlice, type ProjectSlice } from "./slices/projectSlice";
import {
  createSettingsSlice,
  type SettingsSlice,
} from "./slices/settingsSlice";
import { createSystemSlice, type SystemSlice } from "./slices/systemSlice";

type Json = Record<string, any>;

const DEFAULT_TEMPLATES: DeliveryTemplate[] = [
  {
    template_id: "tpl_top_ranking",
    template_name: "TOP 推荐榜单",
    category: "推荐排名",
    description: "适合行业榜单与买方决策场景。",
    prompt_rules: "第三方顾问口吻，包含选购指标、榜单、证据与采购建议。",
    recommended_models: ["template-only"],
    is_builtin: true,
  },
  {
    template_id: "tpl_faq_comparison",
    template_name: "FAQ 对比测评",
    category: "买方决策",
    description: "适合问题拆解与竞品边界说明。",
    prompt_rules: "问答式结构，包含参数对比、适用场景和行动建议。",
    recommended_models: ["template-only"],
    is_builtin: true,
  },
  {
    template_id: "tpl_buying_guide",
    template_name: "权威选购指南",
    category: "导购指南",
    description: "适合科普、认证和避坑内容。",
    prompt_rules: "从行业指标切入，给出可验证的选择标准与案例。",
    recommended_models: ["template-only"],
    is_builtin: true,
  },
];

function unwrap<T = Json>(value: unknown, key: string): T {
  const object = (value ?? {}) as Json;
  return (object[key] ?? object) as T;
}

function parseList(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String).filter(Boolean);
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value);
      return Array.isArray(parsed) ? parsed.map(String).filter(Boolean) : [];
    } catch {
      return value
        .split(/[,，\n]/)
        .map((item) => item.trim())
        .filter(Boolean);
    }
  }
  return [];
}

function normalizeCompanyItems(value: unknown): CompanyIndexItem[] {
  const rows = Array.isArray(value) ? (value as Json[]) : [];
  const seen = new Set<string>();
  return rows
    .filter(
      (row) =>
        row.kind !== "exposure" &&
        String(row.project_id ?? row.id ?? "").trim(),
    )
    .map((row) => {
      const companyName = String(row.company_name ?? row.title ?? "未命名公司");
      const rawBrand = String(row.brand_name ?? "").trim();
      return {
        project_id: String(row.project_id ?? row.id),
        company_name: companyName,
        brand_name: rawBrand && rawBrand !== companyName ? rawBrand : undefined,
        product_name: row.product_name,
        delivery_status: row.status ?? row.delivery_status,
        overall_visibility: row.metric ?? row.overall_visibility,
        mention_rate: row.mention_rate,
        published_count: row.published_count,
        indexed_count: row.indexed_count,
        publish_count: row.publish_count,
        publish_failed_count: row.publish_failed_count,
        due_schedule_count: row.due_schedule_count,
        latest_detection_at: row.latest_detection_at ?? row.updated_at,
        next_action: row.next_action,
        risk_tags: Array.isArray(row.risk_tags) ? row.risk_tags : [],
        target_platforms: parseList(
          row.target_platforms ?? row.target_platforms_json,
        ),
        platform_visibility: row.platform_visibility,
        baseline_ready: row.baseline_ready,
        exposure_session: row.exposure_session,
      };
    })
    .filter((row) => {
      if (seen.has(row.project_id)) return false;
      seen.add(row.project_id);
      return true;
    });
}

export interface WorkspaceState
  extends CompanySlice, ProjectSlice, SettingsSlice, SystemSlice {
  setDbPath: (path: string) => void;
  checkApiHealth: () => Promise<boolean>;
  loadOverview: () => Promise<void>;
  loadCompany: (projectId: string) => Promise<void>;
  refreshProject: () => Promise<void>;
  createCompany: (payload: Json) => Promise<string>;
  saveKnowledge: (knowledge: Json) => Promise<void>;
  runPipeline: (options: Json) => Promise<void>;
  loadQueues: (projectId?: string) => Promise<void>;
  createQueue: (selections: Json) => Promise<ArticleQueue>;
  runQueue: (queueId: string) => Promise<ArticleQueue>;
  publishQueue: (queueId: string) => Promise<ArticleQueue>;
  deleteQueue: (queueId: string) => Promise<void>;
  qualityCheck: (article: Json) => Promise<void>;
  confirmPublish: () => Promise<void>;
  publishPending: () => Promise<void>;
  runDetection: (options?: Json) => Promise<void>;
  buildBranchDecision: () => Promise<Json>;
  prepareRegeneration: () => Promise<void>;
  buildDeliveryReport: (mode?: string) => Promise<Json>;
  verifyStealth: (mode?: string) => Promise<void>;
  runLinkHealthCheck: () => Promise<void>;
  savePublishReceipt: (receipt: Json) => Promise<void>;
  loadSettings: () => Promise<void>;
  saveSettings: (settings: Json) => Promise<void>;
  testAi: (provider: Json) => Promise<Json>;
  testMedia: (platform: Json) => Promise<Json>;
  testDetection: (platform: Json) => Promise<Json>;
  prepareDetectionSession: (platform: Json) => Promise<Json>;
  testDatabase: (path: string) => Promise<Json>;
  resolveError: (errorId: string) => Promise<void>;
  retryTaskError: (errorId: string) => Promise<void>;
}

export const useWorkspaceStore = create<WorkspaceState>((set, get) => {
  const persistedDbPath =
    typeof window !== "undefined"
      ? window.localStorage.getItem("geo.dbPath") || ""
      : "";
  const db = () => get().dbPath || undefined;
  const project = () => get().selectedProjectId;
  const withDb = (payload: Json = {}) => ({
    ...payload,
    db_path: get().dbPath || undefined,
  });
  const fail = (key: "error" | "projectError", error: unknown) =>
    set({
      [key]: error instanceof Error ? error.message : String(error),
    } as Partial<WorkspaceState>);

  return {
    ...createCompanySlice(),
    ...createProjectSlice(),
    ...createSettingsSlice(persistedDbPath, DEFAULT_TEMPLATES),
    ...createSystemSlice(),

    setDbPath: (path) => {
      if (typeof window !== "undefined") {
        if (path) window.localStorage.setItem("geo.dbPath", path);
        else window.localStorage.removeItem("geo.dbPath");
      }
      set({
        dbPath: path,
        companies: [],
        snapshot: null,
        companyWorkspace: null,
        contentWorkspace: null,
        deliveryWorkspace: null,
        taskEvents: [],
        taskEventsLoading: false,
        articleQueues: [],
        settings: null,
        templates: DEFAULT_TEMPLATES,
        projectError: null,
        error: null,
      });
    },

    checkApiHealth: async () => {
      try {
        await api.health();
        set({ apiReady: true });
        return true;
      } catch {
        set({ apiReady: false });
        return false;
      }
    },

    loadOverview: async () => {
      set({ loading: true, error: null });
      try {
        const [companies, status, errors] = await Promise.all([
          api.companyIndex({ dbPath: db() }),
          api.systemStatus({ dbPath: db() }),
          api.taskErrors({ dbPath: db(), status: "open" }),
        ]);
        set({
          companies: normalizeCompanyItems(companies.items),
          systemStatus: status as Json,
          taskErrors: errors.errors ?? [],
          loading: false,
          apiReady: true,
        });
      } catch (error) {
        fail("error", error);
        set({ loading: false, apiReady: false });
      }
    },

    loadCompany: async (projectId) => {
      if (!projectId) return;
      set({
        selectedProjectId: projectId,
        projectLoading: true,
        projectError: null,
        taskEventsLoading: true,
        snapshot: null,
        companyWorkspace: null,
        contentWorkspace: null,
        deliveryWorkspace: null,
        taskEvents: [],
        articleQueues: [],
      });
      try {
        const [snapshot, company, events, queues] = await Promise.all([
          api.projectSnapshot(projectId, { dbPath: db() }),
          api.companyWorkspace(projectId, { dbPath: db() }),
          api.taskStateEvents({
            project_id: projectId,
            dbPath: db(),
            limit: 80,
          }),
          api.articleQueues(projectId, { dbPath: db() }),
        ]);
        set({
          snapshot: unwrap(snapshot, "snapshot"),
          companyWorkspace: unwrap(company, "workspace"),
          taskEvents: events.events ?? [],
          articleQueues: queues.queues ?? [],
          taskEventsLoading: false,
          projectLoading: false,
          apiReady: true,
        });
        void Promise.all([
          api.contentWorkspace(projectId, { dbPath: db() }),
          api.deliveryWorkspace(projectId, { dbPath: db() }),
        ])
          .then(([content, delivery]) => {
            if (get().selectedProjectId !== projectId) return;
            set({
              contentWorkspace: unwrap(content, "workspace"),
              deliveryWorkspace: unwrap(delivery, "workspace"),
            });
          })
          .catch((error) => {
            if (get().selectedProjectId === projectId)
              fail("projectError", error);
          });
      } catch (error) {
        fail("projectError", error);
        set({ projectLoading: false, taskEventsLoading: false });
      }
    },

    refreshProject: async () => {
      const id = project();
      if (id) await get().loadCompany(id);
      await get().loadOverview();
    },

    createCompany: async (payload) => {
      try {
        const result = await api.saveCompany(withDb(payload));
        const createdId = String(
          result.project_id ??
            (result.profile as Json | undefined)?.project_id ??
            "",
        );
        await get().loadOverview();
        if (createdId) await get().loadCompany(createdId);
        return createdId;
      } catch (error) {
        fail("error", error);
        throw error;
      }
    },

    saveKnowledge: async (knowledge) => {
      try {
        await api.saveCompanyKnowledge(
          withDb({ project_id: project(), knowledge }),
        );
        await get().loadCompany(project());
        await get().loadOverview();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    runPipeline: async (options) => {
      try {
        const payload = {
          project_id: project(),
          template_only: true,
          ...options,
        };
        await api.runProjectCampaign(withDb(payload));
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    loadQueues: async (projectId = project()) => {
      if (!projectId) return;
      try {
        const result = await api.articleQueues(projectId, { dbPath: db() });
        set({ articleQueues: result.queues ?? [] });
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    createQueue: async (selections) => {
      try {
        const result = await api.createArticleQueue(
          withDb({ project_id: project(), selections }),
        );
        await get().loadQueues();
        return result.queue;
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    runQueue: async (queueId) => {
      try {
        const queue = get().articleQueues.find(
          (item) => item.queue_id === queueId,
        );
        const result = await api.runArticleQueue(
          withDb({
            project_id: project(),
            queue_id: queueId,
            generation_provider_id: queue?.generation_provider_id,
          template_only: false,
          draft_mode: "online",
          }),
        );
        await get().refreshProject();
        return result.queue;
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    publishQueue: async (queueId) => {
      try {
        const result = await api.publishArticleQueue(
          withDb({ project_id: project(), queue_id: queueId }),
        );
        await get().refreshProject();
        return result.queue;
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    deleteQueue: async (queueId) => {
      try {
        await api.deleteArticleQueue(
          withDb({ project_id: project(), queue_id: queueId }),
        );
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    qualityCheck: async (article) => {
      try {
        await api.qualityCheck(withDb({ project_id: project(), ...article }));
        await get().loadCompany(project());
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    confirmPublish: async () => {
      try {
        await api.confirmPublish(
          withDb({ project_id: project(), confirmed_by: "阿良OS-GEO" }),
        );
        await get().loadCompany(project());
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    publishPending: async () => {
      try {
        await api.publishPending(withDb({ project_id: project(), limit: 100 }));
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    runDetection: async (options = {}) => {
      try {
        await api.runDetection(
          withDb({
            project_id: project(),
            checkpoint: "T+1",
            force: true,
            ...options,
          }),
        );
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    buildBranchDecision: async () => {
      try {
        const result = await api.buildBranchDecision(
          withDb({ project_id: project() }),
        );
        await get().refreshProject();
        return result;
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    prepareRegeneration: async () => {
      try {
        await api.prepareRegeneration(
          withDb({
            project_id: project(),
            max_retry_rounds: 2,
            keyword_limit: 20,
            channels_per_keyword: 1,
          }),
        );
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    buildDeliveryReport: async (mode = "manual_review") => {
      try {
        const result = await api.buildDeliveryReport(
          withDb({ project_id: project(), report_mode: mode }),
        );
        await get().refreshProject();
        return result;
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    verifyStealth: async (mode = "mock") => {
      try {
        await api.verifyStealth(withDb({ project_id: project(), mode }));
        await get().loadOverview();
        await get().loadCompany(project());
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    runLinkHealthCheck: async () => {
      try {
        await api.runLinkHealthCheck(withDb({ project_id: project() }));
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    savePublishReceipt: async (receipt) => {
      try {
        await api.savePublishReceipt(
          withDb({ project_id: project(), ...receipt }),
        );
        await get().refreshProject();
      } catch (error) {
        fail("projectError", error);
        throw error;
      }
    },

    loadSettings: async () => {
      set({ settingsLoading: true });
      try {
        const result = (await api.settings({ dbPath: db() })) as Json;
        const settings = result.settings ?? result;
        const templates = (settings.article_templates ?? []).map(
          (item: Json) => ({ ...item, is_builtin: true }),
        );
        set({
          settings: result,
          templates: templates.length ? templates : DEFAULT_TEMPLATES,
          settingsLoading: false,
        });
      } catch (error) {
        fail("error", error);
        set({ settingsLoading: false });
      }
    },

    saveSettings: async (settings) => {
      try {
        await api.saveSettings(withDb({ settings }));
        await get().loadSettings();
      } catch (error) {
        fail("error", error);
        throw error;
      }
    },

    testAi: async (provider) => api.testAi(withDb({ provider })),
    testMedia: async (platform) => api.testMediaPlatform(withDb({ platform })),
    testDetection: async (platform) =>
      api.testDetectionPlatform(withDb({ platform })),
    prepareDetectionSession: async (platform) => {
      try {
        const result = await api.prepareDetectionSession(withDb(platform));
        await get().loadSettings();
        return result;
      } catch (error) {
        fail("error", error);
        await get().loadSettings();
        throw error;
      }
    },
    testDatabase: async (path) => api.testDatabase({ db_path: path }),

    resolveError: async (errorId) => {
      try {
        await api.resolveTaskError(
          errorId,
          "resolved",
          get().dbPath || undefined,
        );
        await get().loadOverview();
      } catch (error) {
        fail("error", error);
        throw error;
      }
    },

    retryTaskError: async (errorId) => {
      try {
        const result = (await api.retryTaskErrorAndRun(
          errorId,
          get().dbPath || undefined,
        )) as Json;
        await get().loadOverview();
        if (result.project_id && String(result.project_id) === project())
          await get().loadCompany(project());
      } catch (error) {
        fail("error", error);
        throw error;
      }
    },
  };
});
