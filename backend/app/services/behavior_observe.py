"""行为观测领域服务。

参与个体数是缺数敏感字段：登记时区分「未计数（缺数）」与「实际 0」，
缺数保留原记载与缺数身份，不被悄悄改写成 0，也不被踢出观测清单。
"""
from __future__ import annotations

from typing import Any

from app.behavior_reports import registry
from app.behavior_stats import build_behavior_stats, is_evidence, normalize_count_input
from app.services.base import BaseModuleService


class BehaviorObserveService(BaseModuleService):
    MODULE = "behavior_observe"
    ENTITY = "观测记录"
    OPERATION_TERM = "提交记录"
    LIST_FIELDS = ["观测对象", "行为类型", "起止时间", "参与个体数", "环境条件", "观测人", "观测日期", "备注说明"]
    REQUIRED_FIELDS = ["观测对象", "行为类型", "起止时间"]
    STATUS_ORDER = ["待提交", "已提交", "已审核", "待补充"]
    ACTION_RULES = {"提交记录": "已提交", "审核通过": "已审核", "退回补充": "待补充"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return None, missing
        count, raw, count_status = normalize_count_input(values.get("参与个体数"))
        # 缺数落 None 而不是 0；实际 0 保留为整数 0；原始文本另存以便回查。
        entry["参与个体数"] = count
        entry["原始记载"] = raw
        entry["计数状态"] = count_status
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is not None and action == "退回补充":
            # 退回件进入待补清单，原数与缺数身份原样保留，且不具备已审计数资格。
            entry["pending"] = True
        return entry, message

    def evidence_stats(self, species_name: str | None = None) -> dict[str, Any]:
        """按已递交证据样次取数；分析报表与观测清单共用同一口径。"""
        rows = self.list_entries(page=1, size=1_000_000)[0]
        if species_name:
            rows = [row for row in rows if species_name in str(row.get("观测对象", ""))]
        rows = [row for row in rows if is_evidence(row)]
        return build_behavior_stats(rows)

    def pending_supplements(self) -> list[dict[str, Any]]:
        return registry.pending_supplements()
