# GEO Reference HTML Workbench Design

## Goal

Use `C:\Users\luoveau\Desktop\新建 文本文档.HTML` as the visual reference for the existing GEO web application while preserving the current business data, API calls, navigation targets, and workflow gates.

## Approved Visual Direction

The reference is a light enterprise operations dashboard:

- A single dark left navigation column.
- A light gray application canvas and white work surfaces.
- A restrained blue primary action color with green, amber, and red reserved for state meaning.
- A page header containing the title, freshness indicator, and global filters.
- A compact metric row followed by a two-column operational area.
- Publication pipeline and platform indexing on the main column.
- An action queue on the secondary column.
- A full-width company delivery table below.

The page is a desktop workbench, not a marketing page and not a dark technical console. Chinese copy is the default product language. Tables must protect readable minimum widths for Chinese text and long company names.

## Functional Mapping

- Reference `Overview` maps to the existing `#master` global workbench view.
- Reference `Companies` maps to the existing company view and its context navigation.
- Reference `Workflow`, `GEO Detection`, and `System Settings` preserve their existing routes and event bindings.
- Existing API-backed overview metrics, company rows, publication status, platform exposure, pending actions, and filters remain the source of truth.
- The visual shell must not expose implementation paths, Markdown storage paths, or mock implementation notes.

## Scope

This iteration changes the front-end shell and workbench presentation only. It does not change backend schemas, API contracts, generation providers, publication adapters, detection logic, or delivery-gate rules.

## Acceptance Criteria

- The workbench first viewport follows the reference's light canvas, left navigation, header/filter, metric, pipeline, action queue, platform, and company table composition.
- Main dashboard copy is Chinese and uses real state values from the existing API.
- All existing primary navigation actions remain usable.
- Company, content, delivery, and settings views retain their current functional controls.
- No text is clipped or wrapped one Chinese character per line at 1440px or 1280px desktop widths.
- No page-level horizontal overflow at 1440px, 1280px, or 390px.
- Existing UI contract tests, full Python tests, JavaScript syntax checks, and release audit continue to pass.
