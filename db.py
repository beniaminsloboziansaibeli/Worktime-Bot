from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker, selectinload

from models import Base, Employee, WorkSession
from utils import get_current_time

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = f"sqlite:///{BASE_DIR / 'worktime.db'}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def get_db_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def _normalize_username(username: str | None) -> str | None:
    if not username:
        return None
    return username.lstrip("@").lower()


def get_or_create_employee(telegram_id: int, full_name: str, username: str | None):
    try:
        with get_db_session() as session:
            employee = session.scalar(select(Employee).where(Employee.telegram_id == telegram_id))
            normalized_username = _normalize_username(username)

            if employee is None:
                employee = Employee(
                    telegram_id=telegram_id,
                    full_name=full_name,
                    username=normalized_username,
                    is_active=True,
                    created_at=get_current_time().replace(tzinfo=None),
                )
                session.add(employee)
                session.flush()
                return employee, True

            employee.full_name = full_name
            employee.username = normalized_username
            employee.is_active = True
            session.flush()
            return employee, False
    except SQLAlchemyError:
        raise


def get_today_session(employee_id: int) -> WorkSession:
    today = get_current_time().date()
    try:
        with get_db_session() as session:
            work_session = session.scalar(
                select(WorkSession).where(
                    WorkSession.employee_id == employee_id,
                    WorkSession.date == today,
                )
            )
            if work_session is None:
                work_session = WorkSession(
                    employee_id=employee_id,
                    date=today,
                    status="idle",
                )
                session.add(work_session)
                try:
                    session.flush()
                except IntegrityError:
                    session.rollback()
                    work_session = session.scalar(
                        select(WorkSession).where(
                            WorkSession.employee_id == employee_id,
                            WorkSession.date == today,
                        )
                    )
            return work_session
    except SQLAlchemyError:
        raise


def save_work_session(work_session: WorkSession) -> WorkSession:
    """Persistă modificările unei sesiuni de lucru detașate."""
    with get_db_session() as session:
        merged_session = session.merge(work_session)
        session.flush()
        session.refresh(merged_session)
        return merged_session


def get_employee_status(telegram_id: int):
    try:
        with SessionLocal() as session:
            employee = session.scalar(select(Employee).where(Employee.telegram_id == telegram_id))
            if employee is None:
                return None

            today_session = session.scalar(
                select(WorkSession).where(
                    WorkSession.employee_id == employee.id,
                    WorkSession.date == get_current_time().date(),
                )
            )
            status = today_session.status if today_session else "idle"
            return {
                "employee": employee,
                "session": today_session,
                "status": status,
            }
    except SQLAlchemyError:
        raise


def get_employee_by_username(username: str):
    normalized_username = _normalize_username(username)
    if not normalized_username:
        return None

    with SessionLocal() as session:
        return session.scalar(select(Employee).where(Employee.username == normalized_username))


def get_employee_by_telegram_id(telegram_id: int):
    with SessionLocal() as session:
        return session.scalar(select(Employee).where(Employee.telegram_id == telegram_id))


def get_sessions_by_period(employee_id: int, start_date: date, end_date: date):
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(WorkSession)
                .where(
                    WorkSession.employee_id == employee_id,
                    WorkSession.date >= start_date,
                    WorkSession.date <= end_date,
                )
                .order_by(WorkSession.date.asc())
            )
        )


def get_all_active_employees():
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(Employee)
                .where(Employee.is_active.is_(True))
                .order_by(Employee.full_name.asc())
            )
        )


def get_all_sessions_by_period(start_date: date, end_date: date):
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(WorkSession)
                .where(
                    WorkSession.date >= start_date,
                    WorkSession.date <= end_date,
                )
                .order_by(WorkSession.date.asc(), WorkSession.employee_id.asc())
            )
        )


    def get_active_work_sessions_with_employee():
        with SessionLocal() as session:
            return list(
                session.scalars(
                    select(WorkSession)
                    .options(selectinload(WorkSession.employee))
                    .where(WorkSession.status.in_(["working", "on_break"]))
                )
            )


def get_working_sessions():
    """Returnează sesiunile active care necesită atenție."""
    return get_active_work_sessions_with_employee()


def close_open_work_sessions(closed_at):
    """Închide toate sesiunile deschise și le salvează."""
    with get_db_session() as session:
        open_sessions = list(
            session.scalars(
                select(WorkSession)
                .options(selectinload(WorkSession.employee))
                .where(WorkSession.status.in_(["working", "on_break"]))
            )
        )
        normalized_closed_at = closed_at.replace(tzinfo=None) if getattr(closed_at, "tzinfo", None) else closed_at
        for work_session in open_sessions:
            work_session.end_time = normalized_closed_at
            work_session.status = "done"
        session.flush()
        return open_sessions

def get_active_work_sessions_with_employee(db: Session):
    """Returnează toate sesiunile active (working/on_break) cu datele angajatului."""
    return (
        db.query(WorkSession, Employee)
        .join(Employee, WorkSession.employee_id == Employee.id)
        .filter(WorkSession.status.in_(["working", "on_break"]))
        .filter(WorkSession.date == date.today())
        .all()
    )