"""Read-side queries for the admin panel: conversations, requests and basic stats."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ingestion.normalize import normalize_ar
from models.db_schemas import ChatTurn, ServiceRequest


def _range(start: date | None, end: date | None) -> tuple[datetime | None, datetime | None]:
    lo = datetime.combine(start, time.min, tzinfo=UTC) if start else None
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC) if end else None
    return lo, hi


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def list_conversations(
    db: Session, tenant_id: str, start: date | None = None, end: date | None = None, limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    lo, hi = _range(start, end)
    q = (
        select(
            ChatTurn.session_id,
            func.min(ChatTurn.created_at),
            func.max(ChatTurn.created_at),
            func.count(),
            func.max(ChatTurn.language),
            func.sum(case((ChatTurn.answered.is_(False), 1), else_=0)),
        )
        .where(ChatTurn.tenant_id == tenant_id)
        .group_by(ChatTurn.session_id)
        .order_by(func.max(ChatTurn.created_at).desc())
        .limit(limit)
        .offset(offset)
    )
    if lo:
        q = q.where(ChatTurn.created_at >= lo)
    if hi:
        q = q.where(ChatTurn.created_at < hi)
    rows = db.execute(q).all()
    firsts = {}
    if rows:
        ids = [r[0] for r in rows]
        sub = (
            select(ChatTurn.session_id, ChatTurn.question, ChatTurn.created_at)
            .where(ChatTurn.tenant_id == tenant_id, ChatTurn.session_id.in_(ids))
            .order_by(ChatTurn.created_at)
        )
        for sid, question, _ in db.execute(sub):
            firsts.setdefault(sid, question)
    return [
        {
            "session_id": sid,
            "started_at": _iso(first),
            "last_at": _iso(last),
            "turns": turns,
            "language": lang,
            "unanswered": int(unanswered or 0),
            "first_question": firsts.get(sid, ""),
        }
        for sid, first, last, turns, lang, unanswered in rows
    ]


def conversation(db: Session, tenant_id: str, session_id: str) -> list[dict[str, Any]]:
    turns = db.scalars(
        select(ChatTurn)
        .where(ChatTurn.tenant_id == tenant_id, ChatTurn.session_id == session_id)
        .order_by(ChatTurn.created_at)
    )
    return [
        {
            "id": t.id,
            "at": _iso(t.created_at),
            "question": t.question,
            "answer": t.answer,
            "language": t.language,
            "answered": t.answered,
            "latency_ms": t.latency_ms,
            "first_token_ms": t.first_token_ms,
            "tokens": (t.input_tokens or 0) + (t.output_tokens or 0),
            "chunks": t.retrieved_chunk_ids,
            "handoff_department": t.handoff_department,
        }
        for t in turns
    ]


def request_to_dict(r: ServiceRequest) -> dict[str, Any]:
    return {
        "reference": r.reference,
        "department": r.department,
        "status": r.status,
        "language": r.language,
        "fields": r.fields,
        "summary": r.summary,
        "session_id": r.session_id,
        "notified_email": r.notified_email,
        "notified_webhook": r.notified_webhook,
        "notify_error": r.notify_error,
        "created_at": _iso(r.created_at),
        "updated_at": _iso(r.updated_at),
    }


def list_requests(
    db: Session,
    tenant_id: str,
    *,
    status: str | None = None,
    department: str | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    lo, hi = _range(start, end)
    q = select(ServiceRequest).where(ServiceRequest.tenant_id == tenant_id)
    if status:
        q = q.where(ServiceRequest.status == status)
    if department:
        q = q.where(ServiceRequest.department == department)
    if lo:
        q = q.where(ServiceRequest.created_at >= lo)
    if hi:
        q = q.where(ServiceRequest.created_at < hi)
    return [request_to_dict(r) for r in db.scalars(q.order_by(ServiceRequest.created_at.desc()).limit(limit))]


def _question_key(text: str) -> str:
    text = normalize_ar(text.lower())
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def stats(db: Session, tenant_id: str, days: int = 30) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    turns = db.execute(
        select(
            ChatTurn.created_at,
            ChatTurn.session_id,
            ChatTurn.question,
            ChatTurn.answered,
            ChatTurn.latency_ms,
            ChatTurn.first_token_ms,
            ChatTurn.input_tokens,
            ChatTurn.output_tokens,
            ChatTurn.language,
        ).where(ChatTurn.tenant_id == tenant_id, ChatTurn.created_at >= since)
    ).all()

    per_day: dict[str, dict[str, Any]] = {}
    for i in range(days):
        d = (since + timedelta(days=i + 1)).date().isoformat()
        per_day[d] = {"date": d, "messages": 0, "sessions": set()}
    questions: Counter[str] = Counter()
    examples: dict[str, str] = {}
    unanswered: list[dict[str, Any]] = []
    langs: Counter[str] = Counter()
    first_tokens, latencies = [], []
    tokens_in = tokens_out = 0
    for created, sid, question, answered, latency, first, tin, tout, lang in turns:
        day = per_day.setdefault(
            created.date().isoformat(), {"date": created.date().isoformat(), "messages": 0, "sessions": set()}
        )
        day["messages"] += 1
        day["sessions"].add(sid)
        key = _question_key(question)
        if key and len(key) > 2:
            questions[key] += 1
            examples.setdefault(key, question)
        if not answered:
            unanswered.append({"question": question, "at": _iso(created)})
        langs[lang or "?"] += 1
        if first is not None:
            first_tokens.append(first)
        if latency is not None:
            latencies.append(latency)
        tokens_in += tin or 0
        tokens_out += tout or 0

    handoffs = dict(
        db.execute(
            select(ServiceRequest.department, func.count())
            .where(ServiceRequest.tenant_id == tenant_id, ServiceRequest.created_at >= since)
            .group_by(ServiceRequest.department)
        ).all()
    )
    open_requests = db.scalar(
        select(func.count()).where(
            ServiceRequest.tenant_id == tenant_id, ServiceRequest.status.in_(["new", "in_progress"])
        )
    )

    def median(xs: list[float]) -> float | None:
        if not xs:
            return None
        xs = sorted(xs)
        return round(xs[len(xs) // 2], 1)

    sessions = {t[1] for t in turns}
    return {
        "days": days,
        "totals": {
            "messages": len(turns),
            "conversations": len(sessions),
            "unanswered": len(unanswered),
            "answer_rate": round(1 - len(unanswered) / len(turns), 3) if turns else None,
            "requests": sum(handoffs.values()),
            "open_requests": open_requests or 0,
            "median_first_token_ms": median(first_tokens),
            "median_latency_ms": median(latencies),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
        },
        "per_day": [
            {"date": d["date"], "messages": d["messages"], "conversations": len(d["sessions"])}
            for d in sorted(per_day.values(), key=lambda x: x["date"])
        ][-days:],
        "top_questions": [{"question": examples[k], "count": c} for k, c in questions.most_common(10)],
        "unanswered_questions": sorted(unanswered, key=lambda x: x["at"] or "", reverse=True)[:20],
        "handoffs_per_department": handoffs,
        "languages": dict(langs),
    }
