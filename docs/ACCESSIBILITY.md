# NewsLens India — Accessibility Compliance & WCAG 2.2 AA Audit

## 1. Compliance Standard & Philosophy

NewsLens India targets **WCAG 2.2 Level AA** compliance across all investigative tools, tables, graphs, and modals. Investigative software should be usable by analysts with diverse sensory, motor, and cognitive abilities without losing analytical depth.

---

## 2. Key Accessibility Implementations

### A. Semantic Structure & Landmarks
- Standard HTML5 landmarks used consistently:
  - `<aside aria-label="Investigation Desk Navigation">` for primary workspace navigation.
  - `<header>` for top telemetry and search triggers.
  - `<main>` for primary workspace bodies.
  - `<nav>` for hierarchical links.
  - `<article>` for independent news items.
- Strict heading hierarchy (`h1` for brand, `h2` for page title, `h3` for card/section, `h4` for sub-sections).

### B. Color Contrast & Visual Indicators
- Primary text (`#101C2C`) on canvas (`#F4F7FB`) exceeds **13:1** (WCAG AA requirement: 4.5:1).
- Secondary metadata (`#64748B`) on canvas exceeds **4.6:1**.
- Dark mode primary text (`#F7F9FC`) on deep ink (`#0B1424`) exceeds **15.5:1**.
- **No Color-Only State Communication:** Statuses (e.g. operational, rate limited, uncertain) always combine icons, distinct labels, and text descriptions alongside color.

### C. Keyboard Operability & Focus Management
- Interactive controls feature visible, high-contrast focus rings (`:focus-visible` with `#20C7B7` and 2px offset).
- **Global Search Modal (`Cmd+K` / `Ctrl+K`):**
  - Traps focus while open.
  - Full keyboard navigation: `ArrowDown` / `ArrowUp` to cycle results, `Enter` to navigate, `Esc` to dismiss.
  - Screen-reader announcement using `role="combobox"` and `aria-expanded`.
- **Article Detail Modal & Drawers:**
  - `Escape` key listener closes the modal.
  - Focus is restored to the initiating trigger upon closing.

### D. Data Visualizations & Non-Pointer Alternatives
- **Cytoscape Graph:** For screen readers and non-pointer users, a fully sortable and filterable **Multi-Publisher Coverage Matrix** table mirrors the entire node and edge relationship dataset.
- **Charts:** All Recharts visualizations are accompanied by accessible summary data tables.

### E. Reduced Motion Preferences
- Explicit CSS media query `@media (prefers-reduced-motion: reduce)` disables non-essential animations, spinner transitions, and smooth scrolling for users with vestibular sensitivities.
