# GEO FastAPI 后端契约

React 工作台的新后端入口为 `http://127.0.0.1:8788`。旧的 `8787` HTTP API 和 n8n 编排路径保持不变，迁移期间可以并行运行。

## 接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/v1/health` | 后端与文章生成配置健康检查 |
| `GET` | `/api/v1/system/status` | 系统、数据库、模型、检测、发布桥和交付门禁相关状态 |
| `GET` | `/api/v1/system/runtime-guide` | 本地运行指南 |
| `GET` | `/api/v1/projects?limit=50&db_path=` | 项目列表和 rollup |
| `GET` | `/api/v1/projects/{project_id}` | 项目工作快照 |
| `GET` | `/api/v1/projects/{project_id}/delivery-gate` | 项目交付门禁 |
| `GET` | `/api/v1/projects/search/index?q=&limit=80` | 公司和曝光检测批次搜索 |

所有接口都支持可选查询参数 `db_path`。省略时使用 `output/geo_mvp.sqlite`。

## 响应与错误

成功响应保留现有业务字段，并会返回 `ok: true`。每次请求响应头都会带：

- `X-Request-ID`
- `X-Process-Time-Ms`

参数错误返回 HTTP `422`，服务错误返回 HTTP `500`，结构统一为：

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "请求参数不符合接口契约。",
    "request_id": "...",
    "details": []
  },
  "request_id": "..."
}
```

不存在的项目返回 HTTP `404`，错误码为 `project_not_found`，并沿用同一错误结构。

默认 CORS 只开放本机开发来源，覆盖 React 常用的 `3000`、`4173`、`5173` 端口以及 GEO 的 `8787`、`8788` 端口。部署时可通过 `GEO_API_ALLOWED_ORIGINS` 使用逗号分隔的来源白名单覆盖默认值。

OpenAPI 文档：`/api/v1/docs`；JSON 契约：`/api/v1/openapi.json`。

## 迁移边界

这一阶段只迁移传输层和核心只读领域路由，不复制或重写 `GeoMvpStore`、发布门禁、检测和文章生成逻辑。下一阶段再按公司、内容、发布、检测交付和系统运维领域迁移写接口。
