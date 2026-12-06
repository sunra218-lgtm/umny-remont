"""Модули объекта: какую часть работы делает сервис (``app/domain/modules.py``).

Состав меняет заказчик или администратор. Пока тариф сервиса не оплачен, цена пересчитывается
сразу; после оплаты состав меняет только администратор (например, при возврате части оплаты).
"""

import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select

from app.core.access import load_object
from app.core.audit import audit
from app.core.deps import Auth, DbSession, client_ip
from app.core.problems import Problem
from app.domain import modules as M
from app.models import Partner, PartnerReferral, RepairObject, SupervisionPlan
from app.models.enums import ObjectStatus

router = APIRouter(tags=["objects"])


class ModulesIn(BaseModel):
    # Готовый набор по роли; если задан, modules можно не передавать.
    preset: str | None = None
    modules: list[str] | None = None

    @model_validator(mode="after")
    def _check(self) -> "ModulesIn":
        if self.preset is None and self.modules is None:
            raise ValueError("Укажите набор или список модулей")
        if self.preset is not None and self.preset not in M.PRESETS:
            raise ValueError(f"Неизвестный набор {self.preset!r}")
        for m in self.modules or []:
            if m not in M.MODULES:
                raise ValueError(f"Неизвестный модуль {m!r}")
        return self


class OwnDesignIn(BaseModel):
    url: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not v.lower().startswith(("https://", "http://")):
            raise ValueError("Ссылка должна начинаться с https://")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class ModuleInfo(BaseModel):
    code: str
    on: bool
    # Модуль нельзя выключить в этой модели работы («Под ключ»: приёмка и контроль обязательны).
    locked: bool


class ModulesOut(BaseModel):
    preset: str
    modules: list[str]
    items: list[ModuleInfo]
    # Можно ли сейчас менять состав этому пользователю.
    editable: bool
    # Почему нельзя (код), если editable = false.
    locked_reason: str | None = None
    own_design_url: str | None
    own_design_note: str | None
    can_edit_own_design: bool
    # Набор, который подсказывает партнёр, приведший заказчика.
    suggested_preset: str | None = None


async def partner_preset(db: DbSession, customer_id: uuid.UUID) -> str | None:
    """Набор по типу партнёра, который привёл заказчика: дизайнер, строитель, риелтор."""
    kind = await db.scalar(
        select(Partner.kind)
        .join(PartnerReferral, PartnerReferral.partner_id == Partner.id)
        .where(PartnerReferral.client_id == customer_id, PartnerReferral.status == "active")
    )
    return M.PARTNER_PRESET.get(kind or "")


def apply_preset(obj: RepairObject, preset: str) -> None:
    obj.modules = M.normalize(M.PRESETS[preset], obj.work_model)
    obj.modules_preset = preset


def sync_work_model(obj: RepairObject) -> None:
    """После смены модели работы: в «Под ключ» приёмка и контроль включаются обратно."""
    fixed = M.normalize(obj.modules, obj.work_model)
    if fixed != list(obj.modules):
        obj.modules = fixed
        if obj.modules_preset in M.PRESETS and fixed != M.normalize(
            M.PRESETS[obj.modules_preset], obj.work_model
        ):
            obj.modules_preset = M.CUSTOM


async def _plan(db: DbSession, object_id: uuid.UUID) -> SupervisionPlan | None:
    return (
        await db.execute(
            select(SupervisionPlan).where(SupervisionPlan.object_id == object_id).with_for_update()
        )
    ).scalar_one_or_none()


def _lock_reason(access, plan: SupervisionPlan | None) -> str | None:  # type: ignore[no-untyped-def]
    obj = access.obj
    if not (access.is_customer or access.is_admin):
        return "not-customer"
    if obj.status in (ObjectStatus.cancelled, ObjectStatus.completed):
        return "object-closed"
    if access.is_admin:
        return None
    if plan is not None and plan.paid_minor > 0 and not plan.promo:
        return "plan-paid"
    return None


async def _out(db: DbSession, access, plan: SupervisionPlan | None) -> ModulesOut:  # type: ignore[no-untyped-def]
    obj = access.obj
    reason = _lock_reason(access, plan)
    locked_turnkey = obj.work_model != "nadzor"
    return ModulesOut(
        preset=obj.modules_preset,
        modules=list(obj.modules),
        items=[
            ModuleInfo(
                code=m,
                on=m in obj.modules,
                locked=locked_turnkey and m in M.REQUIRED_TURNKEY,
            )
            for m in M.MODULES
        ],
        editable=reason is None,
        locked_reason=reason,
        own_design_url=obj.own_design_url,
        own_design_note=obj.own_design_note,
        can_edit_own_design=access.is_customer or access.is_admin or access.is_designer,
        suggested_preset=await partner_preset(db, obj.customer_id),
    )


@router.get("/objects/{object_id}/modules", response_model=ModulesOut, summary="Модули объекта")
async def get_modules(object_id: uuid.UUID, current: Auth, db: DbSession) -> ModulesOut:
    access = await load_object(db, current, object_id)
    return await _out(db, access, await _plan(db, object_id))


async def requote(db: DbSession, obj: RepairObject, plan: SupervisionPlan) -> None:
    """Пересчитать неоплаченный тариф по новому составу модулей."""
    from sqlalchemy import delete

    from app.models import PlatformCharge
    from app.modules.nadzor import tariffs as T

    cfg = await T.load_config(db)
    if plan.country not in cfg.countries or plan.tariff not in cfg.countries[plan.country].tariffs:
        return
    q = T.quote(
        cfg, plan.country, plan.tariff, plan.billing, plan.area_m2, M.off_modules(obj.modules)
    )
    await db.execute(delete(PlatformCharge).where(PlatformCharge.supervision_id == plan.id))
    plan.months = q.months
    plan.total_minor = q.total_minor
    plan.installment_minor = q.installment_minor
    plan.visits_included = q.visits


@router.put("/objects/{object_id}/modules", response_model=ModulesOut, summary="Сменить модули")
async def put_modules(
    object_id: uuid.UUID, body: ModulesIn, current: Auth, request: Request, db: DbSession
) -> ModulesOut:
    access = await load_object(db, current, object_id, lock=True)
    obj = access.obj
    plan = await _plan(db, obj.id)
    reason = _lock_reason(access, plan)
    if reason == "not-customer":
        raise Problem(403, "forbidden", "Состав сервиса выбирает заказчик")
    if reason == "object-closed":
        raise Problem(409, "object-closed", "Объект закрыт")
    if reason == "plan-paid":
        raise Problem(
            409,
            "modules-locked",
            "Тариф уже оплачен",
            "Сменить состав после оплаты можно через поддержку: пересчитаем и вернём разницу.",
        )
    old = {"preset": obj.modules_preset, "modules": list(obj.modules)}
    if body.modules is not None:
        obj.modules = M.normalize(body.modules, obj.work_model)
        obj.modules_preset = body.preset or M.preset_of(obj.modules, obj.work_model)
        if obj.modules_preset in M.PRESETS and obj.modules != M.normalize(
            M.PRESETS[obj.modules_preset], obj.work_model
        ):
            obj.modules_preset = M.preset_of(obj.modules, obj.work_model)
    else:
        apply_preset(obj, body.preset)  # type: ignore[arg-type]
    if plan is not None and plan.status == "new" and not plan.promo:
        await requote(db, obj, plan)
    audit(
        db,
        entity_type="object",
        entity_id=obj.id,
        action="object.modules_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new={"preset": obj.modules_preset, "modules": list(obj.modules)},
    )
    await db.commit()
    return await _out(db, access, plan)


@router.put(
    "/objects/{object_id}/own-design",
    response_model=ModulesOut,
    summary="Проект своего дизайнера",
)
async def put_own_design(
    object_id: uuid.UUID, body: OwnDesignIn, current: Auth, request: Request, db: DbSession
) -> ModulesOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin or access.is_designer):
        raise Problem(403, "forbidden", "Проект прикладывает заказчик или его дизайнер")
    obj = access.obj
    obj.own_design_url = body.url
    obj.own_design_note = body.note
    audit(
        db,
        entity_type="object",
        entity_id=obj.id,
        action="object.own_design_set",
        actor_id=current.id,
        ip=client_ip(request),
        new={"url": body.url},
    )
    await db.commit()
    return await _out(db, access, await _plan(db, obj.id))
