"""行为分析报告与个体数补报的登记中心。

设计要点（对应业务口径）：
  - 发布（签发）时把当时的有效计数范围冻进快照，之后数据再变，
    旧报告按签发凭据回查仍是原统计，补报不覆盖已经发布的统计。
  - 补报走回执（receipt）：同一条观测的同一份补报重投只发同一张回执，
    只算一次计数资格，不会多出一个计数样次。
  - 补报登记与签发并发时由锁串行化，报告里记录「在途补报」清单，
    处理完在途补报后可从入口提交下一版。
  - 全部缺数时不产出均值，报告指标标记为不可签发，签发人据此决定
    能签部分指标还是要改签，以及下一版从哪里提交。
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from app.behavior_stats import (
    COUNTED,
    MISSING,
    build_behavior_stats,
    is_evidence,
    normalize_count_input,
    parse_count,
)
from app.store import store

MODULE = "behavior_observe"
DATA_ANALYSIS_MODULE = "data_analysis"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class BehaviorReportRegistry:
    """内存版报告/回执登记中心；换数据库时保持同样的幂等与不可变语义。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._reports: dict[int, dict[str, Any]] = {}
        self._report_seq = 0
        self._receipts: dict[str, dict[str, Any]] = {}
        self._receipt_seq = 0
        # 观测 id -> 已接受补报回执号，保证同一补报只算一次。
        self._accepted_by_observation: dict[int, str] = {}

    # ---- 观测取数 -------------------------------------------------------
    def _observations(self, species_name: str | None) -> list[dict[str, Any]]:
        rows = store.rows(MODULE)
        if not species_name:
            return list(rows)
        return [row for row in rows if species_name in str(row.get("观测对象", ""))]

    @staticmethod
    def _evidence_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [row for row in rows if is_evidence(row)]

    # ---- 报告 -----------------------------------------------------------
    def publish_report(self, species_name: str | None = None, *, title: str | None = None) -> dict[str, Any]:
        """按当前已递交证据样次发布一版分析报告，统计在签发瞬间冻结。"""
        with self._lock:
            rows = self._evidence_rows(self._observations(species_name))
            stats = build_behavior_stats(rows)
            self._report_seq += 1
            report_id = self._report_seq
            in_flight = [
                {
                    "observation_id": obs_id,
                    "receipt_no": self._accepted_by_observation[obs_id],
                }
                for obs_id in self._accepted_by_observation
                if any(int(row.get("id", 0)) == obs_id and not is_evidence(row) for row in self._observations(species_name))
            ]
            mean_available = bool(stats["mean_available"])
            signable_indicators = ["行为频次", "观测样次总量", "有效计数样次"]
            if mean_available:
                signable_indicators.append("群体均值")
            report = {
                "report_id": report_id,
                "title": title or f"行为模式分析报告 #{report_id}",
                "species": species_name or "",
                "version": report_id,
                "published_at": _now(),
                "status": "已签发",
                "snapshot": stats,
                # 有效计数范围是回查旧报告的凭据：报告与清单按同一批 id 取数。
                "valid_sample_ids": list(stats["valid_sample_ids"]),
                "missing_sample_ids": list(stats["missing_sample_ids"]),
                "zero_sample_ids": list(stats["zero_sample_ids"]),
                "mean_available": mean_available,
                "avg_group_size": stats["avg_group_size"],
                "in_flight_supplements": in_flight,
                "signable_indicators": signable_indicators,
                "signing_guidance": self._guidance(stats, in_flight),
            }
            self._reports[report_id] = report
            return report

    @staticmethod
    def _guidance(stats: dict[str, Any], in_flight: list[dict[str, Any]]) -> dict[str, Any]:
        if not stats["mean_available"]:
            return {
                "can_sign": False,
                "partial_signable": ["行为频次", "观测样次总量"],
                "need_resign": True,
                "reason": "有效计数样次为 0（全部缺数），不能写出群体均值假数据",
                "next_version_entry": "补齐个体数后在数据分析模块重新提交下一版报告",
            }
        return {
            "can_sign": True,
            "partial_signable": [],
            "need_resign": bool(in_flight),
            "reason": (
                "存在在途补报，处理回执后提交下一版"
                if in_flight else "指标齐备，可整体签发"
            ),
            "next_version_entry": "数据分析模块「提交报告」入口",
        }

    def get_report(self, report_id: int) -> dict[str, Any] | None:
        """按签发凭据回查；返回的是不可变快照，不随后续补报变化。"""
        with self._lock:
            report = self._reports.get(report_id)
            return dict(report) if report else None

    def list_reports(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(report) for report in self._reports.values()]

    # ---- 补报 -----------------------------------------------------------
    def submit_supplement(self, observation_id: int, value: Any) -> dict[str, Any]:
        """受理一条参与个体数补报，带幂等回执。

        同一条观测重复补报（并发/重投）只认第一次：发同一张回执、
        只取得一次计数资格。实际 0 与缺数在回执与观测里都能区分。
        """
        with self._lock:
            duplicate = self._receipts.get(self._receipt_key(observation_id))
            if duplicate is not None:
                return {
                    "accepted": False,
                    "duplicate": True,
                    "receipt": dict(duplicate),
                    "message": "该补报已受理，回执不变，不重复取得计数资格",
                }

            observation = store.find(MODULE, observation_id)
            if observation is None:
                return {"accepted": False, "duplicate": False, "error": f"观测记录 {observation_id} 不存在或已归档"}

            count, raw, count_status = normalize_count_input(value)
            self._receipt_seq += 1
            receipt_no = f"BC-{self._receipt_seq:04d}"
            receipt = {
                "receipt_no": receipt_no,
                "observation_id": observation_id,
                "submitted_value": value,
                "raw_value": raw,
                "count_value": count,
                "count_status": count_status,
                "is_actual_zero": count == 0,
                "accepted_at": _now(),
                "observation_status_before": observation.get("status"),
            }
            # 真正落到观测上：保留原始记载与缺数身份，实际 0 与空值可区分。
            history = observation.setdefault("补报历史", [])
            history.append({
                "receipt_no": receipt_no,
                "before_count": observation.get("参与个体数"),
                "before_raw": observation.get("原始记载", ""),
                "before_count_status": observation.get("计数状态"),
                "after_count": count,
                "after_raw": raw,
                "accepted_at": receipt["accepted_at"],
            })
            observation["参与个体数"] = count
            observation["原始记载"] = raw
            observation["计数状态"] = count_status
            if observation.get("status") == "待补充":
                # 补报后回到可递交状态，是否重新递交仍由业务动作决定，
                # 退回件不会因为补报自动取得已审计数资格。
                observation["status"] = "待提交"
                observation["pending"] = True
            receipt["observation_status_after"] = observation.get("status")

            self._receipts[self._receipt_key(observation_id)] = receipt
            self._accepted_by_observation[observation_id] = receipt_no
            return {"accepted": True, "duplicate": False, "receipt": receipt}

    def get_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        with self._lock:
            for receipt in self._receipts.values():
                if receipt["receipt_no"] == receipt_no:
                    return dict(receipt)
        return None

    def list_receipts(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(receipt) for receipt in self._receipts.values()]

    def pending_supplements(self) -> list[dict[str, Any]]:
        """待补清单：被退回补充的观测；它们不具备已审计数资格。"""
        with self._lock:
            rows = store.rows(MODULE)
            pending = []
            for row in rows:
                if row.get("status") != "待补充":
                    continue
                pending.append({
                    "observation_id": int(row.get("id", 0)),
                    "观测对象": row.get("观测对象", ""),
                    "行为类型": row.get("行为类型", ""),
                    "计数状态": row.get("计数状态", MISSING if parse_count(row.get("参与个体数")) is None else COUNTED),
                    "参与个体数": row.get("参与个体数"),
                    "原始记载": row.get("原始记载", ""),
                    "has_receipt": int(row.get("id", 0)) in self._accepted_by_observation,
                    "audit_qualified": False,
                })
            return pending

    @staticmethod
    def _receipt_key(observation_id: int) -> str:
        return f"obs:{observation_id}"


registry = BehaviorReportRegistry()
