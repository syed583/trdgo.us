"""Takion monitoring routes. Admin only, except a user's own log. Read-only towards Takion: there is no route that
places, changes, cancels or closes anything."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, HTTPException, Request

import takion_connect as connect
import takion_sender as sender
import takion_service as svc
import takion_trading as trading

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


def _checked(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


def _small(request: Request) -> None:
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        raise HTTPException(status_code=413, detail="Request too large.")


def _name(request: Request) -> str:
    name = _user(request).get("username") or ""
    if not name:
        raise HTTPException(status_code=401, detail="Authentication required")
    return name


# ------------------------------------------------------------------------------- the signed-in user's own account
@router.get("/me")
def takion_me(request: Request) -> dict:
    return trading.my_view(_name(request))


@router.post("/me/pair-code")
def takion_pair_code(request: Request) -> dict:
    name = _name(request)
    if not connect.connector_enabled():
        raise HTTPException(status_code=409, detail="The Takion connector is not switched on for this server.")
    return connect.new_pair_code(name)


@router.post("/me/disconnect")
def takion_disconnect(request: Request) -> dict:
    name = _name(request)
    connect.disconnect(name)
    return trading.my_view(name)


@router.post("/me/settings")
def takion_settings(request: Request, payload: dict = Body(...)) -> dict:
    name = _name(request)
    _checked(lambda: connect.update_settings(name, payload))
    return trading.my_view(name)


# ------------------------------------------------------------------------------- owner
@router.get("/admin/users")
def takion_users(request: Request) -> dict:
    """Connection status only: no positions, quotes or settings of another user."""
    _admin(request)
    return {"status": "OK", "users": [connect.status(u) for u in connect.paired_users()],
            "symbol_map": connect.symbol_map(), "rules": connect.owner_rules(),
            "connector_enabled": connect.connector_enabled(), "approvals": connect.approvals(),
            "shared_feed": {"enabled": connect.feed_enabled(), "user": connect.feed_user(), "account": connect.feed_account(),
                            "detail": connect.feed_snapshot()[2]}}


@router.post("/admin/map")
def takion_map(request: Request, payload: dict = Body(...)) -> dict:
    _admin(request)
    return {"status": "OK", "symbol_map": _checked(
        lambda: connect.set_mapping(payload.get("symbol"), payload.get("takion_symbol")))}


@router.post("/admin/rules")
def takion_rules(request: Request, payload: dict = Body(...)) -> dict:
    _admin(request)
    return {"status": "OK", "rules": _checked(lambda: connect.set_owner_rules(payload))}


@router.post("/admin/approval")
def takion_approval(request: Request, payload: dict = Body(...)) -> dict:
    """Record (or, with remove=true, withdraw) the owner's written approval of one user's first live run."""
    admin = _admin(request)
    if payload.get("remove") is True:
        connect.remove_approval(str(payload.get("user") or ""))
    else:
        _checked(lambda: connect.add_approval(payload.get("user"), payload.get("account"), payload.get("symbol"),
                                              payload.get("quantity"), payload.get("date"), admin.get("username") or "admin"))
    return {"status": "OK", "approvals": connect.approvals()}


@router.post("/admin/arm")
def takion_arm(request: Request, payload: dict = Body(...)) -> dict:
    """The owner's signed arming of one approved run (or, with disarm=true, its withdrawal)."""
    admin = _admin(request)
    user = str(payload.get("user") or "")
    if payload.get("disarm") is True:
        connect.disarm(user)
    else:
        _checked(lambda: connect.arm(user, str(payload.get("date") or ""), payload.get("phrase"),
                                     admin.get("username") or "admin"))
    return {"status": "OK", "armed": [{k: v for k, v in a.items() if k != "signature"} for a in connect.armings()]}


# ------------------------------------------------------------------------------- the laptop connector
# Reached without a browser session (auth_service.is_public_path), only while TAKION_CONNECTOR_ENABLED=true.
def _connector_on() -> None:
    if not connect.connector_enabled():
        raise HTTPException(status_code=404, detail="Not found")


@router.post("/connector/pair")
def takion_connector_pair(request: Request, payload: dict = Body(...)) -> dict:
    _connector_on()
    _small(request)
    return {"status": "OK", "device_key": _checked(lambda: connect.pair(payload.get("code")))}


@router.post("/connector/snapshot")
def takion_connector_snapshot(request: Request, payload: dict = Body(...)) -> dict:
    """Data in, the symbol list out. No order or instruction is ever returned to a connector."""
    _connector_on()
    user = connect.user_of_key(request.headers.get("x-takion-device") or "")
    if not user:
        raise HTTPException(status_code=401, detail="Unknown or revoked device key.")
    _small(request)
    _checked(lambda: connect.receive(user, payload))
    trading.evaluate(user, datetime.now(svc.ET))
    return {"status": "OK", "symbols": connect.follow_list(user)}


def _sender_user(request: Request) -> str:
    _connector_on()
    if not sender.enabled():
        raise HTTPException(status_code=404, detail="Not found")
    user = connect.user_of_key(request.headers.get("x-takion-device") or "")
    if not user:
        raise HTTPException(status_code=401, detail="Unknown or revoked device key.")
    return user


@router.post("/connector/commands")
def takion_connector_commands(request: Request) -> dict:
    """The user's own queued order commands, each once, only while every gate passes. 404 while the sender is off."""
    return {"status": "OK", "commands": sender.pull(_sender_user(request))}


@router.post("/connector/report")
def takion_connector_report(request: Request, payload: dict = Body(...)) -> dict:
    user = _sender_user(request)
    _small(request)
    return {"status": "OK", "applied": _checked(lambda: sender.report(user, payload))}


@router.get("/me/log")
def takion_my_log(request: Request) -> dict:
    """A signed-in user's OWN dry-run rows, nothing else."""
    name = _user(request).get("username") or ""
    return {"status": "OK", "rows": svc.read_log(name) if name else [], "note": "dry run: no order is ever sent"}
