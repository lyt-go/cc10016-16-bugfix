"""缺数口径、分析报告与补报回执的端到端业务测试。

覆盖场景（对应业务叙述）：
  - 8 / 空 / 实际 0 三条觅食：频次 3，均值只按已计数样次算（8 与 0），
    缺数样次保留真实频次但不进均值分母；全部缺数时不能写假均值。
  - 观测详情保留原数与缺数身份，缺失与 0 可从回查结果区分。
  - 报告入口用有效样次清单核对可提交统计；报表与清单取数一致。
  - 报告快照冻结，数据同步/补报后旧报告按签发凭据回查不变。
  - 同一份补报并发/重投只算一次计数资格，不新增计数样次。
  - 退回补充件可在待补清单查询，但不具备已审计数资格。
  - 先在空值改成 4 前提交一版，再凭回执处理在途补报，最后核对旧报告分母。
"""
from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.behavior_reports import registry
from app.behavior_stats import COUNTED, MISSING, build_behavior_stats, parse_count
from app.store import store


def _make_observation(btype: str, count, *, status: str = "已提交", obs_id: int | None = None) -> dict:
    rows = store.rows("behavior_observe")
    new_id = obs_id or max((int(r.get("id", 0)) for r in rows), default=0) + 1
    entry = {
        "id": new_id,
        "status": status,
        "pending": status != "已审核",
        "abnormal": False,
        "观测对象": "测试物种-雪豹",
        "行为类型": btype,
        "起止时间": "2026-11-01 08:00~09:00",
        "参与个体数": count,
        "环境条件": "晴",
        "观测人": "考察组",
        "观测日期": "2026-11-01",
        "备注说明": "",
    }
    rows.append(entry)
    return entry


class TestMissingCountSemantics(unittest.TestCase):
    def setUp(self) -> None:
        # 每个用例用独立观测，避免跨用例污染。
        self.base_total = len(store.rows("behavior_observe"))
        self.row_8 = _make_observation("觅食", 8)
        self.row_empty = _make_observation("觅食", None)
        self.row_zero = _make_observation("觅食", 0)

    def tearDown(self) -> None:
        rows = store.rows("behavior_observe")
        del rows[self.base_total:]

    def test_three_foraging_records_frequency_and_mean(self):
        """8、空、0 三条觅食：频次为 3；均值只按有效计数样次（8 和 0）算。"""
        stats = build_behavior_stats(store.rows("behavior_observe")[self.base_total:])
        self.assertEqual(stats["frequency_total"], 3)
        self.assertEqual(stats["behavior_frequency"]["觅食"], 3)
        # 有效计数样次：8 与实际 0，共 2 条；空值缺数不进分母。
        self.assertEqual(stats["valid_sample_count"], 2)
        self.assertEqual(set(stats["valid_sample_ids"]), {self.row_8["id"], self.row_zero["id"]})
        self.assertEqual(stats["missing_sample_ids"], [self.row_empty["id"]])
        self.assertEqual(stats["zero_sample_ids"], [self.row_zero["id"]])
        # (8 + 0) / 2 = 4.0，而不是把空当 0 得到的 8/3 ≈ 2.67。
        self.assertEqual(stats["avg_group_size"], 4.0)
        self.assertTrue(stats["mean_available"])

    def test_missing_and_zero_distinguishable(self):
        """缺失与数值 0 在样次详情里必须能区分。"""
        stats = build_behavior_stats(store.rows("behavior_observe")[self.base_total:])
        zero_detail = next(d for d in stats["valid_samples"] if d["observation_id"] == self.row_zero["id"])
        missing_detail = next(d for d in stats["missing_samples"] if d["observation_id"] == self.row_empty["id"])
        self.assertEqual(zero_detail["计数状态"], COUNTED)
        self.assertEqual(zero_detail["参与个体数"], 0)
        self.assertEqual(missing_detail["计数状态"], MISSING)
        self.assertIsNone(missing_detail["参与个体数"])

    def test_all_missing_no_fake_mean(self):
        """全部缺数时不能写出假均值。"""
        rows = [
            {"id": 101, "行为类型": "休息", "status": "已提交", "参与个体数": None, "计数状态": MISSING},
            {"id": 102, "行为类型": "休息", "status": "已提交", "参与个体数": "", "原始记载": ""},
        ]
        stats = build_behavior_stats(rows)
        self.assertIsNone(stats["avg_group_size"])
        self.assertFalse(stats["mean_available"])
        self.assertEqual(stats["valid_sample_count"], 0)
        # 缺数不影响频次。
        self.assertEqual(stats["frequency_total"], 2)

    def test_parse_count_helpers(self):
        self.assertEqual(parse_count(8), 8)
        self.assertEqual(parse_count("0"), 0)
        self.assertIsNone(parse_count(None))
        self.assertIsNone(parse_count(""))
        self.assertIsNone(parse_count("未计数"))


class TestServiceCreateKeepsIdentity(unittest.TestCase):
    def setUp(self) -> None:
        self.base_total = len(store.rows("behavior_observe"))

    def tearDown(self) -> None:
        del store.rows("behavior_observe")[self.base_total:]

    def _service(self):
        from app.services import service_for
        return service_for("behavior_observe")

    def test_create_missing_keeps_raw_and_identity(self):
        """登记缺数观测：原数与缺数身份保留，不被改写成 0。"""
        service = self._service()
        entry, missing = service.create_entry({
            "观测对象": "雪豹", "行为类型": "觅食", "起止时间": "t", "参与个体数": "",
        })
        self.assertEqual(missing, [])
        self.assertIsNone(entry["参与个体数"])
        self.assertEqual(entry["计数状态"], MISSING)
        self.assertEqual(entry["原始记载"], "")

    def test_create_actual_zero_is_counted(self):
        """实际 0 是已计数样次。"""
        service = self._service()
        entry, _ = service.create_entry({
            "观测对象": "雪豹", "行为类型": "觅食", "起止时间": "t", "参与个体数": "0",
        })
        self.assertEqual(entry["参与个体数"], 0)
        self.assertEqual(entry["计数状态"], COUNTED)


class TestReportSnapshotAndSupplement(unittest.TestCase):
    def setUp(self) -> None:
        # registry 是进程级单例，用例前清空已发布报告与回执。
        with registry._lock:
            registry._reports.clear()
            registry._receipts.clear()
            registry._accepted_by_observation.clear()
            registry._report_seq = 0
            registry._receipt_seq = 0
        self.base_total = len(store.rows("behavior_observe"))
        self.row_8 = _make_observation("觅食", 8)
        self.row_empty = _make_observation("觅食", None)
        self.row_zero = _make_observation("觅食", 0)

    def tearDown(self) -> None:
        del store.rows("behavior_observe")[self.base_total:]
        with registry._lock:
            registry._reports.clear()
            registry._receipts.clear()
            registry._accepted_by_observation.clear()
            registry._report_seq = 0
            registry._receipt_seq = 0

    def test_effective_samples_entry_matches_report_and_list(self):
        """报告入口的有效样次清单与发布报表取数一致。"""
        service = registry  # noqa: F841
        from app.services import service_for
        svc = service_for("behavior_observe")
        entry_stats = svc.evidence_stats("测试物种-雪豹")
        report = registry.publish_report("测试物种-雪豹")
        self.assertEqual(report["valid_sample_ids"], entry_stats["valid_sample_ids"])
        self.assertEqual(report["snapshot"]["valid_sample_count"], entry_stats["valid_sample_count"])
        self.assertEqual(report["avg_group_size"], 4.0)
        # 观测清单里三条都在（缺数样次没被抹掉）。
        ids = {r["id"] for r in store.rows("behavior_observe")[self.base_total:]}
        self.assertEqual(set(report["snapshot"]["source_record_ids"]), ids)

    def test_snapshot_frozen_after_supplement_and_sync(self):
        """数据同步/补报后旧报告按签发凭据回查，统计不被覆盖。"""
        report_v1 = registry.publish_report("测试物种-雪豹")
        denominator_v1 = report_v1["snapshot"]["valid_sample_count"]
        self.assertEqual(denominator_v1, 2)

        # 事后把空值补成 4。
        result = registry.submit_supplement(self.row_empty["id"], 4)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["receipt"]["count_value"], 4)

        # 补报后重新取「当前」统计，分母变成 3。
        from app.services import service_for
        current = service_for("behavior_observe").evidence_stats("测试物种-雪豹")
        self.assertEqual(current["valid_sample_count"], 3)
        self.assertEqual(current["avg_group_size"], round((8 + 0 + 4) / 3, 2))

        # 旧报告回查仍是签发时的分母与均值。
        looked_up = registry.get_report(report_v1["report_id"])
        self.assertEqual(looked_up["snapshot"]["valid_sample_count"], 2)
        self.assertEqual(looked_up["avg_group_size"], 4.0)
        self.assertEqual(looked_up["valid_sample_ids"], report_v1["valid_sample_ids"])

    def test_duplicate_supplement_single_count_eligibility(self):
        """同一补报重投/并发只算一次计数资格，不新增计数样次。"""
        first = registry.submit_supplement(self.row_empty["id"], 4)
        self.assertTrue(first["accepted"])
        receipt_no = first["receipt"]["receipt_no"]

        # 顺序重投：同一张回执。
        second = registry.submit_supplement(self.row_empty["id"], 4)
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["receipt"]["receipt_no"], receipt_no)

        # 并发重投：仍只有一张回执、一次资格。
        outcomes: list[dict] = []
        threads = [
            threading.Thread(target=lambda: outcomes.append(registry.submit_supplement(self.row_empty["id"], 4)))
            for _ in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertTrue(all(o["receipt"]["receipt_no"] == receipt_no for o in outcomes))
        self.assertEqual(len(registry.list_receipts()), 1)

        from app.services import service_for
        stats = service_for("behavior_observe").evidence_stats("测试物种-雪豹")
        # 样次数仍是 3（8/补4/0），补报没有造出第四条计数样次。
        self.assertEqual(stats["sample_count"], 3)
        self.assertEqual(stats["valid_sample_count"], 3)

    def test_supplement_zero_vs_missing_in_receipt(self):
        """回执能区分实际 0 与缺数。"""
        zero_receipt = registry.submit_supplement(self.row_empty["id"], 0)
        self.assertTrue(zero_receipt["accepted"])
        self.assertTrue(zero_receipt["receipt"]["is_actual_zero"])
        self.assertEqual(zero_receipt["receipt"]["count_status"], COUNTED)

    def test_returned_observation_pending_list_no_audit_qualification(self):
        """退回补充件在待补清单可查，但不取得已审计数资格。"""
        from app.services import service_for
        svc = service_for("behavior_observe")
        svc.run_action(self.row_8["id"], "退回补充")
        pending = registry.pending_supplements()
        self.assertIn(self.row_8["id"], [item["observation_id"] for item in pending])
        item = next(item for item in pending if item["observation_id"] == self.row_8["id"])
        self.assertFalse(item["audit_qualified"])
        # 已递交证据统计不含退回件。
        stats = svc.evidence_stats("测试物种-雪豹")
        self.assertNotIn(self.row_8["id"], stats["source_record_ids"])

    def test_signing_guidance_all_missing(self):
        """全部缺数时报告明确不可签均值、提示改签与下一版入口。"""
        with registry._lock:
            registry._reports.clear()
            registry._report_seq = 0
        base = len(store.rows("behavior_observe"))
        try:
            m1 = _make_observation("休息", None)
            m2 = _make_observation("休息", None)
            m1["观测对象"] = "全缺数物种-藏狐"
            m2["观测对象"] = "全缺数物种-藏狐"
            report = registry.publish_report("全缺数物种-藏狐")
            self.assertFalse(report["mean_available"])
            self.assertIsNone(report["avg_group_size"])
            guidance = report["signing_guidance"]
            self.assertFalse(guidance["can_sign"])
            self.assertTrue(guidance["need_resign"])
            self.assertIn("下一版", guidance["next_version_entry"])
            self.assertNotIn("群体均值", report["signable_indicators"])
        finally:
            del store.rows("behavior_observe")[base:]

    def test_supplement_keeps_original_traceable(self):
        """补报后观测仍可查到原记载（数据同步后原记载不丢）。"""
        from app.store import store as _store
        registry.submit_supplement(self.row_empty["id"], 4)
        row = _store.find("behavior_observe", self.row_empty["id"])
        history = row["补报历史"]
        self.assertEqual(len(history), 1)
        self.assertIsNone(history[0]["before_count"])
        self.assertEqual(history[0]["after_count"], 4)
        self.assertEqual(row["原始记载"], "4")

    def test_in_flight_supplement_flagged_for_next_version(self):
        """退回件补报后处于待提交（在途），报告标注在途并指引下一版入口。"""
        from app.services import service_for
        svc = service_for("behavior_observe")
        # 退回缺数件并补报，状态回到待提交，尚未重新递交。
        svc.run_action(self.row_empty["id"], "退回补充")
        registry.submit_supplement(self.row_empty["id"], 4)
        report = registry.publish_report("测试物种-雪豹")
        in_flight_ids = [item["observation_id"] for item in report["in_flight_supplements"]]
        self.assertIn(self.row_empty["id"], in_flight_ids)
        self.assertTrue(report["signing_guidance"]["need_resign"])
        # 在途件未重新递交，不进本次证据统计。
        self.assertNotIn(self.row_empty["id"], report["valid_sample_ids"])

    def test_narrative_version_then_receipt_then_old_denominator(self):
        """完整叙述：空值改 4 前先发一版 → 回执处理在途补报 → 查旧报告分母。"""
        # 1) 先提交一版分析（此时空值仍是缺数，分母 2）。
        v1 = registry.publish_report("测试物种-雪豹", title="补报前版本")
        self.assertEqual(v1["snapshot"]["valid_sample_count"], 2)

        # 2) 通过回执处理在途补报：把空值补成 4。
        accepted = registry.submit_supplement(self.row_empty["id"], 4)
        receipt_no = accepted["receipt"]["receipt_no"]
        receipt = registry.get_receipt(receipt_no)
        self.assertEqual(receipt["count_value"], 4)

        # 3) 提交下一版，分母变为 3。
        v2 = registry.publish_report("测试物种-雪豹", title="补报后版本")
        self.assertEqual(v2["snapshot"]["valid_sample_count"], 3)
        self.assertEqual(v2["report_id"], v1["report_id"] + 1)

        # 4) 回查旧报告，分母仍是 2，补报不覆盖已发布统计。
        old = registry.get_report(v1["report_id"])
        self.assertEqual(old["snapshot"]["valid_sample_count"], 2)
        self.assertEqual(old["avg_group_size"], 4.0)
        self.assertEqual(registry.get_report(v2["report_id"])["avg_group_size"], 4.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
