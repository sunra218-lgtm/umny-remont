"""Общие правила выбора подрядчика: когда его можно выбрать и что происходит после выбора."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models import ContractorChange, RepairObject
from app.models.enums import ObjectStatus

# До договора подрядчика выбирают в этих статусах.
OPEN_STATUSES = (
    ObjectStatus.draft,
    ObjectStatus.survey,
    ObjectStatus.estimating,
    ObjectStatus.contracting,
)


def can_choose_contractor(obj: RepairObject) -> bool:
    """Подрядчика можно выбрать до начала работ или после замены прежнего на идущем ремонте."""
    if obj.contractor_org_id is not None:
        return False
    return obj.status in OPEN_STATUSES or obj.status == ObjectStatus.active


async def pending_change(db: AsyncSession, object_id: uuid.UUID) -> ContractorChange | None:
    return (
        await db.execute(
            select(ContractorChange)
            .where(ContractorChange.object_id == object_id, ContractorChange.replaced_at.is_(None))
            .order_by(ContractorChange.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def contractor_assigned(db: AsyncSession, obj: RepairObject, org_id: uuid.UUID) -> None:
    """Новый подрядчик назначен: закрываем замену, если она шла."""
    change = await pending_change(db, obj.id)
    if change is not None:
        change.new_org_id = org_id
        change.replaced_at = utcnow()
