from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.auth.dependencies import get_current_user_ws
from app.core.websocket_manager import ws_manager
from app.database.session import SessionLocal

router = APIRouter(prefix="/ws", tags=["WebSockets"])


async def _authenticate_ws(websocket: WebSocket, token: str | None):
    db = SessionLocal()
    try:
        return get_current_user_ws(token, db)
    finally:
        db.close()


@router.websocket("/notifications")
async def ws_notifications(websocket: WebSocket, token: str | None = Query(default=None)):
    user = await _authenticate_ws(websocket, token)
    if not user:
        await websocket.close(code=4401)
        return
    room = f"user:{user.id}"
    await ws_manager.connect(room, websocket)
    try:
        await websocket.send_json({"type": "connected", "room": room})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(room, websocket)


@router.websocket("/research/{task_id}")
async def ws_research_task(
    websocket: WebSocket, task_id: uuid.UUID, token: str | None = Query(default=None)
):
    user = await _authenticate_ws(websocket, token)
    if not user:
        await websocket.close(code=4401)
        return
    room = f"task:{task_id}"
    await ws_manager.connect(room, websocket)
    try:
        await websocket.send_json({"type": "connected", "task_id": str(task_id)})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(room, websocket)


@router.websocket("/security")
async def ws_security_alerts(websocket: WebSocket, token: str | None = Query(default=None)):
    user = await _authenticate_ws(websocket, token)
    if not user or "administrator" not in user.role_names:
        await websocket.close(code=4403)
        return
    room = "security:alerts"
    await ws_manager.connect(room, websocket)
    try:
        await websocket.send_json({"type": "connected", "room": room})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(room, websocket)


@router.websocket("/analytics")
async def ws_analytics(websocket: WebSocket, token: str | None = Query(default=None)):
    user = await _authenticate_ws(websocket, token)
    if not user:
        await websocket.close(code=4401)
        return
    room = f"org:{user.organization_id}:analytics"
    await ws_manager.connect(room, websocket)
    try:
        await websocket.send_json({"type": "connected", "room": room})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(room, websocket)
