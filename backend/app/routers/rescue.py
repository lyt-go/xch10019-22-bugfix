"""救护记录专属接口：放归待办、接续回查与行为观测回访资格。

通用资源接口仍走 resource 路由；这里只承载救护领域特有的放归流程，路由层不做
业务判断，全部逻辑在 RescueRecordService 内。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas import ActionResult
from app.services.rescue_record import RescueRecordService

router = APIRouter(prefix="/api/rescue_record", tags=["救护放归"])
service = RescueRecordService()


class ReleaseContext(BaseModel):
    plan: str = ""
    handler: str = ""
    plan_date: str = ""
    subject: str = ""
    note: str | None = None


class EligibilityQuery(BaseModel):
    subject: str


@router.get("/release-todos")
def list_release_todos() -> dict[str, Any]:
    todos = service.list_todos()
    return {"items": todos, "total": len(todos)}


@router.get("/release-todos/{todo_no}/review")
def review_release_todo(todo_no: str) -> dict[str, Any]:
    result = service.review_todo(todo_no)
    if result is None:
        raise HTTPException(status_code=404, detail=f"放归待办 {todo_no} 不存在或已办结")
    return result


@router.post("/release-todos/{todo_no}/process", response_model=ActionResult)
def process_release_todo(todo_no: str, payload: ReleaseContext) -> ActionResult:
    entry, message = service.process_todo(todo_no, payload.model_dump())
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/follow-up-eligibility")
def follow_up_eligibility(payload: EligibilityQuery) -> dict[str, Any]:
    return service.follow_up_eligibility(payload.subject)
