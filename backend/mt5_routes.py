"""MT5 auto-trading routes: operator only (the admin role, or the username in env MT5_OPERATOR). The password is read from
the request body once, handed to the bridge, and never stored in a response, a log line or the audit file."""
from __future__ import annotations

import os

from fastapi import APIRouter, Body, HTTPException, Request

import mt5_autotrade as AT

router = APIRouter(prefix="/api/mt5", tags=["mt5"])


def is_operator(user: dict | None) -> bool:
    if not user:
        return False
    if user.get("role") in ("admin", "super_admin"):
        return True
    op = (os.getenv("MT5_OPERATOR") or "").strip().lower()
    return bool(op) and (user.get("username") or "").strip().lower() == op


def _require_operator(request: Request) -> dict:
    import auth_service as auth
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    if not is_operator(user):
        raise HTTPException(status_code=403, detail="MT5 auto-trading is for the operator account only.")
    return user


@router.get("/status")
def mt5_status(request: Request) -> dict:
    _require_operator(request)
    return {"status": "OK", **AT.status(), "open_positions": list(AT.open_positions().values())}


@router.get("/audit-report")
def mt5_audit_report_route(request: Request, login: str = "") -> dict:
    """Read-only: one connected account's MT5 positions against our order log. Places and closes nothing."""
    _require_operator(request)
    import mt5_audit_report
    return mt5_audit_report.report(login)


@router.post("/connect")
def mt5_connect(request: Request, payload: dict = Body(...)) -> dict:
    _require_operator(request)
    try:
        login = int(str(payload.get("login") or "").strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="Account ID must be a number.")
    password = str(payload.get("password") or "")
    server = str(payload.get("server") or AT.DEFAULT_SERVER).strip() or AT.DEFAULT_SERVER
    if not password:
        raise HTTPException(status_code=422, detail="Password is required.")
    base_url = str(payload.get("base_url") or "").strip() or None
    res = AT.connect(login, password, server, remember=bool(payload.get("remember", True)), base_url=base_url)
    return {"status": "OK" if res.get("ok") else "FAILED", **{k: v for k, v in res.items() if k != "password"}, **AT.status()}


@router.post("/reconnect")
def mt5_reconnect(request: Request) -> dict:
    _require_operator(request)
    res = AT.reconnect_from_saved()
    return {"status": "OK" if res.get("ok") else "FAILED", **res, **AT.status()}


@router.post("/disconnect")
def mt5_disconnect(request: Request, payload: dict = Body(default={})) -> dict:
    _require_operator(request)
    res = AT.disconnect(forget=bool(payload.get("forget")))
    return {"status": "OK" if res.get("ok") else "FAILED", **res, **AT.status()}


@router.post("/pause")
def mt5_pause(request: Request, payload: dict = Body(default={})) -> dict:
    user = _require_operator(request)
    AT.set_paused(bool(payload.get("paused", True)), who=user.get("username") or "operator")
    return {"status": "OK", "paused": AT.paused()}


@router.get("/symbols")
def mt5_symbols(request: Request) -> dict:
    _require_operator(request)
    return {"status": "OK", **AT.mapping_rows(), "connected": AT.is_connected()}        # in-memory only: no broker call, no database query per poll


@router.post("/symbols/map")
def mt5_symbols_map(request: Request, payload: dict = Body(...)) -> dict:
    _require_operator(request)
    sym = str(payload.get("symbol") or "").strip().upper()
    if not sym:
        raise HTTPException(status_code=422, detail="symbol is required")
    res = AT.set_mapping(sym, payload.get("broker_symbol"), source="manual")
    return {**res, "map_status": res.get("status"), "status": "OK"}


@router.post("/symbols/exclude")
def mt5_symbols_exclude(request: Request, payload: dict = Body(...)) -> dict:
    """Operator switch: {"symbol": "CAT", "excluded": true|false}. Excluding drops the mapping; the symbol never trades."""
    user = _require_operator(request)
    sym = str(payload.get("symbol") or "").strip().upper()
    if not sym:
        raise HTTPException(status_code=422, detail="symbol is required")
    res = AT.set_excluded(sym, bool(payload.get("excluded", True)), who=str((user or {}).get("username") or (user or {}).get("email") or "operator"))
    return {"status": "OK" if res.get("ok") else "FAILED", **res, "map_status": AT.mapping_rows()}


@router.get("/settings")
def mt5_settings_get(request: Request) -> dict:
    """Operator settings (shares per trade, max open positions, daily loss %) and the per-symbol volume table."""
    _require_operator(request)
    return {"status": "OK", "settings": AT.mt5_settings(), "limits": AT.SETTINGS_LIMITS, "defaults": AT.SETTINGS_DEFAULTS, "sizing": AT.sizing_table(), "dry_run": AT.dry_run(), "halted": AT.halted()}


@router.post("/settings")
def mt5_settings_set(request: Request, payload: dict = Body(...)) -> dict:
    """Change the operator settings from the admin / MT5 page (no deploy). Validated and audited."""
    user = _require_operator(request)
    who = str((user or {}).get("username") or (user or {}).get("email") or "operator")
    res = AT.update_mt5_settings(payload or {}, who=who)
    return dict(res, status="OK" if res.get("ok") else "FAILED", sizing=AT.sizing_table())


@router.post("/close-all")
def mt5_close_all(request: Request) -> dict:
    """Operator button: close every open MT5 position of ours now; closes the broker refuses (market closed) are queued."""
    user = _require_operator(request)
    who = str((user or {}).get("username") or (user or {}).get("email") or "operator")
    res = AT.close_all(who=who)
    return dict(res, status="OK" if res.get("ok") else "FAILED")


@router.post("/symbols/refresh")
def mt5_symbols_refresh(request: Request) -> dict:
    """Re-read contract sizes and volume rules for every mapped symbol from the broker (fills the sizing table). Always audited."""
    user = _require_operator(request)
    who = str((user or {}).get("username") or (user or {}).get("email") or "operator")
    try:
        res = AT.refresh_broker_rules(who=who)
    except Exception as exc:  # noqa: BLE001
        AT.audit("ERROR", reason="rules refresh crashed: %s: %s" % (type(exc).__name__, exc), detail={"by": who})
        return {"status": "FAILED", "ok": False, "reason": type(exc).__name__, "detail": str(exc)[:300]}
    return dict(res, status="OK" if res.get("ok") else "FAILED")


@router.get("/symbols/raw")
def mt5_symbols_raw(request: Request, symbol: str = "AAPL") -> dict:
    """Operator diagnostics: the broker's raw SymbolParams answer for one symbol and what the bridge reads from it (read-only)."""
    _require_operator(request)
    res = AT.raw_symbol_params(symbol)
    return dict(res, status="OK" if res.get("ok") else "FAILED")


@router.get("/symbols/sizing")
def mt5_symbols_sizing(request: Request) -> dict:
    """The per-symbol volume table for the current shares-per-trade setting (from the stored mapping; no broker call)."""
    _require_operator(request)
    return {"status": "OK", **AT.sizing_table()}


@router.post("/symbols/automap")
def mt5_symbols_automap(request: Request) -> dict:
    _require_operator(request)
    res = AT.start_automap()
    return {"status": "OK" if res.get("ok") else "FAILED", **res}


@router.post("/symbols/verify")
def mt5_symbols_verify(request: Request, payload: dict = Body(...)) -> dict:
    _require_operator(request)
    return {"status": "OK", **AT.verify_broker_symbol(str(payload.get("broker_symbol") or "").strip())}


@router.get("/audit")
def mt5_audit(request: Request, limit: int = 200, event: str = "", symbol: str = "") -> dict:
    _require_operator(request)
    return {"status": "OK", "rows": AT.audit_rows(limit=limit, event=event or None, symbol=(symbol or "").upper() or None), "auto_trade": AT.auto_trade_enabled(), "paused": AT.paused(), "connected": AT.is_connected()}


@router.post("/reconcile")
def mt5_reconcile(request: Request) -> dict:
    _require_operator(request)
    res = AT.reconcile()
    return {"status": "OK" if res.get("ok") else "FAILED", **res}
