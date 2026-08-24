# GEO Complete Workstation UI Implementation Plan

## Goal

Replace the legacy folder-style frontend shell with the approved global-first product UI while preserving the existing backend workflow and DOM contracts.

## Tasks

1. Add a static UI contract test for the global-first split navigation and overview containers.
2. Replace the sidebar HTML with an SVG icon sprite, primary rail, and contextual navigation.
3. Add the new global overview surface and retain hidden compatibility hooks needed by existing workflow logic.
4. Add pure overview rendering helpers for metrics, line chart, donut, company table, and platform performance.
5. Update view activation and header behavior for the new information architecture.
6. Append a scoped product design layer to CSS and normalize company, content, delivery, and settings views.
7. Run Python tests, JavaScript syntax checks, release audit, start the service, and verify desktop/mobile screenshots.

