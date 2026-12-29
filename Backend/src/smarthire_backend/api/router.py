from fastapi import APIRouter

from smarthire_backend.api.routes.auth import router as auth_router
from smarthire_backend.api.routes.analyses import router as analyses_router
from smarthire_backend.api.routes.health import router as health_router
from smarthire_backend.api.routes.improvement_suggestions import router as improvement_suggestions_router
from smarthire_backend.api.routes.job_descriptions import router as job_descriptions_router
from smarthire_backend.api.routes.resumes import router as resumes_router
from smarthire_backend.api.routes.users import router as users_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(resumes_router)
api_router.include_router(job_descriptions_router)
api_router.include_router(analyses_router)
api_router.include_router(improvement_suggestions_router)
