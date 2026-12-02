from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Membership, ScheduleEvent, Visit
from app.services.finance import get_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/today")
def today_summary(db: Session = Depends(get_db)):
    moscow = timezone(timedelta(hours=3))
    day = datetime.now(moscow).date()
    summary = get_summary(db, date_from=day, date_to=day)
    # Daily activity is not ledger turnover: reversals of older lessons belong
    # in the ledger, not in today's earned income or teacher accruals.
    visits = db.query(Visit).filter(Visit.visit_date == day, Visit.is_cancelled.is_(False)).all()
    lesson_income = sum((Decimal(v.lesson_price or 0) for v in visits), Decimal("0"))
    teacher_expense = sum((Decimal(v.teacher_earning or 0) for v in visits), Decimal("0"))
    start = datetime.combine(day, time.min)
    events = db.query(ScheduleEvent).options(joinedload(ScheduleEvent.teacher)).filter(
        ScheduleEvent.starts_at >= start,
        ScheduleEvent.starts_at < start + timedelta(days=1),
    ).order_by(ScheduleEvent.starts_at, ScheduleEvent.id).all()
    return {
        "date": day.isoformat(),
        "income": lesson_income + Decimal(summary["practice_income"]) + Decimal(summary["water_income"]),
        "expenses": Decimal(summary["extra_expenses_total"]) + teacher_expense,
        "schedule": [{"id": e.id, "starts_at": e.starts_at, "ends_at": e.ends_at, "teacher": e.teacher.full_name if e.teacher else "—", "status": e.status} for e in events],
    }


@router.get("")
def dashboard(db: Session = Depends(get_db)):
    from app.services.memberships import serialize_membership

    memberships = (
        db.query(Membership)
        .options(joinedload(Membership.participant), joinedload(Membership.membership_type))
        .order_by(Membership.end_date)
        .all()
    )
    recent_visits = (
        db.query(Visit)
        .options(
            joinedload(Visit.participant),
            joinedload(Visit.teacher),
            joinedload(Visit.membership).joinedload(Membership.membership_type),
        )
        .order_by(Visit.visit_date.desc(), Visit.id.desc())
        .limit(8)
        .all()
    )
    return {
        "summary": get_summary(db),
        "memberships": [serialize_membership(db, membership) for membership in memberships],
        "visits": recent_visits,
    }
