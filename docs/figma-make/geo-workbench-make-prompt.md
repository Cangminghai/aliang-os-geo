# 阿良OS-GEO Prompt For Figma Make

Create a desktop web application called 阿良OS-GEO for an enterprise GEO delivery team.

This is an operational product, not a marketing landing page. The product manages multiple companies, company knowledge, GEO content generation, human review, publication, platform indexing detection, and delivery reports.

Do not copy the current website's visual design. Make your own professional design decisions for layout, visual hierarchy, typography, colors, icons, spacing, component shapes, charts, and interaction patterns. Prioritize clarity, scanability, alignment, accessibility, and efficient repeated use. Do not use decorative elements that do not help users complete work.

## Primary Navigation

Create these top-level areas:

1. Workbench Overview
2. Companies
3. Delivery Workflow
4. GEO Detection
5. System Settings

The Workbench Overview is global. It summarizes the whole system and must not be treated as a page inside one company.

## Workbench Overview

Design a complete first-viewport desktop screen at approximately 1440 x 900.

The overview must help a delivery operator answer:

- How many companies are in the system?
- Which companies are currently being delivered?
- Which companies are delivered?
- Which companies are blocked or require attention?
- How many articles were generated, reviewed, published, and indexed?
- Which platforms have the strongest exposure and indexing performance?
- What should be handled next?

Include functional data surfaces for:

- Company delivery summary with company name, industry, delivery volume, status, indexing rate, exposure, last update, and next action.
- Publication pipeline and result summary, including draft generation, human review, publication confirmation, publication receipt, and failure states.
- Platform exposure and indexing summary, including platform name, publication count, indexed count, and calculated indexing ratio.
- A queue of actionable risks and pending tasks. Each task must lead to the relevant page or workflow step.
- Time-range filtering and company-scope filtering.
- Empty, loading, error, blocked, and completed states.

The dashboard data must feel connected to the operational workflow, not like unrelated decorative charts.

## Companies

Support management of multiple companies.

The company area must include:

- Searchable and vertically scrollable company list or table.
- Company grouping by business attributes such as finance, physical home, medical aesthetics, local services, and education.
- Add-company action located in the company list area.
- Company name, brand name, industry, delivery status, delivery volume, exposure, indexing ratio, and last activity.
- Company detail with four separate parallel sections:
  - Basic Information
  - Brand Facts
  - Optimization Direction
  - Competitor Configuration
- Basic Information should include legal company name, products or services, regional terms, and optimization keywords.
- Do not put Optimization Direction inside Basic Information.
- Company knowledge must have a default reading mode and an explicit editing mode. Reading mode displays confirmed facts, evidence, and references. Editing is only possible after entering editing mode.
- The underlying company information may be stored as structured Markdown knowledge files, but file paths must not be exposed in the normal interface.

## Delivery Workflow

Represent the complete delivery chain:

1. Company and product intake
2. Strategy and keyword planning
3. Online article generation
4. Quality review
5. Human confirmation
6. Publication channel selection
7. Publication and receipt tracking
8. Link survival checks
9. GEO detection
10. Delivery report

Article generation must support multiple online API providers. Local model usage is not required.

Publication channels are intentionally not connected yet, but the interface must reserve a clear integration area for future media APIs. That area should support future data such as media name, API status, price, category, account, publishing requirements, and operational notes.

## GEO Detection

Include workflows for:

- T+ detection.
- Link inspection and link survival.
- Platform exposure measurement.
- Indexed result measurement.
- Indexing ratio calculation.
- Branch decision after detection.
- Supplementary publication.
- Re-test and final delivery gate.
- Formal delivery report.

Detection results must feed back into the delivery workflow and company-level status.

## System Settings

Include management views for:

- Online model providers and API status.
- Article generation configuration.
- Future publication and media adapters.
- Detection platforms.
- Scheduled jobs.
- Database and workspace status.
- Environment verification and delivery-gate readiness.

## Interaction Requirements

- Navigation must preserve the user's current context.
- Company selection must update company-specific pages and data.
- Overview filters must update displayed metrics and tables.
- Buttons must represent real actions, not decorative controls.
- Tables and charts must have understandable labels and states.
- Long company names, large numbers, missing data, failed requests, and blocked workflows must remain readable.
- Design both the normal state and important exception states.
- Keep the information hierarchy obvious for a person who uses the system repeatedly during daily delivery work.

Generate one complete Workbench Overview screen first. Treat it as the product reference screen. Do not generate five unrelated visual styles. The remaining pages should later inherit the same component and interaction language.
