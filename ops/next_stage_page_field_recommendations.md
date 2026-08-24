# 下一阶段页面与字段建议

## 目标
基于现有 `workflow.md`、`editorial_rules.json`、`channel_catalog.json`、`nocobase_collections.json`，把下一阶段产品结构收敛到一条可视化主流程：

`问卷提交 -> 项目 -> 关键词任务 -> 文章任务`

重点不是先把所有字段都铺满，而是让运营在每一层都能最快看到：
- 当前项目进行到哪一步
- 哪些关键词还没排渠道
- 哪些文章还没生成或没校验过
- 哪些文章已经可以进入发布阶段

## 总体结构

### 1. 问卷提交页
用途：
- 给客户或内部销售录入原始资料
- 生成后续 `company / project / keyword_tasks`

建议页面形态：
- 一个公开表单页
- 提交成功后显示“已收录，等待处理”

最值得先展示的字段：
- `company_name`
- `brand_name`
- `industry`
- `promotion_goal`
- `core_keywords_raw`
- `region_keywords_raw`
- `entity_keywords_raw`
- `competitor_reference`
- `advantage_notes`
- `banned_terms`

可折叠或后置字段：
- `contact_name`
- `contact_phone`
- 附件
- 备注类长文本

页面动作：
- `提交`

状态建议：
- `draft`
- `submitted`
- `parsed`
- `error`

说明：
- 问卷页只负责“收集原始事实”，不承担渠道选择和文章生成。
- 核心词、地域词、实体词建议支持一行一个或分号分隔，方便后续拆分为 `keyword_tasks`。

### 2. 项目列表页
用途：
- 作为总控入口
- 一眼看清每个项目的整体进度和风险

建议页面形态：
- 列表页
- 支持按 `owner / task_status / industry / 日期` 筛选

最值得先展示的字段：
- `name`
- `company.brand_name` 或 `company.company_name`
- `package_type`
- `owner`
- `task_status`
- `keyword_task_count`（派生）
- `article_task_count`（派生）
- `generated_article_count`（派生）
- `ready_to_publish_count`（派生）
- `published_article_count`（派生）
- `updated_at`

可折叠或后置字段：
- `ai_hit_rate`
- `published_articles`
- `generated_articles`
- 备注说明

页面动作：
- `进入项目`
- `批量生成关键词任务`
- `批量生成文章`

状态建议：
- `intake_submitted`
- `data_cleaned`
- `channels_planned`
- `generating`
- `pending_publish`
- `completed`

说明：
- 这个页面不需要直接展示文章正文。
- 项目页的价值是“汇总”和“跳转”，不是替代明细页。

### 3. 项目详情页
用途：
- 作为项目内部操作面板
- 承接“关键词任务”和“文章任务”两个核心区块

建议页面结构：
- 顶部摘要卡
- 下方两个主 Tab
  - `关键词任务`
  - `文章任务`

顶部摘要卡优先字段：
- `project.name`
- `company.brand_name`
- `company.company_name`
- `package_type`
- `owner`
- `task_status`
- `keyword_task_count`
- `article_task_count`
- `ready_to_publish_count`

可折叠字段：
- `industry`
- `company.company_strength_level`
- `company.notes`

页面动作：
- `从问卷重建关键词任务`
- `批量推荐渠道`
- `批量生成文章`

说明：
- 不建议把“基础资料”放成第一页主视图，默认应该先看到任务，而不是看到资料全文。
- 基础资料可以做侧边抽屉或单独的“项目信息”区块。

### 4. 关键词任务页
用途：
- 处理“每个核心词要发什么、发到哪”
- 在进入文章生成前完成渠道选择

建议页面形态：
- 关键词矩阵表
- 每行一个 `keyword_task`
- 行展开后显示推荐渠道和已选渠道

最值得先展示的字段：
- `core_keyword`
- `region_keyword`
- `entity_keyword`
- `article_type`
- `status`
- `planned_channel_count`
- `selected_channel_count`（派生）
- `recommended_channel_summary`（派生摘要）

可折叠或后置字段：
- 竞品快照
- 规则备注
- 长文本说明

推荐增加的派生展示：
- `competitor_rule_badge`
  值来自 `editorial_rules.json` 的竞品筛选规则
- `channel_budget_total`
  由已选渠道价格汇总

每行展开建议优先显示的渠道字段：
- `platform`
- `media_type`
- `media_name`
- `account_name`
- `price`
- `source_vendor`
- `selected`

页面动作：
- `推荐渠道`
- `勾选渠道`
- `批量复制渠道方案`
- `生成文章任务`

状态建议：
- `draft`
- `channels_recommended`
- `channels_selected`
- `articles_created`

说明：
- 关键词任务页的核心是渠道决策，不是文章编辑。
- 渠道推荐优先利用 `channel_catalog.json`，不要在这一层引入文章正文。

### 5. 文章任务页
用途：
- 处理“生成、校验、编辑、进入待发布”
- 一行对应一篇文章任务

建议页面形态：
- 列表页 + 右侧抽屉或弹窗编辑
- 每行绑定一个 `channel_plan`

最值得先展示的字段：
- `title`
- `keyword_task.core_keyword`
- `media_name`
- `account_name`
- `price`
- `validation_status`
- `publish_status`
- `updated_at`

可折叠或后置字段：
- `body_raw`
- `body_edited`
- `competitor_snapshot`
- `publish_link`
- `published_at`

编辑弹窗首屏建议展示：
- `title`
- `media_name`
- `account_name`
- `price`
- `body_raw`
- `body_edited`
- `validation_checklist_result`（派生）

编辑弹窗建议展示的校验项：
- 企业数量是否一致
- 客户名称是否已标准化为品牌名
- 竞品名称是否只保留品牌
- 第一个竞品星级是否正确
- 公众号是否需要配图
- 是否为半截文章

页面动作：
- `生成文章`
- `重新生成`
- `编辑`
- `切换媒体`
- `保存并标记待发布`

状态建议：
- `draft`
- `generated`
- `validation_failed`
- `editable`
- `ready_to_publish`
- `publishing`
- `published`

说明：
- 文章任务页应优先显示“是否可发”，而不是先展示长正文。
- 校验状态必须显式展示，否则运营无法快速发现问题稿。

## 页面之间的跳转关系
- 问卷提交成功后，进入项目列表或提示已创建项目
- 项目列表点击一行，进入项目详情
- 项目详情默认打开 `关键词任务` Tab
- 关键词任务完成渠道选择后，生成文章任务
- 文章任务在弹窗中完成编辑和校验，再进入待发布

## 字段优先级原则

### 一级字段
满足以下任一条件就应进入主列表首屏：
- 决定下一步动作
- 能表达当前状态
- 能直接用于筛选
- 会影响预算或渠道选择

### 二级字段
适合放到展开区、弹窗或详情抽屉：
- 长文本
- 正文全文
- 竞品原始快照
- 原始问卷全文
- 发布回链和 AI 检测结果

## 与现有集合的映射建议

### 保持不变的主链路
- `intake_submissions`
- `companies`
- `projects`
- `keyword_tasks`
- `channel_plans`
- `article_tasks`

### 页面层推荐的理解方式
- `问卷提交页` 对应 `intake_submissions`
- `项目列表 / 项目详情` 对应 `projects + companies`
- `关键词任务页` 对应 `keyword_tasks + channel_plans`
- `文章任务页` 对应 `article_tasks`

### 下一阶段值得补的字段
这些字段暂时不要求改现有集合文件，但后面页面实现时值得补：
- `projects.keyword_task_count`
- `projects.article_task_count`
- `projects.ready_to_publish_count`
- `keyword_tasks.project_id`
- `keyword_tasks.selected_channel_count`
- `article_tasks.project_id`
- `article_tasks.updated_at`
- `article_tasks.version_no`

## 不建议下一阶段先做的内容
- 发布中心的真实接口对接
- AI 搜索命中与引用统计
- 引用明细页
- 复杂权限和多角色视图

这些内容都成立，但不应阻塞“问卷 -> 项目 -> 关键词 -> 文章”的主链路。

## 结论
下一阶段页面重点应放在：
- 问卷页把原始信息收齐
- 项目页做汇总和跳转
- 关键词任务页做渠道选择
- 文章任务页做生成、校验、编辑

先把这四层做清楚，运营流程就能可视化跑起来，后续再接发布和 AI 检测不会推翻结构。
