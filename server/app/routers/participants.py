from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Membership, MembershipStatus, Operator, Participant
from app.schemas.participant import ParticipantCreate, ParticipantListItem, ParticipantRead, ParticipantUpdate
from app.services.audit import log_action, snapshot
from app.services.auth import require_operator_access

router = APIRouter(prefix="/participants", tags=["participants"])


@router.get("", response_model=list[ParticipantListItem])
def list_participants(search: str | None = Query(default=None), db: Session = Depends(get_db)):
    query = db.query(Participant).filter(Participant.is_hidden.is_(False))
    term = search.strip().casefold() if search else ""
    if term:
        # SQLite lower() is ASCII-only, so keep Unicode casefolding in Python.
        candidates = query.order_by(Participant.full_name).all()
        participants = [
            participant
            for participant in candidates
            if term in participant.full_name.casefold() or term in (participant.phone or "").casefold()
        ]
    else:
        participants = query.order_by(Participant.full_name).all()

    participant_ids = [participant.id for participant in participants]
    memberships = (
        db.query(Membership)
        .filter(
            Membership.participant_id.in_(participant_ids),
            Membership.status == MembershipStatus.ACTIVE,
            Membership.remaining_lessons > 0,
            Membership.end_date >= date.today(),
        )
        .order_by(Membership.start_date.desc(), Membership.id.desc())
        .all()
        if participant_ids
        else []
    )
    active_by_participant = {}
    for membership in memberships:
        active_by_participant.setdefault(membership.participant_id, membership)

    result = []
    for participant in participants:
        active_membership = active_by_participant.get(participant.id)
        result.append(
            {
                "id": participant.id,
                "full_name": participant.full_name,
                "phone": participant.phone,
                "comment": participant.comment,
                "is_active": participant.is_active,
                "created_at": participant.created_at,
                "updated_at": participant.updated_at,
                "active_membership_id": active_membership.id if active_membership else None,
                "active_membership_status": active_membership.status.value if active_membership else None,
                "remaining_lessons": active_membership.remaining_lessons if active_membership else None,
                "end_date": active_membership.end_date.isoformat() if active_membership else None,
            }
        )
    return result


@router.get("/{participant_id}", response_model=ParticipantRead)
def get_participant(participant_id: int, db: Session = Depends(get_db)):
    participant = db.get(Participant, participant_id)
    if not participant:
        raise HTTPException(status_code=404, detail="Участник не найден")
    return participant


@router.post("", response_model=ParticipantRead)
def create_participant(payload: ParticipantCreate, db: Session = Depends(get_db), operator: Operator = Depends(require_operator_access)):
    participant = Participant(**payload.model_dump())
    db.add(participant)
    db.commit()
    db.refresh(participant)
    log_action(db, operator, "participant_created", "participant", participant.id, participant.full_name, after=snapshot(participant, ["full_name", "phone", "comment", "is_active"]))
    return participant


@router.patch("/{participant_id}", response_model=ParticipantRead)
def update_participant(participant_id: int, payload: ParticipantUpdate, db: Session = Depends(get_db), operator: Operator = Depends(require_operator_access)):
    participant = db.get(Participant, participant_id)
    if not participant:
        raise HTTPException(status_code=404, detail="Участник не найден")
    before = snapshot(participant, ["full_name", "phone", "comment", "is_active"])
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(participant, key, value)
    db.add(participant)
    db.commit()
    db.refresh(participant)
    log_action(db, operator, "participant_updated", "participant", participant.id, participant.full_name, before=before, after=snapshot(participant, ["full_name", "phone", "comment", "is_active"]))
    return participant


@router.delete("/{participant_id}", response_model=ParticipantRead)
def hide_participant(participant_id: int, db: Session = Depends(get_db), operator: Operator = Depends(require_operator_access)):
    participant = db.get(Participant, participant_id)
    if not participant or participant.is_hidden:
        raise HTTPException(status_code=404, detail="Участник не найден")
    before = snapshot(participant, ["full_name", "phone", "comment", "is_active", "is_hidden"])
    participant.is_hidden = True
    db.add(participant)
    db.commit()
    db.refresh(participant)
    log_action(
        db,
        operator,
        "participant_hidden",
        "participant",
        participant.id,
        participant.full_name,
        before=before,
        after=snapshot(participant, ["full_name", "phone", "comment", "is_active", "is_hidden"]),
    )
    return participant
