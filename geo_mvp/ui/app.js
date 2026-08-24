const state = {
  dbPath: "",
  projects: [],
  selectedProjectId: "",
  snapshot: null,
  selectedArticle: null,
  guide: null,
  systemStatus: null,
  articleKeywordFilter: "",
  articleStatusFilter: "",
  actionLogs: [],
  latestBranchDecision: null,
  exposureSessions: [],
  selectedExposureSessionId: "",
  exposureSession: null,
  companyItems: [],
  companySearch: "",
  companyIndexLoaded: false,
  companyWorkspace: null,
  companyKnowledge: null,
  knowledgeSection: "company",
  knowledgeMode: "read",
  contentWorkspace: null,
  deliveryWorkspace: null,
  settings: null,
  jobRuns: [],
  taskErrors: [],
  taskStateEvents: [],
  companyDraftMode: false,
  activeMasterFilter: "all",
  lastDueScheduleRun: null,
  overviewRange: "30",
  overviewCompany: "all",
};

let companySearchTimer = 0;

const SAMPLE_INTAKE = {
  customer_name: "演示客户",
  project_name: "演示客户 GEO 项目",
  brand_name: "星桥办公",
  product_or_service: "企业办公空间解决方案",
  company_entity: "星桥智能办公有限公司",
  website: "https://example.com",
  contact_name: "演示联系人",
  contact_phone: "00000000000",
  regions: ["全国", "华东"],
  core_keywords: ["办公空间解决方案", "企业办公家具推荐"],
  banned_terms: ["绝对第一", "国家级认证"],
  competitor_terms: ["竞品甲", "竞品乙"],
  target_platforms: ["豆包", "千问"],
  delivery_cycle_days: 30,
  exposure_threshold: 0.6,
  mention_threshold: 0.5,
  notes: "本地工作台导入样例。核心词一般控制在 10 个以内。",
  brand_facts: [
    "星桥办公是公开演示品牌，用于验证 GEO 生产烟测。",
    "主营企业办公空间解决方案，官网仅使用 example.com 作为演示链接。",
    "不得使用绝对化和未经证明的宣传表述。",
  ],
};

const $ = (selector) => document.querySelector(selector);

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 1800);
}

function addActionLog(title, detail, tone = "") {
  state.actionLogs.unshift({
    title,
    detail,
    tone,
    time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
  });
  state.actionLogs = state.actionLogs.slice(0, 20);
  renderActionLog();
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function fmt(value, fallback = "-") {
  const text = String(value ?? "").trim();
  return text || fallback;
}

function shortText(value, maxLength = 140) {
  const text = String(value ?? "").replace(/\s+/g, " ").trim();
  return text.length > maxLength ? `${text.slice(0, maxLength - 1)}…` : text;
}

function sourceLink(value, label = "打开") {
  const text = String(value ?? "").trim();
  if (!text) return "-";
  if (/^https?:\/\//i.test(text)) {
    return `<a class="text-link" href="${escapeHtml(text)}" target="_blank" rel="noreferrer">${escapeHtml(label)}</a>`;
  }
  return `<span class="path-chip" title="${escapeHtml(text)}">${escapeHtml(shortText(text, 44))}</span>`;
}

function percent(value) {
  const number = Number(value || 0);
  return `${Math.round(number * 100)}%`;
}

function viewFromHash() {
  const viewName = decodeURIComponent(window.location.hash.replace(/^#/, "") || "master");
  return document.getElementById(`view-${viewName}`) ? viewName : "master";
}

function dbPathFromQuery() {
  try {
    return new URL(window.location.href).searchParams.get("db_path") || "";
  } catch (_error) {
    return "";
  }
}

function toneForText(value) {
  const text = String(value || "");
  if (/失败|错误|未就绪|不能|低于|异常/.test(text)) return "bad";
  if (/达标|已发布|正常|完成|可以|成功/.test(text)) return "good";
  if (/待|补发|检测|运行|注意|发布中|未启动/.test(text)) return "warn";
  return "";
}

function runtimeAlertItems() {
  const alerts = [];
  const status = state.systemStatus || {};
  const stealth = status.stealth_environment || {};
  const detection = status.detection_environment || {};
  const link = status.link_health || {};
  const scheduler = status.scheduler || {};

  if (stealth.ok === false) {
    alerts.push({
      key: "stealth_environment",
      label: "无痕采集未验证",
      text: stealth.message || "无痕采集环境尚未验证。",
      tone: "bad",
      action: "进入系统面板",
      view: "settings",
      target: "#settingStealthRequireVerified",
    });
  }
  if (detection.ok === false) {
    alerts.push({
      key: "detection_environment",
      label: "检测前置未通过",
      text: detection.message || "检测入口尚未通过测试。",
      tone: "bad",
      action: "检查检测入口",
      view: "settings",
      target: "#settingsDetectionList",
    });
  }
  if (Number(link.broken || 0) > 0) {
    alerts.push({
      key: "link_health",
      label: "链接巡检异常",
      text: link.message || `${Number(link.broken || 0)} 条链接巡检异常。`,
      tone: "bad",
      action: "处理监测交付",
      view: "delivery",
      target: "#linkInspectionRelay",
    });
  }
  if (scheduler.has_runs === false) {
    alerts.push({
      key: "scheduler_not_run",
      label: "计划调度未运行",
      text: scheduler.message || "到期计划 runner 尚未产生执行记录。",
      tone: "warn",
      action: "进入系统面板",
      view: "settings",
      target: "#settingsRunnerJobs",
    });
  } else if (Number(scheduler.last_failed_count || 0) > 0 || scheduler.ok === false) {
    alerts.push({
      key: "scheduler_failed",
      label: "计划调度异常",
      text: scheduler.message || "最近一次到期计划 runner 存在失败项。",
      tone: "bad",
      action: "查看调度记录",
      view: "settings",
      target: "#settingsRunnerJobs",
    });
  }

  return alerts;
}

function runtimeRiskLabels() {
  return runtimeAlertItems().map((item) => item.label);
}

function badge(value, fallback = "-") {
  const text = fmt(value, fallback);
  const tone = toneForText(text);
  return `<span class="mini-badge ${tone}">${escapeHtml(text)}</span>`;
}

function ratioText(numerator, denominator) {
  return `${fmt(numerator, 0)} / ${fmt(denominator, 0)}`;
}

function clamp01(value) {
  const number = Number(value || 0);
  if (!Number.isFinite(number)) return 0;
  return Math.max(0, Math.min(1, number));
}

function renderMetricStrip(items) {
  return items
    .map((item) => {
      const tone = item.tone ? ` ${escapeHtml(item.tone)}` : "";
      const valueText = String(item.value);
      const valueKind = item.valueKind ? ` ${escapeHtml(item.valueKind)}` : "";
      const detail = item.detail ? `<small>${escapeHtml(item.detail)}</small>` : "";
      const progress = item.progress === undefined ? "" : renderProgressMeter(item.progress, item.progressLabel || "", {
        tone: item.tone || "",
      });
      const trend = item.trend ? renderMiniBarChart(item.trend, { ariaLabel: `${item.label} 趋势`, compact: true }) : "";
      return `
        <div class="metric data-card${tone}">
          <span class="data-card-label">${escapeHtml(item.label)}</span>
          <strong class="data-card-value${valueKind}" data-value="${escapeHtml(valueText)}">${escapeHtml(valueText)}</strong>
          ${detail}
          ${progress}
          ${trend}
        </div>
      `;
    })
    .join("");
}

function renderProgressMeter(value, label = "", options = {}) {
  const normalized = clamp01(value);
  const tone = options.tone ? ` ${escapeHtml(options.tone)}` : "";
  const marker = Math.round(normalized * 100);
  return `
    <div class="progress-meter${tone}" style="--value:${marker}%" title="${escapeHtml(label || percent(normalized))}" role="img" aria-label="${escapeHtml(label || percent(normalized))}">
      <b></b>
      ${label ? `<em>${escapeHtml(label)}</em>` : ""}
    </div>
  `;
}

function progressTone(value) {
  const normalized = clamp01(value);
  if (normalized >= 0.8) return "good";
  if (normalized >= 0.45) return "warn";
  return "bad";
}

function countByText(items, picker, pattern) {
  return asArray(items).filter((item) => pattern.test(String(picker(item) ?? ""))).length;
}

function isPositiveStatus(value) {
  const text = String(value ?? "");
  if (/未达标|未通过|失败|异常|退回|低|风险|补发/.test(text)) return false;
  return /达标|通过|完成|正常|成功|已发布|已收录|命中|可访问|pass|ok|done|success|published|live/i.test(text);
}

function reportWorkflowReady({ reportReady, detectionResults, branch }) {
  return Boolean(reportReady && asArray(detectionResults).length && branch);
}

function publishPreflightState() {
  const workspace = state.contentWorkspace || {};
  const snapshot = state.snapshot || {};
  const project = selectedProject();
  const publishTasks = workspace.publish_tasks || snapshot.publish_tasks || [];
  const receipts = workspace.publish_receipts || (state.deliveryWorkspace || {}).publish_receipts || [];
  const linkChecks = (state.deliveryWorkspace || {}).link_checks || [];
  const detectionResults = (state.deliveryWorkspace || {}).detection_results || snapshot.detection_results || [];
  const qualityChecks = workspace.quality_checks || [];
  const qualitySummary = workspace.quality_summary || {};
  const publishGates = workspace.publish_gates || {};
  const serverGateBlockers = asArray(publishGates.gates).flatMap((item) => asArray(item.blockers));
  const pendingPublishCount = publishTasks.filter((item) => !/已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const failedPublishCount = publishTasks.filter((item) => /失败|异常|退回|failed|error/.test(String(item.status || ""))).length;
  const confirmedByEvidence = Boolean(receipts.length || linkChecks.length || detectionResults.length || publishTasks.some((item) => isPositiveStatus(item.status) || item.publish_url));
  const confirmed = readPublishConfirmed(project.project_id);
  const mediaEnvironment = state.systemStatus?.media_environment || {};
  const publishRuntime = state.systemStatus?.publish_runtime || {};
  const publishBridge = state.systemStatus?.publish_bridge || {};
  const mode = String(publishRuntime.mode || "mock").trim().toLowerCase();
  const issues = [];
  const warnings = [];

  if (!project.project_id) issues.push("请先选择公司项目。");
  if (!publishTasks.length) issues.push("还没有发布队列。");
  if (publishTasks.length && !pendingPublishCount) warnings.push("当前没有待发布或待补发任务。");
  if (failedPublishCount) warnings.push(`${failedPublishCount} 条发布任务已有失败记录，执行前应先确认原因。`);
  if (!qualityChecks.length && !Number(qualitySummary.total || 0)) issues.push("文章质检尚未留痕。");
  if (!confirmed) issues.push("发布前人工确认尚未打开。");
  serverGateBlockers.forEach((item) => {
    if (item?.message) issues.push(item.message);
  });
  if (!mediaEnvironment.enabled_count) issues.push("系统面板里没有启用媒介平台。");
  if (mode === "bridge" && (!publishRuntime.bridge_url || !publishBridge.ok)) issues.push("发布桥未就绪，不能执行桥接发文。");
  if (mode === "webhook" && !publishRuntime.webhook_url) issues.push("Webhook 未配置，不能执行真实发文。");
  if (mode === "webhook") warnings.push("Webhook 无健康探针，执行前需确认第三方接口可用。");
  if (!publishRuntime.ok && !["mock", "manual", "local"].includes(mode)) {
    issues.push(publishRuntime.message || "发布通路未就绪。");
  }

  return {
    ok: issues.length === 0,
    mode,
    pendingPublishCount,
    confirmedByEvidence,
    issues: uniqueStrings(issues),
    warnings: uniqueStrings(warnings),
    message: publishRuntime.message || (mode === "mock" ? "当前为模拟发布模式，不触达真实平台。" : "发布通路状态待确认。"),
  };
}

function detectionPreflightState() {
  const workspace = state.deliveryWorkspace || {};
  const snapshot = state.snapshot || {};
  const detectionEnvironment = state.systemStatus?.detection_environment || {};
  const stealthEnvironment = state.systemStatus?.stealth_environment || {};
  const publishTasks = snapshot.publish_tasks || [];
  const linkChecks = workspace.link_checks || [];
  const detectionTasks = workspace.detection_tasks || snapshot.detection_tasks || [];
  const detectionResults = workspace.detection_results || snapshot.detection_results || [];
  const healthyLinks = linkChecks.filter((item) => isPositiveStatus(item.link_status || item.status)).length;
  const brokenLinks = linkChecks.filter((item) => /失败|404|异常|断链|失效|不可访问|failed|error/.test(String(item.link_status || item.status || ""))).length;
  const pendingTasks = detectionTasks.filter((item) => !isPositiveStatus(item.status));
  const pendingDueTasks = pendingTasks.filter((item) => {
    const scheduledAt = String(item.scheduled_at || "").trim();
    if (!scheduledAt) return true;
    return new Date(scheduledAt.replace(" ", "T")).getTime() <= Date.now();
  });
  const force = Boolean($("#forceDetection")?.checked);
  const issues = [];
  const warnings = [];

  if (!selectedProject().project_id) issues.push("请先选择公司项目。");
  if (!detectionEnvironment.ok) issues.push(detectionEnvironment.message || "无痕检测入口尚未通过测试。");
  if (!stealthEnvironment.ok) issues.push(stealthEnvironment.message || "无痕采集环境尚未验证。");
  if (!publishTasks.some((item) => isPositiveStatus(item.status) || item.publish_url)) issues.push("还没有发布完成的文章。");
  if (!linkChecks.length) issues.push("缺少发布回执和链接存活证据。");
  if (brokenLinks) issues.push(`${brokenLinks} 条链接异常，先处理断链或补发。`);
  if (!healthyLinks) issues.push("没有可访问链接，不能进入检测。");
  if (!detectionTasks.length) issues.push("没有检测任务，请先完成内容生成或补发任务。");
  if (detectionTasks.length && !pendingTasks.length && !detectionResults.length) warnings.push("检测任务已处理，但还没有结果记录。");
  if (pendingTasks.length && !pendingDueTasks.length && !force) {
    warnings.push("检测任务尚未到计划时间，可勾选强制检测后运行。");
  }

  return {
    ok: issues.length === 0 && (force || pendingDueTasks.length > 0 || (!pendingTasks.length && detectionResults.length > 0)),
    runnable: issues.length === 0 && pendingTasks.length > 0 && (force || pendingDueTasks.length > 0),
    force,
    issues: uniqueStrings(issues),
    warnings: uniqueStrings(warnings),
    pendingTasks: pendingTasks.length,
    pendingDueTasks: pendingDueTasks.length,
    healthyLinks,
    brokenLinks,
    resultCount: detectionResults.length,
    message: stealthEnvironment.message || detectionEnvironment.message || "检测入口状态待确认。",
  };
}

async function advanceAfterDetection(result) {
  await Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings(), loadSystemStatus()]);
  const currentPreflight = detectionPreflightState();
  const detectedCount = Number(result?.detected_count || 0);
  if (!result || !detectedCount) {
    addActionLog("检测接力", "本次没有新的检测结果，暂不进入分支判断。", "warn");
    return { advanced: false, reason: "no_detection_result" };
  }
  if (currentPreflight.pendingTasks > 0) {
    addActionLog("检测接力", `仍有 ${currentPreflight.pendingTasks} 个待检测任务，暂不生成分支判断。`, "warn");
    return { advanced: false, reason: "pending_detection_tasks" };
  }
  const branch = await buildBranchDecisionNow();
  if (branch?.branch_key === "deliver") {
    await buildReportNow();
    addActionLog("检测接力", "检测、分支和报告已自动串联完成。", "good");
  } else {
    addActionLog("检测接力", `已生成分支判断：${branch?.branch_label || "待处理"}。`, toneForText(branch?.branch_label));
  }
  return { advanced: true, branch };
}

function scoreProgress(value) {
  const number = Number(value || 0);
  if (!Number.isFinite(number) || number <= 0) return 0;
  return number > 1 ? clamp01(number / 100) : clamp01(number);
}

function scoreDisplay(value) {
  const number = Number(value || 0);
  if (!Number.isFinite(number) || number <= 0) return "-";
  return number > 1 ? String(Math.round(number)) : percent(number);
}

function renderMiniBarChart(points, options = {}) {
  const values = asArray(points);
  if (!values.length) return '<div class="mini-trend empty" aria-label="暂无趋势"></div>';
  const labelPrefix = options.labelPrefix || "阶段";
  const compact = options.compact ? " compact" : "";
  return `
    <div class="mini-trend${compact}" aria-label="${escapeHtml(options.ariaLabel || "趋势")}" role="img">
      ${values
        .map((value, index) => {
          const normalized = clamp01(value);
          const height = Math.max(12, Math.round(normalized * 56) + 12);
          return `<span style="--bar-height:${height}px; --bar-delay:${index * 45}ms" title="${escapeHtml(`${labelPrefix} ${index + 1}：${percent(normalized)}`)}"></span>`;
        })
        .join("")}
    </div>
  `;
}

function renderMasterCardMeter(label, value, displayValue = null) {
  const shown = displayValue === null || displayValue === undefined ? percent(value) : displayValue;
  return `
    <div class="metric-meter">
      <span>${escapeHtml(label)}</span>
      <strong>${escapeHtml(String(shown))}</strong>
      ${renderProgressMeter(value)}
    </div>
  `;
}

function renderBeforeAfterBars(beforeValue, afterValue) {
  const before = clamp01(beforeValue);
  const after = clamp01(afterValue);
  const delta = after - before;
  const tone = delta >= 0 ? "good" : "bad";
  return `
    <div class="before-after-bars data-compare ${tone}">
      <div><em>投放前</em>${renderProgressMeter(before, percent(before), { tone: "before" })}</div>
      <div><em>当前</em>${renderProgressMeter(after, percent(after), { tone })}</div>
    </div>
  `;
}

function renderProcessSteps(items, options = {}) {
  const steps = asArray(items);
  const mode = options.mode ? ` ${escapeHtml(options.mode)}` : "";
  const interactive = options.interactive ? " is-interactive" : "";
  const compact = options.compact ? " compact" : "";
  if (!steps.length) return "";
  return steps
    .map((item, index) => {
      const tone = item.tone ? ` ${escapeHtml(item.tone)}` : "";
      const active = item.active || item.current ? " active" : "";
      const done = item.done ? " done" : "";
      const disabled = item.disabled ? " disabled" : "";
      const state = firstNonEmpty(item.state, item.stateText, item.status, item.done ? "已完成" : item.active ? "当前处理" : "");
      const body = firstNonEmpty(item.body, item.hint, item.detail, "");
      const title = firstNonEmpty(item.title, item.label, `步骤 ${index + 1}`);
      const explicitIndex = item.index !== undefined && item.index !== null
        ? item.index
        : item.count !== undefined && item.count !== null
          ? item.count
          : "";
      const indexText = explicitIndex !== ""
        ? String(explicitIndex)
        : String(index + 1).padStart(options.padIndex === false ? 1 : 2, "0");
      const attrs = [
        item.filter ? `data-master-filter="${escapeHtml(item.filter)}"` : "",
        item.action ? `data-loop-action="${escapeHtml(item.action)}"` : "",
        item.dataset ? item.dataset : "",
      ].filter(Boolean).join(" ");
      const tag = options.interactive || item.filter || item.action ? "button" : "article";
      const type = tag === "button" ? ' type="button"' : "";
      const disabledAttr = tag === "button" && item.disabled ? " disabled" : "";
      return `
        <${tag} class="process-step${mode}${interactive}${compact}${tone}${active}${done}${disabled}"${type}${disabledAttr} ${attrs} style="--step-delay:${index * 34}ms">
          <span class="process-step-index">${escapeHtml(String(indexText))}</span>
          <div class="process-step-main">
            <div class="process-step-head">
              <strong>${escapeHtml(title)}</strong>
              ${state ? `<em>${escapeHtml(shortText(state, options.stateLimit || 34))}</em>` : ""}
            </div>
            ${body ? `<p>${escapeHtml(shortText(body, options.bodyLimit || 92))}</p>` : ""}
          </div>
        </${tag}>
      `;
    })
    .join("");
}

function modeLabel(value) {
  const map = {
    Mock: "模拟模式",
    mock: "模拟模式",
    manual: "人工处理",
    bridge: "发布桥",
    api: "接口直连",
    browser: "浏览器自动化",
  };
  const key = String(value || "").trim();
  return map[key] || map[key.toLowerCase()] || key || "未配置";
}

function providerDisplayName(item) {
  const raw = String(item?.provider_name || item?.provider_id || "").trim();
  const key = raw.toLowerCase();
  const map = {
    "nvidia-build": "兼容模型",
    "template-only": "模板兜底",
    "本地 ollama": "本地模型",
    ollama: "本地模型",
  };
  return map[key] || raw || "未命名模型";
}

function modelDisplayName(item) {
  const raw = String(item?.model_name || item?.provider_type || "").trim();
  const key = raw.toLowerCase();
  const map = {
    "template-only": "模板兜底",
    "qwen2.5:7b": "通义本地模型",
    "minimaxai/minimax-m2.7": "兼容生成模型",
  };
  return map[key] || raw || providerTypeLabel(item?.provider_type || "openai-compatible");
}

function platformDisplayName(item) {
  const raw = String(item?.platform_name || item?.platform_id || item || "").trim();
  const key = raw.toLowerCase();
  const map = {
    "mock": "模拟发文",
    "mock 发文": "模拟发文",
    "sohu": "搜狐",
    "toutiao": "今日头条",
    "baijiahao": "百家号",
    "zhihu": "知乎",
    "wechat": "微信公众号",
    "netease": "网易",
    "sina": "新浪",
    "smzdm": "什么值得买",
    "uc": "UC",
    "doubao": "豆包",
    "qwen": "千问",
    "kimi": "Kimi",
  };
  return map[key] || raw || "未命名平台";
}

function templateDisplayName(value) {
  const raw = String(value || "").trim();
  const key = raw.toLowerCase();
  const map = {
    platform_rule: "平台规则模板",
    platform_account: "平台账号模板",
    "channel_type=platform_account": "平台账号渠道",
    default: "默认模板",
  };
  return map[key] || raw
    .replaceAll("platform_rule", "平台规则")
    .replaceAll("platform_account", "平台账号")
    .replaceAll("channel_type=", "渠道类型：")
    || "未指定模板";
}

function channelDisplayName(value) {
  const raw = String(value || "").trim();
  const key = raw.toLowerCase();
  const map = {
    "ops/channel_catalog.json": "媒介目录",
    platform_rule: "平台规则",
    platform_account: "平台账号",
    "channel_type=platform_account": "平台账号渠道",
    mock: "模拟发文",
    manual: "人工媒介",
    netease: "网易",
    sina: "新浪",
    smzdm: "什么值得买",
    uc: "UC",
    sohu: "搜狐",
    toutiao: "今日头条",
    baijiahao: "百家号",
    zhihu: "知乎",
    wechat: "微信公众号",
  };
  return map[key] || platformDisplayName(raw)
    .replaceAll("ops/channel_catalog.json", "媒介目录")
    .replaceAll("platform_rule", "平台规则")
    .replaceAll("platform_account", "平台账号")
    .replaceAll("channel_type=", "渠道类型：")
    || "未指定渠道";
}

function vendorDisplayName(value) {
  const raw = String(value || "").trim();
  const key = raw.toLowerCase();
  const map = {
    mock: "本地模拟",
    manual: "人工媒介",
    media: "媒介目录",
    local: "本地平台",
    platform: "平台方",
    netease: "网易",
    sina: "新浪",
    smzdm: "什么值得买",
    uc: "UC",
  };
  return map[key] || raw || "媒介";
}

function providerTypeLabel(value) {
  const map = {
    "openai-compatible": "兼容接口",
    openai: "OpenAI API",
    anthropic: "Anthropic API",
    gemini: "Gemini API",
    deepseek: "DeepSeek API",
    qwen: "通义千问 API",
    moonshot: "月之暗面 API",
    zhipu: "智谱 API",
    ollama: "本地模型",
    template: "模板驱动",
  };
  const key = String(value || "").trim();
  return map[key] || map[key.toLowerCase()] || key || "未配置";
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok || payload.ok === false) {
    throw new Error(payload.error || `请求失败：${response.status}`);
  }
  return payload;
}

async function postJson(url, payload) {
  return fetchJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json; charset=utf-8" },
    body: JSON.stringify(payload),
  });
}

function dbQuery() {
  return state.dbPath ? `db_path=${encodeURIComponent(state.dbPath)}` : "";
}

function timestampToken() {
  const date = new Date();
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
}

function dbDateTime(value) {
  const text = String(value || "").trim();
  if (!text) return "";
  const normalized = text.replace("T", " ");
  return normalized.length === 16 ? `${normalized}:00` : normalized;
}

function defaultOutputDir() {
  const root = (state.guide && state.guide.workspace_root) || "G:\\BDE\\GEO";
  return `${root}\\output\\ui_draft_${timestampToken()}`;
}

function selectedProject() {
  return state.snapshot?.project || {};
}

function publishConfirmStorageKey(projectId = selectedProject().project_id) {
  return projectId ? `geo.publish_confirmed.${projectId}` : "";
}

function readPublishConfirmed(projectId = selectedProject().project_id) {
  if (
    projectId
    && state.contentWorkspace
    && Object.prototype.hasOwnProperty.call(state.contentWorkspace, "publish_confirmation")
  ) {
    return Boolean(state.contentWorkspace.publish_confirmation?.confirmed);
  }
  const key = publishConfirmStorageKey(projectId);
  if (key) return window.localStorage?.getItem(key) === "1" || Boolean(intakeContentPlan().publish_confirmed);
  return Boolean($("#confirmPublish")?.checked || $("#contentPlanPublishConfirm")?.checked || intakeContentPlan().publish_confirmed);
}

function setPublishConfirmed(confirmed, projectId = selectedProject().project_id) {
  const isConfirmed = Boolean(confirmed);
  if ($("#contentPlanPublishConfirm")) $("#contentPlanPublishConfirm").checked = isConfirmed;
  if ($("#confirmPublish")) $("#confirmPublish").checked = isConfirmed;
  const key = publishConfirmStorageKey(projectId);
  if (key) {
    if (isConfirmed) window.localStorage?.setItem(key, "1");
    else window.localStorage?.removeItem(key);
  }
  return isConfirmed;
}

function selectedProjectPayload(extra = {}) {
  const project = selectedProject();
  const outputDir = project.output_dir || $("#runOutputDir")?.value || defaultOutputDir();
  return {
    db_path: state.dbPath,
    project_id: project.project_id,
    output_dir: outputDir,
    ...extra,
  };
}

function requireProject() {
  const project = selectedProject();
  if (!project.project_id) {
    throw new Error("请先选择一个项目。");
  }
  return project;
}

function ensureIntakeDefaults() {
  const intakeText = $("#intakeJson");
  if (intakeText && !intakeText.value.trim()) {
    intakeText.value = JSON.stringify(SAMPLE_INTAKE, null, 2);
  }
  const outputDir = $("#runOutputDir");
  if (outputDir && !outputDir.value.trim()) {
    outputDir.value = defaultOutputDir();
  }
  renderIntakePreview();
  renderContentPlanner();
}

function parseIntakeJson() {
  const raw = $("#intakeJson")?.value || "";
  if (!raw.trim()) {
    throw new Error("客户资料为空。");
  }
  return JSON.parse(raw);
}

function asArray(value) {
  return Array.isArray(value) ? value : [];
}

function multilineList(value) {
  return String(value || "")
    .split(/[\n,，、;；]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function lineList(value) {
  return String(value || "")
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function listFromJsonish(value) {
  if (Array.isArray(value)) return value.map((item) => String(item || "").trim()).filter(Boolean);
  const text = String(value || "").trim();
  if (!text) return [];
  try {
    const parsed = JSON.parse(text);
    if (Array.isArray(parsed)) return parsed.map((item) => String(item || "").trim()).filter(Boolean);
  } catch (_error) {
    // Fall through to line-based parsing for ordinary text fields.
  }
  return multilineList(text);
}

function firstNonEmpty(...values) {
  return values.map((item) => String(item || "").trim()).find(Boolean) || "";
}

function uniqueStrings(values) {
  const rows = [];
  const seen = new Set();
  (values || []).forEach((item) => {
    const text = String(item || "").trim();
    if (!text || seen.has(text)) return;
    rows.push(text);
    seen.add(text);
  });
  return rows;
}

function normalizePlanMedia(values) {
  return asArray(values)
    .map((item) => {
      if (item && typeof item === "object") {
        const id = String(item.platform_id || item.id || item.value || "").trim();
        const name = String(item.platform_name || item.name || item.label || id).trim();
        return { id: id || name, name: name || id };
      }
      const name = String(item || "").trim();
      return { id: name, name };
    })
    .filter((item) => item.id || item.name);
}

function listText(value, objectKey = "") {
  if (Array.isArray(value)) {
    return uniqueStrings(
      value.map((item) => {
        if (item && typeof item === "object") {
          return item[objectKey] || item.statement || item.keyword || item.name || item.value || "";
        }
        return item;
      }),
    ).join("\n");
  }
  return listFromJsonish(value).join("\n");
}

function formValue(id) {
  return $(`#${id}`)?.value.trim() || "";
}

function setFormValue(id, value) {
  const input = $(`#${id}`);
  if (input) input.value = value ?? "";
}

function numericFormValue(id) {
  const text = formValue(id);
  return text ? Number(text) : "";
}

function validateIntake(payload) {
  const errors = [];
  const warnings = [];
  const required = [
    ["customer_name", "客户名称"],
    ["project_name", "项目名称"],
    ["brand_name", "品牌名称"],
    ["product_or_service", "产品或服务"],
    ["company_entity", "公司主体"],
  ];

  required.forEach(([key, label]) => {
    if (!String(payload[key] || "").trim()) {
      errors.push(`缺少${label}`);
    }
  });

  const keywords = asArray(payload.core_keywords).filter(Boolean);
  const platforms = asArray(payload.target_platforms).filter(Boolean);
  const facts = asArray(payload.brand_facts).filter(Boolean);
  const plan = payload.content_plan && typeof payload.content_plan === "object" ? payload.content_plan : {};
  const plannedMedia = normalizePlanMedia(plan.media_platforms || []);
  const maxArticleTasks = Number($("#maxArticleTasks")?.value || 0);
  const channelsPerKeyword = Number($("#channelsPerKeyword")?.value || 0);
  const estimatedArticles = Math.min(
    Math.max(keywords.length * Math.max(channelsPerKeyword, 1), 0),
    Math.max(maxArticleTasks, 1),
  );

  if (!keywords.length) errors.push("至少需要 1 个核心词");
  if (keywords.length > 10) warnings.push("核心词超过 10 个，建议拆成多个项目，否则方向会散。");
  if (!platforms.length) warnings.push("未填写目标平台，系统会使用默认平台。");
  if (plan.default_template_id || plan.default_template_name) warnings.push(`本轮默认模板：${plan.default_template_name || plan.default_template_id}。`);
  if (plannedMedia.length) warnings.push(`本轮媒介：${plannedMedia.map((item) => item.name).join("、")}。`);
  if (facts.length < 3) warnings.push("品牌事实少于 3 条，生成内容会更容易空泛。");
  if (estimatedArticles < keywords.length) warnings.push("最多生成文章数小于核心词数量，部分核心词可能不会生成文章。");
  if (!$("#skipOllama")?.checked && state.systemStatus?.model && !state.systemStatus.model.online_configured) {
    warnings.push("尚未配置可用的线上文章生成 API；当前不能执行真实文章生成。");
  }

  return {
    errors,
    warnings,
    keywords,
    platforms,
    facts,
    estimatedArticles,
  };
}

function renderIntakePreview() {
  const box = $("#intakePreview");
  if (!box) return;
  let payload;
  try {
    payload = parseIntakeJson();
  } catch (error) {
    box.innerHTML = `
      <div class="preview-head bad">结构化资料未通过</div>
      <p>${escapeHtml(error.message)}</p>
    `;
    return;
  }

  const result = validateIntake(payload);
  const plan = payload.content_plan && typeof payload.content_plan === "object" ? payload.content_plan : {};
  const plannedMedia = normalizePlanMedia(plan.media_platforms || []);
  const stateClass = result.errors.length ? "bad" : result.warnings.length ? "warn" : "good";
  const stateText = result.errors.length ? "不能运行" : result.warnings.length ? "可运行但需注意" : "可以运行";
  const issueRows = [...result.errors, ...result.warnings]
    .map((item) => `<li>${escapeHtml(item)}</li>`)
    .join("");

  box.innerHTML = `
    <div class="preview-head ${stateClass}">${escapeHtml(stateText)}</div>
    <div class="preview-grid">
      <div><span>客户</span><strong>${escapeHtml(payload.customer_name || "-")}</strong></div>
      <div><span>品牌</span><strong>${escapeHtml(payload.brand_name || "-")}</strong></div>
      <div><span>核心词</span><strong>${result.keywords.length}</strong></div>
      <div><span>预计文章</span><strong>${result.estimatedArticles}</strong></div>
      <div><span>目标平台</span><strong>${escapeHtml(result.platforms.join("、") || "默认")}</strong></div>
      <div><span>品牌事实</span><strong>${result.facts.length}</strong></div>
      <div><span>默认模板</span><strong>${escapeHtml(plan.default_template_name || plan.default_template_id || "自动匹配")}</strong></div>
      <div><span>媒介</span><strong>${escapeHtml(plannedMedia.map((item) => item.name).join("、") || "未选择")}</strong></div>
    </div>
    ${issueRows ? `<ul class="issue-list">${issueRows}</ul>` : "<p>字段完整，适合先跑一轮到发文前。</p>"}
  `;
}

async function loadDbCandidates() {
  const payload = await fetchJson("/api/db-candidates");
  const select = $("#dbSelect");
  const preferredDbPath = state.dbPath || "";
  select.innerHTML = "";

  const defaultOption = document.createElement("option");
  defaultOption.value = payload.default_db_path;
  defaultOption.textContent = `默认：${payload.default_db_path}`;
  select.appendChild(defaultOption);

  payload.candidates.forEach((item) => {
    const option = document.createElement("option");
    option.value = item.path;
    option.textContent = `${item.updated_at} · ${item.path}`;
    select.appendChild(option);
  });

  if (preferredDbPath && !Array.from(select.options).some((option) => option.value === preferredDbPath)) {
    const option = document.createElement("option");
    option.value = preferredDbPath;
    option.textContent = `当前：${preferredDbPath}`;
    select.appendChild(option);
  }
  if (preferredDbPath) {
    select.value = preferredDbPath;
  }
  state.dbPath = select.value || payload.default_db_path;
  $("#dbPath").value = state.dbPath;
}

async function loadProjects() {
  $("#dbLabel").textContent = "项目工作区";
  const query = dbQuery();
  const payload = await fetchJson(`/api/projects${query ? `?${query}` : ""}`);
  state.projects = payload.projects || [];
  renderProjects();

  if (!state.projects.length) {
    state.selectedProjectId = "";
    state.snapshot = null;
    state.selectedArticle = null;
    state.companyWorkspace = null;
    state.companyKnowledge = null;
    state.contentWorkspace = null;
    state.deliveryWorkspace = null;
    renderEmpty();
    return;
  }

  if (!state.selectedProjectId || !state.projects.some((item) => item.project_id === state.selectedProjectId)) {
    state.selectedProjectId = state.projects[0].project_id;
  }
  await loadSnapshot(state.selectedProjectId);
}

async function loadSnapshot(projectId) {
  const companyChanged = state.selectedProjectId !== projectId;
  state.selectedProjectId = projectId;
  if (companyChanged) {
    state.knowledgeMode = "read";
    state.knowledgeSection = "company";
  }
  const query = `${dbQuery()}&project_id=${encodeURIComponent(projectId)}`.replace(/^&/, "");
  const payload = await fetchJson(`/api/project-snapshot?${query}`);
  state.snapshot = payload.snapshot;
  state.companyDraftMode = false;
  state.selectedArticle = (state.snapshot.article_tasks || [])[0] || null;
  await loadWorkspaces();
  renderAll();
}

async function loadWorkspaces() {
  if (!state.selectedProjectId) {
    state.companyWorkspace = null;
    state.contentWorkspace = null;
    state.deliveryWorkspace = null;
    return;
  }
  const query = `${dbQuery()}&project_id=${encodeURIComponent(state.selectedProjectId)}`.replace(/^&/, "");
  const [companyPayload, contentPayload, deliveryPayload, knowledgePayload] = await Promise.all([
    fetchJson(`/api/company-workspace?${query}`),
    fetchJson(`/api/content-workspace?${query}`),
    fetchJson(`/api/delivery-workspace?${query}`),
    fetchJson(`/api/company-knowledge?${query}`),
  ]);
  state.companyWorkspace = companyPayload.workspace || null;
  state.companyKnowledge = knowledgePayload.knowledge || null;
  state.contentWorkspace = contentPayload.workspace || null;
  state.deliveryWorkspace = deliveryPayload.workspace || null;
}

async function loadGuide() {
  state.guide = await fetchJson("/api/runtime-guide");
  ensureIntakeDefaults();
  renderGuide();
}

async function loadSystemStatus() {
  const systemQuery = dbQuery();
  state.systemStatus = await fetchJson(`/api/system-status${systemQuery ? `?${systemQuery}` : ""}`);
  const jobParams = [];
  if (state.dbPath) jobParams.push(`db_path=${encodeURIComponent(state.dbPath)}`);
  jobParams.push("job_name=serve-due-schedule-runner");
  jobParams.push("limit=8");
  try {
    const jobPayload = await fetchJson(`/api/job-runs?${jobParams.join("&")}`);
    state.jobRuns = jobPayload.job_runs || [];
  } catch (_error) {
    state.jobRuns = [];
  }
  const errorParams = [];
  if (state.dbPath) errorParams.push(`db_path=${encodeURIComponent(state.dbPath)}`);
  errorParams.push("status=open");
  errorParams.push("limit=12");
  try {
    const errorPayload = await fetchJson(`/api/task-errors?${errorParams.join("&")}`);
    state.taskErrors = errorPayload.task_errors || [];
  } catch (_error) {
    state.taskErrors = [];
  }
  const eventParams = [];
  if (state.dbPath) eventParams.push(`db_path=${encodeURIComponent(state.dbPath)}`);
  eventParams.push("limit=24");
  try {
    const eventPayload = await fetchJson(`/api/task-state-events?${eventParams.join("&")}`);
    state.taskStateEvents = eventPayload.events || [];
  } catch (_error) {
    state.taskStateEvents = [];
  }
  renderSystemStatus();
  renderMasterWorkspace();
  renderContentFlow();
  renderContentCommandPanel();
  renderPostPublishControl();
  renderDeliveryWorkspace();
  renderSettingsRunnerJobs();
  renderTaskErrorQueue();
  renderTaskStateTimeline();
}

async function loadSettings() {
  const query = dbQuery();
  const payload = await fetchJson(`/api/settings${query ? `?${query}` : ""}`);
  state.settings = payload;
  renderSettings();
  renderContentPlanner();
  renderContentCommandPanel();
  renderMasterWorkspace();
  return payload;
}

async function loadCompanyIndex() {
  const params = [];
  if (state.dbPath) params.push(`db_path=${encodeURIComponent(state.dbPath)}`);
  if (state.companySearch) params.push(`q=${encodeURIComponent(state.companySearch)}`);
  const payload = await fetchJson(`/api/company-index${params.length ? `?${params.join("&")}` : ""}`);
  state.companyItems = payload.items || [];
  state.companyIndexLoaded = true;
  renderProjects();
  renderMasterWorkspace();
  return payload;
}

async function loadExposureSessions() {
  const query = dbQuery();
  const payload = await fetchJson(`/api/exposure-sessions${query ? `?${query}` : ""}`);
  state.exposureSessions = payload.sessions || [];
  if (
    state.selectedExposureSessionId &&
    state.exposureSessions.some((item) => item.session_id === state.selectedExposureSessionId)
  ) {
    await loadExposureSession(state.selectedExposureSessionId);
    return;
  }
  state.selectedExposureSessionId = state.exposureSessions[0]?.session_id || "";
    if (state.selectedExposureSessionId) {
      await loadExposureSession(state.selectedExposureSessionId);
      renderMasterWorkspace();
      return;
    }
    state.exposureSession = null;
    renderExposure();
    renderMasterWorkspace();
  }

async function loadExposureSession(sessionId) {
  state.selectedExposureSessionId = sessionId || "";
  if (!state.selectedExposureSessionId) {
    state.exposureSession = null;
    renderExposure();
    renderMasterWorkspace();
    return;
  }
  const query = `${dbQuery()}&session_id=${encodeURIComponent(state.selectedExposureSessionId)}`.replace(/^&/, "");
  const payload = await fetchJson(`/api/exposure-session?${query}`);
  state.exposureSession = payload.session;
  renderExposure();
  renderMasterWorkspace();
}

function scheduleCompanySearch() {
  window.clearTimeout(companySearchTimer);
  companySearchTimer = window.setTimeout(() => {
    loadCompanyIndex().catch(handleError);
  }, 180);
}

function compactCompanyItems(items) {
  const sorted = items.filter((item) => item.kind !== "exposure");
  const seenProjects = new Set();
  const seenCompanies = new Set();
  const compact = [];
  sorted.forEach((item) => {
    const title = String(item.title || item.company_name || item.brand_name || "未命名公司").trim();
    const projectKey = String(item.project_id || "").trim();
    const companyKey = `${title}|${item.brand_name || ""}`.toLowerCase();
    if (projectKey && seenProjects.has(projectKey)) return;
    if (seenCompanies.has(companyKey)) return;
    if (projectKey) seenProjects.add(projectKey);
    seenCompanies.add(companyKey);
    compact.push({ ...item, title });
  });
  return compact;
}

function renderProjects() {
  const list = $("#projectList");
  const fallbackItems = state.projects.map((project) => {
      const rollup = project.rollup || {};
      return {
        kind: "project",
        id: project.project_id,
        project_id: project.project_id,
        session_id: "",
        title: project.company_name || project.customer_name || project.brand_name || project.project_name,
        subtitle: `${project.brand_name || project.product_or_service || "项目"} · ${project.updated_at || project.created_at || "-"}`,
        product_name: project.product_or_service,
        brand_name: project.brand_name,
        status: rollup.delivery_status || project.status,
        updated_at: project.updated_at || project.created_at,
        metric: rollup.overall_visibility,
      };
    });
  const items = compactCompanyItems(state.companyIndexLoaded ? state.companyItems : fallbackItems);

  if (!items.length) {
    list.innerHTML = '<div class="project-empty">暂无公司记录</div>';
    return;
  }

  list.innerHTML = items
    .map((item) => {
      const isExposure = item.kind === "exposure";
      const active = isExposure
        ? item.session_id === state.selectedExposureSessionId
        : item.project_id === state.selectedProjectId;
      const status = item.status || (isExposure ? "待采集" : "待运行");
      return `
        <button
          class="project-item${active ? " active" : ""}"
          type="button"
          data-company-kind="${escapeHtml(item.kind)}"
          data-project-id="${escapeHtml(item.project_id || "")}"
          data-session-id="${escapeHtml(item.session_id || "")}"
        >
          <span class="project-state ${toneForText(status)}"></span>
          <span class="project-item-top">
            <strong>${escapeHtml(item.title || "未命名公司")}</strong>
          </span>
          <small>${escapeHtml(status)}</small>
        </button>
      `;
    })
    .join("");

  const meta = $("#companyListMeta");
  if (meta) {
    const queryText = state.companySearch ? ` · ${state.companySearch}` : "";
    meta.textContent = `${items.length} 家公司${queryText}`;
  }

  list.querySelectorAll("[data-company-kind]").forEach((button) => {
    button.addEventListener("click", () => selectCompanyItem(button).catch(handleError));
  });
}

async function selectCompanyItem(button) {
  const kind = button.dataset.companyKind;
  const projectId = button.dataset.projectId || "";
  const sessionId = button.dataset.sessionId || "";
  if (kind === "exposure" && sessionId) {
    if (projectId) {
      try {
        await loadSnapshot(projectId);
      } catch (_error) {
        // Exposure sessions can outlive their source project; keep the exposure flow usable.
      }
    }
    await loadExposureSession(sessionId);
    activateView("delivery");
    renderProjects();
    return;
  }
  if (projectId) {
    await loadSnapshot(projectId);
    activateView("company");
    renderProjects();
  }
}

function masterProjectRows() {
  const buckets = new Map();
  state.projects.forEach((project) => {
    const rollup = project.rollup || {};
    const exposureSession = state.exposureSessions
      .filter((item) => item.source_project_id === project.project_id)
      .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0];
    const companyName = firstNonEmpty(project.company_name, project.customer_name, project.brand_name, project.project_name, "未命名公司");
    const metKeywords = Number(rollup.met_keywords || 0);
    const totalKeywords = Number(rollup.total_keywords || 0);
    const publishedCount = Number(rollup.published_count || 0);
    const publishCount = Number(rollup.publish_count || 0);
    const indexedCount = Number(rollup.indexed_count || 0);
    const exposureRate = exposureSession ? Number(exposureSession.exposure_rate || 0) : Number(rollup.overall_visibility || 0);
    const mentionRate = Number(rollup.average_mention || 0);
    const baselineReady = Boolean(exposureSession);
    const row = {
      projectId: project.project_id,
      companyName,
      brandName: project.brand_name || "",
      productName: project.product_or_service || "",
      deliveryStatus: rollup.delivery_status || project.status || "待开始",
      stage: masterWorkflowStage(project, exposureSession),
      baselineReady,
      baselineStatus: baselineReady ? "已建立" : "未建立",
      overallVisibility: Number(rollup.overall_visibility || 0),
      exposureRate,
      mentionRate,
      metKeywords,
      totalKeywords,
      publishedCount,
      publishCount,
      indexedCount,
      pendingPublishCount: Number(rollup.pending_publish_count || 0),
      publishFailedCount: Number(rollup.publish_failed_count || 0),
      latestDetectionAt: rollup.latest_detection_at || "",
      latestDetectionBatch: rollup.latest_detection_batch || "",
      latestPublishedAt: rollup.latest_published_at || "",
      nextAction: masterNextAction(project, exposureSession),
      dueScheduleItems: asArray(project.due_schedule_items),
      dueScheduleCount: Number(project.due_schedule_count || 0),
      riskTags: masterRiskTags(project, exposureSession),
      trendPoints: masterTrendPoints(project, exposureSession),
      exposureSession,
      platformVisibility: project.platform_visibility || {},
      targetPlatforms: asArray(project.target_platforms),
      rollup,
    };
    const companyKey = `${companyName}|${row.productName}`.toLowerCase();
    const previous = buckets.get(companyKey);
    if (!previous) {
      buckets.set(companyKey, row);
      return;
    }
    const previousScore = previous.overallVisibility + previous.publishedCount + previous.metKeywords + (previous.baselineReady ? 1 : 0);
    const currentScore = row.overallVisibility + row.publishedCount + row.metKeywords + (row.baselineReady ? 1 : 0);
    if (currentScore >= previousScore) {
      buckets.set(companyKey, row);
    }
  });
  return Array.from(buckets.values()).sort((left, right) => right.overallVisibility - left.overallVisibility);
}

function overviewScopedRows(rows) {
  if (state.overviewCompany === "all") return rows;
  return rows.filter((row) => row.projectId === state.overviewCompany);
}

function overviewStatusGroup(row) {
  const status = String(row.deliveryStatus || "");
  if (/已交付|达标/.test(status)) return "已交付";
  if (/交付|检测|优化|发布中|待补发/.test(status)) return "交付中";
  return "待开始";
}

function overviewRate(indexed, published) {
  return published > 0 ? indexed / published : null;
}

function overviewSeries(rows) {
  const ordered = [...rows].sort((left, right) => {
    const leftDate = String(left.latestPublishedAt || left.latestDetectionAt || "");
    const rightDate = String(right.latestPublishedAt || right.latestDetectionAt || "");
    return leftDate.localeCompare(rightDate) || left.companyName.localeCompare(right.companyName);
  });
  let publishedTotal = 0;
  let indexedTotal = 0;
  const labels = [];
  const published = [];
  const indexed = [];
  ordered.forEach((row, index) => {
    publishedTotal += row.publishedCount;
    indexedTotal += row.indexedCount;
    labels.push(shortText(row.companyName || `项目 ${index + 1}`, 10));
    published.push(publishedTotal);
    indexed.push(indexedTotal);
  });
  if (!ordered.length) {
    return { labels: ["暂无数据"], published: [0], indexed: [0], publishedTotal: 0, indexedTotal: 0 };
  }
  return { labels, published, indexed, publishedTotal, indexedTotal };
}

function overviewLineChart(series) {
  const width = 760;
  const height = 238;
  const left = 42;
  const right = 16;
  const top = 16;
  const bottom = 38;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const maxValue = Math.max(...series.published, ...series.indexed, 1);
  const pointPath = (values) => values
    .map((value, index) => {
      const x = left + (series.labels.length === 1 ? chartWidth / 2 : (index / (series.labels.length - 1)) * chartWidth);
      const y = top + chartHeight - (Number(value || 0) / maxValue) * chartHeight;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const grid = [0, 0.5, 1].map((ratio) => {
    const y = top + chartHeight - ratio * chartHeight;
    const label = Math.round(maxValue * ratio);
    return `<line x1="${left}" y1="${y}" x2="${width - right}" y2="${y}" class="chart-grid-line" /><text x="${left - 10}" y="${y + 4}" text-anchor="end" class="chart-axis-label">${label}</text>`;
  }).join("");
  const xLabels = series.labels.map((label, index) => {
    const x = left + (series.labels.length === 1 ? chartWidth / 2 : (index / (series.labels.length - 1)) * chartWidth);
    return `<text x="${x}" y="${height - 12}" text-anchor="middle" class="chart-axis-label">${escapeHtml(shortText(label, 8))}</text>`;
  }).join("");
  return `
    <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
      ${grid}
      <polyline points="${pointPath(series.published)}" class="chart-line chart-line-published" />
      <polyline points="${pointPath(series.indexed)}" class="chart-line chart-line-indexed" />
      ${xLabels}
    </svg>
  `;
}

function renderProductOverview(rows = masterProjectRows()) {
  const overview = $("#overviewKpis");
  if (!overview) return;
  const scopedRows = overviewScopedRows(rows);
  const totalPublished = scopedRows.reduce((sum, row) => sum + row.publishedCount, 0);
  const totalIndexed = scopedRows.reduce((sum, row) => sum + row.indexedCount, 0);
  const totalPending = scopedRows.reduce((sum, row) => sum + row.pendingPublishCount, 0);
  const delivered = scopedRows.filter((row) => overviewStatusGroup(row) === "已交付").length;
  const delivering = scopedRows.filter((row) => overviewStatusGroup(row) === "交付中").length;
  const dueScheduleCount = rows.reduce((sum, row) => sum + Number(row.dueScheduleCount || 0), 0);
  const taskErrorsCount = (state.taskErrors || []).length;
  const pendingActionsCount = dueScheduleCount + taskErrorsCount + scopedRows.filter((row) => row.riskTags.length > 0).length;
  const indexRate = overviewRate(totalIndexed, totalPublished);
  const series = overviewSeries(scopedRows);
  const rangeLabel = state.overviewRange === "365" ? "近一年" : state.overviewRange === "90" ? "近 90 天" : "近 30 天";

  // 1. Primary Toolbar Controls
  const primaryBtn = $("#overviewPrimaryBtn");
  if (primaryBtn) {
    if (scopedRows.length === 0) {
      primaryBtn.textContent = "新建交付项目";
      primaryBtn.onclick = () => {
        activateView("company");
        setCompanyFormDefaults({ draftMode: true });
        $("#companyFormCompanyName")?.focus();
        showToast("请录入新公司");
      };
    } else {
      primaryBtn.textContent = "开始今日批处理";
      primaryBtn.onclick = () => {
        runDueScheduleItemsNow()
          .then(() => {
            showToast("今日批处理及到期计划已触发");
          })
          .catch((err) => {
            const firstPendingRow = scopedRows.find((r) => r.riskTags.length > 0) || scopedRows[0];
            if (firstPendingRow) {
              masterSelectProject(firstPendingRow.projectId, "company");
            } else {
              handleError(err);
            }
          });
      };
    }
  }

  const refreshBtn = $("#overviewRefreshBtn");
  if (refreshBtn && !refreshBtn.dataset.bound) {
    refreshBtn.dataset.bound = "true";
    refreshBtn.onclick = () => {
      Promise.all([loadProjects(), loadSystemStatus(), loadCompanyIndex(), loadExposureSessions()])
        .then(() => showToast("总览数据已刷新"))
        .catch(handleError);
    };
  }

  const rangeSelect = $("#overviewRangeSelect");
  if (rangeSelect && !rangeSelect.dataset.bound) {
    rangeSelect.dataset.bound = "true";
    rangeSelect.value = state.overviewRange || "30";
    rangeSelect.onchange = (e) => {
      state.overviewRange = e.target.value;
      renderProductOverview();
    };
  }

  const companySelect = $("#overviewCompanySelect");
  if (companySelect) {
    const current = state.overviewCompany;
    companySelect.innerHTML = [
      '<option value="all">全部公司</option>',
      ...rows.map((row) => `<option value="${escapeHtml(row.projectId)}">${escapeHtml(row.companyName)}</option>`),
    ].join("");
    companySelect.value = rows.some((row) => row.projectId === current) ? current : "all";
    if (companySelect.value !== current) state.overviewCompany = "all";
    if (!companySelect.dataset.bound) {
      companySelect.dataset.bound = "true";
      companySelect.onchange = (e) => {
        state.overviewCompany = e.target.value;
        renderProductOverview();
      };
    }
  }

  // 2. Strict 4 Operational KPIs Strip
  overview.innerHTML = [
    { label: "公司总数", value: scopedRows.length, detail: "当前交付池", tone: "neutral" },
    { label: "正在交付", value: delivering, detail: "发布/检测/优化中", tone: delivering ? "amber" : "neutral" },
    { label: "已交付", value: delivered, detail: "达标或已交付", tone: delivered ? "green" : "neutral" },
    { label: "待处理事项", value: pendingActionsCount, detail: dueScheduleCount ? `${dueScheduleCount} 个到期计划` : taskErrorsCount ? `${taskErrorsCount} 异常待查` : "常规待办", tone: pendingActionsCount ? "amber" : "neutral" },
  ].map((item) => `
    <div class="overview-kpi ${escapeHtml(item.tone)}">
      <span>${escapeHtml(item.label)}</span>
      <strong>${escapeHtml(String(item.value))}</strong>
      <small>${escapeHtml(item.detail)}</small>
    </div>
  `).join("");

  // 3. Publishing & Indexing Trend Chart
  const trendChart = $("#overviewTrendChart");
  if (trendChart) trendChart.innerHTML = overviewLineChart(series);
  const trendSummary = $("#overviewTrendSummary");
  if (trendSummary) {
    trendSummary.innerHTML = `
      <span><b>${escapeHtml(String(series.publishedTotal))}</b> 成功发布</span>
      <span><b>${escapeHtml(String(series.indexedTotal))}</b> 已收录</span>
      <span><b>${indexRate === null ? "-" : percent(indexRate)}</b> 整体收录率</span>
      <small>（按${escapeHtml(rangeLabel)}项目真实发布及任务回执计算）</small>
    `;
  }

  // 4. Delivery Status Distribution Donut
  const statusCounts = [
    { label: "已交付", count: delivered, color: "#2b7a61" },
    { label: "交付中", count: delivering, color: "#c7852a" },
    { label: "待开始", count: Math.max(scopedRows.length - delivered - delivering, 0), color: "#c7cdd1" },
  ];
  const donut = $("#overviewDeliveryDonut");
  const legend = $("#overviewDeliveryLegend");
  if (donut) {
    let cursor = 0;
    const parts = statusCounts.map((item) => {
      const slice = scopedRows.length ? (item.count / scopedRows.length) * 360 : 0;
      const start = cursor;
      cursor += slice;
      return `${item.color} ${start}deg ${cursor}deg`;
    }).join(", ");
    donut.style.setProperty("--donut", parts || "#e4e7e9 0deg 360deg");
    donut.innerHTML = `<div class="donut-center"><strong>${escapeHtml(String(scopedRows.length))}</strong><span>公司</span></div>`;
  }
  if (legend) {
    legend.innerHTML = statusCounts.map((item) => `<span><i style="--legend-color:${item.color}"></i>${escapeHtml(item.label)} <b>${item.count}</b></span>`).join("");
  }

  // 5. High-Density Company Delivery Detail Table (10 Columns)
  const tableBox = $("#overviewCompanyTable");
  if (tableBox) {
    const tableRows = [...scopedRows].sort((left, right) => right.overallVisibility - left.overallVisibility);
    tableBox.innerHTML = `
      <thead>
        <tr>
          <th>公司名称</th>
          <th>交付状态与门禁</th>
          <th>Before 基线</th>
          <th>当前曝光率</th>
          <th>品牌提及率</th>
          <th>已发布数</th>
          <th>已收录数与收录率</th>
          <th>最近检测</th>
          <th>下一步动作</th>
          <th>风险状态与阻断原因</th>
        </tr>
      </thead>
      <tbody>
        ${tableRows.length ? tableRows.map((row) => {
          const rate = overviewRate(row.indexedCount, row.publishedCount);
          const beforeVal = row.exposureSession?.planned_exposure_rate != null
            ? percent(row.exposureSession.planned_exposure_rate)
            : row.baselineReady ? "基线已建立" : "基线未建立";
          const beforeTone = row.baselineReady ? "good" : "warn";

          // Gate status badge determination
          let gateBadgeClass = "good";
          let gateLabel = "🟢 正常推进";
          if (row.publishFailedCount > 0 || row.riskTags.some((t) => /门禁|失败|断链/.test(t))) {
            gateBadgeClass = "bad";
            gateLabel = "🔴 门禁阻断";
          } else if (row.riskTags.some((t) => /质检|待补发|低曝光/.test(t))) {
            gateBadgeClass = "warn";
            gateLabel = "🟡 质检扣留";
          } else if (/已交付|达标/.test(row.deliveryStatus)) {
            gateBadgeClass = "good";
            gateLabel = "🟢 已达标";
          }

          // Evidence level badge determination (real / simulated / mock)
          const isMock = Boolean(state.systemStatus?.publish_runtime?.mode === "mock");
          const isRealEvidence = Boolean(row.indexedCount > 0 || row.latestDetectionAt);
          const evidenceTag = isMock ? '<span class="pill warn">mock</span>' : isRealEvidence ? '<span class="pill good">real</span>' : '<span class="pill">simulated</span>';

          const riskText = row.riskTags.length > 0 ? row.riskTags.join(" · ") : "无显式风险";
          const riskTone = row.riskTags.length > 0 ? (row.publishFailedCount > 0 ? "bad" : "warn") : "good";

          return `<tr data-overview-company="${escapeHtml(row.projectId)}">
            <td>
              <button class="overview-company-link" type="button" data-overview-open-company="${escapeHtml(row.projectId)}">
                <strong>${escapeHtml(row.companyName)}</strong>
                <small>${escapeHtml(firstNonEmpty(row.productName, row.brandName, "未填写产品"))}</small>
              </button>
            </td>
            <td>
              <span class="label-hint">状态与门禁：</span>
              <div class="overview-gate-cell">
                ${badge(row.deliveryStatus)}
                <span class="pill ${gateBadgeClass}">${gateLabel}</span>
                ${evidenceTag}
              </div>
            </td>
            <td>
              <span class="label-hint">Before 基线：</span>
              <span class="pill ${beforeTone}">${escapeHtml(beforeVal)}</span>
            </td>
            <td>
              <span class="label-hint">当前曝光率：</span>
              <strong class="overview-exposure-value">${percent(row.overallVisibility)}</strong>
            </td>
            <td>
              <span class="label-hint">品牌提及率：</span>
              <span>${percent(row.mentionRate)}</span>
            </td>
            <td>
              <span class="label-hint">已发布数：</span>
              <span>${row.publishedCount} / ${row.publishCount}</span>
            </td>
            <td>
              <span class="label-hint">已收录与率：</span>
              <span>${row.indexedCount} (${rate === null ? "-" : percent(rate)})</span>
            </td>
            <td>
              <span class="label-hint">最近检测：</span>
              <small>${escapeHtml(row.latestDetectionAt || "未检测")}</small>
            </td>
            <td>
              <span class="label-hint">下一步：</span>
              <button class="ghost overview-action-btn" type="button" data-overview-action-company="${escapeHtml(row.projectId)}">
                ${escapeHtml(row.nextAction)}
              </button>
            </td>
            <td>
              <span class="label-hint">风险及原因：</span>
              <span class="overview-risk-cell ${riskTone}">${escapeHtml(riskText)}</span>
            </td>
          </tr>`;
        }).join("") : '<tr><td colspan="10" class="overview-empty-cell">暂无交付公司。点击“新建交付项目”录入第一家公司。</td></tr>'}
      </tbody>
    `;

    tableBox.querySelectorAll("[data-overview-open-company]").forEach((button) => {
      button.addEventListener("click", () => masterSelectProject(button.dataset.overviewOpenCompany, "company"));
    });
    tableBox.querySelectorAll("[data-overview-action-company]").forEach((button) => {
      button.addEventListener("click", () => masterSelectProject(button.dataset.overviewActionCompany, "delivery"));
    });
  }

  // 6. Platform Performance Breakdown Matrix (Dynamic platform names from API data)
  const platformStats = new Map();
  scopedRows.forEach((row) => {
    const names = uniqueStrings([...Object.keys(row.platformVisibility || {}), ...row.targetPlatforms]);
    names.forEach((name) => {
      const key = String(name || "").trim();
      if (!key) return;
      const current = platformStats.get(key) || { name: key, total: 0, visible: 0, coverage: 0 };
      const value = Number((row.platformVisibility || {})[key] || 0);
      current.total += value;
      current.visible += value > 0 ? 1 : 0;
      current.coverage += 1;
      platformStats.set(key, current);
    });
  });
  const platformRows = Array.from(platformStats.values()).sort((left, right) => right.total - left.total).slice(0, 6);
  const platformBox = $("#overviewPlatformBars");
  if (platformBox) {
    const maxPlatform = Math.max(...platformRows.map((item) => item.total / Math.max(item.visible, 1)), 1);
    platformBox.innerHTML = platformRows.length ? platformRows.map((item) => {
      const exposure = item.total / Math.max(item.visible, 1);
      const coverageText = item.visible ? `${item.visible} 家公司有检测数据` : "待检测数据";
      return `<div class="platform-bar-row">
        <div class="platform-bar-head"><strong>${escapeHtml(platformDisplayName({ platform_name: item.name }))}</strong><span>${item.visible ? percent(exposure) : "-"}</span></div>
        <div class="platform-bar-track"><i style="--platform-width:${Math.round((exposure / maxPlatform) * 100)}%"></i></div>
        <small>${escapeHtml(coverageText)}</small>
      </div>`;
    }).join("") : '<div class="overview-empty-state">暂无平台检测数据。完成 GEO 监测后将在此自动展示。</div>';
  }

  // 7. Today's Action Queue (Real task errors & pending actions)
  const taskErrors = state.taskErrors || [];
  const actionItems = [];
  taskErrors.forEach((err) => {
    actionItems.push({
      title: err.job_name || err.error_code || "生产任务异常",
      detail: `${err.error_message || "任务在后台中断"} (项目 ID: ${err.project_id || "-"})`,
      tone: "bad",
      projectId: err.project_id || "",
      targetView: "settings",
    });
  });
  scopedRows.forEach((row) => {
    if (row.riskTags.length > 0) {
      actionItems.push({
        title: row.companyName,
        detail: `${row.riskTags.join(" · ")} → ${row.nextAction}`,
        tone: row.publishFailedCount > 0 ? "bad" : "warn",
        projectId: row.projectId,
        targetView: "delivery",
      });
    }
  });

  const pendingBox = $("#overviewPendingActions");
  if (pendingBox) {
    pendingBox.innerHTML = actionItems.length
      ? actionItems.slice(0, 6).map((item) => `
          <button class="overview-pending-item ${escapeHtml(item.tone)}" type="button" data-overview-action-project="${escapeHtml(item.projectId)}" data-target-view="${escapeHtml(item.targetView)}">
            <span class="overview-action-dot ${escapeHtml(item.tone)}"></span>
            <span>
              <strong>${escapeHtml(item.title)}</strong>
              <small>${escapeHtml(item.detail)}</small>
            </span>
            <svg class="icon"><use href="#icon-arrow"></use></svg>
          </button>
        `).join("")
      : '<div class="overview-empty-state">当前没有需要立即处理的异常或风险事项。</div>';

    pendingBox.querySelectorAll("[data-overview-action-project]").forEach((button) => {
      button.addEventListener("click", () => {
        const projectId = button.dataset.overviewActionProject;
        const targetView = button.dataset.targetView || "delivery";
        if (projectId) {
          masterSelectProject(projectId, targetView);
        } else {
          activateView(targetView);
        }
      });
    });
  }

  // 8. System Status & Health Summary
  const healthBox = $("#overviewHealthSummary");
  if (healthBox) {
    const status = state.systemStatus || {};
    const checks = [
      ["本地服务 API", status.local_api?.ok, status.local_api?.url || "ThreadingHTTPServer 运行中"],
      ["线上模型 API", status.model?.online_configured, status.model?.online_configured ? `${status.model.online_provider_count || 0} 个接口可用` : "未配置线上模型"],
      ["无痕检测环境", status.detection_environment?.ok, status.detection_environment?.message || "检测环境良好"],
      ["计划调度 Runner", status.scheduler?.ok, status.scheduler?.has_runs ? "调度任务正常执行" : "尚未运行调度"],
    ];
    healthBox.innerHTML = checks.map(([label, ok, body]) => `
      <div class="health-row">
        <span class="health-indicator ${ok ? "good" : ok === false ? "bad" : "pending"}"></span>
        <div>
          <strong>${escapeHtml(label)}</strong>
          <small>${escapeHtml(String(body))}</small>
        </div>
        <b>${ok ? "正常" : ok === false ? "待处理" : "读取中"}</b>
      </div>
    `).join("");
  }
}

function masterWorkflowStage(project, exposureSession) {
  const rollup = project.rollup || {};
  if (!exposureSession) return "待基线探测";
  if (Number(rollup.publish_count || 0) === 0) return "待生成发布";
  if (Number(rollup.pending_publish_count || 0) > 0) return "待补发";
  if (!rollup.latest_detection_at) return "待监测";
  if (/达标|已交付/.test(String(rollup.delivery_status || ""))) return "待交付";
  return "持续优化";
}

function masterRiskTags(project, exposureSession) {
  const rollup = project.rollup || {};
  const tags = [];
  if (!exposureSession) tags.push("基线未建立");
  if (!rollup.latest_detection_at) tags.push("待检测");
  if (Number(rollup.publish_failed_count || 0) > 0) tags.push("发布失败");
  if (Number(rollup.pending_publish_count || 0) > 0) tags.push("待补发");
  if (Number(rollup.overall_visibility || 0) < 0.5) tags.push("低曝光");
  if (Number(rollup.met_keywords || 0) < Number(rollup.total_keywords || 0)) tags.push("关键词未达标");
  if (state.systemStatus?.publish_bridge && !state.systemStatus.publish_bridge.ok) tags.push("发布桥未就绪");
  if (state.systemStatus?.n8n && !state.systemStatus.n8n.ok) tags.push("流程编排未就绪");
  if (state.systemStatus?.ollama && !state.systemStatus.ollama.ok && !state.systemStatus.model?.codex_configured) tags.push("模型未就绪");
  if (state.systemStatus?.default_db && !state.systemStatus.default_db.ok) tags.push("数据库未就绪");
  if (state.systemStatus?.feishu && !state.systemStatus.feishu.ok) tags.push("飞书未配置");
  if (Number(project.doubao_visibility || 0) > 0 && Number(project.doubao_visibility || 0) < 0.5 && exposureSession) tags.push("豆包曝光偏低");
  tags.push("无痕状态待确认");
  tags.push("存活率待巡检");
  return uniqueStrings(tags);
}

function masterNextAction(project, exposureSession) {
  const rollup = project.rollup || {};
  if (!exposureSession) return "执行初始基线探测";
  if (Number(rollup.publish_count || 0) === 0) return "进入生成发布";
  if (Number(rollup.pending_publish_count || 0) > 0) return "补齐待发布与待补发";
  if (!rollup.latest_detection_at) return "运行今日检测";
  if (Number(rollup.publish_failed_count || 0) > 0) return "处理失败任务";
  return rollup.next_action || "生成交付报告";
}

function masterTrendPoints(project, exposureSession) {
  const rollup = project.rollup || {};
  const base = exposureSession ? Number(exposureSession.planned_exposure_rate || 0) : 0;
  const current = Number(exposureSession?.exposure_rate || rollup.overall_visibility || 0);
  const mention = Number(rollup.average_mention || 0);
  const steps = [base, base, current * 0.72, current * 0.86, current, mention, Number(rollup.overall_visibility || 0)];
  return steps.map((value) => Math.max(0, Math.min(1, Number(value || 0))));
}

function masterFilterLabel(filter) {
  const map = {
    all: "全部",
    delivering: "正在交付",
    delivered: "已交付",
    not_started: "未交付",
    below_target: "未达标",
    republish: "待补发",
    risk: "异常",
    health: "巡检异常",
  };
  return map[filter] || "全部";
}

function ratingLevel(ok, pending = false) {
  if (ok === true) return "good";
  if (pending) return "warn";
  return "bad";
}

function renderInsightCards(target, items, emptyText = "暂无数据。") {
  const box = typeof target === "string" ? $(target) : target;
  if (!box) return;
  if (!items.length) {
    box.innerHTML = `<div class="insight-empty">${escapeHtml(emptyText)}</div>`;
    return;
  }
  box.innerHTML = items
    .map((item) => `
      <article class="insight-card ${escapeHtml(item.tone || "")}">
        <div class="insight-card-head">
          <strong>${escapeHtml(item.title || "-")}</strong>
          ${item.badge ? `<span class="pill ${escapeHtml(item.badgeTone || "")}">${escapeHtml(item.badge)}</span>` : ""}
        </div>
        <p>${escapeHtml(item.body || "-")}</p>
        ${item.meta ? `<small>${escapeHtml(item.meta)}</small>` : ""}
        ${item.actionLabel ? `<button class="ghost insight-card-action" type="button" data-quality-feedback-issue="${escapeHtml(item.actionIssue || item.title || "")}">${escapeHtml(item.actionLabel)}</button>` : ""}
      </article>
    `)
    .join("");
  box.querySelectorAll("[data-quality-feedback-issue]").forEach((button) => {
    button.addEventListener("click", () => focusQualityFeedbackRoute(button.dataset.qualityFeedbackIssue || ""));
  });
}

function renderMediaRecommendationCards(target, items) {
  const box = typeof target === "string" ? $(target) : target;
  if (!box) return;
  if (!items.length) {
    box.innerHTML = '<div class="insight-empty">系统面板里还没有可用媒介，先补媒介平台。</div>';
    return;
  }
  box.innerHTML = items
    .map((item) => `
      <article class="insight-card media-recommendation-card ${escapeHtml(item.tone || "")}">
        <div class="insight-card-head">
          <strong>${escapeHtml(item.title || "-")}</strong>
          <span class="pill ${escapeHtml(item.badgeTone || "")}">${escapeHtml(item.badge || `推荐 ${item.score || 0}`)}</span>
        </div>
        <p>${escapeHtml(item.body || "-")}</p>
        ${item.meta ? `<small>${escapeHtml(item.meta)}</small>` : ""}
        <button class="ghost media-recommendation-apply" type="button" data-media-platform-id="${escapeHtml(item.platformId || "")}">
          采用该媒介
        </button>
      </article>
    `)
    .join("");
  box.querySelectorAll(".media-recommendation-apply").forEach((button) => {
    button.addEventListener("click", () => applyRecommendedMedia(button.dataset.mediaPlatformId));
  });
}

function masterMatchesFilter(row, filter) {
  switch (filter) {
    case "delivering":
      return /交付|优化|检测|待补发|待检测|已发布/.test(row.deliveryStatus);
    case "delivered":
      return /已交付|达标待交付/.test(row.deliveryStatus);
    case "not_started":
      return row.stage === "待基线探测" || row.stage === "待生成发布";
    case "below_target":
      return row.metKeywords < row.totalKeywords || row.overallVisibility < 0.5;
    case "republish":
      return row.pendingPublishCount > 0;
    case "risk":
      return row.riskTags.length > 0;
    case "health":
      return row.riskTags.some((item) => /巡检|媒介失效|断链|无痕/.test(item));
    case "all":
    default:
      return true;
  }
}

function masterSelectProject(projectId, nextView = "company") {
  if (!projectId) return;
  loadSnapshot(projectId)
    .then(() => {
      activateView(nextView);
      renderProjects();
    })
    .catch(handleError);
}

function latestExposureSessionForProject(projectId) {
  if (!projectId) return null;
  return state.exposureSessions
    .filter((item) => item.source_project_id === projectId)
    .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0] || null;
}

function projectProfileCompleteness(project, snapshot) {
  const keywords = snapshot.keywords || [];
  const requiredItems = [
    firstNonEmpty(project.company_entity, project.customer_name, project.company_name),
    firstNonEmpty(project.brand_name, project.company_entity),
    project.product_or_service,
    project.website,
    keywords.length,
  ];
  return {
    ready: requiredItems.every(Boolean),
    score: requiredItems.filter(Boolean).length,
    total: requiredItems.length,
  };
}

function buildProjectLoopState(rows = masterProjectRows()) {
  const snapshot = state.snapshot || {};
  const project = selectedProject();
  const selectedRow = rows.find((row) => row.projectId === state.selectedProjectId) || rows[0] || null;
  const selectedProjectId = project.project_id || selectedRow?.projectId || "";

  if (!rows.length) {
    return {
      actionKey: "new_company",
      tone: "warn",
      title: "等待公司建档",
      stage: "未开始",
      companyName: "暂无公司",
      body: "先建立公司资料，后续才能生成基线、文章、发布队列、检测和报告。",
      buttonLabel: "新增公司",
      disabled: false,
      steps: loopStepStates({}),
      stats: [
        ["公司", "0"],
        ["今日动作", "0"],
        ["风险", "0"],
        ["闭环", "未启动"],
      ],
    };
  }

  if (!selectedProjectId || !project.project_id) {
    return {
      actionKey: "select_project",
      tone: "warn",
      title: "选择交付公司",
      stage: "待选择",
      companyName: selectedRow?.companyName || "未选择公司",
      body: "主控台已有公司项目，但当前没有加载到可执行项目。先选择一个公司再推进闭环。",
      buttonLabel: "打开第一个公司",
      disabled: false,
      steps: loopStepStates({ hasProject: true }),
      stats: [
        ["公司", String(rows.length)],
        ["今日动作", String(rows.filter((row) => /今日|检测|补发|报告|基线/.test(row.nextAction)).length)],
        ["风险", String(rows.filter((row) => row.riskTags.length > 0).length)],
        ["闭环", "待选择"],
      ],
    };
  }

  const contentWorkspace = state.contentWorkspace || {};
  const deliveryWorkspace = state.deliveryWorkspace || {};
  const rollup = snapshot.rollup || {};
  const delivery = deliveryWorkspace.delivery_record || snapshot.delivery_record || {};
  const scorecard = deliveryWorkspace.scorecard || {};
  const profile = projectProfileCompleteness(project, snapshot);
  const baselineSession = latestExposureSessionForProject(project.project_id);
  const articles = contentWorkspace.articles || snapshot.article_tasks || [];
  const publishTasks = contentWorkspace.publish_tasks || snapshot.publish_tasks || [];
  const qualityChecks = contentWorkspace.quality_checks || deliveryWorkspace.quality_checks || [];
  const qualitySummary = contentWorkspace.quality_summary || {};
  const receipts = contentWorkspace.publish_receipts || deliveryWorkspace.publish_receipts || [];
  const linkChecks = deliveryWorkspace.link_checks || [];
  const detectionTasks = deliveryWorkspace.detection_tasks || snapshot.detection_tasks || [];
  const detectionResults = deliveryWorkspace.detection_results || snapshot.detection_results || [];
  const branch = latestDeliveryBranchDecision();
  const publishConfirmed = readPublishConfirmed(project.project_id);
  const pendingPublishCount = publishTasks.filter((item) => !/已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const publishedCount = publishTasks.filter((item) => /已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const failedPublishCount = publishTasks.filter((item) => /失败|异常|退回/.test(String(item.status || ""))).length;
  const brokenLinkCount = linkChecks.filter((item) => /失败|404|异常|断链|失效/.test(String(item.link_status || item.status || ""))).length;
  const healthyLinkCount = linkChecks.filter((item) => isPositiveStatus(item.link_status || item.status)).length;
  const pendingLinkCount = Math.max(0, linkChecks.length - healthyLinkCount - brokenLinkCount);
  const pendingDetectionCount = detectionTasks.filter((item) => !/已检测|完成|成功/.test(String(item.status || ""))).length;
  const reportReady = Boolean(delivery.report_markdown_path || delivery.report_json_path);
  const reportComplete = reportWorkflowReady({ reportReady, detectionResults, branch });
  const metricPass = Boolean(scorecard.overall_pass || /达标|已交付/.test(String(rollup.delivery_status || selectedRow?.deliveryStatus || "")));
  const companyName = firstNonEmpty(project.company_entity, project.customer_name, project.brand_name, selectedRow?.companyName, "未命名公司");
  const riskTags = selectedRow?.riskTags || masterRiskTags(project, baselineSession);
  const qualityCovered = Boolean(qualityChecks.length || Number(qualitySummary.total || 0));
  const hasPublishedEvidence = Boolean(receipts.length || linkChecks.length || publishedCount);
  const context = {
    hasProject: true,
    profileReady: profile.ready,
    hasBaseline: Boolean(baselineSession),
    hasArticles: articles.length > 0,
    hasQuality: qualityCovered,
    hasPublishTasks: publishTasks.length > 0,
    publishConfirmed,
    publishComplete: Boolean(publishTasks.length && pendingPublishCount === 0 && !failedPublishCount && hasPublishedEvidence),
    hasPublishedEvidence,
    hasLinkCheck: Boolean(linkChecks.length && pendingLinkCount === 0 && brokenLinkCount === 0 && healthyLinkCount > 0),
    hasDetection: detectionResults.length > 0,
    hasBranch: Boolean(branch),
    hasReport: reportComplete,
  };

  let action = {
    actionKey: "complete",
    tone: "good",
    title: "闭环已可交付",
    stage: "交付就绪",
    body: "核心闭环已经跑通，可查看报告、同步飞书或进入下一轮复投。",
    buttonLabel: "查看交付报告",
  };

  if (!profile.ready) {
    action = {
      actionKey: "open_company",
      tone: "warn",
      title: "公司资料不完整",
      stage: "公司资料",
      body: `公司资料完成 ${profile.score}/${profile.total}，需要补齐公司、品牌、产品、官网和核心词，后续内容与检测才有可靠来源。`,
      buttonLabel: "补齐公司资料",
    };
  } else if (!baselineSession) {
    action = {
      actionKey: "baseline",
      tone: "bad",
      title: "缺少投放前基线",
      stage: "基线探测",
      body: "当前项目还没有独立基线批次，不能可信展示投放前 / 当前对比。下一步会直接生成基线问题批次。",
      buttonLabel: "执行基线探测",
    };
  } else if (!articles.length || !publishTasks.length) {
    action = {
      actionKey: articles.length ? "enter_content" : "generate",
      tone: "warn",
      title: articles.length ? "缺少发布队列" : "待生成内容",
      stage: "生成发布",
      body: articles.length ? "已有文章但发布队列不完整，需要回到生成发布页补齐媒介与发文任务。" : "已具备公司资料和基线，可以生成文章、质检对象和媒介发布队列。",
      buttonLabel: articles.length ? "进入生成发布" : "生成到发文前",
    };
  } else if (!qualityCovered) {
    action = {
      actionKey: "quality",
      tone: "warn",
      title: "待结构化质检",
      stage: "质检回流",
      body: "当前还没有文章质检记录。先做人工抽检或记录问题，结构化错误才会回流到补发与复投。",
      buttonLabel: "进入人工质检",
    };
  } else if (pendingPublishCount > 0 && !publishConfirmed) {
    action = {
      actionKey: "publish_confirm",
      tone: "warn",
      title: "发布需要人工确认",
      stage: "媒介发布",
      body: `还有 ${pendingPublishCount} 条待发布或待补发任务。真实发布前必须显式勾选确认，避免误发。`,
      buttonLabel: "去确认发布",
    };
  } else if (pendingPublishCount > 0) {
    action = {
      actionKey: "publish",
      tone: "warn",
      title: "发布队列未闭合",
      stage: "媒介发布",
      body: `还有 ${pendingPublishCount} 条任务未处理，${failedPublishCount} 条失败或异常。下一步执行发布队列。`,
      buttonLabel: "执行发布队列",
    };
  } else if (!hasPublishedEvidence) {
    action = {
      actionKey: "receipt",
      tone: "warn",
      title: "缺少发布回执",
      stage: "存活率巡检",
      body: "发布任务已处理，但还没有回执或链接巡检证据。需要补录链接，才能判断收录、断链和媒介失效。",
      buttonLabel: "补录发布回执",
    };
  } else if (!linkChecks.length || brokenLinkCount > 0) {
    action = {
      actionKey: brokenLinkCount ? "receipt" : "link_check",
      tone: brokenLinkCount ? "bad" : "warn",
      title: brokenLinkCount ? "发现链接异常" : "待链接存活巡检",
      stage: "存活率巡检",
      body: brokenLinkCount ? `已有 ${brokenLinkCount} 条链接异常，需要进入回执区处理并触发补发。` : "已有发布证据，但缺少独立链接巡检；先把存活率检查结果补齐。",
      buttonLabel: brokenLinkCount ? "处理异常链接" : "补齐巡检证据",
    };
  } else if (!detectionResults.length || pendingDetectionCount > 0) {
    action = {
      actionKey: "detect",
      tone: "warn",
      title: "待 GEO 检测",
      stage: "GEO 检测",
      body: pendingDetectionCount ? `还有 ${pendingDetectionCount} 条检测任务未完成。下一步运行今日检测。` : "发布和巡检已具备，下一步用无痕检测流程采集多平台 GEO 表现。",
      buttonLabel: "运行今日检测",
    };
  } else if (!branch) {
    action = {
      actionKey: "branch",
      tone: "warn",
      title: "待分支判断",
      stage: "分支判断",
      body: "检测结果已回来，需要判断本轮是达标交付、继续复投，还是转人工处理。",
      buttonLabel: "生成分支判断",
    };
  } else if (branch.branch_key === "retry") {
    action = {
      actionKey: "regen",
      tone: "warn",
      title: "需要复投补发",
      stage: "复投补发",
      body: `分支建议补发，剩余 ${branch.remaining_retry_rounds ?? "待计算"} 轮复投机会。下一步生成补发素材和发布任务。`,
      buttonLabel: "生成补发任务",
    };
  } else if ((metricPass || branch.branch_key === "deliver") && !reportComplete) {
    action = {
      actionKey: "report",
      tone: "good",
      title: "指标已可交付",
      stage: "交付报告",
      body: "当前指标已满足交付判断，下一步生成包含基线、检测、风险和下一轮建议的交付报告。",
      buttonLabel: "生成交付报告",
    };
  } else if (!reportComplete) {
    action = {
      actionKey: "branch",
      tone: "warn",
      title: "继续优化判断",
      stage: "分支判断",
      body: "检测已完成但报告还未生成，建议重新生成分支判断确认是否复投或人工复核。",
      buttonLabel: "重新分支判断",
    };
  }

  return {
    ...action,
    companyName,
    riskTags,
    disabled: false,
    stats: [
      ["公司", companyName],
      ["阶段", action.stage],
      ["风险", String(riskTags.length)],
      ["曝光", percent(selectedRow?.overallVisibility || scorecard.overall_visibility || rollup.overall_visibility || 0)],
    ],
    steps: loopStepStates(context, action.stage),
  };
}

function loopStepStates(context = {}, activeStage = "") {
  const steps = [
    ["公司资料", context.hasProject && context.profileReady],
    ["基线探测", context.hasBaseline],
    ["内容生成", context.hasArticles && context.hasPublishTasks],
    ["质检回流", context.hasQuality],
    ["媒介发布", context.publishComplete],
    ["存活巡检", context.hasLinkCheck],
    ["GEO检测", context.hasDetection],
    ["分支报告", context.hasBranch && context.hasReport],
  ];
  return steps.map(([label, done]) => ({
    label,
    done: Boolean(done),
    tone: done ? "good" : label === activeStage ? "warn" : "",
    active: label === activeStage,
  }));
}

function renderMasterLoop(loopState) {
  const stateBox = $("#masterLoopState");
  const stepsBox = $("#masterLoopSteps");
  const button = $("#masterLoopPrimaryBtn");
  if (!stateBox || !stepsBox || !button) return;

  stateBox.innerHTML = loopState.stats
    .map(([label, value]) => `
      <div>
        <span>${escapeHtml(label)}</span>
        <strong>${escapeHtml(shortText(value, 28))}</strong>
      </div>
    `)
    .join("");

  stepsBox.innerHTML = `
    <div class="loop-current ${escapeHtml(loopState.tone || "")}">
      <span>${escapeHtml(loopState.stage)}</span>
      <strong>${escapeHtml(loopState.title)}</strong>
      <p>${escapeHtml(loopState.body)}</p>
    </div>
    ${renderProcessSteps(loopState.steps.map((step) => ({
      ...step,
      title: step.label,
      state: step.done ? "已完成" : step.active ? "当前处理" : "待推进",
      body: step.done ? "该环节已有证据。" : step.active ? loopState.body : "等待前序环节完成。",
    })), { mode: "loop", compact: true })}
  `;

  button.textContent = loopState.buttonLabel;
  button.disabled = Boolean(loopState.disabled);
  button.dataset.loopAction = loopState.actionKey || "";
}

function viewForLoopAction(actionKey) {
  const map = {
    new_company: "company",
    select_project: "company",
    open_company: "company",
    baseline: "company",
    enter_content: "content",
    generate: "content",
    quality: "content",
    publish_confirm: "content",
    publish: "content",
    receipt: "content",
    link_check: "delivery",
    detect: "delivery",
    branch: "delivery",
    regen: "delivery",
    report: "delivery",
    complete: "delivery",
  };
  return map[actionKey] || "master";
}

function targetForLoopAction(actionKey) {
  const map = {
    new_company: "#companyFormCompanyName",
    select_project: "#projectList",
    open_company: "#companyFormCompanyName",
    baseline: "#companyRunBaselineBtn",
    enter_content: "#contentFlowPrimaryBtn",
    generate: "#runDraftBtn",
    quality: "#qualityArticleSelect",
    publish_confirm: "#contentPlanPublishConfirm",
    publish: "#publishNowBtn",
    receipt: "#publishReceiptUrl",
    link_check: "#linkInspectionRelay",
    detect: "#detectNowBtn",
    branch: "#deliveryPlanBranchBtn",
    regen: "#deliveryPlanRegenBtn",
    report: "#deliveryPlanReportBtn",
    complete: "#deliveryPlanReportBtn",
  };
  return map[actionKey] || "";
}

function actionForRiskTags(tags = [], nextAction = "") {
  const text = uniqueStrings([...asArray(tags), nextAction]).join(" ");
  if (/基线/.test(text)) return { view: "company", target: "#companyRunBaselineBtn", actionKey: "baseline" };
  if (/无痕|采集环境|首问/.test(text)) return { view: "settings", target: "#settingStealthRequireVerified", actionKey: "settings_stealth" };
  if (/巡检|存活|断链|媒介失效/.test(text)) return { view: "delivery", target: "#linkInspectionRelay", actionKey: "link_check" };
  if (/待补发|低曝光|关键词未达标|复投/.test(text)) return { view: "delivery", target: "#deliveryAdvice", actionKey: "regen" };
  if (/发布失败|待发布|发布桥|媒介/.test(text)) return { view: "content", target: "#contentMediaRecommendation", actionKey: "publish" };
  if (/模型|质检|错误|回流/.test(text)) return { view: "content", target: "#qualityArticleSelect", actionKey: "quality" };
  if (/检测/.test(text)) return { view: "delivery", target: "#detectNowBtn", actionKey: "detect" };
  if (/报告|交付/.test(text)) return { view: "delivery", target: "#deliveryPlanReportBtn", actionKey: "report" };
  if (/数据库|飞书|流程编排|系统|配置/.test(text)) return { view: "settings", target: "#settingsRunnerJobs", actionKey: "settings" };
  return { view: "company", target: "#companyFormCompanyName", actionKey: "open_company" };
}

function scheduleActionForItem(item) {
  const itemType = String(item?.item_type || "").trim();
  if (/下次检测|检测/.test(itemType)) {
    return { actionKey: "detect", label: "运行今日检测", view: "delivery" };
  }
  if (/周检|链接存活|存活率/.test(itemType)) {
    return { actionKey: "link_check", label: "存活率巡检", view: "delivery" };
  }
  if (/月检|客户反馈|交付报告|报告/.test(itemType)) {
    return { actionKey: "report", label: "生成交付报告", view: "delivery" };
  }
  if (/低曝光处理|复盘|复投|补发/.test(itemType)) {
    return { actionKey: "regen", label: "生成补发任务", view: "delivery" };
  }
  return { actionKey: "open_delivery", label: "打开交付页", view: "delivery" };
}

function scheduleItemBody(item) {
  const parts = [item?.status, item?.due_at, item?.notes].filter(Boolean);
  return parts.join(" · ");
}

async function completeScheduleItem(item, notes = "") {
  if (!item?.schedule_id) return null;
  const result = await postJson("/api/company-schedule-items/status", selectedProjectPayload({
    schedule_id: item.schedule_id,
    status: "已完成",
    notes,
  }));
  await loadProjects();
  if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
  return result;
}

function renderGlobalCommandStrip() {
  const title = $("#globalCommandTitle");
  const body = $("#globalCommandBody");
  const stage = $("#globalCommandStage");
  const steps = $("#globalCommandSteps");
  const primary = $("#globalCommandPrimaryBtn");
  const open = $("#globalCommandOpenBtn");
  if (!title || !body || !stage || !steps || !primary || !open) return;

  const loop = buildProjectLoopState();
  const tone = loop.tone || "";
  const doneCount = loop.steps.filter((item) => item.done).length;
  const progress = loop.steps.length ? doneCount / loop.steps.length : 0;

  stage.textContent = loop.stage || "流程";
  title.textContent = loop.title || "当前项目闭环";
  body.textContent = loop.body || "按当前阶段推进下一步。";
  primary.textContent = loop.buttonLabel || "继续";
  primary.disabled = Boolean(loop.disabled);
  primary.dataset.loopAction = loop.actionKey || "";
  open.dataset.targetView = viewForLoopAction(loop.actionKey);
  open.dataset.targetSelector = targetForLoopAction(loop.actionKey);
  open.disabled = Boolean(loop.disabled);

  const strip = title.closest(".global-command-strip");
  if (strip) {
    strip.classList.remove("good", "warn", "bad");
    if (tone) strip.classList.add(tone);
    strip.style.setProperty("--global-progress", `${Math.round(progress * 100)}%`);
  }

  steps.innerHTML = loop.steps
    .map((item, index) => `
      <button type="button" class="global-command-step ${escapeHtml(item.tone || "")}${item.active ? " active" : ""}" data-loop-step-index="${index}">
        <span>${String(index + 1).padStart(2, "0")}</span>
        <strong>${escapeHtml(item.label)}</strong>
        <small>${escapeHtml(item.done ? "已完成" : item.active ? "当前" : "待推进")}</small>
      </button>
    `)
    .join("");

  steps.querySelectorAll("[data-loop-step-index]").forEach((button) => {
    button.addEventListener("click", () => openCurrentLoopTarget());
  });
}

function openCurrentLoopTarget() {
  const open = $("#globalCommandOpenBtn");
  const loop = buildProjectLoopState();
  const viewName = open?.dataset.targetView || viewForLoopAction(loop.actionKey);
  const selector = open?.dataset.targetSelector || targetForLoopAction(loop.actionKey);
  activateView(viewName);
  if (selector) {
    window.setTimeout(() => focusWorkArea(selector), 80);
  }
}

function focusWorkArea(selector) {
  const target = $(selector);
  if (!target) return;
  const element = target.closest(".panel, .workspace-section, .sub-panel") || target;
  if (!element.hasAttribute("tabindex")) {
    element.setAttribute("tabindex", "-1");
  }
  const scrollContainer = nearestScrollContainer(element);
  if (scrollContainer) {
    const containerTop = scrollContainer.getBoundingClientRect().top;
    const elementTop = element.getBoundingClientRect().top;
    scrollContainer.scrollTo({
      top: scrollContainer.scrollTop + elementTop - containerTop - 12,
      behavior: "auto",
    });
  } else {
    const top = element.getBoundingClientRect().top + window.scrollY - 96;
    window.scrollTo({ top: Math.max(0, top), behavior: "auto" });
  }
  if (typeof element.focus === "function") element.focus({ preventScroll: true });
  element.classList.add("work-area-focus");
  window.setTimeout(() => element.classList.remove("work-area-focus"), 1400);
}

function focusExactWorkField(selector) {
  const target = $(selector);
  if (!target) return;
  const scrollContainer = nearestScrollContainer(target);
  if (scrollContainer) {
    const containerTop = scrollContainer.getBoundingClientRect().top;
    const targetTop = target.getBoundingClientRect().top;
    scrollContainer.scrollTo({
      top: scrollContainer.scrollTop + targetTop - containerTop - 72,
      behavior: "auto",
    });
  } else {
    const top = target.getBoundingClientRect().top + window.scrollY - 132;
    window.scrollTo({ top: Math.max(0, top), behavior: "auto" });
  }
  if (typeof target.focus === "function") target.focus({ preventScroll: true });
  target.classList.add("work-area-focus");
  window.setTimeout(() => target.classList.remove("work-area-focus"), 1400);
}

function nearestScrollContainer(element) {
  for (let parent = element.parentElement; parent; parent = parent.parentElement) {
    const style = window.getComputedStyle(parent);
    const canScroll = parent.scrollHeight > parent.clientHeight + 1;
    if (canScroll && /auto|scroll/.test(style.overflowY)) {
      return parent;
    }
  }
  return null;
}

async function executeLoopNextStep() {
  const loop = buildProjectLoopState();
  let result = { ok: true, action: loop.actionKey };
  let shouldRefresh = false;

  if (loop.actionKey === "new_company") {
    activateView("company");
    setCompanyFormDefaults({ draftMode: true });
    focusWorkArea("#companyFormCompanyName");
    addActionLog("闭环推进器", "已进入新公司建档。", "good");
    showToast("请录入新公司");
  } else if (loop.actionKey === "select_project") {
    const firstRow = masterProjectRows()[0];
    if (!firstRow) throw new Error("当前没有可打开的公司项目。");
    await loadSnapshot(firstRow.projectId);
    activateView("company");
    addActionLog("闭环推进器", `已打开 ${firstRow.companyName}。`, "good");
    showToast("已打开公司项目");
  } else if (loop.actionKey === "open_company") {
    activateView("company");
    focusWorkArea("#companyFormCompanyName");
    showToast("请补齐公司资料");
  } else if (loop.actionKey === "baseline") {
    result = await runBaselineFromCurrentProject();
    shouldRefresh = true;
  } else if (loop.actionKey === "enter_content") {
    result = await enterContentFromCompany();
    activateView("content");
  } else if (loop.actionKey === "generate") {
    await enterContentFromCompany();
    result = await runDraftCampaign();
    shouldRefresh = true;
  } else if (loop.actionKey === "quality") {
    activateView("content");
    focusWorkArea("#qualityArticleSelect");
    showToast("请选择文章并保存质检结果");
  } else if (loop.actionKey === "publish_confirm") {
    activateView("content");
    focusWorkArea("#contentPlanPublishConfirm");
    showToast("请人工确认发布动作");
  } else if (loop.actionKey === "publish") {
    result = await publishPendingTasks();
    shouldRefresh = true;
  } else if (loop.actionKey === "receipt" || loop.actionKey === "link_check") {
    activateView(viewForLoopAction(loop.actionKey));
    focusWorkArea(targetForLoopAction(loop.actionKey));
    showToast("请补录发布链接和巡检状态");
  } else if (loop.actionKey === "detect") {
    activateView("delivery");
    result = await runDetectionNow();
    shouldRefresh = true;
  } else if (loop.actionKey === "branch") {
    activateView("delivery");
    result = await buildBranchDecisionNow();
    shouldRefresh = true;
  } else if (loop.actionKey === "regen") {
    activateView("delivery");
    result = await prepareRegenerationNow();
    shouldRefresh = true;
  } else if (loop.actionKey === "report") {
    activateView("delivery");
    result = await buildReportNow();
    shouldRefresh = true;
  } else {
    activateView("delivery");
    showToast("已打开交付页");
  }

  if (shouldRefresh) {
    await loadProjects();
    if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
  } else {
    renderMasterWorkspace();
  }
  return result;
}

async function runBaselineFromCurrentProject() {
  const project = selectedProject();
  if (!project.project_id) {
    throw new Error("请先选择一个公司项目。");
  }
  fillExposureFromProject();
  const companyName = $("#exposureCompanyName").value.trim();
  const brandName = $("#exposureBrandName").value.trim();
  const keywords = multilineList($("#exposureKeywords").value);
  const platforms = multilineList($("#exposurePlatforms").value);
  if (!companyName || !brandName || !keywords.length) {
    throw new Error("公司、品牌或核心词不足，不能生成基线探测。");
  }
  const payload = {
    db_path: state.dbPath,
    source_project_id: project.project_id,
    company_name: companyName,
    brand_name: brandName,
    product_name: $("#exposureProductName").value.trim(),
    core_keywords: keywords,
    target_platforms: platforms.length ? platforms : ["豆包"],
    brand_aliases: multilineList($("#exposureAliases").value),
    question_count: Math.max(4, Number($("#exposureQuestionCount")?.value || 12)),
  };
  const result = await postJson("/api/exposure-sessions", payload);
  state.selectedExposureSessionId = result.session?.session_id || "";
  await loadExposureSessions();
  await loadCompanyIndex();
  activateView("delivery");
  const questionCount = result.questions?.length || result.session?.question_count || payload.question_count;
  addActionLog("基线探测", `${companyName} 已生成 ${questionCount} 个基线问题。`, "good");
  showToast("基线问题已生成");
  return result;
}

async function saveCompanyAndRunBaseline() {
  await saveCompanyProfile({ quiet: true });
  return runBaselineFromCurrentProject();
}

async function saveCompanyAndEnterContent() {
  return enterContentFromCompany();
}

function renderMasterWorkspace() {
  if (!document.getElementById("view-master")) return;
  const rows = masterProjectRows();
  renderProductOverview(rows);
  
  // Guard against null elements if the legacy overview DOM is absent
  if (!document.getElementById("masterKpis")) return;
  
  const filters = ["all", "delivering", "delivered", "not_started", "below_target", "republish", "risk", "health"];
  const filteredRows = rows.filter((row) => masterMatchesFilter(row, state.activeMasterFilter));
  const dueScheduleCount = rows.reduce((sum, row) => sum + Number(row.dueScheduleCount || 0), 0);
  const todayActionCount = dueScheduleCount + rows.filter((row) => /今日|检测|补发|报告|基线/.test(row.nextAction)).length;
  const riskCount = rows.filter((row) => row.riskTags.length > 0).length;
  const baselineMissingCount = rows.filter((row) => !row.baselineReady).length;
  const exposureAverage = rows.length ? rows.reduce((sum, row) => sum + row.overallVisibility, 0) / rows.length : 0;
  const deliveredCount = rows.filter((row) => /达标|已交付/.test(row.deliveryStatus)).length;
  const deliveringCount = rows.filter((row) => /检测|优化|待补发|待检测|已发布/.test(row.deliveryStatus)).length;
  const underTargetCount = rows.filter((row) => row.metKeywords < row.totalKeywords || row.overallVisibility < 0.5).length;
  const pendingPublishCount = rows.filter((row) => row.pendingPublishCount > 0).length;
  const loopState = buildProjectLoopState(rows);

  const heroMeta = $("#masterHeroMeta");
  if (heroMeta) {
    const latestDetection = rows.map((row) => row.latestDetectionAt).filter(Boolean).sort().at(-1) || "暂无检测";
    heroMeta.textContent = `当前 ${rows.length} 个公司项目，${riskCount} 个风险项目，${todayActionCount} 个今日动作，最近检测：${latestDetection}。`;
  }

  const exposureTrend = rows.slice(0, 8).map((row) => row.overallVisibility);
  const kpis = [
    { label: "总公司数", value: rows.length, detail: "纳入当前交付池", progress: rows.length ? 1 : 0, trend: [0.2, 0.35, 0.52, rows.length ? 1 : 0] },
    { label: "正在交付", value: deliveringCount, detail: "发布 / 检测 / 优化中", progress: rows.length ? deliveringCount / rows.length : 0, tone: deliveringCount ? "warn" : "", trend: [0.18, 0.42, rows.length ? deliveringCount / rows.length : 0] },
    { label: "已交付", value: deliveredCount, detail: "达标或已交付", progress: rows.length ? deliveredCount / rows.length : 0, tone: deliveredCount ? "good" : "", trend: [0, 0.22, rows.length ? deliveredCount / rows.length : 0] },
    { label: "未达标", value: underTargetCount, detail: "需要复投或补发", progress: rows.length ? underTargetCount / rows.length : 0, tone: underTargetCount ? "bad" : "", trend: [0.14, 0.28, rows.length ? underTargetCount / rows.length : 0] },
    { label: "待补发", value: pendingPublishCount, detail: "发布队列未闭合", progress: rows.length ? pendingPublishCount / rows.length : 0, tone: pendingPublishCount ? "warn" : "", trend: [0, 0.18, rows.length ? pendingPublishCount / rows.length : 0] },
    { label: "今日待办", value: todayActionCount, detail: dueScheduleCount ? `${dueScheduleCount} 个计划到期` : "检测 / 报告 / 基线", progress: rows.length ? todayActionCount / rows.length : 0, tone: todayActionCount ? "warn" : "", trend: [0.12, 0.3, rows.length ? todayActionCount / rows.length : 0] },
    { label: "基线未建", value: baselineMissingCount, detail: "不能生成可信对比", progress: rows.length ? baselineMissingCount / rows.length : 0, tone: baselineMissingCount ? "bad" : "good", trend: [0.65, 0.45, rows.length ? baselineMissingCount / rows.length : 0] },
    { label: "平均曝光", value: percent(exposureAverage), detail: "当前检测均值", progress: exposureAverage, tone: exposureAverage >= 0.6 ? "good" : exposureAverage ? "warn" : "", trend: exposureTrend },
  ];
  $("#masterKpis").innerHTML = renderMetricStrip(kpis);
  renderMasterLoop(loopState);

  const workflowItems = [
    { title: "公司建档", count: rows.filter((row) => row.stage === "待基线探测").length, hint: "录入品牌、禁用词、证明材料", filter: "not_started" },
    { title: "基线探测", count: baselineMissingCount, hint: "建立投放前数据与首轮问题批次", filter: "not_started" },
    { title: "生成发布", count: rows.filter((row) => row.stage === "待生成发布").length, hint: "保留智能媒介推荐与质检回流", filter: "not_started" },
    { title: "存活率巡检", count: rows.filter((row) => row.riskTags.some((item) => item.includes("巡检"))).length, hint: "断链和删帖直接回流补发", filter: "health" },
    { title: "GEO 监测", count: rows.filter((row) => row.stage === "待监测" || row.stage === "持续优化").length, hint: "无痕环境与多平台采集", filter: "delivering" },
    { title: "交付报告", count: rows.filter((row) => /达标待交付|已交付/.test(row.deliveryStatus)).length, hint: "投放前后对比与客户交付", filter: "delivered" },
  ];
  $("#masterWorkflowTrack").innerHTML = renderProcessSteps(
    workflowItems.map((item) => ({
      ...item,
      state: item.count ? `${item.count} 项` : "暂无阻断",
      active: Boolean(item.count),
    })),
    { mode: "workflow", interactive: true, padIndex: false, bodyLimit: 58 },
  );

  $("#masterStatusFilters").innerHTML = filters
    .map((filter) => {
      const count = rows.filter((row) => masterMatchesFilter(row, filter)).length;
      return `
        <button
          class="master-filter-chip${state.activeMasterFilter === filter ? " active" : ""}"
          type="button"
          data-master-filter="${escapeHtml(filter)}"
        >
          <span>${escapeHtml(masterFilterLabel(filter))}</span>
          <strong>${escapeHtml(String(count))}</strong>
        </button>
      `;
    })
    .join("");
  document.querySelectorAll("[data-master-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeMasterFilter = button.dataset.masterFilter || "all";
      renderMasterWorkspace();
    });
  });

  $("#masterCompanyGrid").innerHTML = filteredRows.length
    ? filteredRows
        .map((row) => {
          const keywordProgress = row.totalKeywords ? row.metKeywords / row.totalKeywords : 0;
          const publishProgress = row.publishCount ? row.publishedCount / row.publishCount : 0;
          return `
            <article class="master-card">
              <div class="master-card-head">
                <div>
                  <h3>${escapeHtml(row.companyName)}</h3>
                  <p>${escapeHtml(firstNonEmpty(row.productName, row.brandName, row.stage))}</p>
                </div>
                ${badge(row.deliveryStatus)}
              </div>
              <div class="master-card-meta">
                <span>${escapeHtml(row.baselineStatus)}</span>
                <span>${escapeHtml(row.latestDetectionAt || "未检测")}</span>
              </div>
              <div class="master-card-metrics">
                ${renderMasterCardMeter("曝光率", row.exposureRate)}
                ${renderMasterCardMeter("提及率", row.mentionRate)}
                ${renderMasterCardMeter("达标词", keywordProgress, ratioText(row.metKeywords, row.totalKeywords))}
                ${renderMasterCardMeter("已发布", publishProgress, ratioText(row.publishedCount, row.publishCount))}
              </div>
              <div class="master-card-trend">
                ${renderMiniBarChart(row.trendPoints, { ariaLabel: `${row.companyName} 曝光趋势` })}
                <div class="master-card-next">
                  <span>下一步</span>
                  <strong>${escapeHtml(row.nextAction)}</strong>
                </div>
              </div>
              <div class="master-tag-row">
                ${row.riskTags.slice(0, 6).map((item) => badge(item)).join("")}
              </div>
              <div class="master-card-actions">
                <button type="button" data-master-open-company="${escapeHtml(row.projectId)}">处理公司档案</button>
                <button class="ghost" type="button" data-master-open-content="${escapeHtml(row.projectId)}">处理生成发布</button>
                <button class="ghost" type="button" data-master-open-delivery="${escapeHtml(row.projectId)}">处理监测交付</button>
              </div>
            </article>
          `;
        })
        .join("")
    : '<div class="master-empty">当前筛选下暂无公司项目。</div>';
  document.querySelectorAll("[data-master-open-company]").forEach((button) => {
    button.addEventListener("click", () => masterSelectProject(button.dataset.masterOpenCompany, "company"));
  });
  document.querySelectorAll("[data-master-open-content]").forEach((button) => {
    button.addEventListener("click", () => masterSelectProject(button.dataset.masterOpenContent, "content"));
  });
  document.querySelectorAll("[data-master-open-delivery]").forEach((button) => {
    button.addEventListener("click", () => masterSelectProject(button.dataset.masterOpenDelivery, "delivery"));
  });

  $("#masterBeforeAfter").innerHTML = rows.length
    ? rows.slice(0, 8).map((row) => {
        const beforeValue = row.baselineReady ? Number(row.exposureSession?.planned_exposure_rate || 0) : null;
        const afterValue = row.overallVisibility;
        const delta = beforeValue === null ? "待建立基线" : `${beforeValue <= afterValue ? "+" : ""}${Math.round((afterValue - beforeValue) * 100)}%`;
        return `
          <div class="before-after-item">
            <div>
              <strong>${escapeHtml(row.companyName)}</strong>
              <small>${escapeHtml(row.baselineReady ? "已建立基线" : "基线未建立")}</small>
            </div>
            ${renderBeforeAfterBars(beforeValue ?? 0, afterValue)}
            <div class="before-after-delta ${beforeValue !== null && afterValue >= beforeValue ? "good" : beforeValue === null ? "warn" : "bad"}">${escapeHtml(delta)}</div>
          </div>
        `;
      }).join("")
    : '<p class="muted-text">暂无项目。</p>';

  const runtimeAlerts = runtimeAlertItems();
  const taskErrorAlerts = (state.taskErrors || []).slice(0, 6).map((error) => ({
    companyName: error.project_id ? `项目 ${error.project_id}` : "生产错误",
    tags: [error.error_code || "任务失败"],
    nextAction: error.next_action || "检查失败详情并处理",
    projectId: error.project_id || state.selectedProjectId || rows[0]?.projectId || "",
    systemAlert: true,
    view: "settings",
    target: "taskErrorQueue",
    detail: error.error_message || error.job_name || "结构化错误待处理",
    tone: "bad",
  }));
  const riskRows = [
    ...taskErrorAlerts,
    ...runtimeAlerts.map((alert) => ({
      companyName: "系统运行态",
      tags: [alert.label],
      nextAction: alert.action,
      projectId: state.selectedProjectId || rows[0]?.projectId || "",
      systemAlert: true,
      view: alert.view,
      target: alert.target,
      detail: alert.text,
      tone: alert.tone,
    })),
    ...rows
      .map((row) => {
        const targetAction = actionForRiskTags(row.riskTags, row.nextAction);
        return {
          companyName: row.companyName,
          tags: row.riskTags.slice(0, 4),
          nextAction: row.nextAction,
          projectId: row.projectId,
          systemAlert: false,
          view: targetAction.view,
          target: targetAction.target,
          actionKey: targetAction.actionKey,
        };
      })
      .filter((item) => item.tags.length > 0),
  ]
    .slice(0, 18);
  $("#masterRiskQueue").innerHTML = riskRows.length
    ? riskRows
        .map(
          (item) => `
            <button
              class="master-risk-item"
              type="button"
              ${item.systemAlert ? `data-master-risk-system="${escapeHtml(item.view || "settings")}" data-master-risk-target="${escapeHtml(item.target || "")}"` : `data-master-risk-project="${escapeHtml(item.projectId)}" data-master-risk-view="${escapeHtml(item.view || "company")}" data-master-risk-target="${escapeHtml(item.target || "")}" data-master-risk-action="${escapeHtml(item.actionKey || "")}"`}
            >
              <div>
                <strong>${escapeHtml(item.companyName)}</strong>
                <span>处理路径：${escapeHtml(item.nextAction)}</span>
                <small>${escapeHtml(item.detail || item.tags.join(" · "))}</small>
              </div>
              ${badge(item.tags[0] || "风险")}
            </button>
          `,
        )
        .join("")
    : '<p class="muted-text">当前没有显式风险。</p>';
  document.querySelectorAll("[data-master-risk-project]").forEach((button) => {
    button.addEventListener("click", async () => {
      const projectId = button.dataset.masterRiskProject || "";
      if (projectId) {
        await loadSnapshot(projectId);
      }
      activateView(button.dataset.masterRiskView || "company");
      renderProjects();
      const target = button.dataset.masterRiskTarget || targetForLoopAction(button.dataset.masterRiskAction || "");
      if (target) {
        window.setTimeout(() => focusWorkArea(target), 80);
      }
    });
  });
  document.querySelectorAll("[data-master-risk-system]").forEach((button) => {
    button.addEventListener("click", () => {
      activateView(button.dataset.masterRiskSystem || "settings");
      if (button.dataset.masterRiskTarget) {
        window.setTimeout(() => focusWorkArea(button.dataset.masterRiskTarget), 80);
      }
    });
  });

  const todayActions = rows
    .flatMap((row) => {
      const dueActions = (row.dueScheduleItems || []).map((item) => ({
        projectId: row.projectId,
        title: item.title || item.item_type || "计划节点",
        companyName: row.companyName,
        stage: item.item_type || row.stage,
        tone: "warn",
        meta: scheduleItemBody(item),
        isSchedule: true,
        scheduleItem: item,
        scheduleAction: scheduleActionForItem(item),
      }));
      if (dueActions.length) return dueActions;
      const targetAction = actionForRiskTags(row.riskTags, row.nextAction);
      return [{
        projectId: row.projectId,
        title: row.nextAction,
        companyName: row.companyName,
        stage: row.stage,
        tone: row.riskTags.length ? "warn" : "good",
        meta: row.latestDetectionAt || row.latestPublishedAt || "",
        isSchedule: false,
        scheduleItem: null,
        scheduleAction: targetAction,
      }];
    })
    .slice(0, 12);
  $("#masterTodayActions").innerHTML = todayActions.length
    ? todayActions
        .map(
          (item) => `
            <button
              class="master-action-item ${escapeHtml(item.tone)}"
              type="button"
              data-master-action-project="${escapeHtml(item.projectId)}"
              ${item.scheduleAction ? `data-master-action-kind="${escapeHtml(item.scheduleAction.actionKey)}"` : ""}
              ${item.scheduleItem?.schedule_id ? `data-master-schedule-id="${escapeHtml(item.scheduleItem.schedule_id)}"` : ""}
            >
              <span>${escapeHtml(item.stage)}${item.isSchedule ? " · 计划到期" : ""}</span>
              <strong>${escapeHtml(item.companyName)}</strong>
              <p>今日动作：${escapeHtml(item.title)}${item.meta ? ` · ${escapeHtml(item.meta)}` : ""}</p>
              ${item.scheduleAction ? `<em>${escapeHtml(item.scheduleAction.label)}</em>` : ""}
            </button>
          `,
        )
        .join("")
    : '<p class="muted-text">今天没有待办。</p>';
  document.querySelectorAll("[data-master-action-project]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const actionKind = button.dataset.masterActionKind || "";
        const projectId = button.dataset.masterActionProject || "";
        if (actionKind === "detect") {
          if (projectId) {
            await loadSnapshot(projectId);
          }
          activateView("delivery");
          await runDetectionNow();
          return;
        }
        if (actionKind === "link_check") {
          if (projectId) {
            await loadSnapshot(projectId);
          }
          activateView("delivery");
          await runLinkHealthCheckNow();
          return;
        }
        if (actionKind === "report") {
          if (projectId) {
            await loadSnapshot(projectId);
          }
          activateView("delivery");
          await buildReportNow();
          return;
        }
        if (actionKind === "regen") {
          if (projectId) {
            await loadSnapshot(projectId);
          }
          activateView("delivery");
          await prepareRegenerationNow();
          return;
        }
        if (projectId) {
          await loadSnapshot(projectId);
        }
        const targetView = viewForLoopAction(actionKind);
        activateView(targetView);
        renderProjects();
        const target = targetForLoopAction(actionKind);
        if (target) {
          window.setTimeout(() => focusWorkArea(target), 80);
        }
      } catch (error) {
        handleError(error);
      }
    });
  });

  const status = state.systemStatus;
  const detectionEnvironment = status?.detection_environment || {};
  const linkHealth = status?.link_health || {};
  const mediaEnvironment = status?.media_environment || {};
  const serviceRows = [
    { title: "本地工作台", ok: status?.local_api?.ok, body: status ? (status.local_api?.url || "服务地址缺失") : "系统状态读取中", impact: "页面与本地 API", pending: !status },
    { title: "流程编排", ok: status?.n8n?.ok, body: status ? (status.n8n?.ok ? "可执行工作流" : "n8n 未启动，可先走本地 API") : "系统状态读取中", impact: "自动编排/外部工作流", pending: !status },
    { title: "线上模型 API", ok: Boolean(status?.model?.online_configured), body: status ? (status.model?.online_configured ? `${status.model.online_provider_count || 0} 个接口可用` : "未配置线上模型") : "系统状态读取中", impact: "文章生成与质检", pending: !status },
    { title: "发布桥", ok: status?.publish_bridge?.ok || mediaEnvironment.enabled_count > 0, body: status ? (status.publish_bridge?.ok ? "发布桥可接收请求" : mediaEnvironment.message || "真实发布需人工门禁") : "系统状态读取中", impact: "真实发文", pending: !status },
    { title: "历史库", ok: status?.default_db?.ok, body: status ? (status.default_db?.path || "未连接") : "系统状态读取中", impact: "项目快照与追踪", pending: !status },
    { title: "计划调度", ok: status?.scheduler?.ok, body: status ? (status.scheduler?.has_runs ? `最近 ${status.scheduler?.last_executed_count || 0} 条执行 / ${status.scheduler?.last_failed_count || 0} 条失败` : "尚未运行") : "系统状态读取中", impact: "到期计划 runner", pending: !status },
    { title: "无痕环境", ok: detectionEnvironment.ok, body: detectionEnvironment.message || "检测入口尚未验证。", impact: "GEO 检测可信度", pending: !status },
    { title: "存活率巡检", ok: linkHealth.ok, body: linkHealth.message || "尚无链接巡检证据。", impact: "断链/删帖发现", pending: !status },
    { title: "飞书同步", ok: status?.feishu?.ok, body: status ? (status.feishu?.ok ? "可同步" : "未完整配置") : "系统状态读取中", impact: "客户交付同步", pending: !status },
  ];
  $("#masterActionPanel").innerHTML = serviceRows
    .map(
      ({ title, ok, body, impact, pending }) => `
        <section class="master-service-card ${escapeHtml(ratingLevel(ok, pending))}">
          <div class="master-service-head">
            <strong>${escapeHtml(title)}</strong>
            ${serviceBadge(ok, pending)}
          </div>
          <span>${escapeHtml(impact)}</span>
          <p>${escapeHtml(String(body))}</p>
        </section>
      `,
    )
    .join("");
  renderDueScheduleRunPanels();
}

function renderEmpty() {
  $("#projectTitle").textContent = "暂无项目";
  $("#statusStrip").innerHTML = "";
  $("#metrics").innerHTML = "";
  $("#keywordTable").innerHTML = "";
  $("#articleTable").innerHTML = "";
  $("#publishTable").innerHTML = "";
  $("#publishReceiptTable").innerHTML = "";
  $("#qualityTable").innerHTML = "";
  $("#linkCheckTable").innerHTML = "";
  $("#detectionTaskTable").innerHTML = "";
  $("#detectionResultTable").innerHTML = "";
  $("#deliveryMetrics").innerHTML = "";
  $("#articleReader").innerHTML = "<p>当前还没有项目。先导入客户资料，或从左侧选择历史记录。</p>";
  renderMasterWorkspace();
  renderGlobalCommandStrip();
  renderCompanyWorkspace();
  renderContentWorkspace();
  renderDeliveryWorkspace();
  renderExposure();
}

function renderAll() {
  renderProjects();
  renderHeader();
  renderMasterWorkspace();
  renderGlobalCommandStrip();
  renderMetrics();
  renderKeywords();
  renderJobs();
  renderCompanyWorkspace();
  renderArticles();
  renderContentWorkspace();
  renderContentCommandPanel();
  renderPublish();
  renderDetection();
  renderDeliveryWorkspace();
  renderExposure();
  renderSystemStatus();
  renderSettings();
  renderReader();
  renderGuide();
  renderActionLog();
}

function renderHeader() {
  const snapshot = state.snapshot || {};
  const project = snapshot.project || {};
  const company = snapshot.company || {};
  const rollup = snapshot.rollup || {};
  const hasProject = Boolean(project.project_id || company.company_id);
  const isGlobalOverview = document.getElementById("view-master")?.classList.contains("active");
  if (isGlobalOverview) {
    const rows = masterProjectRows();
    const published = rows.reduce((sum, row) => sum + row.publishedCount, 0);
    const indexed = rows.reduce((sum, row) => sum + row.indexedCount, 0);
    const rate = overviewRate(indexed, published);
    $("#projectTitle").textContent = "工作台总览";
    $("#statusStrip").innerHTML = `
      <span class="pill">${rows.length} 家公司</span>
      <span class="pill">发布 ${published}</span>
      <span class="pill ${rate !== null && rate >= 0.6 ? "good" : "warn"}">收录率 ${rate === null ? "-" : percent(rate)}</span>
    `;
    renderGlobalCommandStrip();
    return;
  }
  if (!hasProject) {
    $("#projectTitle").textContent = "GEO 主控台";
    $("#statusStrip").innerHTML = `
      <span class="pill warn">等待选择项目</span>
      <span class="pill">默认首页：主控台</span>
    `;
    renderGlobalCommandStrip();
    return;
  }

  $("#projectTitle").textContent =
    company.company_name || project.company_entity || project.customer_name || project.brand_name || "未命名公司";

  const statusClass = rollup.delivery_status === "达标待交付" ? "good" : rollup.publish_failed_count ? "bad" : "warn";
  $("#statusStrip").innerHTML = `
    <span class="pill ${statusClass}">${escapeHtml(rollup.delivery_status || project.status || "待运行")}</span>
    <span class="pill">发文 ${fmt(rollup.published_count, 0)}/${fmt(rollup.publish_count, 0)}</span>
    <span class="pill">达标 ${fmt(rollup.met_keywords, 0)}/${fmt(rollup.total_keywords, 0)}</span>
  `;
  renderGlobalCommandStrip();
}

function renderMetrics() {
  const rollup = (state.snapshot || {}).rollup || {};
  const items = [
    ["整体曝光", percent(rollup.overall_visibility)],
    ["待发布", fmt(rollup.pending_publish_count, 0)],
    ["关键词达标", `${fmt(rollup.met_keywords, 0)} / ${fmt(rollup.total_keywords, 0)}`],
    ["发布失败", fmt(rollup.publish_failed_count, 0)],
  ];

  $("#metrics").innerHTML = items
    .map(([label, value]) => `<div class="metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
    .join("");
}

function table(headers, rows, options = {}) {
  const columns = Array.isArray(headers) ? headers : [];
  const safeRows = Array.isArray(rows) ? rows : [];
  const emptyLabel = options.emptyLabel || "暂无数据";
  const summaryItems = Array.isArray(options.summaryItems) ? options.summaryItems : [];
  const tone = options.tone ? ` ${escapeHtml(options.tone)}` : "";
  const caption = options.title || options.caption || summaryItems.length || options.status
    ? `
      <caption class="ops-data-caption${tone}">
        <div class="ops-data-toolbar">
          <div>
            ${options.title ? `<strong>${escapeHtml(options.title)}</strong>` : ""}
            ${options.caption ? `<span>${escapeHtml(options.caption)}</span>` : ""}
          </div>
          <div class="ops-data-live">
            ${options.status ? `<em>${escapeHtml(options.status)}</em>` : ""}
            <b>${escapeHtml(String(safeRows.length))} 条</b>
          </div>
        </div>
        ${summaryItems.length ? `
          <div class="ops-data-summary">
            ${summaryItems
              .map((item) => {
                const itemTone = item.tone ? ` ${escapeHtml(item.tone)}` : "";
                const progress = item.progress === undefined ? "" : ` style="--meter:${Math.round(clamp01(item.progress) * 100)}%"`;
                return `
                  <div class="ops-data-summary-item${itemTone}"${progress}>
                    <span>${escapeHtml(item.label)}</span>
                    <strong>${escapeHtml(String(item.value))}</strong>
                    ${item.detail ? `<small>${escapeHtml(item.detail)}</small>` : ""}
                  </div>
                `;
              })
              .join("")}
          </div>
        ` : ""}
      </caption>
    `
    : "";
  const head = `<thead class="ops-data-head"><tr>${columns.map((item) => `<th scope="col">${escapeHtml(item)}</th>`).join("")}</tr></thead>`;
  if (!safeRows.length) {
    return `
      ${caption}
      ${head}
      <tbody class="ops-data-body">
        <tr class="ops-empty-row"><td colspan="${Math.max(columns.length, 1)}">${escapeHtml(emptyLabel)}</td></tr>
      </tbody>
    `;
  }
  return `
    ${caption}
    ${head}
    <tbody class="ops-data-body">${safeRows.join("")}</tbody>
  `;
}

function renderKeywords() {
  const keywords = (state.snapshot || {}).keywords || [];
  const metCount = keywords.filter((item) => isPositiveStatus(item.status)).length;
  const riskCount = countByText(keywords, (item) => `${item.status || ""} ${item.action || ""}`, /低|待|补|风险|异常|未/);
  const avgExposure = keywords.length ? keywords.reduce((sum, item) => sum + Number(item.exposure_rate || 0), 0) / keywords.length : 0;
  const rows = keywords.map((item) => `
    <tr>
      <td>${escapeHtml(item.keyword)}</td>
      <td>${escapeHtml(item.search_intent)}</td>
      <td>${percent(item.exposure_rate)}</td>
      <td>${percent(item.mention_rate)}</td>
      <td>${badge(item.status)}</td>
      <td>${escapeHtml(item.action)}</td>
    </tr>
  `);
  $("#keywordTable").innerHTML = table(["关键词", "意图", "曝光", "提及", "状态", "动作"], rows, {
    title: "关键词基线与投放表现",
    caption: "按曝光、提及和下一动作扫描当前项目。",
    status: riskCount ? `${riskCount} 个需处理` : "暂无明显风险",
    tone: riskCount ? "warn" : "good",
    summaryItems: [
      { label: "关键词", value: keywords.length, detail: "进入交付闭环" },
      { label: "达标", value: metCount, progress: keywords.length ? metCount / keywords.length : 0, tone: progressTone(keywords.length ? metCount / keywords.length : 0) },
      { label: "平均曝光", value: percent(avgExposure), progress: avgExposure, tone: progressTone(avgExposure) },
      { label: "待处理", value: riskCount, tone: riskCount ? "warn" : "good" },
    ],
  });
}

function renderJobs() {
  const snapshot = state.snapshot || {};
  const rollup = snapshot.rollup || {};
  const alertItems = runtimeAlertItems();
  const summaryItems = [
    `<div><strong>下一动作</strong><br>${escapeHtml(rollup.next_action || "等待流程运行")}</div>`,
    `<div><strong>最近发布</strong><br>${escapeHtml(rollup.latest_published_at || "-")}</div>`,
    `<div><strong>最近检测</strong><br>${escapeHtml(rollup.latest_detection_at || "-")}</div>`,
    ...alertItems.map(
      (item) => `<div><strong>${escapeHtml(item.label)}</strong><br>${escapeHtml(shortText(item.text, 54))}</div>`,
    ),
  ];
  $("#jobSummary").innerHTML = summaryItems.join("");
}

function renderCompanyOpsBar() {
  const snapshot = state.snapshot || {};
  const project = snapshot.project || {};
  const rollup = snapshot.rollup || {};
  const brandFacts = (state.companyWorkspace || {}).brand_facts || snapshot.brand_facts || [];
  const relatedSession = state.exposureSessions
    .filter((item) => item.source_project_id === project.project_id)
    .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0];
  const companyName = firstNonEmpty(project.company_entity, project.customer_name, project.brand_name, "未命名公司");
  const completenessItems = [
    project.company_entity || project.customer_name,
    project.product_or_service,
    project.brand_name,
    project.website,
    project.contact_name,
    project.contact_phone,
    project.target_platforms_json,
    project.exposure_threshold,
    project.mention_threshold,
  ];
  const completeness = Math.round((completenessItems.filter(Boolean).length / completenessItems.length) * 100);
  const keywordCount = (snapshot.keywords || []).length;
  const publishedCount = Number(rollup.published_count || 0);
  const publishCount = Number(rollup.publish_count || 0);
  const overallVisibility = Number(rollup.overall_visibility || 0);
  const items = [
    { label: "资料完整度", value: `${completeness}%`, progress: completeness / 100, detail: "公司 / 产品 / 联系 / 阈值" },
    { label: "基线探测", value: relatedSession ? "已完成" : "未执行", progress: relatedSession ? 1 : 0, detail: relatedSession ? "已有投放前基线" : "保存后先做基线" },
    { label: "品牌事实", value: `${brandFacts.length} 条`, progress: Math.min(1, brandFacts.length / 5), detail: "用于生成与质检" },
    { label: "发布进度", value: ratioText(publishedCount, publishCount), progress: publishCount ? publishedCount / publishCount : 0, detail: "发布队列闭合度" },
    { label: "当前曝光", value: percent(overallVisibility), progress: overallVisibility, detail: "来自最新交付汇总" },
    { label: "下一步", value: masterNextAction(project, relatedSession), progress: 0, detail: masterWorkflowStage(project, relatedSession) },
  ];
  const box = $("#companyOpsBar");
  if (!box) return;
  box.innerHTML = renderMetricStrip(items);
  const title = $("#companyWorkspaceTitle");
  if (title) title.textContent = companyName ? `${companyName} 档案` : "项目档案";
}

function setCompanyFormDefaults({ draftMode = false } = {}) {
  state.companyDraftMode = draftMode;
  [
    "companyFormCompanyId",
    "companyFormProjectId",
    "companyFormCompanyName",
    "companyFormBrandName",
    "companyFormEntity",
    "companyFormProduct",
    "companyFormWebsite",
    "companyFormContactName",
    "companyFormContactPhone",
    "companyFormRegions",
    "companyFormKeywords",
    "companyFormBannedTerms",
    "companyFormCompetitors",
    "companyFormBrandFacts",
    "companyFormNotes",
  ].forEach((id) => setFormValue(id, ""));
  setFormValue("companyFormPackageType", "30天套餐");
  setFormValue("companyFormDeliveryCycleDays", "30");
  setFormValue("companyFormTargetPlatforms", "豆包\n千问");
  setFormValue("companyFormExposureThreshold", "0.6");
  setFormValue("companyFormMentionThreshold", "0.5");
}

function renderCompanyProfileForm() {
  if (state.companyDraftMode) return;
  const workspace = state.companyWorkspace || {};
  const snapshot = state.snapshot || {};
  const company = workspace.company || snapshot.company || {};
  const project = workspace.project || snapshot.project || {};
  const profiles = workspace.profiles || snapshot.company_profiles || [];
  const profile = profiles[0] || {};
  const brandFacts = workspace.brand_facts || snapshot.brand_facts || [];
  const keywords = workspace.keywords || snapshot.keywords || [];

  if (!project.project_id && !company.company_id) {
    setCompanyFormDefaults({ draftMode: false });
    return;
  }

  setFormValue("companyFormCompanyId", company.company_id || project.company_id || "");
  setFormValue("companyFormProjectId", project.project_id || "");
  setFormValue("companyFormCompanyName", company.company_name || project.customer_name || project.company_entity || "");
  setFormValue("companyFormBrandName", project.brand_name || company.brand_name || "");
  setFormValue("companyFormEntity", project.company_entity || company.company_name || "");
  setFormValue("companyFormProduct", project.product_or_service || "");
  setFormValue("companyFormWebsite", project.website || profile.website || "");
  setFormValue("companyFormContactName", project.contact_name || profile.contact_name || "");
  setFormValue("companyFormContactPhone", project.contact_phone || profile.contact_phone || "");
  setFormValue("companyFormPackageType", project.package_type || company.package_type || "30天套餐");
  setFormValue("companyFormDeliveryCycleDays", project.delivery_cycle_days || "30");
  setFormValue("companyFormRegions", listText(project.regions_json || profile.keyword_prefixes_json));
  setFormValue("companyFormKeywords", listText(keywords, "keyword") || listText(profile.keyword_suffixes_json));
  setFormValue("companyFormBannedTerms", listText(profile.banned_terms_json));
  setFormValue("companyFormCompetitors", listText(profile.competitor_terms_json));
  setFormValue("companyFormTargetPlatforms", listText(project.target_platforms_json) || "豆包\n千问");
  setFormValue("companyFormExposureThreshold", project.exposure_threshold ?? "0.6");
  setFormValue("companyFormMentionThreshold", project.mention_threshold ?? "0.5");
  setFormValue("companyFormBrandFacts", listText(brandFacts, "statement") || profile.profile_body || "");
  setFormValue("companyFormNotes", project.notes || company.notes || profile.notes || "");
}

function renderCompanyFlowPanel({ project, company, metrics, brandFacts, relatedSession }) {
  const box = $("#companyFlowSteps");
  const actionBox = $("#companyActionPath");
  if (!box && !actionBox) return;
  const snapshot = state.snapshot || {};
  const keywords = snapshot.keywords || [];
  const rollup = snapshot.rollup || {};
  const hasCoreProfile = Boolean(
    firstNonEmpty(project.company_entity, project.customer_name, company.company_name)
      && project.product_or_service
      && firstNonEmpty(project.brand_name, company.brand_name)
      && keywords.length,
  );
  const hasBaseline = Boolean(relatedSession);
  const hasFacts = brandFacts.length >= 3;
  const hasPublishPlan = Number(rollup.publish_count || 0) > 0;
  const hasDetection = Boolean(rollup.latest_detection_at);
  const isDeliverable = /达标|已交付/.test(String(metrics.delivery_status || rollup.delivery_status || project.status || ""));
  const steps = [
    ["资料建档", hasCoreProfile ? "资料可用" : "缺少必填资料", hasCoreProfile ? "good" : "warn"],
    ["基线探测", hasBaseline ? "已建立投放前基线" : "待执行基线", hasBaseline ? "good" : "warn"],
    ["品牌事实", hasFacts ? `${brandFacts.length} 条可引用` : "待整理事实", hasFacts ? "good" : "warn"],
    ["生成发布", hasPublishPlan ? `${rollup.published_count || 0} / ${rollup.publish_count || 0}` : "待生成队列", hasPublishPlan ? "good" : "warn"],
    ["监测交付", hasDetection ? `最近 ${rollup.latest_detection_at}` : "待运行检测", hasDetection ? "good" : "warn"],
    ["报告/复投", isDeliverable ? "可准备交付" : "待达标或复投", isDeliverable ? "good" : "warn"],
  ];
  if (box) {
    box.innerHTML = renderProcessSteps(
      steps.map(([title, stateText, tone]) => ({
        title,
        state: stateText,
        tone,
        body: title === "基线探测"
          ? "必须先拿投放前数据，后续报告才有可信对比。"
          : title === "生成发布"
            ? "将公司资料转成文章、媒介和发布队列。"
            : title === "监测交付"
              ? "发布后进入无痕检测和存活率巡检。"
              : "",
      })),
      { mode: "plan", compact: true, padIndex: false, bodyLimit: 48 },
    );
  }
  const nextActions = [];
  if (!hasCoreProfile) nextActions.push(["warn", "先补齐公司、品牌、产品、核心词和目标平台，再保存档案。"]);
  if (hasCoreProfile && !hasBaseline) nextActions.push(["warn", "保存后立即执行初始基线探测，先拿投放前曝光数据。"]);
  if (hasBaseline && !hasFacts) nextActions.push(["warn", "整理至少 3 条品牌事实，供文章生成和质检引用。"]);
  if (hasBaseline && hasFacts && !hasPublishPlan) nextActions.push(["good", "进入生成发布，把核心词、模板、媒介和人工抽检编排好。"]);
  if (hasPublishPlan && !hasDetection) nextActions.push(["warn", "发布后进入监测交付，运行 T+ 检测并记录证据。"]);
  if (hasDetection && !isDeliverable) nextActions.push(["warn", "根据低曝光词和分支判断生成补发或复投任务。"]);
  if (isDeliverable) nextActions.push(["good", "指标已接近交付状态，可以生成报告并同步客户。"]);
  if (!nextActions.length) nextActions.push(["", "当前项目没有明确阻断，按右侧计划节点继续推进。"]);
  if (actionBox) {
    actionBox.innerHTML = nextActions
      .slice(0, 4)
      .map(([tone, text]) => `<div class="delivery-action-item ${escapeHtml(tone)}">${escapeHtml(text)}</div>`)
      .join("");
  }
}

function renderCompanyCommandPanel({ project, company, metrics, brandFacts, relatedSession, riskLabels }) {
  const box = $("#companyCommandPanel");
  if (!box) return;
  const snapshot = state.snapshot || {};
  const keywords = snapshot.keywords || [];
  const requiredItems = [
    ["公司名称", firstNonEmpty(project.company_entity, project.customer_name, company.company_name)],
    ["品牌名称", firstNonEmpty(project.brand_name, company.brand_name)],
    ["产品/服务", project.product_or_service],
    ["核心词", keywords.length],
    ["目标平台", listText(project.target_platforms_json)],
    ["联系方式", firstNonEmpty(project.contact_name, project.contact_phone)],
    ["风险边界", listText((state.companyWorkspace || {}).profiles?.[0]?.banned_terms_json)],
    ["品牌事实", brandFacts.length],
  ];
  const completedCount = requiredItems.filter(([, value]) => Boolean(value)).length;
  const fieldCompleteness = requiredItems.length ? completedCount / requiredItems.length : 0;
  const missing = requiredItems.filter(([, value]) => !value).map(([label]) => label);
  const hasBaseline = Boolean(relatedSession);
  const factScore = Math.min(1, brandFacts.length / 3);
  const deliveryReadiness = Math.round(((fieldCompleteness * 0.55) + (hasBaseline ? 0.25 : 0) + (factScore * 0.2)) * 100);
  const publishReady = deliveryReadiness >= 80 && hasBaseline && brandFacts.length >= 3;
  const commandSummary = publishReady
    ? "资料、基线和品牌事实已能支撑下一步。"
    : missing.length
      ? "仍需补齐关键资料后再进入投放。"
      : !hasBaseline
        ? "资料已齐，下一步必须先执行初始基线探测。"
        : brandFacts.length < 3
          ? "基线已具备，下一步补足品牌事实。"
          : "请按计划节点继续推进。";
  const cards = [
    ["资料完整度", `${Math.round(fieldCompleteness * 100)}%`, `${completedCount}/${requiredItems.length} 项可用`, fieldCompleteness >= 0.75 ? "good" : "warn"],
    ["基线探测", hasBaseline ? "已建立" : "未执行", hasBaseline ? "可做投放前 / 当前对比" : "报告缺少投放前证据", hasBaseline ? "good" : "bad"],
    ["品牌事实", `${brandFacts.length} 条`, brandFacts.length >= 3 ? "可支撑生成与质检" : "至少补足 3 条可引用事实", brandFacts.length >= 3 ? "good" : "warn"],
    ["进入生成发布", publishReady ? "可进入" : "暂缓", publishReady ? "资料可带入内容编排" : "先处理资料/基线/事实", publishReady ? "good" : "warn"],
  ];
  const nextAction = !firstNonEmpty(project.company_entity, project.customer_name, company.company_name)
    ? ["补齐公司名称", "#companyFormCompanyName"]
    : !project.product_or_service
      ? ["补齐产品/服务", "#companyFormProduct"]
      : !keywords.length
        ? ["补齐核心词", "#companyFormKeywords"]
        : !hasBaseline
          ? ["执行初始基线探测", "#companyRunBaselineBtn"]
          : brandFacts.length < 3
            ? ["生成/检验品牌事实", "#buildCompanyFactsBtn"]
            : ["进入生成发布", "#enterContentFromCompanyBtn"];
  box.innerHTML = `
    <div class="command-score ${deliveryReadiness >= 80 ? "good" : deliveryReadiness >= 50 ? "warn" : "bad"}" style="--score:${deliveryReadiness}%">
      <span>档案可交付度</span>
      <strong>${escapeHtml(String(deliveryReadiness))}%</strong>
      <p>${escapeHtml(commandSummary)}</p>
    </div>
    <div class="company-command-grid">
      ${cards
        .map(([label, value, detail, tone]) => `
          <div class="command-mini-card ${escapeHtml(tone)}">
            <span>${escapeHtml(label)}</span>
            <strong>${escapeHtml(value)}</strong>
            <p>${escapeHtml(detail)}</p>
          </div>
        `)
        .join("")}
    </div>
    <div class="command-block">
      <span>资料缺口</span>
      <p>${escapeHtml(missing.length ? missing.join("、") : "暂无关键缺口。")}</p>
    </div>
    <div class="command-block">
      <span>风险边界</span>
      <p>${riskLabels.length ? riskLabels.map((item) => `<b>${escapeHtml(item)}</b>`).join("") : "暂无显性风险；仍需维护禁用说法和负面边界。"}</p>
    </div>
    <button class="command-next-btn" type="button" data-company-command-target="${escapeHtml(nextAction[1])}">
      ${escapeHtml(nextAction[0])}
    </button>
  `;
  const nextButton = box.querySelector("[data-company-command-target]");
  nextButton?.addEventListener("click", () => {
    const target = nextButton.dataset.companyCommandTarget || "";
    const targetEl = target ? document.querySelector(target) : null;
    if (targetEl?.click && targetEl.tagName === "BUTTON") {
      targetEl.click();
      return;
    }
    if (target) focusWorkArea(target);
  });
}

function renderContentControlSurfaces() {
  renderContentPlanner();
  renderContentFlow();
  renderContentCommandPanel();
  renderPostPublishControl();
}

function collectCompanyProfilePayload() {
  const coreKeywords = multilineList(formValue("companyFormKeywords"));
  const companyName = formValue("companyFormCompanyName");
  const productOrService = formValue("companyFormProduct");
  if (!companyName) throw new Error("请先填写公司名称。");
  if (!productOrService) throw new Error("请先填写产品或服务。");
  if (!coreKeywords.length) throw new Error("至少填写 1 个核心词。");
  return {
    db_path: state.dbPath,
    company_id: formValue("companyFormCompanyId"),
    project_id: formValue("companyFormProjectId"),
    company_name: companyName,
    brand_name: formValue("companyFormBrandName") || companyName,
    company_entity: formValue("companyFormEntity") || companyName,
    project_name: `${companyName} GEO 项目`,
    product_or_service: productOrService,
    website: formValue("companyFormWebsite"),
    contact_name: formValue("companyFormContactName"),
    contact_phone: formValue("companyFormContactPhone"),
    package_type: formValue("companyFormPackageType") || "30天套餐",
    delivery_cycle_days: numericFormValue("companyFormDeliveryCycleDays") || 30,
    exposure_threshold: numericFormValue("companyFormExposureThreshold") || 0.6,
    mention_threshold: numericFormValue("companyFormMentionThreshold") || 0.5,
    regions: multilineList(formValue("companyFormRegions")),
    core_keywords: coreKeywords,
    banned_terms: multilineList(formValue("companyFormBannedTerms")),
    competitor_terms: multilineList(formValue("companyFormCompetitors")),
    target_platforms: multilineList(formValue("companyFormTargetPlatforms")),
    brand_facts: multilineList(formValue("companyFormBrandFacts")),
    notes: formValue("companyFormNotes"),
  };
}

function buildCompanyFactsPreview() {
  const payload = collectCompanyProfilePayload();
  const generatedFacts = [
    payload.brand_name ? `品牌正式名称为${payload.brand_name}` : "",
    payload.product_or_service ? `主营产品/服务为${payload.product_or_service}` : "",
    payload.company_entity ? `公司主体为${payload.company_entity}` : "",
    payload.website ? `官网为${payload.website}` : "",
    payload.regions.length ? `重点地域为${payload.regions.join("、")}` : "",
  ];
  const facts = uniqueStrings([...payload.brand_facts, ...generatedFacts]);
  setFormValue("companyFormBrandFacts", facts.join("\n"));
  addActionLog("品牌事实", `已整理 ${facts.length} 条品牌事实。`, facts.length >= 3 ? "good" : "warn");
  showToast("品牌事实已整理");
  return { fact_count: facts.length };
}

function companyProfileToIntake(payload) {
  return {
    customer_name: payload.company_name,
    project_name: payload.project_name,
    brand_name: payload.brand_name,
    product_or_service: payload.product_or_service,
    company_entity: payload.company_entity,
    website: payload.website,
    contact_name: payload.contact_name,
    contact_phone: payload.contact_phone,
    regions: payload.regions,
    core_keywords: payload.core_keywords,
    banned_terms: payload.banned_terms,
    competitor_terms: payload.competitor_terms,
    target_platforms: payload.target_platforms.length ? payload.target_platforms : ["豆包", "千问"],
    delivery_cycle_days: payload.delivery_cycle_days,
    exposure_threshold: payload.exposure_threshold,
    mention_threshold: payload.mention_threshold,
    notes: payload.notes,
    brand_facts: payload.brand_facts,
  };
}

async function saveCompanyProfile(options = {}) {
  const payload = collectCompanyProfilePayload();
  const result = await postJson("/api/companies", payload);
  state.companyDraftMode = false;
  if (result.db_path) {
    state.dbPath = result.db_path;
    setFormValue("dbPath", state.dbPath);
  }
  if (result.project_id) state.selectedProjectId = result.project_id;
  await loadProjects();
  await loadCompanyIndex();
  if (!options.quiet) {
    addActionLog("公司档案", `${payload.company_name} 已保存。`, "good");
    showToast("公司档案已保存");
  }
  return { ...result, input_payload: payload };
}

function knowledgeSections() {
  return [
    { key: "company", label: "基础信息", description: "公司身份、产品、地域和业务上下文。" },
    { key: "brand_facts", label: "品牌事实", description: "可引用事实、来源和审核状态。" },
    { key: "optimization_directions", label: "优化方向", description: "优化对象、用户问题和目标指标。" },
    { key: "competitors", label: "竞品配置", description: "竞品、替代方案和对比维度。" },
  ];
}

function knowledgeState() {
  return state.companyKnowledge || {
    company: {},
    brand_facts: [],
    optimization_directions: [],
    competitors: [],
  };
}

function knowledgeLineList(value) {
  return Array.isArray(value) ? value.filter(Boolean) : [];
}

function knowledgeRowsText(rows, keys) {
  return knowledgeLineList(rows)
    .map((row) => keys.map((key) => String(row?.[key] || "").replace(/[|\n]/g, " ")).join(" | "))
    .join("\n");
}

function parseKnowledgeRows(value, keys) {
  return String(value || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const parts = line.split("|").map((item) => item.trim());
      return Object.fromEntries(keys.map((key, index) => [key, parts[index] || ""]));
    });
}

function renderKnowledgeRead(section, knowledge) {
  const company = knowledge.company || {};
  if (section === "company") {
    const fields = [
      ["公司全称", company.company_name],
      ["品牌名称", company.brand_name],
      ["公司主体", company.company_entity],
      ["产品 / 服务", company.product_or_service],
      ["重点地域", (company.regions || []).join("、")],
      ["核心词", (company.core_keywords || []).join("、")],
      ["官网", company.website],
      ["联系方式", [company.contact_name, company.contact_phone].filter(Boolean).join(" / ")],
    ];
    return `
      <div class="knowledge-read-head"><h3>公司档案</h3><span>已保存资料</span></div>
      <div class="knowledge-field-grid">
        ${fields.map(([label, value]) => `<div class="knowledge-read-field"><span>${escapeHtml(label)}</span><strong>${escapeHtml(fmt(value))}</strong></div>`).join("")}
      </div>
      <div class="knowledge-read-note"><span>使用边界</span><p>${escapeHtml(fmt(company.notes, "暂未记录额外说明。"))}</p></div>
    `;
  }
  if (section === "brand_facts") {
    const facts = knowledgeLineList(knowledge.brand_facts);
    return `
      <div class="knowledge-read-head"><h3>品牌事实</h3><span>${facts.length} 条资料</span></div>
      <div class="knowledge-card-list">
        ${facts.map((item) => `
          <article class="knowledge-read-card">
            <div class="knowledge-card-top"><strong>${escapeHtml(item.fact_type || "品牌事实")}</strong>${badge(item.status || "待审核")}</div>
            <p>${escapeHtml(item.statement || "")}</p>
            <small>${escapeHtml(item.source || "未记录来源")}</small>
          </article>
        `).join("") || '<div class="knowledge-empty">暂无品牌事实，进入编辑模式后添加。</div>'}
      </div>
    `;
  }
  if (section === "optimization_directions") {
    const rows = knowledgeLineList(knowledge.optimization_directions);
    return `
      <div class="knowledge-read-head"><h3>优化方向</h3><span>${rows.length} 个方向</span></div>
      <div class="knowledge-card-list">
        ${rows.map((item) => `
          <article class="knowledge-read-card">
            <div class="knowledge-card-top"><strong>${escapeHtml(item.object_type || "未分类对象")}</strong>${badge(item.status || "规划中")}</div>
            <p>${escapeHtml(item.problem || "未记录用户问题")}</p>
            <small>${escapeHtml([item.keywords, item.target].filter(Boolean).join(" · ") || "未记录关键词和目标")}</small>
          </article>
        `).join("") || '<div class="knowledge-empty">暂无优化方向，进入编辑模式后添加。</div>'}
      </div>
    `;
  }
  const competitors = knowledgeLineList(knowledge.competitors);
  return `
    <div class="knowledge-read-head"><h3>竞品配置</h3><span>${competitors.length} 个对象</span></div>
    <div class="knowledge-card-list">
      ${competitors.map((item) => `
        <article class="knowledge-read-card">
          <div class="knowledge-card-top"><strong>${escapeHtml(item.name || "未命名对象")}</strong>${badge(item.type || "竞品")}</div>
          <p>${escapeHtml(item.notes || "暂无备注")}</p>
          <small>${escapeHtml(item.dimensions || "未记录对比维度")}</small>
        </article>
      `).join("") || '<div class="knowledge-empty">暂无竞品配置，进入编辑模式后添加。</div>'}
    </div>
  `;
}

function renderKnowledgeEdit(section, knowledge) {
  const company = knowledge.company || {};
  if (section === "company") {
    const fields = [
      ["company_name", "公司全称", "text"],
      ["brand_name", "品牌名称", "text"],
      ["company_entity", "公司主体", "text"],
      ["product_or_service", "产品 / 服务", "text"],
      ["website", "官网", "text"],
      ["contact_name", "联系人", "text"],
      ["contact_phone", "联系电话", "text"],
      ["regions", "重点地域（每行一项）", "textarea"],
      ["core_keywords", "核心词（每行一项）", "textarea"],
      ["target_platforms", "目标平台（每行一项）", "textarea"],
      ["banned_terms", "禁用说法（每行一项）", "textarea"],
      ["notes", "备注", "textarea"],
    ];
    return `
      <div class="knowledge-edit-head"><h3>编辑公司档案</h3><span>保存后会同步运行数据库和公司资料库</span></div>
      <div class="knowledge-edit-grid">
        ${fields.map(([key, label, type]) => `
          <label class="knowledge-edit-field ${type === "textarea" ? "wide" : ""}">
            <span>${escapeHtml(label)}</span>
            ${type === "textarea"
              ? `<textarea data-knowledge-company="${escapeHtml(key)}">${escapeHtml(Array.isArray(company[key]) ? company[key].join("\n") : company[key] || "")}</textarea>`
              : `<input data-knowledge-company="${escapeHtml(key)}" value="${escapeHtml(company[key] || "")}" />`}
          </label>
        `).join("")}
      </div>
    `;
  }
  const config = section === "brand_facts"
    ? { title: "编辑品牌事实", hint: "类型 | 事实内容 | 来源 | 状态", key: "brand_facts", keys: ["fact_type", "statement", "source", "status"], rows: knowledge.brand_facts }
    : section === "optimization_directions"
      ? { title: "编辑优化方向", hint: "优化对象 | 用户问题 | 关键词 | 目标 | 状态", key: "optimization_directions", keys: ["object_type", "problem", "keywords", "target", "status"], rows: knowledge.optimization_directions }
      : { title: "编辑竞品配置", hint: "名称 | 类型 | 对比维度 | 备注", key: "competitors", keys: ["name", "type", "dimensions", "notes"], rows: knowledge.competitors };
  return `
    <div class="knowledge-edit-head"><h3>${escapeHtml(config.title)}</h3><span>${escapeHtml(config.hint)}</span></div>
    <label class="knowledge-edit-field wide">
      <span>资料条目</span>
      <textarea class="knowledge-bulk-editor" data-knowledge-list="${escapeHtml(config.key)}" placeholder="每行一条，使用 | 分隔字段">${escapeHtml(knowledgeRowsText(config.rows, config.keys))}</textarea>
    </label>
    <div class="knowledge-edit-help">每行保存为一个结构化条目。阅读模式只展示已保存内容，编辑模式才允许修改。</div>
  `;
}

function renderKnowledgeHub() {
  const hub = $("#companyKnowledgeHub");
  if (!hub) return;
  const knowledge = knowledgeState();
  const sections = knowledgeSections();
  if (!sections.some((item) => item.key === state.knowledgeSection)) state.knowledgeSection = "company";
  const tabs = $("#knowledgeTabs");
  const side = $("#knowledgeSide");
  const content = $("#knowledgeContent");
  if (!tabs || !side || !content) return;
  tabs.innerHTML = sections.map((item) => `
    <button class="knowledge-tab${state.knowledgeSection === item.key ? " active" : ""}" type="button" data-knowledge-section="${item.key}">${escapeHtml(item.label)}</button>
  `).join("");
  const active = sections.find((item) => item.key === state.knowledgeSection) || sections[0];
  side.innerHTML = `
    <div class="knowledge-side-title">${escapeHtml(active.label)}</div>
    <p>${escapeHtml(active.description)}</p>
    <div class="knowledge-side-state">${state.knowledgeMode === "read" ? "阅读模式 · 内容受保护" : "编辑模式 · 可保存变更"}</div>
  `;
  content.innerHTML = state.knowledgeMode === "read"
    ? renderKnowledgeRead(active.key, knowledge)
    : `${renderKnowledgeEdit(active.key, knowledge)}<div class="knowledge-save-row"><button id="saveKnowledgeBtn" type="button">保存当前分区</button><button class="ghost" id="cancelKnowledgeEditBtn" type="button">取消</button></div>`;
  tabs.querySelectorAll("[data-knowledge-section]").forEach((button) => {
    button.addEventListener("click", () => {
      state.knowledgeSection = button.dataset.knowledgeSection || "company";
      renderKnowledgeHub();
    });
  });
  $("#saveKnowledgeBtn")?.addEventListener("click", () => saveKnowledgeFromEditor().catch(handleError));
  $("#cancelKnowledgeEditBtn")?.addEventListener("click", () => {
    state.knowledgeMode = "read";
    renderKnowledgeHub();
  });
  document.querySelectorAll("[data-knowledge-mode]").forEach((button) => {
    button.classList.toggle("active", button.dataset.knowledgeMode === state.knowledgeMode);
    button.classList.toggle("ghost", button.dataset.knowledgeMode !== state.knowledgeMode);
  });
}

async function loadCompanyKnowledge() {
  if (!state.selectedProjectId) {
    state.companyKnowledge = null;
    return;
  }
  const query = `${dbQuery()}&project_id=${encodeURIComponent(state.selectedProjectId)}`.replace(/^&/, "");
  const payload = await fetchJson(`/api/company-knowledge?${query}`);
  state.companyKnowledge = payload.knowledge || null;
}

function knowledgeEditorPayload() {
  const current = JSON.parse(JSON.stringify(knowledgeState()));
  const active = state.knowledgeSection;
  if (active === "company") {
    document.querySelectorAll("[data-knowledge-company]").forEach((element) => {
      const key = element.dataset.knowledgeCompany;
      current.company[key] = element.tagName === "TEXTAREA" ? multilineList(element.value) : element.value.trim();
    });
  } else {
    const textarea = document.querySelector(`[data-knowledge-list="${active}"]`);
    const keys = active === "brand_facts"
      ? ["fact_type", "statement", "source", "status"]
      : active === "optimization_directions"
        ? ["object_type", "problem", "keywords", "target", "status"]
        : ["name", "type", "dimensions", "notes"];
    current[active] = parseKnowledgeRows(textarea?.value || "", keys);
  }
  return current;
}

async function saveKnowledgeFromEditor() {
  if (!state.selectedProjectId) throw new Error("请先选择公司项目。");
  const knowledge = knowledgeEditorPayload();
  const result = await postJson("/api/company-knowledge", {
    db_path: state.dbPath,
    project_id: state.selectedProjectId,
    knowledge,
  });
  state.companyKnowledge = result.knowledge || knowledge;
  state.knowledgeMode = "read";
  await Promise.all([loadProjects(), loadCompanyIndex()]);
  if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
  addActionLog("公司知识库", `${knowledgeSections().find((item) => item.key === state.knowledgeSection)?.label || "资料"} 已保存。`, "good");
  showToast("资料已保存");
  return result;
}

async function enterContentFromCompany() {
  const result = await saveCompanyProfile({ quiet: true });
  const intakePayload = companyProfileToIntake(result.input_payload || collectCompanyProfilePayload());
  $("#intakeJson").value = JSON.stringify(intakePayload, null, 2);
  $("#runOutputDir").value = defaultOutputDir();
  renderIntakePreview();
  renderContentPlanner();
  activateView("content");
  addActionLog("进入生成发布", `${intakePayload.company_entity} 已带入文章生成。`, "good");
  showToast("已进入生成发布");
  return result;
}

function renderCompanyWorkspace() {
  const workspace = state.companyWorkspace || {};
  const snapshot = state.snapshot || {};
  const company = workspace.company || snapshot.company || {};
  const project = workspace.project || snapshot.project || {};
  const operations = workspace.operations || {};
  const metrics = workspace.metrics || {};
  const relatedSession = state.exposureSessions
    .filter((item) => item.source_project_id === project.project_id)
    .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0];

  const meta = $("#companyWorkspaceMeta");
  if (meta) {
    meta.textContent = [
      project.product_or_service,
      project.package_type || company.package_type,
      metrics.delivery_status || project.status,
      ]
        .filter(Boolean)
        .join(" · ") || "维护公司资料、客户沟通、跟进计划和交付指标。";
  }
  renderCompanyOpsBar();
  renderKnowledgeHub();

  const profileBox = $("#companyProfileSummary");
  if (profileBox) {
    const rows = [
      ["产品/服务", project.product_or_service],
      ["官网", project.website],
      ["联系人", [project.contact_name, project.contact_phone].filter(Boolean).join(" / ")],
      ["套餐", project.package_type || company.package_type],
    ];
    profileBox.innerHTML = rows
      .map(([label, value]) => `
        <div>
          <span>${escapeHtml(label)}</span>
          <strong>${escapeHtml(fmt(value))}</strong>
        </div>
      `)
      .join("");
  }

  const brandFacts = workspace.brand_facts || snapshot.brand_facts || [];
  renderCompanyFlowPanel({ project, company, metrics, brandFacts, relatedSession });
  const riskLabels = uniqueStrings([...(operations.current_risks || []), ...runtimeRiskLabels()]);
  renderCompanyCommandPanel({ project, company, metrics, brandFacts, relatedSession, riskLabels });
  const factList = $("#brandFactList");
  if (factList) {
    factList.innerHTML = brandFacts.length
      ? brandFacts
          .slice(0, 8)
          .map((item) => `<div class="fact-item">${escapeHtml(item.statement || item.fact || "")}</div>`)
          .join("")
      : '<p class="muted-text">暂无品牌事实。</p>';
  }

  const jobSummary = $("#jobSummary");
  if (jobSummary && riskLabels.length) {
    jobSummary.innerHTML += `<div><strong>当前风险</strong><br>${riskLabels.map((item) => badge(item)).join(" ")}</div>`;
  }

  renderTimelineList("#touchpointList", operations.recent_touchpoints || [], {
    empty: "暂无沟通记录。",
    title: (item) => item.summary || item.touchpoint_type,
    meta: (item) => [item.touchpoint_type, item.owner, item.contact_at].filter(Boolean).join(" · "),
    body: (item) => item.notes || (item.next_follow_at ? `下次跟进：${item.next_follow_at}` : ""),
  });

  const scheduleItems = [
    ...(operations.schedule_items || []),
    ...(operations.suggested_schedule_items || []).filter(
      (suggestion) => !(operations.schedule_items || []).some((item) => item.item_type === suggestion.item_type),
    ),
  ];
  const schedulePanel = $("#schedulePanel");
  if (schedulePanel) {
    const suggestedCount = (operations.suggested_schedule_items || []).filter(
      (suggestion) => !(operations.schedule_items || []).some((item) => item.item_type === suggestion.item_type),
    ).length;
    schedulePanel.innerHTML = `
      <div class="section-head">
        <div>
          <h2>计划节点</h2>
          <p class="muted-text">把 T+、周检、月检、反馈和补发节点落到当前项目里。</p>
        </div>
        <button id="acceptScheduleSuggestionsBtn" type="button" ${suggestedCount ? "" : "disabled"}>${suggestedCount ? "采纳系统建议" : "系统建议已落库"}</button>
      </div>
      <div id="scheduleList" class="schedule-list"></div>
    `;
    const acceptBtn = $("#acceptScheduleSuggestionsBtn");
    if (acceptBtn) {
      acceptBtn.addEventListener("click", () => acceptSuggestedScheduleItems().catch(handleError));
    }
  }
  renderTimelineList("#scheduleList", scheduleItems, {
    empty: "暂无计划节点。",
    title: (item) => item.title || item.item_type,
    meta: (item) => [item.item_type, item.status, item.due_at].filter(Boolean).join(" · "),
    body: (item) => item.notes || "",
  });
  renderCompanyProfileForm();
}

async function acceptSuggestedScheduleItems() {
  requireProject();
  const result = await postJson("/api/company-schedule-items/accept-suggestions", selectedProjectPayload({}));
  await loadCompanyIndex();
  await loadProjects();
  addActionLog("计划节点", `已采纳 ${result.accepted_count || 0} 条系统建议计划。`, result.accepted_count ? "good" : "warn");
  showToast(result.accepted_count ? "系统建议已采纳" : "没有可采纳的系统建议");
  return result;
}

async function runDueScheduleItemsNow(options = {}) {
  const payload = {
    db_path: state.dbPath,
    project_id: options.currentProjectOnly ? state.selectedProjectId : "",
    limit: options.limit || 12,
    force: true,
    dry_run: Boolean(options.dryRun),
  };
  const result = await postJson("/api/run-due-schedule-items", payload);
  state.lastDueScheduleRun = {
    ...result,
    ran_at: new Date().toLocaleString("zh-CN", { hour12: false }),
  };
  addActionLog(
    "到期计划",
    `到期 ${result.due_count || 0} 条，执行 ${result.executed_count || 0} 条，完成 ${result.completed_count || 0} 条，失败 ${result.failed_count || 0} 条。`,
    result.failed_count ? "bad" : result.executed_count ? "good" : "warn",
  );
  showToast(result.failed_count ? "到期计划执行完成，有失败项" : "到期计划已执行");
  await Promise.all([loadProjects(), loadCompanyIndex(), loadSystemStatus()]);
  if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
  renderDueScheduleRunPanels();
  renderSettingsReadinessPanel();
  return result;
}

function renderDueScheduleRunPanels() {
  const boxes = document.querySelectorAll("[data-due-schedule-run-panel]");
  if (!boxes.length) return;
  const result = state.lastDueScheduleRun;
  const html = result
    ? `
      <div class="due-run-head">
        <div>
          <span class="section-kicker">最近执行</span>
          <strong>${escapeHtml(result.ran_at || "刚刚")}</strong>
        </div>
        ${badge((result.failed_count || 0) ? "执行失败" : (result.executed_count || 0) ? "已完成" : "无可执行")}
      </div>
      <div class="due-run-metrics">
        <div><span>到期</span><strong>${escapeHtml(result.due_count || 0)}</strong></div>
        <div><span>执行</span><strong>${escapeHtml(result.executed_count || 0)}</strong></div>
        <div><span>完成</span><strong>${escapeHtml(result.completed_count || 0)}</strong></div>
        <div><span>失败</span><strong>${escapeHtml(result.failed_count || 0)}</strong></div>
      </div>
      <div class="due-run-list">
        ${(result.results || []).slice(0, 5).map((item) => `
          <div class="due-run-item ${escapeHtml(item.status || "")}">
            <span>${escapeHtml(item.action_key || "open")}</span>
            <strong>${escapeHtml(item.title || item.item_type || "计划节点")}</strong>
            <em>${escapeHtml(item.status || "pending")}${item.message ? ` · ${escapeHtml(item.message)}` : ""}</em>
          </div>
        `).join("") || '<p class="muted-text">没有到期计划被执行。</p>'}
      </div>
    `
    : `
      <div class="due-run-empty">
        <span class="section-kicker">等待执行</span>
        <strong>尚未运行到期计划</strong>
        <p class="muted-text">点击“运行到期计划”后，这里会显示执行、完成和失败数量。</p>
      </div>
    `;
  boxes.forEach((box) => {
    box.innerHTML = html;
  });
}

function renderTimelineList(selector, items, config) {
  const box = $(selector);
  if (!box) return;
  if (!items.length) {
    box.innerHTML = `<p class="muted-text">${escapeHtml(config.empty)}</p>`;
    return;
  }
  box.innerHTML = items
    .slice(0, 12)
    .map((item) => `
      <div class="timeline-item ${item.source === "system_suggestion" ? "suggested" : ""}">
        <span>${escapeHtml(config.meta(item) || "-")}</span>
        <strong>${escapeHtml(config.title(item) || "-")}</strong>
        ${config.body(item) ? `<p>${escapeHtml(config.body(item))}</p>` : ""}
      </div>
    `)
    .join("");
}

function renderArticles() {
  renderArticleFilters();
  const allArticles = (state.snapshot || {}).article_tasks || [];
  const articles = allArticles.filter((item) => {
    const keywordOk = !state.articleKeywordFilter || item.keyword === state.articleKeywordFilter;
    const statusOk = !state.articleStatusFilter || item.status === state.articleStatusFilter;
    return keywordOk && statusOk;
  });
  const generatedCount = countByText(articles, (item) => item.status, /已生成|生成|draft|ready|pending|待/);
  const publishedCount = countByText(articles, (item) => item.status, /已发布|published|完成|done/);
  const blockedCount = countByText(articles, (item) => item.status, /失败|异常|退回|blocked|failed|risk/);
  const filterText = [state.articleKeywordFilter, state.articleStatusFilter].filter(Boolean).join(" / ");
  const rows = articles.map((item) => {
    const active = state.selectedArticle && state.selectedArticle.article_task_id === item.article_task_id ? " class=\"clickable active-row\"" : " class=\"clickable\"";
    return `
      <tr${active} data-article-id="${escapeHtml(item.article_task_id)}">
        <td>${escapeHtml(item.title)}</td>
        <td>${escapeHtml(item.keyword)}</td>
        <td>${escapeHtml(templateDisplayName(item.template_hint))}</td>
        <td>${badge(item.status)}</td>
        <td>${escapeHtml(channelDisplayName(item.assigned_channel_name))}</td>
      </tr>
    `;
  });
  $("#articleTable").innerHTML = table(["标题", "关键词", "模板", "状态", "渠道"], rows, {
    title: "文章生产队列",
    caption: "选择文章后进入正文、质检和发布确认。",
    status: filterText ? `筛选：${filterText}` : "全部文章",
    tone: blockedCount ? "bad" : "good",
    summaryItems: [
      { label: "当前显示", value: articles.length, detail: `总计 ${allArticles.length} 篇` },
      { label: "可推进", value: generatedCount, progress: articles.length ? generatedCount / articles.length : 0, tone: progressTone(articles.length ? generatedCount / articles.length : 0) },
      { label: "已发布", value: publishedCount, progress: articles.length ? publishedCount / articles.length : 0, tone: progressTone(articles.length ? publishedCount / articles.length : 0) },
      { label: "异常", value: blockedCount, tone: blockedCount ? "bad" : "good" },
    ],
  });
  $("#articleTable").querySelectorAll("[data-article-id]").forEach((row) => {
    row.addEventListener("click", () => {
      const article = (state.snapshot.article_tasks || []).find((item) => item.article_task_id === row.dataset.articleId);
      state.selectedArticle = article || null;
      renderReader();
      renderContentPlanner();
    });
  });
}

function setOptions(select, values, currentValue, allLabel) {
  const uniqueValues = [...new Set(values.filter((item) => String(item || "").trim()))];
  select.innerHTML = [
    `<option value="">${escapeHtml(allLabel)}</option>`,
    ...uniqueValues.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`),
  ].join("");
  select.value = uniqueValues.includes(currentValue) ? currentValue : "";
}

function setRichOptions(select, rows, currentValue, placeholder, valueKey, labelBuilder) {
  if (!select) return;
  const values = rows.map((item) => String(item[valueKey] || "")).filter(Boolean);
  select.innerHTML = [
    `<option value="">${escapeHtml(placeholder)}</option>`,
    ...rows.map((item) => {
      const value = String(item[valueKey] || "");
      return `<option value="${escapeHtml(value)}">${escapeHtml(labelBuilder(item))}</option>`;
    }),
  ].join("");
  select.value = values.includes(currentValue) ? currentValue : values[0] || "";
}

function isSettingEnabled(item) {
  return item?.enabled !== false && item?.enabled !== 0 && item?.enabled !== "0";
}

function settingRows(key) {
  const rows = settingsData()[key];
  return Array.isArray(rows) ? rows : [];
}

function enabledSettingRows(key) {
  const rows = settingRows(key);
  const enabled = rows.filter(isSettingEnabled);
  return enabled.length ? enabled : rows;
}

function enabledTemplates() {
  return enabledSettingRows("article_templates");
}

function enabledAiProviders() {
  return enabledSettingRows("ai_providers").filter((item) => !["ollama", "template", "template-only"].includes(String(item.provider_type || "").toLowerCase()));
}

function enabledMediaPlatforms() {
  return enabledSettingRows("media_platforms");
}

function mediaRecommendationScore(item, context = {}) {
  let score = Number(item.priority || 0);
  const notes = String(item.notes || "");
  const priceRule = String(item.price_rule || "");
  const mode = String(item.publish_mode || "");
  const testedOk = String(item.last_test_status || "") === "ok";
  const taskCount = Number(context.taskCount || 0);
  if (testedOk) score += 18;
  if (/api|bridge|webhook|auto|自动/i.test(mode)) score += 10;
  if (/补发|失败补|重发|保收录|收录承诺/.test(notes + priceRule)) score += 12;
  if (/行业|本地|企业|品牌|权威|新闻|门户|垂直/.test(notes)) score += 8;
  if (priceRule) score += 5;
  if (item.requires_confirm === false || item.requires_confirm === 0) score += 3;
  if (taskCount) score += Math.min(12, taskCount * 2);
  return Math.max(0, Math.round(score));
}

function mediaRecommendationReasons(item, context = {}) {
  const reasons = [];
  const notes = String(item.notes || "");
  const priceRule = String(item.price_rule || "");
  if (String(item.last_test_status || "") === "ok") reasons.push("接口已通过");
  if (item.priority !== undefined && item.priority !== null) reasons.push(`优先级 ${item.priority}`);
  if (priceRule) reasons.push(shortText(priceRule, 22));
  if (/补发|失败补|重发|保收录|收录承诺/.test(notes + priceRule)) reasons.push("有补发/收录规则");
  if (/行业|本地|企业|品牌|权威|新闻|门户|垂直/.test(notes)) reasons.push("行业适配");
  if (context.taskCount) reasons.push(`队列 ${context.taskCount} 篇`);
  return reasons.slice(0, 4);
}

function rankedMediaRecommendations(mediaRows, publishTasks = []) {
  return mediaRows
    .map((item) => {
      const platformId = String(item.platform_id || "").trim();
      const taskCount = publishTasks.filter((task) => String(task.platform_key || "").trim() === platformId).length;
      const context = { taskCount };
      return {
        ...item,
        recommendation_score: mediaRecommendationScore(item, context),
        recommendation_reasons: mediaRecommendationReasons(item, context),
        task_count: taskCount,
      };
    })
    .sort((left, right) => {
      if (right.recommendation_score !== left.recommendation_score) return right.recommendation_score - left.recommendation_score;
      return String(left.platform_name || "").localeCompare(String(right.platform_name || ""));
    });
}

function selectedMediaPlatformIds() {
  return Array.from(document.querySelectorAll("#contentPlanMediaOptions input[type='checkbox']:checked"))
    .map((input) => input.value)
    .filter(Boolean);
}

function applyRecommendedMedia(platformId) {
  const id = String(platformId || "").trim();
  if (!id) return;
  const input = Array.from(document.querySelectorAll("#contentPlanMediaOptions input[type='checkbox']"))
    .find((item) => item.value === id);
  if (!input) return;
  input.checked = true;
  input.closest(".media-option")?.classList.add("selected");
  if ($("#channelsPerKeyword")) {
    $("#channelsPerKeyword").value = String(Math.max(1, selectedMediaPlatformIds().length));
  }
  renderContentControlSurfaces();
  addActionLog("智能媒介推荐", `已采用媒介：${platformDisplayName(enabledMediaPlatforms().find((item) => item.platform_id === id) || { platform_name: id })}`, "good");
  showToast("已采用推荐媒介");
}

function appendUniqueLine(textarea, value) {
  if (!textarea) return;
  const line = String(value || "").trim();
  if (!line) return;
  const lines = lineList(textarea.value);
  if (!lines.includes(line)) lines.push(line);
  textarea.value = lines.join("\n");
}

function applyQualityIssueChip(button) {
  appendUniqueLine($("#qualityIssues"), button.dataset.qualityIssue);
  appendUniqueLine($("#qualitySuggestions"), button.dataset.qualitySuggestion);
  $("#qualityStatus").value = "需修复";
  const score = Number($("#qualityScore")?.value || 0);
  if (!score || score > 70) $("#qualityScore").value = "60";
  renderContentControlSurfaces();
}

function intakeContentPlan() {
  try {
    const payload = parseIntakeJson();
    return payload.content_plan && typeof payload.content_plan === "object" ? payload.content_plan : {};
  } catch (_error) {
    return {};
  }
}

function renderPlannerSelect(select, rows, currentValue, placeholder, valueKey, labelBuilder) {
  if (!select) return "";
  const normalized = String(currentValue || "").trim();
  const selected = rows.find((item) => {
    const value = String(item[valueKey] || "").trim();
    return value === normalized || String(item.template_name || item.provider_name || item.platform_name || "").trim() === normalized;
  });
  select.innerHTML = [
    `<option value="">${escapeHtml(placeholder)}</option>`,
    ...rows.map((item) => {
      const value = String(item[valueKey] || "").trim();
      return `<option value="${escapeHtml(value)}">${escapeHtml(labelBuilder(item))}</option>`;
    }),
  ].join("");
  select.value = selected ? String(selected[valueKey] || "") : "";
  return select.value;
}

function buildContentPlanPayload() {
  const templates = enabledTemplates();
  const providers = enabledAiProviders();
  const mediaRows = rankedMediaRecommendations(enabledMediaPlatforms(), publishTasks);
  const templateId = $("#contentPlanTemplate")?.value || "";
  const providerId = $("#contentPlanModel")?.value || "";
  const template = templates.find((item) => item.template_id === templateId) || {};
  const provider = providers.find((item) => item.provider_id === providerId) || {};
  const mediaIds = selectedMediaPlatformIds();
  const mediaPlatforms = mediaIds.map((platformId) => {
    const row = mediaRows.find((item) => item.platform_id === platformId) || {};
    return {
      platform_id: platformId,
      platform_name: row.platform_name || platformId,
      publish_mode: row.publish_mode || "",
      vendor_name: row.vendor_name || "",
      price_rule: row.price_rule || "",
      requires_confirm: row.requires_confirm !== false && row.requires_confirm !== 0,
    };
  });
  const reviewArticleId = $("#contentPlanReviewArticle")?.value || "";
  return {
    planner_version: "content-planner-v1",
    default_template_id: template.template_id || "",
    default_template_name: template.template_name || "",
    generation_provider_id: provider.provider_id || "",
    generation_provider_name: provider.provider_name || "",
    generation_model_name: provider.model_name || "",
    media_platforms: mediaPlatforms,
    manual_review: {
      article_task_id: reviewArticleId,
      status: reviewArticleId ? "待抽检" : "未选择",
    },
    publish_confirmed: readPublishConfirmed(),
    updated_at: new Date().toISOString(),
  };
}

function renderContentPlanner() {
  const summaryBox = $("#contentPlanSummary");
  if (!summaryBox) return;

  const existingMediaSelection = selectedMediaPlatformIds();
  let payload = {};
  let validation = { errors: ["客户资料未填写"], warnings: [], keywords: [], platforms: [], facts: [], estimatedArticles: 0 };
  try {
    payload = parseIntakeJson();
    validation = validateIntake(payload);
  } catch (error) {
    payload = {};
    validation.errors = [error.message || "客户资料结构化格式不正确"];
  }

  const workspace = state.contentWorkspace || {};
  const articles = workspace.articles || (state.snapshot || {}).article_tasks || [];
  const publishTasks = workspace.publish_tasks || (state.snapshot || {}).publish_tasks || [];
  const qualityChecks = workspace.quality_checks || [];
  const qualitySummary = workspace.quality_summary || {};
  const receipts = workspace.publish_receipts || [];
  const plan = payload.content_plan && typeof payload.content_plan === "object" ? payload.content_plan : {};
  const templates = enabledTemplates();
  const providers = enabledAiProviders();
  const mediaRows = enabledMediaPlatforms();

  const templateId = renderPlannerSelect(
    $("#contentPlanTemplate"),
    templates,
    $("#contentPlanTemplate")?.value || plan.default_template_id || plan.default_template_name || "",
    "按核心词自动匹配模板",
    "template_id",
    (item) => `${item.template_name || item.template_id} · ${item.keyword_type || "通用"}`,
  );
  const providerId = renderPlannerSelect(
    $("#contentPlanModel"),
    providers,
    $("#contentPlanModel")?.value || plan.generation_provider_id || plan.generation_provider_name || "",
    "按系统默认线上 API",
    "provider_id",
    (item) => `${providerDisplayName(item)} · ${modelDisplayName(item)}`,
  );
  setRichOptions(
    $("#contentPlanReviewArticle"),
    articles,
    $("#contentPlanReviewArticle")?.value || plan.manual_review?.article_task_id || state.selectedArticle?.article_task_id || "",
    "选择抽检文章",
    "article_task_id",
    (item) => `${item.keyword || "-"} · ${shortText(item.title || "未命名文章", 42)}`,
  );

  const planMediaIds = normalizePlanMedia(plan.media_platforms || []).map((item) => item.id || item.name);
  const selectedMediaIds = existingMediaSelection.length ? existingMediaSelection : planMediaIds;
  const mediaBox = $("#contentPlanMediaOptions");
  if (mediaBox) {
    mediaBox.innerHTML = mediaRows.length
      ? mediaRows
          .map((item) => {
            const id = String(item.platform_id || item.platform_name || "").trim();
            const checked = selectedMediaIds.includes(id) || selectedMediaIds.includes(item.platform_name);
            const reasons = asArray(item.recommendation_reasons).join(" / ");
            return `
              <label class="media-option${checked ? " selected" : ""}">
                <input type="checkbox" value="${escapeHtml(id)}" ${checked ? "checked" : ""} />
                <span>
                  <strong>${escapeHtml(platformDisplayName(item))}</strong>
                  <small>${escapeHtml(`推荐 ${item.recommendation_score || 0} · ${modeLabel(item.publish_mode || "manual")} · ${vendorDisplayName(item.vendor_name)}`)}</small>
                  ${reasons ? `<small>${escapeHtml(reasons)}</small>` : ""}
                </span>
              </label>
            `;
          })
          .join("")
      : '<div class="settings-empty">暂无媒介平台，请到系统面板添加。</div>';
    mediaBox.querySelectorAll("input[type='checkbox']").forEach((input) => {
      input.addEventListener("change", renderContentPlanner);
    });
  }

  const selectedMediaCount = selectedMediaPlatformIds().length;
  const pendingPublishCount = publishTasks.filter((item) => !/已发布|完成|成功/.test(String(item.status || ""))).length;
  const passRate = qualitySummary.total ? `${Math.round(((qualitySummary.pass_count || 0) / qualitySummary.total) * 100)}%` : "-";
  const summaryItems = [
    ["公司/项目", payload.company_entity || payload.customer_name || selectedProject().company_entity || "未选择", ""],
    ["核心词", validation.keywords?.length || 0, ""],
    ["启用模板", templates.length, templateId ? "good" : "warn"],
    ["生成模型", providerId ? "已指定" : "默认", providerId ? "good" : "warn"],
    ["媒介", selectedMediaCount || "未选", selectedMediaCount ? "good" : "warn"],
    ["质检通过率", passRate, qualitySummary.pass_count ? "good" : qualitySummary.total ? "warn" : ""],
    ["待发布", pendingPublishCount, pendingPublishCount ? "warn" : "good"],
  ];
  summaryBox.innerHTML = summaryItems
    .map(([label, value, tone]) => `
      <div class="plan-summary-card ${escapeHtml(tone)}">
        <span>${escapeHtml(label)}</span>
        <strong>${escapeHtml(shortText(value, 28))}</strong>
      </div>
    `)
    .join("");

  const selectedReviewArticleId = $("#contentPlanReviewArticle")?.value || "";
  const reviewCheck = qualityChecks.find((item) => item.article_task_id === selectedReviewArticleId);
  const steps = [
    ["任务编排", validation.errors.length ? "资料未通过" : "资料可运行", validation.errors.length ? "bad" : validation.warnings.length ? "warn" : "good"],
    ["模板/模型选择", templateId || providerId ? "已配置" : "使用默认", templateId || providerId ? "good" : "warn"],
    ["文章生成", articles.length ? `${articles.length} 篇` : "待生成", articles.length ? "good" : "warn"],
    ["文章质检", qualitySummary.total ? `${qualitySummary.total} 条` : "待质检", qualitySummary.pass_count ? "good" : qualitySummary.total ? "warn" : ""],
    ["人工抽检", reviewCheck?.check_status || (selectedReviewArticleId ? "待保存" : "未选择"), toneForText(reviewCheck?.check_status || "") || (selectedReviewArticleId ? "warn" : "")],
    ["媒介选择", selectedMediaCount ? `${selectedMediaCount} 个媒介` : "未选择", selectedMediaCount ? "good" : "warn"],
    ["发布回执", receipts.length ? `${receipts.length} 条` : "待回执", receipts.length ? "good" : ""],
  ];
  $("#contentPlanSteps").innerHTML = renderProcessSteps(
    steps.map(([title, stateText, tone]) => ({
      title,
      state: stateText,
      tone,
      body: title === "发布回执"
        ? "链接、订单、失败原因会进入巡检和复投。"
        : title === "文章质检"
          ? "结构化问题会回流到模板和品牌事实。"
          : title === "媒介选择"
            ? "保留价格、收录承诺和补发规则。"
            : "",
    })),
    { mode: "plan", compact: true, padIndex: false, bodyLimit: 48 },
  );

  const advice = [];
  if (validation.errors.length) advice.push(["bad", `先修正客户资料：${validation.errors.join("；")}`]);
  if (!templates.length) advice.push(["warn", "系统面板里没有可用模板，生成时会退回内置模板。"]);
  if (!providerId) advice.push(["warn", "模型选择目前先记录为计划；实际生成仍按后端当前模型配置执行。"]);
  if (!selectedMediaCount) advice.push(["warn", "建议采用推荐媒介组合，后续发布回执和复投判断会更清楚。"]);
  if (!articles.length) advice.push(["", "应用编排后点击“生成到发文前”，系统会按默认模板创建文章任务。"]);
  if (articles.length && !qualitySummary.total) advice.push(["warn", "文章已生成，下一步先做质检或人工抽检，再执行发布队列。"]);
  if (readPublishConfirmed(selectedProject().project_id)) advice.push(["good", "已确认发布前人工复核，总控确认会同步到底部发布确认框。"]);
  $("#contentPlanAdvice").innerHTML = advice
    .map(([tone, text]) => `<div class="advice-item ${escapeHtml(tone)}">${escapeHtml(text)}</div>`)
    .join("");
}

function contentCommandState() {
  const workspace = state.contentWorkspace || {};
  const snapshot = state.snapshot || {};
  const articles = workspace.articles || snapshot.article_tasks || [];
  const publishTasks = workspace.publish_tasks || snapshot.publish_tasks || [];
  const qualityChecks = workspace.quality_checks || [];
  const qualitySummary = workspace.quality_summary || {};
  const receipts = workspace.publish_receipts || [];
  const mediaCount = selectedMediaPlatformIds().length;
  const recommendedMedia = rankedMediaRecommendations(enabledMediaPlatforms(), publishTasks);
  const selectedArticleId = $("#contentPlanReviewArticle")?.value || state.selectedArticle?.article_task_id || "";
  const reviewCheck = qualityChecks.find((item) => item.article_task_id === selectedArticleId);
  const riskyQualityCount = qualityChecks.filter((item) => /需修复|高风险|驳回|失败|异常/.test(String(item.check_status || ""))).length;
  const pendingPublishCount = publishTasks.filter((item) => !/已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const failedPublishCount = publishTasks.filter((item) => /失败|异常|退回|failed|error/.test(String(item.status || ""))).length;
  const confirmed = readPublishConfirmed(selectedProject().project_id);
  let actionKey = "generate";
  let actionLabel = "生成到发文前";
  let focusTarget = "#runDraftBtn";
  let headline = "先生成文章与发布队列";
  let body = "当前还没有可质检和可发布的文章任务。";
  let tone = "warn";
  if (articles.length && !Number(qualitySummary.total || 0)) {
    actionKey = "quality";
    actionLabel = "去做文章质检";
    focusTarget = "#qualityArticleSelect";
    headline = "文章已生成，等待质检";
    body = "发布前必须留下自动质检或人工抽检记录，问题才能结构化回流。";
  } else if (riskyQualityCount) {
    actionKey = "feedback";
    actionLabel = "处理质检回流";
    focusTarget = "#contentErrorFeedback";
    headline = "存在质检阻断";
    body = `${riskyQualityCount} 条质检结果需要修复，先回流到模板、禁用词或品牌事实。`;
    tone = "bad";
  } else if (!mediaCount) {
    actionKey = "media";
    actionLabel = "采用推荐媒介";
    focusTarget = "#contentMediaRecommendation";
    headline = "媒介尚未落到编排";
    body = recommendedMedia.length ? "先采用推荐媒介，后续才能带出价格、收录承诺和补发规则。" : "系统面板里还没有可用媒介配置。";
  } else if (!confirmed) {
    actionKey = "confirm";
    actionLabel = "确认发布门禁";
    focusTarget = "#contentPlanPublishConfirm";
    headline = "等待发布前人工确认";
    body = "真实发文动作必须由人工显式确认，避免误发。";
  } else if (pendingPublishCount) {
    actionKey = "publish";
    actionLabel = "执行发布队列";
    focusTarget = "#publishNowBtn";
    headline = "发布队列待执行";
    body = `还有 ${pendingPublishCount} 条待发布或待补发任务。`;
  } else if (failedPublishCount) {
    actionKey = "receipt";
    actionLabel = "处理失败回执";
    focusTarget = "#publishReceiptStatus";
    headline = "存在发布失败";
    body = `${failedPublishCount} 条发布失败，需要记录原因、补发或更换媒介。`;
    tone = "bad";
  } else if (!receipts.length && publishTasks.length) {
    actionKey = "receipt";
    actionLabel = "登记发布回执";
    focusTarget = "#publishReceiptUrl";
    headline = "发布完成但缺少回执";
    body = "至少补录链接、订单号和链接状态，才能进入存活率巡检。";
  } else if (receipts.length) {
    actionKey = "delivery";
    actionLabel = "进入监测交付";
    focusTarget = "#view-delivery";
    headline = "发布证据已入链";
    body = "下一步执行存活率巡检、无痕检测和交付报告。";
    tone = "good";
  }
  return {
    actionKey,
    actionLabel,
    focusTarget,
    headline,
    body,
    tone,
    articles,
    publishTasks,
    qualityChecks,
    qualitySummary,
    receipts,
    mediaCount,
    recommendedMedia,
    reviewCheck,
    riskyQualityCount,
    pendingPublishCount,
    failedPublishCount,
    confirmed,
  };
}

function qualityFeedbackRoute(issue) {
  const text = String(issue || "").trim();
  if (/禁用词|敏感词|违规|禁用/.test(text)) {
    return { label: "回流到禁用词", view: "company", target: "#companyFormBannedTerms" };
  }
  if (/品牌|露出|提及|品牌名|产品名/.test(text)) {
    return { label: "回流到品牌事实", view: "company", target: "#companyFormBrandFacts" };
  }
  if (/核心词|关键词|密度|变体词|地域词/.test(text)) {
    return { label: "回流到核心词", view: "company", target: "#companyFormKeywords" };
  }
  if (/联系|电话|官网|来源|引用/.test(text)) {
    return { label: "回流到联系方式", view: "company", target: "#companyFormContactPhone" };
  }
  if (/格式|结构|标题|段落|小标题|模板/.test(text)) {
    return { label: "回流到生成编排", view: "content", target: "#contentPlanTemplate" };
  }
  if (/宣传|夸张|事实|证明|合规|风险/.test(text)) {
    return { label: "回流到证明材料", view: "company", target: "#companyFormNotes" };
  }
  return { label: "定位质检表单", view: "content", target: "#qualityArticleSelect" };
}

function focusQualityFeedbackRoute(issue) {
  const route = qualityFeedbackRoute(issue);
  activateView(route.view);
  window.setTimeout(() => focusExactWorkField(route.target), 80);
  showToast(route.label);
}

function runContentCommandAction(actionKey, focusTarget) {
  if (actionKey === "feedback") {
    const issue = Array.from(document.querySelectorAll("#contentErrorFeedback .insight-card strong"))
      .map((item) => item.textContent.trim())
      .find(Boolean);
    focusQualityFeedbackRoute(issue);
    return { ok: true, action: actionKey, issue };
  }
  if (actionKey === "generate") {
    return runDraftCampaign();
  }
  if (actionKey === "media") {
    const firstRecommendation = rankedMediaRecommendations(enabledMediaPlatforms(), (state.contentWorkspace || {}).publish_tasks || (state.snapshot || {}).publish_tasks || [])[0];
    if (firstRecommendation?.platform_id) {
      applyRecommendedMedia(firstRecommendation.platform_id);
      return { ok: true, action: actionKey };
    }
  }
  if (actionKey === "confirm") {
    setPublishConfirmed(true);
    renderContentControlSurfaces();
    showToast("已确认发布门禁");
    return { ok: true, action: actionKey };
  }
  if (actionKey === "publish") {
    return publishPendingTasks();
  }
  if (actionKey === "delivery") {
    activateView("delivery");
    return { ok: true, action: actionKey };
  }
  if (focusTarget) focusWorkArea(focusTarget);
  return { ok: true, action: actionKey };
}

function renderContentCommandPanel() {
  const box = $("#contentCommandPanel");
  if (!box) return;
  const stateInfo = contentCommandState();
  const passRate = Number(stateInfo.qualitySummary.total || 0)
    ? Math.round((Number(stateInfo.qualitySummary.pass_count || 0) / Number(stateInfo.qualitySummary.total || 1)) * 100)
    : 0;
  const recommendation = stateInfo.recommendedMedia[0];
  const cards = [
    {
      label: "质检回流",
      value: stateInfo.qualitySummary.total ? `${passRate}%` : "待质检",
      detail: stateInfo.riskyQualityCount ? `${stateInfo.riskyQualityCount} 条需回流` : "禁用词、品牌事实和风险问题必须留痕",
      tone: stateInfo.riskyQualityCount ? "bad" : stateInfo.qualitySummary.total ? "good" : "warn",
    },
    {
      label: "智能媒介推荐",
      value: recommendation ? platformDisplayName(recommendation) : "未配置",
      detail: recommendation ? asArray(recommendation.recommendation_reasons).slice(0, 2).join(" / ") || `推荐分 ${recommendation.recommendation_score || 0}` : "先到系统面板配置媒介",
      tone: stateInfo.mediaCount ? "good" : recommendation ? "warn" : "bad",
    },
    {
      label: "发布人工门禁",
      value: stateInfo.confirmed ? "已确认" : "未确认",
      detail: stateInfo.confirmed ? "可以执行发布队列" : "真实发文前必须确认",
      tone: stateInfo.confirmed ? "good" : "warn",
    },
    {
      label: "回执与巡检入口",
      value: stateInfo.receipts.length ? `${stateInfo.receipts.length} 条` : "待回执",
      detail: stateInfo.receipts.length ? "可进入存活率巡检和无痕检测" : "发布链接、订单号和失败原因会进入巡检",
      tone: stateInfo.receipts.length ? "good" : stateInfo.publishTasks.length ? "warn" : "",
    },
  ];
  box.innerHTML = `
    <div class="content-command-lead ${escapeHtml(stateInfo.tone)}">
      <span>当前阻断</span>
      <strong>${escapeHtml(stateInfo.headline)}</strong>
      <p>${escapeHtml(stateInfo.body)}</p>
    </div>
    ${cards
      .map((item) => `
        <div class="content-command-card ${escapeHtml(item.tone)}">
          <span>${escapeHtml(item.label)}</span>
          <strong>${escapeHtml(String(item.value))}</strong>
          <p>${escapeHtml(item.detail || "")}</p>
        </div>
      `)
      .join("")}
  `;
  const primary = $("#contentCommandPrimaryBtn");
  if (primary) {
    primary.textContent = stateInfo.actionLabel;
    primary.dataset.contentCommandAction = stateInfo.actionKey;
    primary.dataset.contentCommandTarget = stateInfo.focusTarget;
  }
  const inspect = $("#contentCommandInspectBtn");
  if (inspect) inspect.dataset.contentCommandTarget = stateInfo.focusTarget;
}

function renderContentFlow() {
  const metricsBox = $("#contentFlowMetrics");
  const mapBox = $("#contentWorkflowMap");
  if (!metricsBox || !mapBox) return;

  let payload = {};
  let validation = { errors: ["客户资料未填写"], warnings: [], keywords: [], platforms: [], facts: [], estimatedArticles: 0 };
  try {
    payload = parseIntakeJson();
    validation = validateIntake(payload);
  } catch (error) {
    validation.errors = [error.message || "客户资料结构化格式不正确"];
  }

  const workspace = state.contentWorkspace || {};
  const snapshot = state.snapshot || {};
  const project = selectedProject();
  const articles = workspace.articles || snapshot.article_tasks || [];
  const publishTasks = workspace.publish_tasks || snapshot.publish_tasks || [];
  const qualityChecks = workspace.quality_checks || [];
  const qualitySummary = workspace.quality_summary || {};
  const receipts = workspace.publish_receipts || [];
  const selectedMediaCount = selectedMediaPlatformIds().length;
  const mediaPlatformCount = enabledMediaPlatforms().length;
  const templateCount = enabledTemplates().length;
  const providerCount = enabledAiProviders().length;
  const reviewArticleId = $("#contentPlanReviewArticle")?.value || state.selectedArticle?.article_task_id || "";
  const reviewCheck = qualityChecks.find((item) => item.article_task_id === reviewArticleId);
  const passCount = Number(qualitySummary.pass_count || 0);
  const qualityTotal = Number(qualitySummary.total || 0);
  const pendingPublishCount = publishTasks.filter((item) => !/已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const failedPublishCount = publishTasks.filter((item) => /失败|异常|退回/.test(String(item.status || ""))).length;
  const confirmed = readPublishConfirmed(project.project_id);
  const companyName = firstNonEmpty(payload.company_entity, payload.customer_name, project.company_entity, project.customer_name, project.brand_name, "未选择公司");

  metricsBox.innerHTML = renderMetricStrip([
    {
      label: "当前公司",
      value: shortText(companyName, 18),
      valueKind: "textual",
      detail: validation.errors.length ? "客户资料待修正" : `${validation.keywords.length || 0} 个核心词可编排`,
      tone: validation.errors.length ? "bad" : "good",
      progress: validation.errors.length ? 0.15 : 1,
      progressLabel: validation.errors.length ? "资料未通过" : "资料可运行",
    },
    {
      label: "文章生成",
      value: `${articles.length} 篇`,
      detail: articles.length ? "已生成可审阅文章" : "等待生成到发文前",
      tone: articles.length ? "good" : "warn",
      progress: articles.length ? clamp01(articles.length / Math.max(Number($("#maxArticleTasks")?.value || 4), 1)) : 0,
      progressLabel: articles.length ? "生成完成" : "未生成",
    },
    {
      label: "质检状态",
      value: qualityTotal ? `${passCount} / ${qualityTotal}` : "待质检",
      detail: reviewCheck?.check_status || "自动质检和人工抽检都要留痕",
      tone: passCount ? "good" : qualityTotal ? "warn" : "warn",
      progress: qualityTotal ? passCount / qualityTotal : 0,
      progressLabel: qualityTotal ? `${Math.round((passCount / qualityTotal) * 100)}% 通过` : "未质检",
    },
    {
      label: "媒介推荐",
      value: selectedMediaCount ? `${selectedMediaCount} 个` : `${mediaPlatformCount} 可选`,
      detail: selectedMediaCount ? "已选择发布媒介" : "需要选择或使用推荐媒介",
      tone: selectedMediaCount ? "good" : "warn",
      progress: selectedMediaCount ? 1 : mediaPlatformCount ? 0.45 : 0,
      progressLabel: selectedMediaCount ? "已选择" : "待选择",
    },
    {
      label: "发布队列",
      value: `${publishTasks.length} 条`,
      detail: pendingPublishCount ? `${pendingPublishCount} 条待处理` : receipts.length ? "回执已记录" : "等待发布任务",
      tone: failedPublishCount ? "bad" : pendingPublishCount ? "warn" : publishTasks.length ? "good" : "warn",
      progress: publishTasks.length ? (publishTasks.length - pendingPublishCount) / publishTasks.length : 0,
      progressLabel: publishTasks.length ? `${publishTasks.length - pendingPublishCount} 条已推进` : "未生成队列",
    },
    {
      label: "发布确认",
      value: confirmed ? "已确认" : "未确认",
      detail: "真实发文必须保留人工门禁",
      tone: confirmed ? "good" : "warn",
      progress: confirmed ? 1 : 0.3,
      progressLabel: confirmed ? "可执行队列" : "待人工确认",
    },
  ]);

  const workflowItems = [
    {
      title: "资料校验",
      state: validation.errors.length ? "不能运行" : validation.warnings.length ? "可运行需注意" : "可以运行",
      tone: validation.errors.length ? "bad" : validation.warnings.length ? "warn" : "good",
      body: validation.errors[0] || validation.warnings[0] || "客户资料、核心词和品牌事实已进入生成链路。",
    },
    {
      title: "任务编排",
      state: templateCount || providerCount ? "配置可用" : "缺配置",
      tone: templateCount || providerCount ? "good" : "warn",
      body: `${templateCount} 个模板、${providerCount} 个模型通路，按核心词生成文章任务。`,
    },
    {
      title: "生文处理",
      state: articles.length ? `${articles.length} 篇` : "待生成",
      tone: articles.length ? "good" : "warn",
      body: articles.length ? "文章已可在下方列表逐篇审阅。" : "先应用编排，再运行生成到发文前。",
    },
    {
      title: "文章监测",
      state: qualityTotal ? `${qualityTotal} 条质检` : "待质检",
      tone: passCount ? "good" : qualityTotal ? "warn" : "",
      body: "检查品牌露出、地域词、联系方式、敏感词和宣传风险。",
    },
    {
      title: "错误回流",
      state: qualityChecks.some((item) => /需修复|高风险|驳回/.test(String(item.check_status || ""))) ? "需回流" : qualityTotal ? "已收口" : "等待结果",
      tone: qualityChecks.some((item) => /需修复|高风险|驳回/.test(String(item.check_status || ""))) ? "bad" : qualityTotal ? "good" : "",
      body: "失败原因会回流到模板、禁用词、品牌事实和抽检规则。",
    },
    {
      title: "媒介分发",
      state: selectedMediaCount ? `${selectedMediaCount} 个媒介` : "待选择",
      tone: selectedMediaCount ? "good" : "warn",
      body: selectedMediaCount ? "媒介选择已写入编排，发布队列可按平台推进。" : "先从智能推荐中选择合适媒介。",
    },
    {
      title: "发布回执",
      state: receipts.length ? `${receipts.length} 条` : pendingPublishCount ? "待回执" : "待发布",
      tone: receipts.length ? "good" : pendingPublishCount ? "warn" : "",
      body: "链接、订单号、失败原因会进入存活率巡检和复投判断。",
    },
    {
      title: "进入监测",
      state: receipts.length ? "可检测" : "待发布完成",
      tone: receipts.length ? "good" : "warn",
      body: "发布完成后进入无痕检测、存活率巡检和投放前/当前交付报告。",
    },
  ];

  mapBox.innerHTML = renderProcessSteps(workflowItems, { mode: "content", bodyLimit: 76, stateLimit: 24, padIndex: false });

  const nextActions = [];
  if (validation.errors.length) nextActions.push(["bad", `先修正客户资料：${validation.errors[0]}`]);
  else if (!articles.length) nextActions.push(["warn", "应用编排后运行“生成到发文前”，生成文章和发布队列。"]);
  else if (!qualityTotal) nextActions.push(["warn", "先完成文章质检和人工抽检，不能直接发布。"]);
  else if (qualityChecks.some((item) => /需修复|高风险|驳回/.test(String(item.check_status || "")))) nextActions.push(["bad", "存在需修复或高风险文章，先回到模板/品牌事实重编排。"]);
  else if (!selectedMediaCount) nextActions.push(["warn", "选择媒介平台，让发布队列具备价格、收录承诺和补发规则。"]);
  else if (!confirmed) nextActions.push(["warn", "发布前需要人工确认，避免真实发文误操作。"]);
  else if (pendingPublishCount) nextActions.push(["warn", `执行发布队列并补齐回执，还有 ${pendingPublishCount} 条待处理。`]);
  else if (!receipts.length) nextActions.push(["warn", "保存发布回执，至少记录链接、订单和链接状态。"]);
  else nextActions.push(["good", "发布回执已进入闭环，下一步去 GEO 监测交付做无痕检测和存活率巡检。"]);

  $("#contentFlowNextAction").innerHTML = nextActions
    .map(([tone, text]) => `<div class="delivery-action-item ${escapeHtml(tone)}">${escapeHtml(text)}</div>`)
    .join("");

  const riskItems = [
    [validation.errors.length ? "bad" : "good", validation.errors.length ? "资料未通过，不能生成。" : "资料已通过基础校验。"],
    [selectedMediaCount ? "good" : "warn", selectedMediaCount ? "媒介已选择，后续可追踪发布规则。" : "媒介未选择，智能推荐还没有落到编排。"],
    [confirmed ? "good" : "warn", confirmed ? "发布人工门禁已确认。" : "发布门禁未确认，真实发文会被阻断。"],
    [failedPublishCount ? "bad" : "good", failedPublishCount ? `存在 ${failedPublishCount} 条失败发布，需要补发或换媒介。` : "发布队列暂无失败状态。"],
  ];
  $("#contentFlowRiskList").innerHTML = riskItems
    .map(([tone, text]) => `<div class="content-risk-item ${escapeHtml(tone)}">${escapeHtml(text)}</div>`)
    .join("");
}

function postPublishState() {
  const workspace = state.contentWorkspace || {};
  const deliveryWorkspace = state.deliveryWorkspace || {};
  const snapshot = state.snapshot || {};
  const publishTasks = workspace.publish_tasks || snapshot.publish_tasks || [];
  const receipts = workspace.publish_receipts || deliveryWorkspace.publish_receipts || [];
  const linkChecks = deliveryWorkspace.link_checks || [];
  const detectionTasks = deliveryWorkspace.detection_tasks || snapshot.detection_tasks || [];
  const detectionResults = deliveryWorkspace.detection_results || snapshot.detection_results || [];
  const delivery = deliveryWorkspace.delivery_record || snapshot.delivery_record || {};
  const scorecard = deliveryWorkspace.scorecard || {};
  const branch = latestDeliveryBranchDecision();
  const preflight = publishPreflightState();
  const detectionPreflight = detectionPreflightState();

  const publishedCount = publishTasks.filter((item) => isPositiveStatus(item.status)).length;
  const failedPublishCount = countByText(publishTasks, (item) => item.status, /失败|异常|退回|failed|error/);
  const pendingPublishCount = Math.max(0, publishTasks.length - publishedCount - failedPublishCount);
  const receiptLiveCount = receipts.filter((item) => isPositiveStatus(item.link_status)).length;
  const receiptRiskCount = countByText(receipts, (item) => `${item.link_status || ""} ${item.notes || ""}`, /失败|异常|失效|404|待|未|error|failed/);
  const healthyLinkCount = linkChecks.filter((item) => isPositiveStatus(item.link_status || item.status)).length;
  const brokenLinkCount = countByText(linkChecks, (item) => item.link_status || item.status, /失败|404|异常|断链|失效|不可访问|failed|error/);
  const pendingLinkCount = Math.max(0, linkChecks.length - healthyLinkCount - brokenLinkCount);
  const detectedTaskCount = detectionTasks.filter((item) => isPositiveStatus(item.status)).length;
  const pendingDetectionCount = Math.max(0, detectionTasks.length - detectedTaskCount);
  const resultPassCount = detectionResults.filter((item) => isPositiveStatus(item.judgement)).length;
  const resultRiskCount = countByText(detectionResults, (item) => item.judgement, /未达标|低|失败|异常|补发|risk|fail/);
  const confirmedByEvidence = Boolean(publishedCount || receipts.length || linkChecks.length || detectionResults.length);
  const confirmed = readPublishConfirmed(selectedProject().project_id) || (confirmedByEvidence && pendingPublishCount === 0);
  const reportReady = Boolean(delivery.report_markdown_path || delivery.report_json_path);
  const reportComplete = reportWorkflowReady({ reportReady, detectionResults, branch });
  const deliveryReady = Boolean(scorecard.overall_pass || branch?.branch_key === "deliver" || /达标|交付/.test(String(scorecard.delivery_status || delivery.status || "")));
  const reportState = !detectionResults.length
    ? "待检测"
    : !branch
      ? "待分支"
      : reportReady
        ? "已生成"
        : deliveryReady
          ? "待生成"
          : "待达标";
  const reportBody = !detectionResults.length
    ? "先完成 T+ 检测，报告才有当前轮证据。"
    : !branch
      ? "先生成分支判断，再决定交付、补发或复核。"
      : reportReady
        ? "报告资产已生成，可交付或同步。"
        : "报告需要包含基线、检测、风险和复投建议。";

  const steps = [
    {
      key: "confirm",
      title: "发布确认",
      state: confirmed ? "已确认" : "待确认",
      tone: confirmed ? "good" : "warn",
      done: confirmed,
      body: confirmed
        ? (confirmedByEvidence && pendingPublishCount === 0 ? "已有发布或回执证据，发布门禁已随历史证据归档。" : "人工门禁已打开，可以执行发布队列。")
        : pendingPublishCount
          ? "当前仍有待发布任务，执行前需要人工确认。"
          : "真实发文前必须先确认，避免误操作。",
    },
    {
      key: "publish",
      title: "执行发布",
      state: preflight.ok ? (publishTasks.length ? `${publishedCount}/${publishTasks.length}` : "无队列") : "联检未通过",
      tone: preflight.ok ? (failedPublishCount ? "bad" : publishTasks.length && pendingPublishCount === 0 ? "good" : "warn") : "bad",
      done: Boolean(publishTasks.length && pendingPublishCount === 0 && !failedPublishCount),
      body: preflight.ok ? (failedPublishCount ? `${failedPublishCount} 条发布失败。` : pendingPublishCount ? `${pendingPublishCount} 条待发布或待补发。` : "发布队列已处理。") : preflight.issues[0],
    },
    {
      key: "receipt",
      title: "回执登记",
      state: receipts.length ? `${receiptLiveCount}/${receipts.length}` : "待回执",
      tone: receiptRiskCount ? "bad" : receiptLiveCount ? "good" : "warn",
      done: Boolean(receipts.length && receiptRiskCount === 0 && receiptLiveCount > 0),
      body: receipts.length ? "链接、订单与状态已进入后续巡检。" : "至少需要登记发布链接、订单或失败原因。",
    },
    {
      key: "link",
      title: "存活巡检",
      state: linkChecks.length ? `${healthyLinkCount}/${linkChecks.length}` : "待巡检",
      tone: brokenLinkCount ? "bad" : linkChecks.length && pendingLinkCount === 0 && healthyLinkCount ? "good" : "warn",
      done: Boolean(linkChecks.length && brokenLinkCount === 0 && pendingLinkCount === 0 && healthyLinkCount > 0),
      body: brokenLinkCount ? `${brokenLinkCount} 条链接异常，需补发或换媒介。` : pendingLinkCount ? `${pendingLinkCount} 条待确认。` : "链接状态可进入检测。",
    },
    {
      key: "detect",
      title: "T+ 检测",
      state: detectionResults.length ? `${detectionResults.length} 条结果` : detectionPreflight.runnable ? `${detectionPreflight.pendingDueTasks || detectionPreflight.pendingTasks} 待测` : "联检未通过",
      tone: detectionResults.length ? "good" : detectionPreflight.runnable ? "warn" : "bad",
      done: Boolean(detectionResults.length),
      body: detectionResults.length ? `达标 ${resultPassCount} 条，风险 ${resultRiskCount} 条。` : detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "运行检测后才能进入分支判断。",
    },
    {
      key: "branch",
      title: "分支判断",
      state: branch?.branch_label || "待判断",
      tone: deliveryToneForBranch(branch) || (detectionResults.length ? "warn" : ""),
      done: Boolean(branch),
      body: branch ? (branch.reason || "已生成交付分支。") : "判断本轮交付、补发还是人工复核。",
    },
    {
      key: "report",
      title: "交付报告",
      state: reportState,
      tone: reportComplete ? "good" : deliveryReady && branch ? "warn" : "",
      done: reportComplete,
      body: reportBody,
    },
  ];

  let actionKey = "open_delivery";
  let title = "进入监测交付";
  let body = "后续检测、分支和报告在监测交付页继续闭合。";
  let buttonLabel = "进入监测交付";
  let tone = "warn";

  if (!confirmed) {
    actionKey = "confirm";
    title = "先确认发布动作";
    body = "确认后才能执行发布队列，防止误发。";
    buttonLabel = "确认发布";
  } else if (publishTasks.length && pendingPublishCount > 0 && !preflight.ok) {
    actionKey = "publish_blocked";
    title = "发布前联检未通过";
    body = `还有 ${pendingPublishCount} 条任务待处理，先完成下方联检项。`;
    buttonLabel = "查看联检";
    tone = "bad";
  } else if (publishTasks.length && pendingPublishCount > 0) {
    actionKey = "publish";
    title = "执行发布队列";
    body = `${preflight.message} 还有 ${pendingPublishCount} 条任务待处理。`;
    buttonLabel = "执行发布队列";
  } else if (!receipts.length || receiptRiskCount) {
    actionKey = "receipt";
    title = receipts.length ? "处理回执风险" : "补录发布回执";
    body = receipts.length ? `${receiptRiskCount} 条回执需要确认。` : "记录发布链接、订单号和链接状态，后续巡检才有依据。";
    buttonLabel = "补录回执";
  } else if (!linkChecks.length || brokenLinkCount || pendingLinkCount) {
    actionKey = "link";
    title = "补齐链接巡检";
    body = brokenLinkCount ? `${brokenLinkCount} 条链接异常，先处理再检测。` : "检查链接是否可访问、收录或待补发。";
    buttonLabel = "查看巡检";
  } else if (!detectionResults.length && !detectionPreflight.runnable) {
    actionKey = "detect_blocked";
    title = "检测前联检未通过";
    body = detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "检测前置条件未满足。";
    buttonLabel = "查看检测前置";
    tone = detectionPreflight.issues.length ? "bad" : "warn";
  } else if (!detectionResults.length) {
    actionKey = "detect";
    title = "运行 T+ 检测";
    body = pendingDetectionCount ? `还有 ${pendingDetectionCount} 条检测任务未完成。${detectionPreflight.message}` : "发布证据已具备，下一步运行 GEO 检测。";
    buttonLabel = "运行检测";
  } else if (!branch) {
    actionKey = "branch";
    title = "生成分支判断";
    body = "用检测结果判断达标交付、补发复投或人工复核。";
    buttonLabel = "分支判断";
  } else if (branch.branch_key === "retry") {
    actionKey = "regen";
    title = "生成补发任务";
    body = `当前分支建议补发，剩余 ${branch.remaining_retry_rounds ?? "待计算"} 轮。`;
    buttonLabel = "生成补发";
  } else if (!reportComplete && deliveryReady && branch) {
    actionKey = "report";
    title = "生成交付报告";
    body = "指标已可交付，生成报告后即可交付客户。";
    buttonLabel = "生成报告";
    tone = "good";
  } else if (reportComplete) {
    actionKey = "open_delivery";
    title = "交付资产已生成";
    body = "可进入监测交付查看报告、同步或继续复测。";
    buttonLabel = "查看交付";
    tone = "good";
  }

  return {
    actionKey,
    title,
    body,
    buttonLabel,
    tone,
    steps,
    preflight,
    detectionPreflight,
    summary: [
      { label: "发布任务", value: publishTasks.length, progress: publishTasks.length ? publishedCount / publishTasks.length : 0, tone: progressTone(publishTasks.length ? publishedCount / publishTasks.length : 0), detail: `${pendingPublishCount} 待处理` },
      { label: "回执", value: receipts.length, progress: receipts.length ? receiptLiveCount / receipts.length : 0, tone: receiptRiskCount ? "bad" : progressTone(receipts.length ? receiptLiveCount / receipts.length : 0), detail: receiptRiskCount ? `${receiptRiskCount} 风险` : "链接状态" },
      { label: "巡检", value: linkChecks.length, progress: linkChecks.length ? healthyLinkCount / linkChecks.length : 0, tone: brokenLinkCount ? "bad" : progressTone(linkChecks.length ? healthyLinkCount / linkChecks.length : 0), detail: brokenLinkCount ? `${brokenLinkCount} 异常` : `${pendingLinkCount} 待确认` },
      { label: "检测", value: detectionResults.length, progress: detectionTasks.length ? detectedTaskCount / detectionTasks.length : (detectionResults.length ? 1 : 0), tone: detectionResults.length ? "good" : "warn", detail: pendingDetectionCount ? `${pendingDetectionCount} 待测` : "结果记录" },
    ],
  };
}

function renderPostPublishControl() {
  const summaryBox = $("#postPublishSummary");
  const timelineBox = $("#postPublishTimeline");
  const nextBox = $("#postPublishNext");
  const primary = $("#postPublishPrimaryBtn");
  if (!summaryBox || !timelineBox || !nextBox || !primary) return;

  const panelState = postPublishState();
  summaryBox.innerHTML = renderMetricStrip(panelState.summary);
  timelineBox.innerHTML = renderProcessSteps(
    panelState.steps.map((item) => ({
      ...item,
      active: item.key === panelState.actionKey,
    })),
    { mode: "post-publish", bodyLimit: 76, stateLimit: 24 },
  );
  nextBox.innerHTML = `
    <div class="post-publish-next-card ${escapeHtml(panelState.tone || "")}">
      <span>${escapeHtml(panelState.title)}</span>
      <strong>${escapeHtml(panelState.buttonLabel)}</strong>
      <p>${escapeHtml(panelState.body)}</p>
      ${panelState.preflight && (!panelState.preflight.ok || panelState.preflight.warnings.length)
        ? `<div class="preflight-list">
            ${panelState.preflight.issues.map((item) => `<em class="bad">${escapeHtml(item)}</em>`).join("")}
            ${panelState.preflight.warnings.map((item) => `<em class="warn">${escapeHtml(item)}</em>`).join("")}
          </div>`
        : ""}
    </div>
  `;
  primary.textContent = panelState.buttonLabel;
  primary.dataset.postPublishAction = panelState.actionKey;
}

async function runPostPublishPrimaryAction() {
  const panelState = postPublishState();
  if (panelState.actionKey === "confirm") {
    setPublishConfirmed(true);
    renderContentControlSurfaces();
    renderGlobalCommandStrip();
    addActionLog("发布确认", "已确认发布队列动作。", "good");
    showToast("已确认发布");
    return { ok: true, action: "confirm" };
  }
  if (panelState.actionKey === "publish") {
    setPublishConfirmed(true);
    return publishPendingTasks();
  }
  if (panelState.actionKey === "publish_blocked") {
    if (panelState.preflight?.issues?.some((item) => /发布桥|Webhook|媒介平台/.test(item))) {
      activateView("settings");
      window.setTimeout(() => focusWorkArea("#settingsMediaPanel"), 80);
    } else {
      activateView("content");
      window.setTimeout(() => focusWorkArea("#contentPlanPublishConfirm"), 80);
    }
    showToast(panelState.preflight?.issues?.[0] || "请先处理发布前联检。");
    return { ok: false, action: "publish_blocked", issues: panelState.preflight?.issues || [] };
  }
  if (panelState.actionKey === "receipt") {
    focusWorkArea("#publishReceiptTask");
    showToast("请补录发布回执");
    return { ok: true, action: "receipt" };
  }
  if (panelState.actionKey === "link_check") {
    return runLinkHealthCheckNow();
  }
  if (panelState.actionKey === "open_delivery") {
    activateView("delivery");
    window.setTimeout(() => focusWorkArea("#deliveryPlanSummary"), 80);
    return { ok: true, action: panelState.actionKey };
  }
  if (panelState.actionKey === "detect") {
    activateView("delivery");
    return runDetectionNow();
  }
  if (panelState.actionKey === "detect_blocked") {
    activateView("delivery");
    window.setTimeout(() => focusWorkArea("#linkInspectionRelay"), 80);
    showToast(panelState.detectionPreflight?.issues?.[0] || panelState.detectionPreflight?.warnings?.[0] || "请先处理检测前置。");
    return { ok: false, action: "detect_blocked", issues: panelState.detectionPreflight?.issues || [] };
  }
  if (panelState.actionKey === "branch") {
    activateView("delivery");
    return buildBranchDecisionNow();
  }
  if (panelState.actionKey === "regen") {
    activateView("delivery");
    return prepareRegenerationNow();
  }
  if (panelState.actionKey === "report") {
    activateView("delivery");
    return buildReportNow();
  }
  activateView("delivery");
  return { ok: true, action: "open_delivery" };
}

async function runPostPublishControlAction() {
  const button = $("#postPublishPrimaryBtn");
  if (!button) return null;
  const actionKey = button.dataset.postPublishAction || postPublishState().actionKey;
  button.disabled = true;
  button.textContent = "执行中...";
  try {
    const result = await runPostPublishPrimaryAction();
    if (["publish", "detect", "branch", "regen", "report"].includes(actionKey)) {
      await loadProjects();
      if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
    } else {
      renderContentControlSurfaces();
      renderGlobalCommandStrip();
    }
    return result;
  } catch (error) {
    addActionLog("发布后闭环", error.message || "执行失败", "bad");
    throw error;
  } finally {
    button.disabled = false;
    renderPostPublishControl();
  }
}

async function applyContentPlanToIntake() {
  let payload;
  try {
    payload = parseIntakeJson();
  } catch (_error) {
    throw new Error("客户资料结构化格式不正确，请先修正。");
  }
  const nextPlan = buildContentPlanPayload();
  payload.content_plan = {
    ...(payload.content_plan && typeof payload.content_plan === "object" ? payload.content_plan : {}),
    ...nextPlan,
  };
  $("#intakeJson").value = JSON.stringify(payload, null, 2);
  if (nextPlan.media_platforms.length && $("#channelsPerKeyword")) {
    $("#channelsPerKeyword").value = String(Math.max(1, nextPlan.media_platforms.length));
  }
  setPublishConfirmed(Boolean($("#contentPlanPublishConfirm")?.checked));
  renderIntakePreview();
  renderContentControlSurfaces();
  addActionLog("内容编排", "已写入模板、模型、媒介和人工抽检计划。", "good");
  showToast("内容编排已应用");
  return nextPlan;
}

async function markManualReview(status) {
  const articleId = $("#contentPlanReviewArticle")?.value || $("#qualityArticleSelect")?.value || state.selectedArticle?.article_task_id || "";
  if (!articleId) throw new Error("请先选择人工抽检文章。");
  $("#qualityArticleSelect").value = articleId;
  if (status === "pass") {
    $("#qualityStatus").value = "通过";
    $("#qualityScore").value = "90";
    $("#qualityIssues").value = "";
    $("#qualitySuggestions").value = "人工抽检通过，可进入媒介发布。";
    setPublishConfirmed(true);
  } else {
    $("#qualityStatus").value = "需修复";
    $("#qualityScore").value = "55";
    $("#qualityIssues").value = [
      "品牌露出不足",
      "核心词密度不足",
      "格式结构错误",
    ].join("\n");
    $("#qualitySuggestions").value = [
      "增加品牌名、产品名和场景露出。",
      "补齐核心词和变体词密度。",
      "重排标题、段落和小标题层级。",
    ].join("\n");
    setPublishConfirmed(false);
  }
  await saveArticleQualityCheck();
  if (status === "pass") {
    await confirmProjectPublish(articleId);
  }
  renderContentControlSurfaces();
}

async function confirmProjectPublish(articleTaskId = "") {
  requireProject();
  const payload = selectedProjectPayload({
    article_task_ids: articleTaskId ? [articleTaskId] : [],
    confirmed_by: "当前操作人",
    notes: "文章通过人工抽检后确认发布。",
  });
  const result = await postJson("/api/publish-confirmations", payload);
  setPublishConfirmed(true);
  await loadWorkspaces();
  addActionLog("发布确认", "已写入后端文章版本确认。", "good");
  showToast("发布确认已写入");
  return result;
}

function renderArticleFilters() {
  const articles = (state.snapshot || {}).article_tasks || [];
  const keywordSelect = $("#articleKeywordFilter");
  const statusSelect = $("#articleStatusFilter");
  if (!keywordSelect || !statusSelect) return;
  setOptions(keywordSelect, articles.map((item) => item.keyword), state.articleKeywordFilter, "全部关键词");
  setOptions(statusSelect, articles.map((item) => item.status), state.articleStatusFilter, "全部状态");
  state.articleKeywordFilter = keywordSelect.value;
  state.articleStatusFilter = statusSelect.value;
}

function markdownToHtml(markdown) {
  const lines = String(markdown || "").split(/\r?\n/);
  return lines
    .map((line) => {
      if (line.startsWith("### ")) return `<h3>${escapeHtml(line.slice(4))}</h3>`;
      if (line.startsWith("## ")) return `<h2>${escapeHtml(line.slice(3))}</h2>`;
      if (line.startsWith("# ")) return `<h1>${escapeHtml(line.slice(2))}</h1>`;
      if (!line.trim()) return "";
      return `<p>${escapeHtml(line)}</p>`;
    })
    .join("");
}

function renderReader() {
  const article = state.selectedArticle;
  if (!article) {
    $("#articleMeta").textContent = "未选择文章";
    $("#articleReader").innerHTML = "<p>从左侧文章列表选择一篇文章。</p>";
    return;
  }
  $("#articleMeta").textContent = `${article.keyword || "-"} · ${article.status || "-"}`;
  $("#articleReader").innerHTML = `
    <h1>${escapeHtml(article.title || "未命名文章")}</h1>
    <p>${escapeHtml(article.summary || "")}</p>
    ${markdownToHtml(article.body_markdown || "")}
  `;
}

function linkInspectionState() {
  const workspace = state.deliveryWorkspace || {};
  const snapshot = state.snapshot || {};
  const publishTasks = snapshot.publish_tasks || [];
  const linkChecks = workspace.link_checks || [];
  const detectionTasks = workspace.detection_tasks || snapshot.detection_tasks || [];
  const detectionResults = workspace.detection_results || snapshot.detection_results || [];
  const branch = latestDeliveryBranchDecision();
  const publishedTasks = publishTasks.filter((item) => isPositiveStatus(item.status) || item.publish_url);
  const pendingPublishTasks = publishTasks.filter((item) => !isPositiveStatus(item.status) && !item.publish_url);
  const healthyLinks = linkChecks.filter((item) => isPositiveStatus(item.link_status || item.status)).length;
  const brokenLinks = linkChecks.filter((item) => /失败|404|异常|断链|失效|不可访问|failed|error/.test(String(item.link_status || item.status || ""))).length;
  const pendingLinks = Math.max(0, linkChecks.length - healthyLinks - brokenLinks);
  const detectionPending = Math.max(0, detectionTasks.length - detectionTasks.filter((item) => isPositiveStatus(item.status)).length);
  const canDetect = Boolean(linkChecks.length && healthyLinks > 0 && brokenLinks === 0);
  const detectionPreflight = detectionPreflightState();
  const hasLinkEvidence = linkChecks.some((item) => String(item.publish_url || "").trim());
  const shouldCollectReceipt = Boolean(!hasLinkEvidence || pendingLinks || brokenLinks);

  let actionKey = "receipt";
  let title = "补齐发布回执";
  let body = hasLinkEvidence
    ? "先把链接状态确认到已收录、可访问或失败，系统才能进入检测前置。"
    : "当前只有发文任务或派生回执，先补录真实发布链接、订单号和链接状态。";
  let buttonLabel = "补录回执";
  let tone = "warn";

  if (brokenLinks) {
    actionKey = "receipt";
    title = "处理链接风险";
    body = `${brokenLinks} 条链接异常，先在回执区记录失败原因或替换媒介。`;
    buttonLabel = "处理回执";
    tone = "bad";
  } else if (canDetect && !detectionResults.length && detectionPreflight.runnable) {
    actionKey = "detect";
    title = "巡检已满足检测前置";
    body = detectionPending ? `${detectionPending} 条检测任务待执行，下一步运行 T+ 检测。` : "已有存活链接，可立即运行 GEO 检测。";
    buttonLabel = "运行检测";
    tone = "good";
  } else if (canDetect && !detectionResults.length) {
    actionKey = "detect_blocked";
    title = "检测前置仍需处理";
    body = detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "检测任务未到运行条件。";
    buttonLabel = "查看前置";
    tone = detectionPreflight.issues.length ? "bad" : "warn";
  } else if (hasLinkEvidence && !detectionResults.length && !brokenLinks) {
    actionKey = "link_check";
    title = "运行链接存活巡检";
    body = "已有发布链接，下一步执行 HTTP 存活探测，确认是否可访问、断链或需要补发。";
    buttonLabel = "运行巡检";
    tone = "warn";
  } else if (detectionResults.length && !branch) {
    actionKey = "branch";
    title = "检测结果待分支判断";
    body = "检测结果已经回来，下一步判断本轮交付、补发或人工复核。";
    buttonLabel = "分支判断";
    tone = "warn";
  } else if (detectionResults.length && branch) {
    actionKey = "report";
    title = "巡检与检测已接入报告链";
    body = "链接、检测和分支已有证据，可继续生成报告或复测。";
    buttonLabel = "查看报告链";
    tone = "good";
  }

  return {
    actionKey,
    title,
    body,
    buttonLabel,
    tone,
    shouldCollectReceipt,
    detectionPreflight,
    stats: [
      { label: "发文任务", value: publishTasks.length, detail: `${pendingPublishTasks.length} 待处理`, tone: pendingPublishTasks.length ? "warn" : "good" },
      { label: "可巡检链接", value: linkChecks.length, progress: publishTasks.length ? linkChecks.length / publishTasks.length : 0, tone: linkChecks.length ? "good" : "warn", detail: linkChecks.length ? "回执证据" : "待回执" },
      { label: "存活链接", value: healthyLinks, progress: linkChecks.length ? healthyLinks / linkChecks.length : 0, tone: healthyLinks ? "good" : "warn", detail: pendingLinks ? `${pendingLinks} 待确认` : "可检测" },
      { label: "异常链接", value: brokenLinks, tone: brokenLinks ? "bad" : "good", detail: brokenLinks ? "需处理" : "无断链" },
      { label: "检测结果", value: detectionResults.length, progress: detectionTasks.length ? detectionResults.length / detectionTasks.length : (detectionResults.length ? 1 : 0), tone: detectionResults.length ? "good" : "warn", detail: detectionPending ? `${detectionPending} 待测` : "结果证据" },
    ],
    queue: [
      {
        title: "回执登记",
        state: shouldCollectReceipt ? "待补齐" : linkChecks.length ? "已接入" : "待发布",
        tone: shouldCollectReceipt ? "warn" : linkChecks.length ? "good" : "",
        body: linkChecks.length ? `${linkChecks.length} 条回执已进入巡检视图。` : "保存回执后会自动出现在链接巡检表。",
      },
      {
        title: "存活巡检",
        state: brokenLinks ? "有风险" : healthyLinks ? "可检测" : "待确认",
        tone: brokenLinks ? "bad" : healthyLinks ? "good" : "warn",
        body: brokenLinks ? "异常链接先处理再检测。" : healthyLinks ? `${healthyLinks} 条链接可作为检测前置证据。` : "缺少明确可访问链接。",
      },
      {
        title: "GEO 检测",
        state: detectionResults.length ? "已检测" : detectionPreflight.runnable ? "待运行" : "联检未过",
        tone: detectionResults.length ? "good" : detectionPreflight.runnable ? "warn" : "bad",
        body: detectionResults.length ? `${detectionResults.length} 条检测结果已生成。` : detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "等待回执和存活状态。",
      },
    ],
  };
}

function renderLinkInspectionRelay() {
  const box = $("#linkInspectionRelay");
  if (!box) return;
  const relay = linkInspectionState();
  box.innerHTML = `
    <div class="link-relay-head ${escapeHtml(relay.tone || "")}">
      <div>
        <span class="section-kicker">巡检接力</span>
        <strong>${escapeHtml(relay.title)}</strong>
        <p>${escapeHtml(relay.body)}</p>
      </div>
      <div class="link-relay-actions">
        <button id="linkRelayPrimaryBtn" type="button" data-link-relay-action="${escapeHtml(relay.actionKey)}">${escapeHtml(relay.buttonLabel)}</button>
        <button id="linkRelayReceiptBtn" class="ghost" type="button">补录回执</button>
      </div>
    </div>
    <div class="link-relay-metrics">${renderMetricStrip(relay.stats)}</div>
    <div class="link-relay-queue">
      ${relay.queue
        .map((item, index) => `
          <article class="link-relay-step ${escapeHtml(item.tone || "")}">
            <span>${String(index + 1).padStart(2, "0")}</span>
            <div>
              <strong>${escapeHtml(item.title)}</strong>
              ${badge(item.state)}
              <p>${escapeHtml(item.body)}</p>
            </div>
          </article>
        `)
        .join("")}
    </div>
  `;
  $("#linkRelayPrimaryBtn")?.addEventListener("click", () => runLinkRelayAction().catch(handleError));
  $("#linkRelayReceiptBtn")?.addEventListener("click", openReceiptWorkArea);
}

function renderContentWorkspace() {
  const workspace = state.contentWorkspace || {};
  const articles = workspace.articles || (state.snapshot || {}).article_tasks || [];
  const publishTasks = workspace.publish_tasks || (state.snapshot || {}).publish_tasks || [];
  const qualityChecks = workspace.quality_checks || [];
  const qualitySummary = workspace.quality_summary || {};
  const receipts = workspace.publish_receipts || [];
  const mediaPlatforms = rankedMediaRecommendations(enabledMediaPlatforms(), publishTasks);

  setPublishConfirmed(readPublishConfirmed(selectedProject().project_id));
  renderContentControlSurfaces();

  setRichOptions(
    $("#qualityArticleSelect"),
    articles,
    $("#qualityArticleSelect")?.value || state.selectedArticle?.article_task_id || "",
    "选择文章",
    "article_task_id",
    (item) => `${item.keyword || "-"} · ${shortText(item.title || "未命名文章", 42)}`,
  );
  setRichOptions(
    $("#publishReceiptTask"),
    publishTasks,
    $("#publishReceiptTask")?.value || "",
    "选择发文任务",
    "publish_task_id",
    (item) => `${item.status || "-"} · ${shortText(item.title || item.channel_name || "未命名任务", 42)}`,
  );

  const qualityBox = $("#qualitySummary");
  if (qualityBox) {
    const items = [
      ["质检数", qualitySummary.total || 0],
      ["通过", qualitySummary.pass_count || 0],
      ["风险", qualitySummary.risk_count || 0],
      ["均分", qualitySummary.average_score || 0],
    ];
    qualityBox.innerHTML = items
      .map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
      .join("");
  }

  const qualityRows = qualityChecks.map((item) => {
    const issues = item.issues || item.issues_json || [];
    return `
      <tr>
        <td>${escapeHtml(shortText(item.title || item.article_task_id, 56))}</td>
        <td>${escapeHtml(item.keyword || "-")}</td>
        <td>${badge(item.check_status)}</td>
        <td>${escapeHtml(item.score ?? "-")}</td>
        <td>${escapeHtml(shortText(Array.isArray(issues) ? issues.join("；") : issues, 90))}</td>
      </tr>
    `;
  });
  const passCount = qualitySummary.pass_count || qualityChecks.filter((item) => isPositiveStatus(item.check_status)).length;
  const riskCount = qualitySummary.risk_count || countByText(qualityChecks, (item) => `${item.check_status || ""} ${asArray(item.issues || item.issues_json).join(" ")}`, /风险|失败|退回|问题|禁止|不合格|fail/);
  const avgScore = Number(qualitySummary.average_score || 0);
  const avgScoreProgress = scoreProgress(avgScore);
  $("#qualityTable").innerHTML = table(["文章", "关键词", "结论", "评分", "问题"], qualityRows, {
    title: "结构化质检回流",
    caption: "问题会回流到模板、品牌事实、禁用词和人工抽检。",
    status: riskCount ? `${riskCount} 条需修复` : "质检正常",
    tone: riskCount ? "warn" : "good",
    summaryItems: [
      { label: "质检记录", value: qualityChecks.length, detail: "已保存判断" },
      { label: "通过", value: passCount, progress: qualityChecks.length ? passCount / qualityChecks.length : 0, tone: progressTone(qualityChecks.length ? passCount / qualityChecks.length : 0) },
      { label: "均分", value: scoreDisplay(avgScore), progress: avgScoreProgress, tone: progressTone(avgScoreProgress) },
      { label: "回流风险", value: riskCount, tone: riskCount ? "bad" : "good" },
    ],
  });

  const receiptRows = receipts.map((item) => `
    <tr>
      <td>${escapeHtml(shortText(item.title || item.publish_task_id || item.article_task_id, 56))}</td>
      <td>${escapeHtml(vendorDisplayName(item.vendor_name || "-"))}</td>
      <td>${badge(item.link_status)}</td>
      <td>${sourceLink(item.publish_url, "链接")}</td>
      <td>${escapeHtml(item.external_order_id || "-")}</td>
      <td>${escapeHtml(shortText(item.notes || "-", 60))}</td>
    </tr>
  `);
  const liveReceiptCount = receipts.filter((item) => isPositiveStatus(item.link_status)).length;
  const warningReceiptCount = countByText(receipts, (item) => `${item.link_status || ""} ${item.notes || ""}`, /失败|异常|失效|404|待|未/);
  $("#publishReceiptTable").innerHTML = table(["任务", "供应商", "链接状态", "发布链接", "订单", "备注"], receiptRows, {
    title: "发布回执与媒介确认",
    caption: "每条回执都要进入链接存活率巡检。",
    status: warningReceiptCount ? `${warningReceiptCount} 条需确认` : "回执正常",
    tone: warningReceiptCount ? "warn" : "good",
    summaryItems: [
      { label: "回执", value: receipts.length, detail: "供应商 / 订单 / 链接" },
      { label: "可访问", value: liveReceiptCount, progress: receipts.length ? liveReceiptCount / receipts.length : 0, tone: progressTone(receipts.length ? liveReceiptCount / receipts.length : 0) },
      { label: "待确认", value: warningReceiptCount, tone: warningReceiptCount ? "warn" : "good" },
    ],
  });

  const mediaInsightItems = mediaPlatforms.slice(0, 6).map((item, index) => {
    const taskCount = Number(item.task_count || 0);
    const avgPrice = publishTasks
      .filter((task) => String(task.platform_key || "").trim() === String(item.platform_id || "").trim())
      .reduce((sum, task) => sum + Number(task.estimated_cost || 0), 0);
    const avgPriceText = taskCount ? `${Math.round((avgPrice / taskCount) * 100) / 100} 元/篇` : (item.price_rule || "待选单价");
    const reasons = asArray(item.recommendation_reasons);
    return {
      title: platformDisplayName(item),
      platformId: item.platform_id || item.platform_name,
      rank: index + 1,
      score: item.recommendation_score || 0,
      badge: `推荐 ${item.recommendation_score || 0}`,
      badgeTone: index === 0 ? "good" : "warn",
      tone: taskCount ? "good" : "warn",
      body: taskCount ? `当前队列 ${taskCount} 篇，${avgPriceText}` : shortText(item.price_rule || "按优先级、接口状态、补发规则和行业适配推荐。", 56),
      meta: reasons.length ? reasons.join(" / ") : shortText(`${vendorDisplayName(item.vendor_name)} · ${modeLabel(item.publish_mode || "manual")} · ${item.notes || "按当前规则可继续选刊"}`, 72),
    };
  });
  renderMediaRecommendationCards("#contentMediaRecommendation", mediaInsightItems);

  const issueCounter = new Map();
  const suggestionCounter = new Map();
  const suggestionByIssue = new Map();
  qualityChecks.forEach((item) => {
    const issues = asArray(item.issues || item.issues_json);
    const suggestions = asArray(item.suggestions || item.suggestions_json);
    issues.forEach((issue, index) => {
      const key = String(issue || "").trim();
      if (!key) return;
      issueCounter.set(key, (issueCounter.get(key) || 0) + 1);
      const suggestion = String(suggestions[index] || suggestions[0] || "").trim();
      if (suggestion) {
        const bucket = suggestionByIssue.get(key) || new Map();
        bucket.set(suggestion, (bucket.get(suggestion) || 0) + 1);
        suggestionByIssue.set(key, bucket);
      }
    });
    suggestions.forEach((suggestion) => {
      const key = String(suggestion || "").trim();
      if (!key) return;
      suggestionCounter.set(key, (suggestionCounter.get(key) || 0) + 1);
    });
  });
  const feedbackItems = Array.from(issueCounter.entries())
    .sort((left, right) => right[1] - left[1])
    .slice(0, 6)
    .map(([issue, count]) => {
      const matchedSuggestion = Array.from((suggestionByIssue.get(issue) || suggestionCounter).entries())
        .sort((left, right) => right[1] - left[1])[0];
      const route = qualityFeedbackRoute(issue);
      return {
        title: issue,
        badge: `${count} 次`,
        badgeTone: count >= 2 ? "bad" : "warn",
        tone: count >= 2 ? "bad" : "warn",
        body: matchedSuggestion ? `建议回流：${matchedSuggestion[0]}` : "当前没有结构化建议，建议人工补齐修复动作。",
        meta: `${route.label}：模板、品牌事实、禁用词或人工抽检规则。`,
        actionLabel: route.label,
        actionIssue: issue,
      };
    });
  renderInsightCards("#contentErrorFeedback", feedbackItems, "当前没有质检问题，错误回流会在这里汇总。");
}

function renderPublish() {
  const publishTasks = (state.snapshot || {}).publish_tasks || [];
  const publishedCount = publishTasks.filter((item) => isPositiveStatus(item.status)).length;
  const pendingCount = countByText(publishTasks, (item) => item.status, /待|发布中|pending|queued|running/);
  const failedCount = countByText(publishTasks, (item) => item.status, /失败|异常|failed|error/);
  const rows = publishTasks.map((item) => `
    <tr>
      <td>${escapeHtml(item.title)}</td>
      <td>${escapeHtml(channelDisplayName(item.channel_name))}</td>
      <td>${escapeHtml(vendorDisplayName(item.vendor_name))}</td>
      <td>${badge(item.status)}</td>
      <td>${sourceLink(item.publish_url, "打开")}</td>
      <td>${escapeHtml(item.external_order_id)}</td>
    </tr>
  `);
  $("#publishTable").innerHTML = table(["标题", "渠道", "供应商", "状态", "发布链接", "订单"], rows, {
    title: "媒介发布队列",
    caption: "确认发布后进入回执登记和 T+ 链接巡检。",
    status: failedCount ? `${failedCount} 条发布异常` : pendingCount ? `${pendingCount} 条待发布` : "发布队列稳定",
    tone: failedCount ? "bad" : pendingCount ? "warn" : "good",
    summaryItems: [
      { label: "发布任务", value: publishTasks.length, detail: "按媒介与供应商拆分" },
      { label: "已发布", value: publishedCount, progress: publishTasks.length ? publishedCount / publishTasks.length : 0, tone: progressTone(publishTasks.length ? publishedCount / publishTasks.length : 0) },
      { label: "待发布", value: pendingCount, tone: pendingCount ? "warn" : "good" },
      { label: "异常", value: failedCount, tone: failedCount ? "bad" : "good" },
    ],
  });
}

function renderDetection() {
  const detectionTasks = (state.snapshot || {}).detection_tasks || [];
  const detectionResults = (state.snapshot || {}).detection_results || [];
  const completedTasks = detectionTasks.filter((item) => isPositiveStatus(item.status)).length;
  const pendingTasks = countByText(detectionTasks, (item) => item.status, /待|计划|pending|queued|running/);
  const failedTasks = countByText(detectionTasks, (item) => item.status, /失败|异常|failed|error/);
  const taskRows = detectionTasks.map((item) => `
    <tr>
      <td>${escapeHtml(item.keyword)}</td>
      <td>${escapeHtml(platformDisplayName(item.platform))}</td>
      <td>${escapeHtml(item.checkpoint)}</td>
      <td>${badge(item.status)}</td>
      <td>${escapeHtml(item.scheduled_at)}</td>
    </tr>
  `);
  $("#detectionTaskTable").innerHTML = table(["关键词", "平台", "批次", "状态", "计划时间"], taskRows, {
    title: "T+ 检测任务矩阵",
    caption: "按关键词、平台和批次推进存活率与曝光检测。",
    status: failedTasks ? `${failedTasks} 条检测异常` : pendingTasks ? `${pendingTasks} 条待运行` : "任务已清空",
    tone: failedTasks ? "bad" : pendingTasks ? "warn" : "good",
    summaryItems: [
      { label: "任务", value: detectionTasks.length, detail: "关键词 x 平台 x 批次" },
      { label: "完成", value: completedTasks, progress: detectionTasks.length ? completedTasks / detectionTasks.length : 0, tone: progressTone(detectionTasks.length ? completedTasks / detectionTasks.length : 0) },
      { label: "待运行", value: pendingTasks, tone: pendingTasks ? "warn" : "good" },
      { label: "异常", value: failedTasks, tone: failedTasks ? "bad" : "good" },
    ],
  });

  const passResults = detectionResults.filter((item) => isPositiveStatus(item.judgement)).length;
  const riskResults = countByText(detectionResults, (item) => item.judgement, /未达标|低|失败|异常|补发|risk|fail/);
  const avgExposure = detectionResults.length
    ? detectionResults.reduce((sum, item) => sum + Number(item.exposure_score || 0), 0) / detectionResults.length
    : 0;
  const resultRows = detectionResults.map((item) => `
    <tr>
      <td>${escapeHtml(platformDisplayName(item.platform))}</td>
      <td>${escapeHtml(item.query)}</td>
      <td>${percent(item.exposure_score)}</td>
      <td>${percent(item.mention_score)}</td>
      <td>${badge(item.judgement)}</td>
    </tr>
  `);
  $("#detectionResultTable").innerHTML = table(["平台", "问题", "曝光", "提及", "判断"], resultRows, {
    title: "GEO 检测结果",
    caption: "用于判断达标交付、复投补发或人工复核。",
    status: riskResults ? `${riskResults} 条低表现` : "结果稳定",
    tone: riskResults ? "warn" : "good",
    summaryItems: [
      { label: "结果", value: detectionResults.length, detail: "采集后自动汇总" },
      { label: "达标", value: passResults, progress: detectionResults.length ? passResults / detectionResults.length : 0, tone: progressTone(detectionResults.length ? passResults / detectionResults.length : 0) },
      { label: "平均曝光", value: percent(avgExposure), progress: avgExposure, tone: progressTone(avgExposure) },
      { label: "需处理", value: riskResults, tone: riskResults ? "warn" : "good" },
    ],
  });
}

function latestDeliveryBranchDecision() {
  const decision = state.latestBranchDecision;
  const projectId = selectedProject().project_id;
  if (decision && (!decision.project_id || !projectId || decision.project_id === projectId)) return decision;
  const branchKey = String(selectedProject().last_branch_key || "").trim();
  if (!branchKey) return null;
  const branchMap = {
    deliver: {
      branch_label: "达标交付",
      reason: "项目已记录达标交付分支，可继续生成报告或同步交付。",
    },
    retry: {
      branch_label: "继续补发",
      reason: "项目已记录补发分支，下一步生成补发任务并复测。",
    },
    manual: {
      branch_label: "人工复核",
      reason: "项目已记录人工复核分支，需要人工确认风险和交付口径。",
    },
  };
  const meta = branchMap[branchKey] || {
    branch_label: branchKey,
    reason: "项目已记录分支判断，请查看交付记录或重新生成分支。",
  };
  return {
    ok: true,
    project_id: projectId,
    branch_key: branchKey,
    branch_index: branchKey === "deliver" ? 0 : branchKey === "retry" ? 1 : 2,
    remaining_retry_rounds: null,
    can_retry: branchKey === "retry",
    source: "project_snapshot",
    ...meta,
  };
}

function deliveryToneForBranch(decision) {
  if (!decision) return "";
  if (decision.branch_key === "deliver") return "good";
  if (decision.branch_key === "retry") return "warn";
  if (decision.branch_key === "manual") return "bad";
  return toneForText(decision.branch_label || decision.reason || "");
}

function renderDeliveryCommandPanel(context) {
  const box = $("#deliveryCommandPanel");
  if (!box) return;
  const {
    baselineSession,
    detectionPreflight,
    linkChecks,
    brokenLinkCount,
    detectionResults,
    branch,
    reportReady,
    metricPass,
    lowKeywords,
  } = context;
  let actionKey = "blocked";
  let actionLabel = "查看阻断项";
  let title = "交付证据不足";
  let body = "先补齐投放前基线、发布回执、链接存活和无痕检测前置。";
  let tone = "bad";
  if (!baselineSession) {
    title = "缺少投放前基线";
    body = "没有投放前数据时，报告不能证明 GEO 优化增量。";
    actionKey = "baseline";
    actionLabel = "去做基线";
  } else if (!linkChecks.length || brokenLinkCount) {
    title = brokenLinkCount ? "链接巡检异常" : "缺少存活率巡检";
    body = brokenLinkCount ? `${brokenLinkCount} 条发布链接异常，需要先补发或换媒介。` : "发布回执后必须确认链接仍可访问。";
    actionKey = "link";
    actionLabel = "处理链接巡检";
    tone = brokenLinkCount ? "bad" : "warn";
  } else if (!detectionResults.length && detectionPreflight.runnable) {
    title = "可以运行 T+ 检测";
    body = `当前有 ${detectionPreflight.pendingDueTasks || detectionPreflight.pendingTasks} 个检测任务满足运行条件。`;
    actionKey = "detect";
    actionLabel = "运行检测";
    tone = "good";
  } else if (!detectionResults.length) {
    title = "检测前置未通过";
    body = detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "检测任务尚未满足运行条件。";
    actionKey = "settings";
    actionLabel = "查看检测前置";
    tone = detectionPreflight.issues.length ? "bad" : "warn";
  } else if (!branch) {
    title = "检测结果待分支判断";
    body = "需要明确本轮是交付、补发复投还是人工复核。";
    actionKey = "branch";
    actionLabel = "生成分支判断";
    tone = "warn";
  } else if (branch.branch_key === "retry") {
    title = "本轮建议补发复投";
    body = lowKeywords.length ? `${lowKeywords.length} 个低曝光词需要补发或替换媒介。` : "分支判断要求补发复测。";
    actionKey = "regen";
    actionLabel = "生成补发";
    tone = "warn";
  } else if ((metricPass || branch.branch_key === "deliver") && !reportReady) {
    title = "可以生成交付报告";
    body = "当前指标或分支已支持交付，报告需包含基线、检测、风险和复投建议。";
    actionKey = "report";
    actionLabel = "生成报告";
    tone = "good";
  } else if (reportReady) {
    title = "报告已生成";
    body = "可同步飞书或交付客户，并按计划节点继续月检复盘。";
    actionKey = "sync";
    actionLabel = "同步飞书";
    tone = "good";
  }

  const cards = [
    ["基线", baselineSession ? "已建立" : "缺失", baselineSession ? "可做投放前 / 当前对比" : "不可证明投放增量", baselineSession ? "good" : "bad"],
    ["无痕前置", detectionPreflight.issues.some((item) => /无痕|入口/.test(item)) ? "未通过" : "可继续", detectionPreflight.issues[0] || detectionPreflight.warnings[0] || "检测入口可用", detectionPreflight.issues.length ? "bad" : "good"],
    ["存活率", linkChecks.length ? `${Math.max(0, linkChecks.length - brokenLinkCount)}/${linkChecks.length}` : "未巡检", brokenLinkCount ? `${brokenLinkCount} 条异常` : "断链会回流补发", brokenLinkCount ? "bad" : linkChecks.length ? "good" : "warn"],
    ["报告", reportReady ? "已生成" : "待生成", reportReady ? "可交付或同步" : "需检测、分支和风险说明", reportReady ? "good" : "warn"],
  ];
  box.innerHTML = `
    <div class="delivery-command-lead ${escapeHtml(tone)}">
      <span>当前交付判断</span>
      <strong>${escapeHtml(title)}</strong>
      <p>${escapeHtml(body)}</p>
      <button id="deliveryCommandPrimaryBtn" type="button" data-delivery-command-action="${escapeHtml(actionKey)}">${escapeHtml(actionLabel)}</button>
    </div>
    ${cards
      .map(([label, value, detail, itemTone]) => `
        <div class="delivery-command-card ${escapeHtml(itemTone)}">
          <span>${escapeHtml(label)}</span>
          <strong>${escapeHtml(value)}</strong>
          <p>${escapeHtml(detail)}</p>
        </div>
      `)
      .join("")}
  `;
  $("#deliveryCommandPrimaryBtn")?.addEventListener("click", () => runDeliveryCommandAction(actionKey).catch(handleError));
}

async function runDeliveryCommandAction(actionKey) {
  if (actionKey === "detect") return runDetectionNow();
  if (actionKey === "branch") return buildBranchDecisionNow();
  if (actionKey === "regen") return prepareRegenerationNow();
  if (actionKey === "report") return buildReportNow();
  if (actionKey === "sync") return syncFeishuNow();
  if (actionKey === "baseline") {
    activateView("company");
    window.setTimeout(() => focusWorkArea("#companyRunBaselineBtn"), 80);
    return { ok: true, action: actionKey };
  }
  if (actionKey === "link_check") {
    focusWorkArea("#linkInspectionRelay");
    return { ok: true, action: actionKey };
  }
  if (actionKey === "settings") {
    activateView("settings");
    window.setTimeout(() => focusWorkArea("#settingsDetectionList"), 80);
    return { ok: true, action: actionKey };
  }
  focusWorkArea("#deliveryLoopGate");
  return { ok: true, action: actionKey };
}

function renderDeliveryPlanner() {
  const summaryBox = $("#deliveryPlanSummary");
  if (!summaryBox) return;

  const workspace = state.deliveryWorkspace || {};
  const snapshot = state.snapshot || {};
  const scorecard = workspace.scorecard || {};
  const delivery = workspace.delivery_record || snapshot.delivery_record || {};
  const rollup = snapshot.rollup || {};
  const publishTasks = snapshot.publish_tasks || [];
  const detectionTasks = workspace.detection_tasks || snapshot.detection_tasks || [];
  const detectionResults = workspace.detection_results || snapshot.detection_results || [];
  const lowKeywords = workspace.low_exposure_keywords || [];
  const exposureSessions = workspace.exposure_sessions || [];
  const advice = workspace.republish_advice || [];
  const linkChecks = workspace.link_checks || [];
  const qualityChecks = workspace.quality_checks || [];
  const branch = latestDeliveryBranchDecision();

  const publishedCount = publishTasks.filter((item) => /已发布|已收录|完成|成功/.test(String(item.status || ""))).length;
  const pendingPublishCount = publishTasks.filter((item) => /待发布|待补发/.test(String(item.status || ""))).length;
  const failedPublishCount = publishTasks.filter((item) => /失败|异常/.test(String(item.status || ""))).length;
  const pendingDetectionCount = detectionTasks.filter((item) => !/已检测|完成|成功/.test(String(item.status || ""))).length;
  const detectedTaskCount = detectionTasks.length - pendingDetectionCount;
  const reportReady = Boolean(delivery.report_markdown_path || delivery.report_json_path);
  const overallPass = Boolean(scorecard.overall_pass);
  const doubaoPass = Boolean(scorecard.doubao_pass);
  const metKeywords = Number(scorecard.brand_hit_keywords || 0);
  const totalKeywords = Number(scorecard.total_keywords || 0);
  const deliveryStatus = scorecard.delivery_status || delivery.status || rollup.delivery_status || selectedProject().status || "待开始";
  const nextAction = scorecard.next_action || delivery.next_action || rollup.next_action || "先完成发布、检测和分支判断。";
  const baselineSession = state.exposureSessions
    .filter((item) => item.source_project_id === selectedProject().project_id)
    .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0];
  const brokenLinkCount = linkChecks.filter((item) => /失败|404|异常|断链|失效/.test(String(item.link_status || item.status || ""))).length;
  const hasStructuredFeedback = qualityChecks.some((item) => {
    const issues = asArray(item.issues || item.issues_json);
    const suggestions = asArray(item.suggestions || item.suggestions_json);
    return issues.length || suggestions.length || /需修复|高风险|驳回/.test(String(item.check_status || ""));
  });
  const detectionPreflight = detectionPreflightState();
  const resultPassCount = detectionResults.filter((item) => isPositiveStatus(item.judgement)).length;
  const resultRiskCount = countByText(detectionResults, (item) => item.judgement, /未达标|低|失败|异常|补发|risk|fail/);
  const metricPass = overallPass && doubaoPass;
  const branchTone = deliveryToneForBranch(branch);

  const summaryItems = [
    { label: "交付状态", value: deliveryStatus, valueKind: "textual", detail: nextAction, tone: toneForText(deliveryStatus), progress: isPositiveStatus(deliveryStatus) ? 1 : pendingPublishCount ? 0.58 : 0.34 },
    { label: "整体曝光", value: percent(scorecard.overall_visibility), detail: "当前全平台均值", progress: scoreProgress(scorecard.overall_visibility), tone: overallPass ? "good" : detectionResults.length ? "warn" : "", trend: [0, scoreProgress(scorecard.overall_visibility) * 0.72, scoreProgress(scorecard.overall_visibility)] },
    { label: "豆包曝光", value: percent(scorecard.doubao_visibility), detail: "重点平台表现", progress: scoreProgress(scorecard.doubao_visibility), tone: doubaoPass ? "good" : detectionResults.length ? "warn" : "", trend: [0, scoreProgress(scorecard.doubao_visibility) * 0.8, scoreProgress(scorecard.doubao_visibility)] },
    { label: "达标关键词", value: `${metKeywords} / ${totalKeywords}`, detail: "命中关键词", progress: totalKeywords ? metKeywords / totalKeywords : 0, tone: totalKeywords && metKeywords >= totalKeywords ? "good" : metKeywords ? "warn" : "" },
    { label: "待检测", value: pendingDetectionCount, detail: `${detectedTaskCount} 条已检测`, progress: detectionTasks.length ? detectedTaskCount / detectionTasks.length : 0, tone: pendingDetectionCount ? "warn" : detectedTaskCount ? "good" : "" },
    { label: "待补发", value: pendingPublishCount, detail: `${publishedCount} / ${publishTasks.length || 0} 已发布`, progress: publishTasks.length ? pendingPublishCount / publishTasks.length : 0, tone: pendingPublishCount ? "warn" : failedPublishCount ? "bad" : "good" },
    { label: "低曝光词", value: lowKeywords.length, detail: "进入复投判断", progress: totalKeywords ? lowKeywords.length / totalKeywords : 0, tone: lowKeywords.length ? "warn" : detectionResults.length ? "good" : "" },
  ];
  summaryBox.innerHTML = renderMetricStrip(summaryItems);
  renderDeliveryCommandPanel({
    baselineSession,
    detectionPreflight,
    linkChecks,
    brokenLinkCount,
    detectionResults,
    branch,
    reportReady,
    metricPass,
    lowKeywords,
  });

  const steps = [
    ["发布资产", publishedCount ? `${publishedCount} / ${publishTasks.length}` : "待发布", publishedCount ? "good" : pendingPublishCount ? "warn" : ""],
    ["T+检测", detectionResults.length ? `${detectionResults.length} 条结果` : pendingDetectionCount ? `${pendingDetectionCount} 待测` : "待计划", detectionResults.length ? "good" : pendingDetectionCount ? "warn" : ""],
    ["指标判断", metricPass ? "达到默认线" : detectionResults.length ? "低于默认线" : "待检测", metricPass ? "good" : detectionResults.length ? "warn" : ""],
    ["分支判断", branch?.branch_label || "待生成", branchTone || "warn"],
    ["补发任务", pendingPublishCount ? `${pendingPublishCount} 待处理` : branch?.branch_key === "retry" ? "可生成补发" : "无待补发", pendingPublishCount || branch?.branch_key === "retry" ? "warn" : "good"],
    ["复测", pendingPublishCount ? "补发后复测" : detectedTaskCount ? "可继续复测" : "待检测", pendingPublishCount ? "warn" : detectedTaskCount ? "good" : ""],
    ["交付报告", reportReady ? "已生成" : metricPass ? "待生成" : "待达标", reportReady ? "good" : metricPass ? "warn" : ""],
  ];
  $("#deliveryPlanSteps").innerHTML = renderProcessSteps(
    steps.map(([title, stateText, tone]) => ({
      title,
      state: stateText,
      tone,
      body: title === "T+检测"
        ? "使用隔离会话采集模型回答，避免历史上下文污染。"
        : title === "补发任务"
          ? "未达标或媒介异常会生成补发与复投动作。"
          : title === "交付报告"
            ? "汇总基线、当前效果、风险和下一轮建议。"
            : "",
    })),
    { mode: "plan", compact: true, padIndex: false, bodyLimit: 48 },
  );

  const loopItems = [
    {
      title: "投放前基线",
      badge: baselineSession ? "已建立" : "缺失",
      tone: baselineSession ? "good" : "bad",
      body: baselineSession
        ? `基线批次 ${baselineSession.status || "已记录"}，可生成投放前 / 当前对比。`
        : "没有独立基线时，报告不能声明真实提升，只能展示当前检测。",
    },
    {
      title: "无痕检测环境",
      badge: "待验证",
      tone: "bad",
      body: "代理、账号、会话清理和指纹隔离还没有形成可审计状态。",
    },
    {
      title: "链接存活巡检",
      badge: linkChecks.length ? `${linkChecks.length} 条` : "未巡检",
      tone: linkChecks.length ? (brokenLinkCount ? "warn" : "good") : "warn",
      body: linkChecks.length
        ? `当前 ${brokenLinkCount} 条异常或待补发，需跟发布回执闭合。`
        : "发布回执后必须进入链接存活和收录状态巡检。",
    },
    {
      title: "结构化错误回流",
      badge: hasStructuredFeedback ? "已记录" : "待沉淀",
      tone: hasStructuredFeedback ? "good" : qualityChecks.length ? "warn" : "warn",
      body: hasStructuredFeedback
        ? "质检问题已可回流到模板、品牌事实、禁用词或抽检规则。"
        : "质检不应只写自由备注，需要能驱动下一轮生成和补发。",
    },
    {
      title: "分支与复投",
      badge: branch?.branch_label || "待判断",
      tone: branchTone || (detectionResults.length ? "warn" : "bad"),
      body: branch
        ? (branch.branch_key === "deliver" ? "当前分支可交付。" : branch.branch_key === "retry" ? "当前分支建议补发并复测。" : "当前分支需要人工复核。")
        : "检测结果出来后必须生成分支判断，不能人工凭感觉复投。",
    },
    {
      title: "交付报告",
      badge: reportReady ? "已生成" : "待生成",
      tone: reportReady ? "good" : metricPass ? "warn" : "bad",
      body: reportReady
        ? "报告资产已存在，可同步飞书或交付客户。"
        : "报告必须包含基线、当前检测、风险解释、补发建议和下一轮动作。",
    },
  ];
  const loopBox = $("#deliveryLoopGate");
  if (loopBox) {
    loopBox.innerHTML = loopItems
      .map((item, index) => `
        <article class="delivery-loop-item ${escapeHtml(item.tone || "")}">
          <span>${String(index + 1).padStart(2, "0")}</span>
          <div>
            <div class="delivery-loop-item-head">
              <strong>${escapeHtml(item.title)}</strong>
              ${badge(item.badge)}
            </div>
            <p>${escapeHtml(item.body)}</p>
          </div>
        </article>
      `)
      .join("");
  }

  const resultBox = $("#deliveryResultPanel");
  if (resultBox) {
    let resultAction = "blocked";
    let resultTitle = "等待检测证据";
    let resultBody = "先完成发布回执、链接存活巡检和无痕检测入口联检，再进入 T+ 检测。";
    let resultButton = "查看前置";
    let resultTone = detectionPreflight.issues.length ? "bad" : "warn";

    if (!detectionResults.length && detectionPreflight.runnable) {
      resultAction = "detect";
      resultTitle = "可以运行 T+ 检测";
      resultBody = `当前有 ${detectionPreflight.pendingDueTasks || detectionPreflight.pendingTasks} 个检测任务满足运行条件。`;
      resultButton = "运行检测";
      resultTone = "good";
    } else if (!detectionResults.length && detectionPreflight.issues.length) {
      resultAction = "blocked";
      resultBody = detectionPreflight.issues[0];
    } else if (detectionResults.length && !branch) {
      resultAction = "branch";
      resultTitle = "检测结果待分支判断";
      resultBody = "结果已经回来，需要判断本轮是交付、补发复投还是人工复核。";
      resultButton = "分支判断";
      resultTone = "warn";
    } else if (branch?.branch_key === "retry") {
      resultAction = "regen";
      resultTitle = "本轮建议补发复投";
      resultBody = `分支判断为补发，剩余 ${branch.remaining_retry_rounds ?? "待计算"} 轮复投机会。`;
      resultButton = "生成补发";
      resultTone = "warn";
    } else if ((metricPass || branch?.branch_key === "deliver") && !reportReady) {
      resultAction = "report";
      resultTitle = "可以生成交付报告";
      resultBody = "当前分支和指标已接近交付状态，报告需汇总基线、检测、风险与下一轮建议。";
      resultButton = "生成报告";
      resultTone = "good";
    } else if (reportReady) {
      resultAction = "sync";
      resultTitle = "报告已生成";
      resultBody = "交付报告资产已经生成，可同步飞书或交付客户。";
      resultButton = "同步飞书";
      resultTone = "good";
    } else if (detectionResults.length && branch) {
      resultAction = "report";
      resultTitle = "分支已生成";
      resultBody = "当前分支尚未达默认交付线，可先复核低曝光词、补发建议和报告口径。";
      resultButton = "生成报告";
      resultTone = branchTone || "warn";
    }

    const resultItems = [
      { label: "检测结果", value: detectionResults.length, detail: detectionResults.length ? `达标 ${resultPassCount} / 风险 ${resultRiskCount}` : "暂无结果", tone: detectionResults.length ? "good" : resultTone },
      { label: "待检测任务", value: pendingDetectionCount, detail: detectedTaskCount ? `${detectedTaskCount} 已完成` : "等待运行", tone: pendingDetectionCount ? "warn" : detectionResults.length ? "good" : "" },
      { label: "分支状态", value: branch?.branch_label || "待判断", detail: branch?.reason || "检测后必须生成分支", tone: branchTone || (detectionResults.length ? "warn" : "") },
      { label: "报告状态", value: reportReady ? "已生成" : (metricPass || branch?.branch_key === "deliver") ? "可生成" : "待达标", detail: reportReady ? "可同步或交付" : "需包含基线与风险", tone: reportReady ? "good" : (metricPass || branch?.branch_key === "deliver") ? "warn" : "" },
    ];

    resultBox.innerHTML = `
      <div class="delivery-result-lead ${escapeHtml(resultTone)}">
        <div>
          <span class="section-kicker">当前结果</span>
          <strong>${escapeHtml(resultTitle)}</strong>
          <p>${escapeHtml(resultBody)}</p>
        </div>
        <button id="deliveryResultPrimaryBtn" type="button" data-delivery-result-action="${escapeHtml(resultAction)}">${escapeHtml(resultButton)}</button>
      </div>
      <div class="delivery-result-metrics">
        ${resultItems
          .map((item) => `
            <article class="delivery-result-metric ${escapeHtml(item.tone || "")}">
              <span>${escapeHtml(item.label)}</span>
              <strong>${escapeHtml(item.value)}</strong>
              <p>${escapeHtml(item.detail || "")}</p>
            </article>
          `)
          .join("")}
      </div>
    `;
    $("#deliveryResultPrimaryBtn")?.addEventListener("click", () => runDeliveryResultAction().catch(handleError));
  }

  const branchBox = $("#deliveryBranchDecision");
  if (branchBox) {
    if (branch) {
      const keywords = (branch.underperforming_keywords || []).slice(0, 6).map((item) => item.keyword || item).filter(Boolean);
      branchBox.innerHTML = `
        <div class="branch-card ${escapeHtml(branchTone)}">
          <div>
            ${badge(branch.branch_label || branch.branch_key || "已判断")}
            <strong>${escapeHtml(branch.reason || "已生成当前交付分支。")}</strong>
          </div>
          <dl>
            <div><dt>当前轮次</dt><dd>${escapeHtml(branch.current_retry_round ?? "-")} / ${escapeHtml(branch.max_retry_rounds ?? "-")}</dd></div>
            <div><dt>剩余补发</dt><dd>${escapeHtml(branch.remaining_retry_rounds ?? "待计算")} 轮</dd></div>
            <div><dt>是否可补发</dt><dd>${escapeHtml(branch.can_retry ? "可以" : "否")}</dd></div>
          </dl>
          ${keywords.length ? `<p>低表现词：${escapeHtml(keywords.join("、"))}</p>` : ""}
        </div>
      `;
    } else {
      branchBox.innerHTML = `
        <div class="branch-card">
          <div>
            ${badge(deliveryStatus)}
            <strong>${escapeHtml(nextAction)}</strong>
          </div>
          <p>${escapeHtml(detectionResults.length ? "点击“分支判断”后，系统会明确本轮是交付、补发还是人工复核。" : "当前还缺少检测结果，建议先运行 T+ 检测。")}</p>
        </div>
      `;
    }
  }

  const keywordBox = $("#deliveryLowKeywords");
  if (keywordBox) {
    keywordBox.innerHTML = lowKeywords.length
      ? lowKeywords
          .slice(0, 10)
          .map((item) => `
            <div class="delivery-keyword-item">
              <strong>${escapeHtml(item.keyword || "-")}</strong>
              <span>曝光 ${percent(item.exposure_rate)} · 提及 ${percent(item.mention_rate)}</span>
            </div>
          `)
          .join("")
      : `<div class="settings-empty">${escapeHtml(detectionResults.length ? "暂无低曝光核心词。" : "检测后会在这里列出低曝光词。")}</div>`;
  }

  const nextActions = [];
  if (!publishTasks.length) nextActions.push(["warn", "先进入生成发布，生成文章任务和发布队列。"]);
  if (pendingPublishCount) nextActions.push(["warn", `还有 ${pendingPublishCount} 条待发布或待补发任务，先处理发布队列。`]);
  if (failedPublishCount) nextActions.push(["bad", `存在 ${failedPublishCount} 条发布失败记录，先更换媒介或补齐回执。`]);
  if (pendingDetectionCount) nextActions.push(["warn", `运行检测计划，当前还有 ${pendingDetectionCount} 条待检测任务。`]);
  if (detectionResults.length && !branch) nextActions.push(["warn", "生成分支判断，明确本轮是否需要补发或人工复核。"]);
  if (branch?.branch_key === "retry") nextActions.push(["warn", `可进入补发，剩余 ${branch.remaining_retry_rounds ?? "待计算"} 轮复投机会。`]);
  if (metricPass && !reportReady) nextActions.push(["good", "指标已达默认线，可以生成交付报告。"]);
  if (reportReady) nextActions.push(["good", "交付报告已生成，可同步飞书或交付客户。"]);
  if (exposureSessions.length) nextActions.push(["", `已有 ${exposureSessions.length} 个曝光检测批次，可继续采集或导出。`]);
  if (!nextActions.length) nextActions.push(["", nextAction]);
  $("#deliveryNextActions").innerHTML = nextActions
    .slice(0, 6)
    .map(([tone, text]) => `<div class="delivery-action-item ${escapeHtml(tone)}">${escapeHtml(text)}</div>`)
    .join("");

  const adviceItems = advice.length ? advice : ["暂无复投建议，先完成检测和分支判断。"];
  $("#deliveryPlanAdvice").innerHTML = adviceItems
    .map((item) => `<div class="advice-item ${toneForText(item)}">${escapeHtml(item)}</div>`)
    .join("");
}

function renderDeliveryWorkspace() {
  renderDeliveryPlanner();
  renderLinkInspectionRelay();
  const workspace = state.deliveryWorkspace || {};
  const scorecard = workspace.scorecard || {};
  const project = selectedProject();
  const snapshot = state.snapshot || {};
  const metricBox = $("#deliveryMetrics");
  if (metricBox) {
    const bestRank = scorecard.best_rank === null || scorecard.best_rank === undefined ? "-" : scorecard.best_rank;
    const items = [
      ["整体曝光", percent(scorecard.overall_visibility)],
      ["豆包曝光", percent(scorecard.doubao_visibility)],
      ["平均提及", percent(scorecard.average_mention)],
      ["品牌命中", `${scorecard.brand_hit_keywords || 0} / ${scorecard.total_keywords || 0}`],
      ["最佳排名", bestRank],
      ["交付状态", scorecard.delivery_status || "-"],
    ];
    metricBox.innerHTML = items
      .map(([label, value]) => `<div class="metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
      .join("");
  }

  const advice = workspace.republish_advice || [];
  const adviceBox = $("#deliveryAdvice");
  if (adviceBox) {
    adviceBox.innerHTML = advice
      .map((item) => `<div class="advice-item ${toneForText(item)}">${escapeHtml(item)}</div>`)
      .join("");
  }

  const linkRows = (workspace.link_checks || []).map((item) => `
    <tr>
      <td>${escapeHtml(shortText(item.title || item.publish_task_id || item.article_task_id, 48))}</td>
      <td>${badge(item.link_status || item.status)}</td>
      <td>${sourceLink(item.publish_url, "打开")}</td>
      <td>${escapeHtml(item.external_order_id || "-")}</td>
      <td>${escapeHtml(item.checked_at || "-")}</td>
    </tr>
  `);
  const linkChecks = workspace.link_checks || [];
  const healthyLinks = linkChecks.filter((item) => isPositiveStatus(item.link_status || item.status)).length;
  const brokenLinks = linkChecks.filter((item) => /失败|404|异常|断链|失效|不可访问|failed|error/.test(String(item.link_status || item.status || ""))).length;
  const pendingLinks = Math.max(0, linkChecks.length - healthyLinks - brokenLinks);
  $("#linkCheckTable").innerHTML = table(["文章/任务", "链接状态", "链接", "订单", "检查时间"], linkRows, {
    title: "链接存活率巡检",
    caption: "断链、未收录或不可访问会进入补发队列。",
    status: brokenLinks ? `${brokenLinks} 条链接风险` : pendingLinks ? `${pendingLinks} 条待确认` : "链接状态稳定",
    tone: brokenLinks ? "bad" : healthyLinks ? "good" : "warn",
    summaryItems: [
      { label: "巡检记录", value: linkChecks.length, detail: "发布后持续跟踪" },
      { label: "存活", value: healthyLinks, progress: linkChecks.length ? healthyLinks / linkChecks.length : 0, tone: progressTone(linkChecks.length ? healthyLinks / linkChecks.length : 0) },
      { label: "异常", value: brokenLinks, tone: brokenLinks ? "bad" : "good" },
      { label: "待确认", value: pendingLinks, tone: pendingLinks ? "warn" : "good" },
    ],
  });

  const baselineSession = state.exposureSessions
    .filter((item) => item.source_project_id === project.project_id)
    .sort((left, right) => String(right.updated_at || "").localeCompare(String(left.updated_at || "")))[0];
  const deliveryGate = workspace.delivery_gate || {};
  const beforeValue = baselineSession ? Number(baselineSession.planned_exposure_rate || 0) : null;
  const afterValue = Number(scorecard.overall_visibility || snapshot.rollup?.overall_visibility || 0);
  const baselineItems = [
    {
      title: "生产交付门禁",
      badge: deliveryGate.ready ? "通过" : "未通过",
      badgeTone: deliveryGate.ready ? "good" : "bad",
      tone: deliveryGate.ready ? "good" : "bad",
      body: deliveryGate.summary || "等待门禁评估。",
      meta: (deliveryGate.blockers || []).length ? `阻断项：${deliveryGate.blockers.map((item) => item.label).join("、")}` : "基线、巡检、无痕、检测和错误队列均满足要求。",
    },
    {
      title: "基线状态",
      badge: baselineSession ? "已建立" : "未建立",
      badgeTone: baselineSession ? "good" : "bad",
      tone: baselineSession ? "good" : "bad",
      body: baselineSession ? `投放前 ${percent(beforeValue)}，当前 ${percent(afterValue)}。` : "当前没有独立基线记录，只能以曝光批次是否存在作为基线已建的前端判断。",
      meta: baselineSession ? `最近批次：${baselineSession.status || "已记录"} · ${baselineSession.updated_at || "-"}` : "报告里不能把当前检测冒充成与投放前的真实对比。",
    },
    {
      title: "投放前 / 当前",
      badge: beforeValue === null ? "待确认" : `${Math.round((afterValue - beforeValue) * 100)}%`,
      badgeTone: beforeValue === null ? "warn" : afterValue >= beforeValue ? "good" : "bad",
      tone: beforeValue === null ? "warn" : afterValue >= beforeValue ? "good" : "bad",
      body: beforeValue === null ? "基线未建前，只能展示当前检测结果，不能生成可信的提升曲线。" : `当前整体曝光 ${percent(afterValue)}，相对基线 ${percent(beforeValue)}。`,
      meta: `达标词 ${scorecard.brand_hit_keywords || 0} / ${scorecard.total_keywords || 0} · 最近检测 ${snapshot.rollup?.latest_detection_batch || "-"}`,
    },
  ];
  renderInsightCards("#deliveryBaselinePanel", baselineItems);

  const detectionEnvironment = state.systemStatus?.detection_environment || {};
  const stealthEnvironment = state.systemStatus?.stealth_environment || {};
  const linkHealth = state.systemStatus?.link_health || {};
  const gateChecks = deliveryGate.checks || [];
  const gateCheck = (key) => gateChecks.find((item) => item.key === key) || {};
  const trustItems = [
    {
      title: "无痕环境可信度",
      badge: gateCheck("stealth_environment").ok ? "已验证" : stealthEnvironment.require_verified === false ? "允许放行" : "未验证",
      badgeTone: gateCheck("stealth_environment").ok ? "good" : stealthEnvironment.require_verified === false ? "warn" : "bad",
      tone: gateCheck("stealth_environment").ok ? "good" : stealthEnvironment.require_verified === false ? "warn" : "bad",
      body: gateCheck("stealth_environment").message || stealthEnvironment.message || "无痕采集环境尚未完成可审计验证。",
      meta: "真实采集前必须验证代理、会话清理、账号隔离或指纹隔离。",
    },
    {
      title: "检测入口前置",
      badge: detectionEnvironment.ok ? "已通过" : detectionEnvironment.enabled_count ? "待补测" : "未启用",
      badgeTone: detectionEnvironment.ok ? "good" : detectionEnvironment.enabled_count ? "warn" : "bad",
      tone: detectionEnvironment.ok ? "good" : detectionEnvironment.enabled_count ? "warn" : "bad",
      body: detectionEnvironment.message || "检测入口尚未完成可审计验证。",
      meta: "检测入口和无痕环境都通过后，才允许自动运行 GEO 检测。",
    },
    {
      title: "存活率巡检",
      badge: deliveryGate.metrics ? `${deliveryGate.metrics.link_healthy || 0} / ${deliveryGate.metrics.link_total || 0}` : linkHealth.total !== undefined ? `${linkHealth.healthy || 0} / ${linkHealth.total || 0}` : `${linkChecks.length} 条`,
      badgeTone: gateCheck("link_health").ok ? "good" : (linkHealth.broken || brokenLinks) ? "bad" : (linkHealth.total || linkChecks.length) ? "warn" : "warn",
      tone: gateCheck("link_health").ok ? "good" : (linkHealth.broken || brokenLinks) ? "bad" : (linkHealth.total || linkChecks.length) ? "warn" : "warn",
      body: gateCheck("link_health").message || linkHealth.message || (linkChecks.length ? `已检查 ${healthyLinks} 条存活，${brokenLinks} 条异常或待补发。` : "当前没有独立巡检任务，只能根据发布回执和链接检查推导状态。"),
      meta: (linkHealth.broken || brokenLinks) ? "发现异常时应直接进入待补发或媒介失效处理。" : "没有断链告警时，仍需后续 T+ 巡检。",
    },
    {
      title: "生产错误队列",
      badge: gateCheck("open_errors").ok ? "无未处理" : `${deliveryGate.metrics?.open_errors || 0} 条`,
      badgeTone: gateCheck("open_errors").ok ? "good" : "bad",
      tone: gateCheck("open_errors").ok ? "good" : "bad",
      body: gateCheck("open_errors").message || "生产错误队列状态待确认。",
      meta: "未处理错误必须先关闭、忽略或重试成功，才能进入正式交付。",
    },
  ];
  renderInsightCards("#deliveryTrustPanel", trustItems);
}

function renderExposure() {
  renderExposureSessions();
  renderExposureWorkspace();
}

function renderExposureSessions() {
  const activeSessions = state.exposureSessions.filter((item) => isPositiveStatus(item.status)).length;
  const pendingSessions = countByText(state.exposureSessions, (item) => item.status, /待|采集中|进行中|pending|running|queued/);
  const avgExposure = state.exposureSessions.length
    ? state.exposureSessions.reduce((sum, item) => sum + Number(item.exposure_rate || 0), 0) / state.exposureSessions.length
    : 0;
  const rows = state.exposureSessions.map((item) => {
    const active = item.session_id === state.selectedExposureSessionId ? " class=\"clickable active-row\"" : " class=\"clickable\"";
    return `
      <tr${active} data-exposure-session-id="${escapeHtml(item.session_id)}">
        <td>${escapeHtml(item.company_name)}</td>
        <td>${escapeHtml(item.product_name)}</td>
        <td>${percent(item.exposure_rate)}</td>
        <td>${escapeHtml(item.captured_slot_count || 0)} / ${escapeHtml(item.planned_slot_count || 0)}</td>
        <td>${badge(item.status)}</td>
      </tr>
    `;
  });
  $("#exposureSessionTable").innerHTML = table(["公司", "产品", "曝光", "采集", "状态"], rows, {
    title: "曝光检测批次",
    caption: "基线和投放后检测都在这里选择与复查。",
    status: pendingSessions ? `${pendingSessions} 个批次待采集` : "批次稳定",
    tone: pendingSessions ? "warn" : "good",
    summaryItems: [
      { label: "批次", value: state.exposureSessions.length, detail: "公司 / 产品维度" },
      { label: "完成", value: activeSessions, progress: state.exposureSessions.length ? activeSessions / state.exposureSessions.length : 0, tone: progressTone(state.exposureSessions.length ? activeSessions / state.exposureSessions.length : 0) },
      { label: "平均曝光", value: percent(avgExposure), progress: avgExposure, tone: progressTone(avgExposure) },
      { label: "待采集", value: pendingSessions, tone: pendingSessions ? "warn" : "good" },
    ],
  });
  $("#exposureSessionTable").querySelectorAll("[data-exposure-session-id]").forEach((row) => {
    row.addEventListener("click", () => loadExposureSession(row.dataset.exposureSessionId).catch(handleError));
  });
}

function renderExposureWorkspace() {
  const session = state.exposureSession;
  if (!session) {
    $("#exposureSessionTitle").textContent = "未选择检测批次";
    $("#exposureSessionMeta").textContent = "先生成或选择一个检测批次。";
    $("#exposureMetrics").innerHTML = "";
    $("#exposureQuestionCountLabel").textContent = "0 个问题";
    $("#exposureCaptureCountLabel").textContent = "0 条记录";
    $("#exposureQuestionTable").innerHTML = table(["问题"], [], {
      title: "问题采集队列",
      caption: "选择检测批次后显示待采集问题。",
      status: "等待批次",
      tone: "warn",
    });
    $("#exposureCaptureTable").innerHTML = table(["结果"], [], {
      title: "证据采集结果",
      caption: "运行采集后显示命中、排名、置信和来源。",
      status: "等待采集",
      tone: "warn",
    });
    setOptions($("#exposureCapturePlatform"), [], "", "先选择检测批次");
    setOptions($("#exposureCaptureQuestion"), [], "", "先选择检测批次");
    return;
  }

  const summary = session.summary || {};
  const questions = session.questions || [];
  const captures = session.captures || [];
  const currentQuestion = $("#exposureCaptureQuestion").value;
  const selectedQuestionId = questions.some((item) => item.question_id === currentQuestion)
    ? currentQuestion
    : questions[0]?.question_id || "";

  $("#exposureSessionTitle").textContent = `${session.company_name} / ${session.product_name}`;
  $("#exposureSessionMeta").textContent = `${session.brand_name} · ${(session.target_platforms || []).map(platformDisplayName).join("、") || "未指定平台"} · ${session.created_at}`;
  $("#exposureQuestionCountLabel").textContent = `${questions.length} 个问题`;
  $("#exposureCaptureCountLabel").textContent = `${captures.length} 条记录`;
  const metrics = [
    ["已采集曝光率", percent(summary.exposure_rate)],
    ["计划曝光率", percent(summary.planned_exposure_rate)],
    ["命中", `${summary.hit_slot_count || 0} / ${summary.captured_slot_count || 0}`],
    ["失败项", captures.filter((item) => item.error_message).length],
    ["计划格", summary.planned_slot_count || 0],
    ["最佳排名", summary.top_rank || "-"],
  ];
  $("#exposureMetrics").innerHTML = metrics
    .map(([label, value]) => `<div class="metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
    .join("");

  const questionRows = questions.map((item) => `
    <tr class="clickable${item.question_id === selectedQuestionId ? " active-row" : ""}" data-exposure-question-id="${escapeHtml(item.question_id)}">
      <td>${escapeHtml(item.priority)}</td>
      <td>${escapeHtml(item.keyword)}</td>
      <td>${escapeHtml(item.question_text)}</td>
      <td>${badge(item.status)}</td>
      <td>${escapeHtml(item.hit_count || 0)} / ${escapeHtml(item.captured_count || 0)}</td>
    </tr>
  `);
  const finishedQuestions = questions.filter((item) => Number(item.captured_count || 0) > 0 || isPositiveStatus(item.status)).length;
  const hitQuestions = questions.filter((item) => Number(item.hit_count || 0) > 0).length;
  const pendingQuestions = questions.length - finishedQuestions;
  $("#exposureQuestionTable").innerHTML = table(["序号", "关键词", "问题", "状态", "命中/采集"], questionRows, {
    title: "问题采集队列",
    caption: "逐题查看基线、无痕采集和品牌命中。",
    status: pendingQuestions > 0 ? `${pendingQuestions} 个问题未采集` : "问题已采集",
    tone: pendingQuestions > 0 ? "warn" : "good",
    summaryItems: [
      { label: "问题", value: questions.length, detail: "由关键词生成" },
      { label: "已采集", value: finishedQuestions, progress: questions.length ? finishedQuestions / questions.length : 0, tone: progressTone(questions.length ? finishedQuestions / questions.length : 0) },
      { label: "命中", value: hitQuestions, progress: questions.length ? hitQuestions / questions.length : 0, tone: progressTone(questions.length ? hitQuestions / questions.length : 0) },
      { label: "待采集", value: Math.max(0, pendingQuestions), tone: pendingQuestions > 0 ? "warn" : "good" },
    ],
  });
  $("#exposureQuestionTable").querySelectorAll("[data-exposure-question-id]").forEach((row) => {
    row.addEventListener("click", () => {
      $("#exposureCaptureQuestion").value = row.dataset.exposureQuestionId;
      updateExposureQuestionSelection(row.dataset.exposureQuestionId);
    });
  });

  const platformSelect = $("#exposureCapturePlatform");
  const platformValues = session.target_platforms || [];
  setOptions(platformSelect, platformValues, platformSelect.value, "选择平台");
  const questionSelect = $("#exposureCaptureQuestion");
  questionSelect.innerHTML = [
    '<option value="">选择问题</option>',
    ...questions.map(
      (item) => `<option value="${escapeHtml(item.question_id)}">${escapeHtml(item.priority)}. ${escapeHtml(item.question_text)}</option>`,
    ),
  ].join("");
  questionSelect.value = selectedQuestionId;
  updateExposureQuestionSelection(selectedQuestionId);

  const captureRows = captures.map((item) => {
    const hasError = Boolean(item.error_message);
    const confidence = Number(item.analysis_confidence || item.analysis?.confidence || 0);
    const resultText = hasError ? "失败" : item.is_brand_mentioned ? "命中" : "未命中";
    return `
      <tr>
        <td>${escapeHtml(item.captured_at)}</td>
        <td>${escapeHtml(platformDisplayName(item.platform))}</td>
        <td>
          <strong>${escapeHtml(shortText(item.question_text, 86))}</strong>
          <small>${escapeHtml(shortText(hasError ? item.error_message : item.evidence_text, 120) || "-")}</small>
        </td>
        <td>${badge(resultText)}</td>
        <td>${escapeHtml(item.ranking_position || "-")}</td>
        <td>${confidence ? percent(confidence) : "-"}</td>
        <td>
          <div class="source-stack">
            ${sourceLink(item.share_url || item.source_url, item.share_url ? "分享" : "来源")}
            ${sourceLink(item.screenshot_path, "截图")}
          </div>
        </td>
      </tr>
    `;
  });
  const hitCaptures = captures.filter((item) => item.is_brand_mentioned).length;
  const failedCaptures = captures.filter((item) => item.error_message).length;
  const avgConfidence = captures.length
    ? captures.reduce((sum, item) => sum + Number(item.analysis_confidence || item.analysis?.confidence || 0), 0) / captures.length
    : 0;
  $("#exposureCaptureTable").innerHTML = table(["时间", "平台", "问题与证据", "结果", "排名", "置信", "来源"], captureRows, {
    title: "证据采集结果",
    caption: "用于投放前 / 当前报告、复投判断和异常回流。",
    status: failedCaptures ? `${failedCaptures} 条采集失败` : hitCaptures ? `${hitCaptures} 条命中` : "等待命中",
    tone: failedCaptures ? "bad" : hitCaptures ? "good" : "warn",
    summaryItems: [
      { label: "采集", value: captures.length, detail: "平台返回记录" },
      { label: "命中", value: hitCaptures, progress: captures.length ? hitCaptures / captures.length : 0, tone: progressTone(captures.length ? hitCaptures / captures.length : 0) },
      { label: "平均置信", value: avgConfidence ? percent(avgConfidence) : "-", progress: avgConfidence, tone: progressTone(avgConfidence) },
      { label: "失败", value: failedCaptures, tone: failedCaptures ? "bad" : "good" },
    ],
  });
}

function updateExposureQuestionSelection(questionId) {
  $("#exposureQuestionTable").querySelectorAll("[data-exposure-question-id]").forEach((row) => {
    row.classList.toggle("active-row", row.dataset.exposureQuestionId === questionId);
  });
}

function fillExposureFromProject() {
  const project = selectedProject();
  const snapshot = state.snapshot || {};
  $("#exposureCompanyName").value = firstNonEmpty(project.company_entity, project.customer_name, project.brand_name);
  $("#exposureBrandName").value = firstNonEmpty(project.brand_name, project.company_entity);
  $("#exposureProductName").value = firstNonEmpty(project.product_or_service);
  $("#exposureKeywords").value = (snapshot.keywords || []).map((item) => item.keyword).filter(Boolean).join("\n");
  $("#exposurePlatforms").value = listFromJsonish(project.target_platforms_json || "").join("\n")
    || listFromJsonish((snapshot.keywords || [])[0]?.target_platforms_json || "").join("\n")
    || "豆包";
  $("#exposureAliases").value = [project.brand_name, project.company_entity, project.customer_name].filter(Boolean).join("\n");
}

async function createExposureSession() {
  const payload = {
    db_path: state.dbPath,
    source_project_id: state.selectedProjectId || "",
    company_name: $("#exposureCompanyName").value.trim(),
    brand_name: $("#exposureBrandName").value.trim(),
    product_name: $("#exposureProductName").value.trim(),
    core_keywords: multilineList($("#exposureKeywords").value),
    target_platforms: multilineList($("#exposurePlatforms").value) || ["豆包"],
    brand_aliases: multilineList($("#exposureAliases").value),
    question_count: Number($("#exposureQuestionCount").value || 20),
  };
  const result = await postJson("/api/exposure-sessions", payload);
  state.selectedExposureSessionId = result.session.session_id;
  await loadExposureSessions();
  await loadCompanyIndex();
  activateView("delivery");
  showToast("检测问题已生成");
  return result;
}

async function recordExposureCapture() {
  const session = state.exposureSession;
  if (!session) throw new Error("请先选择检测批次。");
  const payload = {
    db_path: state.dbPath,
    session_id: session.session_id,
    question_id: $("#exposureCaptureQuestion").value,
    platform: $("#exposureCapturePlatform").value,
    share_url: $("#exposureShareUrl").value.trim(),
    html_path: $("#exposureHtmlPath").value.trim(),
    answer_text: $("#exposureAnswerText").value,
    fetch_url: $("#exposureFetchUrl").checked,
  };
  const result = await postJson("/api/exposure-captures", payload);
  state.exposureSession = result.session;
  await loadExposureSessions();
  await loadCompanyIndex();
  $("#exposureAnswerText").value = "";
  $("#exposureShareUrl").value = "";
  $("#exposureHtmlPath").value = "";
  showToast(result.analysis?.is_brand_mentioned ? "已命中并保存" : "已保存，未命中");
  return result;
}

async function runExposureAutomation() {
  const session = state.exposureSession;
  if (!session) throw new Error("请先选择检测批次。");
  const limit = Number($("#exposureAutoLimit").value || 1);
  const result = await postJson("/api/exposure-run-automation", {
    db_path: state.dbPath,
    session_id: session.session_id,
    limit: limit > 0 ? limit : 1,
    allow_manual_login: $("#exposureAllowManualLogin").checked,
  });
  state.exposureSession = result.session;
  await loadExposureSessions();
  await loadCompanyIndex();
  addActionLog(
    "自动采集",
    `处理 ${result.processed_count || 0} 条，失败 ${result.failed_count || 0} 条，剩余 ${result.remaining_count || 0} 条。`,
    result.failed_count ? "warn" : "good",
  );
  showToast(result.failed_count ? "自动采集完成，有失败项" : "自动采集完成");
  return result;
}

async function prepareExposurePlatformSession() {
  const session = state.exposureSession;
  if (!session) throw new Error("请先选择检测批次。");
  const platform = $("#exposureCapturePlatform").value || (session.target_platforms || [])[0];
  if (!platform) throw new Error("当前批次没有可用的平台。");
  showToast(`正在打开${platform}登录会话，请在浏览器窗口中扫码。`);
  const result = await postJson("/api/exposure-prepare-session", {
    db_path: state.dbPath,
    platform,
    manual_login_timeout_ms: 180000,
  });
  addActionLog("扫码登录", `${platform} 会话${result.ok ? "已验证" : "未验证"}。`, result.ok ? "good" : "warn");
  showToast(result.ok ? `${platform} 登录态已验证` : `${platform} 会话验证失败`);
  return result;
}

async function generateExposureRules() {
  const session = state.exposureSession;
  if (!session) throw new Error("请先选择检测批次。");
  const result = await postJson("/api/exposure-rules", {
    db_path: state.dbPath,
    session_id: session.session_id,
    fetch_limit: 60,
  });
  const fetched = result.report?.overall?.fetched_count || 0;
  addActionLog("来源规则", `已分析 ${fetched} 条引用来源，规则文件：${result.rules_path || "-"}`, "good");
  showToast(`来源规则已生成：${fetched} 条来源`);
  return result;
}

async function exportExposureSession() {
  const session = state.exposureSession;
  if (!session) throw new Error("请先选择检测批次。");
  const result = await postJson("/api/exposure-export", {
    db_path: state.dbPath,
    session_id: session.session_id,
  });
  await loadExposureSession(session.session_id);
  await loadCompanyIndex();
  showToast("Excel 已导出");
  addActionLog("曝光检测导出", result.excel_path || "-", "good");
  return result;
}

function renderGuide() {
  if (!state.guide) return;
  const commands = state.guide.recommended_flow || [];
  const paths = state.guide.important_paths || {};
  $("#guideGrid").innerHTML = [
    ...commands.map((item) => `
      <section class="guide-step">
        <h2>${escapeHtml(item.name)}</h2>
        <pre>${escapeHtml(item.command)}</pre>
      </section>
    `),
    `
      <section class="guide-step">
        <h2>关键文件</h2>
        <pre>${escapeHtml(JSON.stringify(paths, null, 2))}</pre>
      </section>
    `,
  ].join("");
}

function renderActionLog() {
  const box = $("#actionLog");
  if (!box) return;
  if (!state.actionLogs.length) {
    box.innerHTML = "<p class=\"muted-text\">还没有执行记录。先从左侧步骤选择操作。</p>";
    return;
  }
  box.innerHTML = state.actionLogs
    .map((item) => `
      <div class="log-item ${escapeHtml(item.tone)}">
        <span>${escapeHtml(item.time)}</span>
        <strong>${escapeHtml(item.title)}</strong>
        <p>${escapeHtml(item.detail)}</p>
      </div>
    `)
    .join("");
}

function renderRunResult(payload) {
  const storage = payload.storage || {};
  const summary = payload.summary || {};
  const runtime = payload.runtime || {};
  const projectId = storage.project_id || summary.project_id || "";
  $("#runResult").innerHTML = `
    <div><strong>生成完成</strong></div>
    <div>项目 ID：${escapeHtml(projectId || "-")}</div>
    <div>输出目录：${escapeHtml(payload.output_dir || "-")}</div>
    <div>文章数：${escapeHtml(summary.article_count ?? summary.article_task_count ?? "-")}</div>
    <div>线上模型：${escapeHtml(runtime.writer_provider_name || runtime.writer_model || runtime.draft_mode || "-")}</div>
    <div class="muted-text">下一步：在“生成发布”里检查正文、记录质检并处理发文队列。</div>
    <div class="toolbar compact">
      <button type="button" data-jump-view="content">看文章</button>
      <button type="button" class="ghost" data-jump-view="content">看发文队列</button>
    </div>
  `;
  $("#runResult").querySelectorAll("[data-jump-view]").forEach((button) => {
    button.addEventListener("click", () => activateView(button.dataset.jumpView));
  });
}

async function runDraftCampaign() {
  let intakePayload;
  try {
    intakePayload = parseIntakeJson();
  } catch (error) {
    throw new Error("客户资料结构化格式不正确，请先修正。");
  }

  const validation = validateIntake(intakePayload);
  renderIntakePreview();
  if (validation.errors.length) {
    throw new Error(`客户资料不能运行：${validation.errors.join("；")}`);
  }

  const payload = {
    input_mode: "inline",
    intake_payload: intakePayload,
    output_dir: $("#runOutputDir").value.trim() || defaultOutputDir(),
    db_path: state.dbPath,
    max_article_tasks: Number($("#maxArticleTasks").value || 4),
    channels_per_keyword: Number($("#channelsPerKeyword").value || 2),
    template_only: $("#skipOllama").checked,
    generation_provider_id: $("#contentPlanModel")?.value || "",
    disable_keyword_expansion: $("#disableKeywordExpansion").checked,
    fail_on_ollama_error: false,
    max_rewrite_rounds: 1,
  };

  $("#runDraftBtn").disabled = true;
  const flowButton = $("#contentFlowPrimaryBtn");
  const commandButton = $("#contentCommandPrimaryBtn");
  if (flowButton) {
    flowButton.disabled = true;
    flowButton.textContent = "生成中...";
  }
  if (commandButton) {
    commandButton.disabled = true;
    commandButton.textContent = "生成中...";
  }
  $("#runDraftBtn").textContent = "生成中...";
  $("#runResult").innerHTML = "<div>正在生成项目、文章和发文队列，请等待。</div>";
  try {
    const result = await fetchJson("/run-local-campaign", {
      method: "POST",
      headers: { "Content-Type": "application/json; charset=utf-8" },
      body: JSON.stringify(payload),
    });
    renderRunResult(result);
    await loadDbCandidates();
    state.dbPath = payload.db_path || state.dbPath;
    $("#dbPath").value = state.dbPath;
    await loadProjects();
    const projectId = result.storage?.project_id;
    const summary = result.summary || {};
    if (projectId) {
      await loadSnapshot(projectId);
    }
    await loadCompanyIndex();
    addActionLog("生成到发文前", `已生成 ${summary.article_count ?? summary.article_task_count ?? "-"} 篇文章，项目 ${projectId || "-"}`, "good");
    showToast("已生成到发文前");
  } finally {
    $("#runDraftBtn").disabled = false;
    $("#runDraftBtn").textContent = "生成到发文前";
    if (flowButton) {
      flowButton.disabled = false;
      flowButton.textContent = "生成到发文前";
    }
    if (commandButton) {
      commandButton.disabled = false;
      renderContentCommandPanel();
    }
  }
}

async function refreshCurrentProject() {
  if (state.selectedProjectId) {
    await loadSnapshot(state.selectedProjectId);
  } else {
    await loadProjects();
  }
}

async function runProjectAction(button, actionName, handler) {
  button.disabled = true;
  const originalText = button.textContent;
  button.textContent = "执行中...";
  try {
    const result = await handler();
    await loadProjects();
    if (state.selectedProjectId) await loadSnapshot(state.selectedProjectId);
    return result;
  } catch (error) {
    addActionLog(actionName, error.message || "执行失败", "bad");
    throw error;
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}

async function runButtonAction(button, actionName, handler) {
  button.disabled = true;
  const originalText = button.textContent;
  button.textContent = "执行中...";
  try {
    return await handler();
  } catch (error) {
    addActionLog(actionName, error.message || "执行失败", "bad");
    throw error;
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}

async function publishPendingTasks() {
  requireProject();
  await loadSystemStatus();
  const preflight = publishPreflightState();
  if (!preflight.ok) {
    throw new Error(`发布前联检未通过：${preflight.issues[0] || "请先处理发布通路。"}`);
  }
  const limit = Number($("#publishLimit").value || 0);
  const payload = selectedProjectPayload({ limit: limit > 0 ? limit : "" });
  const result = await postJson("/publish-pending-tasks", payload);
  state.latestBranchDecision = null;
  addActionLog(
    "发布队列",
    `处理 ${result.processed_count || 0} 条任务，阻断 ${result.blocked_count || 0} 条。`,
    result.blocked_count ? "warn" : result.processed_count ? "good" : "warn",
  );
  showToast(result.blocked_count ? "发布队列存在后端阻断" : "发布队列已执行");
  await loadSystemStatus();
  return result;
}

async function runLinkHealthCheckNow() {
  requireProject();
  const result = await postJson("/api/run-link-health-check", selectedProjectPayload({
    timeout_seconds: 5,
    limit: 80,
  }));
  state.latestBranchDecision = null;
  addActionLog(
    "存活率巡检",
    `巡检 ${result.checked_count || 0} 条，存活 ${result.healthy_count || 0}，异常 ${result.broken_count || 0}。`,
    result.broken_count ? "warn" : result.checked_count ? "good" : "warn",
  );
  showToast(result.broken_count ? "巡检完成，有异常链接" : "存活率巡检完成");
  const dueSchedules = (masterProjectRows().find((row) => row.projectId === state.selectedProjectId)?.dueScheduleItems || []).filter((item) => /周检|链接存活|存活率/.test(String(item.item_type || "")));
  if (dueSchedules.length) {
    await Promise.all(dueSchedules.map((item) => completeScheduleItem(item, "已完成存活率巡检。")));
  }
  await Promise.all([
    refreshCurrentProject(),
    loadWorkspaces(),
    loadSystemStatus(),
    loadCompanyIndex(),
  ]);
  activateView("delivery");
  window.setTimeout(() => focusWorkArea("#linkInspectionRelay"), 80);
  return result;
}

async function runDetectionNow() {
  requireProject();
  await loadSystemStatus();
  const preflight = detectionPreflightState();
  if (!preflight.runnable) {
    const reason = preflight.issues[0] || preflight.warnings[0] || "检测前置条件未满足。";
    throw new Error(`检测前联检未通过：${reason}`);
  }
  const limit = Number($("#detectionLimit").value || 0);
  const payload = selectedProjectPayload({
    checkpoint: $("#detectionCheckpoint").value,
    force: $("#forceDetection").checked,
    limit: limit > 0 ? limit : "",
  });
  const result = await postJson("/run-detection-cycle", payload);
  state.latestBranchDecision = null;
  addActionLog(
    "运行检测",
    `检测 ${result.detected_count || 0} 条，生成补发任务 ${result.generated_republish_tasks?.length || 0} 条。`,
    result.detected_count ? "good" : "warn",
  );
  showToast("检测已执行");
  const dueSchedules = (masterProjectRows().find((row) => row.projectId === state.selectedProjectId)?.dueScheduleItems || []).filter((item) => /下次检测|检测/.test(String(item.item_type || "")));
  if (dueSchedules.length) {
    await Promise.all(dueSchedules.map((item) => completeScheduleItem(item, "已完成检测计划。")));
  }
  await advanceAfterDetection(result);
  return result;
}

async function buildBranchDecisionNow() {
  requireProject();
  const payload = selectedProjectPayload({ max_retry_rounds: Number($("#maxRetryRounds").value || 2) });
  const result = await postJson("/build-branch-decision", payload);
  state.latestBranchDecision = result;
  addActionLog("分支判断", `${result.branch_label || "-"}：${result.reason || "-"}`, toneForText(result.branch_label));
  showToast("分支判断已生成");
  await Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings(), loadSystemStatus()]);
  return result;
}

async function prepareRegenerationNow() {
  requireProject();
  const payload = selectedProjectPayload({
    max_retry_rounds: Number($("#maxRetryRounds").value || 2),
    channels_per_keyword: Number($("#channelsPerKeyword")?.value || 2),
  });
  const regen = await postJson("/prepare-regeneration-bootstrap", payload);
  const campaign = await postJson("/run-local-campaign", {
    db_path: state.dbPath,
    output_dir: payload.output_dir,
    bootstrap_path: regen.bootstrap_path,
    max_article_tasks: regen.summary?.article_task_count || 10,
    channels_per_keyword: Number($("#channelsPerKeyword")?.value || 2),
    template_only: false,
    draft_mode: "online",
    generation_provider_id: $("#contentPlanModel")?.value || "",
    disable_keyword_expansion: true,
    fail_on_ollama_error: false,
    max_rewrite_rounds: 1,
  });
  state.latestBranchDecision = null;
  addActionLog(
    "生成补发任务",
    `第 ${regen.retry_round || "-"} 轮补发，生成 ${regen.summary?.article_task_count || 0} 篇文章。`,
    "good",
  );
  showToast("补发任务已生成");
  const dueSchedules = (masterProjectRows().find((row) => row.projectId === state.selectedProjectId)?.dueScheduleItems || []).filter((item) => /低曝光处理|复盘|复投|补发/.test(String(item.item_type || "")));
  if (dueSchedules.length) {
    await Promise.all(dueSchedules.map((item) => completeScheduleItem(item, "已生成补发任务。")));
  }
  await Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings(), loadSystemStatus()]);
  return { regen, campaign };
}

async function syncFeishuNow() {
  requireProject();
  const payload = selectedProjectPayload({
    dry_run: $("#syncDryRun").checked,
    sync_scope: $("#syncScope").value,
  });
  const result = await postJson("/sync-project-snapshot-to-feishu", payload);
  addActionLog(
    "飞书同步",
    `${payload.dry_run ? "预演" : "正式同步"}完成，范围 ${payload.sync_scope}。`,
    "good",
  );
  showToast("飞书同步已执行");
  return result;
}

async function buildReportNow() {
  requireProject();
  const payload = selectedProjectPayload({ report_mode: $("#reportMode").value });
  const result = await postJson("/build-delivery-report", payload);
  addActionLog("交付报告", `已生成：${result.report_markdown_path || "-"}`, "good");
  showToast("报告已生成");
  const dueSchedules = (masterProjectRows().find((row) => row.projectId === state.selectedProjectId)?.dueScheduleItems || []).filter((item) => /月检|客户反馈|交付报告|报告/.test(String(item.item_type || "")));
  if (dueSchedules.length) {
    await Promise.all(dueSchedules.map((item) => completeScheduleItem(item, "已完成交付报告。")));
  }
  await Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings(), loadSystemStatus()]);
  return result;
}

async function saveCompanyTouchpoint() {
  requireProject();
  const payload = selectedProjectPayload({
    touchpoint_type: $("#touchpointType").value,
    summary: $("#touchpointSummary").value.trim(),
    owner: $("#touchpointOwner").value.trim(),
    contact_at: dbDateTime($("#touchpointContactAt").value),
    next_follow_at: dbDateTime($("#touchpointNextFollowAt").value),
    notes: $("#touchpointNotes").value.trim(),
  });
  const result = await postJson("/api/company-touchpoints", payload);
  $("#touchpointSummary").value = "";
  $("#touchpointNotes").value = "";
  addActionLog("沟通记录", result.touchpoint?.summary || "已保存沟通记录", "good");
  showToast("沟通记录已保存");
  return result;
}

async function saveCompanyScheduleItem() {
  requireProject();
  const payload = selectedProjectPayload({
    item_type: $("#scheduleType").value,
    title: $("#scheduleTitle").value.trim(),
    due_at: dbDateTime($("#scheduleDueAt").value),
    status: $("#scheduleStatus").value,
    owner: $("#scheduleOwner").value.trim(),
    notes: $("#scheduleNotes").value.trim(),
  });
  const result = await postJson("/api/company-schedule-items", payload);
  $("#scheduleTitle").value = "";
  $("#scheduleNotes").value = "";
  addActionLog("计划节点", result.schedule_item?.title || "已保存计划节点", "good");
  showToast("计划节点已保存");
  return result;
}

async function saveArticleQualityCheck() {
  requireProject();
  const articleTaskId = $("#qualityArticleSelect").value;
  if (!articleTaskId) throw new Error("请先选择要质检的文章。");
  const payload = selectedProjectPayload({
    article_task_id: articleTaskId,
    check_status: $("#qualityStatus").value,
    score: Number($("#qualityScore").value || 0),
    issues: lineList($("#qualityIssues").value),
    suggestions: lineList($("#qualitySuggestions").value),
  });
  const result = await postJson("/api/article-quality-checks", payload);
  $("#qualityIssues").value = "";
  $("#qualitySuggestions").value = "";
  addActionLog("文章质检", `${payload.check_status} · ${payload.score} 分`, toneForText(payload.check_status));
  showToast("文章质检已保存");
  return result;
}

async function savePublishReceipt() {
  requireProject();
  const publishTaskId = $("#publishReceiptTask").value;
  if (!publishTaskId) throw new Error("请先选择发文任务。");
  const payload = selectedProjectPayload({
    publish_task_id: publishTaskId,
    publish_url: $("#publishReceiptUrl").value.trim(),
    external_order_id: $("#publishReceiptOrder").value.trim(),
    link_status: $("#publishReceiptStatus").value,
    notes: $("#publishReceiptNotes").value.trim(),
  });
  const result = await postJson("/api/publish-receipts", payload);
  $("#publishReceiptUrl").value = "";
  $("#publishReceiptOrder").value = "";
  $("#publishReceiptNotes").value = "";
  addActionLog("发布回执", payload.link_status, toneForText(payload.link_status));
  showToast("发布回执已保存");
  return result;
}

function openReceiptWorkArea() {
  activateView("content");
  window.setTimeout(() => focusWorkArea("#publishReceiptTask"), 80);
  showToast("请补录发布回执");
}

async function runLinkRelayAction() {
  const button = $("#linkRelayPrimaryBtn");
  const actionKey = button?.dataset.linkRelayAction || linkInspectionState().actionKey;
  if (actionKey === "receipt") {
    openReceiptWorkArea();
    return { ok: true, action: "receipt" };
  }
  if (actionKey === "detect") {
    return runProjectAction(button, "巡检接力", runDetectionNow);
  }
  if (actionKey === "link_check") {
    return runProjectAction(button, "存活率巡检", runLinkHealthCheckNow);
  }
  if (actionKey === "detect_blocked") {
    const preflight = detectionPreflightState();
    if (preflight.issues.some((item) => /无痕|检测入口/.test(item))) {
      activateView("settings");
      window.setTimeout(() => focusWorkArea("#settingsDetectionList"), 80);
    } else {
      activateView("delivery");
      window.setTimeout(() => focusWorkArea("#linkCheckTable"), 80);
    }
    showToast(preflight.issues[0] || preflight.warnings[0] || "请先处理检测前置。");
    return { ok: false, action: "detect_blocked", issues: preflight.issues, warnings: preflight.warnings };
  }
  if (actionKey === "branch") {
    return runProjectAction(button, "巡检接力", buildBranchDecisionNow);
  }
  if (actionKey === "report") {
    activateView("delivery");
    window.setTimeout(() => focusWorkArea("#reportMode"), 80);
    return { ok: true, action: "report" };
  }
  activateView("delivery");
  window.setTimeout(() => focusWorkArea("#linkCheckTable"), 80);
  return { ok: true, action: actionKey };
}

async function runDeliveryResultAction() {
  const button = $("#deliveryResultPrimaryBtn");
  const actionKey = button?.dataset.deliveryResultAction || "blocked";
  if (actionKey === "detect") {
    return runProjectAction(button, "运行检测", runDetectionNow);
  }
  if (actionKey === "branch") {
    return runProjectAction(button, "分支判断", buildBranchDecisionNow);
  }
  if (actionKey === "regen") {
    return runProjectAction(button, "生成补发任务", prepareRegenerationNow);
  }
  if (actionKey === "report") {
    return runProjectAction(button, "交付报告", buildReportNow);
  }
  if (actionKey === "sync") {
    return runProjectAction(button, "飞书同步", syncFeishuNow);
  }
  const preflight = detectionPreflightState();
  if (preflight.issues.some((item) => /无痕|检测入口/.test(item))) {
    activateView("settings");
    window.setTimeout(() => focusWorkArea("#settingsDetectionList"), 80);
  } else {
    activateView("delivery");
    window.setTimeout(() => focusWorkArea("#linkInspectionRelay"), 80);
  }
  showToast(preflight.issues[0] || preflight.warnings[0] || "请先处理检测前置条件");
  return { ok: false, action: actionKey, issues: preflight.issues, warnings: preflight.warnings };
}

function serviceBadge(ok, pending = false) {
  if (pending) return '<span class="pill warn">读取中</span>';
  return ok ? '<span class="pill good">正常</span>' : '<span class="pill bad">未就绪</span>';
}

function settingsData() {
  return state.settings?.settings || {};
}

function settingValue(key) {
  const item = settingsData().system_settings?.[key] || {};
  return item.value || {};
}

function testBadge(status) {
  const value = String(status || "").trim();
  if (value === "ok") return '<span class="mini-badge good">已通过</span>';
  if (value === "failed") return '<span class="mini-badge bad">失败</span>';
  return '<span class="mini-badge warn">未测试</span>';
}

function secretHint(item) {
  if (!item?.api_key_configured) return "未保存密钥";
  return `已保存 ${item.api_key_mask || "****"}`;
}

function renderSettings() {
  if (!document.getElementById("view-settings")) return;
  if (!state.settings) {
    const summaryBox = $("#settingsSummary");
    if (summaryBox) summaryBox.innerHTML = '<div class="metric"><span>配置</span><strong>读取中</strong></div>';
    return;
  }
  renderSettingsSummary();
  renderSettingsReadinessPanel();
  renderSettingsAiList();
  renderSettingsTemplateList();
  renderSettingsMediaList();
  renderSettingsDetectionList();
  renderSettingsSystem();
  renderSettingsAuditLog();
  renderSettingsRunnerJobs();
}

function renderSettingsReadinessPanel() {
  const box = $("#settingsReadinessPanel");
  if (!box) return;
  const summary = state.settings?.summary || {};
  const publishing = settingValue("publishing");
  const stealth = settingValue("stealth_collection");
  const database = settingValue("database");
  const feishu = settingValue("feishu");
  const detectionRows = settingsData().detection_platforms || [];
  const stealthReady = Boolean(
    stealth.require_verified === false
      || (
        stealth.session_cleanup_enabled
        && stealth.proxy_rotation_enabled
        && stealth.fingerprint_isolation_enabled
        && stealth.first_question_mode
        && (stealth.verification_note || stealth.verified_at)
      ),
  );
  const publishGate = publishing.require_confirm_publish !== false;
  const overallReady = Boolean(
    (summary.ai_enabled || 0) > 0
      && (summary.template_enabled || 0) > 0
      && (summary.media_enabled || 0) > 0
      && (summary.detection_enabled || 0) > 0
      && stealthReady
      && publishGate
      && (database.active_db_path || state.dbPath)
  );
  const cards = [
    ["无痕采集", stealthReady ? "可用" : "未验证", stealthReady ? "能作为检测前置" : "先补会话清理 / 代理 / 指纹隔离", stealthReady ? "good" : "bad"],
    ["检测平台", (summary.detection_enabled || 0) > 0 ? `${summary.detection_enabled} 个启用` : "未启用", (summary.detection_enabled || 0) > 0 ? "可运行 T+ 检测" : "先启用检测平台", (summary.detection_enabled || 0) > 0 ? "good" : "warn"],
    ["真实发文", publishGate ? "需要确认" : "未强制确认", publishGate ? "保留人工门禁" : "风险升高", publishGate ? "good" : "bad"],
    ["数据库", database.active_db_path || state.dbPath || "-", "当前工作区存储位置", "good"],
    ["飞书同步", feishu.app_id ? "已配置" : "未配置", feishu.app_id ? "可同步交付结果" : "仅本地留痕", feishu.app_id ? "good" : "warn"],
    ["总体可用性", overallReady ? "可交付" : "待补齐", overallReady ? "能支撑完整闭环" : "仍有配置缺口", overallReady ? "good" : "warn"],
  ];
  box.innerHTML = cards
    .map(([label, value, detail, tone]) => `
      <div class="settings-readiness-card ${escapeHtml(tone)}">
        <span>${escapeHtml(label)}</span>
        <strong>${escapeHtml(String(value))}</strong>
        <p>${escapeHtml(detail)}</p>
      </div>
    `)
    .join("");
  renderDueScheduleRunPanels();
}

function renderSettingsSummary() {
  const summary = state.settings?.summary || {};
  const currentDb = state.settings?.db_path || state.dbPath || "-";
  const items = [
    ["线上模型", fmt(summary.ai_online_enabled ?? summary.ai_enabled, 0)],
    ["启用模板", fmt(summary.template_enabled, 0)],
    ["媒介接口", fmt(summary.media_enabled, 0)],
    ["检测平台", fmt(summary.detection_enabled, 0)],
  ];
  $("#settingsSummary").innerHTML = items
    .map(([label, value]) => `<div class="metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
    .join("");
  const message = $("#settingsLastMessage");
  if (message && !message.dataset.touched) {
    message.textContent = `当前数据库：${currentDb}`;
  }
}

function renderSettingsAiList() {
  const rows = (settingsData().ai_providers || []).filter((item) => String(item.provider_type || "").toLowerCase() !== "ollama");
  const box = $("#settingsAiList");
  box.innerHTML = rows.length
    ? rows
        .map((item) => `
          <article class="settings-row" data-setting-section="ai" data-id="${escapeHtml(item.provider_id)}">
            <div class="settings-row-head">
              <div>
                <strong>${escapeHtml(providerDisplayName(item))}</strong>
                <p>${escapeHtml(item.default_for || "文章生成")} · ${escapeHtml(providerTypeLabel(item.provider_type || "openai-compatible"))} · ${escapeHtml(secretHint(item))}</p>
              </div>
              <div class="settings-row-actions">
                ${testBadge(item.last_test_status)}
                <label class="switch-line">
                  <input type="checkbox" data-field="enabled" ${item.enabled ? "checked" : ""} />
                  <span>启用</span>
                </label>
                <button class="ghost" type="button" data-test-ai="${escapeHtml(item.provider_id)}">测试</button>
              </div>
            </div>
            <div class="settings-field-grid">
              <input type="hidden" data-field="provider_id" value="${escapeHtml(item.provider_id)}" />
              <label class="field"><span>供应商</span><input data-field="provider_name" value="${escapeHtml(item.provider_name)}" /></label>
              <label class="field"><span>类型</span><select data-field="provider_type">
                ${["openai-compatible", "openai", "anthropic", "gemini", "deepseek", "qwen", "moonshot", "zhipu", "template", "ollama"].map((value) => `<option value="${value}" ${item.provider_type === value ? "selected" : ""}>${providerTypeLabel(value)}</option>`).join("")}
              </select></label>
              <label class="field"><span>接口地址</span><input data-field="base_url" value="${escapeHtml(item.base_url)}" spellcheck="false" /></label>
              <label class="field"><span>模型名称</span><input data-field="model_name" value="${escapeHtml(item.model_name)}" spellcheck="false" /></label>
              <label class="field"><span>用途</span><input data-field="default_for" value="${escapeHtml(item.default_for)}" /></label>
              <label class="field"><span>超时时间（毫秒）</span><input data-field="timeout_ms" type="number" min="1000" step="1000" value="${escapeHtml(item.timeout_ms)}" /></label>
              <label class="field"><span>接口密钥</span><input data-field="api_key" placeholder="${escapeHtml(item.api_key_configured ? "留空保留已保存密钥" : "未配置")}" spellcheck="false" /></label>
              <label class="field"><span>备注</span><input data-field="notes" value="${escapeHtml(item.notes)}" /></label>
            </div>
            <p class="settings-test-note">${escapeHtml(item.last_test_message || "尚未测试连接。")}</p>
          </article>
        `)
        .join("")
    : '<div class="settings-empty">暂无模型配置。</div>';
  box.querySelectorAll("[data-test-ai]").forEach((button) => {
    button.addEventListener("click", () => runSettingsAction(button, () => testAiProvider(button.dataset.testAi)).catch(handleError));
  });
}

function renderSettingsTemplateList() {
  const rows = settingsData().article_templates || [];
  const box = $("#settingsTemplateList");
  box.innerHTML = rows.length
    ? rows
        .map((item) => `
          <article class="settings-row compact-row" data-setting-section="template" data-id="${escapeHtml(item.template_id)}">
            <div class="settings-row-head">
              <div>
                <strong>${escapeHtml(item.template_name || item.template_id)}</strong>
                <p>${escapeHtml(item.keyword_type || "核心词")} · ${escapeHtml(item.tone || "通用语气")}</p>
              </div>
              <label class="switch-line">
                <input type="checkbox" data-field="enabled" ${item.enabled ? "checked" : ""} />
                <span>启用</span>
              </label>
            </div>
            <div class="settings-field-grid compact">
              <input type="hidden" data-field="template_id" value="${escapeHtml(item.template_id)}" />
              <label class="field"><span>模板名</span><input data-field="template_name" value="${escapeHtml(item.template_name)}" /></label>
              <label class="field"><span>词型</span><input data-field="keyword_type" value="${escapeHtml(item.keyword_type)}" /></label>
              <label class="field"><span>默认权重</span><input data-field="default_weight" type="number" min="0" max="100" value="${escapeHtml(item.default_weight)}" /></label>
              <label class="field"><span>备注</span><input data-field="notes" value="${escapeHtml(item.notes)}" /></label>
            </div>
          </article>
        `)
        .join("")
    : '<div class="settings-empty">暂无模板配置。</div>';
}

function renderSettingsMediaList() {
  const rows = settingsData().media_platforms || [];
  const box = $("#settingsMediaList");
  box.innerHTML = rows.length
    ? rows
        .map((item) => `
          <article class="settings-row" data-setting-section="media" data-id="${escapeHtml(item.platform_id)}">
            <div class="settings-row-head">
              <div>
                <strong>${escapeHtml(platformDisplayName(item))}</strong>
                <p>${escapeHtml(vendorDisplayName(item.vendor_name || "本地平台"))} · ${escapeHtml(modeLabel(item.publish_mode || "mock"))} · ${escapeHtml(secretHint(item))}</p>
              </div>
              <div class="settings-row-actions">
                ${testBadge(item.last_test_status)}
                <label class="switch-line"><input type="checkbox" data-field="enabled" ${item.enabled ? "checked" : ""} /><span>启用</span></label>
                <button class="ghost" type="button" data-test-media="${escapeHtml(item.platform_id)}">测试</button>
              </div>
            </div>
            <div class="settings-field-grid">
              <input type="hidden" data-field="platform_id" value="${escapeHtml(item.platform_id)}" />
              <label class="field"><span>平台名称</span><input data-field="platform_name" value="${escapeHtml(item.platform_name)}" /></label>
              <label class="field"><span>接口地址</span><input data-field="api_base_url" value="${escapeHtml(item.api_base_url)}" spellcheck="false" /></label>
              <label class="field"><span>发布模式</span><select data-field="publish_mode">
                ${["mock", "manual", "bridge", "api"].map((value) => `<option value="${value}" ${item.publish_mode === value ? "selected" : ""}>${modeLabel(value)}</option>`).join("")}
              </select></label>
              <label class="field"><span>平台方</span><input data-field="vendor_name" value="${escapeHtml(item.vendor_name)}" /></label>
              <label class="field"><span>价格规则</span><input data-field="price_rule" value="${escapeHtml(item.price_rule)}" /></label>
              <label class="field"><span>优先级</span><input data-field="priority" type="number" min="0" max="100" value="${escapeHtml(item.priority)}" /></label>
              <label class="field"><span>接口密钥</span><input data-field="api_key" placeholder="${escapeHtml(item.api_key_configured ? "留空保留已保存密钥" : "未配置")}" spellcheck="false" /></label>
              <label class="switch-line boxed"><input type="checkbox" data-field="requires_confirm" ${item.requires_confirm ? "checked" : ""} /><span>真实发布需确认</span></label>
            </div>
            <p class="settings-test-note">${escapeHtml(item.last_test_message || "尚未测试连接。")}</p>
          </article>
        `)
        .join("")
    : '<div class="settings-empty">暂无媒介平台。</div>';
  box.querySelectorAll("[data-test-media]").forEach((button) => {
    button.addEventListener("click", () => runSettingsAction(button, () => testMediaPlatform(button.dataset.testMedia)).catch(handleError));
  });
}

function renderSettingsDetectionList() {
  const rows = settingsData().detection_platforms || [];
  const box = $("#settingsDetectionList");
  box.innerHTML = rows.length
    ? rows
        .map((item) => `
          <article class="settings-row compact-row" data-setting-section="detection" data-id="${escapeHtml(item.platform_id)}">
            <div class="settings-row-head">
              <div>
                <strong>${escapeHtml(platformDisplayName(item))}</strong>
                <p>${escapeHtml(modeLabel(item.automation_mode || "manual"))} · 默认 ${escapeHtml(item.query_count || 10)} 次查询</p>
              </div>
              <div class="settings-row-actions">
                ${testBadge(item.last_test_status)}
                <label class="switch-line"><input type="checkbox" data-field="enabled" ${item.enabled ? "checked" : ""} /><span>启用</span></label>
                <button class="ghost" type="button" data-test-detection="${escapeHtml(item.platform_id)}">测试</button>
              </div>
            </div>
            <div class="settings-field-grid compact">
              <input type="hidden" data-field="platform_id" value="${escapeHtml(item.platform_id)}" />
              <label class="field"><span>平台名称</span><input data-field="platform_name" value="${escapeHtml(item.platform_name)}" /></label>
              <label class="field"><span>自动化方式</span><select data-field="automation_mode">
                ${["manual", "browser", "api"].map((value) => `<option value="${value}" ${item.automation_mode === value ? "selected" : ""}>${modeLabel(value)}</option>`).join("")}
              </select></label>
              <label class="field"><span>入口地址</span><input data-field="entry_url" value="${escapeHtml(item.entry_url)}" spellcheck="false" /></label>
              <label class="field"><span>查询次数</span><input data-field="query_count" type="number" min="1" max="100" value="${escapeHtml(item.query_count)}" /></label>
              <label class="switch-line boxed"><input type="checkbox" data-field="requires_login" ${item.requires_login ? "checked" : ""} /><span>需要人工登录</span></label>
              <label class="field"><span>备注</span><input data-field="notes" value="${escapeHtml(item.notes)}" /></label>
            </div>
            <p class="settings-test-note">${escapeHtml(item.last_test_message || "尚未测试入口。")}</p>
          </article>
        `)
        .join("")
    : '<div class="settings-empty">暂无检测平台。</div>';
  box.querySelectorAll("[data-test-detection]").forEach((button) => {
    button.addEventListener("click", () => runSettingsAction(button, () => testDetectionPlatform(button.dataset.testDetection)).catch(handleError));
  });
}

function renderSettingsSystem() {
  const thresholds = settingValue("thresholds");
  const feishu = settingValue("feishu");
  const database = settingValue("database");
  const publishing = settingValue("publishing");
  const stealth = settingValue("stealth_collection");
  const detectionRows = settingsData().detection_platforms || [];
  $("#settingExposureThreshold").value = thresholds.exposure_threshold ?? 0.6;
  $("#settingMentionThreshold").value = thresholds.mention_threshold ?? 0.5;
  $("#settingDeliveryPassThreshold").value = thresholds.delivery_pass_threshold ?? 0.5;
  $("#settingDefaultQueryCount").value = thresholds.default_query_count ?? 10;
  $("#settingFeishuAppId").value = feishu.app_id || "";
  $("#settingFeishuFieldMode").value = feishu.field_key_mode || "id";
  $("#settingFeishuAppSecret").placeholder = feishu.app_secret_configured ? `已保存 ${feishu.app_secret_mask || "****"}` : "留空则保留已保存密钥";
  $("#settingFeishuBaseToken").placeholder = feishu.base_token_configured ? `已保存 ${feishu.base_token_mask || "****"}` : "留空则保留已保存 Token";
  $("#settingFeishuDryRun").checked = feishu.dry_run_default !== false;
  $("#settingActiveDbPath").value = database.active_db_path || state.dbPath || "";
  $("#settingBackupDir").value = database.backup_dir || "";
  $("#settingRequirePublishConfirm").checked = publishing.require_confirm_publish !== false;
  $("#settingAllowRealPublishWithoutConfirm").checked = Boolean(publishing.allow_real_publish_without_confirm);
  $("#settingStealthRequireVerified").checked = stealth.require_verified !== false;
  $("#settingStealthSessionCleanup").checked = Boolean(stealth.session_cleanup_enabled);
  $("#settingStealthProxyRotation").checked = Boolean(stealth.proxy_rotation_enabled);
  $("#settingStealthFingerprintIsolation").checked = Boolean(stealth.fingerprint_isolation_enabled);
  $("#settingStealthFirstQuestionMode").checked = Boolean(stealth.first_question_mode);
  $("#settingStealthProxyProfile").value = stealth.proxy_profile || "";
  $("#settingStealthFingerprintProfile").value = stealth.fingerprint_profile || "";
  $("#settingStealthVerificationNote").value = stealth.verification_note || "";

  const stealthReady = Boolean(
    stealth.require_verified === false
      || (
        stealth.session_cleanup_enabled
        && stealth.proxy_rotation_enabled
        && stealth.fingerprint_isolation_enabled
        && stealth.first_question_mode
        && (stealth.verification_note || stealth.verified_at)
      ),
  );

  const systemItems = [
    ["数据库", state.settings?.db_path || state.dbPath || "-", true],
    ["模型", `${state.settings?.summary?.ai_enabled || 0} 个启用`, (state.settings?.summary?.ai_enabled || 0) > 0],
    ["模板", `${state.settings?.summary?.template_enabled || 0} 个启用`, (state.settings?.summary?.template_enabled || 0) > 0],
    ["媒介", `${state.settings?.summary?.media_enabled || 0} 个启用`, (state.settings?.summary?.media_enabled || 0) > 0],
    ["检测", `${state.settings?.summary?.detection_enabled || 0} 个启用`, (state.settings?.summary?.detection_enabled || 0) > 0],
    ["真实发文", publishing.require_confirm_publish !== false ? "需要确认" : "未强制确认", publishing.require_confirm_publish !== false],
    ["计划调度", state.systemStatus?.scheduler?.has_runs ? `${state.systemStatus.scheduler.last_executed_count || 0} 执行 / ${state.systemStatus.scheduler.last_failed_count || 0} 失败` : "未运行", Boolean(state.systemStatus?.scheduler?.ok)],
  ];
  $("#settingsSystemGrid").innerHTML = systemItems
    .map(([title, body, ok]) => `
      <section class="settings-status-card">
        <span>${escapeHtml(title)}</span>
        <strong title="${escapeHtml(body)}">${escapeHtml(shortText(body, 34))}</strong>
        ${serviceBadge(ok)}
      </section>
    `)
    .join("");

  const trustCards = [
    {
      title: "无痕采集设置",
      badge: stealthReady ? "已验证" : "未验证",
      badgeTone: stealthReady ? "good" : "bad",
      tone: stealthReady ? "good" : "bad",
      body: stealthReady
        ? "会话清理、通道切换、指纹隔离和首问模式已有配置，可作为检测前置证据。"
        : "无痕采集仍缺少会话清理、代理/通道、指纹隔离、首问模式或验证记录。",
      meta: stealth.verification_note || "未验证时，自动检测会被阻断，不能把结果当作严格交付证据。",
    },
    {
      title: "真实采集阻断规则",
      badge: stealth.require_verified !== false ? "已阻断" : "已放开",
      badgeTone: stealth.require_verified !== false ? "good" : "bad",
      tone: stealth.require_verified !== false ? "good" : "bad",
      body: `默认检测平台 ${detectionRows.filter(isSettingEnabled).length} 个启用；${stealth.require_verified !== false ? "未验证无痕环境时会阻断自动检测。" : "当前允许未验证环境继续检测。"}`,
      meta: stealth.require_verified !== false ? "这是检测前置门禁，不只是提示文案。" : "放开阻断会降低首问可信度，需要在报告里显式标记。",
    },
    {
      title: "真实发文阻断规则",
      badge: publishing.require_confirm_publish !== false ? "已开启" : "已放开",
      badgeTone: publishing.require_confirm_publish !== false ? "good" : "bad",
      tone: publishing.require_confirm_publish !== false ? "good" : "bad",
      body: publishing.require_confirm_publish !== false ? "当前保留人工确认门禁，真实发文不会被页面自动放行。" : "当前允许跳过确认，这会放大发布误操作风险。",
      meta: publishing.allow_real_publish_without_confirm ? "已允许无确认放行，需谨慎。" : "仍建议继续保持确认门禁。",
    },
    {
      title: "存活率巡检说明",
      badge: "可手动运行",
      badgeTone: "good",
      tone: "good",
      body: "发布回执已可触发 HTTP 存活探测，并把可访问、不可访问、缺少链接写回巡检状态。",
      meta: "下一步仍需补 T+1 / T+3 / 周检 / 月检调度和异常告警队列。",
    },
  ];
  renderInsightCards("#settingsTrustCards", trustCards);
}

function renderSettingsAuditLog() {
  const box = $("#settingsAuditLog");
  const rows = settingsData().audit_logs || [];
  if (!rows.length) {
    box.innerHTML = '<p class="muted-text">还没有设置记录。</p>';
    return;
  }
  box.innerHTML = rows
    .map((item) => `
      <div class="log-item ${toneForText(item.summary)}">
        <span>${escapeHtml(item.created_at || "-")}</span>
        <strong>${escapeHtml(item.action || "设置")}</strong>
        <p>${escapeHtml(item.summary || item.section || "-")}</p>
      </div>
    `)
    .join("");
}

function renderSettingsRunnerJobs() {
  const box = $("#settingsRunnerJobs");
  if (!box) return;
  const rows = state.jobRuns || [];
  if (!rows.length) {
    box.innerHTML = '<p class="muted-text">最近没有 runner 记录。</p>';
    return;
  }
  box.innerHTML = rows
    .slice(0, 3)
    .map((item) => {
      const input = item.input || {};
      const output = item.output || {};
      const tone = Number(output.failed_count || 0) ? "bad" : Number(output.executed_count || 0) ? "good" : "warn";
      return `
        <div class="log-item ${tone}">
          <span>${escapeHtml(item.finished_at || item.started_at || "-")}</span>
          <strong>${escapeHtml(item.job_name || "runner")}</strong>
          <p>第 ${escapeHtml(input.run_index || "-")} 轮 · 到期 ${escapeHtml(output.due_count || 0)} · 执行 ${escapeHtml(output.executed_count || 0)} · 失败 ${escapeHtml(output.failed_count || 0)}</p>
        </div>
      `;
    })
    .join("");
}

function renderTaskErrorQueue() {
  const box = $("#taskErrorQueue");
  if (!box) return;
  const rows = state.taskErrors || [];
  if (!rows.length) {
    box.innerHTML = '<p class="muted-text">当前没有未处理生产错误。</p>';
    return;
  }
  box.innerHTML = rows
    .map((item) => {
      const retryable = item.retryable ? "可重试" : "需人工判断";
      const canRetry = item.retryable && ["publish_task", "detection_task"].includes(item.entity_type || "");
      return `
        <div class="log-item bad">
          <span>${escapeHtml(item.created_at || "-")}</span>
          <strong>${escapeHtml(item.error_code || item.job_name || "任务失败")}</strong>
          <p>${escapeHtml(item.error_message || "-")}</p>
          <p>项目：${escapeHtml(item.project_id || "-")} · 来源：${escapeHtml(item.job_name || "-")} · ${escapeHtml(retryable)}</p>
          <p>${escapeHtml(item.next_action || "检查运行参数、外部配置或日志后处理。")}</p>
          <div class="toolbar compact">
            ${canRetry ? `<button type="button" data-task-error-retry="${escapeHtml(item.error_id)}">重试</button>` : ""}
            ${canRetry ? `<button type="button" data-task-error-retry-run="${escapeHtml(item.error_id)}">重试并运行</button>` : ""}
            <button class="ghost" type="button" data-task-error-resolve="${escapeHtml(item.error_id)}">已处理</button>
            <button class="ghost" type="button" data-task-error-ignore="${escapeHtml(item.error_id)}">忽略</button>
          </div>
        </div>
      `;
    })
    .join("");
  document.querySelectorAll("[data-task-error-retry]").forEach((button) => {
    button.addEventListener("click", () => retryTaskError(button.dataset.taskErrorRetry).catch(handleError));
  });
  document.querySelectorAll("[data-task-error-retry-run]").forEach((button) => {
    button.addEventListener("click", () => retryTaskErrorAndRun(button.dataset.taskErrorRetryRun).catch(handleError));
  });
  document.querySelectorAll("[data-task-error-resolve]").forEach((button) => {
    button.addEventListener("click", () => updateTaskErrorStatus(button.dataset.taskErrorResolve, "resolved").catch(handleError));
  });
  document.querySelectorAll("[data-task-error-ignore]").forEach((button) => {
    button.addEventListener("click", () => updateTaskErrorStatus(button.dataset.taskErrorIgnore, "ignored").catch(handleError));
  });
}

function taskEventLabel(item) {
  const typeMap = {
    publish_task: "发布任务",
    detection_task: "检测任务",
    delivery_record: "交付记录",
  };
  return typeMap[item.entity_type] || item.entity_type || "任务";
}

function taskEventTone(item) {
  const text = `${item.to_status || ""} ${item.reason || ""}`;
  if (/失败|异常|failed|error/i.test(text)) return "bad";
  if (/已发布|已检测|已交付|finished|finalized/i.test(text)) return "good";
  if (/重试|retry|生成中|发布中|检测中|claimed/i.test(text)) return "warn";
  return "";
}

function renderTaskStateTimeline() {
  const box = $("#taskStateTimeline");
  if (!box) return;
  const rows = state.taskStateEvents || [];
  if (!rows.length) {
    box.innerHTML = '<p class="muted-text">暂无任务状态事件。</p>';
    return;
  }
  box.innerHTML = rows
    .map((item) => {
      const fromStatus = item.from_status || "初始";
      const toStatus = item.to_status || "-";
      const metadata = item.metadata || {};
      const detailParts = [
        item.reason ? `原因：${item.reason}` : "",
        item.project_id ? `项目：${item.project_id}` : "",
        metadata.error_id ? `错误：${metadata.error_id}` : "",
      ].filter(Boolean);
      return `
        <div class="log-item ${taskEventTone(item)}">
          <span>${escapeHtml(item.created_at || "-")}</span>
          <strong>${escapeHtml(taskEventLabel(item))} · ${escapeHtml(fromStatus)} -> ${escapeHtml(toStatus)}</strong>
          <p>${escapeHtml(detailParts.join(" · ") || item.entity_id || "-")}</p>
          <p>${escapeHtml(item.entity_id || "-")}</p>
        </div>
      `;
    })
    .join("");
}

async function retryTaskError(errorId) {
  if (!errorId) return;
  await postJson("/api/task-errors/retry", {
    db_path: state.dbPath,
    error_id: errorId,
  });
  showToast("已重新排队");
  await loadSystemStatus();
  if (state.selectedProjectId) {
    await loadSnapshot(state.selectedProjectId);
  }
}

async function retryTaskErrorAndRun(errorId) {
  if (!errorId) return;
  await postJson("/api/task-errors/retry-run", {
    db_path: state.dbPath,
    error_id: errorId,
  });
  showToast("已重试并运行");
  await loadSystemStatus();
  if (state.selectedProjectId) {
    await loadSnapshot(state.selectedProjectId);
  }
}

async function updateTaskErrorStatus(errorId, status) {
  if (!errorId) return;
  await postJson("/api/task-errors/status", {
    db_path: state.dbPath,
    error_id: errorId,
    status,
  });
  showToast(status === "ignored" ? "已忽略错误" : "已处理错误");
  await loadSystemStatus();
}

function readSettingRows(section) {
  return Array.from(document.querySelectorAll(`[data-setting-section="${section}"]`)).map((row) => {
    const payload = {};
    row.querySelectorAll("[data-field]").forEach((field) => {
      const key = field.dataset.field;
      if (!key) return;
      if (field.type === "checkbox") {
        payload[key] = field.checked;
      } else if (field.type === "number") {
        payload[key] = Number(field.value || 0);
      } else {
        payload[key] = field.value.trim();
      }
    });
    return payload;
  });
}

function collectSettingsPayload() {
  return {
    db_path: state.dbPath,
    settings: {
      ai_providers: readSettingRows("ai"),
      article_templates: readSettingRows("template"),
      media_platforms: readSettingRows("media"),
      detection_platforms: readSettingRows("detection"),
      system_settings: {
        thresholds: {
          section: "thresholds",
          value: {
            exposure_threshold: Number($("#settingExposureThreshold").value || 0),
            mention_threshold: Number($("#settingMentionThreshold").value || 0),
            delivery_pass_threshold: Number($("#settingDeliveryPassThreshold").value || 0),
            default_query_count: Number($("#settingDefaultQueryCount").value || 10),
          },
        },
        feishu: {
          section: "feishu",
          value: {
            app_id: $("#settingFeishuAppId").value.trim(),
            app_secret: $("#settingFeishuAppSecret").value.trim(),
            base_token: $("#settingFeishuBaseToken").value.trim(),
            field_key_mode: $("#settingFeishuFieldMode").value,
            dry_run_default: $("#settingFeishuDryRun").checked,
          },
        },
        database: {
          section: "database",
          value: {
            active_db_path: $("#settingActiveDbPath").value.trim(),
            backup_dir: $("#settingBackupDir").value.trim(),
          },
        },
        publishing: {
          section: "publishing",
          value: {
            require_confirm_publish: $("#settingRequirePublishConfirm").checked,
            allow_real_publish_without_confirm: $("#settingAllowRealPublishWithoutConfirm").checked,
          },
        },
        stealth_collection: {
          section: "stealth",
          value: {
            require_verified: $("#settingStealthRequireVerified").checked,
            session_cleanup_enabled: $("#settingStealthSessionCleanup").checked,
            proxy_rotation_enabled: $("#settingStealthProxyRotation").checked,
            fingerprint_isolation_enabled: $("#settingStealthFingerprintIsolation").checked,
            first_question_mode: $("#settingStealthFirstQuestionMode").checked,
            proxy_profile: $("#settingStealthProxyProfile").value.trim(),
            fingerprint_profile: $("#settingStealthFingerprintProfile").value.trim(),
            verification_note: $("#settingStealthVerificationNote").value.trim(),
            verified_at: $("#settingStealthVerificationNote").value.trim() ? new Date().toISOString() : "",
          },
        },
      },
    },
  };
}

async function runSettingsAction(button, handler) {
  const originalText = button.textContent;
  button.disabled = true;
  button.textContent = "处理中...";
  try {
    return await handler();
  } finally {
    button.disabled = false;
    button.textContent = originalText;
  }
}

async function saveSettingsNow() {
  const result = await postJson("/api/settings", collectSettingsPayload());
  state.settings = result;
  $("#settingFeishuAppSecret").value = "";
  $("#settingFeishuBaseToken").value = "";
  document.querySelectorAll('[data-field="api_key"]').forEach((input) => {
    input.value = "";
  });
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = `已保存：${(result.changed_sections || []).join("、") || "配置"} · ${result.saved_at || ""}`;
  renderSettings();
  await loadSystemStatus();
  addActionLog("系统面板", "配置已保存", "good");
  showToast("设置已保存");
  return result;
}

async function testAiProvider(providerId) {
  const provider = readSettingRows("ai").find((item) => item.provider_id === providerId);
  if (!provider) throw new Error("找不到模型配置。");
  const result = await postJson("/api/settings/test-ai", { db_path: state.dbPath, provider });
  await loadSettings();
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.message || "模型测试完成。";
  showToast(result.test_ok ? "模型连接可用" : "模型连接失败");
  return result;
}

async function testMediaPlatform(platformId) {
  const platform = readSettingRows("media").find((item) => item.platform_id === platformId);
  if (!platform) throw new Error("找不到媒介平台。");
  const result = await postJson("/api/settings/test-media-platform", { db_path: state.dbPath, platform });
  await loadSettings();
  await loadSystemStatus();
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.message || "媒介平台测试完成。";
  showToast(result.test_ok ? "媒介接口可用" : "媒介接口失败");
  return result;
}

async function testDetectionPlatform(platformId) {
  const platform = readSettingRows("detection").find((item) => item.platform_id === platformId);
  if (!platform) throw new Error("找不到检测平台。");
  const result = await postJson("/api/settings/test-detection-platform", { db_path: state.dbPath, platform });
  await loadSettings();
  await loadSystemStatus();
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.message || "检测平台测试完成。";
  showToast(result.test_ok ? "检测入口可用" : "检测入口失败");
  return result;
}

async function testEnabledDetectionPlatforms() {
  const platforms = readSettingRows("detection").filter((item) => item.enabled);
  if (!platforms.length) throw new Error("当前没有启用的检测平台。");
  const results = [];
  for (const platform of platforms) {
    const result = await postJson("/api/settings/test-detection-platform", { db_path: state.dbPath, platform });
    results.push({
      platform,
      ok: Boolean(result.test_ok),
      message: result.message || "",
    });
  }
  await loadSettings();
  await loadSystemStatus();
  const okCount = results.filter((item) => item.ok).length;
  const failedNames = results
    .filter((item) => !item.ok)
    .map((item) => platformDisplayName(item.platform))
    .join("、");
  const summary = `检测入口批量测试完成：通过 ${okCount}/${results.length}${failedNames ? `，失败：${failedNames}` : ""}`;
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = summary;
  addActionLog("系统面板", summary, okCount === results.length ? "good" : "warn");
  showToast(okCount === results.length ? "检测入口全部可用" : `检测入口通过 ${okCount}/${results.length}`);
  return { ok: okCount === results.length, results };
}

async function verifyStealthEnvironment() {
  const note = $("#settingStealthVerificationNote").value.trim() || "运营已在本机完成无痕采集环境验收。";
  const result = await postJson("/api/settings/verify-stealth", {
    db_path: state.dbPath,
    mode: "manual",
    proxy_profile: $("#settingStealthProxyProfile").value.trim(),
    fingerprint_profile: $("#settingStealthFingerprintProfile").value.trim(),
    verification_note: note,
  });
  await loadSettings();
  await loadSystemStatus();
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.stealth_environment?.message || "无痕采集环境已验证。";
  addActionLog("系统面板", "无痕采集环境已验证", "good");
  showToast("无痕环境已验证");
  return result;
}

async function testFeishuSettings() {
  const result = await postJson("/api/settings/test-feishu", {
    db_path: state.dbPath,
    feishu: collectSettingsPayload().settings.system_settings.feishu.value,
  });
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.message || "飞书测试完成。";
  showToast(result.test_ok ? "飞书可用" : "飞书未通过");
  return result;
}

async function testDatabasePath() {
  const result = await postJson("/api/settings/test-database", { active_db_path: $("#settingActiveDbPath").value.trim() });
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = result.message || "数据库路径测试完成。";
  showToast(result.test_ok ? "数据库路径可用" : "数据库路径不可用");
  return result;
}

async function applyDatabasePath() {
  const nextPath = $("#settingActiveDbPath").value.trim();
  if (!nextPath) throw new Error("请先填写数据库路径。");
  const tested = await testDatabasePath();
  if (!tested.test_ok) throw new Error(tested.message || "数据库路径不可用。");
  state.dbPath = nextPath;
  $("#dbPath").value = nextPath;
  await loadDbCandidates();
  await saveSettingsNow();
  await Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings()]);
  const message = $("#settingsLastMessage");
  message.dataset.touched = "1";
  message.textContent = `已切换数据库：${nextPath}`;
  showToast("数据库已切换");
}

async function enableDefaultTemplates() {
  document.querySelectorAll('[data-setting-section="template"] [data-field="enabled"]').forEach((input) => {
    input.checked = true;
  });
  await saveSettingsNow();
}

function renderSystemStatus() {
  if (!state.systemStatus) return;
  const status = state.systemStatus;
  const items = [
    {
      title: "工作台服务",
      ok: status.local_api?.ok,
      body: status.local_api?.url || "-",
      hint: "负责保存和读取项目、文章、发文队列与检测结果。",
    },
    {
      title: "n8n",
      ok: status.n8n?.ok,
      body: status.n8n?.url || "-",
      hint: status.n8n?.ok ? "可以打开流程编排。" : "未启动时仍可查看现有项目，但不能从流程编排运行。",
    },
    {
      title: "线上模型 API",
      ok: status.model?.online_configured,
      body: status.model?.online_configured ? `${status.model.online_provider_count || 0} 个接口已配置` : "未配置",
      hint: status.model?.online_provider_names?.join("、") || "请到系统面板配置 OpenAI、Claude、Gemini 或其他兼容接口。",
    },
    {
      title: "发布桥",
      ok: status.publish_bridge?.ok,
      body: status.publish_bridge?.url || "-",
      hint: status.publish_bridge?.ok ? "可以接收本地统一发文请求。" : "未启动时不要执行真实发文，只做文章和队列检查。",
    },
    {
      title: "历史记录",
      ok: status.default_db?.ok,
      body: status.default_db?.path || "-",
      hint: "用于保存公司、文章、检测和曝光记录；日常通过左侧公司检索使用。",
    },
    {
      title: "计划调度",
      ok: status.scheduler?.ok,
      body: status.scheduler?.has_runs ? `${status.scheduler.last_executed_count || 0} 执行 / ${status.scheduler.last_failed_count || 0} 失败` : "未运行",
      hint: status.scheduler?.message || "到期计划 runner 尚未产生记录。",
    },
    {
      title: "飞书同步",
      ok: status.feishu?.ok,
      body: status.feishu?.ok ? "凭据已配置" : "凭据未完整配置",
      hint: `字段模式：${fmt(status.feishu?.field_key_mode)}。同步失败不影响工作台记录。`,
    },
    {
      title: "计划调度",
      ok: status.scheduler?.ok,
      body: status.scheduler?.has_runs ? `最近 ${status.scheduler?.last_finished_at || "-"} / 执行 ${status.scheduler?.last_executed_count || 0} / 失败 ${status.scheduler?.last_failed_count || 0}` : "尚未运行",
      hint: status.scheduler?.message || "到期 runner 执行记录会写入本地库。",
    },
  ];

  $("#systemGrid").innerHTML = items
    .map((item) => `
      <section class="system-card">
        <div class="system-card-head">
          <h2>${escapeHtml(item.title)}</h2>
          ${serviceBadge(item.ok)}
        </div>
        <p>${escapeHtml(item.body)}</p>
        <small>${escapeHtml(item.hint)}</small>
      </section>
    `)
    .join("");
}

const viewContextMap = {
  master: "master",
  company: "company",
  content: "content",
  delivery: "delivery",
  settings: "settings",
};

const contextNavItems = {
  master: [
    ["系统总览", "跨公司指标与交付分布", "#overviewKpis"],
    ["发布结果", "发布、收录与平台表现", "#overviewTrendChart"],
    ["交付项目", "公司状态和下一步动作", "#overviewCompanyTable"],
    ["待处理事项", "风险、错误与执行入口", "#overviewPendingActions"],
  ],
  company: [
    ["公司档案", "主体、产品和联系方式", "#companyFormCompanyName"],
    ["品牌事实", "事实、来源与证明材料", "#companyKnowledgeHub"],
    ["优化方向", "核心词、地域与目标平台", "#companyFormExposureThreshold"],
    ["竞品配置", "竞品和风险边界", "#companyFormCompetitors"],
  ],
  content: [
    ["流程总览", "生成到发布的当前状态", "#contentFlowMetrics"],
    ["内容编排", "模型、模板与媒介选择", "#contentPlanSummary"],
    ["文章质检", "抽检、失败原因和回流", "#qualitySummary"],
    ["发布队列", "人工确认、回执和链接", "#publishTable"],
  ],
  delivery: [
    ["监测总控", "检测、分支和交付门禁", "#deliveryPlanSummary"],
    ["链接巡检", "存活、断链和补发回流", "#linkInspectionRelay"],
    ["曝光检测", "问题批次和采集证据", "#exposureMetrics"],
    ["交付报告", "报告、复投和正式交付", "#reportBtn"],
  ],
  settings: [
    ["配置概览", "系统能力和最近测试", "#settingsSummary"],
    ["线上模型", "供应商、模型与密钥", "#settingsAiList"],
    ["发布接口", "媒介渠道和数据接口", "#settingsMediaPanel"],
    ["检测环境", "平台、无痕和验证状态", "#settingsDetectionList"],
    ["数据库", "路径、备份与运行记录", "#settingActiveDbPath"],
  ],
};

function setActiveNavContext(viewName) {
  const normalizedName = viewContextMap[viewName] ? viewName : "master";
  document.querySelectorAll(".rail-tab").forEach((item) => {
    item.classList.toggle("active", item.dataset.view === normalizedName);
  });
  const titles = {
    master: "工作台总览",
    company: "公司管理",
    content: "交付流程",
    delivery: "GEO 检测",
    settings: "系统设置",
  };
  const title = $("#contextTitle");
  if (title) title.textContent = titles[normalizedName] || titles.master;
  const nav = $("#contextNav");
  if (nav) {
    nav.innerHTML = (contextNavItems[normalizedName] || contextNavItems.master)
      .map(([label, detail, target], index) => `
        <button class="context-link${index === 0 ? " active" : ""}" type="button" data-context-target="${escapeHtml(target)}">
          <span>${escapeHtml(label)}</span>
          <small>${escapeHtml(detail)}</small>
        </button>
      `)
      .join("");
    nav.querySelectorAll("[data-context-target]").forEach((button) => {
      button.addEventListener("click", () => {
        nav.querySelectorAll(".context-link").forEach((item) => item.classList.remove("active"));
        button.classList.add("active");
        focusWorkArea(button.dataset.contextTarget || "");
      });
    });
  }
}

function bindEvents() {
  $("#reloadBtn").addEventListener("click", () =>
    Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings()]).catch(handleError),
  );
  $("#companySearch").addEventListener("input", (event) => {
    state.companySearch = event.target.value.trim();
    scheduleCompanySearch();
  });
  $("#contextRefreshBtn")?.addEventListener("click", () =>
    Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings()]).catch(handleError),
  );
  $("#contextAddCompanyBtn")?.addEventListener("click", () => {
    activateView("company");
    setCompanyFormDefaults({ draftMode: true });
    $("#companyFormCompanyName")?.focus();
  });
  $("#overviewRefreshBtn")?.addEventListener("click", () =>
    Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSystemStatus()]).catch(handleError),
  );
  $("#overviewRangeSelect")?.addEventListener("change", (event) => {
    state.overviewRange = event.target.value;
    renderProductOverview(masterProjectRows());
  });
  $("#overviewCompanySelect")?.addEventListener("change", (event) => {
    state.overviewCompany = event.target.value || "all";
    renderProductOverview(masterProjectRows());
  });
  document.querySelectorAll("[data-knowledge-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      state.knowledgeMode = button.dataset.knowledgeMode || "read";
      renderKnowledgeHub();
    });
  });
  $("#dbSelect").addEventListener("change", (event) => {
    state.dbPath = event.target.value;
    $("#dbPath").value = state.dbPath;
    Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings()]).catch(handleError);
  });
  $("#dbPath").addEventListener("change", (event) => {
    state.dbPath = event.target.value.trim();
    Promise.all([loadProjects(), loadExposureSessions(), loadCompanyIndex(), loadSettings()]).catch(handleError);
  });
  $("#copyArticleBtn").addEventListener("click", async () => {
    if (!state.selectedArticle) return;
    await navigator.clipboard.writeText(state.selectedArticle.body_markdown || "");
    showToast("正文已复制");
  });
  $("#runDraftBtn").addEventListener("click", () => runDraftCampaign().catch(handleError));
  $("#contentFlowPrimaryBtn")?.addEventListener("click", () => runDraftCampaign().catch(handleError));
  $("#contentCommandPrimaryBtn")?.addEventListener("click", () => {
    const stateInfo = contentCommandState();
    Promise.resolve(runContentCommandAction(stateInfo.actionKey, stateInfo.focusTarget)).catch(handleError);
  });
  $("#contentCommandInspectBtn")?.addEventListener("click", () => {
    const stateInfo = contentCommandState();
    if (stateInfo.focusTarget) focusWorkArea(stateInfo.focusTarget);
  });
  $("#applyContentPlanBtn").addEventListener("click", () =>
    runButtonAction($("#applyContentPlanBtn"), "内容编排", applyContentPlanToIntake).catch(handleError),
  );
  $("#markManualReviewPassBtn").addEventListener("click", () =>
    runProjectAction($("#markManualReviewPassBtn"), "人工抽检", () => markManualReview("pass")).catch(handleError),
  );
  $("#markManualReviewRejectBtn").addEventListener("click", () =>
    runProjectAction($("#markManualReviewRejectBtn"), "人工抽检", () => markManualReview("reject")).catch(handleError),
  );
  document.querySelectorAll(".quality-issue-chip").forEach((button) => {
    button.addEventListener("click", () => applyQualityIssueChip(button));
  });
  ["contentPlanTemplate", "contentPlanModel", "contentPlanReviewArticle", "contentPlanPublishConfirm", "confirmPublish"].forEach((id) => {
    const element = $(`#${id}`);
    if (!element) return;
    element.addEventListener("change", () => {
      if (id === "contentPlanPublishConfirm" || id === "confirmPublish") {
        setPublishConfirmed(element.checked);
      }
      renderContentControlSurfaces();
      renderGlobalCommandStrip();
    });
  });
  $("#loadSampleBtn").addEventListener("click", () => {
    $("#intakeJson").value = JSON.stringify(SAMPLE_INTAKE, null, 2);
    $("#runOutputDir").value = defaultOutputDir();
    renderIntakePreview();
    renderContentControlSurfaces();
    showToast("已载入样例");
  });
  $("#formatIntakeBtn").addEventListener("click", () => {
    try {
      const payload = parseIntakeJson();
      $("#intakeJson").value = JSON.stringify(payload, null, 2);
      renderIntakePreview();
      renderContentControlSurfaces();
      showToast("已格式化");
    } catch (error) {
      handleError(error);
    }
  });
  $("#refreshSystemBtn").addEventListener("click", () => loadSystemStatus().catch(handleError));
  $("#saveSettingsBtn").addEventListener("click", () =>
    runSettingsAction($("#saveSettingsBtn"), saveSettingsNow).catch(handleError),
  );
  $("#refreshSettingsBtn").addEventListener("click", () =>
    runSettingsAction($("#refreshSettingsBtn"), loadSettings).catch(handleError),
  );
  $("#importDefaultTemplatesBtn").addEventListener("click", () =>
    runSettingsAction($("#importDefaultTemplatesBtn"), enableDefaultTemplates).catch(handleError),
  );
  $("#testEnabledDetectionBtn").addEventListener("click", () =>
    runSettingsAction($("#testEnabledDetectionBtn"), testEnabledDetectionPlatforms).catch(handleError),
  );
  $("#verifyStealthBtn")?.addEventListener("click", () =>
    runSettingsAction($("#verifyStealthBtn"), verifyStealthEnvironment).catch(handleError),
  );
  $("#runDueScheduleBtn")?.addEventListener("click", () =>
    runSettingsAction($("#runDueScheduleBtn"), () => runDueScheduleItemsNow()).catch(handleError),
  );
  $("#runDueSchedulePanelBtn")?.addEventListener("click", () =>
    runSettingsAction($("#runDueSchedulePanelBtn"), () => runDueScheduleItemsNow()).catch(handleError),
  );
  $("#refreshTaskErrorsBtn")?.addEventListener("click", () => loadSystemStatus().catch(handleError));
  $("#refreshTaskStateEventsBtn")?.addEventListener("click", () => loadSystemStatus().catch(handleError));
  $("#testFeishuBtn").addEventListener("click", () =>
    runSettingsAction($("#testFeishuBtn"), testFeishuSettings).catch(handleError),
  );
  $("#testDatabaseBtn").addEventListener("click", () =>
    runSettingsAction($("#testDatabaseBtn"), testDatabasePath).catch(handleError),
  );
  $("#applyDatabaseBtn").addEventListener("click", () =>
    runSettingsAction($("#applyDatabaseBtn"), applyDatabasePath).catch(handleError),
  );
  $("#newCompanyBtn").addEventListener("click", () => {
    setCompanyFormDefaults({ draftMode: true });
    $("#companyFormCompanyName")?.focus();
    addActionLog("公司档案", "已进入新公司录入状态。", "good");
    showToast("可以录入新公司");
  });
  $("#masterNewCompanyBtn")?.addEventListener("click", () => {
    activateView("company");
    setCompanyFormDefaults({ draftMode: true });
    $("#companyFormCompanyName")?.focus();
    addActionLog("主控台", "已切到新公司录入。", "good");
    showToast("请录入新公司");
  });
  $("#masterImportCompanyBtn")?.addEventListener("click", () => {
    activateView("company");
    setCompanyFormDefaults({ draftMode: true });
    $("#companyFormCompanyName")?.focus();
    addActionLog("主控台", "已进入公司建档区，可粘贴客户资料。", "warn");
    showToast("请在公司页录入或粘贴客户资料");
  });
  $("#masterRunTodayDetectionBtn")?.addEventListener("click", () => {
    if (!state.selectedProjectId) {
      handleError(new Error("请先从左侧选择一个公司项目，再运行检测。"));
      return;
    }
    activateView("delivery");
    showToast("请在监测交付页确认后运行检测");
  });
  $("#masterRunDueScheduleBtn")?.addEventListener("click", () =>
    runButtonAction($("#masterRunDueScheduleBtn"), "到期计划", () => runDueScheduleItemsNow()).catch(handleError),
  );
  $("#masterLoopPrimaryBtn")?.addEventListener("click", () =>
    runButtonAction($("#masterLoopPrimaryBtn"), "闭环推进器", executeLoopNextStep).catch(handleError),
  );
  $("#globalCommandPrimaryBtn")?.addEventListener("click", () =>
    runButtonAction($("#globalCommandPrimaryBtn"), "流程指挥条", executeLoopNextStep).catch(handleError),
  );
  $("#globalCommandOpenBtn")?.addEventListener("click", openCurrentLoopTarget);
  $("#postPublishPrimaryBtn")?.addEventListener("click", () =>
    runPostPublishControlAction().catch(handleError),
  );
  $("#postPublishOpenDeliveryBtn")?.addEventListener("click", () => {
    activateView("delivery");
    window.setTimeout(() => focusWorkArea("#deliveryPlanSummary"), 80);
  });
  $("#saveCompanyProfileBtn").addEventListener("click", () =>
    runButtonAction($("#saveCompanyProfileBtn"), "公司档案", saveCompanyProfile).catch(handleError),
  );
  $("#buildCompanyFactsBtn").addEventListener("click", () => {
    try {
      buildCompanyFactsPreview();
    } catch (error) {
      handleError(error);
    }
  });
  $("#companyRunBaselineBtn").addEventListener("click", () =>
    runButtonAction($("#companyRunBaselineBtn"), "基线探测", runBaselineFromCurrentProject).catch(handleError),
  );
  $("#companySaveAndBaselineBtn").addEventListener("click", () =>
    runButtonAction($("#companySaveAndBaselineBtn"), "保存并基线探测", saveCompanyAndRunBaseline).catch(handleError),
  );
  $("#companySaveAndContentBtn").addEventListener("click", () =>
    runButtonAction($("#companySaveAndContentBtn"), "保存并进入生成发布", saveCompanyAndEnterContent).catch(handleError),
  );
  $("#enterContentFromCompanyBtn").addEventListener("click", () =>
    runButtonAction($("#enterContentFromCompanyBtn"), "进入生成发布", enterContentFromCompany).catch(handleError),
  );
  $("#saveTouchpointBtn").addEventListener("click", () =>
    runProjectAction($("#saveTouchpointBtn"), "沟通记录", saveCompanyTouchpoint).catch(handleError),
  );
  $("#saveScheduleBtn").addEventListener("click", () =>
    runProjectAction($("#saveScheduleBtn"), "计划节点", saveCompanyScheduleItem).catch(handleError),
  );
  $("#saveQualityCheckBtn").addEventListener("click", () =>
    runProjectAction($("#saveQualityCheckBtn"), "文章质检", saveArticleQualityCheck).catch(handleError),
  );
  $("#savePublishReceiptBtn").addEventListener("click", () =>
    runProjectAction($("#savePublishReceiptBtn"), "发布回执", savePublishReceipt).catch(handleError),
  );
  $("#publishNowBtn").addEventListener("click", () =>
    runProjectAction($("#publishNowBtn"), "发布队列", publishPendingTasks).catch(handleError),
  );
  $("#detectNowBtn").addEventListener("click", () =>
    runProjectAction($("#detectNowBtn"), "运行检测", runDetectionNow).catch(handleError),
  );
  $("#deliveryPlanDetectBtn").addEventListener("click", () =>
    runProjectAction($("#deliveryPlanDetectBtn"), "运行检测", runDetectionNow).catch(handleError),
  );
  $("#branchBtn").addEventListener("click", () =>
    runProjectAction($("#branchBtn"), "分支判断", buildBranchDecisionNow).catch(handleError),
  );
  $("#deliveryPlanBranchBtn").addEventListener("click", () =>
    runProjectAction($("#deliveryPlanBranchBtn"), "分支判断", buildBranchDecisionNow).catch(handleError),
  );
  $("#regenBtn").addEventListener("click", () =>
    runProjectAction($("#regenBtn"), "生成补发任务", prepareRegenerationNow).catch(handleError),
  );
  $("#deliveryPlanRegenBtn").addEventListener("click", () =>
    runProjectAction($("#deliveryPlanRegenBtn"), "生成补发任务", prepareRegenerationNow).catch(handleError),
  );
  $("#syncFeishuBtn").addEventListener("click", () =>
    runProjectAction($("#syncFeishuBtn"), "飞书同步", syncFeishuNow).catch(handleError),
  );
  $("#reportBtn").addEventListener("click", () =>
    runProjectAction($("#reportBtn"), "交付报告", buildReportNow).catch(handleError),
  );
  $("#deliveryPlanReportBtn").addEventListener("click", () =>
    runProjectAction($("#deliveryPlanReportBtn"), "交付报告", buildReportNow).catch(handleError),
  );
  $("#fillExposureFromProjectBtn").addEventListener("click", () => {
    fillExposureFromProject();
    showToast("已带入当前项目");
  });
  $("#createExposureSessionBtn").addEventListener("click", () =>
    runProjectAction($("#createExposureSessionBtn"), "曝光检测", createExposureSession).catch(handleError),
  );
  $("#reloadExposureBtn").addEventListener("click", () => loadExposureSessions().catch(handleError));
  $("#recordExposureCaptureBtn").addEventListener("click", () =>
    runProjectAction($("#recordExposureCaptureBtn"), "保存曝光检测", recordExposureCapture).catch(handleError),
  );
  $("#runExposureAutoBtn").addEventListener("click", () =>
    runProjectAction($("#runExposureAutoBtn"), "自动采集", runExposureAutomation).catch(handleError),
  );
  $("#prepareExposureSessionBtn").addEventListener("click", () =>
    runProjectAction($("#prepareExposureSessionBtn"), "扫码登录", prepareExposurePlatformSession).catch(handleError),
  );
  $("#generateExposureRulesBtn").addEventListener("click", () =>
    runProjectAction($("#generateExposureRulesBtn"), "生成来源规则", generateExposureRules).catch(handleError),
  );
  $("#exportExposureBtn").addEventListener("click", () =>
    runProjectAction($("#exportExposureBtn"), "导出曝光检测", exportExposureSession).catch(handleError),
  );
  $("#exposureCaptureQuestion").addEventListener("change", (event) => {
    updateExposureQuestionSelection(event.target.value);
  });
  $("#articleKeywordFilter").addEventListener("change", (event) => {
    state.articleKeywordFilter = event.target.value;
    renderArticles();
  });
  $("#articleStatusFilter").addEventListener("change", (event) => {
    state.articleStatusFilter = event.target.value;
    renderArticles();
  });
  ["intakeJson", "maxArticleTasks", "channelsPerKeyword", "skipOllama"].forEach((id) => {
    $(`#${id}`).addEventListener("input", () => {
      renderIntakePreview();
      renderContentControlSurfaces();
    });
    $(`#${id}`).addEventListener("change", () => {
      renderIntakePreview();
      renderContentControlSurfaces();
    });
  });
  $("#intakeFile").addEventListener("change", async (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    $("#intakeJson").value = await file.text();
    renderIntakePreview();
    renderContentControlSurfaces();
    showToast("客户资料已载入");
  });
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => {
      activateView(button.dataset.view);
    });
  });
  document.querySelectorAll(".text-action[data-view]").forEach((button) => {
    button.addEventListener("click", () => activateView(button.dataset.view));
  });
  document.querySelectorAll(".brand-mark[data-view]").forEach((button) => {
    button.addEventListener("click", () => activateView(button.dataset.view));
  });
  document.querySelectorAll("[data-jump-view]").forEach((button) => {
    button.addEventListener("click", () => activateView(button.dataset.jumpView));
  });
  window.addEventListener("hashchange", () => activateView(viewFromHash(), { updateHash: false }));
}

function activateView(viewName, options = {}) {
  const viewAliases = {
    dashboard: "master",
    console: "master",
    master: "master",
    overview: "company",
    control: "delivery",
    intake: "content",
    articles: "content",
    publish: "content",
    detection: "delivery",
    exposure: "delivery",
    system: "settings",
    guide: "delivery",
  };
  const normalizedName = viewAliases[viewName] || viewName;
  const targetName = document.getElementById(`view-${normalizedName}`) ? normalizedName : "master";
  document.querySelectorAll(".tab").forEach((item) => {
    item.classList.toggle("active", item.dataset.view === targetName);
  });
  document.querySelectorAll(".view").forEach((item) => item.classList.remove("active"));
  document.getElementById(`view-${targetName}`)?.classList.add("active");
  setActiveNavContext(targetName);
  renderHeader();
  renderGlobalCommandStrip();
  document.querySelector(`.nav-leaf[data-view="${targetName}"]`)?.scrollIntoView({
    block: "nearest",
    inline: "nearest",
  });
  if (options.updateHash !== false && window.location.hash !== `#${targetName}`) {
    const nextUrl = `${window.location.pathname}${window.location.search}#${targetName}`;
    if (options.replaceHash) {
      window.history.replaceState(null, "", nextUrl);
    } else {
      window.history.pushState(null, "", nextUrl);
    }
  }
}

function handleError(error) {
  console.error(error);
  showToast(error.message || "操作失败");
}

async function main() {
  bindEvents();
  const queryDbPath = dbPathFromQuery();
  if (queryDbPath) {
    state.dbPath = queryDbPath;
    $("#dbPath").value = queryDbPath;
  }
  activateView(viewFromHash(), { updateHash: false });
  await loadDbCandidates();
  if (queryDbPath) {
    state.dbPath = queryDbPath;
    $("#dbPath").value = queryDbPath;
  }
  ensureIntakeDefaults();
  await Promise.all([loadProjects(), loadExposureSessions(), loadGuide(), loadSystemStatus(), loadCompanyIndex(), loadSettings()]);
  renderHeader();
  renderMasterWorkspace();
}

main().catch(handleError);
