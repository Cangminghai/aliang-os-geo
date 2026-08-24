# GEO MVP V1

## 目标

第一版不做独立前端，不做复杂审批，不做多团队协作。

只做：

1. 客户导入
2. 项目初始化
3. 核心词展开
4. 文章任务占位
5. 检测任务占位
6. 飞书写回接口骨架

## 当前保留资产

- `ops/editorial_rules.json`
  写稿与质检规则
- `ops/channel_catalog.json`
  渠道与价格参考
- `ops/workflow.md`
  旧流程总结，可继续拆成动作节点
- `n8n/*.workflow.json`
  现有流程草图

## 当前不作为主线的内容

- `legacy/geo_insight_studio/`
  旧网页抓取试验
- `nocobase-geo/`
  可参考，但当前不继续在上面迭代

## MVP 代码结构

- `geo_mvp/config.py`
  环境变量和表 ID 配置
- `geo_mvp/models.py`
  导入记录、项目、品牌事实、核心词、文章任务、检测任务模型
- `geo_mvp/bootstrap.py`
  从客户导入记录生成第一批业务骨架
- `geo_mvp/pipeline.py`
  本地一体化执行包生成器，负责渠道规划、草稿生成、质检和发布/检测队列
- `geo_mvp/services/feishu.py`
  飞书多维表格适配层骨架
- `geo_mvp/services/ollama.py`
  本地 Ollama 适配层
- `geo_mvp/cli.py`
  本地预览入口
- `ops/geo_local_stack.ps1`
  本地 GEO 栈统一检查与启动入口
- `n8n/geo_local_orchestrator_v3.workflow.json`
  直接编排本地主控的 n8n v3 工作流

## 当前边界

### 先做

- 用规则稳定生成项目结构
- 把飞书真实字段 ID 固定下来
- 把飞书写回协议固定
- 把飞书客户导入总表读取入口接进来

### 暂不做

- 真正的文章生成
- 真正的媒介发文
- 真正的 AI 平台检测
- 自动修复循环
- 可视化客户端

## 下一阶段建议

### 阶段 1

- 飞书表结构继续清理显示名，但本地程序先按字段 ID 工作
- 把项目、核心词、文章任务、检测任务的真实字段映射接入
- 先跑通安全字段子集写回，再逐步补单选/多选/日期字段
- 从飞书客户导入总表拉 1 条记录，直接完成 bootstrap 与写回

## 当前新增闭环

1. 用 `list-intake-records` 列出客户导入总表中的记录摘要
2. 用 `bootstrap-preview-from-feishu-record --record-id ...` 预览规范化后的 intake 与 bundle
3. 用 `bootstrap-sync-from-feishu-record --record-id ... --dry-run` 预览待写入 payload
4. 用 `bootstrap-sync-from-feishu-record --record-id ... --mark-intake-converted` 执行真实写回，并把原导入记录标记为已转项目

## 当前新增本地执行链

1. 用 `ollama-health` 检查本地模型服务是否可用
2. 用 `run-local-campaign` 或 `run-local-campaign-from-feishu-record` 生成本地执行包
3. 执行包里至少包含 drafts、publish_queue、detection_queue、delivery_packet
4. 在 Ollama 不可用时，可用 `--skip-ollama` 先跑通结构，再补模型调用
5. 用 `sync-campaign-drafts-to-feishu --dry-run` 验证草稿回填飞书文章任务表的字段映射

### 阶段 2

- 接 `Ollama`
- 根据 `品牌事实 + 核心词 + 模板` 生成文章初稿

### 阶段 3

- 接媒介平台接口
- 接检测执行器
- 补发循环
