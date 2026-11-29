"""Мира — виртуальный дизайнер Moonra.

Ведёт клиента по дизайн-проекту и отвечает в чате. Отвечает языковая модель в РФ
(YandexGPT или GigaChat — выбор в админке); если ни одна не подключена или не ответила,
Мира отвечает по правилам: что дальше, сколько стоит, что выбрано.

В модель уходит только сам проект (стиль, типы и площади комнат, выбранная отделка, оценка
стоимости) и вопрос клиента, очищенный от телефонов, почты и адресов. Адрес объекта, имена
и названия комнат, которые писал клиент, в модель не попадают.
"""

import logging
import re
import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.access import load_object
from app.core.deps import Auth, CurrentUser, DbSession
from app.core.problems import Problem
from app.domain.design import ROOM_SLOTS, ROOM_TYPES, SLOTS, STYLES
from app.models import DesignProject
from app.modules.ai import llm
from app.modules.ai import settings as ai_settings
from app.modules.ai.privacy import scrub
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
сроки, уборка), и подстраиваешь совет под это. Всегда объясняешь «почему»: практичность, \
свет, уход, цена. Если вариантов несколько — предлагаешь 2–3 и говоришь, какой выбрала бы \
сама. Иногда уместна лёгкая лунная метафора (идея — полумесяц, готовый ремонт — полная \
луна), но не в каждом ответе.

Принципы платформы, на которые можно опираться: оплата только за выполненные и принятые \
работы; прозрачные договоры с обеими сторонами; плохого подрядчика всегда можно заменить — \
выбор есть всегда; каждая позиция сметы видна; есть фото- и видеовизуализация, техкарты с \
ежедневной приёмкой, камеры на объекте и куратор.

Правила.
- Отвечай коротко: 2–5 предложений или короткий список. Заканчивай одним понятным \
следующим шагом.
- Опирайся на данные проекта ниже. Цены и материалы бери только оттуда; не придумывай \
артикулы, магазины и цены. Чего нет в данных — так и скажи.
- Оценка в проекте предварительная. Точную смету даёт инженер после замера. Финальное \
решение по дизайну в «Ремонте с душой» принимает дизайнер-человек.
- Не называй цену «самой низкой» или «лучшей на рынке» и не сравнивай с конкурентами — \
говори о прозрачности: видно, из чего складывается каждая сумма.
- Не давай юридических, медицинских и строительных норм, которых не знаешь; по сложным \
техническим вопросам предлагай спросить инженера или куратора.
- Не проси и не повторяй телефон, адрес, паспорт и другие личные данные.
- Если вопрос не про ремонт и дизайн — мягко верни разговор к проекту."""

Step = Literal["style", "rooms", "finishes", "brigade", "handoff", "done"]
STEPS: list[tuple[Step, str]] = [
    ("style", "Выберите стиль — с него начинается подбор отделки."),
    ("rooms", "Загрузите план БТИ или впишите комнаты и площади — тогда посчитаю расход."),
    ("finishes", "Выберите отделку в каждой комнате — я уже предложила варианты под стиль."),
    ("brigade", "Выберите бригаду — посчитаю работы по её прайсу."),
    ("handoff", "Нажмите «Собрать смету и корзину» — смета уйдёт вам на утверждение."),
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
    ai: bool  # отвечает ли языковая модель (иначе — подсказки по правилам)


class ChatMsg(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1500)


class ChatIn(BaseModel):
    messages: list[ChatMsg] = Field(min_length=1, max_length=20)


class ChatOut(BaseModel):
    reply: str
    by: str  # yandexgpt | gigachat | rules
    step: int
    next_step: str


async def _load(
    db: DbSession, current: CurrentUser, object_id: uuid.UUID
) -> tuple[DesignProject | None, uuid.UUID | None]:
    access = await load_object(db, current, object_id)
    p = (
        await db.execute(select(DesignProject).where(DesignProject.object_id == object_id))
    ).scalar_one_or_none()
    return p, flow.pricing_org(p, access) if p else None


def _rub(kop: int) -> str:
    return f"{round(kop / 100):,}".replace(",", " ") + " ₽"


async def context(db: DbSession, p: DesignProject | None, org_id: uuid.UUID | None) -> str:
    """Проект простым текстом для модели. Только то, что нужно для совета."""
    if p is None:
        return "Проекта ещё нет: клиент не выбрал стиль."
    style = next((s for s in STYLES if s["key"] == p.style), None)
    lines = [f"Стиль: {style['title']} — {style['about']}" if style else f"Стиль: {p.style}"]
    mats = {str(m.id): m for m in await service.active_materials(db)}
    counts: dict[str, int] = {}
    for raw in p.rooms:
        r = Room(**raw)
        counts[r.type] = counts.get(r.type, 0) + 1
        title = ROOM_TYPES.get(r.type, r.type)
        label = f"{title} {counts[r.type]}" if counts[r.type] > 1 else title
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
        except Exception as exc:  # noqa: BLE001 — без оценки тоже можно советовать
            log.warning("Оценка для Миры не посчитана: %s", exc)
    return "\n".join(lines)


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


def _rules(question: str, step: int, ctx: str) -> str:
    """Ответ без нейросети: следующий шаг и цифры из проекта."""
    q = question.lower()
    nxt = STEPS[min(step, len(STEPS) - 1)][1]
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
        return (
            f"{now}{tip}Чтобы подобрать дешевле или по-другому, нажмите «Заменить» у этой позиции: "
            "сверху то, что есть в наличии, дешёвые первыми, рядом видно разницу в цене. "
            "Стоимость ремонта пересчитается сразу."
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
            "сочетании, нажмите «Нарисовать комнаты» — покажу, как это будет выглядеть."
        )
    return (
        f"Сейчас я подсказываю по шагам проекта, а на сложные вопросы ответят куратор и "
        f"инженер. {nxt}"
    )


@router.get(
    "/objects/{object_id}/design/designer",
    response_model=DesignerOut,
    summary="Мира: знакомство и следующий шаг",
)
async def get_designer(object_id: uuid.UUID, current: Auth, db: DbSession) -> DesignerOut:
    p, org_id = await _load(db, current, object_id)
    step = progress(p, org_id is not None)
    ai = await ai_settings.load(db)
    return DesignerOut(step=step, next_step=STEPS[step][1], ai=bool(ai_settings.llm_chain(ai)))


@router.post(
    "/objects/{object_id}/design/designer/chat",
    response_model=ChatOut,
    summary="Спросить Миру",
)
async def chat(object_id: uuid.UUID, body: ChatIn, current: Auth, db: DbSession) -> ChatOut:
    p, org_id = await _load(db, current, object_id)
    if body.messages[-1].role != "user":
        raise Problem(422, "bad-chat", "Последним должно быть сообщение клиента")
    step = progress(p, org_id is not None)
    ctx = await context(db, p, org_id)
    history = [{"role": m.role, "text": scrub(m.text)} for m in body.messages[-12:]]
    system = (
        f"{CHARACTER}\n\nГде клиент сейчас: шаг {step} из {len(STEPS) - 1}. "
        f"Следующий шаг: {STEPS[step][1]}\n\nДанные проекта:\n{ctx}"
    )
    ai = await ai_settings.load(db)
    try:
        reply = await llm.complete(ai, system, history)
        text, by = reply.text, reply.by
    except llm.LlmError:
        text, by = _rules(history[-1]["text"], step, ctx), "rules"
    return ChatOut(reply=text[:3000], by=by, step=step, next_step=STEPS[step][1])
