"""Мира-помощник на всех страницах: вопросы текстом и голосом, настройки в админке."""

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from app.core.audit import audit
from app.core.deps import CurrentUser, DbSession, PlatformAdmin, client_ip, get_current_user
from app.core.problems import Problem
from app.core.redis import get_redis
from app.modules.ai import settings as ai_settings
from app.modules.helper import knowledge as kb
from app.modules.helper import service, speech
from app.modules.helper import settings as hs

router = APIRouter(tags=["helper"])


async def optional_user(request: Request, db: DbSession) -> CurrentUser | None:
    """Помощник работает и без входа: тогда человек — гость сайта."""
    if not request.headers.get("authorization"):
        return None
    try:
        return await get_current_user(request, db)
    except Problem:
        return None


async def _limit(request: Request, h: hs.HelperSettings, kind: str) -> None:
    ip = client_ip(request)
    if not ip or h.questions_per_hour <= 0:
        return
    redis = get_redis()
    key = f"helper:{kind}:{ip}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 3600)
    if count > h.questions_per_hour:
        raise Problem(
            429,
            "helper-busy",
            "Слишком много вопросов",
            "Мира немного устала. Попробуйте через несколько минут.",
        )


class ConfigOut(BaseModel):
    enabled: bool
    role: str
    greeting: str
    ai: bool
    voice_input: str  # yandex | browser | off
    voice_output: str  # yandex | browser | off


@router.get("/helper/config", response_model=ConfigOut, summary="Включена ли Мира-помощник")
async def get_config(
    request: Request,
    db: DbSession,
    path: str = Query(default="/", max_length=300),
    role_hint: str | None = Query(default=None, max_length=20),
) -> ConfigOut:
    h = await hs.load(db)
    current = await optional_user(request, db)
    role = service.pick_role(await service.roles_of(db, current), path, role_hint)
    on = h.role_on(role)
    ai = await ai_settings.load(db)
    return ConfigOut(
        enabled=on,
        role=role,
        greeting=service.GREETING,
        ai=on and h.use_ai and bool(ai_settings.llm_chain(ai)),
        voice_input=hs.voice_in_mode(h) if on else "off",
        voice_output=hs.voice_out_mode(h) if on else "off",
    )


@router.post("/helper/ask", response_model=service.AskOut, summary="Спросить Миру")
async def ask(body: service.AskIn, request: Request, db: DbSession) -> service.AskOut:
    h = await hs.load(db)
    current = await optional_user(request, db)
    role = service.pick_role(await service.roles_of(db, current), body.page.path, body.role_hint)
    if not h.role_on(role):
        raise Problem(403, "helper-off", "Помощник выключен")
    await _limit(request, h, "ask")
    return await service.answer(db, body, current, h.use_ai)


class SttOut(BaseModel):
    text: str


@router.post("/helper/stt", response_model=SttOut, summary="Распознать вопрос голосом")
async def stt(
    request: Request,
    db: DbSession,
    rate: int = Query(default=16000, ge=8000, le=48000),
) -> SttOut:
    """Тело запроса — запись LPCM 16 бит моно, до 30 секунд. Распознаёт SpeechKit в РФ."""
    h = await hs.load(db)
    if not h.enabled or hs.voice_in_mode(h) != "yandex":
        raise Problem(409, "voice-off", "Распознавание на сервере выключено")
    await _limit(request, h, "voice")
    audio = await request.body()
    if not audio:
        raise Problem(422, "no-audio", "Запись пустая", "Скажите вопрос ещё раз.")
    if len(audio) > speech.MAX_AUDIO:
        raise Problem(413, "audio-too-long", "Слишком длинная запись", "До 30 секунд.")
    try:
        return SttOut(text=await speech.recognize(audio, rate))
    except speech.SpeechError:
        raise Problem(
            502, "voice-failed", "Не получилось распознать", "Напишите вопрос текстом."
        ) from None


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/helper/tts", summary="Озвучить ответ Миры (mp3)")
async def tts(body: TtsIn, request: Request, db: DbSession) -> Response:
    h = await hs.load(db)
    if not h.enabled or hs.voice_out_mode(h) != "yandex":
        raise Problem(409, "voice-off", "Озвучка на сервере выключена")
    await _limit(request, h, "voice")
    try:
        audio = await speech.synthesize(body.text, h.yandex_voice)
    except speech.SpeechError:
        raise Problem(502, "voice-failed", "Не получилось озвучить") from None
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


class AdminOut(BaseModel):
    settings: hs.HelperSettings
    role_titles: dict[str, str]
    yandex_ready: bool
    llm_ready: bool
    voice_input_active: str
    voice_output_active: str


async def _admin_out(db: DbSession, h: hs.HelperSettings | None = None) -> AdminOut:
    h = h or await hs.load(db)
    ai = await ai_settings.load(db)
    return AdminOut(
        settings=h,
        role_titles=kb.ROLES,
        yandex_ready=hs.yandex_ready(),
        llm_ready=bool(ai_settings.llm_chain(ai)),
        voice_input_active=hs.voice_in_mode(h),
        voice_output_active=hs.voice_out_mode(h),
    )


@router.get("/admin/helper", response_model=AdminOut, summary="Настройки Миры-помощника")
async def get_admin(current: PlatformAdmin, db: DbSession) -> AdminOut:
    return await _admin_out(db)


@router.put("/admin/helper", response_model=AdminOut, summary="Включить и настроить Миру-помощника")
async def put_admin(
    body: hs.HelperSettings, current: PlatformAdmin, request: Request, db: DbSession
) -> AdminOut:
    old = await hs.load(db)
    await hs.save(db, body)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="helper_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old=old.model_dump(),
        new=body.model_dump(),
    )
    await db.commit()
    return await _admin_out(db)
