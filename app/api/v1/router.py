from fastapi import APIRouter

from app.api.v1 import (
    admin,
    ai,
    auth,
    catalog,
    documents,
    dsa,
    health,
    learner,
    roadmaps,
    studio_integration,
    users,
    video_admin,
    videos,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(learner.router)
api_router.include_router(ai.router)
api_router.include_router(catalog.router)
api_router.include_router(dsa.router)
api_router.include_router(roadmaps.router)
api_router.include_router(documents.router)
api_router.include_router(admin.router)
api_router.include_router(video_admin.router)
api_router.include_router(videos.router)
api_router.include_router(studio_integration.router)
