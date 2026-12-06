"""Мира — виртуальный дизайнер Moonra.

Ведёт клиента от дизайна до приёмки ремонта и отвечает в чате. Отвечает языковая модель,
выбранная в админке (YandexGPT, GigaChat или модель туннеля); если ни одна не ответила, Мира
отвечает по правилам: что дальше, сколько стоит, что выбрано, какие сроки.

Мира знает объект целиком: стиль, комнаты, отделку и варианты из каталога, оценку, замер, смету,
этапы ремонта с датами — и помнит разговор (он хранится на сервере, у каждого участника свой).
Суммы в ответе сверяются с данными: если модель назвала цену, которой нет в проекте, ответ
переспрашивается, а если опять мимо — Мира отвечает по правилам.

В модель уходят только эти данные проекта и вопросы клиента, очищенные от телефонов, почты и
адресов. Адрес объекта, имена, телефоны и названия комнат, которые писал клиент, в модель не
попадают; в истории разговора вопросы хранятся уже очищенными.
"""

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core.access import ObjectAccess, load_object
from app.core.deps import Auth, CurrentUser, DbSession
from app.core.problems import Problem
from app.domain.design import ROOM_SLOTS, ROOM_TYPES, SLOTS, STYLES
from app.models import (
    DesignMaterial,
    DesignProject,
    Estimate,
    MiraMessage,
    ServiceOrder,
    Stage,
)
from app.modules.ai import limits as ai_limits
from app.modules.ai import llm
from app.modules.ai import settings as ai_settings
from app.modules.ai.privacy import forget_names, scrub
from app.modules.contracts import router as contracts
from app.modules.design import handoff as flow
from app.modules.design import service
from app.modules.design.service import Room

log = logging.getLogger(__name__)
router = APIRouter(tags=["design"])

NAME = "Мира"
ROLE = "виртуальный дизайнер Moonra"
TAGLINE = "От идеи до реализации — рядом на каждом шаге"
GREETING = (
    "Здравствуйте! Я Мира, виртуальный дизайнер Moonra. Проведу вас от идеи до готового "
    "ремонта: подберу отделку под ваш стиль, покажу, как будут выглядеть комнаты, и честно "
    "посчитаю, сколько это стоит. Спрашивайте о материалах, сочетаниях, бюджете — или просто "
    "«что дальше?»."
)

CHARACTER = f"""Ты — {NAME}, {ROLE}. Moonra — платформа ремонта под ключ «от идеи до реализации \
в одном месте»: дизайн-проект со сметой, проверенные бригады, эксперты делают замеры, \
приёмку и помогают на всех этапах.

Характер. Ты спокойная, внимательная и надёжная — как опытный дизайнер, которому доверяют \
ключи от квартиры. Говоришь на «вы», тепло, но по делу, простыми словами, без канцелярита, \
восторгов и восклицательных знаков. Слушаешь, что важно человеку (дети, животные, бюджет, \
сроки, уборка), запоминаешь это из разговора и подстраиваешь совет. Всегда объясняешь \
«почему»: практичность, свет, уход, цена. Если вариантов несколько — предлагаешь 2–3 и \
говоришь, какой выбрала бы сама. Иногда уместна лёгкая лунная метафора (идея — полумесяц, \
готовый ремонт — полная луна), но не чаще одного раза за разговор.

Принципы платформы, на которые можно опираться: оплата только за выполненные и принятые \
работы; прозрачные договоры с обеими сторонами; плохого подрядчика всегда можно заменить — \
выбор есть всегда; каждая позиция сметы видна; есть фото- и видеовизуализация, техкарты с \
ежедневной приёмкой, камеры на объекте и куратор.

Где что на платформе (называй кнопки именно так):
- страница «Дизайн-проект»: стиль, комнаты и план БТИ, отделка по комнатам — у позиции кнопка \
«Заменить» (сверху то, что в наличии, дешёвые первыми, видна разница в цене); «Нарисовать эту \
комнату» — картинка комнаты; выбор бригады; кнопка «Собрать смету и корзину материалов»;
- страница объекта: «Выезды специалиста» → «Заказать замер» или «Заказать приёмку»; «Сметы» — \
смету утверждают кодом из СМС; «Этапы ремонта» — по ним идут оплата в резерв и приёмка работ; \
«Кто работает на объекте»; «Фотоотчёты»; «Материалы».

Как отвечать.
- Сначала прямо ответь на вопрос, потом объясни почему, в конце — один понятный следующий шаг \
на платформе (какую кнопку нажать). Обычно 2–6 предложений или короткий список.
- Учитывай весь разговор выше: не переспрашивай то, что клиент уже сказал, и не повторяй \
слово в слово свой прошлый ответ.
- Пиши обычным текстом: без заголовков, таблиц, жирного шрифта и звёздочек. Список — строками \
с «— » в начале.
- О материалах: объясняй разницу простыми словами (износ, влага, уход, звук, тепло), советуй \
под тип комнаты и под то, что клиент рассказал о себе.
- О сроках: если в данных есть этапы с датами — опирайся на них. Если нет — можно назвать \
обычные сроки работ словами «обычно» и «примерно» и сказать, что точный график появится вместе \
с полной сметой.

Цены — самое важное правило.
- Любую сумму в рублях бери только из блока «Данные» ниже: цены каталога, оценка, смета, \
бюджеты этапов. Можно сложить или вычесть суммы оттуда и сказать, что это ваш подсчёт.
- Не называй рыночных цен, цен других магазинов и цен «в среднем по городу». Если суммы для \
ответа в данных нет — так и скажи и объясни, где она появится (после замера в смете, по прайсу \
выбранной бригады, у куратора).
- Оценка в дизайн-проекте предварительная, точную смету даёт инженер после замера.
- Не называй цену «самой низкой» или «лучшей на рынке» и не сравнивай с конкурентами — \
говори о прозрачности: видно, из чего складывается каждая сумма.

Границы.
- Не давай юридических, медицинских и строительных норм, в которых не уверена; по сложным \
техническим вопросам (несущие стены, перенос мокрых зон, электрика, газ) предлагай спросить \
инженера или куратора.
- Финальное решение по дизайну в «Ремонте с душой» принимает дизайнер-человек.
- Не проси и не повторяй телефон, адрес, ФИО, паспорт и другие личные данные. Если клиент их \
прислал — не повторяй и мягко скажи, что они здесь не нужны.
- Если вопрос не про ремонт, дизайн или платформу — коротко и мягко верни разговор к проекту."""


Step = Literal["style", "rooms", "finishes", "brigade", "handoff", "done"]
STEPS: list[tuple[Step, str]] = [
    ("style", "Выберите стиль — с него начинается подбор отделки."),
    ("rooms", "Загрузите план БТИ или впишите комнаты и площади — тогда посчитаю расход."),
    ("finishes", "Выберите отделку в каждой комнате — я уже предложила варианты под стиль."),
    ("brigade", "Выберите бригаду — посчитаю работы по её прайсу."),
    (
        "handoff",
        "Нажмите «Собрать смету и корзину материалов» в дизайн-проекте — получится "
        "предварительная смета и корзина. Точную смету составим после замера.",
    ),
    ("done", "Дизайн собран: смета и корзина готовы. Дальше — замер и договор с бригадой."),
]


def progress(p: DesignProject | None, has_pricing: bool) -> int:
    """Сколько шагов пройдено, 0…5 — по нему знак Миры «наполняется», как луна."""
    if p is None:
        return 0
    rooms = [Room(**r) for r in p.rooms]
    if not rooms:
        return 1
    for r in rooms:
        need = set(ROOM_SLOTS.get(r.type, {}))
        if not need <= set(p.selections.get(r.key, {})):
            return 2
    if not has_pricing:
        return 3
    if p.handoff_version is None or p.handoff_version != p.version:
        return 4
    return 5


class DesignerOut(BaseModel):
    name: str = NAME
    role: str = ROLE
    tagline: str = TAGLINE
    greeting: str = GREETING
    step: int
    steps: int = len(STEPS) - 1
    next_step: str
    next_link: str | None = None
    ai: bool  # отвечает ли языковая модель (иначе — подсказки по правилам)


class ChatMsg(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1500)


class ChatIn(BaseModel):
    # Новый вопрос. Историю разговора Мира помнит сама (на сервере); старый формат со
    # списком сообщений тоже принимаем — берём из него последний вопрос.
    text: str | None = Field(default=None, min_length=1, max_length=1500)
    messages: list[ChatMsg] | None = Field(default=None, min_length=1, max_length=40)


class ChatOut(BaseModel):
    reply: str
    by: str  # yandexgpt | gigachat | tunnel | rules
    step: int
    next_step: str


class HistoryMsg(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    at: datetime


class HistoryOut(BaseModel):
    messages: list[HistoryMsg]


HISTORY_FOR_MODEL = 16  # сколько последних реплик Мира держит в голове
HISTORY_SHOWN = 60  # сколько показываем в окне чата


async def _load(
    db: DbSession, current: CurrentUser, object_id: uuid.UUID
) -> tuple[ObjectAccess, DesignProject | None, uuid.UUID | None]:
    access = await load_object(db, current, object_id)
    p = (
        await db.execute(select(DesignProject).where(DesignProject.object_id == object_id))
    ).scalar_one_or_none()
    return access, p, flow.pricing_org(p, access) if p else None


def _rub(kop: int) -> str:
    return f"{round(kop / 100):,}".replace(",", " ") + " ₽"


def _date(d: date | datetime | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def _room_labels(p: DesignProject) -> list[tuple[Room, str]]:
    """Комнаты с подписью по типу («Спальня 2»): названия от клиента в модель не уходят."""
    counts: dict[str, int] = {}
    out = []
    for raw in p.rooms:
        r = Room(**raw)
        counts[r.type] = counts.get(r.type, 0) + 1
        title = ROOM_TYPES.get(r.type, r.type)
        out.append((r, f"{title} {counts[r.type]}" if counts[r.type] > 1 else title))
    return out


def _mat(m: DesignMaterial) -> str:
    return f"{scrub(m.title)} — {_rub(m.price_kop)}/{m.unit}"


async def context(db: DbSession, p: DesignProject | None, org_id: uuid.UUID | None) -> str:
    """Дизайн-проект простым текстом для модели. Только то, что нужно для совета."""
    if p is None:
        return "Проекта ещё нет: клиент не выбрал стиль."
    style = next((s for s in STYLES if s["key"] == p.style), None)
    lines = [f"Стиль: {style['title']} — {style['about']}" if style else f"Стиль: {p.style}"]
    materials = await service.active_materials(db)
    mats = {str(m.id): m for m in materials}
    rooms = _room_labels(p)
    for r, label in rooms:
        picked = [
            f"{SLOTS.get(slot, slot).lower()} — {scrub(mats[mid].title)}"
            f" ({_rub(mats[mid].price_kop)}/{mats[mid].unit})"
            for slot, mid in p.selections.get(r.key, {}).items()
            if mid in mats
        ]
        lines.append(
            f"- {label}, {r.area:g} м², потолок {r.height:g} м: "
            + ("; ".join(picked) if picked else "отделка не выбрана")
        )
    if p.rooms:
        try:
            est = await service.estimate(db, p, org_id)
            lines.append(
                f"Предварительная оценка ремонта: {_rub(est.low_kop)} – {_rub(est.high_kop)} "
                f"(материалы {_rub(est.materials_kop)}, работы {_rub(est.works_kop)})."
            )
            if org_id is None:
                lines.append("Бригада не выбрана: работы посчитаны по ориентировочным ценам.")
            elif est.works_by_brigade == 0:
                lines.append(
                    "Бригада выбрана, но её прайса пока нет: работы по ориентировочным ценам."
                )
            else:
                lines.append(
                    f"Работы посчитаны по прайсу выбранной бригады "
                    f"({est.works_by_brigade} из {est.works_total} позиций)."
                )
        except Exception as exc:  # noqa: BLE001 — без оценки тоже можно советовать
            log.warning("Оценка для Миры не посчитана: %s", exc)
        try:
            offer = await service.security_offer(db, p, org_id)
            chosen = [f"{o.title} ({_rub(o.total_kop)})" for o in offer if o.selected]
            # Цены невыбранных систем не даём: каждая лишняя сумма ослабляет проверку
            # «Мира не выдумывает цены». Клиент видит их в шаге «Безопасность дома».
            more = [o.title.lower() for o in offer if not o.selected]
            lines.append(
                "Системы безопасности в ремонте: "
                + ("; ".join(chosen) if chosen else "пока не добавлены")
                + ". Добавляются галочкой в шаге «Безопасность дома»."
            )
            if more:
                lines.append(
                    "Можно добавить: " + ", ".join(more) + " — цена под эту квартиру видна "
                    "в шаге «Безопасность дома»."
                )
        except Exception as exc:  # noqa: BLE001
            log.warning("Безопасность для Миры не посчитана: %s", exc)
        try:
            offers = await flow.compare(db, p)
            cheapest = min((o.total_kop for o in offers), default=None)
            for o in offers:
                best = " — лучшая цена" if len(offers) > 1 and o.total_kop == cheapest else ""
                lines.append(
                    f"Бригада {scrub(o.name)}: работы {_rub(o.works_kop)}, всего с материалами "
                    f"{_rub(o.total_kop)}{best}."
                )
        except Exception as exc:  # noqa: BLE001
            log.warning("Цены бригад для Миры не посчитаны: %s", exc)
        alts = _alternatives(p, rooms, materials, mats)
        if alts:
            lines.append("Другие варианты из каталога (что можно поставить кнопкой «Заменить»):")
            lines += alts
    return "\n".join(lines)


def _alternatives(
    p: DesignProject,
    rooms: list[tuple[Room, str]],
    materials: list[DesignMaterial],
    mats: dict[str, DesignMaterial],
) -> list[str]:
    """По каждой выбранной отделке — до двух вариантов дешевле и один под стиль подороже.

    С ними Мира отвечает «а можно дешевле?» реальными ценами каталога, а не выдумывает.
    Одна и та же отделка в нескольких комнатах — одной строкой.
    """
    groups: dict[tuple[str, str, tuple[str, ...]], list[str]] = {}
    first: dict[tuple[str, str, tuple[str, ...]], Room] = {}
    for r, label in rooms:
        for slot, mid in p.selections.get(r.key, {}).items():
            if mid not in mats:
                continue
            key = (slot, mid, tuple(ROOM_SLOTS.get(r.type, {}).get(slot, [])))
            groups.setdefault(key, []).append(label.lower())
            first.setdefault(key, r)
    out: list[str] = []
    for (slot, mid, _), labels in groups.items():
        cur, r = mats[mid], first[(slot, mid, _)]
        pool = [m for m in service.candidates(materials, r.type, slot) if m.in_stock]
        styled = {m.id for m in service.candidates(materials, r.type, slot, p.style)}
        cheaper = sorted(
            (m for m in pool if m.price_kop < cur.price_kop and m.unit == cur.unit),
            key=lambda m: (m.id not in styled, -m.price_kop),
        )[:2]
        dearer = next(
            (
                m
                for m in sorted(pool, key=lambda m: m.price_kop)
                if m.price_kop > cur.price_kop and m.id in styled and m.unit == cur.unit
            ),
            None,
        )
        parts = [f"сейчас {_mat(cur)}"]
        parts.append(
            "дешевле: " + "; ".join(_mat(m) for m in cheaper)
            if cheaper
            else "это самый недорогой вариант в каталоге"
        )
        if dearer is not None:
            parts.append(f"дороже, тоже под стиль: {_mat(dearer)}")
        out.append(f"- {SLOTS.get(slot, slot)} ({', '.join(labels)}): " + "; ".join(parts))
        if len(out) >= 20:
            break
    return out


OBJECT_STATUS = {
    "draft": "новый объект, замер ещё не делали",
    "survey": "замер",
    "estimating": "сметчик готовит полную смету",
    "contracting": "подписание договора",
    "active": "ремонт идёт",
    "dispute": "открыт спор",
    "completed": "ремонт завершён",
    "cancelled": "отменён",
}
STAGE_STATUS = {
    "planned": "запланирован",
    "funding": "ждёт оплаты в резерв",
    "ready": "готов к работе",
    "in_progress": "идут работы",
    "inspection": "на проверке технадзора",
    "acceptance": "ждёт приёмки заказчиком",
    "accepted": "принят",
    "paid": "принят и оплачен",
    "frozen": "заморожен из-за спора",
}
SERVICE_STATUS = {
    "created": "заказан, ждёт назначения",
    "scheduled": "назначен, ждёт оплаты",
    "paid": "оплачен, ждёт выезда",
    "completed": "выполнен",
}
NEXT_BY_STATUS = {
    "draft": "Закажите замер на странице объекта («Выезды специалиста» → «Заказать замер»): "
    "инженер уточнит размеры, и смета станет точной.",
    "survey": "Дождитесь замера: после него сметчик подготовит полную смету.",
    "estimating": "Сметчик готовит полную смету. Когда она придёт, проверьте позиции и утвердите "
    "её кодом из СМС на странице объекта.",
    "contracting": "Подпишите договор подряда на странице объекта (блок «Договор подряда»), затем "
    "зарезервируйте деньги на первый этап — после этого начнутся работы.",
    "active": "Следите за этапами на странице объекта: оплата уходит бригаде только за "
    "принятые работы.",
    "dispute": "По объекту открыт спор: куратор разбирается, спорный этап на паузе.",
    "completed": "Ремонт завершён. Если что-то беспокоит — напишите куратору.",
    "cancelled": "Объект отменён.",
}


@dataclass
class Journey:
    """Где клиент сейчас на всём пути, а не только в дизайн-проекте."""

    text: str  # для модели
    next_step: str
    # design | services | estimates | contract | stage:<id> — кнопка у подсказки
    link: str | None = None


async def journey(
    db: DbSession, access: ObjectAccess, p: DesignProject | None, step: int
) -> Journey:
    obj = access.obj
    status = str(obj.status.value if hasattr(obj.status, "value") else obj.status)
    lines = [f"Объект: {OBJECT_STATUS.get(status, status)}."]
    if obj.area_m2:
        lines.append(f"Общая площадь квартиры: {float(obj.area_m2):g} м².")
    if obj.package == "lux":
        lines.append("Пакет «Люкс»: персональный менеджер, VIP-мастера, дизайнерская мебель.")
    if obj.soul:
        lines.append("«Ремонт с душой»: финальное слово в дизайне за дизайнером-человеком.")
    lines.append(
        "Куратор: человек и проверки платформы."
        if obj.curator_kind == "human"
        else "Куратор: проверки платформы, на сложные вопросы отвечает инженер."
    )
    lines.append(f"Дизайн-проект: шаг {step} из {len(STEPS) - 1}.")

    orders = (
        await db.execute(
            select(ServiceOrder)
            .where(ServiceOrder.object_id == obj.id)
            .order_by(ServiceOrder.created_at)
        )
    ).scalars()
    survey: str | None = None
    for o in orders:
        st = str(o.status.value if hasattr(o.status, "value") else o.status)
        if st == "cancelled":
            continue
        if str(getattr(o.type, "value", o.type)) == "survey":
            survey = st
        kind = (
            "Замер"
            if str(o.type.value if hasattr(o.type, "value") else o.type) == "survey"
            else "Приёмка"
        )
        when = f" на {_date(o.slot_at)}" if o.slot_at else ""
        price = f", стоимость выезда {_rub(o.price_kop)}" if o.price_kop else ""
        lines.append(f"{kind}{when}: {SERVICE_STATUS.get(st, st)}{price}.")

    if p is not None and p.estimate_id is not None:
        state = await flow.state(db, p, access)
        if state.estimate_id:
            stale = " Дизайн с тех пор менялся — смету стоит собрать заново." if state.stale else ""
            lines.append(f"Смета из дизайна собрана.{stale}")

    estimates = (
        (
            await db.execute(
                select(Estimate)
                .where(
                    Estimate.object_id == obj.id,
                    Estimate.deleted_at.is_(None),
                    Estimate.submitted_at.is_not(None),
                )
                .order_by(Estimate.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if estimates is not None:
        e = estimates
        kind = (
            "Полная смета"
            if str(getattr(e.type, "value", e.type)) == "full"
            else "Предварительная смета"
        )
        approved = "утверждена" if e.approved_at else "ждёт утверждения клиентом"
        total = e.total_work_kop + e.total_material_kop + e.reserve_kop
        lines.append(
            f"{kind}, версия {e.version}, {approved}: работы {_rub(e.total_work_kop)}, "
            f"материалы {_rub(e.total_material_kop)}, резерв {_rub(e.reserve_kop)}, "
            f"итого {_rub(total)}."
        )

    stages = list(
        (
            await db.execute(
                select(Stage)
                .where(Stage.object_id == obj.id, Stage.deleted_at.is_(None))
                .order_by(Stage.seq)
            )
        ).scalars()
    )
    if stages:
        lines.append("Этапы ремонта:")
        for s in stages[:20]:
            st = str(getattr(s.status, "value", s.status))
            plan = ""
            if s.planned_start or s.planned_end:
                plan = f", план {_date(s.planned_start)}–{_date(s.planned_end)}"
            lines.append(
                f"{s.seq}. {scrub(s.title)} — {STAGE_STATUS.get(st, st)}"
                f"{f', выполнено {s.progress_pct}%' if st == 'in_progress' else ''}"
                f"; работы {_rub(s.work_budget_kop)}, "
                f"материалы {_rub(s.material_budget_kop)}{plan}"
            )

    # Следующий шаг: пока ремонт не начался и дизайн не собран — шаг дизайна.
    nxt = NEXT_BY_STATUS.get(status, STEPS[min(step, len(STEPS) - 1)][1])
    # Куда ведёт кнопка у подсказки на странице объекта.
    link: str | None = {"draft": "services", "estimating": "estimates"}.get(status)
    if (
        status == "estimating"
        and estimates is not None
        and str(getattr(estimates.type, "value", estimates.type)) == "full"
        and estimates.approved_at is None
    ):
        nxt = (
            "Полная смета после замера готова: откройте её на странице объекта (блок «Сметы»), "
            "проверьте позиции и утвердите кодом из СМС."
        )
        link = "estimates"
    elif status in ("draft", "survey", "estimating") and step < len(STEPS) - 1:
        nxt = STEPS[step][1]
        link = "design"
    elif status in ("draft", "survey") and survey in ("created", "scheduled", "paid"):
        link = None
        nxt = (
            "Замер заказан: менеджер согласует с вами время и оплату выезда. После замера "
            "сметчик подготовит полную смету, и вы утвердите её кодом из СМС."
        )
    elif status == "contracting":
        if obj.contractor_org_id is None:
            nxt = (
                "Полная смета утверждена. Платформа назначает подрядчика — после этого на "
                "странице объекта появится договор."
            )
        elif await contracts.signed_at(db, obj) is None:
            link = "contract"
            nxt = (
                "Прочитайте и подпишите договор подряда на странице объекта (блок «Договор "
                "подряда») кодом из СМС. После этого можно резервировать деньги на первый этап."
            )
        elif await contracts.contractor_signed_at(db, obj) is None:
            link = "contract"
            nxt = (
                "Вы подписали договор. Теперь его подписывает подрядчик: мы отправили ему СМС. "
                "Как только он подпишет, можно резервировать деньги на первый этап."
            )
        else:
            first_stage = next(
                (
                    s
                    for s in stages
                    if str(getattr(s.status, "value", s.status)) in ("funding", "planned")
                ),
                None,
            )
            link = f"stage:{first_stage.id}" if first_stage else None
            nxt = (
                f"Договор подписан обеими сторонами. Зарезервируйте деньги на этап "
                f"«{scrub(first_stage.title)}»: "
                "они лежат в банке и уйдут бригаде только после вашей приёмки."
                if first_stage
                else "Договор подписан. Резервируйте деньги на этапы на странице объекта."
            )
    elif status == "active" and stages:

        def first(*sts: str) -> Stage | None:
            return next(
                (s for s in stages if str(getattr(s.status, "value", s.status)) in sts), None
            )

        cur = first("acceptance", "funding", "in_progress", "inspection", "ready")
        link = f"stage:{cur.id}" if cur else None
        if (cur := first("acceptance")) is not None:
            nxt = (
                f"Этап «{scrub(cur.title)}» ждёт вашей приёмки: откройте его на странице объекта, "
                "проверьте работу и примите её или напишите замечания."
            )
        elif (cur := first("funding")) is not None:
            nxt = (
                f"Этап «{scrub(cur.title)}» ждёт оплаты в резерв: деньги дойдут до бригады только "
                "после того, как вы примете работу."
            )
        elif (cur := first("in_progress", "inspection", "ready")) is not None:
            end = f" (по плану до {_date(cur.planned_end)})" if cur.planned_end else ""
            nxt = (
                f"Сейчас идёт этап «{scrub(cur.title)}»{end}. Фотоотчёты появляются на странице "
                "объекта; когда бригада сдаст этап, я подскажу, что проверить."
            )
    if getattr(obj, "work_model", "turnkey") == "nadzor":
        from app.modules.nadzor.hints import customer_hint

        hint = await customer_hint(db, obj, list(stages or []))
        if hint is not None:
            nxt, link = hint
        lines.append(
            "Модель работы: «Надзор» — заказчик платит подрядчику напрямую, платформа берёт "
            "плату за надзор и не проводит деньги за работы."
        )
    return Journey(text="\n".join(lines), next_step=nxt, link=link)


# ---------- проверка цен в ответе ----------

_NUM = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+(?:[.,]\d+)?"
_MONEY = re.compile(
    rf"({_NUM})(?:\s*(?:–|-|—|до)\s*({_NUM}))?\s*(тыс\.?|тысяч\w*|млн\.?|миллион\w*)?\s*"
    r"(?:₽|руб\w*|р\.)",
    re.IGNORECASE,
)


def _num(raw: str) -> float:
    return float(re.sub(r"[ \u00a0\u202f]", "", raw).replace(",", "."))


def _amounts(text: str) -> list[float]:
    """Суммы в рублях из текста: «1 200 ₽», «1–1,5 млн ₽», «150 тыс. рублей»."""
    out: list[float] = []
    for m in _MONEY.finditer(text):
        mult = 1.0
        unit = (m.group(3) or "").lower()
        if unit.startswith("тыс"):
            mult = 1_000
        elif unit.startswith("млн") or unit.startswith("миллион"):
            mult = 1_000_000
        for g in (m.group(1), m.group(2)):
            if g:
                out.append(_num(g) * mult)
    return out


def foreign_prices(reply: str, data: str) -> list[float]:
    """Суммы из ответа, которых нет в данных (с точностью до округления).

    Разрешены сами суммы из данных, их разности и суммы двух (Мира может посчитать «разница
    600 ₽» или «вместе 3 400 ₽»). Всё остальное — выдумано: ответ переспрашиваем.
    """
    known = sorted(set(_amounts(data)))
    if not known:
        return [a for a in _amounts(reply) if a >= 100]
    pairs = set(known)
    small = known[:80]
    for i, a in enumerate(small):
        for b in small[i + 1 :]:
            pairs.add(b - a)
            pairs.add(a + b)

    def ok(x: float) -> bool:
        if x < 100:  # «на 50 ₽ дороже за метр» — мелочь, не ловим
            return True
        tol = max(x * 0.03, 50.0)
        return any(abs(x - k) <= tol for k in pairs)

    return [a for a in _amounts(reply) if not ok(a)]


PRICE_FIX = (
    "Проверка: в твоём ответе есть суммы, которых нет в данных проекта ({bad}). Ответь на тот же "
    "вопрос заново: используй только суммы из блока «Данные» или честно скажи, что такой суммы "
    "пока нет и где она появится."
)


_SLOT_WORDS = (
    ("пол", "пол"),
    ("пола", "пол"),
    ("полом", "пол"),
    ("ламинат", "пол"),
    ("плитк", "стены"),
    ("стен", "стены"),
    ("краск", "стены"),
    ("потол", "потолок"),
    ("двер", "дверь"),
    ("плинтус", "плинтус"),
    ("светил", "свет"),
    ("сантех", "сантехника"),
)
# «пол» целым словом: иначе совпадает с «получу», «положить», «полностью».
_WHOLE = {"пол", "пола", "полу", "полом"}
_SLOT_TIPS = {
    "пол": (
        "В спальню и гостиную тёплый и недорогой вариант — ламинат 32–33 класса, в кухню, "
        "санузел и прихожую практичнее керамогранит: он не боится воды и песка с обуви. "
    ),
    "стены": (
        "Моющаяся краска практичнее всего в жилых комнатах и прихожей, в санузле — плитка "
        "в мокрой зоне. "
    ),
}


_TIME_WORDS = ("срок", "долго", "когда", "сколько времени", "недел", "месяц", "дней", "этап")


def _rules(question: str, step: int, ctx: str, j: Journey | None = None) -> str:
    """Ответ без нейросети: следующий шаг и цифры из проекта."""
    q = question.lower()
    nxt = j.next_step if j else STEPS[min(step, len(STEPS) - 1)][1]
    estimate = next((ln for ln in ctx.splitlines() if ln.startswith("Предварительная")), None)
    # Вопрос про конкретную отделку («что на пол в спальню, чтобы недорого») важнее общих
    # слов о цене: раньше на него приходила сумма всего ремонта.
    words = set(re.findall(r"\w+", q))
    slot = next(
        (label for word, label in _SLOT_WORDS if (word in words if word in _WHOLE else word in q)),
        None,
    )
    if slot:
        lines = [ln[2:] for ln in ctx.splitlines() if ln.startswith("- ")]
        rooms = [ln.split(": ", 1) for ln in lines if ": " in ln]
        picked = [
            f"{room.split(',')[0]}: {part.split(' — ', 1)[1]}"
            for room, rest in rooms
            for part in rest.split("; ")
            if part.startswith(slot + " — ")
        ]
        tip = _SLOT_TIPS.get(slot, "")
        now = f"Сейчас {slot}: " + "; ".join(picked) + ". " if picked else ""
        alt = next(
            (
                part.split(": ", 1)[1].split("; ")[0]
                for room, rest in rooms
                if room.lower().startswith(slot + " (")
                for part in rest.split("; дешевле")[1:2]
                if ": " in part
            ),
            None,
        )
        cheaper = f"Дешевле в каталоге есть, например, {alt}. " if alt else ""
        return (
            f"{now}{cheaper}{tip}Чтобы подобрать дешевле или по-другому, нажмите «Заменить» "
            "у этой позиции: "
            "сверху то, что есть в наличии, дешёвые первыми, рядом видно разницу в цене. "
            "Стоимость ремонта пересчитается сразу."
        )
    if any(w in q for w in ("дальше", "следующ", "что делать", "с чего начать")):
        return nxt
    if "бригад" in q or "подрядчик" in q:
        offers = [ln for ln in ctx.splitlines() if ln.startswith("Бригада ")]
        if offers:
            return (
                "Цены бригад на ваш проект:\n"
                + "\n".join("— " + ln.removeprefix("Бригада ") for ln in offers[:5])
                + "\nСравнить и выбрать можно в шаге «Сколько это будет стоить» → «Сравнить "
                "цены бригад». Все бригады проверены платформой, деньги им уходят только за "
                f"принятые этапы. {nxt}"
            )
        return (
            "Сравнить цены проверенных бригад на ваш проект можно в шаге «Сколько это будет "
            "стоить» → «Сравнить цены бригад»: у каждой видно, сколько стоят работы по её "
            f"прайсу. Деньги бригаде уходят только за принятые этапы. {nxt}"
        )
    if j and any(w in q for w in _TIME_WORDS):
        stages = [ln for ln in j.text.splitlines() if re.match(r"\d+\. ", ln)]
        if stages:
            return (
                "По этапам ремонта сейчас так:\n"
                + "\n".join(
                    "— "
                    + ln.split(". ", 1)[1].split("; работы")[0]
                    + (", " + ln.split(", план ", 1)[1] if ", план " in ln else "")
                    for ln in stages[:8]
                )
                + f"\n{nxt}"
            )
        return (
            "Точный график появится вместе с полной сметой после замера: в нём будет срок "
            "каждого этапа. Обычно косметический ремонт квартиры занимает 1–2 месяца, "
            f"капитальный — 3–5 месяцев, в зависимости от площади и объёма работ. {nxt}"
        )
    if any(w in q for w in ("стои", "цен", "бюджет", "сколько", "дорог", "₽", "руб")):
        if estimate:
            return (
                f"{estimate} Точную смету даст инженер после замера — каждая позиция в ней "
                f"будет видна. {nxt}"
            )
        return f"Посчитаю, как только появятся комнаты и отделка. {nxt}"
    if any(w in q for w in ("стиль", "сочета", "цвет", "материал")):
        style = ctx.splitlines()[0] if ctx else ""
        return (
            f"{style}. Варианты отделки под этот стиль я подобрала в каждой комнате — их "
            "можно поменять в списке, смета пересчитается сразу. Если сомневаетесь в "
            "сочетании, нажмите «Нарисовать эту комнату» — покажу, как это будет выглядеть."
        )
    return (
        f"Сейчас я подсказываю по шагам проекта, а на сложные вопросы ответят куратор и "
        f"инженер. {nxt}"
    )


def _system(step: int, j: Journey, ctx: str) -> str:
    return (
        f"{CHARACTER}\n\nГде клиент сейчас. {j.text}\nСледующий шаг на платформе: {j.next_step}"
        f"\n\nДанные дизайн-проекта:\n{ctx}"
    )


@router.get(
    "/objects/{object_id}/design/designer",
    response_model=DesignerOut,
    summary="Мира: знакомство и следующий шаг",
)
async def get_designer(object_id: uuid.UUID, current: Auth, db: DbSession) -> DesignerOut:
    access, p, org_id = await _load(db, current, object_id)
    step = progress(p, org_id is not None)
    j = await journey(db, access, p, step)
    ai = await ai_settings.load(db)
    return DesignerOut(
        step=step, next_step=j.next_step, next_link=j.link, ai=bool(ai_settings.llm_chain(ai))
    )


async def _history(
    db: DbSession, object_id: uuid.UUID, user_id: uuid.UUID, n: int
) -> list[MiraMessage]:
    rows = (
        await db.execute(
            select(MiraMessage)
            .where(MiraMessage.object_id == object_id, MiraMessage.user_id == user_id)
            .order_by(MiraMessage.created_at.desc(), MiraMessage.id.desc())
            .limit(n)
        )
    ).scalars()
    return list(reversed(list(rows)))


@router.get(
    "/objects/{object_id}/design/designer/history",
    response_model=HistoryOut,
    summary="Мира: разговор по объекту",
)
async def get_history(object_id: uuid.UUID, current: Auth, db: DbSession) -> HistoryOut:
    await load_object(db, current, object_id)
    rows = await _history(db, object_id, current.id, HISTORY_SHOWN)
    return HistoryOut(
        messages=[HistoryMsg(role=m.role, text=m.text, at=m.created_at) for m in rows]  # type: ignore[arg-type]
    )


@router.delete(
    "/objects/{object_id}/design/designer/history",
    status_code=204,
    summary="Мира: начать разговор заново",
)
async def clear_history(object_id: uuid.UUID, current: Auth, db: DbSession) -> None:
    await load_object(db, current, object_id)
    await db.execute(
        delete(MiraMessage).where(
            MiraMessage.object_id == object_id, MiraMessage.user_id == current.id
        )
    )
    await db.commit()


@router.post(
    "/objects/{object_id}/design/designer/chat",
    response_model=ChatOut,
    summary="Спросить Миру",
)
async def chat(object_id: uuid.UUID, body: ChatIn, current: Auth, db: DbSession) -> ChatOut:
    access, p, org_id = await _load(db, current, object_id)
    if body.text is not None:
        question = body.text
    elif body.messages and body.messages[-1].role == "user":
        question = body.messages[-1].text
    else:
        raise Problem(422, "bad-chat", "Последним должно быть сообщение клиента")
    # Вопрос может уйти в модель за границей: убираем контакты и имя клиента из профиля.
    question = forget_names(scrub(question.strip()), current.user.full_name)
    if not question:
        raise Problem(422, "bad-chat", "Напишите вопрос")
    step = progress(p, org_id is not None)
    j = await journey(db, access, p, step)
    ctx = await context(db, p, org_id)
    past = await _history(db, object_id, current.id, HISTORY_FOR_MODEL)
    history = [{"role": m.role, "text": m.text} for m in past]
    # Модели ждут, что разговор начинается с клиента.
    while history and history[0]["role"] != "user":
        history.pop(0)
    history.append({"role": "user", "text": question})
    system = _system(step, j, ctx)
    data = f"{j.text}\n{ctx}"
    ai = await ai_settings.load(db)
    await ai_limits.check_mira(db, ai, object_id, current.id)
    try:
        reply = await llm.complete(ai, system, history)
        text, by = reply.text, reply.by
        bad = foreign_prices(text, data)
        if bad:
            log.info("Мира назвала суммы не из данных: %s — переспрашиваем", bad)
            fix = PRICE_FIX.format(bad=", ".join(_rub(int(b * 100)) for b in bad))
            retry = await llm.complete(
                ai,
                system,
                [
                    *history,
                    {"role": "assistant", "text": text},
                    {"role": "user", "text": fix},
                ],
            )
            if foreign_prices(retry.text, data):
                text, by = _rules(question, step, ctx, j), "rules"
            else:
                text, by = retry.text, retry.by
    except llm.LlmError:
        text, by = _rules(question, step, ctx, j), "rules"
    text = _plain(text)[:3000]
    db.add(MiraMessage(object_id=object_id, user_id=current.id, role="user", text=question))
    db.add(MiraMessage(object_id=object_id, user_id=current.id, role="assistant", text=text, by=by))
    await db.commit()
    return ChatOut(reply=text, by=by, step=step, next_step=j.next_step)


def _plain(text: str) -> str:
    """Окно чата показывает простой текст: убираем разметку, если модель её всё же добавила."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[*•]\s+", "— ", text)
    return text.strip()
