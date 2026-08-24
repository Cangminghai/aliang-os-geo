# GEO n8n 工作流

这个目录保留两类东西：

- 历史草稿
- 当前可运行的本地编排流程

## 当前推荐

现在默认推荐：

- `geo_local_step_orchestrator_v8.workflow.json`

这是按“流程铺开、节点可见、分支与回环直接画出来”的思路整理的版本。

如果你只想跑最短闭环，也还可以继续用：

- `geo_local_orchestrator_v6.workflow.json`
- `geo_local_step_orchestrator_v7.workflow.json`

`v6` 是紧凑版，`v7` 是展开直线版，`v8` 是带分支回环的业务版。

## 为什么现在推荐 `v8`

当前本机 `n8n` 的技术边界仍然是：

- 不适合稳定依赖 `executeCommand`
- Code 节点不适合直接 `require()` 本地模块

所以推荐方案始终是：

1. `geo_local_stack`
2. `geo_local_api`
3. `n8n HTTP Request`
4. `geo_mvp`

变化只在于：

- `v6` 把闭环压成较少节点
- `v7` 把主业务阶段铺开
- `v8` 把“达标交付 / 不达标补发 / 超轮次人工复核”铺成可见分支

也就是说：

- `n8n` 负责把流程展开
- 本地 API 负责单一能力节点
- SQLite 仍然是唯一真数据

## 文件说明

- `geo_campaign_skeleton_v1.workflow.json`
- `geo_campaign_skeleton_v1.sample-input.json`
- `geo_campaign_detailed_v2.workflow.json`
- `geo_campaign_detailed_v2.sample-input.json`
- `geo_local_orchestrator_v3.workflow.json`
- `geo_local_orchestrator_v3.sample-runtime.json`
- `geo_local_orchestrator_v4.workflow.json`
- `geo_local_orchestrator_v4.sample-runtime.json`
- `geo_local_orchestrator_v5.workflow.json`
- `geo_local_orchestrator_v5.sample-runtime.json`
- `geo_local_orchestrator_v6.workflow.json`
- `geo_local_orchestrator_v6.sample-runtime.json`
- `geo_local_step_orchestrator_v7.workflow.json`
- `geo_local_step_orchestrator_v7.sample-runtime.json`
- `geo_local_step_orchestrator_v8.workflow.json`
- `geo_local_step_orchestrator_v8.sample-runtime.json`
- `code_exec_probe.workflow.json`

## 各版本用途

- `v1`
  最早的 GEO 流程骨架。
- `v2`
  早期“上游演示公司 -> 我们 -> 检测回传”草图。
- `v3`
  第一版命令执行式本地编排尝试。
- `v4`
  过渡版本，仅作参考。
- `v5`
  早期可运行版本，只覆盖 campaign 生成和 package 同步。
- `v6`
  紧凑版可运行闭环。
- `v7`
  展开但仍偏直线的可运行闭环。
- `v8`
  当前推荐的分支回环版可运行闭环。
- `code_exec_probe`
  用来确认当前 n8n Code 节点限制的诊断工作流。

## `v8` 实际做什么

`v8` 把主线拆成这些节点：

1. `GET /health`
2. `POST /bootstrap-project`
3. `POST /build-brand-facts`
4. `POST /generate-keywords`
5. `POST /build-article-tasks`
6. `POST /run-local-campaign`
7. `POST /persist-campaign-package`
8. `POST /publish-pending-tasks`
9. `POST /run-detection-cycle`
10. `POST /build-branch-decision`
11. 进入 `deliver / retry / manual` 选择器
12. `deliver -> POST /build-delivery-report -> POST /sync-project-snapshot-to-feishu`
13. `retry -> POST /sync-project-snapshot-to-feishu -> POST /prepare-regeneration-bootstrap -> POST /run-local-campaign -> POST /persist-campaign-package -> POST /publish-pending-tasks -> POST /run-detection-cycle`
14. `manual -> POST /build-delivery-report(report_mode=manual_review) -> POST /sync-project-snapshot-to-feishu`

你在 n8n 里看到的是完整主干阶段，但业务逻辑仍然在本地 API 和 `geo_mvp` 里。

## 导入

推荐导入命令：

```cmd
./ops\import_n8n_workflow.cmd -Action import -ListAfterImport
```

导入脚本默认现在指向：

- `./n8n\geo_local_step_orchestrator_v8.workflow.json`

如果想手动导入指定文件：

```cmd
./ops\import_n8n_workflow.cmd -Action import -WorkflowPath ./n8n\geo_local_orchestrator_v6.workflow.json
```

## 如何运行 `v8`

1. 启动本地依赖栈：

```cmd
./ops\geo_local_stack.cmd -Action start
```

2. 启动本地 GEO API：

```cmd
./ops\geo_local_api.cmd -Action start
```

3. 导入并打开 `geo_local_step_orchestrator_v8`
4. 编辑 `1 运行参数`
5. 手动运行工作流

通常要改的字段：

- `inputMode`
- `intakePath`
- `feishuRecordId`
- `outputDir`
- `dbPath`
- `disableKeywordExpansion`
- `channelsPerKeyword`
- `maxArticleTasks`
- `maxRewriteRounds`
- `skipOllama`
- `failOnOllamaError`
- `detectionCheckpoint`
- `maxRetryRounds`
- `regenerationKeywordLimit`
- `regenerationChannelsPerKeyword`
- `allowManualLogin`
- `manualLoginTimeoutSeconds`
- `dryRunFeishuSync`

说明：

- 工作流名称、节点名称、说明文本尽量中文
- 接口路径、请求 JSON 字段、运行参数键名保持英文
- 这样做是为了不破坏当前接口契约

## `v6` / `v7` / `v8` 的区别

- `v6`
  适合先快速跑通最小闭环。
- `v7`
  适合你想把主业务阶段铺开，但暂时不关心回环分支的模式。
- `v8`
  适合你现在这种“每一步都铺出来，而且检测后要分叉回环”的模式。

如果后面你还想继续细拆，也建议继续按“业务阶段”拆，不要拆成函数级噪音节点。

## 哪些内容仍然不在 n8n 里

这些能力仍然在 `geo_mvp` 中实现：

- 文章生成
- 确定性质检
- SQLite 落库
- 发布任务执行
- 检测结果生成
- 补发任务生成
- 项目镜像同步

这是刻意这样设计的。`n8n` 只负责可视化编排，不重复实现 GEO 业务逻辑。

## 还没做的部分

- Cron 常驻调度
- `T+1 / T+3 / T+7` 独立定时分支
- 更细颗粒度的内容生成 / 审查 / 质检拆分
- 真实媒介平台发布 API
- 全量 6 平台真实检测适配器
- Excel / PDF 报告导出

这些要在当前本地链路稳定后再继续补。

