"""Краткий вид оплаты через безопасную сделку для заказа мебели и работы дизайнера."""

import uuid

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import PaymentStatus
from app.modules.payments import service as payments


class DealOut(BaseModel):
    """Оплата через безопасную сделку банка."""

    id: uuid.UUID
    status: PaymentStatus
    amount_kop: int
    pay_url: str | None


async def deal_out(db: AsyncSession, **link: uuid.UUID) -> DealOut | None:
    p = await payments.deal_payment(db, **link)
    if p is None:
        return None
    hold = p.split.get("hold", {})
    return DealOut(
        id=p.id,
        status=p.status,
        amount_kop=p.amount_kop,
        pay_url=hold.get("pay_url") if p.status == PaymentStatus.pending_funding else None,
    )
