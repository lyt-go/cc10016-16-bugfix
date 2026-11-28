"""行为分析报告与个体数补报接口。

承载缺数敏感的分析链路：
  GET  /api/behavior-analysis/effective-samples   群体均值的有效样次清单（提交前核对）
  GET  /api/behavior-analysis/pending-supplements 退回补充的待补清单
  POST /api/behavior-analysis/reports             发布/签发一版分析报告（快照冻结）
  GET  /api/behavior-analysis/reports             报告列表（下一版从这里进入）
  GET  /api/behavior-analysis/reports/{id}        按签发凭据回查旧报告统计
  POST /api/behavior-analysis/observations/{id}/supplement  个体数补报（带幂等回执）
  GET  /api/behavior-analysis/receipts/{receipt_no}         回执处理在途补报
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.behavior_reports import registry
from app.services import service_for

router = APIRouter(prefix="/api/behavior-analysis", tags=["行为分析报告"])


class ReportPayload(BaseModel):
    species: str | None = None
    title: str | None = None


class SupplementPayload(BaseModel):
    # None / 空串 = 缺数（未计数）；0 = 实际记录 0；非空整数 = 补报个体数。
    value: Any = Field(default=None)


@router.get("/effective-samples")
def get_effective_samples(species: str | None = None) -> dict[str, Any]:
    """有效样次清单：报表与观测清单按同一份 id 清单取数。"""
    service = service_for("behavior_observe")
    stats = service.evidence_stats(species)
    return {
        "species": species or "",
        "stats": stats,
        "mean_available": stats["mean_available"],
        "avg_group_size": stats["avg_group_size"],
        "can_submit": stats["valid_sample_count"] > 0,
    }


@router.get("/pending-supplements")
def get_pending_supplements() -> dict[str, Any]:
    """退回补充的观测在待补清单查询；它们没有已审计数资格。"""
    items = registry.pending_supplements()
    return {"items": items, "total": len(items)}


@router.post("/reports")
def publish_report(payload: ReportPayload) -> dict[str, Any]:
    """签发一版分析报告，统计在签发瞬间冻结，补报不覆盖已发布统计。"""
    report = registry.publish_report(payload.species, title=payload.title)
    return {"ok": True, "report": report}


@router.get("/reports")
def list_reports() -> dict[str, Any]:
    reports = registry.list_reports()
    return {"items": reports, "total": len(reports)}


@router.get("/reports/{report_id}")
def get_report(report_id: int) -> dict[str, Any]:
    report = registry.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"分析报告 {report_id} 不存在或已归档")
    return report


@router.post("/observations/{observation_id}/supplement")
def submit_supplement(observation_id: int, payload: SupplementPayload) -> dict[str, Any]:
    """个体数补报；同一条观测的补报重投只发同一张回执，只算一次计数资格。"""
    result = registry.submit_supplement(observation_id, payload.value)
    if not result.get("accepted") and not result.get("duplicate"):
        raise HTTPException(status_code=404, detail=result.get("error", "补报受理失败"))
    return {"ok": True, **result}


@router.get("/receipts/{receipt_no}")
def get_receipt(receipt_no: str) -> dict[str, Any]:
    receipt = registry.get_receipt(receipt_no)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"回执 {receipt_no} 不存在")
    return receipt


@router.get("/receipts")
def list_receipts() -> dict[str, Any]:
    receipts = registry.list_receipts()
    return {"items": receipts, "total": len(receipts)}
