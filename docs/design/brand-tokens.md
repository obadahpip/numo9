# Brand tokens

A-10-T01 · Deliverable A-10 (design system & localisation baseline) · evolved in Z-02-T01
(enterprise design system) and Z-03 (banknote light, web only).

!!! note "Web and mobile differ since Z-03"
    `tokens.json` is what the mobile apps use. The web apps and the website use it with the
    overrides of `tokens/themes/light.json` and the product tones of `tokens/note-tokens.json`:
    ink on white instead of slate, a light sidebar, Radio Canada, larger text and rounder corners.
    How they are used: [Look and movement](banknote-light.md). Where the two differ, the tables
    below give both, and the contrast tables are those of the web.

The Numo9 brand is a **black wordmark on yellow** with the tagline "Numbers build a brighter
tomorrow". Z-02 keeps that identity and turns it into a restrained enterprise system: cool slate
working surfaces, a near-black application chrome, and yellow used **strategically** — primary
actions, active navigation and key highlights only.

| File | What it holds |
|---|---|
| `packages/ui/tokens/tokens.json` | Every token, light appearance, W3C Design Tokens (DTCG) format — the single source of truth |
| `packages/ui/tokens/themes/light.json` | Light appearance of the web: overrides of existing tokens only (Z-03) |
| `packages/ui/tokens/note-tokens.json` | The product tones of the web (Z-03) |
| `packages/ui/tokens/themes/dark.json` | Dark appearance: overrides of existing tokens only (semantic colours and elevation) |
| `packages/ui/tokens/contrast-pairs.json` | Foreground/background pairs screens may combine, each checked ≥ 4.5 : 1 |
| `packages/ui/tokens/contrast-pairs-dark.json` | The same roles, checked with the dark overrides applied |
| `packages/ui/tokens/note-contrast-pairs.json` | Text on the product tones (web only), checked in light and in dark |
| `mobile/src/theme/tokens.dark.json` | Expo apps' dark theme, aliasing the same palette (see *Mobile* below) |

Generated, never edited by hand: `src/styles/tokens.css`, `theme.css`, `appearance.css`, `web.css`
(`pnpm --filter @numo9/ui run tokens`) and `mobile/src/theme/tokens.ts`
(`pnpm --filter @numo9/mobile tokens`).

## Using the tokens in Figma

The file is plain DTCG JSON, so it loads into Figma as variables:

1. Figma → **Local variables** → **Import** (DTCG JSON), or the *Tokens Studio for Figma* plugin →
   *Load from file*.
2. Pick `packages/ui/tokens/tokens.json`, then `tokens/themes/dark.json` as a second mode of the
   `semantic` collection. Groups become collections: `color` (primitives), `semantic` (role aliases
   that reference the primitives), `font`, `space`, `radius`, `elevation`.
3. Designers bind fills and strokes to **semantic** variables only; primitives are not used on
   screens.

Re-import after every change; never edit values in Figma without changing the files.

## Colour

### Direction

These are the values of `tokens.json` (mobile). On the web since Z-03:

| Role | Web value |
|---|---|
| Brand accent, the next action | `#FFD100` |
| Application background and primary surface | `#FFFFFF` |
| Sidebar | `surface.default`, light; the selected module wears its tone |
| Primary text, links | `#111111` |
| Secondary text | `#525965` / `#5B626D` |
| Borders | `#E6E8EB` |
| Success / warning / information text | `#166534` / `#92400E` / `#1D4ED8` (one step darker, to read on every tint) |

| Role | Value | Token |
|---|---|---|
| Brand accent (UI) | `#F5C518` | `color.yellow.400` → `semantic.surface.accent` |
| Primary dark | `#111827` | `color.neutral.950` → `semantic.text.onAccent`, `semantic.border.focus` |
| Sidebar | `#15171C` | `color.ink.900` → `semantic.surface.inverse` |
| Application background | `#F7F8FA` | `color.neutral.50` → `semantic.surface.canvas` |
| Primary surface | `#FFFFFF` | `color.neutral.0` → `semantic.surface.default` |
| Primary text | `#17212E` | `color.neutral.900` → `semantic.text.default` |
| Secondary text | `#556275` / `#627084` | `semantic.text.muted` / `semantic.text.subtle` |
| Borders | `#E2E8F0` | `color.neutral.200` → `semantic.border.default` |
| Success | `#16A34A` (fills, icons) · `#15803D` (text) | `color.green.600` · `semantic.text.success` |
| Warning | `#B45309` | `semantic.text.warning` |
| Error | `#DC2626` (borders) · `#B91C1C` (text) | `semantic.border.danger` · `semantic.text.danger` |
| Information | `#2563EB` | `semantic.text.info` |

Validation against the starting values: `#64748B` secondary text measures 4.47 : 1 on the
`#F7F8FA` canvas and fails AA, so captions use `#627084` (4.74 : 1) and help text `#556275`
(5.83 : 1). `#16A34A` is 3.3 : 1 on white, so it is reserved for icons and fills; success text uses
`#15803D`. `#DC2626` text on its own tint is 4.41 : 1, so error text uses `#B91C1C` and `#DC2626`
stays the invalid-field border (non-text, ≥ 3 : 1).

### Brand and primitives

| Token | Value | Notes |
|---|---|---|
| `color.brand.yellow` | `#FFD100` | Logo and marketing only (unchanged; the website's 7 : 1 brand pairs still use it) |
| `color.brand.black` | `#111111` | Logo wordmark only |
| `color.yellow.50 … 950` | `#FEFAEA` … `#2A2109` | 400 = UI accent `#F5C518`; 800 (`#715704`) is the darkest text-safe yellow on light surfaces |
| `color.neutral.0 … 950` | `#FFFFFF` … `#111827` | Cool slate for light working surfaces |
| `color.ink.50 … 950` | `#F3F4F6` … `#0E0F13` | Near-black chrome: the sidebar (900) and the dark appearance |
| `color.red / green / amber / blue` | 50, 100, 400, 600–800, 950 | Feedback; 400 and 950 serve the dark appearance |

No primitive step was removed; existing utilities (`bg-yellow-50`, `text-neutral-600` …) still
resolve, to the evolved values.

### Semantic roles (what screens use)

| Role | Light | Dark | Used for |
|---|---|---|---|
| `surface.default` | `#FFFFFF` | `#15171C` | Cards, panels, tables, dialogs |
| `surface.canvas` *(new)* | `#F7F8FA` | `#0E0F13` | Application background (`html`) |
| `surface.subtle` | `#FAFBFC` | `#1A1C22` | Table header, secondary panels |
| `surface.muted` | `#F1F4F7` | `#1F2229` | Hovered rows, wells, read-only fields |
| `surface.inverse` | `#15171C` | `#0E0F13` | Sidebar and dark chrome |
| `surface.inverseHover` | `#1F2229` | `#1A1C22` | Hovered sidebar item |
| `surface.inverseActive` *(new)* | `#2C3038` | `#1F2229` | Selected sidebar item (with the yellow indicator) |
| `surface.accent` | `#F5C518` | `#F5C518` | Primary button, active indicator |
| `surface.accentHover` | `#E0B10C` | `#F8D652` | Primary button hover / pressed |
| `surface.accentSubtle` | `#FEFAEA` | `#2A2109` | Selected row, highlighted notice |
| `surface.overlay` *(new)* | `#0E0F13` 40 % | `#000000` 64 % | Scrim behind dialogs, drawers, sheets |
| `text.default` | `#17212E` | `#E6E8EC` | Body text and headings |
| `text.muted` | `#556275` | `#A3AAB6` | Secondary and help text |
| `text.subtle` | `#627084` | `#858D9A` | Placeholders, captions, column headers |
| `text.onAccent` | `#111827` | `#111827` | Text on yellow |
| `text.inverseAccent` | `#F5C518` | `#F5C518` | Active sidebar icon |
| `border.default` | `#E2E8F0` | `#2C3038` | Card, table and input borders |
| `border.subtle` *(new)* | `#F1F4F7` | `#1F2229` | Row dividers inside a surface |
| `border.focus` | `#111827` | `#F5C518` | 2 px focus ring, 2 px offset |

## Appearance: light, dark, system

`@numo9/ui/styles.css` imports `appearance.css`. The appearance is chosen on `<html>`:

| `data-theme` | Result |
|---|---|
| *(absent)* or `"light"` | Light (default — no screen changes until an appearance is chosen) |
| `"dark"` | Dark |
| `"system"` | Follows `prefers-color-scheme` |

Only the semantic custom properties (and elevation) are re-declared, so every Tailwind utility
(`bg-surface`, `text-fg-muted`, `border-border` …) switches automatically. Components must not
hard-code colours or use primitive utilities if they are to work in dark. The user's choice is a
per-user preference (shell work, Z-03); it must not be shared across organisations.

## Mobile

The Expo apps generate `mobile/src/theme/tokens.ts` from `tokens.json` plus
`mobile/src/theme/tokens.dark.json`. Z-02-T01 realigned that dark file to the web dark palette
(ink surfaces, the same status and accent values). One deliberate difference: on mobile
`surface.inverse` stays the *flip* surface (light in dark mode) because selected chips, the
snackbar and the offline bar use it that way; on the web it is the sidebar.

## Contrast check

`pnpm --filter @numo9/ui run contrast` (light) and `pnpm --filter @numo9/ui run contrast:dark`
(dark) check every pair with the WCAG 2.1 formula and fail CI below **4.5 : 1**. They also fail when
a pair names an unknown, non-colour or translucent token, and when a theme overrides a token that
`tokens.json` does not define.

### Light

| Foreground | Background | Colours | Ratio | Use |
|---|---|---|---|---|
| `text.default` | `surface.default` | `#111111` on `#FFFFFF` | 18.88:1 | Body text |
| `text.default` | `surface.subtle` | `#111111` on `#FAFAFB` | 18.10:1 | Body text |
| `text.default` | `surface.muted` | `#111111` on `#F0F1F3` | 16.71:1 | Body text |
| `text.default` | `surface.accentSubtle` | `#111111` on `#FFF9DB` | 17.83:1 | Body text |
| `text.default` | `surface.dangerSubtle` | `#111111` on `#FEF2F2` | 17.26:1 | Body text |
| `text.default` | `surface.successSubtle` | `#111111` on `#F0FDF4` | 18.04:1 | Body text |
| `text.default` | `surface.warningSubtle` | `#111111` on `#FFFBEB` | 18.21:1 | Body text |
| `text.default` | `surface.infoSubtle` | `#111111` on `#EFF6FF` | 17.35:1 | Body text |
| `text.muted` | `surface.default` | `#525965` on `#FFFFFF` | 7.06:1 | Secondary and help text |
| `text.muted` | `surface.subtle` | `#525965` on `#FAFAFB` | 6.77:1 | Secondary and help text |
| `text.muted` | `surface.muted` | `#525965` on `#F0F1F3` | 6.24:1 | Secondary and help text |
| `text.muted` | `surface.accentSubtle` | `#525965` on `#FFF9DB` | 6.66:1 | Secondary and help text |
| `text.subtle` | `surface.default` | `#5B626D` on `#FFFFFF` | 6.15:1 | Placeholders, captions |
| `text.subtle` | `surface.subtle` | `#5B626D` on `#FAFAFB` | 5.90:1 | Placeholders, captions |
| `text.inverse` | `surface.inverse` | `#F3F4F6` on `#111111` | 17.16:1 | Top navigation text |
| `text.inverseMuted` | `surface.inverse` | `#A3AAB6` on `#111111` | 8.08:1 | Secondary text in the top navigation |
| `text.inverseAccent` | `surface.inverse` | `#FFD100` on `#111111` | 12.92:1 | Active navigation item: yellow on black |
| `text.inverse` | `surface.inverseHover` | `#F3F4F6` on `#25282E` | 13.42:1 | Hovered top-navigation control |
| `text.inverseAccent` | `surface.inverseHover` | `#FFD100` on `#25282E` | 10.11:1 | Hovered active navigation item |
| `text.onAccent` | `surface.accent` | `#111111` on `#FFD100` | 12.92:1 | Primary button: black on yellow |
| `text.onAccent` | `surface.accentHover` | `#111111` on `#F5C518` | 11.58:1 | Primary button: black on yellow |
| `text.accentStrong` | `surface.default` | `#111111` on `#FFFFFF` | 18.88:1 | Dark-yellow text on light surfaces |
| `text.accentStrong` | `surface.accentSubtle` | `#111111` on `#FFF9DB` | 17.83:1 | Dark-yellow text on light surfaces |
| `text.link` | `surface.default` | `#111111` on `#FFFFFF` | 18.88:1 | Links |
| `text.link` | `surface.subtle` | `#111111` on `#FAFAFB` | 18.10:1 | Links |
| `text.danger` | `surface.default` | `#B91C1C` on `#FFFFFF` | 6.47:1 | Error text |
| `text.danger` | `surface.dangerSubtle` | `#B91C1C` on `#FEF2F2` | 5.91:1 | Error text |
| `text.success` | `surface.default` | `#166534` on `#FFFFFF` | 7.13:1 | Success text |
| `text.success` | `surface.successSubtle` | `#166534` on `#F0FDF4` | 6.81:1 | Success text |
| `text.warning` | `surface.default` | `#92400E` on `#FFFFFF` | 7.09:1 | Warning text |
| `text.warning` | `surface.warningSubtle` | `#92400E` on `#FFFBEB` | 6.84:1 | Warning text |
| `text.info` | `surface.default` | `#1D4ED8` on `#FFFFFF` | 6.70:1 | Information text |
| `text.info` | `surface.infoSubtle` | `#1D4ED8` on `#EFF6FF` | 6.16:1 | Information text |
| `border.focus` | `surface.default` | `#111111` on `#FFFFFF` | 18.88:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.subtle` | `#111111` on `#FAFAFB` | 18.10:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.muted` | `#111111` on `#F0F1F3` | 16.71:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.accent` | `#111111` on `#FFD100` | 12.92:1 | Focus ring on light and yellow surfaces |
| `border.focusInverse` | `surface.inverse` | `#FFD100` on `#111111` | 12.92:1 | Focus ring on the top navigation |
| `text.default` | `surface.canvas` | `#111111` on `#FFFFFF` | 18.88:1 | Body text on the application background |
| `text.muted` | `surface.canvas` | `#525965` on `#FFFFFF` | 7.06:1 | Secondary text on the application background |
| `text.subtle` | `surface.canvas` | `#5B626D` on `#FFFFFF` | 6.15:1 | Captions on the application background |
| `text.link` | `surface.canvas` | `#111111` on `#FFFFFF` | 18.88:1 | Links on the application background |
| `text.danger` | `surface.canvas` | `#B91C1C` on `#FFFFFF` | 6.47:1 | Error text on the application background |
| `text.subtle` | `surface.muted` | `#5B626D` on `#F0F1F3` | 5.44:1 | Captions in hovered rows and wells |
| `text.inverse` | `surface.inverseActive` | `#F3F4F6` on `#3A3F47` | 9.63:1 | Selected sidebar item |
| `text.inverseMuted` | `surface.inverseHover` | `#A3AAB6` on `#25282E` | 6.32:1 | Secondary text on a hovered sidebar item |
| `text.inverseAccent` | `surface.inverseActive` | `#FFD100` on `#3A3F47` | 7.25:1 | Active sidebar icon on the selected item |
| `border.focus` | `surface.canvas` | `#111111` on `#FFFFFF` | 18.88:1 | Focus ring on the application background |
| `border.focusInverse` | `surface.inverseActive` | `#FFD100` on `#3A3F47` | 7.25:1 | Focus ring on the selected sidebar item |
| `note.sun.ink` | `note.sun.note` | `#3F3500` on `#FFE77B` | 9.86:1 | Text on a note |
| `note.sun.ink` | `note.sun.tint` | `#3F3500` on `#FFF2B8` | 10.84:1 | Text on a tinted panel |
| `note.sun.ink` | `note.sun.wash` | `#3F3500` on `#FFF9DB` | 11.52:1 | Text on the page band |
| `note.sun.deep` | `note.sun.wash` | `#7A6809` on `#FFF9DB` | 5.20:1 | Accent text on the page band |
| `text.default` | `note.sun.note` | `#111111` on `#FFE77B` | 15.26:1 | Selected row, tab or page |
| `text.default` | `note.sun.tint` | `#111111` on `#FFF2B8` | 16.77:1 | Hovered row |
| `text.muted` | `note.sun.wash` | `#525965` on `#FFF9DB` | 6.66:1 | Secondary text on the page band |
| `text.muted` | `note.sun.tint` | `#525965` on `#FFF2B8` | 6.27:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.sun.wash` | `#5B626D` on `#FFF9DB` | 5.81:1 | Captions on the page band |
| `text.subtle` | `note.sun.tint` | `#5B626D` on `#FFF2B8` | 5.46:1 | Captions on a tinted panel |
| `text.danger` | `note.sun.tint` | `#B91C1C` on `#FFF2B8` | 5.74:1 | Overdue figure in a hovered row |
| `text.link` | `note.sun.tint` | `#111111` on `#FFF2B8` | 16.77:1 | Link in a hovered row |
| `border.focus` | `note.sun.note` | `#111111` on `#FFE77B` | 15.26:1 | Focus ring on a note |
| `note.green.ink` | `note.green.note` | `#0B4221` on `#C6EBCE` | 8.91:1 | Text on a note |
| `note.green.ink` | `note.green.tint` | `#0B4221` on `#DFF4E3` | 10.02:1 | Text on a tinted panel |
| `note.green.ink` | `note.green.wash` | `#0B4221` on `#EFFAF1` | 10.80:1 | Text on the page band |
| `note.green.deep` | `note.green.wash` | `#2C7A47` on `#EFFAF1` | 4.93:1 | Accent text on the page band |
| `text.default` | `note.green.note` | `#111111` on `#C6EBCE` | 14.55:1 | Selected row, tab or page |
| `text.default` | `note.green.tint` | `#111111` on `#DFF4E3` | 16.35:1 | Hovered row |
| `text.muted` | `note.green.wash` | `#525965` on `#EFFAF1` | 6.59:1 | Secondary text on the page band |
| `text.muted` | `note.green.tint` | `#525965` on `#DFF4E3` | 6.11:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.green.wash` | `#5B626D` on `#EFFAF1` | 5.75:1 | Captions on the page band |
| `text.subtle` | `note.green.tint` | `#5B626D` on `#DFF4E3` | 5.33:1 | Captions on a tinted panel |
| `text.danger` | `note.green.tint` | `#B91C1C` on `#DFF4E3` | 5.60:1 | Overdue figure in a hovered row |
| `text.link` | `note.green.tint` | `#111111` on `#DFF4E3` | 16.35:1 | Link in a hovered row |
| `border.focus` | `note.green.note` | `#111111` on `#C6EBCE` | 14.55:1 | Focus ring on a note |
| `note.violet.ink` | `note.violet.note` | `#3F2B58` on `#E7D8FE` | 9.22:1 | Text on a note |
| `note.violet.ink` | `note.violet.tint` | `#3F2B58` on `#F2E9FF` | 10.53:1 | Text on a tinted panel |
| `note.violet.ink` | `note.violet.wash` | `#3F2B58` on `#F8F4FF` | 11.41:1 | Text on the page band |
| `note.violet.deep` | `note.violet.wash` | `#7A5AA3` on `#F8F4FF` | 5.07:1 | Accent text on the page band |
| `text.default` | `note.violet.note` | `#111111` on `#E7D8FE` | 14.07:1 | Selected row, tab or page |
| `text.default` | `note.violet.tint` | `#111111` on `#F2E9FF` | 16.07:1 | Hovered row |
| `text.muted` | `note.violet.wash` | `#525965` on `#F8F4FF` | 6.51:1 | Secondary text on the page band |
| `text.muted` | `note.violet.tint` | `#525965` on `#F2E9FF` | 6.01:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.violet.wash` | `#5B626D` on `#F8F4FF` | 5.68:1 | Captions on the page band |
| `text.subtle` | `note.violet.tint` | `#5B626D` on `#F2E9FF` | 5.24:1 | Captions on a tinted panel |
| `text.danger` | `note.violet.tint` | `#B91C1C` on `#F2E9FF` | 5.51:1 | Overdue figure in a hovered row |
| `text.link` | `note.violet.tint` | `#111111` on `#F2E9FF` | 16.07:1 | Link in a hovered row |
| `border.focus` | `note.violet.note` | `#111111` on `#E7D8FE` | 14.07:1 | Focus ring on a note |
| `note.blue.ink` | `note.blue.note` | `#013B59` on `#C3E5FE` | 9.01:1 | Text on a note |
| `note.blue.ink` | `note.blue.tint` | `#013B59` on `#DFF1FE` | 10.25:1 | Text on a tinted panel |
| `note.blue.ink` | `note.blue.wash` | `#013B59` on `#F0F8FE` | 11.05:1 | Text on the page band |
| `note.blue.deep` | `note.blue.wash` | `#1A719F` on `#F0F8FE` | 5.01:1 | Accent text on the page band |
| `text.default` | `note.blue.note` | `#111111` on `#C3E5FE` | 14.35:1 | Selected row, tab or page |
| `text.default` | `note.blue.tint` | `#111111` on `#DFF1FE` | 16.32:1 | Hovered row |
| `text.muted` | `note.blue.wash` | `#525965` on `#F0F8FE` | 6.57:1 | Secondary text on the page band |
| `text.muted` | `note.blue.tint` | `#525965` on `#DFF1FE` | 6.10:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.blue.wash` | `#5B626D` on `#F0F8FE` | 5.73:1 | Captions on the page band |
| `text.subtle` | `note.blue.tint` | `#5B626D` on `#DFF1FE` | 5.32:1 | Captions on a tinted panel |
| `text.danger` | `note.blue.tint` | `#B91C1C` on `#DFF1FE` | 5.59:1 | Overdue figure in a hovered row |
| `text.link` | `note.blue.tint` | `#111111` on `#DFF1FE` | 16.32:1 | Link in a hovered row |
| `border.focus` | `note.blue.note` | `#111111` on `#C3E5FE` | 14.35:1 | Focus ring on a note |
| `note.gold.ink` | `note.gold.note` | `#4B3100` on `#F5DCB8` | 9.10:1 | Text on a note |
| `note.gold.ink` | `note.gold.tint` | `#4B3100` on `#FBEBD7` | 10.33:1 | Text on a tinted panel |
| `note.gold.ink` | `note.gold.wash` | `#4B3100` on `#FDF5EB` | 11.18:1 | Text on the page band |
| `note.gold.deep` | `note.gold.wash` | `#8C5F02` on `#FDF5EB` | 5.18:1 | Accent text on the page band |
| `text.default` | `note.gold.note` | `#111111` on `#F5DCB8` | 14.22:1 | Selected row, tab or page |
| `text.default` | `note.gold.tint` | `#111111` on `#FBEBD7` | 16.16:1 | Hovered row |
| `text.muted` | `note.gold.wash` | `#525965` on `#FDF5EB` | 6.53:1 | Secondary text on the page band |
| `text.muted` | `note.gold.tint` | `#525965` on `#FBEBD7` | 6.04:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.gold.wash` | `#5B626D` on `#FDF5EB` | 5.70:1 | Captions on the page band |
| `text.subtle` | `note.gold.tint` | `#5B626D` on `#FBEBD7` | 5.26:1 | Captions on a tinted panel |
| `text.danger` | `note.gold.tint` | `#B91C1C` on `#FBEBD7` | 5.54:1 | Overdue figure in a hovered row |
| `text.link` | `note.gold.tint` | `#111111` on `#FBEBD7` | 16.16:1 | Link in a hovered row |
| `border.focus` | `note.gold.note` | `#111111` on `#F5DCB8` | 14.22:1 | Focus ring on a note |
| `note.rose.ink` | `note.rose.note` | `#592323` on `#FED4D1` | 9.21:1 | Text on a note |
| `note.rose.ink` | `note.rose.tint` | `#592323` on `#FEE8E7` | 10.60:1 | Text on a tinted panel |
| `note.rose.ink` | `note.rose.wash` | `#592323` on `#FFF3F3` | 11.46:1 | Text on the page band |
| `note.rose.deep` | `note.rose.wash` | `#A34C4B` on `#FFF3F3` | 5.24:1 | Accent text on the page band |
| `text.default` | `note.rose.note` | `#111111` on `#FED4D1` | 13.98:1 | Selected row, tab or page |
| `text.default` | `note.rose.tint` | `#111111` on `#FEE8E7` | 16.11:1 | Hovered row |
| `text.muted` | `note.rose.wash` | `#525965` on `#FFF3F3` | 6.51:1 | Secondary text on the page band |
| `text.muted` | `note.rose.tint` | `#525965` on `#FEE8E7` | 6.02:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.rose.wash` | `#5B626D` on `#FFF3F3` | 5.67:1 | Captions on the page band |
| `text.subtle` | `note.rose.tint` | `#5B626D` on `#FEE8E7` | 5.25:1 | Captions on a tinted panel |
| `text.danger` | `note.rose.tint` | `#B91C1C` on `#FEE8E7` | 5.52:1 | Overdue figure in a hovered row |
| `text.link` | `note.rose.tint` | `#111111` on `#FEE8E7` | 16.11:1 | Link in a hovered row |
| `border.focus` | `note.rose.note` | `#111111` on `#FED4D1` | 13.98:1 | Focus ring on a note |
| `note.slate.ink` | `note.slate.note` | `#2B3038` on `#DFE2E6` | 10.21:1 | Text on a note |
| `note.slate.ink` | `note.slate.tint` | `#2B3038` on `#ECEEF0` | 11.41:1 | Text on a tinted panel |
| `note.slate.ink` | `note.slate.wash` | `#2B3038` on `#F5F6F7` | 12.26:1 | Text on the page band |
| `note.slate.deep` | `note.slate.wash` | `#5A616D` on `#F5F6F7` | 5.77:1 | Accent text on the page band |
| `text.default` | `note.slate.note` | `#111111` on `#DFE2E6` | 14.53:1 | Selected row, tab or page |
| `text.default` | `note.slate.tint` | `#111111` on `#ECEEF0` | 16.23:1 | Hovered row |
| `text.muted` | `note.slate.wash` | `#525965` on `#F5F6F7` | 6.52:1 | Secondary text on the page band |
| `text.muted` | `note.slate.tint` | `#525965` on `#ECEEF0` | 6.07:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.slate.wash` | `#5B626D` on `#F5F6F7` | 5.69:1 | Captions on the page band |
| `text.subtle` | `note.slate.tint` | `#5B626D` on `#ECEEF0` | 5.29:1 | Captions on a tinted panel |
| `text.danger` | `note.slate.tint` | `#B91C1C` on `#ECEEF0` | 5.56:1 | Overdue figure in a hovered row |
| `text.link` | `note.slate.tint` | `#111111` on `#ECEEF0` | 16.23:1 | Link in a hovered row |
| `border.focus` | `note.slate.note` | `#111111` on `#DFE2E6` | 14.53:1 | Focus ring on a note |
| `text.success` | `note.sun.tint` | `#166534` on `#FFF2B8` | 6.33:1 | Success text on a tinted row or note |
| `text.success` | `note.green.tint` | `#166534` on `#DFF4E3` | 6.18:1 | Success text on a tinted row or note |
| `text.success` | `note.violet.tint` | `#166534` on `#F2E9FF` | 6.07:1 | Success text on a tinted row or note |
| `text.success` | `note.blue.tint` | `#166534` on `#DFF1FE` | 6.16:1 | Success text on a tinted row or note |
| `text.success` | `note.gold.tint` | `#166534` on `#FBEBD7` | 6.10:1 | Success text on a tinted row or note |
| `text.success` | `note.rose.tint` | `#166534` on `#FEE8E7` | 6.08:1 | Success text on a tinted row or note |
| `text.success` | `note.slate.tint` | `#166534` on `#ECEEF0` | 6.13:1 | Success text on a tinted row or note |
| `text.warning` | `note.sun.tint` | `#92400E` on `#FFF2B8` | 6.29:1 | Warning text on a tinted row or note |
| `text.warning` | `note.green.tint` | `#92400E` on `#DFF4E3` | 6.14:1 | Warning text on a tinted row or note |
| `text.warning` | `note.violet.tint` | `#92400E` on `#F2E9FF` | 6.03:1 | Warning text on a tinted row or note |
| `text.warning` | `note.blue.tint` | `#92400E` on `#DFF1FE` | 6.13:1 | Warning text on a tinted row or note |
| `text.warning` | `note.gold.tint` | `#92400E` on `#FBEBD7` | 6.07:1 | Warning text on a tinted row or note |
| `text.warning` | `note.rose.tint` | `#92400E` on `#FEE8E7` | 6.05:1 | Warning text on a tinted row or note |
| `text.warning` | `note.slate.tint` | `#92400E` on `#ECEEF0` | 6.10:1 | Warning text on a tinted row or note |
| `text.info` | `note.sun.tint` | `#1D4ED8` on `#FFF2B8` | 5.95:1 | Information text on a tinted row or note |
| `text.info` | `note.green.tint` | `#1D4ED8` on `#DFF4E3` | 5.80:1 | Information text on a tinted row or note |
| `text.info` | `note.violet.tint` | `#1D4ED8` on `#F2E9FF` | 5.70:1 | Information text on a tinted row or note |
| `text.info` | `note.blue.tint` | `#1D4ED8` on `#DFF1FE` | 5.79:1 | Information text on a tinted row or note |
| `text.info` | `note.gold.tint` | `#1D4ED8` on `#FBEBD7` | 5.73:1 | Information text on a tinted row or note |
| `text.info` | `note.rose.tint` | `#1D4ED8` on `#FEE8E7` | 5.72:1 | Information text on a tinted row or note |
| `text.info` | `note.slate.tint` | `#1D4ED8` on `#ECEEF0` | 5.76:1 | Information text on a tinted row or note |

### Dark

The focus ring on the yellow accent is not listed: in dark the ring is yellow and its 2 px offset
places it against the surrounding surface, which the other focus pairs cover.

| Foreground | Background | Colours | Ratio | Use |
|---|---|---|---|---|
| `text.default` | `surface.default` | `#E6E8EC` on `#15171C` | 14.62:1 | Body text |
| `text.default` | `surface.subtle` | `#E6E8EC` on `#1A1C22` | 13.88:1 | Body text |
| `text.default` | `surface.muted` | `#E6E8EC` on `#1F2229` | 12.98:1 | Body text |
| `text.default` | `surface.accentSubtle` | `#E6E8EC` on `#2A2109` | 12.97:1 | Body text |
| `text.default` | `surface.dangerSubtle` | `#E6E8EC` on `#2B1517` | 14.00:1 | Body text |
| `text.default` | `surface.successSubtle` | `#E6E8EC` on `#0F2418` | 13.31:1 | Body text |
| `text.default` | `surface.warningSubtle` | `#E6E8EC` on `#2A1E0C` | 13.28:1 | Body text |
| `text.default` | `surface.infoSubtle` | `#E6E8EC` on `#111C33` | 13.83:1 | Body text |
| `text.muted` | `surface.default` | `#A3AAB6` on `#15171C` | 7.67:1 | Secondary and help text |
| `text.muted` | `surface.subtle` | `#A3AAB6` on `#1A1C22` | 7.28:1 | Secondary and help text |
| `text.muted` | `surface.muted` | `#A3AAB6` on `#1F2229` | 6.81:1 | Secondary and help text |
| `text.muted` | `surface.accentSubtle` | `#A3AAB6` on `#2A2109` | 6.81:1 | Secondary and help text |
| `text.subtle` | `surface.default` | `#858D9A` on `#15171C` | 5.36:1 | Placeholders, captions |
| `text.subtle` | `surface.subtle` | `#858D9A` on `#1A1C22` | 5.09:1 | Placeholders, captions |
| `text.inverse` | `surface.inverse` | `#F3F4F6` on `#1F2229` | 14.47:1 | Top navigation text |
| `text.inverseMuted` | `surface.inverse` | `#A3AAB6` on `#1F2229` | 6.81:1 | Secondary text in the top navigation |
| `text.inverseAccent` | `surface.inverse` | `#FFD100` on `#1F2229` | 10.90:1 | Active navigation item: yellow on black |
| `text.inverse` | `surface.inverseHover` | `#F3F4F6` on `#2C3038` | 12.02:1 | Hovered top-navigation control |
| `text.inverseAccent` | `surface.inverseHover` | `#FFD100` on `#2C3038` | 9.06:1 | Hovered active navigation item |
| `text.onAccent` | `surface.accent` | `#111111` on `#FFD100` | 12.92:1 | Primary button: black on yellow |
| `text.onAccent` | `surface.accentHover` | `#111111` on `#FFDC3D` | 13.99:1 | Primary button: black on yellow |
| `text.accentStrong` | `surface.default` | `#FFDC3D` on `#15171C` | 13.28:1 | Dark-yellow text on light surfaces |
| `text.accentStrong` | `surface.accentSubtle` | `#FFDC3D` on `#2A2109` | 11.79:1 | Dark-yellow text on light surfaces |
| `text.link` | `surface.default` | `#E6E8EC` on `#15171C` | 14.62:1 | Links |
| `text.link` | `surface.subtle` | `#E6E8EC` on `#1A1C22` | 13.88:1 | Links |
| `text.danger` | `surface.default` | `#F87171` on `#15171C` | 6.48:1 | Error text |
| `text.danger` | `surface.dangerSubtle` | `#F87171` on `#2B1517` | 6.21:1 | Error text |
| `text.success` | `surface.default` | `#4ADE80` on `#15171C` | 10.29:1 | Success text |
| `text.success` | `surface.successSubtle` | `#4ADE80` on `#0F2418` | 9.37:1 | Success text |
| `text.warning` | `surface.default` | `#FBBF24` on `#15171C` | 10.74:1 | Warning text |
| `text.warning` | `surface.warningSubtle` | `#FBBF24` on `#2A1E0C` | 9.76:1 | Warning text |
| `text.info` | `surface.default` | `#60A5FA` on `#15171C` | 7.05:1 | Information text |
| `text.info` | `surface.infoSubtle` | `#60A5FA` on `#111C33` | 6.67:1 | Information text |
| `border.focus` | `surface.default` | `#FFD100` on `#15171C` | 12.27:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.subtle` | `#FFD100` on `#1A1C22` | 11.66:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.muted` | `#FFD100` on `#1F2229` | 10.90:1 | Focus ring on light and yellow surfaces |
| `border.focusInverse` | `surface.inverse` | `#FFD100` on `#1F2229` | 10.90:1 | Focus ring on the top navigation |
| `text.default` | `surface.canvas` | `#E6E8EC` on `#0E0F13` | 15.61:1 | Body text on the application background |
| `text.muted` | `surface.canvas` | `#A3AAB6` on `#0E0F13` | 8.19:1 | Secondary text on the application background |
| `text.subtle` | `surface.canvas` | `#858D9A` on `#0E0F13` | 5.72:1 | Captions on the application background |
| `text.link` | `surface.canvas` | `#E6E8EC` on `#0E0F13` | 15.61:1 | Links on the application background |
| `text.danger` | `surface.canvas` | `#F87171` on `#0E0F13` | 6.92:1 | Error text on the application background |
| `text.subtle` | `surface.muted` | `#858D9A` on `#1F2229` | 4.76:1 | Captions in hovered rows and wells |
| `text.inverse` | `surface.inverseActive` | `#F3F4F6` on `#3F444E` | 8.88:1 | Selected sidebar item |
| `text.inverseMuted` | `surface.inverseHover` | `#A3AAB6` on `#2C3038` | 5.66:1 | Secondary text on a hovered sidebar item |
| `text.inverseAccent` | `surface.inverseActive` | `#FFD100` on `#3F444E` | 6.69:1 | Active sidebar icon on the selected item |
| `border.focus` | `surface.canvas` | `#FFD100` on `#0E0F13` | 13.11:1 | Focus ring on the application background |
| `border.focusInverse` | `surface.inverseActive` | `#FFD100` on `#3F444E` | 6.69:1 | Focus ring on the selected sidebar item |
| `note.sun.ink` | `note.sun.note` | `#FFF1AE` on `#40370F` | 10.41:1 | Text on a note |
| `note.sun.ink` | `note.sun.tint` | `#FFF1AE` on `#272211` | 13.94:1 | Text on a tinted panel |
| `note.sun.ink` | `note.sun.wash` | `#FFF1AE` on `#1A170B` | 15.75:1 | Text on the page band |
| `note.sun.deep` | `note.sun.wash` | `#F0D250` on `#1A170B` | 11.99:1 | Accent text on the page band |
| `text.default` | `note.sun.note` | `#E6E8EC` on `#40370F` | 9.66:1 | Selected row, tab or page |
| `text.default` | `note.sun.tint` | `#E6E8EC` on `#272211` | 12.94:1 | Hovered row |
| `text.muted` | `note.sun.wash` | `#A3AAB6` on `#1A170B` | 7.67:1 | Secondary text on the page band |
| `text.muted` | `note.sun.tint` | `#A3AAB6` on `#272211` | 6.79:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.sun.wash` | `#858D9A` on `#1A170B` | 5.36:1 | Captions on the page band |
| `text.subtle` | `note.sun.tint` | `#858D9A` on `#272211` | 4.74:1 | Captions on a tinted panel |
| `text.danger` | `note.sun.tint` | `#F87171` on `#272211` | 5.74:1 | Overdue figure in a hovered row |
| `text.link` | `note.sun.tint` | `#E6E8EC` on `#272211` | 12.94:1 | Link in a hovered row |
| `border.focus` | `note.sun.note` | `#FFD100` on `#40370F` | 8.11:1 | Focus ring on a note |
| `note.green.ink` | `note.green.note` | `#D2F2DA` on `#20402B` | 9.54:1 | Text on a note |
| `note.green.ink` | `note.green.tint` | `#D2F2DA` on `#17281D` | 12.86:1 | Text on a tinted panel |
| `note.green.ink` | `note.green.wash` | `#D2F2DA` on `#101A14` | 14.79:1 | Text on the page band |
| `note.green.deep` | `note.green.wash` | `#7FCB95` on `#101A14` | 9.22:1 | Accent text on the page band |
| `text.default` | `note.green.note` | `#E6E8EC` on `#20402B` | 9.36:1 | Selected row, tab or page |
| `text.default` | `note.green.tint` | `#E6E8EC` on `#17281D` | 12.61:1 | Hovered row |
| `text.muted` | `note.green.wash` | `#A3AAB6` on `#101A14` | 7.61:1 | Secondary text on the page band |
| `text.muted` | `note.green.tint` | `#A3AAB6` on `#17281D` | 6.62:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.green.wash` | `#858D9A` on `#101A14` | 5.32:1 | Captions on the page band |
| `text.subtle` | `note.green.tint` | `#858D9A` on `#17281D` | 4.62:1 | Captions on a tinted panel |
| `text.danger` | `note.green.tint` | `#F87171` on `#17281D` | 5.59:1 | Overdue figure in a hovered row |
| `text.link` | `note.green.tint` | `#E6E8EC` on `#17281D` | 12.61:1 | Link in a hovered row |
| `border.focus` | `note.green.note` | `#FFD100` on `#20402B` | 7.86:1 | Focus ring on a note |
| `note.violet.ink` | `note.violet.note` | `#ECE0FF` on `#35294D` | 10.58:1 | Text on a note |
| `note.violet.ink` | `note.violet.tint` | `#ECE0FF` on `#231D30` | 12.93:1 | Text on a tinted panel |
| `note.violet.ink` | `note.violet.wash` | `#ECE0FF` on `#17141F` | 14.42:1 | Text on the page band |
| `note.violet.deep` | `note.violet.wash` | `#BCA2E6` on `#17141F` | 8.17:1 | Accent text on the page band |
| `text.default` | `note.violet.note` | `#E6E8EC` on `#35294D` | 10.86:1 | Selected row, tab or page |
| `text.default` | `note.violet.tint` | `#E6E8EC` on `#231D30` | 13.27:1 | Hovered row |
| `text.muted` | `note.violet.wash` | `#A3AAB6` on `#17141F` | 7.77:1 | Secondary text on the page band |
| `text.muted` | `note.violet.tint` | `#A3AAB6` on `#231D30` | 6.96:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.violet.wash` | `#858D9A` on `#17141F` | 5.43:1 | Captions on the page band |
| `text.subtle` | `note.violet.tint` | `#858D9A` on `#231D30` | 4.86:1 | Captions on a tinted panel |
| `text.danger` | `note.violet.tint` | `#F87171` on `#231D30` | 5.89:1 | Overdue figure in a hovered row |
| `text.link` | `note.violet.tint` | `#E6E8EC` on `#231D30` | 13.27:1 | Link in a hovered row |
| `border.focus` | `note.violet.note` | `#FFD100` on `#35294D` | 9.12:1 | Focus ring on a note |
| `note.blue.ink` | `note.blue.note` | `#D5EEFD` on `#1A3B4D` | 9.84:1 | Text on a note |
| `note.blue.ink` | `note.blue.tint` | `#D5EEFD` on `#15262F` | 12.94:1 | Text on a tinted panel |
| `note.blue.ink` | `note.blue.wash` | `#D5EEFD` on `#0F1920` | 14.81:1 | Text on the page band |
| `note.blue.deep` | `note.blue.wash` | `#82C4E9` on `#0F1920` | 9.34:1 | Accent text on the page band |
| `text.default` | `note.blue.note` | `#E6E8EC` on `#1A3B4D` | 9.64:1 | Selected row, tab or page |
| `text.default` | `note.blue.tint` | `#E6E8EC` on `#15262F` | 12.68:1 | Hovered row |
| `text.muted` | `note.blue.wash` | `#A3AAB6` on `#0F1920` | 7.61:1 | Secondary text on the page band |
| `text.muted` | `note.blue.tint` | `#A3AAB6` on `#15262F` | 6.65:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.blue.wash` | `#858D9A` on `#0F1920` | 5.32:1 | Captions on the page band |
| `text.subtle` | `note.blue.tint` | `#858D9A` on `#15262F` | 4.65:1 | Captions on a tinted panel |
| `text.danger` | `note.blue.tint` | `#F87171` on `#15262F` | 5.62:1 | Overdue figure in a hovered row |
| `text.link` | `note.blue.tint` | `#E6E8EC` on `#15262F` | 12.68:1 | Link in a hovered row |
| `border.focus` | `note.blue.note` | `#FFD100` on `#1A3B4D` | 8.09:1 | Focus ring on a note |
| `note.gold.ink` | `note.gold.note` | `#F9E8CD` on `#403117` | 10.45:1 | Text on a note |
| `note.gold.ink` | `note.gold.tint` | `#F9E8CD` on `#292012` | 13.33:1 | Text on a tinted panel |
| `note.gold.ink` | `note.gold.wash` | `#F9E8CD` on `#1B160D` | 14.95:1 | Text on the page band |
| `note.gold.deep` | `note.gold.wash` | `#DFB873` on `#1B160D` | 9.63:1 | Accent text on the page band |
| `text.default` | `note.gold.note` | `#E6E8EC` on `#403117` | 10.25:1 | Selected row, tab or page |
| `text.default` | `note.gold.tint` | `#E6E8EC` on `#292012` | 13.07:1 | Hovered row |
| `text.muted` | `note.gold.wash` | `#A3AAB6` on `#1B160D` | 7.70:1 | Secondary text on the page band |
| `text.muted` | `note.gold.tint` | `#A3AAB6` on `#292012` | 6.86:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.gold.wash` | `#858D9A` on `#1B160D` | 5.38:1 | Captions on the page band |
| `text.subtle` | `note.gold.tint` | `#858D9A` on `#292012` | 4.79:1 | Captions on a tinted panel |
| `text.danger` | `note.gold.tint` | `#F87171` on `#292012` | 5.80:1 | Overdue figure in a hovered row |
| `text.link` | `note.gold.tint` | `#E6E8EC` on `#292012` | 13.07:1 | Link in a hovered row |
| `border.focus` | `note.gold.note` | `#FFD100` on `#403117` | 8.61:1 | Focus ring on a note |
| `note.rose.ink` | `note.rose.note` | `#FFE0DE` on `#492A2A` | 10.30:1 | Text on a note |
| `note.rose.ink` | `note.rose.tint` | `#FFE0DE` on `#2F1D1D` | 12.91:1 | Text on a tinted panel |
| `note.rose.ink` | `note.rose.wash` | `#FFE0DE` on `#1F1414` | 14.52:1 | Text on the page band |
| `note.rose.deep` | `note.rose.wash` | `#F0A4A0` on `#1F1414` | 9.01:1 | Accent text on the page band |
| `text.default` | `note.rose.note` | `#E6E8EC` on `#492A2A` | 10.39:1 | Selected row, tab or page |
| `text.default` | `note.rose.tint` | `#E6E8EC` on `#2F1D1D` | 13.02:1 | Hovered row |
| `text.muted` | `note.rose.wash` | `#A3AAB6` on `#1F1414` | 7.69:1 | Secondary text on the page band |
| `text.muted` | `note.rose.tint` | `#A3AAB6` on `#2F1D1D` | 6.83:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.rose.wash` | `#858D9A` on `#1F1414` | 5.37:1 | Captions on the page band |
| `text.subtle` | `note.rose.tint` | `#858D9A` on `#2F1D1D` | 4.77:1 | Captions on a tinted panel |
| `text.danger` | `note.rose.tint` | `#F87171` on `#2F1D1D` | 5.78:1 | Overdue figure in a hovered row |
| `text.link` | `note.rose.tint` | `#E6E8EC` on `#2F1D1D` | 13.02:1 | Link in a hovered row |
| `border.focus` | `note.rose.note` | `#FFD100` on `#492A2A` | 8.72:1 | Focus ring on a note |
| `note.slate.ink` | `note.slate.note` | `#E6E8EC` on `#2C3038` | 10.79:1 | Text on a note |
| `note.slate.ink` | `note.slate.tint` | `#E6E8EC` on `#1E2127` | 13.15:1 | Text on a tinted panel |
| `note.slate.ink` | `note.slate.wash` | `#E6E8EC` on `#14161A` | 14.76:1 | Text on the page band |
| `note.slate.deep` | `note.slate.wash` | `#A3AAB6` on `#14161A` | 7.75:1 | Accent text on the page band |
| `text.default` | `note.slate.note` | `#E6E8EC` on `#2C3038` | 10.79:1 | Selected row, tab or page |
| `text.default` | `note.slate.tint` | `#E6E8EC` on `#1E2127` | 13.15:1 | Hovered row |
| `text.muted` | `note.slate.wash` | `#A3AAB6` on `#14161A` | 7.75:1 | Secondary text on the page band |
| `text.muted` | `note.slate.tint` | `#A3AAB6` on `#1E2127` | 6.90:1 | Secondary text on a tinted panel |
| `text.subtle` | `note.slate.wash` | `#858D9A` on `#14161A` | 5.41:1 | Captions on the page band |
| `text.subtle` | `note.slate.tint` | `#858D9A` on `#1E2127` | 4.82:1 | Captions on a tinted panel |
| `text.danger` | `note.slate.tint` | `#F87171` on `#1E2127` | 5.83:1 | Overdue figure in a hovered row |
| `text.link` | `note.slate.tint` | `#E6E8EC` on `#1E2127` | 13.15:1 | Link in a hovered row |
| `border.focus` | `note.slate.note` | `#FFD100` on `#2C3038` | 9.06:1 | Focus ring on a note |
| `text.success` | `note.sun.tint` | `#4ADE80` on `#272211` | 9.11:1 | Success text on a tinted row or note |
| `text.success` | `note.green.tint` | `#4ADE80` on `#17281D` | 8.88:1 | Success text on a tinted row or note |
| `text.success` | `note.violet.tint` | `#4ADE80` on `#231D30` | 9.34:1 | Success text on a tinted row or note |
| `text.success` | `note.blue.tint` | `#4ADE80` on `#15262F` | 8.93:1 | Success text on a tinted row or note |
| `text.success` | `note.gold.tint` | `#4ADE80` on `#292012` | 9.20:1 | Success text on a tinted row or note |
| `text.success` | `note.rose.tint` | `#4ADE80` on `#2F1D1D` | 9.17:1 | Success text on a tinted row or note |
| `text.success` | `note.slate.tint` | `#4ADE80` on `#1E2127` | 9.26:1 | Success text on a tinted row or note |
| `text.warning` | `note.sun.tint` | `#FBBF24` on `#272211` | 9.51:1 | Warning text on a tinted row or note |
| `text.warning` | `note.green.tint` | `#FBBF24` on `#17281D` | 9.27:1 | Warning text on a tinted row or note |
| `text.warning` | `note.violet.tint` | `#FBBF24` on `#231D30` | 9.75:1 | Warning text on a tinted row or note |
| `text.warning` | `note.blue.tint` | `#FBBF24` on `#15262F` | 9.32:1 | Warning text on a tinted row or note |
| `text.warning` | `note.gold.tint` | `#FBBF24` on `#292012` | 9.61:1 | Warning text on a tinted row or note |
| `text.warning` | `note.rose.tint` | `#FBBF24` on `#2F1D1D` | 9.57:1 | Warning text on a tinted row or note |
| `text.warning` | `note.slate.tint` | `#FBBF24` on `#1E2127` | 9.66:1 | Warning text on a tinted row or note |
| `text.info` | `note.sun.tint` | `#60A5FA` on `#272211` | 6.24:1 | Information text on a tinted row or note |
| `text.info` | `note.green.tint` | `#60A5FA` on `#17281D` | 6.08:1 | Information text on a tinted row or note |
| `text.info` | `note.violet.tint` | `#60A5FA` on `#231D30` | 6.40:1 | Information text on a tinted row or note |
| `text.info` | `note.blue.tint` | `#60A5FA` on `#15262F` | 6.12:1 | Information text on a tinted row or note |
| `text.info` | `note.gold.tint` | `#60A5FA` on `#292012` | 6.31:1 | Information text on a tinted row or note |
| `text.info` | `note.rose.tint` | `#60A5FA` on `#2F1D1D` | 6.28:1 | Information text on a tinted row or note |
| `text.info` | `note.slate.tint` | `#60A5FA` on `#1E2127` | 6.34:1 | Information text on a tinted row or note |

## Type

| Token | Value |
|---|---|
| `font.family.sans` | Web: Radio Canada, with Radio Canada Big for titles and figures (`font.family.display`) · mobile: Inter; then the system UI stack |
| `font.family.mono` | JetBrains Mono, then the system monospace stack |
| `font.weight` | regular 400 · medium 500 · semibold 600 · bold 700 |
| `font.letterSpacing` *(new)* | tight −0.02 em (`h1`, `h2`) · snug −0.01 em (`h3`, `h4`) · normal 0 · wide 0.04 em (overlines) |

On the web `xs` is 13 / 18, `sm` 15 / 22, `2xl` 26 / 32, `3xl` 34 / 40 and `4xl` 46 / 50 px.

| Step | Size / line height | Typical use |
|---|---|---|
| `xs` | 12 / 16 px | Badges, captions, column headers |
| `sm` | 14 / 20 px | Grids, forms (default UI text) |
| `base` | 16 / 24 px | Body copy |
| `lg` | 18 / 28 px | Section titles |
| `xl` | 20 / 28 px | Card titles |
| `2xl` | 24 / 32 px | Page titles |
| `3xl` | 30 / 36 px | Dashboard figures |
| `4xl` | 36 / 40 px | Marketing headings |

Amounts use tabular, lining figures (`.tabular-nums` or `[data-numeric]` →
`font-variant-numeric: tabular-nums lining-nums`) so columns of money align.

## Spacing, radius, elevation, sizes, motion

Values of `tokens.json`; the web's own radii (6 · 11 · 16 · 22 px), shadows, sidebar (256 / 68),
row heights (52 / 38) and durations are in `tokens/themes/light.json`.

| Group | Values |
|---|---|
| `space` (4 px grid) | 0, 2, 4, 6, 8, 12, 16, 20, 24, 32, 40, 48, 64 px |
| `radius` | none 0 · sm 4 · md 6 (controls) · lg 8 (cards, menus) · xl 12 (dialogs, sheets) · full 9999 px |
| `elevation` | Restrained: borders separate surfaces; shadows only for floating layers — 1 raised control · 2 menus and popovers · 3 drawers · 4 dialogs (dark has its own, deeper values) |
| `size` | touch target 44 · top bar 56 · sidebar 248 expanded / 64 collapsed · controls 28 / 36 / 44 (`h-control-sm/md/lg`) · grid row 44 comfortable / 32 compact (px) |
| `breakpoint` | 360 · 768 · 1024 · 1440 px |
| `motion` | 120 / 180 / 240 ms; easing standard `(0.2, 0, 0, 1)`, enter `(0, 0, 0.2, 1)`, exit `(0.4, 0, 1, 1)`; reduced motion disables transitions |

## Rules

1. Screens use **semantic** tokens only; primitives exist to build the semantic layer.
2. Only the pairs in `contrast-pairs.json` / `contrast-pairs-dark.json` combine text and background;
   a new pair is added to both first and must pass both checks.
3. Yellow is never text on a light surface; use `text.accentStrong`.
4. Yellow is reserved: the primary action of a view, the active navigation indicator and key
   highlights. One primary (yellow) button per view region; everything else is secondary or ghost.
5. Separate with borders and whitespace before reaching for a card or a shadow; shadows are for
   layers that float (menus, drawers, dialogs).
6. Status is never colour alone: pair it with an icon, a label or a sign (negative amounts keep
   their minus sign or parentheses).
