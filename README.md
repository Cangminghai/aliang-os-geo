# 阿良OS-GEO

阿良OS-GEO（AliangOS-GEO）是一个本地优先的 GEO（Generative Engine Optimization）工作台，用于把客户资料整理成可审阅的内容、发布任务、检测结果和交付报告。

项目当前以本地 MVP 为主线：Python 负责业务流程和本地 API，SQLite 保存运行数据，React + Tauri 提供桌面工作台，n8n 负责可选的 HTTP 编排。默认配置使用 mock 发布和本地示例数据，不会自动调用真实发布平台或写回真实客户系统。

## 当前状态

- 适合本地研究、流程验证和二次开发。
- 已包含 intake、品牌事实、关键词、文章任务、质检、发布队列、检测队列、曝光检测和交付报告主链路。
- 真实模型、飞书、浏览器会话和发布平台需要由部署者自行配置。
- 项目仍在快速迭代中，生产部署前请先阅读 `docs/production_release_gate.md`。

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 20+、pnpm 9+
- Windows 用户如需原生桌面窗口，还需要 Rust、Tauri 依赖和 WebView2。

### 安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

corepack enable
pnpm --dir geo_desktop install --frozen-lockfile
Copy-Item .env.example .env
```

### 运行本地 API

```powershell
$env:GEO_DRAFT_MODE = "template"
ops\geo_local_api.cmd -Action start
```

健康检查：`http://127.0.0.1:8789/health`

### 运行桌面工作台

另开一个终端：

```powershell
pnpm --dir geo_desktop dev
```

浏览器访问 `http://localhost:1420`。需要原生窗口时，在 API 已启动的前提下运行 `pnpm --dir geo_desktop tauri dev`。

### 跑一条离线示例流程

```powershell
$env:GEO_DRAFT_MODE = "template"
python -X utf8 -m geo_mvp.cli run-local-campaign `
  --input examples/demo_company_intake.json `
  --output-dir output/demo-campaign `
  --db-path output/demo.sqlite `
  --skip-ollama
```

输出目录只用于本地运行，已被 Git 忽略。

## 验证

```powershell
python -m unittest discover -s tests -p "test_*.py"
pnpm --dir geo_desktop build
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\geo_release_audit.ps1 -SourceOnly
```

完整生产烟测（仅 mock，不调用真实外部服务）：

```powershell
ops\geo_prod_smoke.cmd
```

## 目录结构

| 目录 | 作用 |
| --- | --- |
| `geo_mvp/` | Python 业务逻辑、本地 API、SQLite 存储和服务适配器 |
| `geo_desktop/` | React + Tauri 桌面工作台 |
| `ops/` | 本地启动、导入、发布桥和审计脚本 |
| `n8n/` | 可选的本地 HTTP 编排工作流和示例运行参数 |
| `examples/` | 不含真实客户数据的示例输入 |
| `docs/` | 架构、流程、API 和发布门禁说明 |
| `tests/` | Python 单元测试和 API 合约测试 |

## 配置和安全

1. 只复制 `.env.example` 为本地 `.env`，不要提交 `.env`。
2. 真实 API Key、飞书凭据、浏览器会话、SQLite 数据库和客户导出均属于部署者私有数据。
3. `GEO_DRAFT_MODE=template`、`GEO_PUBLISH_MODE=mock`、`GEO_DETECTION_MODE=mock` 可用于离线验证。
4. `.env.example` 默认使用飞书字段名称模式；如需字段 ID 模式，请在私有配置中填入自己的 Base 映射。
5. 接入真实模型、飞书或发布平台前，先阅读 `docs/production_release_gate.md` 和 `SECURITY.md`。

## 开发和贡献

开发约定、测试入口和 API 分层见 [`docs/development.md`](docs/development.md)。欢迎提交 Issue 和 Pull Request；请先阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

## 许可

本项目采用 MIT License，见 [`LICENSE`](LICENSE)。第三方模型、平台、字体、图标和客户数据仍分别受其各自条款约束。
