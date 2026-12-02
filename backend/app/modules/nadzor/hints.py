"""Подсказки «Ваш следующий шаг» и «Что сделать сейчас» для объектов модели надзора.

В модели надзора нет резерва и договора подряда на платформе: стороны договариваются и
платят напрямую. Платформа говорит, когда этап можно оплачивать, а когда — нет.
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RepairObject, Stage, SupervisionPlan
from app.models.enums import StageStatus


def _first(stages: Sequence[Stage], *sts: StageStatus) -> Stage | None:
    return next((s for s in stages if s.status in sts), None)


async def _plan_paid(db: AsyncSession, obj: RepairObject) -> SupervisionPlan | None:
    plan = (
        await db.execute(select(SupervisionPlan).where(SupervisionPlan.object_id == obj.id))
    ).scalar_one_or_none()
    return plan


async def customer_hint(
    db: AsyncSession, obj: RepairObject, stages: Sequence[Stage]
) -> tuple[str, str | None] | None:
    """(текст, ссылка) для заказчика или None — подойдёт общая подсказка."""
    plan = await _plan_paid(db, obj)
    if plan is None:
        return (
            "Вы выбрали модель «Надзор»: подрядчику платите напрямую, а мы следим за качеством. "
            "Выберите тариф надзора и оплатите его — после этого эксперт приедет на замер.",
            "supervision",
        )
    if plan.status == "new":
        return (
            "Оплатите надзор по выбранному тарифу — после этого эксперт приедет на замер.",
            "supervision",
        )
    if str(obj.status) not in ("contracting", "active"):
        return None
    if obj.contractor_org_id is None:
        return (
            "Смета утверждена. Выберите подрядчика — договор и оплату работ вы оформляете с ним "
            "напрямую.",
            None,
        )
    if (s := _first(stages, StageStatus.accepted)) is not None:
        return (
            f"Этап «{s.title}» принят экспертом и вами — можно оплатить его подрядчику напрямую. "
            "После оплаты отметьте это на странице этапа.",
            f"stage:{s.id}",
        )
    if (s := _first(stages, StageStatus.acceptance)) is not None:
        return (
            f"Этап «{s.title}» ждёт вашей приёмки. Пока вы его не приняли — не платите подрядчику.",
            f"stage:{s.id}",
        )
    if s := _first(stages, StageStatus.in_progress, StageStatus.inspection, StageStatus.ready):
        return (
            f"Идёт этап «{s.title}». Он ещё не принят — не платите подрядчику за него. "
            "Эксперт проверит работу, Мира смотрит фотоотчёты.",
            f"stage:{s.id}",
        )
    if (s := _first(stages, StageStatus.planned)) is not None:
        return (
            f"Откройте этап «{s.title}», когда договоритесь с подрядчиком о начале работ.",
            f"stage:{s.id}",
        )
    return None


async def crew_hint(
    db: AsyncSession, obj: RepairObject, stages: Sequence[Stage], *, boss: bool
) -> tuple[str, str | None, bool] | None:
    """(текст, ссылка, ход за бригадой) или None."""
    if str(obj.status) not in ("contracting", "active"):
        return None
    if (s := _first(stages, StageStatus.accepted)) is not None:
        return (
            f"Этап «{s.title}» принят. Заказчик оплачивает его вам напрямую, по вашему договору.",
            f"stage:{s.id}",
            False,
        )
    if (s := _first(stages, StageStatus.ready)) is not None:
        return (
            f"Этап «{s.title}» открыт — можно начинать работы. Прораб нажимает «Начать работы».",
            f"stage:{s.id}",
            True,
        )
    if _first(stages, StageStatus.acceptance, StageStatus.in_progress, StageStatus.inspection):
        return None  # общие подсказки про сдачу, проверку и акт подходят
    if (s := _first(stages, StageStatus.planned)) is not None:
        plan = await _plan_paid(db, obj)
        if plan is None or plan.status == "new":
            return (
                "Ждём, пока заказчик оплатит надзор: после этого можно открыть этапы.",
                None,
                False,
            )
        return (
            f"Откройте этап «{s.title}», когда договоритесь с заказчиком о начале работ.",
            f"stage:{s.id}",
            boss,
        )
    return None
