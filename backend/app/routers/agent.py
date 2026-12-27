"""智能体对话接口：SSE 流式返回（text/event-stream，每行 data: {json}）。"""
import json
from types import SimpleNamespace

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ..agent.graph import stream_chat
from ..deps import get_chain, get_current_user, get_settings
from ..models import User
from ..schemas import ChatIn

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/chat")
async def chat(body: ChatIn, request: Request, user: User = Depends(get_current_user),
               chain=Depends(get_chain), settings=Depends(get_settings)):
    # 快照当前用户，避免流式响应期间 DB 会话已关闭导致对象失效
    current_user = SimpleNamespace(id=user.id, role=user.role, username=user.username)
    message = body.message
    if body.loan_id is not None:
        message = f"{message}\n（当前上下文贷款 ID：{body.loan_id}）"
    session_factory = request.app.state.session_factory

    async def event_stream():
        async for event in stream_chat(message, current_user, session_factory, chain, settings):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
