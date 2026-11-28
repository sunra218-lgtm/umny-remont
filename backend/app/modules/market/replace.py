"""Замена подрядчика на объекте: «в системе всегда есть выбор».

Заказчик может заменить подрядчика и до начала работ, и на идущем ремонте:

* Принятые и оплаченные этапы остаются за прежним подрядчиком — за них он уже получил деньги.
* Неоплаченные этапы возвращаются в «готов к работе». Деньги заказчика по ним остаются
  в резерве банка и будут выплачены новому подрядчику только после приёмки.
* Прежний подрядчик теряет доступ к объекту, его прорабы снимаются с объекта.
* Нового подрядчика подбирает платформа или заказчик выбирает сам по откликам.

Замена не делается посреди расчёта: если по этапу открыт спор, ждёт подписи акт или идёт
выплата — сначала довести их до конца, чтобы деньги ушли тому, кто работу сделал.
"""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.access import load_object
from app.core.audit import audit
from app.core.deps import Auth, DbSession, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.domain.statuses import ensure_transition
from app.models import (
    Act,
    ContractorChange,
    ContractorProfile,
    MarketTask,
    ObjectAssignment,
    Organization,
    OrgMember,
    Payment,
    Stage,
)
from app.models.enums import (
    ActStatus,
    AssignmentRole,
    ObjectStatus,
    OrgRole,
    PaymentStatus,
    StageStatus,
)
from app.modules.market.service import OPEN_STATUSES
from app.modules.notifications import service as notes

router = APIRouter(tags=["market"])

# Этапы, работа по которым шла, но не принята: возвращаются в «готов к работе».
BACK_TO_READY = (StageStatus.in_progress, StageStatus.inspection, StageStatus.acceptance)
ACTS_IN_FLIGHT = (ActStatus.sent, ActStatus.signed_contractor, ActStatus.signed_customer)


class ChangeIn(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)
    mode: Literal["platform", "market"] = "market"


class ChangeOut(BaseModel):
    id: uuid.UUID
    old_org_id: uuid.UUID
    old_name: str
    new_org_id: uuid.UUID | None
    new_name: str | None
    reason: str
    mode: str
    stages_reset: list[dict[str, str]]
    created_at: datetime
    replaced_at: datetime | None


async def _name(db: DbSession, org_id: uuid.UUID | None) -> str | None:
    if org_id is None:
        return None
    prof = await db.scalar(select(ContractorProfile).where(ContractorProfile.org_id == org_id))
    if prof is not None:
        return prof.display_name
    org = await db.get(Organization, org_id)
    return org.legal_name if org else None


async def _out(db: DbSession, c: ContractorChange) -> ChangeOut:
    return ChangeOut(
        id=c.id,
        old_org_id=c.old_org_id,
        old_name=await _name(db, c.old_org_id) or "",
        new_org_id=c.new_org_id,
        new_name=await _name(db, c.new_org_id),
        reason=c.reason,
        mode=c.mode,
        stages_reset=c.stages_reset,
        created_at=c.created_at,
        replaced_at=c.replaced_at,
    )


@router.get(
    "/objects/{object_id}/contractor-changes",
    response_model=list[ChangeOut],
    summary="История замен подрядчика",
)
async def changes(object_id: uuid.UUID, current: Auth, db: DbSession) -> list[ChangeOut]:
    access = await load_object(db, current, object_id)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Историю замен видит заказчик")
    rows = (
        await db.execute(
            select(ContractorChange)
            .where(ContractorChange.object_id == object_id)
            .order_by(ContractorChange.created_at.desc())
        )
    ).scalars()
    return [await _out(db, c) for c in rows]


@router.post(
    "/objects/{object_id}/contractor/replace",
    response_model=ChangeOut,
    status_code=201,
    summary="Заменить подрядчика",
)
async def replace(
    object_id: uuid.UUID, body: ChangeIn, current: Auth, request: Request, db: DbSession
) -> ChangeOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Заменить подрядчика может заказчик")
    obj = access.obj
    old_org = obj.contractor_org_id
    if old_org is None:
        raise Problem(409, "no-contractor", "Подрядчик на объекте ещё не выбран")
    if obj.status == ObjectStatus.dispute:
        raise Problem(
            409,
            "dispute-open",
            "Сначала завершите спор",
            "По спорному этапу решают: оплатить работу прежнему подрядчику или вернуть деньги "
            "вам. После решения подрядчика можно заменить.",
        )
    if obj.status not in (*OPEN_STATUSES, ObjectStatus.active):
        raise Problem(409, "object-locked", "Объект завершён или отменён")

    stages = list(
        (
            await db.execute(
                select(Stage)
                .where(Stage.object_id == obj.id, Stage.deleted_at.is_(None))
                .order_by(Stage.seq)
                .with_for_update()
            )
        ).scalars()
    )
    if any(s.status in (StageStatus.frozen, StageStatus.accepted) for s in stages):
        raise Problem(
            409,
            "payout-pending",
            "По принятому этапу ещё идёт выплата",
            "Дождитесь, пока банк переведёт деньги за принятый этап, и повторите замену.",
        )
    acts = await db.scalar(
        select(func.count())
        .select_from(Act)
        .where(Act.object_id == obj.id, Act.status.in_(ACTS_IN_FLIGHT))
    )
    releasing = await db.scalar(
        select(func.count())
        .select_from(Payment)
        .where(Payment.object_id == obj.id, Payment.status == PaymentStatus.release_requested)
    )
    if acts or releasing:
        raise Problem(
            409,
            "act-in-flight",
            "Есть акт на подписи или выплата в пути",
            "Подпишите или отклоните акт. Если работа не сделана — отклоните акт с причиной.",
        )

    reset: list[dict[str, str]] = []
    for s in stages:
        if s.status in BACK_TO_READY:
            ensure_transition("stage", s.status, StageStatus.ready)
            reset.append({"id": str(s.id), "title": s.title, "from": str(s.status)})
            s.status = StageStatus.ready

    # Прорабы прежнего подрядчика больше не работают на объекте.
    old_members = select(OrgMember.user_id).where(OrgMember.org_id == old_org)
    foremen = (
        await db.execute(
            select(ObjectAssignment).where(
                ObjectAssignment.object_id == obj.id,
                ObjectAssignment.role == AssignmentRole.foreman,
                ObjectAssignment.user_id.in_(old_members),
            )
        )
    ).scalars()
    for a in foremen:
        await db.delete(a)

    old_bosses = await notes.org_member_ids(db, old_org, [OrgRole.contractor_admin])
    change = ContractorChange(
        id=uuid7(),
        object_id=obj.id,
        old_org_id=old_org,
        reason=body.reason.strip(),
        mode=body.mode,
        stages_reset=reset,
        created_by=current.id,
    )
    db.add(change)
    obj.contractor_org_id = None
    obj.match_mode = body.mode
    # Прошлая заявка на ремонт уже закрыта выбором — новую заказчик опубликует сам.
    open_task = await db.scalar(
        select(MarketTask).where(
            MarketTask.object_id == obj.id,
            MarketTask.category == "repair",
            MarketTask.status == "open",
        )
    )
    if open_task is not None:
        open_task.status = "closed"
    ip = client_ip(request)
    audit(
        db,
        entity_type="object",
        entity_id=obj.id,
        action="object.contractor_replaced",
        actor_id=current.id,
        ip=ip,
        old={"contractor_org_id": old_org},
        new={"contractor_org_id": None, "mode": body.mode, "stages_reset": len(reset)},
    )
    for r in reset:
        audit(
            db,
            entity_type="stage",
            entity_id=uuid.UUID(r["id"]),
            action="stage.back_to_ready",
            actor_id=current.id,
            ip=ip,
            old={"status": r["from"]},
            new={"status": StageStatus.ready, "reason": "contractor_replaced"},
        )
    notes.notify(
        db,
        old_bosses,
        "contractor_replaced",
        address=obj.address_text,
        reason=change.reason[:200],
    )
    if body.mode == "platform":
        notes.notify(
            db,
            await notes.platform_staff_ids(db, [OrgRole.platform_admin]),
            "contractor_needed",
            address=obj.address_text,
            url=notes.url(f"/objects/{obj.id}"),
        )
    await db.commit()
    await db.refresh(change)
    return await _out(db, change)
