"""Компания сама регистрируется, ставит цену за м² и после проверки видна в каталоге."""

from httpx import AsyncClient

from tests.conftest import idem, login
from tests.scenario import post

BOSS = "+79160000031"
OTHER = "+79160000032"
INN = "5260181598"


async def test_contractor_self_signup_and_price_m2(
    client: AsyncClient, admin: dict[str, str]
) -> None:
    boss = await login(client, BOSS)

    bad = await post(
        client,
        "/api/v1/organizations/register-contractor",
        boss,
        {"inn": "123", "legal_name": "ООО Тест"},
    )
    assert bad.status_code == 422

    resp = await post(
        client,
        "/api/v1/organizations/register-contractor",
        boss,
        {
            "inn": INN,
            "legal_name": "ООО «Ремонт Плюс»",
            "kind": "company",
            "display_name": "Ремонт Плюс",
            "city": "Москва",
        },
    )
    assert resp.status_code == 201, resp.text
    org = resp.json()
    assert org["verified_at"] is None

    # Руководитель новой компании — сам пользователь.
    me = (await client.get("/api/v1/me", headers=boss)).json()
    assert any(
        m["org_id"] == org["id"] and m["role"] == "contractor_admin" for m in me["memberships"]
    )

    # Вторую компанию тому же руководителю нельзя, чужой ИНН повторно — тоже.
    again = await post(
        client,
        "/api/v1/organizations/register-contractor",
        boss,
        {"inn": "0830166130", "legal_name": "ИП Второй"},
    )
    assert again.status_code == 409
    assert again.json()["type"] == "/problems/already-contractor"
    other = await login(client, OTHER)
    dup = await post(
        client,
        "/api/v1/organizations/register-contractor",
        other,
        {"inn": INN, "legal_name": "ООО Копия"},
    )
    assert dup.status_code == 409
    assert dup.json()["type"] == "/problems/inn-taken"

    # Витрина: цена за м² сохраняется, слишком маленькая — ошибка.
    prof = f"/api/v1/contractors/{org['id']}/profile"
    body = {
        "kind": "company",
        "display_name": "Ремонт Плюс",
        "city": "Москва",
        "specializations": ["electric"],
        "price_m2_kop": 950_000,
    }
    ok = await client.put(prof, json=body, headers={**boss, **idem()})
    assert ok.status_code == 200, ok.text
    assert ok.json()["price_m2_kop"] == 950_000
    low = await client.put(prof, json={**body, "price_m2_kop": 5_000}, headers={**boss, **idem()})
    assert low.status_code == 422
    # Чужой пользователь профиль не меняет.
    assert (await client.put(prof, json=body, headers={**other, **idem()})).status_code == 403

    # До проверки компании нет в каталоге, после проверки — есть, с ценой за м².
    cat = (await client.get("/api/v1/contractors", headers=other)).json()
    assert all(c["org_id"] != org["id"] for c in cat)
    await post(client, f"/api/v1/organizations/{org['id']}/verify", admin)
    cat = (await client.get("/api/v1/contractors", headers=other)).json()
    card = next(c for c in cat if c["org_id"] == org["id"])
    assert card["price_m2_kop"] == 950_000
    spec = (await client.get("/api/v1/market/specialists?category=company", headers=other)).json()
    assert next(s for s in spec if s["id"] == org["id"])["price_m2_kop"] == 950_000
