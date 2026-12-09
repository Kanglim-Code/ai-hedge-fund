from __future__ import annotations

import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.backend.database.connection import get_db
from app.backend.database.models import (
    AssetPosition,
    PortfolioPublication,
    PortfolioUpdateJob,
)
from app.backend.models.portfolio import PortfolioPositionInput

router = APIRouter(prefix="/portfolio", tags=["portfolio-updates"])
agent_router = APIRouter(prefix="/agent/update", tags=["portfolio-agent"])
ACTIVE = ("pending", "running")
MAX_PAYLOAD_BYTES = 2_000_000


class AdvisorySummaryPayload(BaseModel):
    overall_view: str = Field(min_length=1, max_length=10000)
    priority_actions: list[str] = Field(default_factory=list, max_length=100)
    risk_notes: list[str] = Field(default_factory=list, max_length=100)
    position_views: dict[str, str] = Field(default_factory=dict)
    disclaimer: str = Field(default="", max_length=5000)


class DailyBriefPayload(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    currency: str = Field(min_length=3, max_length=3)
    decision: str = Field(min_length=1, max_length=100)
    risk_level: str = Field(min_length=1, max_length=30)
    evidence_quality: str = Field(min_length=1, max_length=30)
    positive_signals: list[str] = Field(default_factory=list, max_length=50)
    negative_signals: list[str] = Field(default_factory=list, max_length=50)
    technical: dict[str, Any] = Field(default_factory=dict)
    fundamentals: dict[str, Any] = Field(default_factory=dict)
    news: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    filings: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class AdvisoryPayload(BaseModel):
    as_of: datetime | None = None
    evidence: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    daily_brief: list[DailyBriefPayload] = Field(default_factory=list, max_length=500)
    summary: AdvisorySummaryPayload


class PublicationPayload(BaseModel):
    positions: list[PortfolioPositionInput] = Field(max_length=500)
    advisory: AdvisoryPayload


class FailurePayload(BaseModel):
    error: str = Field(min_length=1, max_length=1000)


def _job_payload(job: PortfolioUpdateJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "status": job.status,
        "requested_at": job.requested_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "error": job.error,
    }


def require_agent_key(x_update_agent_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("FINANCE_AGENT_KEY", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Update agent is not configured")
    if not x_update_agent_key or not hmac.compare_digest(expected, x_update_agent_key):
        raise HTTPException(status_code=401, detail="Invalid update agent key")


@router.post("/update-requests", status_code=status.HTTP_202_ACCEPTED)
def request_update(db: Session = Depends(get_db)) -> dict[str, Any]:
    return _ensure_active_job(db)


def _ensure_active_job(db: Session) -> dict[str, Any]:
    # SQLite has no row-level SELECT FOR UPDATE. An immediate transaction
    # serializes the check-and-insert so concurrent clicks cannot create two jobs.
    db.execute(text("BEGIN IMMEDIATE"))
    active = (
        db.query(PortfolioUpdateJob)
        .filter(PortfolioUpdateJob.status.in_(ACTIVE))
        .order_by(PortfolioUpdateJob.id)
        .first()
    )
    if active is None:
        active = PortfolioUpdateJob(status="pending")
        db.add(active)
        db.commit()
        db.refresh(active)
    return _job_payload(active)


@agent_router.post("/schedule", dependencies=[Depends(require_agent_key)], status_code=status.HTTP_202_ACCEPTED)
def schedule_update(db: Session = Depends(get_db)) -> dict[str, Any]:
    return _ensure_active_job(db)


@router.get("/update-status")
def update_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(PortfolioUpdateJob).order_by(PortfolioUpdateJob.id.desc()).first()
    publication = db.get(PortfolioPublication, 1)
    return {
        "latest_job": _job_payload(job) if job else None,
        "published_at": publication.published_at if publication else None,
    }


@router.get("/advisory")
def latest_advisory(db: Session = Depends(get_db)) -> dict[str, Any]:
    publication = db.get(PortfolioPublication, 1)
    if publication is None:
        raise HTTPException(status_code=404, detail="No advisory has been published")
    return publication.advisory


@agent_router.post("/claim", dependencies=[Depends(require_agent_key)], response_model=None)
def claim_update(db: Session = Depends(get_db)):
    stale_after_minutes = max(int(os.getenv("FINANCE_JOB_STALE_MINUTES", "60")), 10)
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=stale_after_minutes)
    db.query(PortfolioUpdateJob).filter(
        PortfolioUpdateJob.status == "running",
        PortfolioUpdateJob.started_at < cutoff,
    ).update(
        {"status": "pending", "started_at": None, "error": "Recovered after local agent interruption"},
        synchronize_session=False,
    )
    db.commit()
    while True:
        job = (
            db.query(PortfolioUpdateJob)
            .filter(PortfolioUpdateJob.status == "pending")
            .order_by(PortfolioUpdateJob.id)
            .first()
        )
        if job is None:
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        started = datetime.now(timezone.utc)
        changed = (
            db.query(PortfolioUpdateJob)
            .filter(PortfolioUpdateJob.id == job.id, PortfolioUpdateJob.status == "pending")
            .update({PortfolioUpdateJob.status: "running", PortfolioUpdateJob.started_at: started})
        )
        db.commit()
        if changed:
            return {"id": job.id, "status": "running"}


@agent_router.post("/{job_id}/complete", dependencies=[Depends(require_agent_key)])
def complete_update(job_id: int, payload: PublicationPayload, db: Session = Depends(get_db)) -> dict[str, Any]:
    if len(json.dumps(payload.model_dump(mode="json"), ensure_ascii=False).encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Snapshot payload is too large")
    job = db.get(PortfolioUpdateJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Update job not found")
    if job.status != "running":
        raise HTTPException(status_code=409, detail="Update job is not running")

    now = datetime.now(timezone.utc)
    try:
        db.query(AssetPosition).delete()
        for position in payload.positions:
            values = position.model_dump(mode="python")
            values["synced_at"] = position.synced_at or now
            db.add(AssetPosition(**values))
        publication = db.get(PortfolioPublication, 1)
        advisory = payload.advisory.model_dump(mode="json")
        if publication is None:
            publication = PortfolioPublication(id=1, advisory=advisory, published_at=now)
            db.add(publication)
        else:
            publication.advisory = advisory
            publication.published_at = now
        job.status = "completed"
        job.completed_at = now
        job.error = None
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(job)
    return _job_payload(job)


@agent_router.post("/{job_id}/fail", dependencies=[Depends(require_agent_key)])
def fail_update(job_id: int, payload: FailurePayload, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(PortfolioUpdateJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Update job not found")
    if job.status != "running":
        raise HTTPException(status_code=409, detail="Update job is not running")
    job.status = "failed"
    job.completed_at = datetime.now(timezone.utc)
    job.error = payload.error
    db.commit()
    db.refresh(job)
    return _job_payload(job)
