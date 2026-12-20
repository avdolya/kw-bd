from fastapi import APIRouter

from api.dependencies.authentication import authentication_backend, fastapi_users
from api.schemas.user import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["Authentication"])
router.include_router(fastapi_users.get_register_router(UserRead, UserCreate))
router.include_router(fastapi_users.get_auth_router(authentication_backend))
