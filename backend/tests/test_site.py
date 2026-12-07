"""Фирменный стиль: по умолчанию «Фаза», переключает только администратор."""

from httpx import AsyncClient

from tests.conftest import idem, login


async def test_brand_default_and_switch(client: AsyncClient, admin: dict[str, str]) -> None:
    r = await client.get("/api/v1/site/settings")
    assert r.status_code == 200
    assert r.json()["brand"] in ("faza", "ma", "tide", "titanium", "storony")

    r = await client.put(
        "/api/v1/admin/site/brand", json={"brand": "tide"}, headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    assert (await client.get("/api/v1/site/settings")).json()["brand"] == "tide"

    r = await client.put(
        "/api/v1/admin/site/brand", json={"brand": "faza"}, headers={**admin, **idem()}
    )
    assert (await client.get("/api/v1/site/settings")).json()["brand"] == "faza"

    audit = (
        await client.get("/api/v1/admin/audit-logs?entity_type=site_setting", headers=admin)
    ).json()["items"]
    assert any(a["action"] == "brand_changed" for a in audit)


async def test_brand_validation_and_access(client: AsyncClient, admin: dict[str, str]) -> None:
    r = await client.put(
        "/api/v1/admin/site/brand", json={"brand": "pink"}, headers={**admin, **idem()}
    )
    assert r.status_code == 422
    r = await client.put("/api/v1/admin/site/brand", json={"brand": "ma"}, headers=idem())
    assert r.status_code == 401
    user = await login(client, "+79160000777")
    r = await client.put(
        "/api/v1/admin/site/brand", json={"brand": "ma"}, headers={**user, **idem()}
    )
    assert r.status_code == 403


async def test_intake_switch(client: AsyncClient, admin: dict[str, str]) -> None:
    """«Приём заявок» выключен: новые телефоны и заявки не принимаются, старые входят."""
    known = await login(client, "+79160000778")
    assert known
    r = await client.put(
        "/api/v1/admin/site/intake", json={"open": False}, headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    try:
        assert (await client.get("/api/v1/site/settings")).json()["intake_open"] is False
        lead = {"audience": "client", "name": "Тест", "phone": "+79161112233", "consent": True}
        r = await client.post("/api/v1/leads", json=lead, headers=idem())
        assert r.status_code == 403 and r.json()["type"].endswith("intake-closed")
        r = await client.post("/api/v1/auth/otp", json={"phone": "+79160009999"})
        assert r.status_code == 403
        r = await client.post("/api/v1/auth/otp", json={"phone": "+79160000778"})
        assert r.status_code != 403  # уже зарегистрированный входит (429 — пауза между кодами)
        # Менять переключатель может только администратор.
        r = await client.put(
            "/api/v1/admin/site/intake", json={"open": True}, headers={**known, **idem()}
        )
        assert r.status_code == 403
    finally:
        await client.put(
            "/api/v1/admin/site/intake", json={"open": True}, headers={**admin, **idem()}
        )
    assert (await client.get("/api/v1/site/settings")).json()["intake_open"] is True


async def test_servis_page_switch(client: AsyncClient, admin: dict[str, str]) -> None:
    """Страница «Сервис и тарифы» по умолчанию включена, выключает только администратор."""
    assert (await client.get("/api/v1/site/settings")).json()["servis_page"] is True
    user = await login(client, "+79160000779")
    r = await client.put(
        "/api/v1/admin/site/servis-page", json={"on": False}, headers={**user, **idem()}
    )
    assert r.status_code == 403
    r = await client.put(
        "/api/v1/admin/site/servis-page", json={"on": False}, headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    try:
        assert (await client.get("/api/v1/site/settings")).json()["servis_page"] is False
    finally:
        await client.put(
            "/api/v1/admin/site/servis-page", json={"on": True}, headers={**admin, **idem()}
        )
    assert (await client.get("/api/v1/site/settings")).json()["servis_page"] is True
