import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.idempotency import IdempotencyMiddleware
from app.core.problems import install_problem_handlers
from app.core.protection import RateLimitMiddleware, SecurityHeadersMiddleware
from app.core.redis import get_redis
from app.modules.acts.router import router as acts_router
from app.modules.admin.kpi import router as kpi_router
from app.modules.admin.router import router as admin_router
from app.modules.ai.router import router as ai_router
from app.modules.auth.links import router as links_router
from app.modules.auth.router import router as auth_router
from app.modules.cameras.router import router as cameras_router
from app.modules.catalog.pricelists import router as pricelists_router
from app.modules.catalog.router import router as catalog_router
from app.modules.checklists.router import router as checklists_router
from app.modules.contracts.router import router as contracts_router
from app.modules.daily.router import router as daily_router
from app.modules.design.content import router as design_content_router
from app.modules.design.designer import router as designer_router
from app.modules.design.packs import router as design_packs_router
from app.modules.design.router import router as design_router
from app.modules.design.stores_router import router as stores_router
from app.modules.disputes.router import router as disputes_router
from app.modules.estimates.router import router as estimates_router
from app.modules.factory.router import router as factory_router
from app.modules.field.router import router as field_router
from app.modules.guide.router import router as guide_router
from app.modules.inspections.router import router as inspections_router
from app.modules.leads.router import router as leads_router
from app.modules.lux.router import router as lux_router
from app.modules.market.replace import router as replace_router
from app.modules.market.router import router as market_router
from app.modules.me.router import router as me_router
from app.modules.movein.router import router as movein_router
from app.modules.nadzor.router import router as nadzor_router
from app.modules.objects.crew import router as crew_router
from app.modules.objects.modules import router as object_modules_router
from app.modules.objects.router import router as objects_router
from app.modules.orgs.router import router as orgs_router
from app.modules.partners.router import router as partners_router
from app.modules.payments.router import router as payments_router
from app.modules.payments.terminal_router import router as payment_terminal_router
from app.modules.procurement.router import router as procurement_router
from app.modules.purchases.router import router as purchases_router
from app.modules.services.router import router as services_router
from app.modules.site.router import router as site_router
from app.modules.soul.curator import router as curator_router
from app.modules.soul.router import router as soul_router
from app.modules.store_mail.router import router as store_mail_router
from app.modules.techcards.router import router as techcards_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Умный ремонт API",
        version="0.1.0",
        description="API платформы «Умный ремонт». Суммы — целые копейки (RUB).",
        # Описание API на сервере пилота не публикуется: меньше подсказок для атакующего.
        openapi_url=None if settings.env == "prod" else "/api/v1/openapi.json",
        docs_url=None if settings.env == "prod" else "/api/docs",
        redoc_url=None,
    )
    install_problem_handlers(app)
    app.add_middleware(IdempotencyMiddleware)
    # Добавленный последним выполняется первым: лимит отсекает лишнее до всей остальной работы.
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    api = APIRouter(prefix="/api/v1")
    api.include_router(auth_router)
    api.include_router(links_router)
    api.include_router(me_router)
    api.include_router(partners_router)
    api.include_router(orgs_router)
    api.include_router(admin_router)
    api.include_router(kpi_router)
    api.include_router(objects_router)
    api.include_router(object_modules_router)
    api.include_router(crew_router)
    api.include_router(services_router)
    api.include_router(estimates_router)
    api.include_router(catalog_router)
    api.include_router(pricelists_router)
    api.include_router(field_router)
    api.include_router(checklists_router)
    api.include_router(techcards_router)
    api.include_router(daily_router)
    api.include_router(guide_router)
    api.include_router(cameras_router)
    api.include_router(market_router)
    api.include_router(replace_router)
    api.include_router(stores_router)
    api.include_router(designer_router)
    api.include_router(ai_router)
    api.include_router(factory_router)
    api.include_router(design_router)
    api.include_router(design_content_router)
    api.include_router(design_packs_router)
    api.include_router(lux_router)
    api.include_router(movein_router)
    api.include_router(soul_router)
    api.include_router(curator_router)
    api.include_router(inspections_router)
    api.include_router(payments_router)
    api.include_router(payment_terminal_router)
    api.include_router(store_mail_router)
    api.include_router(contracts_router)
    api.include_router(acts_router)
    api.include_router(disputes_router)
    api.include_router(procurement_router)
    api.include_router(purchases_router)
    api.include_router(leads_router)
    api.include_router(site_router)
    api.include_router(nadzor_router)

    @api.get("/health", tags=["system"], summary="Проверка работоспособности")
    async def health() -> dict[str, str]:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        await get_redis().ping()
        return {"status": "ok"}

    app.include_router(api)
    return app


app = create_app()
