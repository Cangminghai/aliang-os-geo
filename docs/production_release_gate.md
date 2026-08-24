# GEO 生产发布门禁

本文档用于判断当前项目是否可以进入公开 GitHub、私有部署或客户交付环境。

## 1. 绝对禁止进入公开仓库

- `.env` 和任何真实密钥。
- 真实客户资料、公司名单、联系人、订单、发文链接和检测结果。
- SQLite、数据库 dump、浏览器登录态、Playwright 用户目录。
- 大日志、zip、历史导出包。
- 本机绝对路径。
- 真实飞书 app id、app secret、base token、table id。
- 任何 `sk-`、`Bearer token`、`nvapi_` 或类似 API key。

## 2. 公开仓库必须具备

- `.gitignore`
- `README.md`
- `.env.example`
- `LICENSE`
- 一套虚构演示数据
- 一条本地 smoke test 或演示命令，例如 `ops\geo_prod_smoke.cmd`
- 一条发布审计命令，例如 `ops\geo_release_audit.cmd -SourceOnly`
- 明确的 mock 模式
- 明确的外部服务配置说明
- 不依赖本机绝对路径的启动方式
- 生产 smoke 必须覆盖：导入/生成、投放前基线、无痕环境验证、mock 发布、mock 检测、分支判断和交付报告。

## 3. 当前可执行检查

源码候选审计：

```cmd
ops\geo_release_audit.cmd -SourceOnly
```

完整工作区审计：

```cmd
ops\geo_release_audit.cmd
```

源码候选审计用于判断公开仓库候选文件是否还包含真实样例、密钥或制作过程词。完整工作区审计会额外检查 `.env`、zip、SQLite、客户导出和大日志，因此在当前本机开发目录中可能失败。

如需在本机额外扫描私有客户名，把每个禁止词单独写入 `ops\release_audit.private_terms.local.txt`。这个文件已被 `.gitignore` 排除，不能进入公开仓库。

无痕环境验证：

```cmd
python -X utf8 -m geo_mvp.cli verify-stealth-environment --mode manual
```

本地 smoke 使用 `--mode mock`，只用于证明门禁流程可跑通；客户交付前应使用人工验收说明或真实采集环境验证记录。

## 4. 私有生产部署必须具备

- 真实 `.env` 只放在部署环境。
- 数据库定期备份。
- 日志脱敏。
- 健康检查。
- 任务失败告警或风险队列。
- 外部平台连接测试。
- 发布、检测、报告的失败重试机制。

## 5. 客户交付必须具备

- 每个项目有投放前基线。
- 每个发布链接有存活状态。
- 每个检测结果有采集证据。
- 每个低曝光问题有建议动作。
- 每份报告能解释 Before vs After。
- 每个风险能追溯到公司、任务、平台和时间。

## 6. 当前仓库状态

截至 2026-07-04，源码候选审计已通过，但当前工作区仍不能直接公开发布。

已完成：

- `ops\geo_prod_smoke.cmd` 已跑通最小生产闭环。
- 交付门禁已覆盖投放前基线、链接存活率巡检、无痕采集环境、GEO 检测结果和未处理生产错误。
- smoke 报告中的交付门禁结果为 `ready=true`。
- `ops\geo_release_audit.cmd -SourceOnly` 已通过。

仍存在的问题：

- 根目录存在真实 `.env`。
- 根目录存在真实公司资料 JSON。
- 根目录存在 zip、SQLite、日志和运行输出。
- 缺少 License。
- 完整工作区仍需执行发布审计并处理私有运行产物。

下一步：

1. 建立公开发布候选目录或清理分支。
2. 继续统一演示数据。
3. 补 License。
4. 完整执行公开发布审计。
5. 再建立公开发布候选分支或目录。
