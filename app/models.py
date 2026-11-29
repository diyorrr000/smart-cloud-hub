"""Ma'lumotlar modeli: Loyiha -> Bulut resurslari -> Fayllar (obyektlar)."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now():
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    owner: Mapped[str] = mapped_column(String(100))
    monthly_budget: Mapped[float] = mapped_column(Float, default=50.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    resources: Mapped[list["Resource"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Resource(Base):
    __tablename__ = "resources"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))        # vm | storage | database | function
    provider: Mapped[str] = mapped_column(String(10))    # aws | azure | gcp
    region: Mapped[str] = mapped_column(String(30))
    size: Mapped[str] = mapped_column(String(50))        # t3.micro, B1s, e2-micro, 100GB ...
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | stopped
    hourly_cost: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    project: Mapped[Project] = relationship(back_populates="resources")


class StoredFile(Base):
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    key: Mapped[str] = mapped_column(String(255), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(100))
    backend: Mapped[str] = mapped_column(String(10))     # s3 | local
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
