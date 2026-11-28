"""行为观测「参与个体数」缺数口径。

核心约定：
  - 缺数（未计数）：登记时没有数出参与个体数，内部用 ``None`` 表示，
    既不能当成 0 参与均值，也不能从清单里抹掉——它仍是一次真实行为样次，
    照常贡献行为频次。
  - 实际 0：真实记录到「没有参与个体」，是合法数值，照常参与算数平均。
  - 群体均值只对「有效计数样次」（已计数、含实际 0）求平均；
    全部缺数时返回 ``None``，不写假均值。
"""
from __future__ import annotations

from typing import Any

# 观测进入「已递交证据」范围的状态：待提交还没递交，待补充是被退回的，
# 退回件只能在待补清单里查，不能据此取得已审计数资格。
EVIDENCE_STATUSES = ("已提交", "已审核")
COUNTED = "已计数"
MISSING = "缺数"
COUNT_FIELD = "参与个体数"
RAW_FIELD = "原始记载"
COUNT_STATUS_FIELD = "计数状态"


def is_missing(value: Any) -> bool:
    """判断一个参与个体数取值是否为「缺数」。"""
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def parse_count(value: Any) -> int | None:
    """把登记值解析成整数个体数；无法计数时返回 None（缺数），不抛异常。"""
    if is_missing(value):
        return None
    if isinstance(value, bool):
        # bool 是 int 的子类，观测口径里不接受真假值当计数。
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    try:
        return int(text)
    except ValueError:
        try:
            # 容许 "8.0" 这类表单字符串，但非数值文本仍是缺数。
            return int(float(text))
        except ValueError:
            return None


def normalize_count_input(value: Any) -> tuple[int | None, str, str]:
    """登记/补报入参归一化，返回（个体数或 None、原始记载、计数状态）。"""
    raw = "" if value is None else str(value)
    count = parse_count(value)
    if count is None:
        return None, raw, MISSING
    return count, raw, COUNTED


def count_status_of(row: dict[str, Any]) -> str:
    """读取一条观测的计数状态，兼容没有显式标注的旧数据。"""
    status = row.get(COUNT_STATUS_FIELD)
    if status in (COUNTED, MISSING):
        return status
    return COUNTED if parse_count(row.get(COUNT_FIELD)) is not None else MISSING


def is_evidence(row: dict[str, Any]) -> bool:
    return row.get("status") in EVIDENCE_STATUSES


def build_behavior_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """对一组行为观测按缺数口径汇总。

    返回结构里每个样次都标明身份（已计数/缺数、是否实际 0、当前状态），
    报告快照与观测清单都以这里的有效样次清单为准，保证两处取数一致。
    """
    valid_samples: list[dict[str, Any]] = []
    missing_samples: list[dict[str, Any]] = []
    zero_samples: list[dict[str, Any]] = []
    behavior_frequency: dict[str, int] = {}

    for row in rows:
        row_id = int(row.get("id", 0))
        btype = str(row.get("行为类型", "未分类"))
        # 频次按样次计：缺数样次仍是一次真实观测，不能丢。
        behavior_frequency[btype] = behavior_frequency.get(btype, 0) + 1

        status = count_status_of(row)
        detail = {
            "observation_id": row_id,
            "行为类型": btype,
            "观测对象": row.get("观测对象", ""),
            "status": row.get("status", ""),
            COUNT_STATUS_FIELD: status,
            COUNT_FIELD: row.get(COUNT_FIELD),
            RAW_FIELD: row.get(RAW_FIELD, "" if row.get(COUNT_FIELD) is None else str(row.get(COUNT_FIELD))),
            "is_evidence": is_evidence(row),
        }
        if status == MISSING or parse_count(row.get(COUNT_FIELD)) is None:
            missing_samples.append(detail)
            continue
        value = parse_count(row.get(COUNT_FIELD))
        valid_samples.append(detail)
        if value == 0:
            zero_samples.append(detail)

    valid_ids = [item["observation_id"] for item in valid_samples]
    missing_ids = [item["observation_id"] for item in missing_samples]
    zero_ids = [item["observation_id"] for item in zero_samples]
    total_participants = sum(parse_count(item[COUNT_FIELD]) or 0 for item in valid_samples)
    valid_count = len(valid_samples)
    # 实际 0 一样进分母；全部缺数时给 None，绝不写假均值。
    avg_group_size = round(total_participants / valid_count, 2) if valid_count else None

    return {
        "sample_count": len(rows),
        "behavior_frequency": behavior_frequency,
        "frequency_total": sum(behavior_frequency.values()),
        "valid_sample_count": valid_count,
        "valid_sample_ids": valid_ids,
        "valid_samples": valid_samples,
        "missing_sample_count": len(missing_samples),
        "missing_sample_ids": missing_ids,
        "missing_samples": missing_samples,
        "zero_sample_ids": zero_ids,
        "zero_samples": zero_samples,
        "total_participants": total_participants,
        "avg_group_size": avg_group_size,
        "mean_available": valid_count > 0,
        "source_record_ids": [int(row.get("id", 0)) for row in rows],
    }
