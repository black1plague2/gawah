---
name: gawah-release-strategy
description: "Gawah ships tag gawah-release-1 officially; extra features merge only if ALL are green, else they wait for the next round"
metadata:
  node_type: memory
  type: project
  originSessionId: e119ddde-29a8-491e-9b9a-5df846d7b5c4
  modified: 2026-12-04T16:53:02.775Z
---

Decided by Garv on 4 Dec 2026, for the Gemini hackathon (submission due 6 Dec 2026, 23:59 IST):
- `gawah-release-1` (integration 89d96da) is the official build. It is deployed to the `gawah` Cloud Run service and stays untouched.
- Three extra features (REVIEW queue, Owner ANALYST, Live VIDEO) branch from that tag in their own worktrees and are tested on a separate staging service, `gawah-next` (deploy-next.ps1).
- Merge rule: merge them and record the demo on the merged build only if every one of the three works end to end. Otherwise record on release-1 and finish the features in the next round.

**Why:** Garv wants a 100% safe working build over extra features.
**How to apply:** never deploy feature work to the `gawah` service, and never merge a partial feature set into the official build. Related: [[gawah-lanes-orchestration]]
