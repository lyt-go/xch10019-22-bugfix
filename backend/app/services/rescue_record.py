"""救护记录领域服务。

状态严格按 待救护 → 救护中 → 已康复 → 已放归 依次流转，跳级动作一律拒绝并保留
原救护措施。放归确认成功后生成唯一的「放归确认回执」，行为观测工作台据此接收
放归后的野外跟踪。康复尚未返回时允许留一次放归待办（带计划与经办人），值守人
员离线期间不会丢失申请；实际放归生效前必须回查康复记录与个体是否正确。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 放归后跟踪类观测的行为类型关键词。
FOLLOW_UP_MARKER = "放归后跟踪"


class RescueRecordService(BaseModuleService):
    MODULE = "rescue_record"
    ENTITY = "救护档案"
    OPERATION_TERM = "开始救护"
    ACTION_HOLD = None
    LIST_FIELDS = ["救护对象", "发现地点", "伤病情況", "救护措施", "康复状态", "救护人", "救护日期", "备注说明"]
    REQUIRED_FIELDS = ["救护对象", "发现地点", "伤病情況"]
    STATUS_ORDER = ["待救护", "救护中", "已康复", "已放归"]
    ACTION_RULES = {"开始救护": "救护中", "记录康复": "已康复", "确认放归": "已放归"}
    NEGATIVE_ACTIONS = []

    # ---- 通用动作骨架的救护特化 ----
    def guard_transition(self, entry: dict[str, Any], action: str, target: str) -> str | None:
        """只允许沿 STATUS_ORDER 逐级流转，跳级拒绝且不改动任何字段。"""
        if entry.get("historical"):
            return "该档案为历史放归记录，仅可查阅，不能再办理状态流转"
        current_index = self.STATUS_ORDER.index(entry["status"])
        target_index = self.STATUS_ORDER.index(target)
        if target_index != current_index + 1:
            return (
                f"状态须按「{' → '.join(self.STATUS_ORDER)}」依次流转，"
                f"当前为「{entry['status']}」，不能直接执行「{action}」，原救护措施已保留"
            )
        return None

    def run_action(
        self,
        entry_id: int,
        action: str,
        context: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._run_action(entry_id, action, context or {})

    def _run_action(
        self,
        entry_id: int,
        action: str,
        context: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if entry.get("historical"):
            return None, "该档案为历史放归记录，仅可查阅，不能再办理状态流转"

        # 确认放归：康复未返回时走待办，已康复且个体核对一致才出回执。
        if action == "确认放归":
            return self._request_release(entry, context)

        violation = self.guard_transition(entry, action, target)
        if violation:
            return None, violation
        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = False
        note = str(context.get("note") or "").strip()
        if note:
            entry.setdefault("notes", []).append(
                {"action": action, "note": note}
            )
        return entry, f"{self.ENTITY}已{action}"

    # ---- 放归申请、待办与回执 ----
    @staticmethod
    def _clean_context(context: dict[str, Any]) -> dict[str, str]:
        return {
            "plan": str(context.get("plan") or "").strip(),
            "handler": str(context.get("handler") or "").strip(),
            "plan_date": str(context.get("plan_date") or "").strip(),
            "subject": str(context.get("subject") or "").strip(),
        }

    def _request_release(
        self, entry: dict[str, Any], context: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """处理确认放归请求，返回 (档案, 回执消息)。档案为 None 表示请求被拒绝。"""
        # 已放归：无论谁再点，都只承认第一次的成功回执，绝不重复登记。
        if entry.get("release_receipt"):
            receipt = entry["release_receipt"]
            return None, (
                f"该档案已放归，放归确认回执「{receipt['receipt_no']}」已存在，"
                "本次重复提交未再次登记，仅承认首次成功回执"
            )

        data = self._clean_context(context)
        todo = entry.get("release_todo")

        # 已康复：康复已成立，核对个体一致后立即放归并出回执。
        if entry["status"] == "已康复":
            if data["subject"] and data["subject"] != entry.get("救护对象"):
                return None, "核对失败：申请个体与档案救护对象不一致，已拒绝放归并保留待办"
            return self._complete_release(entry, data, todo)

        # 救护中：康复请求可能仍在处理、值守人员可能离线，只能留一次待办。
        if entry["status"] == "救护中":
            if todo:
                return entry, (
                    f"已有可继续的放归申请（待办 {todo['todo_no']}，经办人："
                    f"{todo['handler']}），请勿重复登记；待康复确认后由值守人员接续办理"
                )
            if not data["handler"]:
                return None, "放归计划缺少当日经办人，需队员确认回来后重新发起放归申请"
            entry["release_todo"] = self._build_todo(entry, data)
            return entry, (
                f"康复尚未返回，已留存一次放归待办（{entry['release_todo']['todo_no']}），"
                f"经办人：{data['handler']}；康复确认后可继续本次申请，无需重新发起"
            )

        # 待救护等更靠前状态：属于跳级，拒绝且不产生待办、不呈现已放归。
        return None, (
            "当前档案尚未开始救护，不能确认放归；需队员确认回来后按「开始救护 → 记录康复 → "
            "确认放归」重新发起，原救护措施已保留"
        )

    def _build_todo(
        self, entry: dict[str, Any], data: dict[str, str]
    ) -> dict[str, Any]:
        sequence = int(entry.get("release_seq", 0)) + 1
        entry["release_seq"] = sequence
        return {
            "todo_no": f"RT-{entry['id']:04d}-{sequence}",
            "entry_id": entry["id"],
            "救护对象": entry.get("救护对象"),
            "plan": data["plan"],
            "handler": data["handler"],
            "plan_date": data["plan_date"],
            "status": "待接续",
            "created_at": data["plan_date"],
        }

    def _build_receipt(
        self, entry: dict[str, Any], data: dict[str, str], sequence: int
    ) -> dict[str, Any]:
        handler = data["handler"] or entry.get("救护人") or "值守人员"
        return {
            "receipt_no": f"RR-{entry['id']:04d}-{sequence}",
            "entry_id": entry["id"],
            "救护对象": entry.get("救护对象"),
            "发现地点": entry.get("发现地点"),
            "放归计划": data["plan"] or (entry.get("release_todo") or {}).get("plan", ""),
            "放归经办人": handler,
            "放归日期": data["plan_date"]
            or (entry.get("release_todo") or {}).get("plan_date", ""),
            "康复状态": entry.get("康复状态"),
        }

    def _complete_release(
        self,
        entry: dict[str, Any],
        data: dict[str, Any],
        todo: dict[str, Any] | None,
    ) -> tuple[dict[str, Any] | None, str]:
        """实际放归生效：回查康复成立与个体正确后，写唯一回执并清理待办。"""
        if entry["status"] != "已康复":
            return None, "康复记录尚未成立，不能放归"  # 防御性分支，正常不会进入
        # 显式传入的核对个体优先；待办接续时以待办登记的个体回查档案。
        subject = data["subject"]
        if not subject and todo:
            subject = todo.get("救护对象", "")
        if subject and subject != entry.get("救护对象"):
            return None, "核对失败：申请个体与档案救护对象不一致，已拒绝放归并保留待办"

        sequence = int(entry.get("release_seq", 0)) or 1
        if todo:
            sequence = int(str(todo["todo_no"]).rsplit("-", 1)[-1])
        receipt = self._build_receipt(entry, data, sequence)
        entry["release_receipt"] = receipt
        entry["status"] = "已放归"
        entry["pending"] = False
        entry["abnormal"] = False
        if todo:
            todo["status"] = "已接续"
            todo["receipt_no"] = receipt["receipt_no"]
            entry["release_todo"] = None
            entry.setdefault("release_todo_history", []).append(todo)
        return entry, (
            f"放归确认成功，回执「{receipt['receipt_no']}」已登记，"
            "行为观测工作台可凭此回执登记放归后跟踪"
        )

    # ---- 待办查询与接续 ----
    def list_todos(self) -> list[dict[str, Any]]:
        return [
            row["release_todo"]
            for row in store.rows(self.MODULE)
            if row.get("release_todo")
        ]

    def get_todo(self, todo_no: str) -> dict[str, Any] | None:
        return next(
            (row["release_todo"] for row in store.rows(self.MODULE)
             if row.get("release_todo") and row["release_todo"]["todo_no"] == todo_no),
            None,
        )

    def review_todo(self, todo_no: str) -> dict[str, Any] | None:
        """值守人员打开待办时的回查结论：能否接续、个体是否正确、是否已有回访资格。"""
        todo = self.get_todo(todo_no)
        if todo is None:
            return None
        entry = store.find(self.MODULE, todo["entry_id"])
        if entry is None:
            return None
        rehab_ready = entry["status"] == "已康复"
        subject_match = todo.get("救护对象") == entry.get("救护对象")
        can_continue = rehab_ready and subject_match and not entry.get("release_receipt")
        follow_up_ready = bool(entry.get("release_receipt"))
        if can_continue:
            message = "康复已确认且个体核对一致，可接续本次放归申请"
        elif entry.get("release_receipt"):
            message = "该档案已存在放归回执，待办无需再次办理"
        elif not rehab_ready:
            message = "康复尚未确认返回，暂不能接续，待办继续保留"
        else:
            message = "待办个体与档案救护对象不一致，不能接续，需队员确认后重新发起"
        return {
            "todo": todo,
            "entry_id": entry["id"],
            "救护对象": entry.get("救护对象"),
            "status": entry["status"],
            "rehab_ready": rehab_ready,
            "subject_match": subject_match,
            "can_continue": can_continue,
            "follow_up_ready": follow_up_ready,
            "receipt_no": (entry.get("release_receipt") or {}).get("receipt_no"),
            "message": message,
        }

    def process_todo(
        self, todo_no: str, context: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            todo = self.get_todo(todo_no)
            if todo is None:
                return None, f"放归待办 {todo_no} 不存在或已办结"
            entry = store.find(self.MODULE, todo["entry_id"])
            if entry is None:
                return None, f"{self.ENTITY} {todo['entry_id']} 不存在或已归档"
            # 生效前再次回查：康复必须已成立、个体必须正确。
            if entry["status"] != "已康复":
                return None, "康复记录尚未成立，待办继续保留，不能放归"
            if todo.get("救护对象") != entry.get("救护对象"):
                return None, "待办个体与档案救护对象不一致，待办继续保留，需重新发起"
            data = self._clean_context(context or {})
            # 接续以待办登记的个体为核对依据；调用方若另传个体，必须与之相同。
            if data["subject"] and data["subject"] != todo.get("救护对象"):
                return None, "核对失败：申请个体与待办登记个体不一致，已拒绝放归并保留待办"
            data["subject"] = todo.get("救护对象", "")
            if not data["handler"]:
                data["handler"] = todo["handler"]
            if not data["plan_date"]:
                data["plan_date"] = todo.get("plan_date", "")
            if not data["plan"]:
                data["plan"] = todo.get("plan", "")
            return self._complete_release(entry, data, todo)

    # ---- 行为观测回访资格 ----
    def follow_up_eligibility(self, subject: str) -> dict[str, Any]:
        """行为观测工作台据此判断某救护个体能否登记放归后的首次野外观察。"""
        subject = (subject or "").strip()
        if not subject:
            return {
                "eligible": False,
                "subject": subject,
                "receipt_no": None,
                "message": "未提供观测对象，无法核对放归回执",
            }
        matches = [row for row in store.rows(self.MODULE) if row.get("救护对象") == subject]
        if not matches:
            return {
                "eligible": False,
                "subject": subject,
                "receipt_no": None,
                "message": "未找到该观测对象的救护档案，不能登记放归后跟踪",
            }
        # 同一观测对象可能有多份历史档案，以最新一份带成功回执的放归记录为准。
        match = next(
            (row for row in reversed(matches) if row.get("release_receipt")),
            None,
        )
        if match is None:
            return {
                "eligible": False,
                "subject": subject,
                "receipt_no": None,
                "message": (
                    "该救护个体尚未确认放归（无放归确认回执），"
                    "不产生可接收回访，暂不能登记放归后跟踪"
                ),
            }
        receipt = match["release_receipt"]
        return {
            "eligible": True,
            "subject": subject,
            "receipt_no": receipt["receipt_no"],
            "message": f"已核验放归回执「{receipt['receipt_no']}」，可登记放归后野外观察",
        }
