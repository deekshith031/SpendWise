"""Public pages: landing, terms and privacy."""

from fastapi import APIRouter, Depends, Request

from database.models import User
from helpers import templates
from session import get_current_user

router = APIRouter()


@router.get("/", name="landing")
async def landing(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "landing.html", {"user": user})


@router.get("/terms", name="terms")
async def terms_page(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "terms.html", {"user": user})


@router.get("/privacy", name="privacy")
async def privacy_page(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "privacy.html", {"user": user})
