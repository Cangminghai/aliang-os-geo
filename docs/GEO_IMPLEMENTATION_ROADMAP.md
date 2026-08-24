# 阿良OS-GEO 实施路线图

日期：2026-07-25
前置文档：`GEO_RELEASE_AUDIT_AND_BLUEPRINT.md` + `GEO_PAGE_AND_FLOW_SPEC.md`

---

## 0. 总览

本路线图将审计发现转化为分阶段的实施计划。每个阶段有明确的"完成标准"和"验收方式"。

**阶段划分逻辑**：

```
Phase 0: 扫雷 ──▶ Phase 1: 骨架 ──▶ Phase 2: 接通 ──▶ Phase 3: 收敛 ──▶ Phase 4: 发行
(2 天)            (3 天)             (5 天)             (3 天)             (2 天)
```

总计约 **15 个工作日**，适合 1 名全栈开发 + 评审配合。

---

## Phase 0: 扫雷（约 2 天）

**目标**: 移除所有发行阻断级问题，让代码库处于可安全迭代的状态。

### 0.1 移除演示数据

| 任务 | 文件 | 动作 |
|------|------|------|
| 删除 `DEMO_10_COMPANIES` | `useAppStore.ts:127-500` | 删除整个常量和 `buildDemoCompanyWorkspace` 函数 |
| Store 初始值改为空 | `useAppStore.ts:520` | `companyItems: []` |
| 清空 `companyCache` 初始化 | `useAppStore.ts:513-515` | 删除 `forEach` 预填逻辑 |
| `loadOverviewData` catch 中不回退 demo | `useAppStore.ts` | catch 中设置 `error` 状态，不设置 `companyItems` |

### 0.2 修复前端写操作

| 任务 | 文件 | 动作 |
|------|------|------|
| `addCompany` 调用 `POST /api/companies` | `useAppStore.ts` | API 成功后再 push 到 `companyItems` |
| `updateCompany` 调用 `POST /api/companies` | `useAppStore.ts` | API 成功后再 patch 内存数据 |
| `updateTemplate` 调用 `POST /api/settings` | `useAppStore.ts` | 写入 section=templates |
| `addTemplate` 调用 `POST /api/settings` | `useAppStore.ts` | 写入 section=templates |

### 0.3 修复 Tauri Python 路径

| 任务 | 文件 | 动作 |
|------|------|------|
| 移除硬编码用户路径 | `lib.rs:14-17` | 改为 `which("python")` 或读取 `GEO_PYTHON_PATH` 环境变量 |
| 添加 `python3.exe` 候选 | `lib.rs` | Windows 上 Python 3.13+ 可能注册为 `python3` |

### 0.4 去除硬编码 KPI

| 任务 | 文件 | 动作 |
|------|------|------|
| Overview KPI 从 API 计算 | `Overview.tsx` | 从 `companyItems` 动态计算均值 |
| MonitorPage 移除所有硬编码 | `MonitorPage.tsx` | 整页重构或标记为 WIP |
| PipelinePage 质检分数从数据取 | `PipelinePage.tsx` | 从 `article_tasks[].review_json` 取值 |

### 0.5 `catch` 静默成功问题

| 任务 | 涉及文件 | 动作 |
|------|----------|------|
| 所有 `catch` 块改为显示错误 | `MonitorPage.tsx`, `PipelinePage.tsx` | 移除 catch 中的假成功消息，改为 `setError(e.message)` |

#### 完成标准

- [ ] Store 初始化后 `companyItems` 为空数组
- [ ] 无任何 `DEMO_` 前缀常量
- [ ] `addCompany`/`updateCompany` 成功调用后端 API
- [ ] Tauri 不含个人用户名路径
- [ ] 所有 KPI 值来源于 API 或动态计算
- [ ] 所有 `catch` 块显示真实错误

---

## Phase 1: 骨架（约 3 天）

**目标**: 重构导航为公司中心化架构，建立路由系统和 Store 拆分。

### 1.1 引入 React Router

| 任务 | 动作 |
|------|------|
| 安装 `react-router-dom` | `pnpm add react-router-dom` |
| 创建路由配置 | `src/router.tsx`，定义 `/overview`、`/companies`、`/companies/:companyId`、`/settings` |
| 改造 `App.tsx` | 从手动 switch 改为 `<RouterProvider>` |
| 创建布局组件 | `src/layouts/MainLayout.tsx` 包含侧边栏 + 主区域 |

### 1.2 侧边栏导航

| 任务 | 动作 |
|------|------|
| 创建 `Sidebar.tsx` | 三个入口：总览、公司、设置 |
| 底部状态区 | 显示当前 `dbPath` 文件名 + API 健康状态 |
| 高亮当前路由 | 使用 `useLocation()` 匹配 |

### 1.3 公司详情 Tab 架构

| 任务 | 动作 |
|------|------|
| 创建 `CompanyDetail.tsx` | 顶部公司信息 + 4 个 Tab |
| 创建 Tab 路由 | `/companies/:companyId/strategy|pipeline|detection|delivery` |
| 迁移 `StrategyPage` | 内容移入 `tabs/StrategyTab.tsx`，移除左栏公司列表（已在列表页） |
| 迁移 `PipelinePage` | 内容移入 `tabs/PipelineTab.tsx`，移除全局公司选择 |
| 迁移 `Detection` | 内容移入 `tabs/DetectionTab.tsx` |
| 迁移 `Delivery` | 内容移入 `tabs/DeliveryTab.tsx` |

### 1.4 Store 拆分

| 任务 | 动作 |
|------|------|
| 创建 `useCompanyStore.ts` | 公司列表、选中公司、`addCompany`/`updateCompany` |
| 创建 `useProjectStore.ts` | 项目快照、交付工作区 |
| 创建 `useSettingsStore.ts` | 设置数据、dbPath、模板 |
| 创建 `useSystemStore.ts` | apiReady、taskErrors、systemStatus |
| 保留 `useAppStore.ts` 为轻量聚合 | 导出各 slice 的 selector |

### 1.5 空状态组件

| 任务 | 动作 |
|------|------|
| 创建 `EmptyState.tsx` | 通用空状态组件（图标 + 标题 + 描述 + 操作按钮） |
| 公司列表空状态 | "还没有客户公司" + "新增公司" 按钮 |
| 策略知识库空状态 | "还没有品牌事实" + "录入公司信息" 按钮 |

#### 完成标准

- [ ] 所有页面通过 URL 路由可直接访问
- [ ] 浏览器前进/后退正常工作
- [ ] 侧边栏只有 3 个顶级入口
- [ ] 公司详情页包含 4 个 Tab
- [ ] Store 拆分为 4 个独立 slice
- [ ] 新安装时看到空状态引导，不看到 demo 数据

---

## Phase 2: 接通（约 5 天）

**目标**: 将所有后端已有 API 接通到前端 UI，实现端到端的真实数据流。

### 2.1 公司管理 CRUD

| 任务 | 优先级 | API |
|------|--------|-----|
| 新增公司弹窗 | P0 | `POST /api/companies` |
| 编辑公司表单 | P0 | `POST /api/companies` (含 company_id) |
| 品牌事实 CRUD | P0 | `POST /api/companies` (含 brand_facts) |
| 核心词 CRUD | P1 | `POST /api/companies` (含 keywords) |
| 禁用说法 CRUD | P1 | `POST /api/companies` |
| JSON 导入公司 | P2 | Tauri 文件对话框 + `POST /api/companies` |

### 2.2 执行管线接通

| 任务 | 优先级 | API |
|------|--------|-----|
| 模板选择器读取后端模板 | P0 | `GET /api/settings` → `article_templates` |
| 模型选择器读取后端配置 | P0 | `GET /api/settings` → `ai_providers` |
| 启动流水线 | P0 | `POST /api/content/run-local-campaign` |
| 质检结果展示 | P1 | 从 `project-snapshot` 中读取 `article_quality_checks` |
| 发布确认流程 | P1 | `POST /api/publish/run-tasks` |
| 发布回执提交 | P1 | `POST /api/publish/submit-receipts` |

### 2.3 检测监控接通

| 任务 | 优先级 | API |
|------|--------|-----|
| 检测会话列表 | P0 | `GET /api/exposure-sessions` |
| 运行检测 | P0 | `POST /api/exposure-sessions/detect` |
| 检测结果详情 | P0 | 展开渲染 `response_summary`, `source_quote`, `source_url` |
| 证据链展示 | P1 | 渲染 `screenshot_path`, `share_url`, `reply_html` |
| 平台交叉矩阵 | P2 | 前端聚合检测结果按平台分组 |

### 2.4 交付报告接通

| 任务 | 优先级 | API |
|------|--------|-----|
| 计分卡渲染 | P0 | `GET /api/delivery-workspace` → `scorecard` |
| 交付门禁展示 | P0 | `GET /api/delivery-workspace` → `delivery_gate` |
| 运行检测 / 分支判断 / 报告生成 | P0 | 已有 API |
| 补发编排 | P1 | `POST /api/regeneration/prepare-bootstrap` |
| 验证无痕环境 | P1 | `POST /api/settings/verify-stealth` |
| 低曝光词列表 | P0 | `GET /api/delivery-workspace` → `low_exposure_keywords` |

### 2.5 设置页写入能力

| 任务 | 优先级 | API |
|------|--------|-----|
| AI 模型编辑弹窗 | P0 | `POST /api/settings` section=ai |
| 媒介平台编辑弹窗 | P1 | `POST /api/settings` section=media |
| 连接测试按钮 | P0 | `POST /api/settings/test-ai`, `test-media-platform`, `test-feishu` |
| 模板 CRUD 持久化 | P0 | `POST /api/settings` section=templates |
| 检测平台启用/禁用 | P1 | `POST /api/settings` section=detection |
| 阈值编辑 | P2 | `POST /api/settings` section=thresholds |
| 飞书配置 | P2 | `POST /api/settings` section=feishu |

### 2.6 API 客户端增强

| 任务 | 优先级 | 动作 |
|------|--------|------|
| 请求超时 | P0 | `AbortController` + 15 秒超时 |
| 自动重试 | P1 | 网络错误最多重试 2 次 |
| Loading 状态标准化 | P0 | 每个 API 调用自动设置/清除 loading |
| 全局错误 toast | P0 | API 失败时底部弹出错误通知 |
| dbPath 切换时清缓存 | P0 | `setDbPath` 时清空所有 Store slice |

#### 完成标准

- [ ] 可从空数据库开始，通过 UI 创建公司、录入品牌事实、生成文章
- [ ] 可从 UI 运行检测、查看结果、生成交付报告
- [ ] Settings 页可编辑并持久化 AI 模型配置
- [ ] 所有后端已有 API 均有对应的前端调用入口
- [ ] API 失败时有明确的用户反馈

---

## Phase 3: 收敛（约 3 天）

**目标**: 打磨交互细节，处理边界情况，提升产品完成度。

### 3.1 风险队列优化

| 任务 | 动作 |
|------|------|
| 风险项分类图标 | 发布失败 / 检测失败 / 质检失败用不同图标 |
| 一键重试 | 发布失败、检测失败的重试按钮 → `POST /api/task-errors/retry-run` |
| 跳转到源公司 | 风险项包含 `company_id`，可链接到公司详情 |

### 3.2 任务状态时间线

| 任务 | 动作 |
|------|------|
| 创建 `TaskTimeline.tsx` | 从 `GET /api/task-state-events` 渲染垂直时间线 |
| 嵌入公司详情 | 作为侧边抽屉或 Tab 内折叠面板 |

### 3.3 确认对话框

| 场景 | 触发 |
|------|------|
| 批量发布 | 发布任务 > 5 篇时 |
| 删除公司（如有） | 任何删除操作 |
| 切换数据库 | `setDbPath` 变更时 |
| 生成交付报告 | 门禁有 warning 时 |

### 3.4 键盘快捷键

| 快捷键 | 动作 |
|--------|------|
| `Ctrl+K` | 打开命令面板（搜索公司/跳转页面） |
| `Ctrl+N` | 新增公司 |
| `Escape` | 关闭弹窗/抽屉 |

### 3.5 移除死代码

| 文件 | 动作 |
|------|------|
| `Placeholders.tsx` | 删除 |
| `MonitorPage.tsx` | 如未重构，删除或标记为 WIP |
| `BUILTIN_DELIVERY_TEMPLATES` | 如已从后端加载，删除前端硬编码 |

#### 完成标准

- [ ] 风险队列可一键重试并跳转源公司
- [ ] 关键操作有确认对话框
- [ ] `Ctrl+K` 命令面板可用
- [ ] 无死代码和占位组件残留

---

## Phase 4: 发行（约 2 天）

**目标**: 准备安装包和发行文档。

### 4.1 Tauri 打包

| 任务 | 动作 |
|------|------|
| 更新 `tauri.conf.json` | 版本号 → `0.2.0`，标题 → `阿良OS-GEO` |
| 图标替换 | 使用正式品牌图标 |
| Windows 安装包 | `pnpm tauri build`（生成 `.msi` 或 `.exe`） |
| 签名（可选） | Windows 代码签名证书 |

### 4.2 首次运行引导

| 任务 | 动作 |
|------|------|
| 数据库初始化检测 | 首次启动检测 `geo_mvp.sqlite` 是否存在 |
| Python 环境检测 | 检测 Python 可用性，不可用时提示手动启动 API |
| 设置向导（可选） | 引导配置 AI 模型 Key、数据库路径 |

### 4.3 文档

| 文档 | 内容 |
|------|------|
| `README.md` 更新 | 安装步骤、首次运行、技术栈说明 |
| `CHANGELOG.md` | v0.2.0 变更记录 |
| `ops/` 脚本更新 | smoke test 适配新架构 |

### 4.4 发行前审计

| 检查项 | 方式 |
|--------|------|
| 无硬编码演示数据 | `grep -r "DEMO_" src/` 返回空 |
| 无个人路径 | `grep -r "luoveau" .` 返回空 |
| 无真实密钥 | `ops/geo_release_audit.cmd -SourceOnly` |
| 空库冒烟 | 空 SQLite 启动后全部流程可跑通 |
| 包体积 | Windows .msi < 50MB |

#### 完成标准

- [ ] 生成可安装的 `.msi` 文件
- [ ] 新机器安装后可完成端到端业务闭环
- [ ] 发行审计全部通过
- [ ] README 文档完整

---

## 优先级矩阵

### 按业务价值排序

| 排名 | 能力 | Phase | 理由 |
|------|------|-------|------|
| 1 | 移除 demo 数据，空状态引导 | 0 | 不做则产品不可信 |
| 2 | 公司 CRUD 接通后端 | 0+2 | 核心数据入口 |
| 3 | 导航重构为公司中心化 | 1 | 数据串台是首要风险 |
| 4 | 执行管线接通真实 API | 2 | 核心业务闭环 |
| 5 | 检测结果展示证据链 | 2 | 交付可信度的基石 |
| 6 | 设置页写入能力 | 2 | 运营自助配置 |
| 7 | 风险队列重试 | 3 | 运维效率 |
| 8 | 键盘快捷键 | 3 | 操作效率提升 |
| 9 | Tauri 打包 | 4 | 分发能力 |
| 10 | 暗色模式 | 后续 | 体验优化 |

### 依赖关系

```mermaid
flowchart TD
    P0_1["0.1 移除 demo 数据"] --> P1_1["1.1 引入 Router"]
    P0_2["0.2 修复写操作"] --> P2_1["2.1 公司 CRUD"]
    P0_3["0.3 修复 Tauri 路径"] --> P4_1["4.1 Tauri 打包"]
    P0_4["0.4 去除硬编码 KPI"] --> P2_3["2.3 检测接通"]
    
    P1_1 --> P1_2["1.2 侧边栏"]
    P1_1 --> P1_3["1.3 Tab 架构"]
    P1_3 --> P2_2["2.2 管线接通"]
    P1_3 --> P2_3
    P1_3 --> P2_4["2.4 交付接通"]
    P1_4["1.4 Store 拆分"] --> P2_6["2.6 API 增强"]
    
    P2_1 --> P3_1["3.1 风险队列"]
    P2_3 --> P3_2["3.2 任务时间线"]
    
    P3_1 --> P4_4["4.4 发行审计"]
    P3_5["3.5 移除死代码"] --> P4_4
```

---

## 技术约束

| 约束 | 说明 |
|------|------|
| 不引入新后端框架 | Python `ThreadingHTTPServer` 继续使用，不换 FastAPI |
| 不拆分数据库 | SQLite 单文件继续使用 |
| 不引入新状态管理库 | Zustand 继续使用，仅拆分 slice |
| 不引入 CSS 框架 | 继续使用 Vanilla CSS + CSS 变量，不引入 Tailwind |
| 不做多用户权限 | 单机运营，不做登录/鉴权 |
| 不做多语言 | 继续中文，不做 i18n |
| Python API 保持兼容 | 新增 API 参数为可选，不破坏现有调用 |

---

## 风险清单

| 风险 | 影响 | 缓解 |
|------|------|------|
| Tauri v2 打包与 Python sidecar 集成 | Python 不在 PATH 时桌面端启动失败 | Phase 4 增加 Python 检测逻辑 + 用户提示 |
| Store 拆分引入回归 | 数据加载逻辑可能遗漏 | Phase 1 完成后做全流程回归测试 |
| 后端 API 参数变化 | 前端传参与后端预期不匹配 | 保持后端 API 向后兼容，新参数全部可选 |
| 证据截图本地路径 | 检测截图路径在不同机器上不同 | 使用相对路径或 Tauri `convertFileSrc` |

---

*本路线图为实施指导文档，需根据实际开发进度调整。阶段间的天数估算基于 1 名全栈开发的工作量。*
