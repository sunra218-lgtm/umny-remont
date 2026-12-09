"""Обезличивание перед отправкой в нейросети.

За границу (OpenAI, Flux) уходит только описание интерьера, собранное из белого списка полей:
тип комнаты (не её название — его пишет заказчик, там бывают имена), площадь, стиль и отделка
из каталога. Адрес, ФИО, телефоны, почта и фото клиента не уходят никогда. На всякий случай
текст ещё раз чистится от всего, похожего на контакты, адрес и ФИО индивидуального предпринимателя.
В вопросах Мире дополнительно вырезаются имя и фамилия клиента из профиля (forget_names).

В российские модели (YandexGPT, GigaChat) уходит вопрос клиента — тоже очищенный от контактов.
"""

import re
from typing import Any

from app.domain.design import ROOM_TYPES, STYLES

PHONE = re.compile(
    r"(?:\+7|\b8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}"
    r"|\+\d[\d\s\-()]{8,}\d"
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
ADDRESS = re.compile(
    r"\b(?:ул|улица|пр-?т|проспект|пер|переулок|ш|шоссе|наб|бульвар|б-р|д|дом|кв|квартира|корп|"
    r"корпус|стр|строение|мкр|микрорайон)(?:\.\s*|\s+)(?:[\w\-]+\s+)?\d+[\w/\-]*",
    re.IGNORECASE,
)
LONG_DIGITS = re.compile(r"(?<![#\w])\d{6,}")  # паспорт, СНИЛС, индекс, номер договора
# «ИП Иванов Иван Иванович», «ИП Иванов И. И.» — название ИП это ФИО человека.
SOLE_TRADER = re.compile(
    r"\bИП\s+[А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ]\.\s?(?:[А-ЯЁ]\.)?|(?:\s+[А-ЯЁ][а-яё\-]+){1,2})?"
)


def scrub(text: str) -> str:
    for rx, sub in ((EMAIL, "[почта]"), (URL, "[ссылка]"), (PHONE, "[телефон]")):
        text = rx.sub(sub, text)
    text = ADDRESS.sub("[адрес]", text)
    text = SOLE_TRADER.sub("ИП [имя]", text)
    return LONG_DIGITS.sub("[номер]", text)


def forget_names(text: str, *names: str | None) -> str:
    """Убирает из текста известные нам имена (имя, фамилию, отчество клиента из профиля).

    Регулярное выражение не отличит имя от слова, поэтому вырезаем то, что точно знаем.
    Части короче трёх букв не трогаем, чтобы не портить обычные слова.
    """
    parts = {w for n in names if n for w in re.findall(r"[А-Яа-яЁёA-Za-z\-]{3,}", n)}
    for w in sorted(parts, key=len, reverse=True):
        stem = w[:-1] if len(w) >= 4 else w  # «Анна» → «Анн»: ловит «Анне», «Анной»
        text = re.sub(
            rf"(?<![\w-]){re.escape(stem)}\w{{0,3}}(?![\w-])", "[имя]", text, flags=re.IGNORECASE
        )
    return text


STYLE_EN = {
    "scandi": "Scandinavian",
    "minimal": "modern minimalist",
    "loft": "industrial loft",
    "neoclassic": "neoclassical",
    "japandi": "Japandi",
}
ROOM_EN = {
    "living": "living room",
    "bedroom": "bedroom",
    "kids": "kids room",
    "kitchen": "kitchen",
    "bathroom": "bathroom",
    "toilet": "toilet room",
    "hallway": "entrance hall",
    "balcony": "glazed balcony",
    "study": "home office",
    "wardrobe": "walk-in closet",
}
SLOT_EN = {
    "floor": "floor",
    "walls": "walls",
    "ceiling": "ceiling",
    "door": "interior door",
    "plinth": "skirting board",
    "light": "lighting",
    "sanitary": "sanitary ware",
    "tile": "tiles",
}
PATTERN_EN = {
    "plank": "plank layout",
    "herringbone": "herringbone layout",
    "tile30": "small 30 cm tiles",
    "tile60": "60x60 cm tiles",
    "tile120": "large-format 120 cm tiles",
    "brick": "brick-like texture",
    "paint": "matte paint",
}


# Фото каких позиций показываем нейросети как образец — по важности для картинки.
# Свет, сантехнику и плинтус нейросеть рисует сама: на общем виде комнаты их почти не видно.
REF_SLOTS: tuple[str, ...] = ("floor", "walls", "tile", "door", "ceiling")
MAX_REFS = 4


def _ref_url(f: dict[str, Any]) -> str | None:
    url = str(f.get("image") or "")
    # Краска на фото — это банка, а не стена: для неё хватает цвета из каталога.
    if not url.startswith("https://") or len(url) > 500 or f.get("pattern") == "paint":
        return None
    return url


# Ракурсы комнаты. main — общий вид (рисуется первым), остальные — по желанию клиента.
VIEWS: dict[str, str] = {
    "main": "Общий вид",
    "window": "От окна",
    "door": "От двери",
    "corner": "Из угла",
    "detail": "Крупный план отделки",
}
VIEW_EN = {
    "main": "eye-level wide-angle shot",
    "window": "eye-level wide-angle shot from the window side looking back towards the door",
    "door": "eye-level shot from the doorway looking into the room",
    "corner": "eye-level diagonal shot from the far corner of the room",
    "detail": "close-up detail shot showing the floor, wall and door finishes and how they meet",
}
VIEW_RU = {
    "main": "широкий угол",
    "window": "вид от окна в сторону двери",
    "door": "вид от двери",
    "corner": "вид из дальнего угла по диагонали",
    "detail": "крупный план отделки пола, стен и двери",
}


def brief_for_ai(
    style: str,
    brief: dict[str, Any],
    ref_slots: set[str] | None = None,
    view: str = "main",
) -> dict[str, Any]:
    """Только то, что нужно нарисовать комнату. Ни одного поля из анкеты клиента.

    ``ref_slots`` — у каких позиций приложить фото товара из каталога магазина как образец
    (это фото магазина, а не клиента, — за границу его отправлять можно). None — без фото.
    """
    out = {
        "style": style if style in STYLE_EN else "minimal",
        "room_type": brief["type"] if brief["type"] in ROOM_TYPES else "living",
        "area_m2": round(float(brief["area_m2"]), 1),
        "finishes": {
            str(slot): {
                "title": scrub(str(f["title"]))[:120],
                "color": str(f["color"])[:7],
                "pattern": str(f.get("pattern") or "none")[:20],
            }
            for slot, f in brief["finishes"].items()
        },
    }
    if view != "main" and view in VIEWS:
        out["view"] = view
    if ref_slots:
        refs = []
        for slot in REF_SLOTS:
            f = brief["finishes"].get(slot)
            url = _ref_url(f) if f and slot in ref_slots else None
            if url:
                refs.append({"slot": slot, "url": url})
        if refs:
            out["refs"] = refs[:MAX_REFS]
    return out


def _wishes(b: dict[str, Any]) -> list[str]:
    """Правки клиента к варианту (раунды через Миру) — уже очищенные при сохранении."""
    raw = b.get("wishes") or []
    return [scrub(str(w))[:300] for w in raw if str(w).strip()][-5:]


def prompt_ru(b: dict[str, Any]) -> str:
    """Для YandexART: по-русски, коротко (до 500 знаков)."""
    style = next((s["title"] for s in STYLES if s["key"] == b["style"]), b["style"]).lower()
    parts = [f["title"].lower() for f in b["finishes"].values()]
    wishes = _wishes(b)
    text = (
        f"Фотореалистичный интерьер, {ROOM_TYPES.get(b['room_type'], '').lower()} "
        f"{b['area_m2']:g} м², стиль {style}. "
        + (f"Пожелания заказчика: {'; '.join(wishes)}. " if wishes else "")
        + f"Отделка: {', '.join(parts)}. "
        f"Дневной свет, {VIEW_RU.get(b.get('view', 'main'), 'широкий угол')}, "
        "без людей и надписей."
    )
    if b.get("furnish"):  # «Заезжай и живи»: комната с мебелью и декором из комплекта
        text = text.replace(
            "Дневной свет", "Мебель: " + ", ".join(b["furnish"]).lower() + ". Дневной свет", 1
        )
    return scrub(text)[:500]


def refs_note(b: dict[str, Any], slots: list[str], start: int = 1) -> str:
    """Пояснение к приложенным фото товаров: какое фото к какой поверхности."""
    names = [
        f"photo {i} = {SLOT_EN.get(slot, slot)} ({b['finishes'].get(slot, {}).get('title', '')})"
        for i, slot in enumerate(slots, start)
    ]
    return scrub(
        "\nAttached are shop product photos of the exact materials to use: "
        + "; ".join(names)
        + ". Reproduce each material's real colour, texture, pattern and sheen on the matching "
        "surface at realistic scale. Create a new complete room scene: do not copy the photo "
        "backgrounds, packaging, labels, price tags or watermarks."
    )[:1500]


BASE_NOTE = (
    "\nThe first attached photo is this same room already designed. Keep exactly the same "
    "room, layout, windows, furniture, materials, colours and lighting; only change the camera "
    "viewpoint as described."
)


def prompt_en(b: dict[str, Any]) -> str:
    """Для OpenAI и Flux: по-английски, с цветом и рисунком каждой отделки."""
    lines = []
    for slot, f in b["finishes"].items():
        pattern = PATTERN_EN.get(f["pattern"])
        extra = f", {pattern}" if pattern else ""
        lines.append(f"- {SLOT_EN.get(slot, slot)}: {f['title']} (colour {f['color']}{extra})")
    wishes = _wishes(b)
    text = (
        f"Photorealistic interior design photo of a {ROOM_EN.get(b['room_type'], 'room')} "
        f"of about {b['area_m2']:g} square metres in a typical modern apartment, "
        f"{STYLE_EN.get(b['style'], 'modern')} style.\n"
        "Use exactly these finishing materials (product names are in Russian):\n"
        + "\n".join(lines)
        + f"\nSoft natural daylight, {VIEW_EN.get(b.get('view', 'main'), VIEW_EN['main'])}, "
        "realistic proportions and scale, "
        "tasteful furniture matching the style, high detail. No people, no text, no logos, "
        "no watermarks."
        + (
            "\nThe client asked for these changes (in Russian, newest last; apply all of them, "
            "the newest wins if they conflict):\n" + "\n".join(f"- {w}" for w in wishes)
            if wishes
            else ""
        )
    )
    if b.get("furnish"):  # «Заезжай и живи»: комната с мебелью и декором из комплекта
        text += (
            "\nFully furnished and ready to live in, with exactly this furniture, appliances "
            "and decor (names are in Russian): " + "; ".join(b["furnish"]) + "."
        )
    return scrub(text)[:3000]
