from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class Release(Base):
    """每台绕线架当前生效的已签发复验窗口（交接给台架班的版本）。"""

    __tablename__ = "releases"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    frame: Mapped[str] = mapped_column(String(120), unique=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    dataset_id: Mapped[str] = mapped_column(String(36))
    dataset_created_at: Mapped[datetime]
    run_created_at: Mapped[datetime]
    window_width: Mapped[float]
    windows: Mapped[list] = mapped_column(JSON)
    reviewer: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
