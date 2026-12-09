from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from engine.database.models import Job, JobEvent, utcnow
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
        update: dict = {"status": status}
        if stage is not None:
            update["stage"] = stage
        if status == "rendering" and values.get("started_at") is None:
            update.setdefault("started_at", datetime.now(timezone.utc))
        if status in ("completed", "failed", "cancelled"):
            update.setdefault("completed_at", datetime.now(timezone.utc))
        update.update(values)
        updated = self.update(job_id, **update)
        if updated is not None:
            self.add_event(job_id, "job_updated", stage=stage or updated.stage, status=status)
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
