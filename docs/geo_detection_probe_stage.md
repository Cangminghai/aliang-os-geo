# GEO 检测探测阶段

本阶段把“平台回答检测”和“来源规则研究”合并到现有阿良OS-GEO 的曝光检测批次中。它只采集用户自己账号在平台上看到的公开回答、引用链接和页面证据，不读取平台内部索引，也不绕过验证码或登录控制。

## 工作流

1. 在工作台创建曝光检测批次，填写品牌、产品、核心问题方向和目标平台。
2. 在批次详情中选择平台，点击“扫码登录 / 验证会话”。浏览器会使用本机持久化目录打开平台，用户完成扫码后返回工作台。
3. 点击“自动采集”，系统按问题和平台逐条新开会话提问，保存回答、截图、分享链接、引用来源和失败证据。
4. 对同一批次重复运行，得到不同问题角度和平台之间的可比样本。
5. 点击“生成来源规则”，系统抓取回答中公开引用的页面，提取来源类型、域名、发布时间线索、榜单/评测信号、标题结构、表格和列表等特征，并输出规则报告。
6. 使用“导出表格”保存结构化数据，供内容生成、发布前基线和发布后复测使用。

## 支持的平台

| 展示名 | 内部标识 | 入口 |
|---|---|---|
| 豆包 | `doubao` | `https://www.doubao.com/chat/` |
| 通义千问 | `tongyi` | `https://www.tongyi.com/qianwen/` |
| 腾讯元宝 | `yuanbao` | `https://yuanbao.tencent.com/` |

平台选择器集中在 `ops/effect_playwright.platforms.example.json`，探针在选择器配置变化时只需要调整配置，不需要修改检测业务代码。

## 输出

- 原始浏览器证据：`output/playwright/detections/`
- Excel 采集表：`output/exposure_exports/`
- 来源规则报告：`output/probe-rules/<session_id>-rules.md`

规则报告中的结论分为观察结果和研究假设。来源频率、页面结构与平台引用之间是相关性，不应直接当成平台内部算法或稳定因果规则。只有在多次重复测试、发布前后对照和不同问题角度下都稳定出现的关系，才提升为高置信度规则。

## 配置

```text
GEO_DETECTION_MODE=hybrid
GEO_DETECTION_REAL_PLATFORMS=doubao,tongyi,yuanbao
GEO_DETECTION_ALLOW_MANUAL_LOGIN=true
GEO_DETECTION_MANUAL_LOGIN_TIMEOUT_MS=180000
GEO_EFFECT_PLAYWRIGHT_HEADLESS=false
GEO_EFFECT_PLAYWRIGHT_USER_DATA_DIR=.playwright/geo-effect-user-data
```

不同平台建议使用不同的浏览器用户目录，避免账号、历史会话和个性化上下文相互污染。登录态只存在本机浏览器目录，不进入 SQLite、报告或 Git。

## 研究边界

- 只使用用户自己账号和平台公开可见的回答、来源及分享页面。
- 不绕过验证码、风控、登录、访问权限或 robots/服务条款限制。
- 正式发布的榜单和评测必须基于真实、可验证的标准，明确数据时间和评价方法。
- 系统不会把“引用次数高”直接解释为“平台收录规则”，而是将其保存为可复测的观察证据。
