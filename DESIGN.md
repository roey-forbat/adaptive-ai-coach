---
name: Adaptive AI Coach
description: A pre-dawn running and strength coach that answers "what, how fast, am I OK" in one glance.
colors:
  night: "#0B1020"
  surface: "#131A2E"
  surface-raised: "#1B2440"
  hairline: "rgba(255,255,255,0.08)"
  field-edge: "#6B7794"
  ink: "#F1F5F9"
  ink-muted: "#94A3B8"
  ink-soft: "#A9B6CE"
  ink-haze: "#DBE2F0"
  sunrise: "#F97316"
  on-sunrise: "#0B1020"
  done: "#34D399"
  caution: "#FBBF24"
  alert: "#F87171"
  run: "#3D9BE9"
  strength: "#D0649F"
typography:
  hero:
    fontFamily: "Barlow Condensed, Barlow, system-ui, sans-serif"
    fontSize: "2.75rem to 5.75rem, sized to fit one line"
    fontWeight: 600
    lineHeight: 0.95
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  display:
    fontFamily: "Barlow Condensed, Barlow, system-ui, sans-serif"
    fontSize: "3.5rem"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  headline:
    fontFamily: "Barlow Condensed, Barlow, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.1
  title:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 500
    lineHeight: 1.3
rounded:
  sm: "8px"
  md: "14px"
  lg: "20px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.sunrise}"
    textColor: "{colors.on-sunrise}"
    typography: "{typography.title}"
    rounded: "{rounded.md}"
    height: "56px"
    padding: "0 24px"
  button-quiet:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "48px"
    padding: "0 20px"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "20px"
  chip:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  nav-bar:
    backgroundColor: "{colors.night}"
    textColor: "{colors.ink-muted}"
    height: "64px"
  input:
    backgroundColor: "{colors.night}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "48px"
---

<!-- SEED: established with the user on 2026-11-30, before the new front end exists. Re-run `/impeccable document` once there is code to capture the real tokens and components. -->

# Design System: Adaptive AI Coach

## Overview

**Creative North Star: "Pre-dawn"**

The app lives in the 30 minutes before a 06:00 run: the house is dark, the phone is the only light, and the athlete needs three answers fast — *what*, *how fast*, *am I OK*. The world is the sky just before sunrise: a deep night-indigo ground with a single warm sunrise accent that marks the one thing to do now. Big condensed numerals carry the data the way a race clock or a bib does, and quiet body text explains it. Everything else steps back.

The app is calm by default. Most mornings are routine, so the screen is quiet, and color is spent only where it means something: sunrise for the action, green for done, amber and red for the rare warnings. The density is low on the phone (one idea per block) and richer on the desktop Progress view, where the athlete sits down to dig.

**Key Characteristics:**
- A night-indigo ground (no pure black), with depth from tonal layers, not shadows.
- One sunrise-orange action per screen.
- Big condensed tabular numbers for paces, distances and times.
- SVG line icons (Lucide), never emoji.
- Status is always an icon plus a label, never color alone.

## Horizon (every screen, chosen by the user 2026-12-23)

The top of every screen is a flat, layered sky with a skyline in front of it, edge to edge. **The skyline is always real**: on Today it is the workout, and each other screen has its own.

| Screen | Skyline | Sky |
|---|---|---|
| Today | the session (table below) | the state of the day (below) |
| Plan | the weeks as one mountain range, by planned km (it dips on down weeks); the sun stands over the current week | dawn |
| Progress | the last 12 months of training, by minutes a week; weeks without data are flat | blue hour |
| Coach | this week: solid hills are done, the dotted line is the plan | morning (on track), dawn (getting there), cloud (something to look at) |
| One run | the real ground, from the watch's altitude, at least 40 m from bottom to top so a flat run stays flat | morning |

`Scene` in `web/src/components/Horizon.tsx` is the shared frame and `web/src/components/Scenes.tsx` has the four other screens.

**What the hills mean on Today** (`src/coach/session_face.py` decides, `web/src/lib/horizon.ts` draws):

| Session | Skyline |
|---|---|
| Intervals | one hill per rep, valleys for the recoveries |
| Easy run | low rolling ground; strides are small bumps at the end |
| Long run | low ground that climbs for a faster finish |
| Gym | one flat-topped rock per exercise, one layer per set |
| Rest | a flat horizon |
| Eased by the safety rules | low ground; the planned session stays only as a dotted line |
| A text that can't be read exactly | plain ground and the plan's full words |
| After intervals | the recorded reps: the faster the rep, the taller its hill, its time below it |

**What the sky means:** dawn (a run ahead), rose (gym), a low sun (rest), cloud (low recovery), full morning (trained). It never carries a meaning alone: the title, the line under it and the verdict say the same in words.

**Rules**
- **The Honest Skyline Rule.** Order, number and effort come from the plan or the recording. Widths are approximate, so there is never a scale or a distance on the skyline. If it can't be read, it isn't drawn.
- **One bold thing.** The sky is the only illustration on the screen. Below it: plain headings on the night ground, no boxes (`Section`); tools and long texts open in place (`Fold`); charts sit straight on the night ground. A card is only for something that asks for a decision (a coach suggestion, a plan update, the Garmin key) or for the New plan form.
- **The words.** Sentence case, no all-caps labels, no "A · B · C" strings built in the app; short sentences.
- **The week strip** uses the same language: a hill per run (by distance), a block per gym day; solid is done or today, faded is ahead, a dashed outline was missed (also said in words).
- Text on the sky is Ink, or Haze (#DBE2F0) for the date line: at least 5:1 on every ring it can reach. Secondary text on night is Soft (#A9B6CE, 9.3:1).
- The sky doesn't move. The phone's status bar takes the sky's top color while the screen is open.

## Colors

The palette is a dark indigo night with one warm sunrise accent. Status colors are reserved, and two fixed entity colors are used for charts.

### Primary
- **Sunrise** (#F97316): the single primary action on a screen (start the session, save the check-in, approve the change), the focus ring, and the current-day marker. Text on it is **Night ink** (#0B1020, 6.75:1). White on sunrise fails (2.8:1) and is banned.

### Neutral
- **Night** (#0B1020): the app ground and the bottom-bar background.
- **Surface** (#131A2E): cards and sheets.
- **Surface raised** (#1B2440): chips, quiet buttons, a selected row, and anything inside a card.
- **Hairline** (rgba(255,255,255,0.08)): dividers only, never the edge of an input.
- **Field edge** (#6B7794): the border of inputs and toggles. It is 3.86:1 on surface, which passes the 3:1 rule for UI boundaries.
- **Ink** (#F1F5F9): primary text, 15.8:1 on surface.
- **Ink muted** (#94A3B8): secondary text and units, 6.7:1 on surface.

### Status (reserved, always with an icon and a label)
- **Done** (#34D399): a session completed as planned, recovered, "ready to push".
- **Caution** (#FBBF24): hold back, a missed session, data incomplete.
- **Alert** (#F87171): pain, illness, or a safety rule that blocks intensity.

### Entities (charts and tags)
- **Run** (#3D9BE9, "Dawn blue"): running everywhere — bars, lines, tags.
- **Strength** (#D0649F, "Rose"): strength everywhere.

These two passed the dataviz validator on Surface: the lightness band, the chroma floor, colorblind (deutan) ΔE 11.8, and the normal-vision ΔE 23. They follow the entity, never its rank.

### Named Rules
**The One Sunrise Rule.** At most one sunrise-orange *control* per screen (the sky on Today is scenery, and the active tab icon doesn't count), and it is the next thing to do. If two things look urgent, one of them isn't.

**The Earned Color Rule.** Green, amber and red appear only when the state is real. A normal day is mostly ink on night.

## Typography

**Display Font:** Barlow Condensed (with Barlow, system-ui)
**Body Font:** Barlow (with system-ui)

**Character:** Barlow Condensed reads like a race bib or a track clock: tall, upright, efficient numbers. Barlow is the same family's calm, readable voice for explanations. Both are self-hosted (`@fontsource`), so the PWA works offline and makes no requests to Google Fonts.

### Hierarchy
- **Display** (600, 3.5rem, line-height 1, tabular figures): the one hero number on a screen, such as today's distance, the countdown or the predicted race time.
- **Headline** (600, 1.75rem, line-height 1.1): the session name ("Intervals"), screen titles.
- **Title** (600, 1.125rem): card titles, button labels.
- **Body** (400, 1rem, line-height 1.5, at most 60ch): explanations, the Coach's take, the workout description.
- **Label** (500, 0.9375rem, sentence case): table headers, units, chips. Day names under a skyline are 0.8125rem.

### Named Rules
**The Number Leads Rule.** When a block exists to show a number, the number is the biggest thing in it, set in the condensed display face with tabular figures. The words explain it underneath.

**The 16px Floor Rule.** Nothing the athlete has to read is smaller than 16px. Labels and day names are the only smaller text, and they are never the only carrier of meaning.

## Layout

The layout is mobile-first, designed at 360–412px (Android) and tested down to 360px. There is a single column with a 16px side gutter. The bottom navigation bar holds four destinations: **Today · Plan · Progress · Coach**. Primary actions sit in the bottom half, within thumb reach, above the bar.

On a wider screen the bottom bar stays. Every screen stays one column (max 640px).

Spacing follows a 4px base: 4 / 8 / 16 / 24 / 40. There is 24px between blocks on a screen and 16px inside a card. The safe areas are respected (`env(safe-area-inset-*)`, `100dvh`).

## Elevation & Depth

Depth comes from tonal layers, with no drop shadows. Night is the floor, surface sits on it, and surface-raised sits inside surface. A sheet (the check-in, a change proposal) slides up from the bottom on surface with a dimmed night scrim behind it.

### Named Rules
**The No-Shadow Rule.** Layers are told apart by tone, not shadow. Glow is reserved for the focus ring (a 2px sunrise outline with a 2px night gap).

## Shapes

Shapes are soft but not bubbly:
- Cards and sheets: 20px.
- Buttons: 14px.
- Inputs: 8px.
- Chips and status pills: fully rounded.

Progress (the week, the plan) is shown with simple geometric marks: a filled circle for done, an outlined circle for upcoming, a struck-through circle for missed. Each mark also has a label.

## Do's and Don'ts

### Do:
- **Do** open Today with today's session, its target paces and the readiness verdict, before anything else.
- **Do** use Lucide line icons at 20–24px, with an `aria-label` on any icon that stands alone.
- **Do** set every pace, distance and time in tabular figures (`font-variant-numeric: tabular-nums`).
- **Do** keep touch targets at 48px or more, and the primary button at 56px.
- **Do** show "no data" in plain words when a source is missing, styled in ink muted.
- **Do** respect `prefers-reduced-motion`. Motion is short (150–250ms) and only for state changes (a sheet opening, a check filling in).

### Don't:
- **Don't** use emoji as icons or decoration.
- **Don't** put white text on sunrise orange.
- **Don't** use status colors for anything but status, or entity colors for anything but runs and strength.
- **Don't** use a second y-axis on charts. Use two charts instead.
- **Don't** repeat the same sentence in a title and the line under it.
- **Don't** use pure black (#000) grounds or pure white (#FFF) slabs. At 05:30 a white surface is a flash of glare.
