# 阿良OS-GEO

阿良OS-GEO 是本地 GEO MVP 的 Tauri 桌面工作台。它通过本地 API 读写选定的 SQLite 数据库，不会填充演示公司或虚构交付指标。

## Run Locally

From the repository root, start the API:

```powershell
ops\geo_local_api.cmd -Action start
```

In a second terminal:

```powershell
cd geo_desktop
pnpm install
pnpm dev
```

Open `http://localhost:1420`. For a native Tauri window, use `pnpm tauri dev` after the local API is running.

The frontend uses the API at `http://127.0.0.1:8789`. To exercise the local workflow without external model calls, set `GEO_DRAFT_MODE=template` for the API process.

## Verify

```powershell
pnpm build
cd ..
python -m unittest discover -s tests -p 'test_*.py'
cd geo_desktop\src-tauri
cargo check
```

The production-oriented checks remain at the repository root:

```powershell
cd ..\..
ops\geo_prod_smoke.cmd
ops\geo_release_audit.cmd -SourceOnly
```

## Release Build

```powershell
cd geo_desktop
pnpm tauri build
```

The Tauri bundle requires the Rust toolchain, the Windows WebView2 runtime, and the checked-in icons under `src-tauri/icons`.
