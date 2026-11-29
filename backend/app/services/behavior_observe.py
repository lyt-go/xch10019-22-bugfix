"""行为观测领域服务。

普通观测沿用通用登记骨架；放归后的野外跟踪（行为类型含「放归后跟踪」）必须凭
救护记录模块的成功放归确认回执才能登记，未确认放归的救护个体不产生可接收回访。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.rescue_record import FOLLOW_UP_MARKER, RescueRecordService
from app.store import store


class BehaviorObserveService(BaseModuleService):
    MODULE = "behavior_observe"
    ENTITY = "观测记录"
    OPERATION_TERM = "提交记录"
    ACTION_HOLD = None
    LIST_FIELDS = ["观测对象", "行为类型", "起止时间", "参与个体数", "环境条件", "观测人", "观测日期", "备注说明"]
    REQUIRED_FIELDS = ["观测对象", "行为类型", "起止时间"]
    STATUS_ORDER = ["待提交", "已提交", "已审核", "待补充"]
    ACTION_RULES = {"提交记录": "已提交", "审核通过": "已审核", "退回补充": "待补充"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            receipt_no = None
            if FOLLOW_UP_MARKER in str(values.get("行为类型") or ""):
                eligibility = RescueRecordService().follow_up_eligibility(
                    str(values.get("观测对象") or "")
                )
                if not eligibility["eligible"]:
                    # 复用 missing 通道不合适：这是业务拒绝而非缺字段，直接抛业务错误。
                    raise FollowUpRejected(eligibility["message"])
                receipt_no = eligibility["receipt_no"]
            entry, missing = self._create_entry(values)
            if entry is not None and receipt_no:
                # 基类只拷贝 LIST_FIELDS，回执编号作为关联凭证单独挂接。
                entry["放归回执编号"] = receipt_no
            return entry, missing


class FollowUpRejected(Exception):
    """放归后跟踪登记被拒：缺少成功放归回执。"""
