# GEO 二阶段真实浏览器模式

## 目的

这份文档说明如何把 GEO 二阶段从 `mock` 切到 `playwright-session`，让系统真实复用网页登录态去提问、抓回答、抓引用、抓分享链接并保存截图。

## 已实现能力

- 保留原有 `mock` / `webhook` / `openai-compatible` 三种执行模式
- 新增 `playwright-session` 执行模式
- 结果表新增以下字段：
  - `execution_mode`
  - `capture_vendor`
  - `thought_text`
  - `share_url`
  - `screenshot_path`
  - `duration_ms`

## 配置文件

- 环境变量示例：`G:/BDE/GEO/ops/effect_playwright_adapter.env.example`
- 平台选择器示例：`G:/BDE/GEO/ops/effect_playwright.platforms.example.json`

如果暂时没有正式配置文件，也可以直接把 `GEO_EFFECT_PLAYWRIGHT_CONFIG_PATH` 指向 `.example.json`。

## 推荐环境变量

```env
GEO_EFFECT_SEARCH_MODE=playwright-session
GEO_EFFECT_SEARCH_VENDOR=playwright-session
GEO_EFFECT_PLAYWRIGHT_CONFIG_PATH=G:/BDE/GEO/ops/effect_playwright.platforms.example.json
GEO_EFFECT_PLAYWRIGHT_HEADLESS=false
GEO_EFFECT_PLAYWRIGHT_TIMEOUT_MS=90000
GEO_EFFECT_PLAYWRIGHT_RESPONSE_STABLE_MS=4000
GEO_EFFECT_PLAYWRIGHT_USER_DATA_DIR=G:/BDE/GEO/.playwright/geo-effect-user-data
GEO_EFFECT_PLAYWRIGHT_ARTIFACTS_DIR=G:/BDE/GEO/output/playwright
```

## 登录态建议

优先使用 `GEO_EFFECT_PLAYWRIGHT_USER_DATA_DIR`。

做法：

1. 先用同一份 user data dir 手工打开目标平台并完成登录。
2. 登录成功后关闭浏览器。
3. 再执行 GEO 二阶段命令，系统会复用这份登录态。

如果你不想直接复用 user data dir，也可以改用 `GEO_EFFECT_PLAYWRIGHT_STORAGE_STATE_PATH` 指向导出的 storage state 文件。

## 运行顺序

```powershell
cd ./nocobase-geo
yarn build @bde/plugin-geo-mvp
yarn nocobase geo:mvp:sync
node ./ops\ensure_nocobase_geo_actions.mjs
```

然后执行二阶段：

```powershell
cd ./nocobase-geo
yarn nocobase geo:mvp:run-effect-tracking --project-id 1 --question-count 10 --overwrite
```

或者分步执行：

```powershell
yarn nocobase geo:mvp:generate-effect-questions --project-id 1 --question-count 10
yarn nocobase geo:mvp:crawl-ai-search-results --crawl-task-id 1 --overwrite
yarn nocobase geo:mvp:analyze-exposure-results --crawl-task-id 1
yarn nocobase geo:mvp:build-effect-reports --crawl-task-id 1 --overwrite
```

## 结果落库

真实浏览器模式成功后，`geo_search_results` 会保存：

- 回答文本和 HTML
- 执行模式与供应商
- 思考文本
- 分享链接
- 截图路径
- 执行耗时

引用源仍然落到 `geo_reference_sources`。

## 已知限制

- 平台 DOM 结构变化后，选择器需要按平台微调
- 分享链接不是每个平台都稳定可拿，拿不到时会保留空值
- 如果未登录或登录过期，通常会在“找不到输入框”这一步失败
- 当前仍建议先从 1 到 2 个平台开始验证，再逐步扩平台

