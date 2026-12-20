from fastapi import APIRouter

from api.endpoints.categories import router as categories_router
from api.endpoints.health import router as health_router
from api.endpoints.orders import router as orders_router
from api.endpoints.reports import router as reports_router
from api.endpoints.auth import router as auth_router
from api.endpoints.users import router as users_router
from api.endpoints.products import router as products_router
from api.endpoints.suppliers import router as suppliers_router
from api.endpoints.warehouses import router as warehouses_router
from api.endpoints.supplies import router as supplies_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(categories_router)
router.include_router(products_router)
router.include_router(warehouses_router)
router.include_router(suppliers_router)
router.include_router(supplies_router)
router.include_router(orders_router)
router.include_router(reports_router)
