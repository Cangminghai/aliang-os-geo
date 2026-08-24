# GEO Enterprise Workflow Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enforce commercial workflow invariants across company strategy, generation, quality review, publishing, detection, retry, and delivery.

**Architecture:** Add a focused workflow-policy module that evaluates publish and delivery eligibility from persisted state. Extend the existing intake and storage contracts without replacing current tables, then route generation, detection, retry, and reporting through those policies. Keep test/demo modes available but label them as non-deliverable evidence.

**Tech Stack:** Python 3 dataclasses, SQLite, `unittest`, existing HTTP API and vanilla JavaScript UI.

---

### Task 1: Business Invariant Tests

**Files:**
- Create: `tests/test_workflow_policies.py`
- Create: `tests/test_strategy_pipeline.py`
- Create: `tests/test_delivery_workflow.py`

- [ ] Write failing tests for publish eligibility with no quality check, failed quality check, missing human confirmation, and stale article version.
- [ ] Write failing tests proving mock publication and simulated detection cannot satisfy formal delivery.
- [ ] Write failing tests proving `retry` and `0/N` keyword attainment cannot finalize delivery.
- [ ] Run `python -m unittest discover -s tests -v` and confirm failures describe the missing policies.

### Task 2: Workflow Policy Module

**Files:**
- Create: `geo_mvp/workflow_policy.py`
- Modify: `geo_mvp/storage.py`
- Modify: `geo_mvp/local_api.py`

- [ ] Add pure evaluators `evaluate_publish_gate()` and `evaluate_delivery_gate()` returning `ready`, `checks`, and `blockers`.
- [ ] Persist project publication confirmation with article version fingerprints.
- [ ] Call the publish evaluator before atomic task claim; blocked tasks remain unchanged.
- [ ] Require delivery policy success before `finalize_delivery()`.
- [ ] Restore report status when report construction fails.
- [ ] Run policy and delivery tests until green.

### Task 3: Strategy Contract

**Files:**
- Modify: `geo_mvp/models.py`
- Modify: `geo_mvp/knowledge_base.py`
- Modify: `geo_mvp/local_api.py`
- Modify: `geo_mvp/pipeline.py`
- Modify: `geo_mvp/storage.py`

- [ ] Extend `IntakePayload` with structured optimization, fact, competitor, media, and snapshot fields using backward-compatible defaults.
- [ ] Build a deterministic strategy snapshot from company knowledge.
- [ ] Include the complete structured strategy in writer, reviewer, and rewrite prompts.
- [ ] Filter disabled/unapproved facts from publishable generation context.
- [ ] Restrict `_choose_channels()` to explicitly selected media when provided.
- [ ] Persist the strategy snapshot in campaign input and article metadata.
- [ ] Run strategy tests until green.

### Task 4: Detection and Retry Semantics

**Files:**
- Modify: `geo_mvp/storage.py`
- Modify: `geo_mvp/local_api.py`
- Modify: `geo_mvp/services/detector.py`

- [ ] Persist real versus simulated evidence mode on every detection result.
- [ ] Aggregate keyword metrics from the latest valid batch only.
- [ ] Make formal delivery count only real valid evidence.
- [ ] Stop `_ensure_republish_tasks()` from cloning the previous article body.
- [ ] Build regeneration context from latest detection gaps, quality issues, publication failures, strategy snapshot, and media failure reasons.
- [ ] Create new article tasks and publish queues only through regeneration.
- [ ] Run retry and delivery tests until green.

### Task 5: UI Contract and Verification

**Files:**
- Modify: `geo_mvp/ui/app.js`
- Modify: `README.md`
- Modify: `ops/geo_prod_smoke.ps1`

- [ ] Replace local-only publication confirmation with a backend confirmation action and server status.
- [ ] Show exact backend blockers for publish and formal delivery.
- [ ] Make the smoke flow branch-aware: `retry` prepares regeneration, `manual` creates a review report, and only `deliver` creates a delivery report.
- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Run `ops/geo_release_audit.ps1 -SourceOnly`.
- [ ] Run an isolated template smoke and confirm no simulated evidence can finalize delivery.
- [ ] Run the browser UI and verify the blocked and approved paths render without layout regressions.

