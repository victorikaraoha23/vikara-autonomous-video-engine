from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, func, select, update

from engine.config import get_settings
from engine.database.models import (
    Asset,
    Job,
    JobEvent,
    JobScene,
    JobStage,
    WebhookDelivery,
    utcnow,
)
from engine.database.session import session_scope


class JobRepository:
    def create(self, job: Job) -> Job:
        with session_scope() as session:
            session.add(job)
            session.flush()
            session.add(
                JobEvent(job_id=job.id, event="job_created", status=job.status)
            )
            session.refresh(job)
            return job

    def get(self, job_id: str) -> Job | None:
        with session_scope() as session:
            return session.get(Job, job_id)

    def get_by_idempotency_key(self, key: str) -> Job | None:
        with session_scope() as session:
            return session.scalars(
                select(Job).where(Job.idempotency_key == key)
            ).first()

    def list(self, limit: int = 50, offset: int = 0) -> list[Job]:
        with session_scope() as session:
            return list(
                session.scalars(
                    select(Job)
                    .order_by(Job.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )

    def update(self, job_id: str, **values) -> Job | None:
        values["updated_at"] = utcnow()
        with session_scope() as session:
            job = session.get(Job, job_id)
            if job is None:
                return None
            for key, value in values.items():
                setattr(job, key, value)
            session.add(job)
            session.flush()
            session.refresh(job)
            return job

    def transition(self, job_id: str, status: str, stage: str | None = None, **values) -> Job | None:
        now = utcnow()
        updates = {"status": status, "updated_at": now, **values}
        if stage is not None:
            updates["stage"] = stage
        if status == "rendering":
            updates.setdefault("started_at", now)
        if status == "queued":
            updates.setdefault("completed_at", None)
        if status in TERMINAL_STATUSES_DB:
            updates.setdefault("completed_at", now)
        allowed_previous = {
            "rendering": {"queued"},
            "queued": {"rendering", "failed"},
            "completed": {"rendering"},
            "failed": {"rendering"},
            "cancelled": {"rendering"},
        }
        previous_states = allowed_previous.get(status)
        if previous_states is None:
            raise ValueError(f"Unsupported job status transition target: {status}")
        statement = update(Job).where(Job.id == job_id, Job.status.in_(previous_states))
        if status in {"completed", "failed"}:
            statement = statement.where(Job.cancel_requested.is_(False))
        with session_scope() as session:
            updated = session.scalars(statement.values(**updates).returning(Job)).first()
            if updated is None:
                return None
            session.add(JobEvent(job_id=job_id, event="job_updated", stage=stage or updated.stage, status=status))
            session.flush()
            return updated

    def add_event(self, job_id: str, event: str, stage: str | None = None, status: str | None = None, detail: dict | None = None) -> None:
        with session_scope() as session:
            session.add(
                JobEvent(job_id=job_id, event=event, stage=stage, status=status, detail=detail)
            )

    def get_events(self, job_id: str, limit: int = 200) -> list[JobEvent]:
        with session_scope() as session:
            return list(
                session.scalars(
                    select(JobEvent)
                    .where(JobEvent.job_id == job_id)
                    .order_by(JobEvent.id.asc())
                    .limit(limit)
                )
            )

    def request_cancel(self, job_id: str) -> bool:
        with session_scope() as session:
            result = session.execute(
                update(Job)
                .where(
                    Job.id == job_id,
                    Job.status.not_in(TERMINAL_STATUSES_DB),
                    Job.cancel_requested.is_(False),
                )
                .values(cancel_requested=True, updated_at=utcnow())
                .returning(Job.status)
            ).first()
            if result is None:
                return False
            session.add(JobEvent(job_id=job_id, event="cancel_requested", status=result.status))
            return True

    def heartbeat(self, job_id: str, worker_id: str) -> None:
        with session_scope() as session:
            session.execute(
                update(Job)
                .where(Job.id == job_id, Job.claimed_by == worker_id)
                .values(heartbeat_at=utcnow())
            )

    def claim_next_queued(self, worker_id: str) -> Job | None:
        """Claim one queued job with a compare-and-set update."""
        now = utcnow()
        with session_scope() as session:
            candidate_id = session.scalar(
                select(Job.id)
                .where(
                    Job.status == "queued",
                    Job.claimed_by.is_(None),
                    (Job.next_attempt_at.is_(None)) | (Job.next_attempt_at <= now),
                )
                .order_by(Job.created_at.asc())
                .limit(1)
            )
            if candidate_id is None:
                return None
            claimed = session.scalars(
                update(Job)
                .where(Job.id == candidate_id, Job.status == "queued", Job.claimed_by.is_(None))
                .values(
                    status="rendering",
                    claimed_by=worker_id,
                    heartbeat_at=now,
                    started_at=func.coalesce(Job.started_at, now),
                    attempts=Job.attempts + 1,
                    updated_at=now,
                )
                .returning(Job)
            ).first()
            if claimed is None:
                return None
            session.add(JobEvent(job_id=claimed.id, event="job_claimed", status="rendering", detail={"worker": worker_id}))
            session.flush()
            return claimed

    def requeue_stale_jobs(self, heartbeat_ttl_seconds: int | None = None) -> list[str]:
        """Atomically recover jobs whose worker heartbeat expired."""
        ttl = heartbeat_ttl_seconds or get_settings().worker_heartbeat_ttl_seconds
        now = utcnow()
        cutoff = now - timedelta(seconds=ttl)
        with session_scope() as session:
            stale_ids = list(
                session.scalars(
                    select(Job.id).where(
                        Job.status == "rendering",
                        Job.heartbeat_at.is_not(None),
                        Job.heartbeat_at < cutoff,
                    )
                )
            )
            recovered: list[str] = []
            for job_id in stale_ids:
                result = session.execute(
                    update(Job)
                    .where(
                        Job.id == job_id,
                        Job.status == "rendering",
                        Job.heartbeat_at.is_not(None),
                        Job.heartbeat_at < cutoff,
                    )
                    .values(
                        status=case(
                            (Job.cancel_requested.is_(True), "cancelled"),
                            (Job.attempts >= Job.max_attempts, "failed"),
                            else_="queued",
                        ),
                        error=case(
                            (Job.cancel_requested.is_(True), "Cancellation requested"),
                            (Job.attempts >= Job.max_attempts, "Worker heartbeat expired after maximum attempts"),
                            else_=Job.error,
                        ),
                        completed_at=case(
                            (Job.cancel_requested.is_(True), now),
                            (Job.attempts >= Job.max_attempts, now),
                            else_=None,
                        ),
                        claimed_by=None,
                        heartbeat_at=None,
                        next_attempt_at=case(
                            (Job.cancel_requested.is_(True), None),
                            (Job.attempts >= Job.max_attempts, None),
                            else_=now,
                        ),
                        updated_at=now,
                    )
                    .returning(Job.id, Job.status, Job.attempts)
                ).first()
                if result is None:
                    continue
                recovered.append(result.id)
                session.add(
                    JobEvent(
                        job_id=result.id,
                        event="stale_job_recovered",
                        status=result.status,
                        detail={"attempts": result.attempts},
                    )
                )
            return recovered



TERMINAL_STATUSES_DB = frozenset({"completed", "failed", "cancelled"})


class JobStageRepository:
    def upsert_started(self, job_id: str, stage: str, input_hash: str | None = None) -> JobStage:
        with session_scope() as session:
            existing = session.scalars(
                select(JobStage).where(
                    JobStage.job_id == job_id, JobStage.stage == stage
                )
            ).first()
            if existing is None:
                record = JobStage(
                    job_id=job_id, stage=stage, status="running",
                    attempts=1, input_hash=input_hash, started_at=utcnow(),
                )
            else:
                record = existing
                record.status = "running"
                record.attempts += 1
                record.input_hash = input_hash
                record.error = None
                record.started_at = utcnow()
                record.completed_at = None
            session.add(record)
            session.flush()
            session.refresh(record)
            return record

    def mark_completed(self, job_id: str, stage: str, output_file: str | None = None) -> None:
        with session_scope() as session:
            record = session.scalars(
                select(JobStage).where(JobStage.job_id == job_id, JobStage.stage == stage)
            ).first()
            if record is not None:
                record.status = "completed"
                record.output_file = output_file
                record.completed_at = utcnow()
                session.add(record)

    def mark_failed(self, job_id: str, stage: str, error: str, retrying: bool) -> None:
        with session_scope() as session:
            record = session.scalars(
                select(JobStage).where(JobStage.job_id == job_id, JobStage.stage == stage)
            ).first()
            if record is not None:
                record.status = "retrying" if retrying else "failed"
                record.error = error
                record.updated_at = utcnow()
                session.add(record)

    def get_stages(self, job_id: str) -> list[JobStage]:
        with session_scope() as session:
            return list(
                session.scalars(
                    select(JobStage)
                    .where(JobStage.job_id == job_id)
                    .order_by(JobStage.id.asc())
                )
            )


class JobSceneRepository:
    def record_completed(self, job_id: str, scene_id: str, input_hash: str, renderer: str, output_file: str) -> None:
        with session_scope() as session:
            existing = session.scalars(
                select(JobScene).where(
                    JobScene.job_id == job_id, JobScene.scene_id == scene_id
                )
            ).first()
            if existing is None:
                session.add(
                    JobScene(
                        job_id=job_id, scene_id=scene_id, status="completed",
                        attempts=1, input_hash=input_hash, renderer=renderer,
                        output_file=output_file,
                    )
                )
            else:
                existing.status = "completed"
                existing.attempts += 1
                existing.input_hash = input_hash
                existing.renderer = renderer
                existing.output_file = output_file
                existing.error = None
                session.add(existing)

    def record_failure(self, job_id: str, scene_id: str, error: str) -> None:
        with session_scope() as session:
            existing = session.scalars(
                select(JobScene).where(
                    JobScene.job_id == job_id, JobScene.scene_id == scene_id
                )
            ).first()
            if existing is None:
                session.add(
                    JobScene(job_id=job_id, scene_id=scene_id, status="failed", error=error)
                )
            else:
                existing.status = "failed"
                existing.error = error
                session.add(existing)

    def get_completed(self, job_id: str, scene_id: str, input_hash: str) -> JobScene | None:
        with session_scope() as session:
            record = session.scalars(
                select(JobScene).where(
                    JobScene.job_id == job_id,
                    JobScene.scene_id == scene_id,
                    JobScene.status == "completed",
                    JobScene.input_hash == input_hash,
                )
            ).first()
            return record


class AssetRepository:
    def create(self, asset: Asset) -> Asset:
        with session_scope() as session:
            session.add(asset)
            session.flush()
            session.refresh(asset)
            return asset

    def get(self, asset_id: str) -> Asset | None:
        with session_scope() as session:
            return session.scalars(
                select(Asset).where(Asset.asset_id == asset_id)
            ).first()

    def get_by_input_hash(self, input_hash: str) -> Asset | None:
        """Newest validated asset for an input hash, else the newest record."""
        with session_scope() as session:
            validated = session.scalars(
                select(Asset)
                .where(Asset.input_hash == input_hash, Asset.status == "validated")
                .order_by(Asset.id.desc())
                .limit(1)
            ).first()
            if validated is not None:
                return validated
            return session.scalars(
                select(Asset)
                .where(Asset.input_hash == input_hash)
                .order_by(Asset.id.desc())
                .limit(1)
            ).first()

    def update(self, asset_id: str, **values) -> Asset | None:
        values["updated_at"] = utcnow()
        with session_scope() as session:
            asset = session.scalars(
                select(Asset).where(Asset.asset_id == asset_id)
            ).first()
            if asset is None:
                return None
            for key, value in values.items():
                setattr(asset, key, value)
            session.add(asset)
            session.flush()
            session.refresh(asset)
            return asset

    def list(self, limit: int = 100, offset: int = 0) -> list[Asset]:
        with session_scope() as session:
            return list(
                session.scalars(
                    select(Asset)
                    .order_by(Asset.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )


class WebhookDeliveryRepository:
    def create(self, job_id: str, url: str, payload: dict, max_attempts: int) -> WebhookDelivery:
        delivery = WebhookDelivery(
            id=f"whd_{uuid.uuid4().hex[:16]}",
            job_id=job_id,
            url=url,
            payload=payload,
            status="pending",
            max_attempts=max_attempts,
            next_attempt_at=utcnow(),
        )
        with session_scope() as session:
            session.add(delivery)
            session.flush()
            session.refresh(delivery)
            return delivery

    def get(self, delivery_id: str) -> WebhookDelivery | None:
        with session_scope() as session:
            return session.get(WebhookDelivery, delivery_id)

    def get_due(self, limit: int = 20) -> list[WebhookDelivery]:
        now = utcnow()
        with session_scope() as session:
            return list(
                session.scalars(
                    select(WebhookDelivery)
                    .where(WebhookDelivery.status == "pending")
                    .where(WebhookDelivery.next_attempt_at <= now)
                    .order_by(WebhookDelivery.next_attempt_at)
                    .limit(limit)
                )
            )

    def claim(self, delivery_id: str) -> bool:
        """Atomically claim one pending callback delivery."""
        with session_scope() as session:
            result = session.execute(
                update(WebhookDelivery)
                .where(
                    WebhookDelivery.id == delivery_id,
                    WebhookDelivery.status == "pending",
                )
                .values(status="sending", updated_at=utcnow())
                .returning(WebhookDelivery.id)
            ).first()
            return result is not None

    def recover_stale_sending(self, stale_after_seconds: int = 30) -> int:
        cutoff = utcnow() - timedelta(seconds=stale_after_seconds)
        now = utcnow()
        exhausted = WebhookDelivery.attempts + 1 >= WebhookDelivery.max_attempts
        with session_scope() as session:
            result = session.execute(
                update(WebhookDelivery)
                .where(
                    WebhookDelivery.status == "sending",
                    WebhookDelivery.updated_at < cutoff,
                )
                .values(
                    status=case((exhausted, "failed"), else_="pending"),
                    attempts=WebhookDelivery.attempts + 1,
                    last_error="Dispatcher lease expired before delivery was finalized",
                    next_attempt_at=case((exhausted, None), else_=now),
                    updated_at=now,
                )
            )
            return result.rowcount or 0

    def mark_delivered(self, delivery_id: str, status_code: int | None) -> None:
        now = utcnow()
        with session_scope() as session:
            session.execute(
                update(WebhookDelivery)
                .where(
                    WebhookDelivery.id == delivery_id,
                    WebhookDelivery.status == "sending",
                )
                .values(
                    status="delivered",
                    last_status_code=status_code,
                    last_error=None,
                    delivered_at=now,
                    updated_at=now,
                )
            )

    def mark_failed(
        self,
        delivery_id: str,
        attempts: int,
        error: str | None,
        status_code: int | None,
        *,
        retry_at: float | None = None,
        exhausted: bool = False,
    ) -> None:
        values = {
            "attempts": attempts,
            "last_error": error,
            "last_status_code": status_code,
            "status": "failed" if exhausted else "pending",
            "updated_at": utcnow(),
        }
        if not exhausted:
            values["next_attempt_at"] = datetime.fromtimestamp(retry_at, tz=UTC)
        with session_scope() as session:
            session.execute(
                update(WebhookDelivery)
                .where(
                    WebhookDelivery.id == delivery_id,
                    WebhookDelivery.status == "sending",
                )
                .values(**values)
            )

    def list_for_job(self, job_id: str) -> list[WebhookDelivery]:
        with session_scope() as session:
            return list(
                session.scalars(
                    select(WebhookDelivery)
                    .where(WebhookDelivery.job_id == job_id)
                    .order_by(WebhookDelivery.created_at)
                )
            )
