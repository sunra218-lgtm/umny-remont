"""Подсказки для бригады: «Что сделать сейчас» на странице объекта и «Первые шаги» после
подключения к платформе. Тот же принцип, что «Ваш следующий шаг» у заказчика: одна понятная
фраза и кнопка, куда идти."""

import uuid
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import ObjectAccess, load_object
from app.core.deps import Auth, DbSession
from app.core.problems import Problem
from app.models import (
    Act,
    ContractorProfile,
    Estimate,
    Inspection,
    ObjectAssignment,
    Organization,
    OrgMember,
    PortfolioWork,
    PriceItem,
    RepairObject,
    ServiceOrder,
    Stage,
)
from app.models.enums import (
    ActStatus,
    AssignmentRole,
    EstimateType,
    ObjectStatus,
    OrgRole,
    OrgType,
    ServiceOrderStatus,
    ServiceOrderType,
    StageStatus,
)
from app.modules.contracts import router as contracts

router = APIRouter(tags=["Бригада"])


class CrewStep(BaseModel):
    # Что сделать сейчас. Пусто — подсказки нет (например, ремонт завершён).
    text: str | None = None
    # estimates | estimate:<id> | contract | team | stage:<id> | market — кнопка у подсказки.
    link: str | None = None
    # true — ход за бригадой; false — ждём заказчика или платформу.
    act_now: bool = False
    # Совет про команду, если прораб ещё не назначен.
    team_hint: str | None = None


def _day(d: date | None) -> str:
    months = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря"
    return f"{d.day} {months.split()[d.month - 1]}" if d else ""


async def _stages(db: AsyncSession, object_id: uuid.UUID) -> list[Stage]:
    return list(
        (
            await db.execute(
                select(Stage)
                .where(Stage.object_id == object_id, Stage.deleted_at.is_(None))
                .order_by(Stage.seq)
            )
        ).scalars()
    )


async def _stage_step(db: AsyncSession, access: ObjectAccess, stages: list[Stage]) -> CrewStep:
    boss = OrgRole.contractor_admin in access.contractor_roles

    def first(*sts: StageStatus) -> Stage | None:
        return next((s for s in stages if s.status in sts), None)

    if (s := first(StageStatus.frozen)) is not None:
        return CrewStep(
            text=f"По этапу «{s.title}» открыт спор: деньги заморожены до решения эксперта "
            "платформы. Ответьте на вопросы эксперта на странице этапа.",
            link=f"stage:{s.id}",
            act_now=True,
        )
    if (s := first(StageStatus.acceptance)) is not None:
        act = (
            await db.execute(
                select(Act)
                .where(
                    Act.stage_id == s.id,
                    Act.status.in_([ActStatus.draft, ActStatus.sent, ActStatus.signed_contractor]),
                )
                .order_by(Act.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if act is None or act.status in (ActStatus.draft, ActStatus.sent):
            return CrewStep(
                text=(
                    f"Этап «{s.title}» сдан. Сформируйте и подпишите акт кодом из СМС — после "
                    + (
                        "подписи заказчика этап считается принятым, и он оплатит его вам напрямую."
                        if access.obj.work_model == "nadzor"
                        else "подписи заказчика банк переведёт оплату на ваш счёт."
                    )
                    if boss
                    else f"Этап «{s.title}» сдан. Акт подписывает руководитель."
                ),
                link=f"stage:{s.id}",
                act_now=boss,
            )
        return CrewStep(
            text=f"Акт по этапу «{s.title}» у заказчика на подписи. После его подписи "
            + (
                "заказчик оплатит этап напрямую. "
                if access.obj.work_model == "nadzor"
                else "банк переведёт оплату. "
            )
            + "Если заказчик молчит больше 3 рабочих дней, подключится куратор.",
            link=f"stage:{s.id}",
        )
    if (s := first(StageStatus.inspection)) is not None:
        when = await db.scalar(
            select(Inspection.scheduled_at).where(
                Inspection.stage_id == s.id, Inspection.result.is_(None)
            )
        )
        slot = (
            f" Выезд инженера — {_day(when.date())}."
            if when
            else " Платформа назначит выезд инженера."
        )
        return CrewStep(
            text=f"Этап «{s.title}» на проверке технадзора.{slot} Подготовьте открытый доступ "
            "к скрытым работам.",
            link=f"stage:{s.id}",
        )
    if (s := first(StageStatus.in_progress)) is not None:
        end = f" (по плану до {_day(s.planned_end)})" if s.planned_end else ""
        return CrewStep(
            text=f"Идёт этап «{s.title}»{end}. Каждый день — план и фото по чек-листу в "
            "приложении бригады. Закончили — нажмите «Сдать этап».",
            link=f"stage:{s.id}",
            act_now=True,
        )
    if (s := first(StageStatus.ready)) is not None:
        return CrewStep(
            text=f"Деньги на этап «{s.title}» в резерве банка — можно начинать работы. "
            "Прораб нажимает «Начать работы» в приложении бригады.",
            link=f"stage:{s.id}",
            act_now=True,
        )
    if (s := first(StageStatus.funding, StageStatus.planned)) is not None:
        return CrewStep(
            text=f"Ждём, пока заказчик зарезервирует деньги на этап «{s.title}». Без резерва "
            "работы не начинайте: мы пришлём СМС, когда деньги будут в банке.",
            link=f"stage:{s.id}",
        )
    return CrewStep(text="Все этапы сданы. Спасибо за работу! Попросите заказчика оставить отзыв.")


@router.get(
    "/objects/{object_id}/crew-step", response_model=CrewStep, summary="Что сделать бригаде"
)
async def crew_step(object_id: uuid.UUID, current: Auth, db: DbSession) -> CrewStep:
    access = await load_object(db, current, object_id)
    if not (access.contractor_roles or access.is_crew):
        return CrewStep()
    obj = access.obj
    boss = OrgRole.contractor_admin in access.contractor_roles
    editor = access.can_edit_estimates
    step = None
    if obj.work_model == "nadzor":
        from app.modules.nadzor.hints import crew_hint

        hint = await crew_hint(db, obj, await _stages(db, obj.id), boss=boss)
        if hint is not None:
            step = CrewStep(text=hint[0], link=hint[1], act_now=hint[2])
    if step is None:
        step = await _object_step(db, access, obj, boss=boss, editor=editor)
    if access.can_manage_team and obj.status in (
        ObjectStatus.estimating,
        ObjectStatus.contracting,
        ObjectStatus.active,
    ):
        has_foreman = await db.scalar(
            select(ObjectAssignment.id).where(
                ObjectAssignment.object_id == obj.id,
                ObjectAssignment.role == AssignmentRole.foreman,
            )
        )
        if not has_foreman:
            step.team_hint = (
                "Назначьте прораба на объект и отправьте ему ссылку для входа: он будет "
                "снимать фото и вести план дня с телефона."
            )
    return step


async def _object_step(
    db: AsyncSession, access: ObjectAccess, obj: RepairObject, *, boss: bool, editor: bool
) -> CrewStep:
    st = obj.status
    if st in (ObjectStatus.cancelled, ObjectStatus.completed):
        return CrewStep()
    if st in (ObjectStatus.draft, ObjectStatus.survey):
        survey = (
            await db.execute(
                select(ServiceOrder)
                .where(
                    ServiceOrder.object_id == obj.id,
                    ServiceOrder.type == ServiceOrderType.survey,
                    ServiceOrder.status != ServiceOrderStatus.cancelled,
                )
                .order_by(ServiceOrder.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if survey is not None:
            when = f" ({_day(survey.slot_at.date())})" if survey.slot_at else ""
            return CrewStep(
                text=f"Ждём замер{when}: инженер платформы снимет размеры и сделает фото. "
                "После замера вы составите полную смету — мы пришлём СМС."
            )
        return CrewStep(
            text="Заказчик ещё не заказал замер. Можно подготовить предварительную смету, "
            "чтобы он видел порядок цен.",
            link="estimates" if editor else None,
        )
    if st == ObjectStatus.estimating:
        est = (
            await db.execute(
                select(Estimate)
                .where(
                    Estimate.object_id == obj.id,
                    Estimate.type == EstimateType.full,
                    Estimate.deleted_at.is_(None),
                )
                .order_by(Estimate.version.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if est is None or (est.submitted_at is None and not editor):
            return CrewStep(
                text="Замер сделан. Составьте полную смету: добавьте этапы с датами начала и "
                "окончания, затем позиции по этапам — или загрузите смету из Excel."
                if editor
                else "Замер сделан. Полную смету составляет руководитель или сметчик.",
                link="estimates" if editor else None,
                act_now=editor,
            )
        if est.submitted_at is None:
            return CrewStep(
                text="Проверьте полную смету и отправьте её заказчику на утверждение. У каждого "
                "этапа должны быть даты: они попадут в график договора.",
                link=f"estimate:{est.id}",
                act_now=True,
            )
        return CrewStep(
            text="Полная смета у заказчика на утверждении. Мы пришлём СМС, когда он утвердит.",
            link=f"estimate:{est.id}",
        )
    if st in (ObjectStatus.contracting, ObjectStatus.active) and (
        await contracts.approved_full_estimate(db, obj.id) is not None
    ):
        customer_at = await contracts.signed_at(db, obj)
        crew_at = await contracts.contractor_signed_at(db, obj)
        if customer_at is None:
            return CrewStep(
                text="Смета утверждена. Ждём, пока заказчик подпишет договор подряда, затем его "
                "подписываете вы.",
                link="contract",
            )
        if crew_at is None:
            return CrewStep(
                text="Заказчик подписал договор подряда. Прочитайте и подпишите его кодом из СМС "
                "— после этого заказчик зарезервирует деньги на первый этап."
                if boss
                else "Заказчик подписал договор. Теперь его подписывает руководитель.",
                link="contract",
                act_now=boss,
            )
    return await _stage_step(db, access, await _stages(db, obj.id))


# ---------- первые шаги подрядчика ----------


class OnboardingItem(BaseModel):
    key: str
    title: str
    done: bool
    hint: str
    link: str | None = None


class Onboarding(BaseModel):
    org_id: uuid.UUID
    org_name: str
    verified: bool
    items: list[OnboardingItem]
    open_tasks: int


@router.get(
    "/organizations/{org_id}/onboarding",
    response_model=Onboarding,
    summary="Первые шаги подрядчика",
)
async def onboarding(org_id: uuid.UUID, current: Auth, db: DbSession) -> Onboarding:
    org = await db.get(Organization, org_id)
    if org is None or org.deleted_at is not None or org.type != OrgType.contractor:
        raise Problem(404, "not-found", "Организация не найдена")
    if not (current.is_platform_admin or OrgRole.contractor_admin in current.roles_in_org(org.id)):
        raise Problem(403, "forbidden", "Первые шаги видит руководитель подрядчика")
    profile = (
        await db.execute(select(ContractorProfile).where(ContractorProfile.org_id == org.id))
    ).scalar_one_or_none()
    works = await db.scalar(
        select(func.count()).select_from(PortfolioWork).where(PortfolioWork.org_id == org.id)
    )
    prices = await db.scalar(
        select(func.count())
        .select_from(PriceItem)
        .where(PriceItem.org_id == org.id, PriceItem.is_active.is_(True))
    )
    foremen = await db.scalar(
        select(func.count())
        .select_from(OrgMember)
        .where(OrgMember.org_id == org.id, OrgMember.role == OrgRole.foreman)
    )
    profile_link = f"/contractors/{org.id}"
    items = [
        OnboardingItem(
            key="verified",
            title="Проверка платформы",
            done=org.verified_at is not None,
            hint="Менеджер проверяет документы и портфолио. До проверки заказчики не видят "
            "ваш профиль и вы не можете откликаться на заказы.",
        ),
        OnboardingItem(
            key="profile",
            title="Профиль: о себе и виды работ",
            done=bool(profile and profile.about and profile.specializations),
            hint="По видам работ мы показываем вам подходящие заказы. Заказчик читает «о себе» "
            "перед выбором.",
            link=profile_link,
        ),
        OnboardingItem(
            key="portfolio",
            title="Портфолио: выполненные работы с фото",
            done=bool(works),
            hint="Заказчики выбирают по фото, площади, срокам и бюджету прошлых работ.",
            link=profile_link,
        ),
        OnboardingItem(
            key="prices",
            title="Ваши цены на работы",
            done=bool(prices),
            hint="По вашему прайсу заказчик считает стоимость ремонта в дизайн-проекте.",
            link=profile_link,
        ),
        OnboardingItem(
            key="team",
            title="Команда: добавьте прораба",
            done=bool(foremen),
            hint="Прораб снимает фото и ведёт план дня с телефона, без установки приложения.",
            link="/cabinet#team",
        ),
        OnboardingItem(
            key="payouts",
            title="Реквизиты для выплат",
            done=bool(org.bank_partner_id),
            hint="Банк безопасной сделки регистрирует вас как получателя выплат. Передайте "
            "менеджеру ИНН и расчётный счёт — он всё оформит. Без этого оплата по актам не "
            "уйдёт.",
        ),
    ]
    return Onboarding(
        org_id=org.id,
        org_name=org.legal_name,
        verified=org.verified_at is not None,
        items=items,
        open_tasks=await _open_tasks(db, current) if org.verified_at else 0,
    )


async def _open_tasks(db: AsyncSession, current: Auth) -> int:
    """Сколько открытых заказов маркетплейса видит этот исполнитель."""
    from app.modules.market.router import open_tasks  # noqa: PLC0415 — без цикла импортов

    try:
        return len(await open_tasks(current, db))
    except Problem:
        return 0
