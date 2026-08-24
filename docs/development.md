# 开发说明

## 分层

- `geo_mvp/` 是业务核心，默认使用 SQLite 保存本地状态。
- `geo_mvp/api/` 是版本化 FastAPI 边界；旧版本地 API 入口用于兼容现有工作流。
- `geo_desktop/` 只通过 API 读取和写入业务数据，不直接实现 GEO 业务规则。
- `ops/` 是可重复执行的本地运维入口；`n8n/` 只做可选编排。

新增功能时，优先在业务层增加可测试的函数，再在 API 或界面层接入。不要在 n8n Code 节点复制业务规则。

## 测试

Python 测试使用标准库 `unittest`，从仓库根目录运行：

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

前端构建检查 TypeScript 和 Vite 打包：

```powershell
pnpm --dir geo_desktop build
```

发布前审计只扫描会进入公开仓库的源码目录：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\geo_release_audit.ps1 -SourceOnly
```

## 本地数据

默认数据库和输出位于 `output/`，该目录不会被 Git 跟踪。示例输入必须使用虚构或公开数据；真实客户资料只能保存在本地私有目录。

