"""Takion monitoring routes. Admin only, except a user's own log. Read-only towards Takion: there is no route that
places, changes, cancels or closes anything."""
from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

import takion_service as svc

router = APIRouter(prefix="/api/takion", tags=["takion"])
MAX_BODY = 64 * 1024


def _user(request: Request) -> dict:
    import auth_service as auth
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def _admin(request: Request) -> dict:
    user = _user(request)
    if str(user.get("role") or "").strip().lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin only.")
    return user


@router.get("/admin")
def takion_admin(request: Request) -> dict:
    user = _admin(request)
    return svc.view(user.get("username") or "")


@router.post("/admin/mapping")
def takion_mapping(request: Request, payload: dict = Body(...)) -> dict:
    user = _admin(request)
    try:
        svc.save_mapping(user.get("username") or "", payload.get("symbols"), payload.get("quantity"),
                         payload.get("monitor") is True)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return svc.view(user.get("username") or "")


@router.post("/feed")
def takion_feed(request: Request, payload: dict = Body(...)) -> dict:
    """Accept the extension's snapshot. Admin session only. An unattended laptop feed would need its own key and
    an exception in the login gate; that is not built and needs the owner's approval."""
    by = _admin(request).get("username") or "admin"
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        raise HTTPException(status_code=413, detail="Snapshot too large.")
    try:
        svc.receive_snapshot(payload, by)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"status": "OK"}


@router.get("/me/log")
def takion_my_log(request: Request) -> dict:
    """A signed-in user's OWN dry-run rows, nothing else."""
    name = _user(request).get("username") or ""
    return {"status": "OK", "rows": svc.read_log(name) if name else [], "note": "dry run: no order is ever sent"}
