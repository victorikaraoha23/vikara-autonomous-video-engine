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
from engine.config import get_settings
from engine.qa.creative import run_creative_review, sample_frames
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
from engine.orchestration import queue
from engine.orchestration.retry import (
    PermanentJobError,
    next_attempt_at,
    should_retry,
)
from engine.rendering.checkpoints import JobCancelled
from engine.rendering.pipeline import render_video_spec
from engine.rendering.remotion_renderer import job_dir, render_script_video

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

    The database is the source of truth: the worker claims queued jobs,
    heartbeats while rendering, reuses scene checkpoints on retry, and
    recovers stale jobs from expired heartbeats. Redis (if reachable) is
    only a wakeup channel to reduce poll latency.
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
                self.recover_stale_jobs()
                if self._try_claim_and_submit():
                    continue
                self._stop.wait(self.settings.worker_poll_interval_seconds)
        finally:
            self._pool.shutdown(wait=True)
            logger.info("Worker stopped", extra={"extra": {"worker": self.worker_id}})

    def _run_dispatcher(self) -> None:
        from engine.delivery.webhooks import WebhookDispatcher

        dispatcher = WebhookDispatcher(
            self.webhooks,
            secret=self.settings.signing_secret,
            timeout_seconds=self.settings.webhook_timeout_seconds,
            max_attempts=self.settings.webhook_max_attempts,
            poll_interval_seconds=self.settings.webhook_poll_interval_seconds,
        )
        while not self._stop.is_set():
            try:
                dispatcher.run_once()
            except Exception:
                logger.exception("Webhook dispatcher crashed")
            self._stop.wait(self.settings.webhook_poll_interval_seconds)

    def recover_stale_jobs(self) -> list[str]:
        requeued = self.jobs.requeue_stale_jobs()
        for job_id in requeued:
            logger.warning(
                "Recovered stale job", extra={"job_id": job_id, "event": "stale_recovery"}
            )
        return requeued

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
            request = job.request or {}
            if job.spec:
                self._execute_spec_job(job)
            elif request.get("brief") or request.get("use_director"):
                self._execute_directed_job(job)
            else:
                self._execute_script_job(job)
        except JobCancelled as exc:
            self._finish_cancelled(job_id, str(exc))
        except Exception as exc:
            self._handle_failure(job, exc)
        finally:
            hb_stop.set()
            heartbeat.join(timeout=1)

    def _heartbeat_loop(self, job_id: str, hb_stop: threading.Event) -> None:
        while not hb_stop.is_set() and not self._stop.is_set():
            self.jobs.heartbeat(job_id, self.worker_id)
            hb_stop.wait(self.settings.worker_heartbeat_interval_seconds)

    def _execute_spec_job(self, job: Job) -> None:
        self.stages.upsert_started(job.id, "validate")
        try:
            spec = VideoSpec.model_validate(job.spec)
        except Exception as exc:
            raise PermanentJobError(f"Invalid video spec: {exc}") from exc
        self.stages.mark_completed(job.id, "validate")
        self._render_and_complete(job, spec)

    def _execute_directed_job(self, job: Job) -> None:
        self.stages.upsert_started(job.id, "direct")
        if job.spec:
            self.stages.mark_completed(job.id, "direct")
            spec = VideoSpec.model_validate(job.spec)
        else:
            provider = build_provider(self.settings)
            if provider is None:
                raise PermanentJobError(
                    "No AI provider configured for brief jobs; set "
                    "VIKARA_DIRECTOR_PROVIDER (or submit a 'spec' directly)"
                )
            director = Director(
                provider, repair_attempts=self.settings.director_repair_attempts
            )
            request = job.request or {}
            options = DirectorOptions(
                width=request.get("width", 1920),
                height=request.get("height", 1080),
                fps=request.get("fps", 30),
            )
            brief = request.get("brief")
            if brief:
                plan, response = director.plan_from_brief(brief, options)
            else:
                plan, response = director.plan_from_script(request["script"], options)
            self.jobs.update(
                job.id,
                spec=plan.spec.model_dump(),
                narration_script=plan.narration_script,
                title=plan.title[:200],
                scenes=[scene.scene_id for scene in plan.spec.scenes],
            )
            self.jobs.add_event(
                job.id,
                "storyboard_validated",
                stage="direct",
                detail={
                    "provider": response.provider,
                    "model": response.model,
                    "scene_count": len(plan.spec.scenes),
                    "usage": response.usage,
                },
            )
            self.stages.mark_completed(job.id, "direct")
            spec = plan.spec
        self._render_and_complete(job, spec)

    def _prepare_assets(self, job: Job, spec: VideoSpec) -> None:
        """Resolve and validate every asset the spec needs, before rendering."""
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

    def _prepare_audio(self, job: Job, spec: VideoSpec) -> Path | None:
        """Produce narration, music, mix, and captions before rendering."""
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
        )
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

    def _render_and_complete(self, job: Job, spec: VideoSpec, qa_budget: int | None = None) -> None:
        if qa_budget is None:
            qa_budget = self.settings.qa_max_creative_revisions
        self._prepare_assets(job, spec)
        audio_path = self._prepare_audio(job, spec)
        self.stages.upsert_started(job.id, "render")
        result = render_video_spec(
            spec,
            job_dir(job.id),
            checkpoint=DbCheckpoint(job.id, self),
            audio_path=audio_path,
        )
        self.stages.mark_completed(job.id, "render", output_file=result["output_file"])
        self._finish_with_qa(job, spec, result, qa_budget)

    def _finish_with_qa(self, job: Job, spec: VideoSpec, result: dict, qa_budget: int) -> None:
        """Run QA on the rendered output; may trigger one bounded revision."""
        self.stages.upsert_started(job.id, "qa")
        output_dir = Path(job_dir(job.id))
        request = job.request or {}
        qa_dir = output_dir / "qa"
        qa_dir.mkdir(parents=True, exist_ok=True)

        audio_manifest = {}
        audio_manifest_path = output_dir / "audio" / "manifest.json"
        if audio_manifest_path.exists():
            audio_manifest = json.loads(audio_manifest_path.read_text(encoding="utf-8"))

        technical = run_technical_qa(
            spec,
            output_dir,
            audio_manifest=audio_manifest,
            include_captions=request.get("include_captions", True),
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
        provider = build_provider(self.settings) if self.settings.qa_creative_review else None
        if provider is not None:
            review, response = run_creative_review(
                provider, spec, audio_manifest.get("segments", [])
            )
        creative_path = qa_dir / "creative_report.json"
        if review is not None:
            creative_path.write_text(json.dumps(review.model_dump(), indent=2), encoding="utf-8")

        findings = [f.issue for f in review.findings] if review is not None else []
        if review is not None and not review.passed and qa_budget > 0 and findings:
            director = Director(
                provider, repair_attempts=self.settings.director_repair_attempts
            )
            plan, revision_response = director.plan_revision(spec, findings)
            self.jobs.update(
                job.id,
                spec=plan.spec.model_dump(),
                scenes=[scene.scene_id for scene in plan.spec.scenes],
            )
            self.jobs.add_event(
                job.id, "qa_revision_planned", stage="qa",
                detail={
                    "findings": findings[:10],
                    "usage": revision_response.usage,
                },
            )
            self.stages.mark_completed(job.id, "qa", output_file=str(technical_path))
            logger.info(
                "Creative QA failed; rebuilding with targeted revision",
                extra={"extra": {"job_id": job.id, "findings": len(findings)}},
            )
            self._render_and_complete(job, plan.spec, qa_budget=qa_budget - 1)
            return

        needs_human_review = review is not None and not review.passed
        self.stages.mark_completed(job.id, "qa", output_file=str(technical_path))
        self.jobs.add_event(
            job.id, "qa_completed", stage="qa",
            detail={
                "technical": "pass",
                "creative": (
                    "pass" if review is not None and review.passed
                    else "fail" if review is not None else "skipped"
                ),
                "needs_human_review": needs_human_review,
                "sampled_frames": len(frames),
            },
        )

        self.jobs.transition(
            job.id, "completed", stage="packaging",
            output_file=result["output_file"],
            output_checksum=result["output_checksum"],
            renderer_version=result["renderer_version"],
            error=None,
        )
        refreshed = self.jobs.get(job.id)
        if refreshed is not None:
            self._schedule_callback(refreshed, "completed")
        logger.info("Job rendered", extra={"job_id": job.id, "event": "render_completed"})

    def _execute_script_job(self, job: Job) -> None:
        self.stages.upsert_started(job.id, "render")
        output_path = job_dir(job.id) / "video.mp4"
        render_script_video(job.id, output_path)
        self.stages.mark_completed(job.id, "render", output_file=str(output_path))
        self.jobs.transition(
            job.id, "completed", stage="packaging",
            output_file=str(output_path),
            error=None,
        )
        refreshed = self.jobs.get(job.id)
        if refreshed is not None:
            self._schedule_callback(refreshed, "completed")
        logger.info("Job rendered", extra={"job_id": job.id, "event": "render_completed"})

    def _finish_cancelled(self, job_id: str, detail: str) -> None:
        self.jobs.transition(job_id, "cancelled", stage="render", error=detail)
        job = self.jobs.get(job_id)
        if job is not None:
            self._schedule_callback(job, "cancelled", error=detail)
        self.jobs.update(job_id, claimed_by=None, heartbeat_at=None)
        logger.info("Job cancelled", extra={"job_id": job_id, "event": "job_cancelled"})

    def _schedule_callback(self, job: Job, status: str, error: str | None = None) -> None:
        """Persist a terminal-state callback for independent webhook delivery."""
        url = (job.request or {}).get("callback_url")
        if not url:
            return
        payload = {
            "job_id": job.id,
            "status": status,
            "title": job.title,
            "error": error,
            "output_checksum": job.output_checksum,
            "video_url": f"/v1/jobs/{job.id}/video" if status == "completed" else None,
            "result_url": f"/v1/jobs/{job.id}/result",
        }
        schedule_callback(
            self.webhooks,
            job.id,
            url,
            payload,
            max_attempts=self.settings.webhook_max_attempts,
            allow_private_networks=self.settings.webhook_allow_private_networks,
        )

    def _handle_failure(self, job: Job, exc: Exception) -> None:
        job_id = job.id
        stage = job.stage or "render"
        retry = should_retry(job.attempts, job.max_attempts, exc)
        if retry:
            self.stages.mark_failed(job_id, stage, str(exc), retrying=True)
            self.jobs.transition(
                job_id, "queued", stage="render", error=str(exc),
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
            self.jobs.transition(job_id, "failed", stage="render", error=str(exc))
            self.jobs.update(job_id, claimed_by=None, heartbeat_at=None)
            self._schedule_callback(job, "failed", error=str(exc))
            logger.error(
                "Job failed permanently",
                extra={
                    "job_id": job_id,
                    "event": "job_failed",
                    "extra": {"error": str(exc)[:200]},
                },
            )


def run_job_now(job_id: str) -> None:
    """Synchronously claim and execute one job (inline/dev mode)."""
    Worker().process_job(job_id)
