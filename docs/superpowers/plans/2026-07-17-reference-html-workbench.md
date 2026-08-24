# GEO Reference HTML Workbench Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Recast the current GEO web application around the approved light enterprise dashboard reference while preserving all existing application behavior.

**Architecture:** Keep `index.html` and `app.js` as the existing DOM and data contracts. Add a scoped visual layer for the reference shell, then make only the minimum markup changes required for the global overview to expose the current data in the reference order. Backend APIs and workflow state remain untouched.

**Tech Stack:** Static HTML, existing JavaScript renderer, CSS, Python unittest contracts, browser-harness screenshots.

---

### Task 1: Add Reference UI Contract Tests

**Files:**
- Modify: `G:\BDE\GEO\tests\test_ui_product_contract.py`
- Test: `G:\BDE\GEO\tests\test_ui_product_contract.py`

- [ ] Add assertions that `index.html` loads the reference CSS after existing styles and that the overview includes the header filter, metric strip, publication pipeline, action queue, platform table, and company summary containers.
- [ ] Add assertions that the reference token names and Chinese overview labels exist in the HTML or CSS.
- [ ] Run `python -m unittest tests.test_ui_product_contract -v` and confirm the new assertions fail before implementation.

### Task 2: Add the Reference Visual Layer

**Files:**
- Create: `G:\BDE\GEO\geo_mvp\ui\reference-workbench.css`
- Modify: `G:\BDE\GEO\geo_mvp\ui\index.html`

- [ ] Load `reference-workbench.css` after `product-ui.css`.
- [ ] Define reference tokens: canvas `#F4F5F7`, surface `#FFFFFF`, ink `#172B4D`, muted `#6B778C`, line `#DFE1E6`, primary `#0052CC`, success `#36B37E`, warning `#FFAB00`, danger `#DE350B`.
- [ ] Style the desktop shell as a single 240px navigation column and a flexible main canvas for the global workbench, while preserving the current contextual company column on company-specific pages.
- [ ] Style the global workbench with the reference header/filter row, four primary metrics, a 7/5 operational split, platform table, action queue, and full-width company table.
- [ ] Add responsive constraints for 1280px and 390px without changing application state behavior.

### Task 3: Align Overview Markup and Copy

**Files:**
- Modify: `G:\BDE\GEO\geo_mvp\ui\index.html`
- Modify: `G:\BDE\GEO\geo_mvp\ui\app.js`

- [ ] Preserve all existing element IDs used by overview rendering and event listeners.
- [ ] Rename visible global overview headings and filter labels to Chinese product language.
- [ ] Ensure the overview metrics use existing API values for company count, publication count, indexed count, indexing ratio, and pending work.
- [ ] Ensure company table cells use stable grid or table minimum widths so long Chinese names and statuses do not collapse into character-per-line wrapping.
- [ ] Keep company-specific context navigation and edit/read controls unchanged.

### Task 4: Run Static and Functional Verification

**Files:**
- No additional production files.

- [ ] Run `python -m unittest tests.test_ui_product_contract -v` and confirm the reference contract passes.
- [ ] Run `python -m unittest discover -s tests -v` and confirm all existing business tests pass.
- [ ] Run `node --check geo_mvp/ui/app.js`.
- [ ] Run `pwsh -File ops/geo_release_audit.ps1 -SourceOnly`.

### Task 5: Run Browser Visual QA

**Files:**
- Generate: `G:\BDE\GEO\output\playwright\reference-*.png`

- [ ] Start or reuse `http://127.0.0.1:8787/app`.
- [ ] Capture `#master`, `#company`, `#content`, `#delivery`, and `#settings` at `1440x900`, `1280x800`, and `390x844`.
- [ ] Check no page-level horizontal overflow, no clipped Chinese text, no console exceptions, and no broken navigation actions.
- [ ] Compare the global overview screenshot against `C:\Users\luoveau\Desktop\新建 文本文档.HTML` and adjust only the reference CSS if visual alignment is off.
