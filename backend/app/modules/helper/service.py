"""Ответ Миры-помощника: роль человека + открытая страница + вопрос.

Что уходит в нейросеть: вопрос, последние реплики разговора (их хранит только браузер),
адрес страницы без номеров и названия кнопок, полей и заголовков, которые видны на экране.
Значения полей, имена, телефоны и адреса не уходят: браузер их не собирает, а сервер ещё раз
чистит текст (privacy.scrub и forget_names).
"""

import re

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser
from app.models import DesignerProfile, Partner
from app.models.enums import OrgRole, OrgType
from app.modules.ai import llm
from app.modules.ai import settings as ai_settings
from app.modules.ai.privacy import forget_names, scrub
from app.modules.helper import knowledge as kb

NAME = "Мира"
GREETING = (
    "Здравствуйте! Я Мира, помощник Moonra. Спросите, что непонятно на этой странице: "
    "куда нажать, как заполнить, что делать дальше. Можно голосом."
)


class PageIn(BaseModel):
    path: str = Field(default="/", max_length=300)
    title: str | None = Field(default=None, max_length=200)
    headings: list[str] = Field(default_factory=list, max_length=60)
    buttons: list[str] = Field(default_factory=list, max_length=60)
    fields: list[str] = Field(default_factory=list, max_length=60)


class Turn(BaseModel):
    role: str = Field(pattern=r"^(user|assistant)$")
    text: str = Field(max_length=2000)


class AskIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    page: PageIn = Field(default_factory=PageIn)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    # Подсказка браузера, когда человек не вошёл (например, приложение бригады).
    role_hint: str | None = Field(default=None, max_length=20)


class AskOut(BaseModel):
    reply: str
    by: str  # yandexgpt | gigachat | tunnel | rules
    role: str
    points: list[str] = []  # кнопки со страницы, которые Мира назвала: их можно подсветить


def _clean_labels(items: list[str]) -> list[str]:
    out: list[str] = []
    for raw in items:
        t = scrub(re.sub(r"\s+", " ", str(raw)).strip())[:80]
        if t and t not in out:
            out.append(t)
    return out


async def roles_of(db: AsyncSession, current: CurrentUser | None) -> list[str]:
    """Все роли человека, от главной к второстепенной."""
    if current is None:
        return ["guest"]
    roles: list[str] = []
    if current.is_platform_admin:
        roles.append("admin")
    if current.has_platform_role(OrgRole.inspector):
        roles.append("inspector")
    if any(org.type == OrgType.contractor for _, org in current.memberships):
        roles.append("builder")
    if await db.scalar(select(DesignerProfile.id).where(DesignerProfile.user_id == current.id)):
        roles.append("designer")
    if current.has_platform_role(OrgRole.procurement_manager):
        roles.append("procurement")
    if any(org.type == OrgType.supplier for _, org in current.memberships):
        roles.append("supplier")
    if await db.scalar(select(Partner.id).where(Partner.user_id == current.id)):
        roles.append("partner")
    roles.append("customer")
    return roles


# Страница подсказывает, в какой роли человек сейчас (у одного человека бывает несколько).
PAGE_ROLE = (
    (r"^/admin", "admin"),
    (r"^/inspections", "inspector"),
    (r"^/(market|lite|l/|techcards)", "builder"),
    (r"^/designer", "designer"),
    (r"^/partner$", "partner"),
    (r"^/procurement", "procurement"),
)


def pick_role(roles: list[str], path: str, hint: str | None) -> str:
    p = kb.normalize_path(path)
    if roles == ["guest"]:
        if re.search(r"^/(lite|l/)", p):
            return "builder"
        return hint if hint in ("builder", "partner") else "guest"
    for rx, role in PAGE_ROLE:
        if re.search(rx, p) and role in roles:
            return role
    return roles[0]


def rules_answer(question: str, page: kb.Page | None, role: str) -> str:
    """Ответ без нейросети: подходящие частые вопросы и подсказка по странице."""
    parts = [t.text for t in kb.topics_for(question)]
    asks_page = re.search(r"что (тут|здесь|делать)|эт\w* страниц|как .*заполн", question.lower())
    if page and (not parts or asks_page):
        parts.append(f"На странице «{page.title}»: {page.guide}")
    if not parts:
        parts.append(
            f"{kb.ROLE_GUIDE.get(role, '')} Если вопрос сложный — напишите куратору или "
            "оставьте вопрос инженеру, вам ответят."
        )
    return " ".join(p.strip() for p in parts if p.strip())


def system_prompt(role: str, roles: list[str], page: kb.Page | None, pg: PageIn) -> str:
    seen = []
    if pg.headings:
        seen.append("Заголовки: " + "; ".join(pg.headings[:25]))
    if pg.buttons:
        seen.append("Кнопки и ссылки: " + "; ".join(f"«{b}»" for b in pg.buttons[:60]))
    if pg.fields:
        seen.append("Поля для заполнения: " + "; ".join(f"«{f}»" for f in pg.fields[:40]))
    pages = "\n".join(f"- {p.title}: {p.guide}" for p in kb.PAGES)
    other = [kb.ROLES[r] for r in roles if r != role and r in kb.ROLES]
    return f"""Ты — {NAME}, помощник платформы ремонта Moonra. Ты всегда рядом на любой странице \
и помогаешь заказчикам, строителям, дизайнерам, партнёрам, приёмщикам и администраторам \
разобраться: что непонятно, куда нажать, как заполнить, что делать дальше.

Как отвечать. На «вы», спокойно и просто, без канцелярита. Коротко: 2–5 предложений или \
шаги «1) … 2) …». Кнопки и поля называй точно как на экране, в кавычках-«ёлочках». Не \
придумывай кнопки, которых нет в списке ниже или в описании страниц; если нужной кнопки на \
этой странице нет — скажи, на какую страницу перейти. Ты сама ничего не нажимаешь и не \
меняешь — только подсказываешь. Не называй цены и сроки, которых нет в описании; не говори \
«лучшая цена на рынке». Не проси телефон, адрес и паспорт. Если не знаешь ответа или нужен \
человек — предложи написать куратору или задать вопрос инженеру. Простой текст без звёздочек, \
решёток и заголовков: ответ могут прочитать вслух. Отвечай на языке вопроса.

Кто спрашивает: {kb.ROLES.get(role, role)}. {kb.ROLE_GUIDE.get(role, "")}
{("Другие роли этого человека: " + ", ".join(other) + ".") if other else ""}

Открытая страница: {page.title if page else (pg.title or kb.normalize_path(pg.path))}.
{("Что на ней: " + page.guide) if page else ""}
Что сейчас видно на экране:
{chr(10).join(seen) if seen else "(не удалось прочитать)"}

Все разделы платформы:
{pages}
"""


def plain(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[*•]\s+", "— ", text)
    return text.strip()


def points(reply: str, pg: PageIn) -> list[str]:
    """Кнопки и поля со страницы, которые названы в ответе в «кавычках»."""
    named = {m.strip().lower() for m in re.findall(r"«([^»]{1,80})»", reply)}
    out = []
    for label in [*pg.buttons, *pg.fields]:
        if label.lower() in named and label not in out:
            out.append(label)
    return out[:4]


async def answer(
    db: AsyncSession, body: AskIn, current: CurrentUser | None, use_ai: bool
) -> AskOut:
    roles = await roles_of(db, current)
    role = pick_role(roles, body.page.path, body.role_hint)
    pg = PageIn(
        path=kb.normalize_path(body.page.path),
        title=scrub(body.page.title or "")[:200] or None,
        headings=_clean_labels(body.page.headings),
        buttons=_clean_labels(body.page.buttons),
        fields=_clean_labels(body.page.fields),
    )
    page = kb.page_for(pg.path)
    names = (current.user.full_name,) if current else ()
    question = forget_names(scrub(body.text.strip()), *names)

    if use_ai:
        ai = await ai_settings.load(db)
        if ai_settings.llm_chain(ai):
            history = [
                {"role": t.role, "text": forget_names(scrub(t.text), *names)}
                for t in body.history[-8:]
            ]
            try:
                r = await llm.complete(
                    ai,
                    system_prompt(role, roles, page, pg),
                    [*history, {"role": "user", "text": question}],
                    temperature=0.3,
                    max_tokens=500,
                )
                reply = plain(r.text)
                return AskOut(reply=reply, by=r.by, role=role, points=points(reply, pg))
            except llm.LlmError:
                pass
    reply = rules_answer(question, page, role)
    return AskOut(reply=reply, by="rules", role=role, points=points(reply, pg))
