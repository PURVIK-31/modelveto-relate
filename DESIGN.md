---
name: ModelVeto
description: Trust the lineage, not the label.
colors:
  ink: "#111827"
  ink-2: "#4b5565"
  ink-3: "#667085"
  line: "rgb(17 24 39 / 0.08)"
  line-strong: "rgb(17 24 39 / 0.14)"
  raised: "#f5f7fa"
  paper: "#ffffff"
  night: "#05070d"
  night-panel: "#070b16"
  sky: "#0ea5e9"
  sky-ink: "#0369a1"
  sky-soft: "#eaf6fd"
  block: "#b42318"
  block-soft: "#fef3f2"
  unknown: "#a15c07"
  unknown-soft: "#fffaeb"
  pass: "#067647"
  pass-soft: "#ecfdf3"
typography:
  verdict:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "56px"
    fontWeight: 500
    lineHeight: 1
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 500
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  wordmark:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 600
    letterSpacing: "-0.01em"
  lead:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.625
  body:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.375
  control:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  label:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
  stat:
    fontFamily: "Geist Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 500
    lineHeight: 1
  mono:
    fontFamily: "Geist Mono Variable, ui-monospace, SFMono-Regular, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
rounded:
  md: "6px"
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  full: "9999px"
spacing:
  1: "4px"
  2: "8px"
  3: "12px"
  4: "16px"
  6: "24px"
  8: "32px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "0 16px"
    height: "40px"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "36px"
  button-secondary-hover:
    backgroundColor: "{colors.raised}"
  link-action:
    textColor: "{colors.sky-ink}"
    typography: "{typography.control}"
    rounded: "{rounded.lg}"
    padding: "0 8px"
    height: "32px"
  link-action-hover:
    backgroundColor: "{colors.sky-soft}"
  input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "40px"
  stage-tab:
    textColor: "{colors.paper}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    height: "36px"
  stage-tab-active:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
  path-chip:
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
  path-chip-terminal:
    backgroundColor: "{colors.sky-soft}"
    textColor: "{colors.sky-ink}"
  badge-block:
    backgroundColor: "{colors.block-soft}"
    textColor: "{colors.block}"
    rounded: "{rounded.md}"
    padding: "0 10px"
    height: "28px"
  badge-unknown:
    backgroundColor: "{colors.unknown-soft}"
    textColor: "{colors.unknown}"
    rounded: "{rounded.md}"
  badge-pass:
    backgroundColor: "{colors.pass-soft}"
    textColor: "{colors.pass}"
    rounded: "{rounded.md}"
  panel:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.2xl}"
    padding: "24px 32px"
  status-strip-connecting:
    backgroundColor: "{colors.sky-soft}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    padding: "12px 16px"
  banner-error:
    backgroundColor: "{colors.unknown-soft}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    padding: "12px 16px"
  hash-chip:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
    rounded: "{rounded.xl}"
    padding: "10px 12px"
  hash-chip-match:
    backgroundColor: "{colors.sky-soft}"
  stat-cell:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.stat}"
    padding: "12px 16px"
---

# Design System: ModelVeto

## Overview

**Creative North Star: "Lineage Under a Night Sky"**

A white work surface under one night band. A model's ancestry is read like a constellation, star to star, and the verdict is read off the line. The page is quiet: ink text on white, hairlines at 8%, toned semantic color for verdicts, and a single sky-blue accent that only ever means "this is the traced path, the selection, focus, or where you are".

Density is that of a working tool, not a landing page: 13-14px controls, sentence case, weights 400-600, minimal copy. Hierarchy comes from scale (a 56px verdict word against 14px body) rather than from color or decoration. The night band at the top (user-pinned) is the one atmospheric element; everything below it is plain paper.

**Key Characteristics:**
- One night band at the top, black to navy to sky to white, with static white stars.
- White paper with ink text and 8% hairlines; flat, bordered panels.
- Sky blue is the only accent and is reserved for path, selection, focus and active stage.
- Verdicts carry an icon and the word as well as color; never color alone.
- Geist for UI, Geist Mono only for ids, hashes and Cypher.

## Colors

A cool ink-on-white neutral ramp, one sky accent, and three toned verdict hues, each with a soft tint.

### Primary
- **Sky** (`sky`): lines and fills only: traced-path edges (3px) and solid traced-path nodes in the graph, path chips, the active stage number, selection dots, the focus ring (2px, 2px offset), and the 30% inset ring on a matching hash chip. Too light for text on white.
- **Sky Ink** (`sky-ink`): sky when it is text or a small glyph: inline actions ("Trace 2 hops", example presets), the terminal path chip label, graph path-edge labels, the spinner in the backend-connecting strip.
- **Sky Mist** (`sky-soft`): fill behind the terminal path chip, hovered sky actions, the backend-connecting strip, before/after hash chips that match, the selected reason row and the simulated candidate row (at 60%).

### Semantic
- **Block Red** (`block` / `block-soft`), **Unknown Amber** (`unknown` / `unknown-soft`), **Pass Green** (`pass` / `pass-soft`): verdicts, severities and verification status. Text in the strong hue on the soft tint with a 20-25% inset ring of the same hue. Bare strong-hue icons (18px, no tint) mark per-requirement checks in the candidate table. In the lineage graph a BLOCK node on the traced path is filled solid block red; off-path verdict nodes keep the soft tint with a strong-hue border. Amber soft also marks every "Synthetic" label and the API-error banner.

### Neutral
- **Ink** (`ink`): primary text, primary button fill.
- **Ink 2** (`ink-2`): secondary text, inactive segmented options.
- **Ink 3** (`ink-3`): labels, meta lines, counts.
- **Hairline** (`line`) / **Hairline Strong** (`line-strong`): panel borders and dividers / input borders and secondary-button rings.
- **Raised** (`raised`): segmented-control track, hover fill, inset cards in the inspector.
- **Night** (`night`) / **Night Panel** (`night-panel`): top of the night band / the track behind the stage tabs and data-source switch, with a white/10 ring.

### Named Rules
**The One Sky Rule.** Sky appears only for the traced path, the selection, focus, the active stage, and the state the user is waiting on or checking (the backend-connecting strip, matching before/after hashes). A sky-colored thing is always something the user is following, has chosen, or is waiting for.

**The Sky-Ink Rule.** Sky blue (`sky`) never sets text on white; text in the accent uses `sky-ink`.

**The Never-Color-Alone Rule.** A verdict is always the word plus its icon (CircleSlash, CircleAlert, CircleCheck, Info, 1.5 stroke) plus the tone.

## Typography

**Display Font:** Geist Variable (with ui-sans-serif, system-ui)
**Body Font:** Geist Variable, with `ss01` and `cv11` feature settings
**Label/Mono Font:** Geist Mono Variable (with ui-monospace, Consolas), self-hosted via @fontsource-variable

**Character:** One neutral grotesque carrying everything at modest weights; mono is a data marker, not a style.

### Hierarchy
- **Verdict** (500, 56px, 1, -0.03em): the BLOCK / PASS / UNKNOWN word on the audit stage with a 36px icon; the medium variant (28px / -0.01em, 22px icon) sets the before verdict in the simulation and the claimed = recomputed pair in the certificate replay, separated by a 28px ink-3 "=" or "≠".
- **Headline** (500, 28px, tight, -0.01em): the subject model name (the page h1).
- **Wordmark** (600, 19px, -0.015em): "Model" in white + "Veto" in sky, beside the brand mark in the night band; the only 600 weight. It echoes the logo's two-tone wordmark.
- **Lead** (400, 15px, relaxed, max 72ch): the lead reason under the verdict.
- **Body** (400, 14px, snug): reason messages, inputs, primary buttons, stage tabs.
- **Control** (400, 13px): secondary buttons, segmented options, path chips, section headings inside panels.
- **Label** (400, 12px): field labels, meta lines, counts; sentence case, never uppercase or letter-spaced.
- **Stat** (500, 22px, 1, tabular): counts in the certificate replay's stat grid, label below in 12px ink-3.
- **Mono** (400, 11-13px): revision ids, short SHAs, slot ids, application ids, Cypher.

### Named Rules
**The Mono-Is-Data Rule.** Geist Mono sets only identifiers, hashes and Cypher. Prose and labels are always Geist.

**The Tabular Rule.** Counts and version strings use `font-variant-numeric: tabular-nums`.

## Layout

Single page, max 1600px wide, gutters 16 / 24 / 32px (mobile / sm / lg). The night band is absolutely positioned behind the top 340px; the header sits in it, and the white subject panel floats where the band fades to white (48px below the header from sm up). Below that, the stage area swaps with the AUDIT / EXPLAIN / REPLACE / VERIFY navigation. The work stages use a two-column grid, main column plus a 360px inspector (`minmax(0,1fr) 360px`) from lg, stacking below lg. Spacing follows the 4px Tailwind step: 8 and 12px inside controls, 24px between panels, 24-32px panel padding. On mobile the stage tabs drop to a full-width 4-column row and, after an audit, the subject form folds to one line (target id in mono, policy below in 12px ink-3) with a secondary Edit button; from sm the full form shows. The candidate table's requirement-check columns appear only from md (768px); below md the row keeps rank, candidate, verdict badge and Simulate.

## Elevation & Depth

Flat by default: panels are white with an 8% hairline border and no shadow. Depth comes from the night band and from exactly one floating element.

### Shadow Vocabulary
- **Float** (`box-shadow: 0 12px 32px rgba(5,7,13,0.10), 0 1px 2px rgba(5,7,13,0.06)`): the subject panel that sits on the band's fade. Nowhere else.
- **Thumb** (`box-shadow: 0 1px 2px rgba(16,24,40,0.08)`): the selected option of a light segmented control.

### Named Rules
**The One Float Rule.** Only the subject panel floats. Every other container is a bordered flat panel.

## Shapes

Soft, modest corners scaled to size: 6px for badges and segmented options, 8px for buttons, inputs and chips, 12px for segmented tracks, inset cards and banners, 16px for panels. Fully round only for status dots, stage numbers and the path connectors. Borders are hairlines or inset rings, never heavy strokes. The lineage canvas carries a faint dot grid: 1px dots in ink at 8% (`line`) every 22px.

## Components

### Landing page (`/`)
- A persuade surface in the same world: the night band is taller (760–820px, star field scaled to match), with a 56px white headline, a 18px white/75 lead and one primary "Start now" action. The button is a sky-ink fill (white text at about 5.9:1); it routes to the workspace at `/app`.
- The hero visual is a product preview, not an illustration: a white card showing the real canonical demo result (BLOCK, traced path, PASS replacement under publisher-documented-origin@1), labeled as real and "Not legal advice".
- Below: the four stages in a hairline-divided grid, a "what it is, and what it is not" block with the canonical store counts, and a night-colored closing call to action.

### Brand
- **Logo source:** the owner-supplied ModelVeto logo, which pairs a layered model stack, graph nodes and a sky shield with a check against the two-tone wordmark. Assets in `frontend/public/brand/` are trimmed, unaltered crops of it.
- **Mark** (`modelveto-mark*.png`): always on a white or very light ground. Its nodes and check are transparent, so on the night band it sits on a 36px white tile with a 10px radius, holding a 28px mark, and no shadow. It also appears at 48px above empty states, and as the favicon (32/64) and Apple touch icon (180, white ground).
- **Full logo** (`modelveto-logo.png`): light surfaces only (README, docs, the 1200×630 `og-image.png`). Never place it on the night band: its "Model" ink is near-black.
- Never recolor, redraw, stretch or add effects to either asset.

### Buttons
- **Shape:** gently rounded (8px).
- **Primary:** ink fill, white 14px medium text, 40px tall, 16px side padding, 16px lucide icon at 1.5 stroke; hover ink at 90%, active scale 0.98, disabled 60% opacity. One per view ("Run audit"). The label carries the state rather than a second control: a spinner and "Running" while busy, "Waiting for backend" while connecting, and "Retry in Ns" (counting down, disabled) during a Retry-After cooldown. Nothing retries automatically.
- **Secondary:** white with an inset strong-hairline ring, 13px ink text, 36px tall; hover raised fill. Used for Edit, Simulate, Verify offline, Reconnect and the offline-data escapes.
- **Sky action:** borderless 13px sky-ink text, 28-32px tall, hover sky-soft fill; for "Trace n hops" and example presets.

### Chips
- **Path chip:** 32px, 8px radius, 13px. Each node has a 8px dot ringed in sky; the terminal (offending) node is filled sky on a sky-soft chip with sky-ink text. Chips are joined by 2px sky connectors (horizontal from sm, vertical on mobile).
- **Verdict badge:** 28px (24px small), 6px radius, soft tint, strong-hue text and icon, 20-25% inset ring of the same hue.

### Requirement checks
One centered column per policy requirement in the candidate table, short sentence-case header in 12px ink-3. Each cell is a bare 18px icon at 1.5 stroke in the strong hue (CircleCheck pass, CircleSlash block, CircleAlert unknown) with the word as screen-reader text and title; an en dash in ink-3 when absent. Hidden below md.

### Cards / Containers
- **Corner Style:** 16px.
- **Background:** white; inset sub-cards use raised.
- **Shadow Strategy:** none (see The One Float Rule).
- **Border:** 1px `line`; internal rows divided by `line`.
- **Internal Padding:** 24px, 32px from sm.

### Inputs / Fields
- **Style:** 40px, 8px radius, 1px `line-strong` border, white, 14px ink; ids in mono 13px. Label above in 12px ink-3.
- **Focus:** border turns sky plus the global 2px sky outline at 2px offset. Hover darkens the border to ink at 25%.

### Status strips and banners
- **Backend connecting:** 12px radius, sky-soft fill, 12px 16px padding, `role="status"`. A 16px sky-ink spinner, "Starting the backend" in 14px ink, then the wake-up note and attempt count in ink-2; a secondary button on white ("Explore real evidence offline") at the far end.
- **API error:** same shape on unknown-soft, `role="alert"`; message in 14px ink, a 12px ink-2 line saying no verdict is shown without the backend, then secondary buttons (Reconnect when the backend is unavailable, plus the offline-data escapes).

### Rollback hash figure
Before → During → After as three 12px-radius chips joined by 14px ink-3 arrows. Each chip: a 12px ink-3 label over the first 10 hash characters in 13px mono. When before and after match, those two chips are sky-soft with a 1px inset sky ring at 30%; the During chip (the transaction state) stays raised. A 12px ink-3 caption states whether they matched.

### Certificate replay
Claimed and recomputed verdicts side by side as medium verdict marks with "=" or "≠" between. Below, the checked counts form a flex grid of white cells separated by 1px hairline gaps inside a 12px-radius bordered frame; each cell is at least 128px (about a third of the row), stat figure over its label.

### Navigation
- **Stage tabs:** inside the night band on a night-panel track (12px radius, 4px padding, white/10 ring). Inactive: white at 75%, hover white/10 fill. Active: white pill with ink text and a sky-filled number disc; completed stages show a white check disc. `aria-current="step"`.
- **Data-source switch:** same track, 32px options, active white.

### Lineage canvas
Cytoscape constellation on the dot-grid canvas. Nodes are 16px white circles with a 2px border; the application is an ink rounded square, slots and gaps are diamonds. On the traced path nodes are solid sky (a BLOCK node is solid block red) and edges widen to 3px sky with sky-ink labels; off-path nodes drop to 55% opacity and edges to 50%. The selected node is ink with a 4px sky border. Labels are 14px Geist on a white text background; edge labels 11px mono. A keyboard row of node buttons sits under the canvas behind a hairline.

### Night Band (signature)
A 340px gradient (`#05070d` 0%, `#070b16` 30%, `#0d1b33` 52%, `#1f4f7a` 70%, `#7cc8ee` 86%, `#ffffff` 100%) with ~220 static white SVG stars from a seeded generator, masked to fade out by 78%. Decorative and `aria-hidden`. No twinkle or parallax.

### Motion
One authored moment: when a verdict lands, its letters cascade in (420ms, 45ms stagger, rise 0.35em with 3px blur clearing), then the traced-path chips rise in one by one (420ms, 90ms stagger). Stage switches rise 8px over 360ms. All on `cubic-bezier(0.22, 1, 0.36, 1)`, and all disabled under `prefers-reduced-motion`.

## Do's and Don'ts

### Do:
- **Do** keep sky for the traced path, selection, focus, the active stage and the state being waited on or checked, and use `sky-ink` whenever the accent is text.
- **Do** pair every verdict tone with its word and icon; where only the icon shows (requirement checks), carry the word as screen-reader text and title.
- **Do** label synthetic data with the amber soft "Synthetic" tag wherever it appears.
- **Do** set ids, SHAs and Cypher in Geist Mono and everything else in Geist, sentence case, weights 400-600.
- **Do** keep containers flat and bordered (`line`, 16px radius); only the subject panel floats.
- **Do** put transient state into the primary button's label ("Waiting for backend", "Retry in Ns") instead of adding controls.

### Don't:
- **Don't** add a second accent hue or use semantic red/amber/green for decoration.
- **Don't** use uppercase, letter-spaced labels or kicker lines above headings.
- **Don't** animate the night band or add effects beyond the verdict cascade and path rise.
- **Don't** add shadows to ordinary panels or cards.

---

Craft rules adapted in part from unslop by Damir Sokolovsky (@heydamir), CC BY 4.0: https://github.com/heydamir/unslop
