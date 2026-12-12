from __future__ import annotations

import json
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import build_timeline
from engine.assets.planner import plan_job_assets
from engine.audio.production import plan_job_audio
from engine.audio.sync import retime_spec_to_narration
from engine.config import get_settings
from engine.qa.contact_sheet import build_contact_sheet
from engine.qa.creative import CATEGORY_WEIGHTS, compute_scorecard, run_creative_review, sample_frames
from engine.qa.technical import run_technical_qa
from engine.database.models import Job
from engine.database.repositories import (
    JobRepository,
    JobSceneRepository,
    JobStageRepository,
    WebhookDeliveryRepository,
)
from engine.delivery.webhooks import schedule_callback
from engine.director.director import Director, DirectorOptions
from engine.director.providers import build_provider
from engine.director.storyboard_check import (
    build_storyboard_document,
    storyboard_errors,
)
from engine.director.revision import (
    RepairAction,
    RevisionAttempt,
    classify_findings,
    load_revision_log,
    next_revision_action,
    write_revision_log,
)
from engine.observability.metrics import METRICS, stage_timer
from engine.rendering.profiles import normalise_profile
from engine.orchestration.retry import (
    PermanentJobError,
    next_attempt_at,
    should_retry,
)
from engine.rendering.checkpoints import JobCancelled
from engine.rendering.pipeline import render_video_spec
from engine.rendering.remotion_renderer import job_dir

logger = logging.getLogger(__name__)


class DbCheckpoint:
    """Database-backed scene checkpoints for one running job."""

    def __init__(self, job_id: str, worker: Worker) -> None:
        self.job_id = job_id
        self.worker = worker

    def should_cancel(self) -> bool:
        job = self.worker.jobs.get(self.job_id)
        return bool(job and job.cancel_requested)

    def completed_scene(self, scene_id: str, input_hash: str):
        record = self.worker.scenes.get_completed(self.job_id, scene_id, input_hash)
        return Path(record.output_file) if record and record.output_file else None

    def record_scene(self, scene_id: str, input_hash: str, renderer: str, output_file: str) -> None:
        self.worker.scenes.record_completed(self.job_id, scene_id, input_hash, renderer, output_file)

    def record_scene_failure(self, scene_id: str, error: str) -> None:
        self.worker.scenes.record_failure(self.job_id, scene_id, error)


class Worker:
    """Database-backed production worker.

    PostgreSQL is the source of truth. The worker claims jobs atomically,
    heartbeats while rendering, reuses scene checkpoints on retry, and
    recovers stale jobs from expired heartbeats.
    """

    def __init__(self, worker_id: str | None = None) -> None:
        self.settings = get_settings()
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.jobs = JobRepository()
        self.stages = JobStageRepository()
        self.scenes = JobSceneRepository()
        self.webhooks = WebhookDeliveryRepository()
        self._stop = threading.Event()
        self._inflight = 0
        self._lock = threading.Lock()
        self._pool: ThreadPoolExecutor | None = None
        self._dispatcher_thread: threading.Thread | None = None

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        logger.info(
            "Worker started",
            extra={
                "extra": {
                    "worker": self.worker_id,
                    "max_concurrent": self.settings.worker_max_concurrent,
                }
            },
        )
        self._pool = ThreadPoolExecutor(max_workers=self.settings.worker_max_concurrent)
        self._dispatcher_thread = threading.Thread(
            target=self._run_dispatcher, name="webhook-dispatcher", daemon=True
        )
        self._dispatcher_thread.start()
        try:
            while not self._stop.is_set():
                try:
                    self.recover_stale_jobs()
                    if self._try_claim_and_submit():
                        continue
                except Exception:
                    logger.exception("Worker poll failed; will retry")
                self._stop.wait(self.settings.worker_poll_interval_seconds)
        finally:
            self._stop.set()
            self._pool.shutdown(wait=True)
            if self._dispatcher_thread is not None:
                self._dispatcher_thread.join(timeout=5)
            logger.info("Worker stopped", extra={"extra": {"worker": self.worker_id}})

    def _run_dispatcher(self) -> None:
        from engine.delivery.webhooks import WebhookDispatcher

        dispatcher = WebhookDispatcher(
            self.webhooks,
            secret=self.settings.signing_secret,
            timeout_seconds=self.settings.webhook_timeout_seconds,
            max_attempts=self.settings.webhook_max_attempts,
            poll_interval_seconds=self.settings.webhook_poll_interval_seconds,
            allow_private_networks=self.settings.webhook_allow_private_networks,
            allowed_hosts=set(self.settings.webhook_allowed_hosts),
            public_base_url=self.settings.public_base_url,
            signed_url_ttl_seconds=self.settings.signed_url_ttl_seconds,
        )
        while not self._stop.is_set():
            try:
                dispatcher.run_once()
            except Exception:
                logger.exception("Webhook dispatcher crashed")
            self._stop.wait(self.settings.webhook_poll_interval_seconds)

    def recover_stale_jobs(self) -> list[str]:
        recovered = self.jobs.requeue_stale_jobs()
        for job_id in recovered:
            job = self.jobs.get(job_id)
            if job is not None and job.status in {"failed", "cancelled"}:
                self._schedule_callback(job, job.status, error=job.error)
            logger.warning(
                "Recovered stale job",
                extra={"job_id": job_id, "event": "stale_recovery", "status": job.status if job else None},
            )
        return recovered

    def _try_claim_and_submit(self) -> bool:
        with self._lock:
            if self._inflight >= self.settings.worker_max_concurrent:
                return False
            job = self.jobs.claim_next_queued(self.worker_id)
            if job is None:
                return False
            self._inflight += 1
        assert self._pool is not None
        self._pool.submit(self._run_with_slot, job.id)
        return True

    def _run_with_slot(self, job_id: str) -> None:
        try:
            self.process_job(job_id)
        except Exception:
            logger.exception("Job execution crashed", extra={"job_id": job_id})
        finally:
            with self._lock:
                self._inflight -= 1

    def process_job(self, job_id: str) -> None:
        """Execute one claimed job with checkpoints, heartbeats, and bounded retries."""
        job = self.jobs.get(job_id)
        if job is None:
            return
        logger.info("Processing job", extra={"job_id": job_id, "event": "job_started"})
        hb_stop = threading.Event()
        heartbeat = threading.Thread(
            target=self._heartbeat_loop, args=(job_id, hb_stop), daemon=True
        )
        heartbeat.start()
        try:
            if job.cancel_requested:
                raise JobCancelled("Cancellation requested before execution")
            request = job.request or {}
            if job.spec:
                self._execute_spec_job(job)
            elif request.get("brief") or request.get("script"):
                self._execute_directed_job(job)
            else:
                raise PermanentJobError("Job has neither a validated spec nor a brief/script input")
        except JobCancelled as exc:
            self._finish_cancelled(job_id, str(exc))
        except Exception as exc:
            current = self.jobs.get(job_id)
            if current is not None and current.cancel_requested:
                self._finish_cancelled(job_id, "Cancellation requested")
            else:
                self._handle_failure(job, exc)
        finally:
            hb_stop.set()
            heartbeat.join(timeout=1)

    def _heartbeat_loop(self, job_id: str, hb_stop: threading.Event) -> None:
        while not hb_stop.is_set():
            try:
                self.jobs.heartbeat(job_id, self.worker_id)
            except Exception:
                logger.exception("Job heartbeat failed", extra={"job_id": job_id})
            hb_stop.wait(self.settings.worker_heartbeat_interval_seconds)

    def _check_cancel(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if job is not None and job.cancel_requested:
            raise JobCancelled("Cancellation requested")

    def _execute_spec_job(self, job: Job) -> None:
        self.stages.upsert_started(job.id, "validate")
        try:
            spec = VideoSpec.model_validate(job.spec)
        except Exception as exc:
            raise PermanentJobError(f"Invalid video spec: {exc}") from exc
        self._check_cancel(job.id)
        self.stages.mark_completed(job.id, "validate")
        updated_job = self.jobs.update(job.id, scenes=[scene.scene_id for scene in spec.scenes])
        self._render_and_complete(updated_job or job, spec)

    def _execute_directed_job(self, job: Job) -> None:
        """Turn every brief or script into the canonical VideoSpec pipeline."""
        with stage_timer("direct"):
            self._execute_directed_job_inner(job)

    def _execute_directed_job_inner(self, job: Job) -> None:
        self.stages.upsert_started(job.id, "direct")
        provider = build_provider(self.settings)
        if provider is None:
            raise PermanentJobError(
                "No AI provider configured for brief/script jobs; set "
                "VIKARA_DIRECTOR_PROVIDER (or submit a 'spec' directly)"
            )
        director = Director(provider, repair_attempts=self.settings.director_repair_attempts)
        request = job.request or {}
        options = DirectorOptions(
            width=request.get("width", 1080),
            height=request.get("height", 1920),
            fps=request.get("fps", 30),
            target_seconds=request.get("target_seconds", 30.0),
            format=request.get("format", "standard"),
        )
        brief = request.get("brief")
        if brief:
            plan, response = director.plan_from_brief(brief, options)
        else:
            plan, response = director.plan_from_script(request["script"], options)
        self._check_cancel(job.id)
        structural_errors = storyboard_errors(plan)
        if structural_errors:
            raise PermanentJobError(
                "Storyboard failed structural validation: "
                + "; ".join(structural_errors[:5])
            )
        document = build_storyboard_document(
            plan, target_seconds=options.target_seconds
        )
        storyboard_path = Path(job_dir(job.id)) / "storyboard.json"
        storyboard_path.parent.mkdir(parents=True, exist_ok=True)
        storyboard_path.write_text(
            json.dumps(document, indent=2), encoding="utf-8"
        )
        updated_job = self.jobs.update(
            job.id,
            spec=plan.spec.model_dump(),
            narration_script=plan.narration_script,
            title=plan.title[:200],
            scenes=[scene.scene_id for scene in plan.spec.scenes],
        )
        if updated_job is None:
            raise RuntimeError(f"Job {job.id} disappeared after storyboard generation")
        self.jobs.add_event(
            job.id,
            "storyboard_validated",
            stage="direct",
            detail={
                "provider": response.provider,
                "model": response.model,
                "scene_count": len(plan.spec.scenes),
                "storyboard_warnings": len(document["warnings"]),
                "usage": response.usage,
            },
        )
        self.stages.mark_completed(job.id, "direct")
        self._render_and_complete(
            updated_job,
            plan.spec,
            beat_roles={
                scene_id: beat.role for beat in plan.beats for scene_id in beat.scene_ids
            },
        )

    def _prepare_assets(self, job: Job, spec: VideoSpec) -> None:
        """Resolve and validate every asset the spec needs, before rendering."""
        with stage_timer("assets"):
            self._prepare_assets_inner(job, spec)

    def _prepare_assets_inner(self, job: Job, spec: VideoSpec) -> None:
        self._check_cancel(job.id)
        self.jobs.update(job.id, stage="assets")
        self.stages.upsert_started(job.id, "assets")
        output_dir = job_dir(job.id)
        manifest = plan_job_assets(spec, job.id, output_dir)
        manifest_path = Path(output_dir) / "assets" / "manifest.json"
        self.stages.mark_completed(job.id, "assets", output_file=str(manifest_path))
        self.jobs.add_event(
            job.id,
            "assets_ready",
            stage="assets",
            detail={"count": len(manifest["assets"])},
        )

    def _prepare_audio(
        self, job: Job, spec: VideoSpec, beat_roles: dict[str, str] | None = None
    ) -> Path | None:
        """Produce narration, music, mix, and captions before rendering."""
        with stage_timer("audio"):
            return self._prepare_audio_inner(job, spec, beat_roles=beat_roles)

    def _prepare_audio_inner(
        self, job: Job, spec: VideoSpec, beat_roles: dict[str, str] | None = None
    ) -> Path | None:
        self._check_cancel(job.id)
        self.jobs.update(job.id, stage="audio")
        self.stages.upsert_started(job.id, "audio")
        request = job.request or {}
        narration = job.narration_script or request.get("narration_script")
        manifest = plan_job_audio(
            spec,
            narration,
            job.id,
            job_dir(job.id),
            include_music=request.get("include_music", True),
            include_captions=request.get("include_captions", True),
            beat_roles=beat_roles,
        )
        quality_profile = request.get("quality_profile", "standard")
        if quality_profile == "production":
            voiced = [s for s in manifest["segments"] if s.get("status") == "validated"]
            if not voiced:
                raise PermanentJobError(
                    "Production profile requires validated narration; configure a TTS provider and narration script."
                )
            if not manifest.get("music") or manifest["music"].get("status") != "validated":
                raise PermanentJobError("Production profile requires a validated music bed.")
            if not manifest.get("captions") or manifest["captions"].get("status") != "validated":
                raise PermanentJobError("Production profile requires generated SRT/VTT captions.")
        manifest_path = Path(job_dir(job.id)) / "audio" / "manifest.json"
        self.stages.mark_completed(job.id, "audio", output_file=str(manifest_path))
        self.jobs.add_event(
            job.id,
            "audio_ready",
            stage="audio",
            detail={
                "narration_segments": sum(
                    1 for s in manifest["segments"] if s["status"] == "validated"
                ),
                "skipped_segments": sum(
                    1 for s in manifest["segments"] if s["status"] == "skipped"
                ),
                "music": manifest["music"] is not None,
                "audio_present": manifest["audio_present"],
                "captions": manifest["captions"] is not None,
            },
        )
        if manifest["mix"] is not None:
            return Path(manifest["mix"]["file"])
        return None

    def _render_and_complete(
        self,
        job: Job,
        spec: VideoSpec,
        qa_budget: int | None = None,
        beat_roles: dict[str, str] | None = None,
    ) -> None:
        if qa_budget is None:
            qa_budget = self.settings.qa_max_creative_revisions
        self._prepare_assets(job, spec)
        audio_path = self._prepare_audio(job, spec, beat_roles=beat_roles)
        retimed = retime_spec_to_narration(
            spec, job_dir(job.id) / "audio" / "narration"
        )
        if retimed is not None:
            spec = retimed
            audio_path = self._prepare_audio(job, spec, beat_roles=beat_roles)
        self.jobs.update(job.id, stage="render")
        self.stages.upsert_started(job.id, "render")
        profile = normalise_profile(
            (job.request or {}).get("render_profile", self.settings.render_profile)
        )
        request = job.request or {}
        quality_profile = request.get("quality_profile", "standard")
        captions_path = Path(job_dir(job.id)) / "captions.srt"
        if quality_profile == "production" and not captions_path.is_file():
            raise PermanentJobError("Production profile requires captions.srt before rendering.")
        with stage_timer("render"):
            result = render_video_spec(
                spec,
                job_dir(job.id),
                checkpoint=DbCheckpoint(job.id, self),
                audio_path=audio_path,
                captions_path=captions_path if captions_path.is_file() else None,
                render_profile=profile,
            )
        self._check_cancel(job.id)
        self.stages.mark_completed(job.id, "render", output_file=result["output_file"])
        self._finish_with_qa(job, spec, result, qa_budget, beat_roles=beat_roles)

    def _finish_with_qa(
        self,
        job: Job,
        spec: VideoSpec,
        result: dict,
        qa_budget: int,
        beat_roles: dict[str, str] | None = None,
    ) -> None:
        """Run QA on the rendered output; may trigger one bounded revision."""
        with stage_timer("qa"):
            self._finish_with_qa_inner(job, spec, result, qa_budget, beat_roles=beat_roles)

    def _finish_with_qa_inner(
        self,
        job: Job,
        spec: VideoSpec,
        result: dict,
        qa_budget: int,
        beat_roles: dict[str, str] | None = None,
    ) -> None:
        self._check_cancel(job.id)
        self.jobs.update(job.id, stage="qa")
        self.stages.upsert_started(job.id, "qa")
        output_dir = Path(job_dir(job.id))
        request = job.request or {}
        qa_dir = output_dir / "qa"
        qa_dir.mkdir(parents=True, exist_ok=True)

        audio_manifest = {}
        audio_manifest_path = output_dir / "audio" / "manifest.json"
        if audio_manifest_path.exists():
            audio_manifest = json.loads(audio_manifest_path.read_text(encoding="utf-8"))

        quality_profile = request.get("quality_profile", "standard")
        technical = run_technical_qa(
            spec,
            output_dir,
            audio_manifest=audio_manifest,
            include_captions=request.get("include_captions", True),
            require_audio=quality_profile == "production",
            require_burned_captions=quality_profile == "production",
        )
        technical_path = qa_dir / "technical_report.json"
        technical_path.write_text(json.dumps(technical, indent=2), encoding="utf-8")
        if not technical["passed"]:
            self.jobs.add_event(
                job.id, "qa_failed", stage="qa",
                detail={"failures": technical["failures"]},
            )
            raise PermanentJobError(
                f"Technical QA failed: {', '.join(technical['failures'])}"
            )

        frames = sample_frames(
            build_timeline(spec),
            Path(result["output_file"]),
            output_dir,
            max_frames=self.settings.qa_max_sample_frames,
        )

        review = None
        response = None
        contact_sheet: Path | None = None
        if frames:
            try:
                contact_sheet = build_contact_sheet(frames, qa_dir / "contact_sheet.jpg")
            except Exception:
                logger.exception("Contact sheet generation failed", extra={"extra": {"job_id": job.id}})

        provider = build_provider(self.settings) if self.settings.qa_creative_review else None
        review = None
        response = None
        scorecard = None
        if provider is None and quality_profile == "production":
            raise PermanentJobError(
                "Production profile requires creative QA with a vision-capable provider; enable qa_creative_review."
            )
        if provider is not None:
            review, response = run_creative_review(
                provider, spec, audio_manifest.get("segments", []), frames=frames,
                audio_context={**audio_manifest, "technical_report": technical},
            )
            scorecard = compute_scorecard(review)
        creative_path = qa_dir / "creative_report.json"
        if review is not None:
            report = review.model_dump()
            report["scorecard"] = {
                "overall": scorecard.overall,
                "categories": scorecard.categories,
                "blocking_findings": scorecard.blocking_findings,
                "accepted": scorecard.accepted,
                "reasons": scorecard.reasons,
                "weights": dict(CATEGORY_WEIGHTS),
                "thresholds": {"overall": 85, "category": 80},
            }
            report["contact_sheet"] = str(contact_sheet) if contact_sheet else None
            report["sampled_frames"] = [str(frame) for frame in frames]
            creative_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        findings = [f.issue for f in review.findings] if review is not None else []
        needs_human_review = scorecard is None or not scorecard.accepted
        if review is not None and scorecard is not None and not scorecard.accepted and findings:
            triage = classify_findings(review.findings, spec)
            action = next_revision_action(triage)
            if qa_budget <= 0:
                action = RepairAction.HUMAN_REVIEW
            revision_log = load_revision_log(qa_dir)
            attempt_number = len(revision_log) + 1

            def record_attempt(attempt: RevisionAttempt) -> None:
                revision_log.append(attempt)
                write_revision_log(qa_dir, revision_log)
                self.jobs.add_event(
                    job.id, "qa_revision_attempt", stage="qa",
                    detail=attempt.model_dump(mode="json"),
                )

            if action is RepairAction.HUMAN_REVIEW:
                record_attempt(RevisionAttempt(
                    attempt=attempt_number,
                    action=action,
                    findings_considered=len(findings),
                    issues=findings[:10],
                    outcome="human_review" if qa_budget <= 0 else "no_auto_action",
                ))
                self.jobs.add_event(
                    job.id, "qa_human_review_required", stage="qa",
                    detail={"findings": findings[:10], "budget_left": qa_budget},
                )
            elif action is RepairAction.SCENE_REPAIR:
                director = Director(
                    provider, repair_attempts=self.settings.director_repair_attempts
                )
                repaired_spec, changed, repair_failures, revision_response = (
                    director.repair_scenes(spec, triage.scene_targets)
                )
                record_attempt(RevisionAttempt(
                    attempt=attempt_number,
                    action=action,
                    findings_considered=len(findings),
                    issues=findings[:10],
                    scene_ids=sorted(triage.scene_targets),
                    scenes_changed=changed,
                    repair_failures=repair_failures,
                    outcome="revised" if changed else "repair_failed",
                    usage=revision_response.usage if revision_response else {},
                ))
                if changed:
                    self.jobs.update(
                        job.id,
                        spec=repaired_spec.model_dump(),
                        scenes=[scene.scene_id for scene in repaired_spec.scenes],
                    )
                    self.stages.mark_completed(job.id, "qa", output_file=str(technical_path))
                    logger.info(
                        "Creative QA failed; repairing flagged scenes in place",
                        extra={"extra": {
                            "job_id": job.id,
                            "scenes": changed,
                            "repair_failures": len(repair_failures),
                        }},
                    )
                    METRICS.observe_qa("revised", scorecard.overall if scorecard else None)
                    self._render_and_complete(
                        job, repaired_spec, qa_budget=qa_budget - 1, beat_roles=beat_roles
                    )
                    return
            else:
                director = Director(
                    provider, repair_attempts=self.settings.director_repair_attempts
                )
                plan, revision_response = director.plan_revision(spec, findings)
                self.jobs.update(
                    job.id,
                    spec=plan.spec.model_dump(),
                    scenes=[scene.scene_id for scene in plan.spec.scenes],
                )
                record_attempt(RevisionAttempt(
                    attempt=attempt_number,
                    action=action,
                    findings_considered=len(findings),
                    issues=findings[:10],
                    outcome="revised",
                    usage=revision_response.usage,
                ))
                self.stages.mark_completed(job.id, "qa", output_file=str(technical_path))
                logger.info(
                    "Creative QA failed; rebuilding with full replan",
                    extra={"extra": {"job_id": job.id, "findings": len(findings)}},
                )
                METRICS.observe_qa("revised", scorecard.overall if scorecard else None)
                self._render_and_complete(
                    job,
                    plan.spec,
                    qa_budget=qa_budget - 1,
                    beat_roles={
                        scene_id: beat.role
                        for beat in plan.beats
                        for scene_id in beat.scene_ids
                    },
                )
                return

        self.stages.mark_completed(job.id, "qa", output_file=str(technical_path))
        if scorecard is not None:
            METRICS.observe_qa(
                "accepted" if scorecard.accepted else "human_review",
                scorecard.overall,
            )
        self.jobs.add_event(
            job.id, "qa_completed", stage="qa",
            detail={
                "technical": "pass",
                "creative": (
                    "pass" if scorecard is not None and scorecard.accepted
                    else "fail" if review is not None else "skipped"
                ),
                "needs_human_review": needs_human_review,
                "sampled_frames": len(frames),
            },
        )

        if quality_profile == "production" and (scorecard is None or not scorecard.accepted):
            reasons = scorecard.reasons if scorecard is not None else ["creative review was not performed"]
            self.jobs.add_event(
                job.id, "qa_human_review_required", stage="qa",
                detail={"reasons": reasons, "sampled_frames": len(frames)},
            )
            raise PermanentJobError(
                "Production creative QA did not pass: " + "; ".join(reasons)
            )

        completed = self.jobs.transition(
            job.id, "completed", stage="packaging",
            output_file=result["output_file"],
            output_checksum=result["output_checksum"],
            renderer_version=result["renderer_version"],
            error=None,
        )
        if completed is None:
            current = self.jobs.get(job.id)
            if current is not None and current.status == "completed":
                return
            self._check_cancel(job.id)
            raise RuntimeError("Job could not transition to completed")
        refreshed = self.jobs.get(job.id)
        if refreshed is not None:
            self._schedule_callback(refreshed, "completed")
        logger.info("Job rendered", extra={"job_id": job.id, "event": "render_completed"})

    def _finish_cancelled(self, job_id: str, detail: str) -> None:
        current = self.jobs.get(job_id)
        stage = current.stage if current is not None else "render"
        cancelled = self.jobs.transition(job_id, "cancelled", stage=stage, error=detail)
        if cancelled is None:
            return
        self.jobs.update(job_id, claimed_by=None, heartbeat_at=None)
        job = self.jobs.get(job_id)
        if job is not None:
            self._schedule_callback(job, "cancelled", error=detail)
        logger.info("Job cancelled", extra={"job_id": job_id, "event": "job_cancelled"})

    def _schedule_callback(self, job: Job, status: str, error: str | None = None) -> None:
        """Persist a terminal-state callback for independent webhook delivery."""
        url = (job.request or {}).get("callback_url")
        if not url:
            return
        if not self.settings.signing_secret or not self.settings.public_base_url:
            logger.error(
                "Callback not scheduled: signing secret or public base URL is missing",
                extra={"job_id": job.id},
            )
            return
        payload = {
            "job_id": job.id,
            "status": status,
            "title": job.title,
            "error": error,
            "output_checksum": job.output_checksum,
            "video_url": None,
            "result_url": None,
        }
        schedule_callback(
            self.webhooks,
            job.id,
            url,
            payload,
            max_attempts=self.settings.webhook_max_attempts,
            allow_private_networks=self.settings.webhook_allow_private_networks,
            allowed_hosts=set(self.settings.webhook_allowed_hosts),
        )

    def _handle_failure(self, job: Job, exc: Exception) -> None:
        job_id = job.id
        current = self.jobs.get(job_id)
        stage = current.stage if current is not None else (job.stage or "render")
        retry = should_retry(job.attempts, job.max_attempts, exc)
        if retry:
            self.stages.mark_failed(job_id, stage, str(exc), retrying=True)
            self.jobs.transition(
                job_id, "queued", stage=stage, error=str(exc),
                claimed_by=None, heartbeat_at=None,
                next_attempt_at=next_attempt_at(job.attempts),
            )
            logger.warning(
                "Job failed; scheduled retry",
                extra={
                    "job_id": job_id,
                    "event": "job_retry",
                    "extra": {"attempts": job.attempts, "error": str(exc)[:200]},
                },
            )
        else:
            self.stages.mark_failed(job_id, stage, str(exc), retrying=False)
            failed = self.jobs.transition(job_id, "failed", stage=stage, error=str(exc))
            if failed is None:
                current = self.jobs.get(job_id)
                if current is not None and current.cancel_requested:
                    self._finish_cancelled(job_id, "Cancellation requested")
                return
            self.jobs.update(job_id, claimed_by=None, heartbeat_at=None)
            self._schedule_callback(failed, "failed", error=str(exc))
            logger.error(
                "Job failed permanently",
                extra={
                    "job_id": job_id,
                    "event": "job_failed",
                    "extra": {"error": str(exc)[:200]},
                },
            )

