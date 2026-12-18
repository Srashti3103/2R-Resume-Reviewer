---
name: "SmartHire Precision"
description: "A clean, trustworthy light-mode SaaS design system built around deep navy-indigo, crisp typographic hierarchy, and structured progressive disclosure for AI resume analysis."
---

## Overview

SmartHire Precision is designed for college students, fresh graduates, and software engineers navigating high-stakes job applications. The aesthetic balances authoritative clarity with approachable guidance: generous white and cool-tinted surfaces, deep navy-indigo primary actions, and restrained semantic accents that highlight skill matches and gaps without visual noise. Every screen prioritizes scan speed, transparent scoring, and calm confidence—feeling like a modern commercial AI productivity tool rather than an academic prototype.

## Colors

The palette anchors on a deep navy-indigo primary (`#00236F` / `#1E3A8A`) paired with ultra-clean cool-white surfaces (`#FAF8FF` and `#FFFFFF` cards). Semantic status tokens—emerald green for matched skills and strong scores, warm amber for partial or related matches, and crimson for missing critical requirements—are reserved strictly for data feedback and validation states, never decoration.

- **Primary:** Deep Navy-Indigo (`#00236F`) and Indigo Container (`#1E3A8A`) for primary actions, active navigation states, and key score indicators.
- **Surfaces:** Layered cool-white canvas (`#FAF8FF`) with crisp pure white (`#FFFFFF`) elevated cards and subtle slate-tinted containers (`#F4F3FA`, `#EEEDF4`).
- **Semantic Status:** Emerald (`#15803D`) for verified skill matches, Amber (`#B45309`) for related/partial skills, and Crimson (`#BA1A1A`) for missing requirements and errors.

```yaml
colors:
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  info: "#1D4ED8"
  on-info: "#FFFFFF"
  info-container: "#DBEAFE"
  on-info-container: "#1E3A8A"
  light:
    primary: "#00236F"
    on-primary: "#FFFFFF"
    primary-container: "#1E3A8A"
    on-primary-container: "#FFFFFF"
    primary-soft: "#DCE1FF"
    on-primary-soft: "#00164E"
    secondary: "#555D7E"
    on-secondary: "#FFFFFF"
    secondary-container: "#D0D8FF"
    on-secondary-container: "#111A37"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FAF8FF"
    on-background: "#1A1B21"
    surface: "#FAF8FF"
    surface-dim: "#DAD9E1"
    surface-bright: "#FAF8FF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F4F3FA"
    surface-container: "#EEEDF4"
    surface-container-high: "#E9E7EF"
    surface-container-highest: "#E3E1E9"
    on-surface: "#1A1B21"
    surface-variant: "#E1E1EF"
    on-surface-variant: "#444651"
    outline: "#757682"
    outline-variant: "#C5C5D3"
    inverse-surface: "#2F3036"
    inverse-on-surface: "#F1F0F7"
```

## Typography

A three-role technical font pairing ensures effortless readability across marketing copy, dense skill matrices, and resume snippets. **Red Hat Text** brings geometric precision to headlines and KPIs; **Instrument Sans** delivers crisp legibility for body text, forms, and navigation; **Spline Sans Mono** handles match percentages, timestamps, and extracted skill tags. All numeric metrics and percentages use `tabular-nums`.

```yaml
typography:
  display-lg:
    fontFamily: "Red Hat Text"
    fontSize: 48px
    fontWeight: 700
    lineHeight: 56px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Red Hat Text"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 38px
    letterSpacing: -0.3px
  headline-lg:
    fontFamily: "Red Hat Text"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.3px
  headline-lg-mobile:
    fontFamily: "Red Hat Text"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.2px
  headline-md:
    fontFamily: "Red Hat Text"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.2px
  headline-sm:
    fontFamily: "Red Hat Text"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.1px
  title-lg:
    fontFamily: "Red Hat Text"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: 0px
  title-md:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  title-sm:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop screens use a 12-column fluid grid inside a `max-w-7xl` container (or a fixed 260px persistent sidebar paired with a fluid main workspace on dashboard views). Mobile and tablet breakpoints (`< 768px`, `< 1024px`) collapse multi-column grids to single-column stacks and tuck the sidebar behind a clean top bar drawer toggle. An 8px base rhythm (with 4px micro-steps) governs all padding and gaps.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

SmartHire relies on tonal surface stepping paired with whisper-quiet hairline borders (`outline-variant` at low opacity) and subtle ambient shadows (`0 1px 3px rgba(17, 26, 55, 0.04), 0 6px 16px rgba(17, 26, 55, 0.03)`). Cards sit as pure white (`surface-container-lowest`) over the cool-tinted canvas (`surface`) so hierarchy reads effortlessly without heavy drop shadows or glassmorphism.

## Shapes

Consistent, friendly-yet-professional corner radii soften data-dense views. Interactive buttons and form inputs use `8px` (`DEFAULT`); dashboard cards and panels use `12px` (`md`) or `16px` (`lg`); status badges and skill chips use `full` pill radii.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Interactions are crisp and purposeful: hover and focus transitions complete in `120ms`, while tab switches and expandable evidence drawers ease smoothly in `200ms`. Nothing bounces or loops for decoration.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Encouraging, analytical, and direct—never condescending or buzzword-heavy.
- **Capitalisation:** Sentence case for headings, form labels, and table headers; concise verb-noun phrases for action buttons (`Analyze Resume`, `Download Report`, `Save Analysis`).
- **Terminology:** Consistently use *Match Score*, *Matched Skills*, *Missing Skills*, and *AI Recommendations* across all views.
- **Numbers & Dates:** Match percentages render as integers (`78%`) with `tabular-nums`; dates use short month format (`Dec 14, 2026`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
