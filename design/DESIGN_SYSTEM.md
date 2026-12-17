# UI/UX Design Deliverable — Savemom Employee Management & Wellness Platform

## Deliverables in this folder / linked

| Brief requirement | Delivered as |
|---|---|
| Figma design file (all 3 apps) | **Real Figma file**: https://www.figma.com/design/JfpGI3e6RlEAA9m43TynsG — 3 pages (Starter-plan page limit): `00 · Design System + User Flows`, `01 · Mobile App (Flutter)` (8 screens, 390×844), `02 · Portals — Employee (React) + Super Admin` (8 portal + 6 super-admin screens, 1440×900). **Owner action before submission:** open the file → Share → enable "Anyone with the link can view" so reviewers have access. |
| Wireframes for key screens/workflows | Figma page 00 (flow cards) + screen frames are wireframe-to-mid-fidelity with real labels/content |
| High-fidelity UI (colors, type, icons, forms, cards, tables, charts) | Design system below + implemented UI in `web/` and `mobile/` uses these exact tokens; progress rings/badges/tables are live in the portal |
| Reusable design system | This document + Figma page 00 |
| User flow diagrams | Figma page 00 + §Flows below |
| Clickable prototype | `design/prototype.html` (open in any browser; mobile + portal + super-admin journeys clickable). Figma prototype links between frames were **not** wired — the HTML prototype is the clickable deliverable. |
| Responsive specifications | §Responsive below; implemented in `web/src/styles.css` |
| Exported assets | None needed — icons are emoji/system icons; no raster assets |
| Loading/empty/success/error/disabled states | §States below; implemented in web + Flutter (`AsyncView`) |

Honest fidelity note: Figma frames are structured mid-fidelity (real layout,
labels, tokens, components) rather than pixel-polished marketing mockups, and
the design was documented alongside implementation in this handover rather
than submitted for a separate pre-implementation review round.

## Design tokens

| Token | Value | Use |
|---|---|---|
| Primary teal | `#0D9488` | buttons, rings, active nav |
| Deep teal | `#042F2E` | sidebar, headers, headings |
| Background | `#F0FDFA` | app background |
| Card | `#FFFFFF`, border `#CCFBF1`, radius 16 | content cards |
| Muted text | `#64748B` | secondary text |
| Amber | `#F59E0B` | pending / gold |
| Rose | `#E11D48` | reject / danger |
| Silver / Gold / Diamond | `#E2E8F0` / `#FEF3C7` / `#CFFAFE` | award badges |

- Typography: Inter (system sans fallback) — H1 32 bold, H2 24–28 bold, body 14–15, caption 12.
- Spacing: 4pt grid (4/8/12/16/24/32). Radius: cards 16, buttons 12, chips/badges 99.
- Components: primary/ghost/danger buttons, stat cards, progress rings
  (steps/sleep/water/workout), status badges (pending/approved/rejected/
  cancelled), award medal cards, data tables (search/filter/sort/paginate),
  forms with labelled fields, sidebar nav (portal), bottom nav (mobile).

## Screens

- **Mobile (Flutter):** Login, Dashboard, Attendance, Leave & Permissions,
  Wellness (rings, meals, challenges, leaderboard, history), Awards,
  Profile & Notifications, Settings/logout.
- **Employee portal (React):** Dashboard, Employee Management, Attendance,
  Leave & Permissions approvals, Wellness Configuration, Wellness Analytics,
  Awards Configuration, Reports, Notifications/Announcements.
- **Super Admin:** Platform dashboard, Company list, Company onboarding,
  Plans & feature flags, Global templates, Audit logs.

## User flows

1. **Attendance:** Login → Dashboard → Check in → work → Check out → hours
   calculated → history. Duplicate check-in/out blocked with error state.
2. **Leave:** Balances → Apply (type, dates, reason) → manager/HR notified →
   approve/reject → employee notified → balance updated. Cancel while pending.
3. **Permission:** Kind (late arrival / early departure / short absence) →
   date, time, reason → approver decision → status tracked.
4. **Wellness goals:** Admin creates goal (company/department/individual) →
   API resolves effective goal (individual > department > company) → mobile
   rings + portal reflect instantly, no app release.
5. **Awards:** Admin configures Silver/Gold/Diamond rule (metric, threshold,
   period, scope, auto/manual, reward) → employee activity evaluated →
   award issued once per period (no duplicates) → notification, points,
   history, share card.
6. **Company onboarding:** Super Admin registers company + first admin →
   default leave/wellness/award policies seeded → admin adds employees →
   tenant isolation enforced on every query via JWT `company_id`.

## Responsive specifications

- Desktop ≥1024px: 230px sidebar + content max-width 1180px, card grids.
- Tablet 761–1023px: sidebar retained, grids wrap to 2 columns.
- Mobile web ≤760px: sidebar becomes top wrap nav, single-column cards,
  tables scroll horizontally.
- Flutter: 390×844 reference, bottom navigation, pull-to-refresh.

## States

- **Loading:** spinner (Flutter `AsyncView`, portal "Loading…").
- **Empty:** explicit empty copy + CTA (e.g. "No awards yet — log wellness…").
- **Success:** toast/banner with result (e.g. wellness score, award earned).
- **Error:** inline red banner with API `detail` message; form validation.
- **Disabled:** buttons disabled while submitting / after check-in.
