"""Письма магазинам: адресные деловые письма о партнёрстве (фид с ценами, скидки для
заказчиков и бригад). Не рассылка: каждому магазину своё письмо, не больше 10 в день."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class StoreLetter(UUIDPk, Timestamps, Base):
    __tablename__ = "store_letters"

    num: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    market: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    # Где связаться — подсказка из таблицы (партнёрка, раздел сайта).
    contact_hint: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Что известно о магазине и что просим — для админа.
    info: Mapped[str] = mapped_column(Text, nullable=False, default="")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    email: Mapped[str | None] = mapped_column(String(254))
    lang: Mapped[str] = mapped_column(String(2), nullable=False, default="ru")
    subject: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # Текст без подписи: подпись добавляется при отправке из настроек.
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # new, queued, sent, replied, interested, declined, failed, manual, skip — см. STATUSES.
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="new", index=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message_id: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(Text)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reply_from: Mapped[str | None] = mapped_column(String(300))
    reply_subject: Mapped[str | None] = mapped_column(String(500))
    reply_text: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
