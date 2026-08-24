# AIGEO 参考资产接入记录

日期：2026-04-26

## 本次目标

把 `output/aigeo_archive_20260426` 里抓到的小冰 GEO 后台信息，整理成我们自建本地 GEO 系统可复用的参考资产，而不是继续散落在抓包目录中。

## 已落地文件

- `ops/template_catalog.json`
  - 外部模板分类到内部模板的映射层。
- `ops/action_shapes.json`
  - 发布、重试、人工复核三类动作的参考形态。
- `ops/aigeo_reference_assets.json`
  - 抓包结果的结构化摘要，包括字段、状态维度、词槽类型、分类样本、已知缺口。
- `ops/channel_catalog.json`
  - 新增 `channel_registry` 与 `channel_mappings`，补入小冰样本里的渠道别名和内部落点。
- `ops/editorial_rules.json`
  - 新增 `asset_bindings`，把规则层和资产层绑定起来。

## 已改代码

- `geo_mvp/services/assets.py`
  - 运行时现在会加载 `template_catalog`、`action_shapes`、`aigeo_reference_assets`。
- `geo_mvp/services/article_templates.py`
  - 新增外部模板分类与别名归一化逻辑。
- `geo_mvp/pipeline.py`
  - 渠道扁平化现在会读 `channel_registry`。
  - 输出的 `campaign_package.json` 增加 `reference_assets` 摘要，便于排查运行时到底用了哪套参考资产。
- `geo_mvp/services/publisher.py`
  - 发布器现在会解析 `channel_mappings`、`channel_registry`、`action_shapes`。
  - 每次发布会生成统一适配器请求体，并把 `action_shape_id / resolved_channel_id / resolved_platform_id` 写回发布痕迹。
- `geo_mvp/storage.py`
  - `publish_pending_tasks` 的处理结果现在会把动作形态和归一化渠道信息带回输出。
- `geo_mvp/local_api.py`
  - 发布阶段会写出 `n8n_stages/09_publish_pending_tasks.json`，便于回看一次具体发了什么。
- `geo_mvp/publish_bridge.py`
  - 新增本地发布桥服务。
  - 可把统一发布请求先写到 outbox，或按规则转发给真实供应商 webhook。
- `ops/publish_bridge_routes.example.json`
  - 发布桥规则样例。
- `ops/geo_publish_bridge.ps1` / `ops/geo_publish_bridge.cmd`
  - 发布桥启动入口。
- `geo_mvp/services/publish_vendor_adapters.py`
  - 统一请求体到供应商目标 payload 的映射层。
- `geo_mvp/publish_vendor_simulator.py`
  - 本地供应商模拟器，可验证发布桥 forward 路由。
- `n8n/geo_local_step_orchestrator_v8.sample-runtime.json`
  - 增加 `referenceAssets` 路径配置。
- `n8n/geo_local_step_orchestrator_v8.workflow.json`
  - 默认运行参数增加 `referenceAssets` 路径配置。

## 这次没有做的事情

- 没有直连小冰接口。
- 没有把小冰后台的发布动作接进生产流程。
- 没有把 `company_info_detail` 当作有效资产，因为当前抓到的是 HTML 壳页，不是 JSON 结构。

## 下一步建议

1. 把第三方发文平台适配器统一成一个本地 `publish adapter`，让 `action_shapes.json` 真正驱动发布动作。
2. 在导入客户资料时，允许传入外部模板分类或外部渠道名，验证 `template_catalog.json` 和 `channel_mappings` 的归一化是否符合预期。
3. 继续补渠道映射，尤其是媒介盒子 / 媒介比价的账号和价格数据，把 `channel_registry` 从“参考集”推进到“可投放集”。
4. 当你开始接真实发文接口时，优先让第三方接口接收 `request_payload` 里的统一适配器结构，而不是重新设计一套发布入参。
5. 先用发布桥的 `outbox` 模式吃掉真实业务流，再逐条把媒介盒子 / 媒介比价的路由从 `outbox` 改成 `forward`。
