"""Договор подряда: после утверждения полной сметы и назначения подрядчика его подписывают кодом
из СМС обе стороны — сначала заказчик, затем руководитель подрядчика. Пока договор не подписан
обеими сторонами, деньги на этапы не резервируются."""

import hashlib
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import ObjectAccess, load_object
from app.core.audit import audit
from app.core.deps import Auth, DbSession, client_ip
from app.core.problems import Problem
from app.core.redis import get_redis
from app.models import Estimate, Organization, RepairObject, Signature, Stage, User
from app.models.enums import EstimateType, OrgRole, OrgType, SignedDocumentType
from app.modules.contracts import template
from app.modules.notifications import service as notes
from app.modules.signing.service import confirm_signature, request_signature

router = APIRouter(tags=["Договор"])

# Документ договора = утверждённая полная смета + подрядчик. Другая смета или другой подрядчик —
# другой договор, его подписывают заново.
_NS = uuid.UUID("6f1c2a52-6b0e-4d55-9a57-6e2f2a3c0d11")


def document_id(estimate_id: uuid.UUID, contractor_org_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(_NS, f"{estimate_id}:{contractor_org_id}")


class ContractStage(BaseModel):
    seq: int
    title: str
    planned_start: date | None
    planned_end: date | None
    amount_kop: int


class ContractOut(BaseModel):
    ready: bool
    # Почему договор пока нельзя подписать — показываем заказчику как есть.
    waiting_for: str | None = None
    version: str = template.VERSION
    estimate_id: uuid.UUID | None = None
    contractor_name: str | None = None
    total_kop: int = 0
    stages: list[ContractStage] = []
    needs_name: bool = False
    text: str | None = None
    # Подпись заказчика и подпись руководителя подрядчика.
    signed_at: datetime | None = None
    contractor_signed_at: datetime | None = None
    # Кто сейчас может подписать: заказчик (первым) или руководитель подрядчика (после него).
    can_sign: bool = False


class SignRequestIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=5, max_length=200)


class SignRequestOut(BaseModel):
    signature_id: uuid.UUID
    expires_in: int
    debug_code: str | None = None


class SignConfirmIn(BaseModel):
    signature_id: uuid.UUID
    code: str = Field(pattern=r"^\d{6}$")


async def approved_full_estimate(db: AsyncSession, object_id: uuid.UUID) -> Estimate | None:
    return (
        await db.execute(
            select(Estimate)
            .where(
                Estimate.object_id == object_id,
                Estimate.type == EstimateType.full,
                Estimate.approved_at.is_not(None),
                Estimate.deleted_at.is_(None),
            )
            .order_by(Estimate.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def signed_at(db: AsyncSession, obj: RepairObject) -> datetime | None:
    """Когда заказчик подписал договор на текущую смету с текущим подрядчиком."""
    est = await approved_full_estimate(db, obj.id)
    if est is None or obj.contractor_org_id is None:
        return None
    return (
        await db.execute(
            select(Signature.signed_at)
            .where(
                Signature.document_type == SignedDocumentType.contract,
                Signature.document_id == document_id(est.id, obj.contractor_org_id),
                Signature.user_id == obj.customer_id,
                Signature.signed_at.is_not(None),
            )
            .order_by(Signature.signed_at)
            .limit(1)
        )
    ).scalar_one_or_none()


async def contractor_signed_at(db: AsyncSession, obj: RepairObject) -> datetime | None:
    """Когда руководитель подрядчика подписал договор на текущую смету с текущим подрядчиком.

    Подрядчик подписывает только после заказчика (см. sign_request), поэтому любая другая
    подпись этого документа — подпись подрядчика."""
    est = await approved_full_estimate(db, obj.id)
    if est is None or obj.contractor_org_id is None:
        return None
    return (
        await db.execute(
            select(Signature.signed_at)
            .where(
                Signature.document_type == SignedDocumentType.contract,
                Signature.document_id == document_id(est.id, obj.contractor_org_id),
                Signature.user_id != obj.customer_id,
                Signature.signed_at.is_not(None),
            )
            .order_by(Signature.signed_at)
            .limit(1)
        )
    ).scalar_one_or_none()


async def contract_required(db: AsyncSession, obj: RepairObject) -> bool:
    """Нужна ли ещё подпись договора (любой из сторон) перед резервом денег на этап.

    Договор привязан к утверждённой полной смете: пока её нет, этапы без суммы и резервировать
    нечего, а проверка суммы этапа остаётся за резервом.
    """
    if await approved_full_estimate(db, obj.id) is None:
        return False
    return await signed_at(db, obj) is None or await contractor_signed_at(db, obj) is None


def _signer(access: ObjectAccess, customer_at: datetime | None, crew_at: datetime | None) -> str:
    """Чья очередь подписывать у этого пользователя: customer, contractor или пусто."""
    if access.is_customer and customer_at is None:
        return "customer"
    if (
        OrgRole.contractor_admin in access.contractor_roles
        and customer_at is not None
        and crew_at is None
    ):
        return "contractor"
    return ""


async def _build(
    db: AsyncSession, access: ObjectAccess, full_name: str | None = None
) -> tuple[ContractOut, Estimate | None]:
    obj = access.obj
    est = await approved_full_estimate(db, obj.id)
    if est is None:
        return ContractOut(
            ready=False,
            waiting_for="Договор появится после замера, когда вы утвердите полную смету.",
        ), None
    if obj.contractor_org_id is None:
        return ContractOut(
            ready=False,
            estimate_id=est.id,
            waiting_for="Договор появится, когда платформа назначит подрядчика.",
        ), est
    org = await db.get(Organization, obj.contractor_org_id)
    platform = (
        await db.execute(
            select(Organization)
            .where(Organization.type == OrgType.platform, Organization.deleted_at.is_(None))
            .order_by(Organization.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    customer = await db.get(User, obj.customer_id)
    stages = list(
        (
            await db.execute(
                select(Stage)
                .where(Stage.object_id == obj.id, Stage.deleted_at.is_(None))
                .order_by(Stage.seq)
            )
        ).scalars()
    )
    name = (full_name or (customer.full_name if customer else None) or "").strip()
    data = template.ContractData(
        address=obj.address_text,
        customer_name=name or "(ФИО впишем при подписи)",
        customer_phone=customer.phone if customer else "—",
        contractor_name=org.legal_name if org else "—",
        contractor_inn=org.inn if org else "—",
        platform_name=platform.legal_name if platform else "Платформа",
        estimate_version=est.version,
        approved_on=est.approved_at.date() if est.approved_at else None,
        work_kop=est.total_work_kop,
        material_kop=est.total_material_kop,
        direct=obj.work_model == "nadzor",
        stages=[
            template.StageLine(
                s.seq,
                s.title,
                s.planned_start,
                s.planned_end,
                s.work_budget_kop,
                s.material_budget_kop,
            )
            for s in stages
            if s.work_budget_kop + s.material_budget_kop > 0
        ],
    )
    when = await signed_at(db, obj)
    crew_when = await contractor_signed_at(db, obj)
    return ContractOut(
        ready=True,
        estimate_id=est.id,
        contractor_name=data.contractor_name,
        total_kop=est.total_work_kop + est.total_material_kop,
        stages=[
            ContractStage(
                seq=s.seq,
                title=s.title,
                planned_start=s.start,
                planned_end=s.end,
                amount_kop=s.work_kop + s.material_kop,
            )
            for s in data.stages
        ],
        needs_name=access.is_customer and len(name) < 5,
        text=template.render(data),
        signed_at=when,
        contractor_signed_at=crew_when,
        can_sign=bool(_signer(access, when, crew_when)),
    ), est


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@router.get("/objects/{object_id}/contract", response_model=ContractOut, summary="Договор подряда")
async def get_contract(object_id: uuid.UUID, current: Auth, db: DbSession) -> ContractOut:
    access = await load_object(db, current, object_id)
    out, _ = await _build(db, access)
    return out


@router.post(
    "/objects/{object_id}/contract/sign/request",
    response_model=SignRequestOut,
    summary="Получить СМС-код для подписи договора",
)
async def sign_request(
    object_id: uuid.UUID, body: SignRequestIn, current: Auth, request: Request, db: DbSession
) -> SignRequestOut:
    access = await load_object(db, current, object_id)
    if not (access.is_customer or OrgRole.contractor_admin in access.contractor_roles):
        raise Problem(403, "forbidden", "Договор подписывают заказчик и руководитель подрядчика")
    if body.full_name and access.is_customer:
        current.user.full_name = body.full_name.strip()
    out, est = await _build(db, access)
    if not out.ready or est is None or access.obj.contractor_org_id is None:
        raise Problem(409, "contract-not-ready", "Договор ещё не готов", out.waiting_for)
    side = _signer(access, out.signed_at, out.contractor_signed_at)
    if not side:
        if access.is_customer or out.contractor_signed_at is not None:
            raise Problem(409, "contract-signed", "Договор уже подписан")
        raise Problem(
            409,
            "customer-signs-first",
            "Сначала договор подписывает заказчик",
            "Мы пришлём СМС, когда заказчик подпишет договор.",
        )
    if out.needs_name:
        raise Problem(422, "full-name-required", "Укажите ФИО полностью — они войдут в договор")
    result = await request_signature(
        db,
        get_redis(),
        user=current.user,
        document_type=SignedDocumentType.contract,
        document_id=document_id(est.id, access.obj.contractor_org_id),
        document_hash=_hash(out.text or ""),
        sms_text="Код {code} — подпись договора подряда на "
        + template.rub(out.total_kop).replace(" ₽", " руб."),
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    return SignRequestOut(
        signature_id=result.signature.id, expires_in=result.expires_in, debug_code=result.debug_code
    )


@router.post(
    "/objects/{object_id}/contract/sign/confirm",
    response_model=ContractOut,
    summary="Подписать договор кодом",
)
async def sign_confirm(
    object_id: uuid.UUID, body: SignConfirmIn, current: Auth, request: Request, db: DbSession
) -> ContractOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or OrgRole.contractor_admin in access.contractor_roles):
        raise Problem(403, "forbidden", "Договор подписывают заказчик и руководитель подрядчика")
    out, est = await _build(db, access)
    if not out.ready or est is None or access.obj.contractor_org_id is None:
        raise Problem(409, "contract-not-ready", "Договор ещё не готов", out.waiting_for)
    side = _signer(access, out.signed_at, out.contractor_signed_at)
    if not side:
        raise Problem(409, "contract-signed", "Договор уже подписан")
    doc = document_id(est.id, access.obj.contractor_org_id)
    signature = await db.get(Signature, body.signature_id, with_for_update=True)
    if (
        signature is None
        or signature.document_id != doc
        or signature.document_type != SignedDocumentType.contract
    ):
        raise Problem(404, "not-found", "Запрос подписи не найден")
    text = out.text or ""
    await confirm_signature(get_redis(), signature, current.user, body.code, _hash(text))
    audit(
        db,
        entity_type="object",
        entity_id=access.obj.id,
        action="contract.signed" if side == "customer" else "contract.signed_contractor",
        actor_id=current.id,
        ip=client_ip(request),
        new={
            "side": side,
            "signature_id": signature.id,
            "document_hash": signature.document_hash,
            "version": template.VERSION,
            "estimate_id": est.id,
            "contractor_org_id": access.obj.contractor_org_id,
            "total_kop": out.total_kop,
            "text": text,
        },
    )
    obj = access.obj
    if side == "customer":
        notes.notify(
            db,
            await notes.org_member_ids(db, obj.contractor_org_id, [OrgRole.contractor_admin]),
            "contract_to_sign",
            address=obj.address_text,
            url=notes.url(f"/objects/{obj.id}#contract"),
        )
    else:
        notes.notify(db, [obj.customer_id], "contract_signed", url=notes.url(f"/objects/{obj.id}"))
    await db.commit()
    out, _ = await _build(db, access)
    return out
