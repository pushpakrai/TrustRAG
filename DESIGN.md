# DESIGN.md — TrustRAG Pro

Visual direction: **Evidence Intelligence Workspace** — inspired by developer terminals and audit logs rather than generic SaaS dashboards.

## Palette
| Token | Hex | Usage |
|---|---|---|
| Background | `#0B0F17` | Page canvas, verbatim quote blocks |
| Surface | `#121826` | Sidebar, secondary containers |
| Card | `#111827` | Evidence cards |
| Border | `#1F2937` | 1px hairline dividers and card borders |
| Text Primary | `#E5E7EB` | Body copy, headings |
| Text Muted | `#9CA3AF` | Metadata, captions, page labels |
| Accent (Verified) | `#10B981` | Primary actions, verified status, quote left-border |
| Warning (Abstained) | `#F59E0B` | Abstention badges and alerts |

## Typography & Layout
- **Font:** System sans-serif for prose and controls; monospace (`ui-monospace, SFMono-Regular, Menlo, monospace`) for verbatim source quotes and setup commands.
- **Container:** `max-width: 1180px`, `2rem` top padding, `1px` borders instead of drop shadows.
- **Anti-slop rules:** No purple/blue gradients, no glassmorphism, no emoji-stuffed headings, no decorative animations.

## Core Surfaces
1. **Sidebar (Knowledge Base):** 1-click `Load sample policy`, file uploader (`PDF`, `TXT`, `MD`), `Active scope` multiselect with chunk counts, guarded deletion (`Manage documents` + confirmation checkbox), and live API/vector backend status.
2. **Research & Verify:** 4 quick prompts, grounded question input, `VERIFIED` / `ABSTAINED` status pill, structured evidence cards (document, page, claim, verbatim quote), blocked-claims table, step latency trace, and evaluation metrics.
3. **Guard Lab:** Live Layer 1 deterministic verification tester (`POST /guard/check`) with valid, hallucinated-number, and unverified-quote presets.
4. **Human Review & Export:** Claim-by-claim `Approve` / `Reject` actions persisted in SQL and exported as `report.md`.
5. **Reliability & Setup:** Run/abstention/review metrics, blocked-claim breakdown chart, and local/cloud setup commands.
