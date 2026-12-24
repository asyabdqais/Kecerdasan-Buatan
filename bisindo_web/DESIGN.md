# DESIGN.md — Isyarat (BISINDO Vision AI)

## 1. Aesthetic Direction
**Style Archetype:** Bold Modern Dark Obsidian SaaS × Coordinated Fluid Motion.  
Deep obsidian matte black (`#09090B`) paired with bold, tight-tracked grotesque sans-serif display typography (`Plus Jakarta Sans` 700–800, `-0.035em`), crisp tabular analytics cards (`SpotlightCard`), interactive diagonal square grid (`Squares`), and subtle handwritten `Caveat` SVG callout annotations.

## 2. Typography System & Header Discipline
- **Display & UI Sans:** `Plus Jakarta Sans`, `Inter`, system-ui, sans-serif (zero serif fonts).
  - Hero H1: `700–800` weight, `line-height: 1.06`, `letter-spacing: -0.035em`, `#FAFAFA`.
  - Brand Wordmark: `700` weight, tight tracking.
  - Metrics & Tables: `font-variant-numeric: tabular-nums`.
- **Handwritten Callout Accent:** `Caveat` (muted `#71717A` / `#A1A1AA`) strictly for subtle curved SVG callouts on wide desktop (`>= 1280px`).
- **Monospace Telemetry:** `Geist Mono`, ui-monospace, monospace.
- **No Decorative Eyebrow Pills (Strict Rule):** Do **NOT** place decorative `rounded-full` eyebrow pill badges or pulsing status dots (`animate-ping` / green dot pills) above `H1` or `H2` headings on any view. Let bold headings lead directly; place real metadata as plain inline `tabular-nums` text or inside functional cards.

## 3. Color & Surface Tokens
- **Canvas:** `#09090B` (Obsidian Dark default) | `#FAFAFA` (Optional Light Mode with View Transition ripple)
- **Surfaces:** `#121215` elevated card (`16px` radius), `#18181C` nested surface (`8px` radius), `#111114` hero command bar interior.
- **Hairlines:** `rgba(255, 255, 255, 0.06)` subtle, `rgba(255, 255, 255, 0.08)` default, `rgba(255, 255, 255, 0.18)` hover.
- **Semantic Accents:** Positive `#10B981`, Highlight/Rank #1 `#F59E0B`, Negative `#EF4444`, Neutral Bar `#52525B`.
- **Signature Prism Border:** Continuously flowing `1.5px` prism gradient (`#4F46E5 → #9333EA → #F59E0B → #38BDF8`) reserved strictly for one focal element per page.

## 4. Motion Architecture
- **Background:** Tilted `<Squares />` (`direction="diagonal"`, `speed={0.3}`, `squareSize={52}`) + faint 8s breathing ambient radial glow + radial vignette mask on Hero; lightweight static grids behind webcam/ML workspaces (`TranslatorView`, `PcaView`).
- **Choreographed Entrance:** Navbar slide-down (`450ms`), `<BlurText />` word-by-word masked slide-up + blur-clear H1 (`delay={60}`), subtitle fade-up (`350ms`), Command Pill spring scale-up (`450ms`), staggered Quick Chips (`550ms+`), and 4 corner-flying `<SpotlightCard />` widgets (`100ms` stagger).
- **Ambient & Spatial Motion:** Asynchronous vertical/rotational float (`5.5s`, `6.8s`, `6.2s`, `7.4s`), spring-damped mouse parallax (`±10px–±16px`), hover straighten + `scale(1.03)`, animated `<CountUp />` numbers, expanding progress bars (`scaleX(0→1)`), and curved SVG callout draw-in.
- **Guardrails:** Full `prefers-reduced-motion` support and clean stacked layout below `1080px`.
