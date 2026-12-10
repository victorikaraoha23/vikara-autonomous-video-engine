"""Revision system: targeted, bounded, audited repair after creative QA.

Replaces whole-spec replanning as the default response to a failed creative
review (audit finding H4). Findings are triaged into three dispositions:

- scene_repair: the finding is attributed to one scene; only that scene is
  re-prompted, validated against the same family contract, and swapped in
  place. Untouched scenes keep their rendered checkpoints, so a targeted
  repair re-renders far less than a replan.
- full_replan: blocking findings with no scene attribution (pacing, arc,
  variety) fall back to the existing bounded full-spec replan.
- human_review: nothing safely auto-repairable, or the revision budget is
  exhausted; the production completes flagged for a human and nothing is
  changed silently.

Every attempt is appended to a revision log (qa/revisions.json) and a job
event so the full repair history survives alongside the QA reports.
"""

from __future__ import annotations

import json
import logging
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from engine.animation.scene_spec import VideoSpec
from engine.qa.creative import BLOCKING_SEVERITIES, CreativeFinding

logger = logging.getLogger(__name__)

MAX_SCENE_REPAIRS_PER_ATTEMPT = 4
MAX_LOGGED_ATTEMPTS = 50


class RepairAction(str, Enum):
    SCENE_REPAIR = "scene_repair"
    FULL_REPLAN = "full_replan"
    HUMAN_REVIEW = "human_review"


class RevisionTriage(BaseModel):
    """Classified QA findings for one revision decision."""

    scene_targets: dict[str, list[str]] = Field(default_factory=dict)
    replan_findings: list[str] = Field(default_factory=list)
    logged: list[str] = Field(default_factory=list)

    @property
    def has_auto_action(self) -> bool:
        return bool(self.scene_targets or self.replan_findings)


def _resolve_scene_id(finding: CreativeFinding, scene_ids: list[str]) -> str | None:
    if finding.scene_id and finding.scene_id in scene_ids:
        return finding.scene_id
    mentioned = [scene_id for scene_id in scene_ids if scene_id in finding.issue]
    return mentioned[0] if len(mentioned) == 1 else None


def classify_findings(findings: list[CreativeFinding], spec: VideoSpec) -> RevisionTriage:
    """Triage findings: scene-attributed repairs, global replans, or log-only."""
    scene_ids = [scene.scene_id for scene in spec.scenes]
    triage = RevisionTriage()
    for finding in findings:
        scene_id = _resolve_scene_id(finding, scene_ids)
        if finding.severity in BLOCKING_SEVERITIES:
            if scene_id:
                triage.scene_targets.setdefault(scene_id, []).append(finding.issue)
            else:
                triage.replan_findings.append(finding.issue)
        else:
            triage.logged.append(finding.issue)
    return triage


def next_revision_action(triage: RevisionTriage) -> RepairAction:
    """Escalation ladder: the cheapest, most targeted repair wins."""
    if triage.scene_targets:
        return RepairAction.SCENE_REPAIR
    if triage.replan_findings:
        return RepairAction.FULL_REPLAN
    return RepairAction.HUMAN_REVIEW


class RevisionAttempt(BaseModel):
    """One audited revision decision and its outcome."""

    attempt: int
    action: RepairAction
    findings_considered: int
    issues: list[str] = Field(default_factory=list, max_length=50)
    scene_ids: list[str] = Field(default_factory=list)
    scenes_changed: list[str] = Field(default_factory=list)
    repair_failures: list[str] = Field(default_factory=list)
    outcome: str
    usage: dict = Field(default_factory=dict)


def load_revision_log(qa_dir: Path) -> list[RevisionAttempt]:
    path = Path(qa_dir) / "revisions.json"
    if not path.exists():
        return []
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Revision log unreadable; starting a fresh log", extra={"extra": {"path": str(path)}})
        return []
    if not isinstance(records, list):
        return []
    attempts: list[RevisionAttempt] = []
    for record in records:
        try:
            attempts.append(RevisionAttempt.model_validate(record))
        except ValidationError:
            continue
    return attempts


def write_revision_log(qa_dir: Path, attempts: list[RevisionAttempt]) -> Path:
    Path(qa_dir).mkdir(parents=True, exist_ok=True)
    path = Path(qa_dir) / "revisions.json"
    path.write_text(
        json.dumps(
            [attempt.model_dump(mode="json") for attempt in attempts[:MAX_LOGGED_ATTEMPTS]],
            indent=2,
        ),
        encoding="utf-8",
    )
    return path
