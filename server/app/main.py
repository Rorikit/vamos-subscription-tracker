import os

from fastapi import FastAPI
from fastapi import Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.database import Base, SessionLocal, engine
from app.models import ExtraExpense, FinancialEntry, Membership, MembershipChange, MembershipRevision, MembershipType, Participant, Payment, PracticeRental, PracticeTariff, ScheduleEvent, ScheduleEventParticipant, Teacher, Visit
from app.routers import audit_logs, auth, dashboard, expense_categories, extra_expenses, finance, membership_types, memberships, notifications, operators, participants, payment_obligations, practice, schedule_events, teachers, visits, water, legacy
from app.seed import seed_data
from app.services.auth import ensure_default_operator, ensure_system_operator, get_current_operator
from app.services.finance import ensure_expense_categories, ensure_teacher_seed
from app.services.financial_ledger import backfill_financial_ledger
from app.services.lesson_finance import backfill_visit_financials
from app.services.practice import ensure_practice_tariffs

app = FastAPI(title="Vamos Subscription Tracker API")

default_cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]
extra_cors_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=default_cors_origins + extra_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

protected = [Depends(get_current_operator)]

app.include_router(auth.router)
app.include_router(audit_logs.router, dependencies=protected)
app.include_router(participants.router, dependencies=protected)
app.include_router(membership_types.router, dependencies=protected)
app.include_router(memberships.router, dependencies=protected)
app.include_router(visits.router, dependencies=protected)
app.include_router(teachers.router, dependencies=protected)
app.include_router(operators.router, dependencies=protected)
app.include_router(dashboard.router, dependencies=protected)
app.include_router(finance.router, dependencies=protected)
app.include_router(payment_obligations.router, dependencies=protected)
app.include_router(notifications.router, dependencies=protected)
app.include_router(expense_categories.router, dependencies=protected)
app.include_router(schedule_events.router, dependencies=protected)
app.include_router(practice.router, dependencies=protected)
app.include_router(water.router, dependencies=protected)
app.include_router(legacy.router, dependencies=protected)
app.include_router(extra_expenses.router, dependencies=protected)


def should_seed_demo_data() -> bool:
    return os.getenv("SEED_DEMO_DATA", "true").strip().lower() in {"1", "true", "yes", "on"}


def remove_demo_seed_data(db) -> None:
    demo_participant_phones = {
        "+7 900 111-22-33",
        "+7 900 222-33-44",
        "+7 900 333-44-55",
        "+7 900 444-55-66",
        "+7 900 555-66-77",
    }
    demo_teacher_phones = {
        "+7 901 100-10-10",
        "+7 901 200-20-20",
        "+7 901 300-30-30",
    }
    demo_type_names = {"Старт 4", "База 8", "Интенсив 12"}

    participant_phones = {phone for (phone,) in db.query(Participant.phone).all()}
    teacher_phones = {phone for (phone,) in db.query(Teacher.phone).all()}
    type_names = {name for (name,) in db.query(MembershipType.name).all()}
    has_only_demo_data = (
        db.query(Participant).count() == len(demo_participant_phones)
        and db.query(Teacher).count() == len(demo_teacher_phones)
        and db.query(MembershipType).count() == len(demo_type_names)
        and participant_phones == demo_participant_phones
        and teacher_phones == demo_teacher_phones
        and type_names == demo_type_names
    )

    if not has_only_demo_data:
        return

    db.query(FinancialEntry).delete()
    db.query(MembershipChange).delete()
    db.query(Visit).delete()
    db.query(MembershipRevision).delete()
    db.query(Payment).delete()
    db.query(Membership).delete()
    db.query(Participant).delete()
    db.query(MembershipType).delete()
    db.query(Teacher).delete()
    db.commit()


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        migrate_local_sqlite(db)
        if should_seed_demo_data():
            seed_data(db)
            ensure_teacher_seed(db)
        else:
            remove_demo_seed_data(db)
        backfill_visit_financials(db)
        backfill_financial_ledger(db)
        ensure_expense_categories(db)
        ensure_practice_tariffs(db)
        ensure_default_operator(db)
        ensure_system_operator(db)
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


def migrate_local_sqlite(db) -> None:
    bind = db.get_bind()
    inspector = inspect(bind)
    table_names = inspector.get_table_names()

    if "participants" in table_names:
        columns = {column["name"] for column in inspector.get_columns("participants")}
        if "is_hidden" not in columns:
            db.execute(text("alter table participants add column is_hidden boolean default 0"))
            db.execute(text("create index if not exists ix_participants_is_hidden on participants (is_hidden)"))
            db.commit()

    if "membership_types" in table_names:
        columns = {column["name"] for column in inspector.get_columns("membership_types")}
        for column_name in ("cash_price", "card_price"):
            if column_name not in columns:
                db.execute(text(f"alter table membership_types add column {column_name} numeric(10, 2)"))
        db.execute(text("update membership_types set cash_price = price where cash_price is null"))
        db.execute(text("update membership_types set card_price = price where card_price is null"))
        db.commit()

    if "practice_tariffs" in table_names:
        columns = {column["name"] for column in inspector.get_columns("practice_tariffs")}
        for column_name in ("cash_price", "card_price"):
            if column_name not in columns:
                db.execute(text(f"alter table practice_tariffs add column {column_name} numeric(10, 2)"))
        db.execute(text("update practice_tariffs set cash_price = price where cash_price is null"))
        db.execute(text("update practice_tariffs set card_price = price where card_price is null"))
        db.commit()

    if "practice_rentals" in table_names:
        columns = {column["name"] for column in inspector.get_columns("practice_rentals")}
        additions = {
            "payment_method": "varchar(16) default 'cash'",
            "listed_cash_price": "numeric(10, 2)",
            "listed_card_price": "numeric(10, 2)",
        }
        for column_name, column_type in additions.items():
            if column_name not in columns:
                db.execute(text(f"alter table practice_rentals add column {column_name} {column_type}"))
        db.execute(text("update practice_rentals set payment_method = 'cash' where payment_method is null"))
        db.execute(text("update practice_rentals set listed_cash_price = amount where listed_cash_price is null"))
        db.execute(text("update practice_rentals set listed_card_price = amount where listed_card_price is null"))
        db.commit()

    if "operators" in table_names:
        operator_columns = {column["name"] for column in inspector.get_columns("operators")}
        if "role" not in operator_columns:
            db.execute(text("alter table operators add column role varchar(8) default 'ADMIN'"))
            db.execute(text("update operators set role = 'ADMIN' where role is null"))
            db.commit()

    if "memberships" in table_names:
        membership_columns = {column["name"] for column in inspector.get_columns("memberships")}
        additions = {
            "payment_method": "varchar(16) default 'cash'",
            "listed_cash_price": "numeric(10, 2)",
            "listed_card_price": "numeric(10, 2)",
        }
        for column_name, column_type in additions.items():
            if column_name not in membership_columns:
                db.execute(text(f"alter table memberships add column {column_name} {column_type}"))
        db.execute(text("update memberships set payment_method = 'cash' where payment_method is null"))
        db.execute(text("update memberships set listed_cash_price = price where listed_cash_price is null"))
        db.execute(text("update memberships set listed_card_price = price where listed_card_price is null"))
        db.commit()
        if "teacher_lesson_rate" not in membership_columns:
            db.execute(text("alter table memberships add column teacher_lesson_rate numeric(10, 2) default 0"))
            db.execute(
                text(
                    """
                    update memberships
                    set teacher_lesson_rate = round((price / total_lessons) * 0.5, 2)
                    where total_lessons > 0 and (teacher_lesson_rate is null or teacher_lesson_rate = 0)
                    """
                )
            )
            db.commit()

    inspector = inspect(bind)
    if "membership_revisions" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("membership_revisions")}
        additions = {
            "payment_method": "varchar(16) default 'cash'",
            "listed_cash_price": "numeric(10, 2)",
            "listed_card_price": "numeric(10, 2)",
        }
        for column_name, column_type in additions.items():
            if column_name not in columns:
                db.execute(text(f"alter table membership_revisions add column {column_name} {column_type}"))
        db.execute(text("update membership_revisions set payment_method = 'cash' where payment_method is null"))
        db.execute(text("update membership_revisions set listed_cash_price = price where listed_cash_price is null"))
        db.execute(text("update membership_revisions set listed_card_price = price where listed_card_price is null"))
        db.commit()

    if "financial_entries" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("financial_entries")}
        if "payment_method" not in columns:
            db.execute(text("alter table financial_entries add column payment_method varchar(16)"))
            db.execute(text("update financial_entries set payment_method = 'cash' where direction = 'INCOME'"))
            db.commit()

    if "teachers" in table_names:
        teacher_columns = {column["name"] for column in inspector.get_columns("teachers")}
        if "teacher_share_percent" in teacher_columns:
            db.execute(text("pragma foreign_keys=off"))
            db.execute(
                text(
                    """
                    create table teachers_new (
                        id integer not null primary key,
                        full_name varchar(255) not null,
                        phone varchar(64),
                        comment text,
                        is_active boolean not null,
                        created_at datetime not null,
                        updated_at datetime not null
                    )
                    """
                )
            )
            db.execute(
                text(
                    """
                    insert into teachers_new (id, full_name, phone, comment, is_active, created_at, updated_at)
                    select
                        id,
                        full_name,
                        phone,
                        comment,
                        coalesce(is_active, 1),
                        coalesce(created_at, current_timestamp),
                        coalesce(updated_at, current_timestamp)
                    from teachers
                    """
                )
            )
            db.execute(text("drop table teachers"))
            db.execute(text("alter table teachers_new rename to teachers"))
            db.execute(text("create index if not exists ix_teachers_id on teachers (id)"))
            db.execute(text("create index if not exists ix_teachers_full_name on teachers (full_name)"))
            db.execute(text("pragma foreign_keys=on"))
            db.commit()

    if "visits" not in table_names:
        return

    visit_columns = {column["name"] for column in inspector.get_columns("visits")}
    if "membership_revision_id" not in visit_columns:
        db.execute(text("alter table visits add column membership_revision_id integer"))
        db.commit()
        inspector = inspect(bind)
        visit_columns = {column["name"] for column in inspector.get_columns("visits")}
    if "teacher_id" not in visit_columns:
        ensure_teacher_seed(db)
        teacher_id = db.execute(text("select id from teachers order by id limit 1")).scalar()
        db.execute(text("alter table visits add column teacher_id integer"))
        if teacher_id:
            db.execute(text("update visits set teacher_id = :teacher_id where teacher_id is null"), {"teacher_id": teacher_id})
        db.commit()

    inspector = inspect(bind)
    visit_columns = {column["name"] for column in inspector.get_columns("visits")}
    visit_finance_columns = {
        "lesson_price": "numeric(10, 2)",
        "teacher_lesson_rate": "numeric(10, 2)",
        "teacher_earning": "numeric(10, 2)",
        "school_earning": "numeric(10, 2)",
    }
    for column_name, column_type in visit_finance_columns.items():
        if column_name not in visit_columns:
            db.execute(text(f"alter table visits add column {column_name} {column_type}"))
    db.commit()
    db.execute(text("update visits set teacher_lesson_rate = teacher_earning where teacher_lesson_rate is null and teacher_earning is not null"))
    db.commit()

    backfill_visit_financials(db)
