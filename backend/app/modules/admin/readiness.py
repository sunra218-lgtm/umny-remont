"""Админка → «Пилот» → «Готовность к работе»: что подключено по-настоящему, а что пока
имитация, и свежая ли копия базы. Только факты, ключи не показываются."""

from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin
from app.core.security import utcnow
from app.models import SiteSetting
from app.modules.ai import limits as ai_limits
from app.modules.ai import settings as ai_settings

router = APIRouter(tags=["admin"])

# Ключ в site_settings: его пишет deploy/backup.sh после каждой копии базы.
BACKUP_KEY = "backup_last"
BACKUP_MAX_AGE = timedelta(hours=26)


class Check(BaseModel):
    key: str
    title: str
    ok: bool
    text: str


class ReadinessOut(BaseModel):
    checks: list[Check]
    ready: bool
    images_month: int
    images_platform_month: int


def _backup_check(value: object) -> list[Check]:
    at: datetime | None = None
    offsite = False
    if isinstance(value, dict) and value.get("at"):
        try:
            at = datetime.fromisoformat(str(value["at"]))
        except ValueError:
            at = None
        offsite = bool(value.get("offsite"))
    fresh = at is not None and utcnow() - at <= BACKUP_MAX_AGE
    if at is None:
        text = (
            "Нет данных о копиях базы. Отметка появится после ближайшей ночной копии (03:00 МСК)."
        )
    elif fresh:
        text = "Последняя копия базы — меньше суток назад."
    else:
        text = (
            f"Копии базы не было больше суток (последняя {at:%d.%m %H:%M} UTC). "
            "Проверьте службу backup."
        )
    return [
        Check(key="backup", title="Ночная копия базы", ok=fresh, text=text),
        Check(
            key="backup_offsite",
            title="Копия вне сервера",
            ok=offsite and fresh,
            text="Копия уходит в хранилище Selectel."
            if offsite
            else "Копии лежат только на этом сервере. Задайте BACKUP_S3_* в .env "
            "(deploy/README.md).",
        ),
    ]


@router.get(
    "/admin/readiness", response_model=ReadinessOut, summary="Готовность платформы к работе"
)
async def readiness(current: PlatformAdmin, db: DbSession) -> ReadinessOut:
    s = get_settings()
    ai = await ai_settings.load(db)
    row = await db.get(SiteSetting, BACKUP_KEY)
    checks = [
        Check(
            key="mode",
            title="Боевой режим",
            ok=s.env == "prod" and not s.otp_debug,
            text="Код входа приходит только по СМС."
            if s.env == "prod" and not s.otp_debug
            else "Тестовый режим: код входа виден на экране. Перевод в боевой — deploy/go-live.sh.",
        ),
        Check(
            key="sms",
            title="СМС",
            ok=s.sms_provider != "console",
            text="SMS.ru подключён."
            if s.sms_provider == "smsru"
            else "СМС не уходят, только пишутся в журнал сервера.",
        ),
        Check(
            key="bank",
            title="Оплата",
            ok=s.bank_backend == "tbank"
            and not (s.tbank_charge_terminal_key or s.tbank_terminal_key or "").endswith("DEMO"),
            text={
                "fake": "Имитация оплаты: деньги не списываются.",
                "tbank": "Т-Банк, тестовый терминал (DEMO)."
                if (s.tbank_charge_terminal_key or s.tbank_terminal_key or "").endswith("DEMO")
                else "Т-Банк, боевой терминал.",
            }[s.bank_backend],
        ),
        Check(
            key="receipts",
            title="Чеки 54-ФЗ",
            ok=bool(s.tbank_receipt_taxation),
            text="Чеки уходят через кассу Т-Банка."
            if s.tbank_receipt_taxation
            else "Чеки не передаются: задайте TBANK_RECEIPT_TAXATION после подключения кассы.",
        ),
        Check(
            key="storage",
            title="Фото",
            ok=s.storage_backend == "s3",
            text="Хранилище S3."
            if s.storage_backend == "s3"
            else "Фото лежат на диске сервера: на 100 объектах место кончится за 2–3 месяца.",
        ),
        *_backup_check(row.value if row is not None else None),
        Check(
            key="ai_limits",
            title="Потолок расхода на нейросети",
            ok=ai.limits_on,
            text=f"Включён: {ai.images_per_object_month} картинок на объект и "
            f"{ai.images_platform_month} на платформу за 30 дней."
            if ai.limits_on
            else "Выключен: расход на картинки и чат не ограничен.",
        ),
    ]
    return ReadinessOut(
        checks=checks,
        ready=all(c.ok for c in checks),
        images_month=await ai_limits.images_used(db),
        images_platform_month=ai.images_platform_month,
    )
