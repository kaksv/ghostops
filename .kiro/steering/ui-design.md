# UI Design Standards

Dark, premium infrastructure command center with subtle Halloween-inspired branding (ghost motif, no kitsch).

## Design tokens
- Background: #08090D
- Surface: #11131A
- Border: #272B38
- Primary violet: #8B5CF6
- Healthy green: #22C55E
- Warning amber: #F59E0B
- Critical red: #EF4444
- Text: #F4F4F5

Typography: Geist (fallback Inter). Minimal ghost-inspired SVG logo.

## Rules
- Responsive layouts, accessible status indicators (color + icon + text, never color alone).
- Framer Motion for purposeful transitions only (state changes, incident cards); no gratuitous animation.
- Real data only: every chart, count and status reflects server state; loading and empty states designed explicitly.
- Pages: landing, auth, Command Center, Inventory, Topology (P1), Incident Investigation, Recovery Center, Chaos Lab, Reports, Audit Logs, Settings.

## Dashboard KPIs
Infrastructure health, active hosts, healthy services, open incidents, pending approvals, successful recoveries, CPU/memory trends, MTTD, MTTR.
