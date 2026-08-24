# Changelog

## 0.2.0 - 2026-07-26

- Reworked the desktop client into a company-centered workspace with overview, company detail tabs, settings, pipeline, detection, and delivery views.
- Connected company, project, task, publish receipt, detection evidence, delivery gate, and task timeline views to the local SQLite/API data path.
- Added publish confirmation, receipt updates, link checks, stealth verification modes, delivery review reports, and retry-and-run handling for retryable task errors.
- Added article template and provider selection, settings editors, database switching, `Ctrl/Cmd+K` commands, and `Ctrl/Cmd+N` new-company flow.
- Added regression coverage for template forwarding, publish receipt status updates, and task state event responses.
- Unified desktop package, Tauri configuration, and Rust crate versioning at `0.2.0`.
