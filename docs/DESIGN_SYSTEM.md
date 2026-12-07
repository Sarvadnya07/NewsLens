# NewsLens India — Design System & Visual Specification

## 1. Brand Identity & Principles

NewsLens India is designed around **analytical discipline, research credibility, and responsible uncertainty**.
The interface avoids generic SaaS dashboard styling, neon cyberpunk tropes, and unverified AI truth indicators. Every color, badge, and metric carries a specific semantic function.

---

## 2. Color Palette & Semantic Tokens

| Token | Hex | Role | Contrast Ratio |
|---|---|---|---|
| **Midnight Navy** | `#101C2C` | Primary identity, dark sidebar, elevated surface | 14.8:1 on light text |
| **Deep Ink** | `#0B1424` | Dark mode main background canvas | 16.2:1 on light text |
| **Electric Teal** | `#20C7B7` | Primary investigative accent, active states, focus rings | 4.8:1 on dark surfaces |
| **Cool White** | `#F7F9FC` | Light text, high-contrast elevated elements | 15.5:1 on Deep Ink |
| **Canvas** | `#F4F7FB` | Main light mode background surface | 13.9:1 on Midnight Navy |
| **Slate** | `#64748B` | Secondary metadata text, subtle borders | 4.6:1 on Canvas |
| **Muted Blue** | `#6E91B8` | Secondary analytical charts, inactive badges | 4.5:1 on Canvas |
| **Amber** | `#D69E36` | Caution, review-required flags, syndication markers | 5.2:1 on dark surfaces |

### Accessible Semantic Tokens
- **Success:** Emerald `#0D9488` / `#10B981` (Operational, active sync, verified records).
- **Warning / Review Required:** Amber `#D69E36` / `#D97706` (Uncertain classification, narrow margins, missing API keys).
- **Error / Failure:** Crimson `#EF4444` / `#DC2626` (Connection drop, invalid request, rate limited).
- **Information / Telemetry:** Royal `#2563EB` / `#38BDF8` (Statistical notes, baseline benchmarks).
- **Borders & Dividers:** Slate `#E2E8F0` (light) / `#1E2E42` (dark).
- **Focus Rings:** Accessible `#20C7B7` with 2px offset.

---

## 3. Typography Scale

NewsLens pairs clean **Inter** for dense tabular data and controls with **Newsreader** (serif) for editorial headers.

| Hierarchy | Desktop Size | Font Weight | Line Height | Application |
|---|---|---|---|---|
| **Page Title** | 28–32 px | Bold (700), Serif | 1.2 | Workspace main headers (`Overview`, `News Monitor`) |
| **Section Heading** | 18–20 px | Bold (700), Serif | 1.3 | Panel headers, card section titles |
| **Card Heading** | 14–16 px | SemiBold (600), Sans | 1.4 | Article titles, provider card names |
| **Body Text** | 13–14 px | Regular (400), Sans | 1.5 | Article excerpts, analytical explanations |
| **Secondary Text** | 11–12 px | Medium (500), Sans | 1.4 | Timestamps, metadata, badges, table cells |
| **KPI Metric Value** | 28–34 px | Bold (700), Serif | 1.0 | Stat card numbers, tabular numerals |
| **Captions / Monospace** | 10–11 px | Medium (500), Mono | 1.2 | Record IDs, timestamps, TF-IDF weights |

Tabular figures (`font-variant-numeric: tabular-nums`) are enforced across all counters, dates, and similarity percentages.

---

## 4. Geometry, Component Sizing & Spacing

Based on a strict 4px grid system:

| Component | Target Height / Radius | Specification |
|---|---|---|
| **Cards & Containers** | 10–14 px radius (`rounded-xl`) | 1px border (`border-slate-200` / `border-slate-800`), subtle shadow (`shadow-xs`) |
| **Buttons (Primary/Secondary)** | 36–42 px height | `px-4 py-2`, `rounded-lg`, bold text, focus-visible outline |
| **Inputs & Textareas** | 40–44 px height | `px-3.5 py-2`, `rounded-lg`, clear focus ring |
| **Compact Action Badges** | 22–26 px height | `px-2.5 py-0.5`, `rounded-full`, 10px uppercase bold |
| **Table Rows** | 44–50 px height | Subtle row dividers, hover highlight, tabular alignment |
| **Modals & Drawers** | 14–16 px radius (`rounded-2xl`) | Backdrop blur, responsive max-height `90vh`, scrollable body |

---

## 5. Reusable Component Catalog

1. **`PageHeader`:** Standardized title, contextual subtitle, status indicator, and workspace action controls.
2. **`KPIStatCard`:** Data-backed metric container with defined count definitions, jewel-tone accent gradient, and recency/status tag.
3. **`GlobalSearchModal`:** Command-palette search modal with debounced queries, keyboard traversal, and result groupings.
4. **`ArticleDetailModal`:** Complete provenance inspection modal with original links, metadata, and cross-workspace actions.
5. **`FilterChip`:** Removable filter pill showing active filter key, value, and one-click dismiss.
6. **`EmptyState`:** Context-specific message with icon, explanation, and clear action button.
7. **`ErrorState`:** Safe RFC 9457 error display with retry trigger.
8. **`LoadingSkeleton`:** Content skeletons preventing layout shift.
