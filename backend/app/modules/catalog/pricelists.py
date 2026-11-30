"""Прайсы бригад: у каждого подрядчика свои цены на работы.

Бригада скачивает шаблон (в нём уже перечислены работы, которые считает дизайн-проект, с
ценами платформы для ориентира), ставит свои цены и загружает файл. По этому прайсу считается
оценка дизайна, сравнение бригад и смета, которую заказчик собирает из дизайна.
"""

import io
import re
import uuid
from datetime import datetime

from fastapi import APIRouter, File, Request, Response, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.deps import Auth, CurrentUser, DbSession, client_ip
from app.core.problems import Problem
from app.domain.design import KIND_WORKS, ROUGH_WORKS, SECURITY_SYSTEMS
from app.models import ContractorProfile, Organization, PriceItem
from app.models.enums import EstimateItemCategory, OrgRole, OrgType

router = APIRouter(tags=["catalog"])

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_UPLOAD = 5 * 1024 * 1024
MAX_ROWS = 2000


def norm(title: str) -> str:
    """Название работы для сравнения: без регистра, «ё», лишних пробелов и знаков."""
    t = title.lower().replace("ё", "е")
    t = re.sub(r"[«»\"'().,;:]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def design_works() -> list[tuple[str, str, int]]:
    """Все работы, которые считает дизайн-проект: (название, ед., цена платформы ₽)."""
    seen: set[str] = set()
    out: list[tuple[str, str, int]] = []
    for rows in KIND_WORKS.values():
        for title, unit, rub in rows:
            if title not in seen:
                seen.add(title)
                out.append((title, unit, rub))
    for title, unit, rub, _basis, _k in ROUGH_WORKS:
        if title not in seen:
            seen.add(title)
            out.append((title, unit, rub))
    # Монтаж систем безопасности — их заказчик добавляет в ремонт галочкой.
    for system in SECURITY_SYSTEMS:
        for kind, title, unit, rub, _basis, _k in system["items"]:
            if kind == "work" and title not in seen:
                seen.add(title)
                out.append((title, unit, rub))
    return out


async def org_prices(db: AsyncSession, org_id: uuid.UUID | None) -> dict[str, int]:
    """Цены бригады по нормализованному названию работы."""
    if org_id is None:
        return {}
    rows = await db.execute(
        select(PriceItem.title, PriceItem.unit_price_kop).where(
            PriceItem.org_id == org_id, PriceItem.is_active.is_(True)
        )
    )
    return {norm(t): p for t, p in rows.all()}


async def platform_prices(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(
        select(PriceItem.title, PriceItem.unit_price_kop).where(
            PriceItem.org_id.is_(None), PriceItem.is_active.is_(True)
        )
    )
    return {norm(t): p for t, p in rows.all()}


async def org_name(db: AsyncSession, org: Organization) -> str:
    name = await db.scalar(
        select(ContractorProfile.display_name).where(ContractorProfile.org_id == org.id)
    )
    return name or org.legal_name


# ---------- доступ ----------


async def _contractor(db: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = await db.get(Organization, org_id)
    if org is None or org.deleted_at is not None or org.type != OrgType.contractor:
        raise Problem(404, "not-found", "Подрядчик не найден")
    return org


def _can_edit(current: CurrentUser, org_id: uuid.UUID) -> bool:
    return current.is_platform_admin or bool(
        current.roles_in_org(org_id) & {OrgRole.contractor_admin, OrgRole.estimator}
    )


# ---------- схемы ----------


class PriceRow(BaseModel):
    id: uuid.UUID
    title: str
    unit: str
    unit_price_kop: int
    in_design: bool  # эту работу считает дизайн-проект


class PriceListOut(BaseModel):
    org_id: uuid.UUID
    org_name: str
    can_edit: bool
    updated_at: datetime | None
    items: list[PriceRow]
    design_covered: int  # сколько работ дизайна есть в прайсе
    design_total: int


async def _list_out(db: AsyncSession, org: Organization, current: CurrentUser) -> PriceListOut:
    rows = list(
        (
            await db.execute(
                select(PriceItem)
                .where(PriceItem.org_id == org.id, PriceItem.is_active.is_(True))
                .order_by(PriceItem.title)
            )
        ).scalars()
    )
    design = {norm(t) for t, _u, _r in design_works()}
    have = {norm(r.title) for r in rows}
    return PriceListOut(
        org_id=org.id,
        org_name=await org_name(db, org),
        can_edit=_can_edit(current, org.id),
        updated_at=max((r.updated_at for r in rows), default=None),
        items=[
            PriceRow(
                id=r.id,
                title=r.title,
                unit=r.unit,
                unit_price_kop=r.unit_price_kop,
                in_design=norm(r.title) in design,
            )
            for r in rows
        ],
        design_covered=len(design & have),
        design_total=len(design),
    )


@router.get("/orgs/{org_id}/price-list", response_model=PriceListOut, summary="Прайс бригады")
async def get_price_list(org_id: uuid.UUID, current: Auth, db: DbSession) -> PriceListOut:
    org = await _contractor(db, org_id)
    if org.verified_at is None and not _can_edit(current, org.id):
        raise Problem(404, "not-found", "Подрядчик не найден")
    return await _list_out(db, org, current)


@router.get(
    "/orgs/{org_id}/price-list/template.xlsx",
    summary="Шаблон прайса (с текущими ценами бригады)",
    response_class=Response,
)
async def price_template(org_id: uuid.UUID, current: Auth, db: DbSession) -> Response:
    org = await _contractor(db, org_id)
    if not _can_edit(current, org.id):
        raise Problem(403, "forbidden", "Прайс ведут руководитель и сметчик бригады")
    own = {
        norm(r.title): r
        for r in (
            await db.execute(
                select(PriceItem).where(PriceItem.org_id == org.id, PriceItem.is_active.is_(True))
            )
        ).scalars()
    }
    platform = await platform_prices(db)
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Прайс"
    ws.append(["Наименование работы", "Ед. изм.", "Цена, ₽", "Ориентир платформы, ₽"])
    for c in ws[1]:
        c.font = Font(bold=True)
    listed: set[str] = set()
    for title, unit, rub in design_works():
        key = norm(title)
        listed.add(key)
        mine = own.get(key)
        ref = platform.get(key, rub * 100) / 100
        ws.append([title, unit, mine.unit_price_kop / 100 if mine else None, ref])
    for key, r in sorted(own.items()):
        if key not in listed:
            ws.append([r.title, r.unit, r.unit_price_kop / 100, None])
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 22
    out = io.BytesIO()
    wb.save(out)
    return Response(
        out.getvalue(),
        media_type=XLSX_TYPE,
        headers={"Content-Disposition": 'attachment; filename="prais-brigady.xlsx"'},
    )


class ImportOut(BaseModel):
    imported: int
    skipped: int
    problems: list[str]
    price_list: PriceListOut


def _num(v: object) -> float | None:
    if v is None:
        return None
    if isinstance(v, int | float):
        return float(v)
    text = re.sub(r"[\s ₽руб.]", "", str(v)).replace(",", ".")
    try:
        return float(text) if text else None
    except ValueError:
        return None


def parse_price_list(content: bytes) -> tuple[list[tuple[str, str, int]], list[str], int]:
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001
        raise Problem(
            422, "import-failed", "Не удалось открыть файл", "Нужен Excel (.xlsx)"
        ) from None
    ws = wb.worksheets[0]
    rows = [tuple(r) for r in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 20)]
    wb.close()
    cols: dict[str, int] = {}
    start = 0
    for i, r in enumerate(rows[:15]):
        found: dict[str, int] = {}
        for c, v in enumerate(r):
            t = str(v or "").strip().lower()
            if not t:
                continue
            if "title" not in found and t.startswith(("наимен", "работ", "вид работ")):
                found["title"] = c
            elif "unit" not in found and t.startswith("ед"):
                found["unit"] = c
            elif "price" not in found and t.startswith(("цена", "стоим", "расцен")):
                found["price"] = c
        if {"title", "unit", "price"} <= set(found):
            cols, start = found, i + 1
            break
    if not cols:
        raise Problem(
            422,
            "import-failed",
            "Не нашли столбцы «Наименование работы», «Ед. изм.» и «Цена»",
            "Скачайте шаблон прайса и заполните столбец «Цена».",
        )
    out: list[tuple[str, str, int]] = []
    problems: list[str] = []
    skipped = 0
    seen: set[str] = set()
    for n, r in enumerate(rows[start:], start=start + 1):

        def cell(key: str, r: tuple[object, ...] = r) -> object:
            i = cols[key]
            return r[i] if i < len(r) else None

        title = str(cell("title") or "").strip()
        if not title:
            continue
        price = _num(cell("price"))
        if price is None:
            skipped += 1  # цену не поставили — работу не делаем или договорная
            continue
        unit = str(cell("unit") or "").strip()
        if price <= 0 or price > 10_000_000:
            problems.append(f"Строка {n}: цена должна быть больше нуля")
            continue
        if not unit:
            problems.append(f"Строка {n}: нет единицы измерения")
            continue
        key = norm(title)
        if key in seen:
            problems.append(f"Строка {n}: «{title[:50]}» уже есть выше")
            continue
        seen.add(key)
        out.append((title[:500], unit[:20], round(price * 100)))
        if len(out) >= MAX_ROWS:
            break
    return out, problems, skipped


@router.post(
    "/orgs/{org_id}/price-list/import-xlsx",
    response_model=ImportOut,
    summary="Загрузить прайс бригады из Excel (заменяет прежний)",
)
async def import_price_list(
    org_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    file: UploadFile = File(...),
) -> ImportOut:
    org = await _contractor(db, org_id)
    if not _can_edit(current, org.id):
        raise Problem(403, "forbidden", "Прайс ведут руководитель и сметчик бригады")
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise Problem(413, "file-too-large", "Файл больше 5 МБ")
    rows, problems, skipped = parse_price_list(content)
    if not rows:
        raise Problem(
            422,
            "import-failed",
            "В файле нет ни одной цены",
            "Поставьте цены в столбце «Цена» напротив работ, которые делает бригада.",
        )
    # Прежние строки не удаляем (на них могут ссылаться сметы), а обновляем или выключаем.
    old = {
        norm(r.title): r
        for r in (await db.execute(select(PriceItem).where(PriceItem.org_id == org.id))).scalars()
    }
    keep: set[str] = set()
    for title, unit, kop in rows:
        key = norm(title)
        keep.add(key)
        item = old.get(key)
        if item is None:
            db.add(
                PriceItem(
                    org_id=org.id,
                    category=EstimateItemCategory.work,
                    title=title,
                    unit=unit,
                    unit_price_kop=kop,
                )
            )
        else:
            item.title, item.unit, item.unit_price_kop, item.is_active = title, unit, kop, True
    for key, item in old.items():
        if key not in keep:
            item.is_active = False
    audit(
        db,
        entity_type="organization",
        entity_id=org.id,
        action="price_list.imported",
        actor_id=current.id,
        ip=client_ip(request),
        new={"file": file.filename, "rows": len(rows), "skipped": skipped},
    )
    await db.commit()
    return ImportOut(
        imported=len(rows),
        skipped=skipped,
        problems=problems[:30],
        price_list=await _list_out(db, org, current),
    )
