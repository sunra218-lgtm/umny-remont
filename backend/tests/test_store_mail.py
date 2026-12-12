"""Письма магазинам из админки: очередь с лимитом, отправка, ответы."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage, Message

import pytest
from httpx import AsyncClient

from app.core.db import get_session
from app.modules.store_mail import service as S
from app.modules.store_mail.mailer import Account, MailError, set_mailer
from tests.conftest import idem

URL = "/api/v1/admin/store-mail"
# Среда, 11:00 по Москве.
WORK = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []
        self.inbox: list[Message] = []
        self.fail: MailError | None = None

    async def send(self, account: Account, msg: EmailMessage) -> None:
        if self.fail:
            raise self.fail
        self.sent.append(msg)

    async def inbox_since(self, account: Account, since: date) -> list[Message]:
        return self.inbox

    async def check(self, account: Account) -> None:
        if self.fail:
            raise self.fail


@pytest.fixture
def mailer() -> Iterator[FakeMailer]:
    fake = FakeMailer()
    set_mailer(fake)
    yield fake
    set_mailer(None)


async def _db(job):  # type: ignore[no-untyped-def]
    async for db in get_session():
        return await job(db)


async def _setup(client: AsyncClient, admin: dict[str, str], **extra: object) -> list[dict]:
    body = {"on": True, "password": "abcd efgh ijkl mnop", "daily_limit": 2, **extra}
    r = await client.put(f"{URL}/settings", json=body, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    assert "abcdefghijklmnop" not in r.text and r.json()["password_set"] is True
    return (await client.get(f"{URL}/letters", headers=admin)).json()


async def test_seed_and_queue_rules(
    client: AsyncClient, admin: dict[str, str], mailer: FakeMailer
) -> None:
    out = (await client.get(f"{URL}/settings", headers=admin)).json()
    assert out["settings"]["on"] is False and out["password_set"] is False
    assert out["settings"]["login"] == "info@moonra.pro"

    letters = (await client.get(f"{URL}/letters", headers=admin)).json()
    assert len(letters) == 33
    assert sum(1 for x in letters if x["body"]) == 30
    assert {x["status"] for x in letters if not x["body"]} == {"skip"}
    first = letters[0]
    assert first["name"] == "ВсеИнструменты.ру" and "[" not in first["preview"]
    assert "Мовсесян" in first["preview"]
    divan = next(x for x in letters if x["name"] == "Divan.ru")
    assert divan["email"] == "b2b@divan.ru"
    assert sum(1 for x in letters if x["email"]) == 9
    ikea = next(x for x in letters if x["name"].startswith("IKEA"))
    assert ikea["lang"] == "en" and "Best regards" in ikea["preview"] and "ОАЭ" not in ikea["body"]

    # Без адреса в очередь нельзя.
    r = await client.patch(
        f"{URL}/letters/{first['id']}", json={"status": "queued"}, headers={**admin, **idem()}
    )
    assert r.status_code == 409
    r = await client.patch(
        f"{URL}/letters/{first['id']}", json={"email": "не адрес"}, headers={**admin, **idem()}
    )
    assert r.status_code == 422
    r = await client.patch(
        f"{URL}/letters/{first['id']}",
        json={"email": "Partners@Vseinstrumenti.ru"},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200 and r.json()["email"] == "partners@vseinstrumenti.ru"
    r = await client.post(
        f"{URL}/queue", json={"ids": [first["id"], letters[1]["id"]]}, headers={**admin, **idem()}
    )
    assert r.json()["queued"] == 1 and len(r.json()["skipped"]) == 1

    # Только админ.
    r = await client.get(f"{URL}/letters", headers={"Authorization": "Bearer x"})
    assert r.status_code == 401


async def test_send_limits_and_replies(
    client: AsyncClient, admin: dict[str, str], mailer: FakeMailer
) -> None:
    letters = await _setup(client, admin)
    ids = []
    for i, x in enumerate(letters[:3]):
        r = await client.patch(
            f"{URL}/letters/{x['id']}",
            json={"email": f"b2b@shop{i}.ru"},
            headers={**admin, **idem()},
        )
        assert r.status_code == 200
        ids.append(x["id"])
    r = await client.post(f"{URL}/queue", json={"ids": ids}, headers={**admin, **idem()})
    assert r.json()["queued"] == 3

    # Ночью и в выходные не отправляем.
    assert await _db(lambda db: S.send_next(db, WORK.replace(hour=20))) == 0
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(days=4))) == 0
    # Рабочее время: одно письмо, потом пауза.
    assert await _db(lambda db: S.send_next(db, WORK)) == 1
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(minutes=5))) == 0
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(minutes=60))) == 1
    # Лимит 2 в день: третье — только завтра.
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(minutes=180))) == 0
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(days=1))) == 1
    assert len(mailer.sent) == 3
    msg = mailer.sent[0]
    assert msg["To"] == "b2b@shop0.ru" and "info@moonra.pro" in msg["From"]
    assert "ВсеИнструменты" in msg["Subject"]

    # Ответ магазина отмечается сам, отказ почты — «не доставлено».
    reply = EmailMessage()
    reply["From"] = "Анна <anna@shop0.ru>"
    reply["Subject"] = "Re: " + str(msg["Subject"])
    reply["In-Reply-To"] = msg["Message-ID"]
    reply.set_content("Добрый день! Фид пришлём.\n\n> Здравствуйте!")
    bounce = EmailMessage()
    bounce["From"] = "mailer-daemon@yandex.ru"
    bounce["Subject"] = "Undelivered"
    bounce.set_content(f"Message-ID: {mailer.sent[1]['Message-ID']}\nuser unknown")
    other = EmailMessage()
    other["From"] = "spam@example.com"
    other.set_content("реклама")
    mailer.inbox = [reply, bounce, other]
    assert await _db(lambda db: S.check_replies(db)) == 2
    rows = {x["id"]: x for x in (await client.get(f"{URL}/letters", headers=admin)).json()}
    assert rows[ids[0]]["status"] == "replied"
    assert rows[ids[0]]["reply_text"] == "Добрый день! Фид пришлём."
    assert rows[ids[1]]["status"] == "failed"
    assert rows[ids[2]]["status"] == "sent"

    # Админ отмечает итог сам.
    r = await client.patch(
        f"{URL}/letters/{ids[0]}", json={"status": "interested"}, headers={**admin, **idem()}
    )
    assert r.json()["status"] == "interested"


async def test_mailbox_error_pauses(
    client: AsyncClient, admin: dict[str, str], mailer: FakeMailer
) -> None:
    letters = await _setup(client, admin)
    x = letters[0]
    await client.patch(
        f"{URL}/letters/{x['id']}", json={"email": "b2b@shop.ru"}, headers={**admin, **idem()}
    )
    await client.post(f"{URL}/queue", json={"ids": [x["id"]]}, headers={**admin, **idem()})
    mailer.fail = MailError("Почта не пустила")
    assert await _db(lambda db: S.send_next(db, WORK)) == 0
    out = (await client.get(f"{URL}/settings", headers=admin)).json()
    assert out["last_error"] == "Почта не пустила" and out["queued"] == 1
    check = (await client.post(f"{URL}/check", headers={**admin, **idem()})).json()
    assert check["ok"] is False
    mailer.fail = None
    # Пауза 30 минут после сбоя, потом письмо уходит.
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(minutes=10))) == 0
    assert await _db(lambda db: S.send_next(db, WORK + timedelta(minutes=31))) == 1
    out = (await client.get(f"{URL}/settings", headers=admin)).json()
    assert out["last_error"] is None and out["queued"] == 0

    # Выключатель: выключено — не отправляем.
    await client.put(f"{URL}/settings", json={"on": False}, headers={**admin, **idem()})
    assert (await client.get(f"{URL}/settings", headers=admin)).json()["password_set"] is True
