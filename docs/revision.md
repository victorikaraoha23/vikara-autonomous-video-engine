# The revision system

When creative QA rejects a render, the revision system
(`engine/director/revision.py`) repairs it with the cheapest sufficient
action instead of regenerating everything. Old behavior — a whole-spec
replan — is now the fallback, not the default.

## Triage

Every QA finding is classified:

| Finding | Disposition |
| --- | --- |
| Blocking (critical / hard / major) and attributed to a scene | **scene_repair** — the finding's `scene_id`, or a scene id mentioned in the issue text |
| Blocking with no scene attribution (pacing, arc, variety) | **full_replan** — bounded regeneration of the whole plan |
| Non-blocking (minor / warning / advisory) | **logged** — recorded in the audit trail, no action |
| Nothing auto-repairable, or revision budget exhausted | **human_review** — explicit `qa_human_review_required` event; nothing changes silently |

Escalation ladder: scene repair first, full replan only for unattributable
structural findings.

## Targeted scene repair

`Director.repair_scenes(spec, targets)` re-prompts **only** the flagged
scene, with the current scene JSON, the findings for it, the family
contract, and hard rules (keep the exact `scene_id`, keep duration within a
second, preserve transitions). The result is validated against the same
strict `Scene` union used for full plans.

- Untouched scenes keep their rendered checkpoints, so a repair re-renders
  far less than a replan.
- The repaired scene id is forced back to the original if the model drifts.
- A scene that cannot be repaired within the bounded attempts keeps its
  original payload and is reported in `repair_failures` — never silently
  changed.
- At most 4 scenes are repaired per attempt (`MAX_SCENE_REPAIRS_PER_ATTEMPT`).

## Audit trail

Every attempt is appended to `data/jobs/<job>/qa/revisions.json` and to a
`qa_revision_attempt` job event: attempt number, action, findings considered,
issues, scene ids targeted, scenes changed, repair failures, outcome
(`revised` / `repair_failed` / `human_review` / `no_auto_action`), and token
usage. The log survives across re-render rounds of the same job.

## Budget

`VIKARA_QA_MAX_CREATIVE_REVISIONS` (default 1, max 5) bounds how many times
QA may trigger a re-render. When the budget is spent and the review still
fails, the job completes flagged `needs_human_review: true` with the
contact sheet and sampled frames ready for a human.
