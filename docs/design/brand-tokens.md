# Brand tokens

A-10-T01 · Deliverable A-10 (design system & localisation baseline) · evolved in Z-02-T01
(enterprise design system).

The Numo9 brand is a **black wordmark on yellow** with the tagline "Numbers build a brighter
tomorrow". Z-02 keeps that identity and turns it into a restrained enterprise system: cool slate
working surfaces, a near-black application chrome, and yellow used **strategically** — primary
actions, active navigation and key highlights only.

| File | What it holds |
|---|---|
| `packages/ui/tokens/tokens.json` | Every token, light appearance, W3C Design Tokens (DTCG) format — the single source of truth |
| `packages/ui/tokens/themes/dark.json` | Dark appearance: overrides of existing tokens only (semantic colours and elevation) |
| `packages/ui/tokens/contrast-pairs.json` | Foreground/background pairs screens may combine, each checked ≥ 4.5 : 1 |
| `packages/ui/tokens/contrast-pairs-dark.json` | The same roles, checked with the dark overrides applied |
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
| `text.default` | `surface.default` | `#17212E` on `#FFFFFF` | 16.24:1 | Body text |
| `text.default` | `surface.subtle` | `#17212E` on `#FAFBFC` | 15.67:1 | Body text |
| `text.default` | `surface.muted` | `#17212E` on `#F1F4F7` | 14.71:1 | Body text |
| `text.default` | `surface.accentSubtle` | `#17212E` on `#FEFAEA` | 15.52:1 | Body text |
| `text.default` | `surface.dangerSubtle` | `#17212E` on `#FEF2F2` | 14.84:1 | Body text |
| `text.default` | `surface.successSubtle` | `#17212E` on `#F0FDF4` | 15.51:1 | Body text |
| `text.default` | `surface.warningSubtle` | `#17212E` on `#FFFBEB` | 15.66:1 | Body text |
| `text.default` | `surface.infoSubtle` | `#17212E` on `#EFF6FF` | 14.92:1 | Body text |
| `text.muted` | `surface.default` | `#556275` on `#FFFFFF` | 6.19:1 | Secondary and help text |
| `text.muted` | `surface.subtle` | `#556275` on `#FAFBFC` | 5.98:1 | Secondary and help text |
| `text.muted` | `surface.muted` | `#556275` on `#F1F4F7` | 5.61:1 | Secondary and help text |
| `text.muted` | `surface.accentSubtle` | `#556275` on `#FEFAEA` | 5.92:1 | Secondary and help text |
| `text.subtle` | `surface.default` | `#627084` on `#FFFFFF` | 5.04:1 | Placeholders, captions |
| `text.subtle` | `surface.subtle` | `#627084` on `#FAFBFC` | 4.86:1 | Placeholders, captions |
| `text.inverse` | `surface.inverse` | `#F3F4F6` on `#15171C` | 16.29:1 | Top navigation text |
| `text.inverseMuted` | `surface.inverse` | `#A3AAB6` on `#15171C` | 7.67:1 | Secondary text in the top navigation |
| `text.inverseAccent` | `surface.inverse` | `#F5C518` on `#15171C` | 11.00:1 | Active navigation item: yellow on black |
| `text.inverse` | `surface.inverseHover` | `#F3F4F6` on `#1F2229` | 14.47:1 | Hovered top-navigation control |
| `text.inverseAccent` | `surface.inverseHover` | `#F5C518` on `#1F2229` | 9.77:1 | Hovered active navigation item |
| `text.onAccent` | `surface.accent` | `#111827` on `#F5C518` | 10.88:1 | Primary button: black on yellow |
| `text.onAccent` | `surface.accentHover` | `#111827` on `#E0B10C` | 8.84:1 | Primary button: black on yellow |
| `text.accentStrong` | `surface.default` | `#715704` on `#FFFFFF` | 6.85:1 | Dark-yellow text on light surfaces |
| `text.accentStrong` | `surface.accentSubtle` | `#715704` on `#FEFAEA` | 6.55:1 | Dark-yellow text on light surfaces |
| `text.link` | `surface.default` | `#1D4ED8` on `#FFFFFF` | 6.70:1 | Links |
| `text.link` | `surface.subtle` | `#1D4ED8` on `#FAFBFC` | 6.47:1 | Links |
| `text.danger` | `surface.default` | `#B91C1C` on `#FFFFFF` | 6.47:1 | Error text |
| `text.danger` | `surface.dangerSubtle` | `#B91C1C` on `#FEF2F2` | 5.91:1 | Error text |
| `text.success` | `surface.default` | `#15803D` on `#FFFFFF` | 5.02:1 | Success text |
| `text.success` | `surface.successSubtle` | `#15803D` on `#F0FDF4` | 4.79:1 | Success text |
| `text.warning` | `surface.default` | `#B45309` on `#FFFFFF` | 5.02:1 | Warning text |
| `text.warning` | `surface.warningSubtle` | `#B45309` on `#FFFBEB` | 4.84:1 | Warning text |
| `text.info` | `surface.default` | `#2563EB` on `#FFFFFF` | 5.17:1 | Information text |
| `text.info` | `surface.infoSubtle` | `#2563EB` on `#EFF6FF` | 4.75:1 | Information text |
| `border.focus` | `surface.default` | `#111827` on `#FFFFFF` | 17.74:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.subtle` | `#111827` on `#FAFBFC` | 17.12:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.muted` | `#111827` on `#F1F4F7` | 16.07:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.accent` | `#111827` on `#F5C518` | 10.88:1 | Focus ring on light and yellow surfaces |
| `border.focusInverse` | `surface.inverse` | `#F5C518` on `#15171C` | 11.00:1 | Focus ring on the top navigation |
| `text.default` | `surface.canvas` | `#17212E` on `#F7F8FA` | 15.28:1 | Body text on the application background |
| `text.muted` | `surface.canvas` | `#556275` on `#F7F8FA` | 5.83:1 | Secondary text on the application background |
| `text.subtle` | `surface.canvas` | `#627084` on `#F7F8FA` | 4.74:1 | Captions on the application background |
| `text.link` | `surface.canvas` | `#1D4ED8` on `#F7F8FA` | 6.31:1 | Links on the application background |
| `text.danger` | `surface.canvas` | `#B91C1C` on `#F7F8FA` | 6.09:1 | Error text on the application background |
| `text.subtle` | `surface.muted` | `#627084` on `#F1F4F7` | 4.56:1 | Captions in hovered rows and wells |
| `text.inverse` | `surface.inverseActive` | `#F3F4F6` on `#2C3038` | 12.02:1 | Selected sidebar item |
| `text.inverseMuted` | `surface.inverseHover` | `#A3AAB6` on `#1F2229` | 6.81:1 | Secondary text on a hovered sidebar item |
| `text.inverseAccent` | `surface.inverseActive` | `#F5C518` on `#2C3038` | 8.12:1 | Active sidebar icon on the selected item |
| `border.focus` | `surface.canvas` | `#111827` on `#F7F8FA` | 16.69:1 | Focus ring on the application background |
| `border.focusInverse` | `surface.inverseActive` | `#F5C518` on `#2C3038` | 8.12:1 | Focus ring on the selected sidebar item |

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
| `text.inverse` | `surface.inverse` | `#F3F4F6` on `#0E0F13` | 17.40:1 | Top navigation text |
| `text.inverseMuted` | `surface.inverse` | `#A3AAB6` on `#0E0F13` | 8.19:1 | Secondary text in the top navigation |
| `text.inverseAccent` | `surface.inverse` | `#F5C518` on `#0E0F13` | 11.75:1 | Active navigation item: yellow on black |
| `text.inverse` | `surface.inverseHover` | `#F3F4F6` on `#1A1C22` | 15.47:1 | Hovered top-navigation control |
| `text.inverseAccent` | `surface.inverseHover` | `#F5C518` on `#1A1C22` | 10.45:1 | Hovered active navigation item |
| `text.onAccent` | `surface.accent` | `#111827` on `#F5C518` | 10.88:1 | Primary button: black on yellow |
| `text.onAccent` | `surface.accentHover` | `#111827` on `#F8D652` | 12.44:1 | Primary button: black on yellow |
| `text.accentStrong` | `surface.default` | `#F8D652` on `#15171C` | 12.58:1 | Dark-yellow text on light surfaces |
| `text.accentStrong` | `surface.accentSubtle` | `#F8D652` on `#2A2109` | 11.16:1 | Dark-yellow text on light surfaces |
| `text.link` | `surface.default` | `#60A5FA` on `#15171C` | 7.05:1 | Links |
| `text.link` | `surface.subtle` | `#60A5FA` on `#1A1C22` | 6.70:1 | Links |
| `text.danger` | `surface.default` | `#F87171` on `#15171C` | 6.48:1 | Error text |
| `text.danger` | `surface.dangerSubtle` | `#F87171` on `#2B1517` | 6.21:1 | Error text |
| `text.success` | `surface.default` | `#4ADE80` on `#15171C` | 10.29:1 | Success text |
| `text.success` | `surface.successSubtle` | `#4ADE80` on `#0F2418` | 9.37:1 | Success text |
| `text.warning` | `surface.default` | `#FBBF24` on `#15171C` | 10.74:1 | Warning text |
| `text.warning` | `surface.warningSubtle` | `#FBBF24` on `#2A1E0C` | 9.76:1 | Warning text |
| `text.info` | `surface.default` | `#60A5FA` on `#15171C` | 7.05:1 | Information text |
| `text.info` | `surface.infoSubtle` | `#60A5FA` on `#111C33` | 6.67:1 | Information text |
| `border.focus` | `surface.default` | `#F5C518` on `#15171C` | 11.00:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.subtle` | `#F5C518` on `#1A1C22` | 10.45:1 | Focus ring on light and yellow surfaces |
| `border.focus` | `surface.muted` | `#F5C518` on `#1F2229` | 9.77:1 | Focus ring on light and yellow surfaces |
| `border.focusInverse` | `surface.inverse` | `#F5C518` on `#0E0F13` | 11.75:1 | Focus ring on the top navigation |
| `text.default` | `surface.canvas` | `#E6E8EC` on `#0E0F13` | 15.61:1 | Body text on the application background |
| `text.muted` | `surface.canvas` | `#A3AAB6` on `#0E0F13` | 8.19:1 | Secondary text on the application background |
| `text.subtle` | `surface.canvas` | `#858D9A` on `#0E0F13` | 5.72:1 | Captions on the application background |
| `text.link` | `surface.canvas` | `#60A5FA` on `#0E0F13` | 7.53:1 | Links on the application background |
| `text.danger` | `surface.canvas` | `#F87171` on `#0E0F13` | 6.92:1 | Error text on the application background |
| `text.subtle` | `surface.muted` | `#858D9A` on `#1F2229` | 4.76:1 | Captions in hovered rows and wells |
| `text.inverse` | `surface.inverseActive` | `#F3F4F6` on `#1F2229` | 14.47:1 | Selected sidebar item |
| `text.inverseMuted` | `surface.inverseHover` | `#A3AAB6` on `#1A1C22` | 7.28:1 | Secondary text on a hovered sidebar item |
| `text.inverseAccent` | `surface.inverseActive` | `#F5C518` on `#1F2229` | 9.77:1 | Active sidebar icon on the selected item |
| `border.focus` | `surface.canvas` | `#F5C518` on `#0E0F13` | 11.75:1 | Focus ring on the application background |
| `border.focusInverse` | `surface.inverseActive` | `#F5C518` on `#1F2229` | 9.77:1 | Focus ring on the selected sidebar item |

## Type

| Token | Value |
|---|---|
| `font.family.sans` | Inter, then the system UI stack |
| `font.family.mono` | JetBrains Mono, then the system monospace stack |
| `font.weight` | regular 400 · medium 500 · semibold 600 · bold 700 |
| `font.letterSpacing` *(new)* | tight −0.02 em (`h1`, `h2`) · snug −0.01 em (`h3`, `h4`) · normal 0 · wide 0.04 em (overlines) |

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
