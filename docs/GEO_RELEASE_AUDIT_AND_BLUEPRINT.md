# 阿良OS-GEO 可发行版审计与目标架构蓝图

日期：2026-07-25
审计范围：`geo_desktop`（React 19 + TypeScript + Vite + Zustand + Tauri v2）+ `geo_mvp`（Python 本地 API + SQLite）

---

## 0. 审计方法

本文档基于对整个工作区的只读源码审计，未运行应用、未修改代码、未启动服务。
审计维度：

1. **真实可用能力** — 后端 API 已落地、有 SQLite schema、有真实业务逻辑。
2. **演示 / 硬编码数据** — 前端有 `DEMO_10_COMPANIES`、fallback 占位、`catch` 中写死成功消息。
3. **未接通功能** — 前端有 UI 控件和按钮，但调用的 API 不存在、或调用后无论成功失败都走同一占位分支。

---

## 1. 全局架构现状

### 1.1 运行拓扑

```
┌──────────────────────────────────────────────────┐
│  Tauri v2 壳 (Rust lib.rs)                       │
│  ┌──────────────────────────────────────────┐    │
│  │ React 19 SPA (Vite :1420)                │    │
│  │  ├─ Zustand useAppStore.ts (888 行)      │    │
│  │  ├─ api/client.ts → fetch /api/*         │    │
│  │  └─ 10 个页面组件                         │    │
│  └──────────────────────┬───────────────────┘    │
│                         │ HTTP (proxy via Vite)   │
│  ┌──────────────────────▼───────────────────┐    │
│  │ Python local_api.py :8787                │    │
│  │  ├─ ThreadingHTTPServer                  │    │
│  │  ├─ storage.py (5573 行, 27 表)          │    │
│  │  ├─ publish_bridge.py :8797              │    │
│  │  ├─ services/* (13 个服务模块)            │    │
│  │  └─ SQLite geo_mvp.sqlite                │    │
│  └──────────────────────────────────────────┘    │
└──────────────────────────────────────────────────┘
```

### 1.2 关键数据流

| 阶段 | 入口 | 数据落地 | 当前状态 |
|------|------|----------|----------|
| 公司录入 | `POST /api/companies` | `companies` + `projects` + `company_profiles` | ✅ 真实可用 |
| 品牌事实 | `POST /api/companies` (含 brand_facts) | `brand_facts` | ✅ 真实可用 |
| 内容生成 | `POST /api/content/run-local-campaign` | `article_tasks` + `article_versions` | ✅ 真实可用 |
| 文章质检 | `POST /api/content/quality-check` | `article_quality_checks` | ✅ 真实可用 |
| 发布执行 | `POST /api/publish/run-tasks` | `publish_tasks` | ✅ 真实可用 (含 bridge 模式) |
| 发布回执 | `POST /api/publish/submit-receipts` | `publish_receipts` | ✅ 真实可用 |
| GEO 检测 | `POST /api/exposure-sessions/detect` | `detection_tasks` + `detection_results` | ✅ 真实可用 (含 mock 模式) |
| 交付报告 | `POST /api/delivery/build-report` | `delivery_records` | ✅ 真实可用 |
| 复投编排 | `POST /api/regeneration/*` | `regeneration_runs` | ✅ 真实可用 |
| 飞书同步 | `POST /api/feishu/*` | Feishu Bitable | ✅ 真实可用 (需凭据) |
| 系统设置 | `GET/POST /api/settings` | `system_settings` + `ai_providers` + ... | ✅ 真实可用 |

### 1.3 Tauri 壳

- [lib.rs](file:///G:/BDE/GEO/geo_desktop/src-tauri/src/lib.rs)：启动时自动 `spawn_python_api()`，通过 `Command::new("python")` 启动 `geo_mvp.local_api`
- 硬编码 Python 路径候选列表（部署者本机路径）
- 窗口关闭时 kill Python 子进程
- `invoke_handler` 为空 — 未使用任何 Tauri IPC command

> **发行阻断**：Python 路径必须动态解析或配置化，不能包含个人用户名。

---

## 2. 模块级审计

### 2.1 Overview 页 — 运营总览

**文件**：[Overview.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Overview.tsx)（362 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 四大 KPI 卡片 | ⚠️ 混合态 | 总客户数/在途任务来自 `companyItems.length`（demo 数据）；曝光率和 AI 引用率为硬编码 `73.5%`、`68.2%` |
| 公司列表表格 | ⚠️ 混合态 | 列数据来自 `companyItems` 循环渲染，但初始值是 `DEMO_10_COMPANIES`；API 成功时替换为真实数据 |
| 风险队列 | ✅ 可用 | 调用 `GET /api/task-errors`，展示未处理的结构化错误 |
| 系统状态面板 | ✅ 可用 | 调用 `GET /api/system-status`，展示 Ollama、在线模型、飞书、检测平台状态 |
| 时间范围过滤 | ❌ 占位 | 有 30/90/365 天 tab，但只改内存 `overviewRange`，不触发 API 重查 |
| 公司搜索 | ⚠️ 客户端过滤 | 在 `companyItems` 数组上 `filter()`，不走后端分页/搜索 |

**关键问题**：
1. `DEMO_10_COMPANIES`（[useAppStore.ts:127](file:///G:/BDE/GEO/geo_desktop/src/store/useAppStore.ts#L127)）在 store 初始化时预填 10 家虚构公司，API 失败时永远展示演示数据，用户无法区分。
2. KPI 中 `73.5%` 和 `68.2%` 是内联硬编码，不从任何 API 取值。

### 2.2 Company 页 — 公司详情

**文件**：[Company.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Company.tsx)（约 400 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 公司基本信息展示 | ✅ 可用 | 从 `companyWorkspace` 中读取 `project`、`company_profiles` |
| 品牌事实列表 | ✅ 可用 | 渲染 `brand_facts` 数组 |
| 核心词列表 | ✅ 可用 | 渲染 `keywords` 数组 |
| 禁用说法/竞品边界 | ⚠️ 有 fallback | 无数据时展示通用占位文案 |
| 编辑公司信息表单 | ❌ 缺失 | 当前页面是只读展示，无编辑/保存入口 |
| 新增公司入口 | ❌ 缺失 | Overview 的 `addCompany` 只在内存追加条目 |

**关键问题**：
1. 公司详情页是纯只读的卡片展示，无法修改任何字段；后端 `POST /api/companies` 已支持完整的创建/更新语义。
2. 公司搜索和选中通过全局 `selectedProjectId` 控制，无 URL 路由、无浏览器后退。

### 2.3 Delivery 页 — 交付管理

**文件**：[Delivery.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Delivery.tsx)（约 450 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 交付计分卡 | ✅ 可用 | 从 `deliveryWorkspace.scorecard` 渲染曝光率/提及率/达标率 |
| 闭环步骤卡 | ✅ 可用 | 渲染 `检测 → 分支判断 → 补发/交付` 步骤 |
| 低曝光关键词 | ✅ 可用 | 从 `deliveryWorkspace.low_exposure_keywords` 渲染 |
| 复投建议 | ✅ 可用 | 从 `deliveryWorkspace.republish_advice` 渲染 |
| 运行检测按钮 | ✅ 可用 | 调用 `POST /api/exposure-sessions/detect` |
| 分支判断按钮 | ✅ 可用 | 调用 `POST /api/delivery/build-branch-decision` |
| 生成报告按钮 | ✅ 可用 | 调用 `POST /api/delivery/build-report` |
| 交付门禁 | ✅ 可用 | 从 `deliveryWorkspace.delivery_gate` 展示 |

**关键问题**：
1. **全局导航暴露**：Delivery 是顶级导航项，但业务上它属于"某家公司的某个项目"的交付详情。当前切换公司后，Delivery 展示的仍是上一个 `selectedProjectId` 的数据，极易数据串台。
2. 视觉已重构为卡片风格，是当前完成度最高的业务页面。

### 2.4 Detection 页 — GEO 检测

**文件**：[Detection.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Detection.tsx)（约 350 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 曝光检测会话列表 | ✅ 可用 | 从 `exposureSessions` 渲染 |
| 会话详情展开 | ✅ 可用 | 展开显示每条检测结果的 query/response/score |
| 运行检测按钮 | ✅ 可用 | 调用 `POST /api/exposure-sessions/detect` |
| 检测结果卡片 | ✅ 可用 | 渲染 `is_brand_mentioned`、`exposure_score` 等字段 |

**关键问题**：
1. 同 Delivery — 全局导航且依赖 `selectedProjectId`，无公司上下文标识。
2. 检测结果的"证据链"（截图、HTML、share_url）字段已在后端 schema 中定义但前端未渲染。

### 2.5 Settings 页 — 系统设置

**文件**：[Settings.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Settings.tsx)（469 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| AI 大模型列表 | ✅ 可用 | 从 `settingsData.settings.ai_providers` 渲染 |
| 媒介平台列表 | ✅ 可用 | 从 `settingsData.settings.media_platforms` 渲染 |
| 检测平台列表 | ✅ 可用 | 从 `settingsData.settings.detection_platforms` 渲染 |
| 数据库路径切换 | ✅ 可用 | 从 `dbCandidates` 渲染候选，`setDbPath` 切换 |
| 模板管理 | ⚠️ 内存态 | `BUILTIN_DELIVERY_TEMPLATES` 硬编码 4 个模板；`addTemplate`/`updateTemplate` 只改 Zustand，不持久化 |
| 编辑配置表单 | ❌ 缺失 | 所有列表均为只读展示，无"编辑"/"新增"/"测试连接"操作 |
| API Key 安全 | ⚠️ 部分 | 后端 `build_settings()` 返回 `api_key_configured` 布尔值但不返回明文；前端显示"已配置/未配置" |

**关键问题**：
1. Settings 页是纯展示型仪表盘，不支持任何写入操作（后端 `POST /api/settings` 已支持）。
2. 模板管理的 CRUD 操作仅存在于前端内存，刷新即丢失。

### 2.6 StrategyPage — 资产与策略知识库

**文件**：[StrategyPage.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/StrategyPage.tsx)（245 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 公司列表（左栏） | ⚠️ 混合态 | 来自 `companyItems`，初始化为 demo 数据 |
| 公司详情（右栏） | ⚠️ 混合态 | 读取 `companyWorkspace` 但无数据时展示通用占位 |
| 品牌事实 | ✅ 可用 | 从 `companyWorkspace.brand_facts` 渲染 |
| 核心词库 | ✅ 可用 | 从 `companyWorkspace.keywords` 渲染 |
| 禁用说法/竞品 | ⚠️ fallback | 无数据时显示固定文案 |

### 2.7 PipelinePage — 执行管线

**文件**：[PipelinePage.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/PipelinePage.tsx)（298 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| 四列看板布局 | ⚠️ 混合态 | 有真实的 `keywords`/`article_tasks`/`publish_tasks` 渲染，但 fallback 分支使用硬编码卡片 |
| 策略选择器 | ❌ 占位 | 4 个 `<select>` 框（核心词类型/模版/模型/投媒策略）只改本地 state，不影响 API 调用 |
| 一键启动按钮 | ⚠️ 部分可用 | 调用 `POST /api/content/generate-draft`，`catch` 中写死成功消息 |
| 质检分数 | ❌ 硬编码 | `曝光分: 88 分`、`敏感词: 0 命中` 是内联字符串 |

### 2.8 MonitorPage — 多模型监测大屏

**文件**：[MonitorPage.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/MonitorPage.tsx)（263 行）

| 能力 | 状态 | 说明 |
|------|------|------|
| KPI 卡片 | ❌ 全部硬编码 | `76.5%`、`82.0%`、`1 组`、`效果已达标` 均为字面量 |
| 六平台检测矩阵 | ❌ 全部硬编码 | `platforms` 数组在组件内定义，数据不来自 API |
| 复投优化日志 | ❌ 全部硬编码 | `闭环事件 #0128`、`闭环事件 #0127` 是固定 JSX |
| 交付报告导出 | ❌ 占位 | `onClick={() => alert('已生成...')}` |
| 运行检测按钮 | ⚠️ 部分 | 调用 API，但 `catch` 中写死 `76.5%` 成功消息 |

> **审计结论**：MonitorPage 是纯展示型演示大屏，不含真实业务数据接通。

### 2.9 Placeholders.tsx — 占位页

**文件**：[Placeholders.tsx](file:///G:/BDE/GEO/geo_desktop/src/pages/Placeholders.tsx)（58 行）

导出 `CompanyPage`、`DeliveryPage`、`DetectionPage`、`SettingsPage` 四个占位组件。
当前 App.tsx 中部分页面已用真实组件替代，但 Placeholders 仍保留在代码中。

---

## 3. 数据层审计

### 3.1 SQLite Schema（27 张表）

后端 [storage.py](file:///G:/BDE/GEO/geo_mvp/storage.py) 定义了完整的 27 张业务表 + 索引 + 迁移策略。这是整个系统最成熟的部分：

| 领域 | 表名 | 状态 |
|------|------|------|
| 公司 | `companies`, `company_profiles`, `company_accounts`, `company_touchpoints`, `company_schedule_items` | ✅ 完整 |
| 项目 | `projects`, `strategy_snapshots`, `intake_payloads` | ✅ 完整 |
| 内容 | `brand_facts`, `keywords`, `channel_plans`, `article_tasks`, `article_versions`, `article_quality_checks` | ✅ 完整 |
| 发布 | `publish_tasks`, `publish_confirmations`, `publish_receipts` | ✅ 完整 |
| 检测 | `detection_tasks`, `detection_results` | ✅ 完整 |
| 交付 | `delivery_records`, `regeneration_runs` | ✅ 完整 |
| 配置 | `ai_providers`, `article_templates`, `media_platforms`, `detection_platforms`, `system_settings` | ✅ 完整 |
| 运维 | `job_runs`, `task_errors`, `task_state_events`, `setting_audit_logs` | ✅ 完整 |

### 3.2 前端数据模型（Zustand Store）

[useAppStore.ts](file:///G:/BDE/GEO/geo_desktop/src/store/useAppStore.ts)（888 行）是当前前端的单一数据中心：

**问题清单**：

1. **演示数据嵌入**：`DEMO_10_COMPANIES`（行 127-500）在 store 初始化时预填 10 家公司、每家公司的完整 workspace（关键词、品牌事实、检测结果等），总计约 400 行硬编码。
2. **`buildDemoCompanyWorkspace`**（行 330）：为每家 demo 公司生成完整的 `CompanyWorkspace`，包含虚构的 `keywords`、`brand_facts`、`article_tasks`、`publish_tasks`。
3. **API 失败时的 fallback**：`loadOverviewData` 在 `catch` 中不清空 demo 数据，导致 API 不可用时永远显示 demo 视图。
4. **无数据缓存失效**：`companyCache` 是全局 `Map`，不随 `dbPath` 切换而清空。
5. **`addCompany`** 和 **`updateCompany`** 仅操作内存数组，不调用后端 API。

### 3.3 API 通信层

[client.ts](file:///G:/BDE/GEO/geo_desktop/src/api/client.ts)：封装了 `fetch` 调用 `http://127.0.0.1:8787`（开发模式通过 Vite proxy）。

- 所有请求自动注入 `db_path` 参数
- 无认证头、无超时设置、无重试
- 无请求去重/debounce

---

## 4. 核心问题汇总

### 4.1 发行阻断级（必须首发前修复）

| # | 问题 | 影响 | 位置 |
|---|------|------|------|
| B1 | `DEMO_10_COMPANIES` 初始化为默认数据 | 用户无法区分真实数据和演示数据 | `useAppStore.ts:127-520` |
| B2 | `addCompany`/`updateCompany` 不调后端 | 前端新增/编辑公司不会持久化 | `useAppStore.ts` |
| B3 | Delivery/Detection/Pipeline/Monitor 是全局导航 | 不隶属任何公司，数据串台风险 | `App.tsx` 路由 |
| B4 | MonitorPage 全页硬编码 | 展示虚假业务指标 | `MonitorPage.tsx` |
| B5 | PipelinePage 策略选择不影响 API | 用户以为选了模板/模型，实际无效 | `PipelinePage.tsx` |
| B6 | Settings 模板管理不持久化 | 用户编辑的模板刷新即丢失 | `Settings.tsx` + store |
| B7 | Tauri 硬编码 Python 路径 | 其他机器上启动会失败 | `lib.rs:14-17` |
| B8 | KPI 硬编码数值 | 误导用户判断业务状态 | `Overview.tsx`, `MonitorPage.tsx` |

### 4.2 首发必须级（功能完整性）

| # | 问题 | 影响 |
|---|------|------|
| F1 | 公司详情页缺少编辑表单 | 不能在桌面端修改公司信息 |
| F2 | Settings 页缺少配置编辑入口 | 不能在桌面端管理 AI Key、媒介等 |
| F3 | 无 URL 路由 / 浏览器后退 | 用户导航体验差 |
| F4 | 无空状态引导 | 新安装后看到 demo 数据而非引导 |
| F5 | 检测证据链未渲染 | 后端已有截图/HTML/URL 字段，前端不展示 |
| F6 | 时间范围过滤不生效 | Overview 的 30/90/365 天 tab 是装饰 |
| F7 | API 调用无超时/重试 | 后端挂起时前端无反馈 |

### 4.3 优化级（首发后迭代）

| # | 问题 | 影响 |
|---|------|------|
| O1 | Zustand 单 store 888 行 | 维护困难，建议按领域拆分 |
| O2 | 无键盘快捷键 / Command Palette | 操作效率偏低 |
| O3 | 无国际化基础 | 中文硬编码，无法扩展 |
| O4 | 无暗色模式 | 已有 CSS 变量基础，可快速实现 |
| O5 | `Placeholders.tsx` 残留 | 死代码，增加包体积 |

---

## 5. 目标架构蓝图

### 5.1 导航重构：公司中心化

**现状**：7 个顶级导航项，其中 Delivery / Detection / Pipeline / Monitor 不隶属公司。
**目标**：只保留 3 个顶级导航 + 公司详情内的 4 个 Tab。

```
侧边栏导航：
├── 📊 总览 (Overview)          — 全局运营仪表盘
├── 🏢 公司 (Companies)         — 公司列表 → 公司详情
│   ├── 📋 策略知识库 Tab
│   ├── 🚀 执行管线 Tab
│   ├── 📈 检测监控 Tab
│   └── 📦 交付报告 Tab
└── ⚙️ 设置 (Settings)         — 系统配置
```

### 5.2 数据流重构

```
┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  用户操作     │ ──▶ │  API Client  │ ──▶ │  Python API  │
│  (React)     │     │  (fetch)    │     │  :8787       │
└──────────────┘     └─────────────┘     └──────┬───────┘
       ▲                                        │
       │              ┌─────────────┐           │
       └──────────── │  Zustand     │ ◀─────────┘
                      │  (缓存+UI态) │
                      └─────────────┘

原则：
1. Store 只缓存 API 返回的数据，不生成 demo 数据
2. 写操作必须先调 API 成功，再更新 Store
3. Store 按领域拆分为 4 个 slice
4. dbPath 切换时清空全部缓存
```

### 5.3 Store 拆分方案

| Slice | 职责 | 状态字段 |
|-------|------|----------|
| `useCompanyStore` | 公司列表、选中公司、公司详情 | `companies`, `selectedCompanyId`, `companyWorkspace` |
| `useProjectStore` | 项目数据、快照、交付 | `projectSnapshot`, `deliveryWorkspace`, `selectedProjectId` |
| `useSettingsStore` | 系统配置、模板 | `settingsData`, `dbPath`, `dbCandidates`, `templates` |
| `useSystemStore` | API 状态、错误队列、系统状态 | `apiReady`, `taskErrors`, `systemStatus` |

### 5.4 Tauri 集成增强

| 能力 | 方案 |
|------|------|
| Python 路径 | 使用 Tauri 的 `sidecar` 机制或读取环境变量 `GEO_PYTHON_PATH` |
| 文件选择 | 使用 `@tauri-apps/plugin-dialog` 替代手动输入路径 |
| 数据目录 | 使用 `@tauri-apps/api/path` 的 `appDataDir` 确定持久化目录 |
| 窗口标题 | 动态显示当前数据库名 + 当前公司名 |

---

## 6. 后端能力成熟度评估

### 6.1 已具备生产级能力

| 能力 | 证据 |
|------|------|
| 任务状态机 | `task_state_events` 表 + 发布/检测/报告的状态迁移 |
| 幂等保护 | `job_runs.idempotency_key` + 数据库抢占 |
| 结构化错误 | `task_errors` 表 + `GET/POST /api/task-errors` |
| 失败重试 | `POST /api/task-errors/retry-run` |
| 交付门禁 | `GET /api/delivery-gate`（基线 + 链接存活 + 无痕环境 + 检测结果 + 错误队列） |
| Schema 迁移 | `SCHEMA_MIGRATIONS` dict + `_migrate_table()` |
| 发布桥接 | `publish_bridge.py` 独立 HTTP 服务 :8797，路由匹配 + outbox + webhook 转发 |

### 6.2 需要前端接通的后端能力

| 后端 API | 前端现状 | 缺口 |
|----------|----------|------|
| `POST /api/companies` (创建/更新) | `addCompany` 只操作内存 | 需接通 |
| `POST /api/settings` (保存设置) | 无写入 UI | 需新建编辑表单 |
| `POST /api/settings/test-*` (连接测试) | 无测试按钮 | 需新增 |
| `POST /api/content/quality-check` | 无质检触发入口 | 需新增 |
| `POST /api/publish/submit-receipts` | 无回执提交入口 | 需新增 |
| `GET /api/task-state-events` | 无时间线展示 | 需新增 |
| `POST /api/task-errors/retry-run` | 无重试按钮（桌面端） | 需新增 |
| `POST /api/settings/verify-stealth` | 无验证按钮 | 需新增 |

---

## 7. 假设清单

以下为审计过程中因信息不足所做的合理假设：

| # | 假设 | 依据 |
|---|------|------|
| A1 | `geo_mvp/ui/` 目录下的 HTML 工作台是旧版 UI，桌面端已计划完全取代 | `geo_desktop` 和 `geo_mvp/ui` 共存，API 入口相同 |
| A2 | 飞书同步在首发时为可选能力，不做硬性依赖 | `FeishuSettings.from_env()` 使用环境变量，缺失时 API 报错但不崩溃 |
| A3 | Ollama（本地模型）在首发时为可选能力 | 健康检查中 Ollama 独立判断，不影响在线模型 |
| A4 | `publish_bridge.py` 的 outbox 模式是首发默认发布路径 | 无 webhook 路由时 fallback 到 outbox 目录写文件 |
| A5 | 首发版本为内部运营团队使用，不做多用户权限 | 用户明确声明"仅由本人或受控运营团队操作" |
| A6 | 数据库文件卸载时不删除，安装在 `%LOCALAPPDATA%` 或用户指定目录 | 用户明确要求"卸载不删数据" |
| A7 | `n8n` 编排在首发桌面端中不直接暴露 UI，作为后台可选集成 | `docs/local_n8n_workspace_guide.md` 存在但桌面端无 n8n 入口 |

---

*本文档为只读审计产出，未修改任何代码、配置或数据。*
