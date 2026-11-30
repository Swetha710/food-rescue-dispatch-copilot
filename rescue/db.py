import os

from sqlalchemy import JSON, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Day(Base):
    __tablename__ = "dispatch_days"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[dict] = mapped_column(JSON)


class Job(Base):
    __tablename__ = "planning_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("dispatch_days.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), index=True)
    snapshot: Mapped[dict] = mapped_column(JSON)


engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg://rescue:rescue@localhost:5432/rescue"),
                       pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
