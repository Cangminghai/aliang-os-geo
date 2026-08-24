# 贡献指南

感谢参与阿良OS-GEO。提交代码前，请先确认改动属于当前主线：`geo_mvp`、`geo_desktop`、`ops`、`n8n`、`examples`、`docs` 或 `tests`。

## 本地检查

```powershell
python -m unittest discover -s tests -p "test_*.py"
pnpm --dir geo_desktop build
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\geo_release_audit.ps1 -SourceOnly
```

如果修改了启动脚本、API 或发布流程，再运行 `ops\geo_prod_smoke.cmd`。该烟测使用 mock 数据和本地 SQLite，不应要求真实凭据。

## 提交规则

- 一个 Pull Request 只解决一个问题。
- 不提交 `.env`、API Key、浏览器会话、SQLite 数据库、客户资料或 `output/` 内容。
- 新增行为时同时补充测试或说明为什么无法自动测试。
- 用户可见的行为变化请更新 `CHANGELOG.md`。
- PR 描述中写清楚验证命令和结果。

