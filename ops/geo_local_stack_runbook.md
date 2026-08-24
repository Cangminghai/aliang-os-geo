# GEO 本地栈运行脚本

## 1. 目标

这套脚本只放在 `./ops`，用于统一检查和启动 GEO 本地栈的 3 个关键组件：

- `Ollama`
- `n8n`
- `.` 下的本地 Python CLI

默认优先兼容以下已知路径：

- `F:\APP\ai\ollama`
- `F:\APP\N8N`
- `.`

## 2. 新增文件

- `./ops\geo_local_stack.ps1`
  主入口，支持检查、启动、Python 冒烟检查、打开 Python Shell。
- `./ops\geo_local_stack.cmd`
  `cmd.exe` 包装器，先切到 `UTF-8`，再转给 PowerShell。
- `./ops\geo_local_stack_runbook.md`
  当前说明文档。

## 3. 脚本做什么

`geo_local_stack.ps1` 会显式设置：

- PowerShell 控制台输入/输出编码为 UTF-8
- `Out-File` / `Set-Content` / `Add-Content` 默认编码为 UTF-8
- `PYTHONUTF8=1`
- `PYTHONIOENCODING=utf-8`

检查项包括：

- `Ollama` 根目录、`ollama.exe`、`Start-Ollama.cmd`、`models` 目录是否存在
- `n8n` 根目录、`Run-N8N.cmd`、`Start-N8N.cmd`、`data` 目录是否存在
- `.` 根目录、`requirements.txt`、`geo_mvp\cli.py` 是否存在
- `11434` 和 `5678` 端口是否已监听
- Python 解释器是否可用
- `python -m geo_mvp.cli --help` 是否能跑通

## 4. 用法

### 4.1 只检查

PowerShell：

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' -Action check
```

cmd：

```cmd
./ops\geo_local_stack.cmd -Action check
```

### 4.2 检查并启动缺失组件

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' -Action start
```

说明：

- 如果 `Ollama` 没在跑，会调用 `F:\APP\ai\ollama\Start-Ollama.cmd`
- 如果 `n8n` 没在跑，会调用 `F:\APP\N8N\Run-N8N.cmd`
- 启动后会等待端口就绪
- 默认还会执行一次 Python 冒烟检查

注意：

- 这里的 `start` 只负责 `Ollama + n8n + Python CLI`
- `geo_local_api` 需要单独启动

### 4.3 启动后顺手打开 n8n 窗口

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' -Action start -OpenN8nApp
```

### 4.4 只做 Python 冒烟检查

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' -Action python-smoke
```

### 4.5 打开 UTF-8 安全的 Python 工作窗口

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' -Action python-shell
```

## 5. 覆盖默认路径

如果实际安装路径和当前默认值不一致，可以显式覆盖：

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& './ops\geo_local_stack.ps1' `
  -Action check `
  -OllamaRoot 'D:\Apps\Ollama' `
  -N8nRoot 'D:\Apps\N8N' `
  -RepoRoot '.' `
  -PythonExe 'python'
```

## 6. 当前脚本的启动策略

- `Ollama` 只负责确认本地服务可监听 `127.0.0.1:11434`
- `n8n` 只负责确认本地服务可监听 `127.0.0.1:5678`
- Python 不是常驻服务，所以这里的“启动”定义为：
  - 找到可用解释器
  - 验证 `geo_mvp.cli` 能启动
  - 可选打开一个 UTF-8 安全的新 PowerShell 工作窗口

## 7. 仍需手工配置

这些内容脚本不会自动替你改：

- `Ollama` 具体模型拉取
  例如还需要手工执行 `ollama pull <model>`
- `n8n` 的工作流导入、账号配置、凭证配置
- Python 依赖安装
  例如先执行：

```powershell
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
python -m pip install --disable-pip-version-check -r ./requirements.txt
```

- 如果后续需要飞书写回，还需要手工补 `.env` 里的飞书配置
- 如果你的 Python 不在仓库虚拟环境里，也不在 `PATH` 里，需要用 `-PythonExe` 明确指定

## 8. 当前推荐完整运行顺序

这台机器上当前推荐的本地 GEO 运行顺序是：

1. 检查或启动本地栈
2. 单独启动 `geo_local_api`
3. 导入并执行 `n8n v5` 工作流

### 8.1 先启动本地栈

```cmd
./ops\geo_local_stack.cmd -Action start
```

### 8.2 再启动本地 GEO API

```cmd
./ops\geo_local_api.cmd -Action start
./ops\geo_local_api.cmd -Action check
```

健康检查地址：

- `http://127.0.0.1:8787/health`

### 8.3 导入当前推荐的 n8n 工作流

```cmd
./ops\import_n8n_workflow.cmd -Action import -ListAfterImport
```

默认导入文件：

- `./n8n\geo_local_orchestrator_v5.workflow.json`

### 8.4 `v5` 的实际调用顺序

`v5` 现在不会在 `n8n` 里直接重写 GEO 业务逻辑，而是通过 HTTP 调本地服务：

1. `GET /health`
2. `POST /run-local-campaign`
3. `POST /sync-campaign-package-to-feishu`

这样做的原因是当前机器上的 `n8n` 运行环境不适合依赖 `executeCommand` 或 Code 节点内的 `require()`。

## 9. 退出码

- `0`：检查/启动成功
- `1`：有关键检查失败，或启动后端口未就绪，或 Python 冒烟失败

