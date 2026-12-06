"""Настройки Миры-помощника: админка → «Мира-помощник». Хранятся в site_settings (ключ helper).

Всё включается и выключается: сам помощник, ответы нейросети, голосовой ввод, озвучка ответа
и каждая роль отдельно. Изменения действуют сразу, без разработчика.
"""

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting
from app.modules.helper.knowledge import ROLES

KEY = "helper"

# auto — Яндекс SpeechKit (РФ), если есть ключ Яндекс Облака, иначе браузер.
VoiceIn = Literal["auto", "yandex", "browser", "off"]
VoiceOut = Literal["auto", "yandex", "browser", "off"]


def _all_roles() -> dict[str, bool]:
    return {r: True for r in ROLES}


class HelperSettings(BaseModel):
    enabled: bool = True
    # false — отвечает только по готовым подсказкам, без нейросети.
    use_ai: bool = True
    voice_input: VoiceIn = "auto"
    voice_output: VoiceOut = "auto"
    # Голос SpeechKit: alena, jane, filipp, ermil, madirus, omazh, zahar.
    yandex_voice: str = Field(default="alena", pattern=r"^[a-z_]{2,20}$")
    roles: dict[str, bool] = Field(default_factory=_all_roles)
    # Сколько вопросов в час с одного адреса (защита от расхода нейросети). 0 — без лимита.
    questions_per_hour: int = Field(default=60, ge=0, le=10000)

    def role_on(self, role: str) -> bool:
        return self.enabled and self.roles.get(role, True)


async def load(db: AsyncSession) -> HelperSettings:
    row = await db.get(SiteSetting, KEY)
    value = HelperSettings()
    if row is not None and isinstance(row.value, dict):
        try:
            value = HelperSettings(**{**value.model_dump(), **row.value})
        except ValueError:
            pass
    # Новые роли, которых нет в сохранённых настройках, включены.
    value.roles = {**_all_roles(), **{k: v for k, v in value.roles.items() if k in ROLES}}
    return value


async def save(db: AsyncSession, value: HelperSettings) -> None:
    row = await db.get(SiteSetting, KEY)
    data = value.model_dump()
    data["roles"] = {k: bool(v) for k, v in value.roles.items() if k in ROLES}
    if row is None:
        db.add(SiteSetting(key=KEY, value=data))
    else:
        row.value = data


def yandex_ready() -> bool:
    s = get_settings()
    return bool(s.yandex_api_key and s.yandex_folder_id)


def voice_in_mode(h: HelperSettings) -> str:
    """Чем распознаётся речь: yandex (сервер, РФ), browser или off."""
    if h.voice_input == "off":
        return "off"
    if h.voice_input == "yandex":
        return "yandex" if yandex_ready() else "browser"
    if h.voice_input == "browser":
        return "browser"
    return "yandex" if yandex_ready() else "browser"


def voice_out_mode(h: HelperSettings) -> str:
    if h.voice_output == "off":
        return "off"
    if h.voice_output == "browser":
        return "browser"
    return "yandex" if yandex_ready() else "browser"
