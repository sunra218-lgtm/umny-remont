"""Заявки с публичного сайта: заказчики, бригады, партнёры и инвесторы.

Заявку оставляют без входа в систему, поэтому она живёт отдельно от пользователей.
Телефон и имя — персональные данные: заявка сохраняется только с согласием на обработку.
"""

from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Lead(UUIDPk, Timestamps, Base):
    __tablename__ = "leads"

    # client | builder | partner | investor — с какой страницы пришла заявка.
    audience: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    # Как удобнее связаться: telegram | whatsapp | call.
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    company: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(Text)
    # Расчёт калькулятора, специализация бригады, тип партнёра — всё, что выбрали на сайте.
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    page: Mapped[str | None] = mapped_column(String(200))
    consent_version: Mapped[str] = mapped_column(String(50), nullable=False)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(INET)
    # new | in_work | done | spam — отмечает менеджер в админке.
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="new", server_default="new", index=True
    )
