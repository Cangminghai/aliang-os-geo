# MVP 验证记录 2026-04-24

## 本轮目标

验证当前 GEO MVP 是否已经具备下面这条最小闭环：

1. 客户输入进入本地执行
2. 本地生成项目、品牌事实、核心词、文章任务
3. 本地落库 SQLite
4. 执行发布
5. 执行检测
6. 自动生成补发任务
7. 生成人工复核报告
8. 同步飞书三入口镜像

## 使用的验证模式

本轮验证不是生产模式，而是安全模式：

- `Ollama` 未运行，因此本轮使用 `--skip-ollama`
- `发布` 使用默认 `mock`
- `检测` 使用 `simulated`
- `飞书` 先做 dry-run，再做真实同步验证

这意味着：

- 本地闭环已验证
- 生产级真实媒介发布、真实全平台检测仍未完成

## 验证样例

输入样例：

- [min_mvp_demo.json](/G:/BDE/GEO/examples/min_mvp_demo.json)

本轮主要输出目录：

- [mvp_20260424_v2](/G:/BDE/GEO/output/mvp_20260424_v2)

关键项目：

- `project_id = proj_77e8d43434`
- `company_id = company_1b08a6b292d8`

## 验证结果

### 1. 本地 campaign 生成

执行结果文件：

- [run_local_campaign.json](/G:/BDE/GEO/output/mvp_20260424_v2/run_local_campaign.json)

结果：

- `keyword_count = 2`
- `article_task_count = 4`
- `publish_task_count = 4`
- `detection_task_count = 12`
- `SQLite` 真数据已落库
- 新增 `intake_payloads` 记录已写入

### 2. 发布执行

执行结果文件：

- [publish_pending.json](/G:/BDE/GEO/output/mvp_20260424_v2/publish_pending.json)

结果：

- 已处理 `4` 条发布任务
- 当前为 `mock` 发布
- 发布后项目状态推进到 `已发布待检测`

### 3. T+1 检测

执行结果文件：

- [detection_t1.json](/G:/BDE/GEO/output/mvp_20260424_v2/detection_t1.json)

结果：

- 已检测 `4` 条任务
- 自动生成 `2` 条补发任务
- 项目状态推进到 `待补发`

### 4. 分支判断

执行结果文件：

- [branch_decision.json](/G:/BDE/GEO/output/mvp_20260424_v2/branch_decision.json)

结果：

- 分支结果为 `retry`
- 未达标关键词数 `2`
- 项目补发轮次状态已写入 SQLite

### 5. 补发 bootstrap

执行结果文件：

- [regeneration_bootstrap.json](/G:/BDE/GEO/output/mvp_20260424_v2/regeneration_bootstrap.json)

结果：

- 已生成第 `1` 轮补发 bootstrap
- `regeneration_runs` 已写入 SQLite

### 6. 人工复核报告

执行结果文件：

- [manual_review_report.json](/G:/BDE/GEO/output/mvp_20260424_v2/manual_review_report.json)
- [manual_review_report_proj_77e8d43434_20260424085146.json](/G:/BDE/GEO/output/mvp_20260424_v2/campaign/reports/manual_review_report_proj_77e8d43434_20260424085146.json)
- [manual_review_report_proj_77e8d43434_20260424085146.md](/G:/BDE/GEO/output/mvp_20260424_v2/campaign/reports/manual_review_report_proj_77e8d43434_20260424085146.md)

结果：

- 报告文件已生成
- 报告路径和 `delivery_result=待人工复核` 已回写 SQLite

## SQLite 验证点

本轮新增并验证的持久化内容：

- `intake_payloads`
- `regeneration_runs`
- `projects.retry_round`
- `projects.last_branch_key`
- `projects.active_delivery_id`
- `delivery_records.report_json_path`
- `delivery_records.report_markdown_path`
- `delivery_records.delivery_result`

## 飞书验证点

### 已确认

1. `客户 / 发文 / 数据` 三入口表已存在
2. `企业主表 / 企业资料 / 发文总览 / 数据总览` 已有真实记录
3. 通过真实写回后，至少以下关联已经可见：
   - `企业资料 -> 企业主表`
   - `发文总览 -> 项目`
   - `发文总览 -> 文章任务`
   - `发文总览 -> 发布任务`
   - `数据总览 -> 项目`
   - `数据总览 -> 检测任务`
   - `数据总览 -> 检测结果`
   - `数据总览 -> 交付`

### 进一步确认

后续又完成了两项补充验证：

1. 真实飞书同步经过缓存优化后已能完成整包写回
2. 本地 `Ollama` 已拉起，并完成了一轮非 `skip-ollama` 的真实文章生成验证

对应结果：

- 真实飞书同步结果：
  - [sync_project_snapshot_actual_v3.json](/G:/BDE/GEO/output/mvp_20260424_v2/sync_project_snapshot_actual_v3.json)
- 快速总览同步结果：
  - [sync_project_snapshot_overview_actual.json](/G:/BDE/GEO/output/mvp_20260424_v2/sync_project_snapshot_overview_actual.json)
- 非 `skip-ollama` 生成结果：
  - [run_local_campaign.json](/G:/BDE/GEO/output/mvp_20260424_v3/run_local_campaign.json)

补充说明：

- 本地模型链 `qwen2.5:7b + qwen2.5:3b` 已成功参与文章生成
- 飞书三入口的“总览 -> 细表”关系对于新项目已能真实下钻
- `sync_scope=overview` 已可用于日常远程看板同步，明显快于全量细表同步

### 仍需优化

- `sync-project-snapshot-to-feishu` 的真实全量同步仍偏慢
- 关联字段刚补成真实 `record_id` 写入，但还需要继续优化同步性能
- `company_accounts` 目前仍没有有效业务数据写入

## 当前结论

到 2026-04-24 这一轮，系统已经达到：

- `本地生成 -> 发布 -> 检测 -> 自动补发 -> 报告留存` 的可跑 MVP
- `飞书三入口镜像` 已基本成形

还没达到：

- 真实媒介发布生产模式
- 真实全平台检测生产模式
- 高性能、稳定的全量飞书同步

## 2026-04-26 补充验证

### NVIDIA 文章生成已接入

当前文章生成位置已切换为：

- `GEO_DRAFT_MODE=openai-compatible`
- `GEO_DRAFT_VENDOR=nvidia-build`
- `GEO_DRAFT_LLM_BASE_URL=https://integrate.api.nvidia.com/v1`
- `GEO_DRAFT_LLM_MODEL=minimaxai/minimax-m2.7`

并保留：

- 本地 `Ollama` 负责审稿
- NVIDIA 超时或异常时，自动回落 `Ollama` 兜底

### 实测结果

验证目录：

- [mvp_20260426_nvidia](/G:/BDE/GEO/output/mvp_20260426_nvidia)
- [mvp_20260426_nvidia_fallback](/G:/BDE/GEO/output/mvp_20260426_nvidia_fallback)

关键结果：

- 第一次短超时配置下，NVIDIA `MiniMax M2.7` 出现超时
- 调整超时并保留本地兜底后，已获得一次真实 NVIDIA 生成结果

对应输出：

- [run_local_campaign.json](/G:/BDE/GEO/output/mvp_20260426_nvidia_fallback/run_local_campaign.json)

从结果中已确认：

- `writer_mode = openai-compatible`
- `writer_vendor = nvidia-build`
- `writer_model = nvidia-build`
- 说明文章生成链路已实际走 NVIDIA

### 当前判断

- NVIDIA 这条线路已经能用
- 但响应速度偏慢，不适合现在就把并发拉到 `10`
- 当前更稳的做法是：
  - `NVIDIA 作为主生成器`
  - `Ollama 作为自动兜底`
  - 单轮 `1~2` 篇先跑稳
