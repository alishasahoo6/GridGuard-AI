"""Local append-only human reviews. No training pipeline consumes this database."""
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, model_validator
from config.settings import get_settings
from src.api.routers import research_evidence

router = APIRouter(prefix="/reviews", tags=["Human verification"])
Cohort = Literal["sgcc", "ceew"]
Mode = Literal["demonstration", "inspection"]
CONFIRMED = {"benign explanation verified", "confirmed electrical issue", "confirmed theft"}


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0)
    reviewer: str = Field(min_length=1, max_length=120)
    notes: str = Field(min_length=1, max_length=4000)
    outcome: Literal["pending", "inspection required", "benign explanation verified",
                     "confirmed electrical issue", "confirmed theft", "inconclusive"]
    inspection_date: date | None = None
    evidence: str = Field(default="", max_length=2000)
    independently_verified: bool = False

    @model_validator(mode="after")
    def check_evidence(self):
        if self.inspection_date and self.inspection_date > date.today():
            raise ValueError("Inspection date cannot be in the future")
        if (self.independently_verified or self.outcome in CONFIRMED) and not (self.inspection_date and self.evidence):
            raise ValueError("An inspection date and supporting inspection evidence are required")
        return self


def db_path():
    return get_settings().database_dir / "investigation_reviews.db"


def storage(cohort, subject, mode, review=None):
    try:
        with closing(sqlite3.connect(db_path(), timeout=5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS review_history (
                cohort TEXT, subject TEXT, mode TEXT, revision INTEGER, reviewed_at TEXT, payload TEXT,
                PRIMARY KEY(cohort, subject, mode, revision))""")
            key = (cohort, subject, mode)
            if review:
                db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""SELECT revision,reviewed_at,payload FROM review_history
                WHERE cohort=? AND subject=? AND mode=? ORDER BY revision""", key).fetchall()
            history = [dict(json.loads(payload),revision=n,reviewed_at=t) for n,t,payload in rows]
            if review:
                if review.revision != len(history):
                    raise HTTPException(409, "History changed. Reload before saving.")
                now = datetime.now(timezone.utc).isoformat()
                n = len(history)+1
                payload = review.model_dump(mode="json", exclude={"revision"})
                db.execute("INSERT INTO review_history VALUES(?,?,?,?,?,?)", (*key,n,now,json.dumps(payload)))
                history.append(dict(payload,revision=n,reviewed_at=now))
            return history
    except sqlite3.Error as exc:
        raise HTTPException(503, "Local review storage unavailable") from exc


Subject = Path(min_length=1, max_length=240, pattern=r"^[A-Za-z0-9_.:-]+$")


@router.get("/{cohort}/{subject}/{mode}")
def previous(cohort: Cohort, mode: Mode, subject: str = Subject):
    return storage(cohort, subject, mode)


@router.post("/{cohort}/{subject}/{mode}", status_code=201)
def append(cohort: Cohort, mode: Mode, review: Review, subject: str = Subject):
    if cohort == "ceew":
        known = any(subject == ":".join([r["track"],r["meter"],r["date"]]) for r in research_evidence.ceew())
    else:
        from src.api.routers.consumers import get_consumer_profile
        dataset, separator, consumer = subject.partition(":")
        known = bool(separator and dataset in {"data.csv", "Electricity_Theft_Data.csv"}
                     and get_consumer_profile(consumer).source_dataset == dataset)
    if not known:
        raise HTTPException(404, "Unknown evidence case")
    if mode == "inspection" and review.outcome in CONFIRMED and not review.independently_verified:
        raise HTTPException(422, "Attest to independent inspection verification for this outcome")
    if mode == "demonstration" and review.independently_verified:
        raise HTTPException(422, "A demonstration cannot attest to an independent inspection")
    return storage(cohort, subject, mode, review)
