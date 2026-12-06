"""Покупки материалов, которые заказчик или строитель сделал сам: с чеком или накладной."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, money


class OwnPurchase(UUIDPk, Timestamps, Base):
    __tablename__ = "own_purchases"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    store: Mapped[str] = mapped_column(String(200), nullable=False)
    purchased_on: Mapped[date] = mapped_column(Date, nullable=False)
    # receipt — кассовый чек, invoice — накладная или счёт, other — другое.
    doc_kind: Mapped[str] = mapped_column(String(10), nullable=False, default="receipt")
    total_kop: Mapped[int] = money()
    doc_key: Mapped[str | None] = mapped_column(String(300))
    doc_type: Mapped[str | None] = mapped_column(String(50))
    # Данные QR-кода кассового чека: {fn, i, fp, n, t, s}. По ним ловим повторную загрузку.
    fiscal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)


class OwnPurchaseItem(UUIDPk, Base):
    __tablename__ = "own_purchase_items"

    purchase_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("own_purchases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Строка сметы, к которой относится покупка (пусто — вне сметы).
    estimate_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("estimate_items.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="шт")
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price_kop: Mapped[int] = mapped_column(BigInteger, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
