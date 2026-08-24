# NocoBase 版 GEO 系统蓝图

## 为什么选 NocoBase

这套业务不是单纯表格，而是：

1. 外部客户填表
2. 自动入库
3. 内部按公司管理
4. 每个核心词选渠道
5. 一键生成文章
6. 在弹窗里编辑文章和切换媒体
7. 最后点发布，对接第三方接口

NocoBase 更适合做这类“数据 + 页面 + 动作 + 工作流”的内部业务系统。

## 最小可用闭环

### 阶段 1
- 客户问卷提交
- 自动创建项目和公司记录
- 每个公司进入独立详情页
- 核心词维度选择渠道
- 一键生成文章
- 文章进入编辑弹窗，可换媒体、换账号、改标题、改正文
- 文章进入待发布队列

### 阶段 2
- 对接第三方发布接口
- 一键发布
- 回填返链、发布时间、状态

### 阶段 3
- 跑 AI 搜索检测
- 统计引用新闻数、命中目标公司数、成功率

## 页面结构

### 1. 客户问卷页
路由建议：`/public/intake`

作用：
- 给客户填写基础资料
- 支持附件上传
- 支持多核心词、多地域词

字段：
- 客户公司名
- 对外品牌名
- 联系人
- 联系方式
- 所属行业
- 宣传目标
- 核心词列表
- 地域词列表
- 实体词列表
- 客户优势
- 禁用词 / 不能写内容
- 参考竞品
- 备注
- 附件

提交结果：
- 创建 `问卷提交`
- 自动触发工作流

### 2. 项目总表页
路由建议：`/admin/projects`

作用：
- 看所有项目进度
- 相当于你现在看到的总控 Excel

显示列：
- 项目名称
- 客户公司名
- 品牌名
- 行业
- 核心词数量
- 文章任务数
- 待生成数
- 待发布数
- 已发布数
- AI 命中率
- 最新更新时间
- 项目状态

动作：
- 导入附件
- 查看公司详情
- 批量生成文章
- 批量进入待发布

### 3. 公司详情页
路由建议：`/admin/companies/:id`

作用：
- 一家公司一个主页面
- 这里是整个业务的主操作页

页面分区：

#### 顶部信息卡
- 客户公司名
- 品牌名
- 套餐类型
- 当前状态
- 负责人
- 资料完整度

#### Tab 1：基础资料
- 客户提交原始资料
- 品牌名标准化结果
- 核心词 / 地域词 / 实体词
- 附件列表

#### Tab 2：核心词矩阵
- 一行一个核心词
- 可选择：
  - 文章类型
  - 竞品集
  - 推荐渠道
  - 预估文章数

动作：
- 生成任务
- 复制渠道方案
- 批量设置平台

#### Tab 3：文章管理
- 一行一篇文章任务
- 表格列：
  - 核心词
  - 平台
  - 账号/媒体
  - 价格
  - 标题
  - 文章类型
  - 使用竞品
  - 状态
  - 返链
  - 发布时间
  - 操作

动作：
- 生成文章
- 编辑
- 重新生成
- 切换媒体
- 进入发布

#### Tab 4：AI 检测
- AI 搜索返回结果
- 是否命中目标公司
- 引用了多少条新闻
- 命中的新闻里是否带目标公司
- 成功率趋势

### 4. 文章编辑弹窗
作用：
- 对应你截图里的编辑文章弹窗

区域布局：
- 顶部：媒体选择框、账号选择框、价格、文章类型
- 中间：左原文，右编辑稿
- 底部：取消 / 保存 / 重新生成 / 进入待发布

校验提示区：
- 企业数量是否一致
- 客户名称是否标准化
- 第一个竞品星级是否为 `★★★★☆`
- 是否需要图片
- 是否半截文章

### 5. 发布中心
路由建议：`/admin/publish`

作用：
- 集中看“待发布”的文章
- 后面这里直接接第三方发稿接口

显示列：
- 公司
- 核心词
- 平台
- 账号/媒体
- 标题
- 正文摘要
- 价格
- 状态
- 发布按钮
- 返回值
- 返链

动作：
- 单条发布
- 批量发布
- 失败重试

### 6. AI 结果看板
路由建议：`/admin/ai-checks`

指标：
- 总文章数
- 已命中文章数
- AI 返回成功率
- 平均引用新闻数
- 平均命中目标公司新闻数
- 各平台表现对比

## 核心数据表

### 1. intake_submissions
客户问卷原始提交表

关键字段：
- company_name
- brand_name
- industry
- contact_name
- contact_phone
- promotion_goal
- core_keywords_raw
- region_keywords_raw
- entity_keywords_raw
- competitor_reference
- advantage_notes
- banned_terms
- attachments
- submit_status

### 2. projects
项目总表

关键字段：
- name
- company_id
- package_type
- owner
- task_status
- total_articles
- generated_articles
- published_articles
- ai_hit_rate

### 3. companies
公司主表

关键字段：
- company_name
- brand_name
- normalized_brand_name
- industry
- company_strength_level
- source_submission_id
- notes

### 4. keyword_tasks
核心词任务表

关键字段：
- company_id
- core_keyword
- region_keyword
- entity_keyword
- article_type
- planned_channel_count
- competitor_set_id
- status

### 5. channel_plans
每个核心词选哪些渠道

关键字段：
- keyword_task_id
- platform
- media_type
- media_name
- account_name
- price
- source_vendor
- selected

### 6. article_tasks
文章任务表

关键字段：
- company_id
- keyword_task_id
- channel_plan_id
- title
- article_type
- body_raw
- body_edited
- media_name
- account_name
- price
- competitor_snapshot
- validation_status
- publish_status
- publish_link
- published_at

### 7. competitor_sets
竞品集合表

关键字段：
- company_id
- core_keyword
- competitor_names
- filtered_reason
- version

### 8. publish_jobs
发布记录表

关键字段：
- article_task_id
- provider_name
- provider_payload
- provider_response
- publish_status
- retry_count
- final_link

### 9. ai_checks
AI 检测结果表

关键字段：
- article_task_id
- ai_engine
- result_text
- target_company_hit
- citation_count
- target_citation_count
- success_score
- checked_at

### 10. citations
每条 AI 引用新闻明细

关键字段：
- ai_check_id
- source_title
- source_url
- contains_target_company
- source_platform

## 工作流设计

### 工作流 1：问卷提交 -> 创建公司和项目
触发：
- `intake_submissions` 新增

动作：
- 解析品牌名、核心词、地域词、实体词
- 创建 `companies`
- 创建 `projects`
- 拆分核心词，创建 `keyword_tasks`

### 工作流 2：核心词生成渠道计划
触发：
- 手动动作 `生成任务`

动作：
- 按行业和价格库推荐平台
- 生成 `channel_plans`
- 生成对应 `article_tasks`

### 工作流 3：生成文章
触发：
- 手动动作 `生成文章`

动作：
- 读取客户资料、核心词、竞品、渠道
- 调文章生成器
- 保存 `body_raw`
- 执行规则校验
- 写入 `validation_status`

### 工作流 4：编辑后进入待发布
触发：
- 编辑弹窗点击 `保存`

动作：
- 保存 `body_edited`
- 更新标题 / 媒体 / 平台 / 价格
- 状态改为 `ready_to_publish`

### 工作流 5：发布
触发：
- 点击 `发布`

动作：
- 调第三方发稿接口
- 写入 `publish_jobs`
- 回填 `publish_status` / `publish_link` / `published_at`

### 工作流 6：AI 检测
触发：
- 发布成功后

动作：
- 调 AI 搜索检测脚本
- 写入 `ai_checks`
- 写入 `citations`
- 回写项目命中率

## 状态机

### 项目状态
- intake_submitted
- data_cleaned
- channels_planned
- generating
- pending_publish
- publishing
- completed

### 文章状态
- draft
- generated
- validation_failed
- editable
- ready_to_publish
- publishing
- published
- ai_checked

## 直接借用开源的部分

### 用 NocoBase 做
- 数据表
- 页面
- 详情页
- 表单
- 动作按钮
- 工作流触发
- Webhook 接入

### 用 Playwright / Python 做
- 第三方发稿后台自动化
- AI 搜索检测
- 返链抓取

### 用自定义脚本做
- 竞品筛选
- 文章提示词拼装
- 文章规则校验
- 渠道推荐逻辑

## MVP 建议

### 第一步先做
- NocoBase 起服务
- 建 6 张核心表：
  - intake_submissions
  - projects
  - companies
  - keyword_tasks
  - channel_plans
  - article_tasks
- 先把问卷 -> 项目 -> 公司页 -> 文章表跑通

### 第二步再做
- 文章生成动作
- 编辑弹窗
- 状态流转

### 第三步最后做
- 发布接口
- AI 搜索检测

## 你现在最应该确认的 3 件事

1. 一行 `article_tasks` 是一篇文章，还是一个“平台发布任务”
2. 一个核心词默认发几篇、几个渠道
3. 同一篇文章是否允许“换媒体不换正文”

我当前建议是：
- 一行 `article_tasks` = 一篇文章 + 一个具体渠道
- 一个核心词可以对应多行文章任务
- 换媒体允许，但要保留版本记录
