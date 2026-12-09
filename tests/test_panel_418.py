"""4.3.18 的回归测试：关系页「显示全部」、统计分母、记忆类型下拉、目标回车。

三条都来自上一轮交付后的读法问题：分页只把几千人切成 50 行，找一个人仍然
是大海捞针；平均好感的分母没写出来；目标页只能点按钮、记忆没有类型过滤。
"""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from humanoid.panel_pages import RELATION_ALL_MAX, RELATION_PAGE_MAX
from tests.test_panel_417 import _Exp, _many
from tests.test_panel_relations import _core, _pages

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "views" / "panel" / "index.html"


def _mem_core(items, decisions=()):
    """经历/决策替身：只给面板读的两个入口，不牵扯角色状态。"""
    exp = SimpleNamespace(
        read=lambda limit=30: list(items)[:limit],
        count=lambda: len(items),
    )
    dec = SimpleNamespace(
        recent=lambda limit=8: list(decisions)[:limit],
        log_book=lambda: SimpleNamespace(pending=lambda n: []),
    )
    return SimpleNamespace(experience_store=exp, decision_store=dec)


class RelationAllTest(unittest.TestCase):
    def test_all_returns_every_row(self):
        pages = _pages(_core(_many(120)))
        first = pages.relations_payload("r1", limit=50)
        self.assertEqual(first["shown"], 50)
        self.assertTrue(first["has_more"])
        self.assertFalse(first["all"])
        whole = pages.relations_payload("r1", show_all=True)
        self.assertEqual(whole["shown"], 120)
        self.assertFalse(whole["has_more"])
        self.assertTrue(whole["all"])

    def test_all_still_honours_offset(self):
        pages = _pages(_core(_many(80)))
        out = pages.relations_payload("r1", show_all=True, offset=40)
        self.assertEqual(out["shown"], 40)
        self.assertEqual(out["offset"], 40)

    def test_all_cap_is_above_page_cap(self):
        self.assertGreater(RELATION_ALL_MAX, RELATION_PAGE_MAX)

    def test_all_respects_search(self):
        pages = _pages(_core(_many(60)))
        out = pages.relations_payload("r1", q="u-000", show_all=True)
        self.assertLess(out["shown"], 60)
        self.assertEqual(out["shown"], out["count"])

    def test_default_stays_paged(self):
        # 反证：不显式要求「全部」时仍然是 50 条一页，参数不能被内部变量吃掉
        pages = _pages(_core(_many(300)))
        out = pages.relations_payload("r1")
        self.assertEqual(out["shown"], 50)
        self.assertEqual(out["limit"], 50)
        self.assertTrue(out["has_more"])


class RelationStatsTest(unittest.TestCase):
    def test_with_value_counts_only_scored_rows(self):
        users = _many(10)
        users["u-blank"] = {"mood": {"libido": 3.0}}
        pages = _pages(_core(users))
        out = pages.relations_payload("r1")
        self.assertEqual(out["stats"]["count"], 11)
        self.assertEqual(out["stats"]["with_value"], 10)
        self.assertIsNotNone(out["stats"]["avg_affection"])

    def test_with_value_is_zero_when_nobody_scored(self):
        pages = _pages(_core({"u-x": {"mood": {"libido": 1.0}}}))
        out = pages.relations_payload("r1")
        self.assertEqual(out["stats"]["with_value"], 0)
        self.assertIsNone(out["stats"]["avg_affection"])
        self.assertIsNone(out["stats"]["max_affection"])

    def test_page_labels_show_denominator(self):
        html = PAGE.read_text(encoding="utf-8")
        self.assertIn("with_value", html)
        self.assertIn("人有数", html)


class MemoryKindTest(unittest.TestCase):
    def test_kinds_listed_from_data(self):
        items = [
            _Exp("2026-12-01 10:00", "chat", "她跟阿岚聊了雨天", "u1"),
            _Exp("2026-12-02 10:00", "proactive", "她自己想起要问晚饭", ""),
            _Exp("2026-12-03 10:00", "chat", "她记住了对方怕冷", "u2"),
        ]
        out = _pages(_mem_core(items)).memory_payload("r1")
        self.assertEqual(out["experience"]["kinds"], ["chat", "proactive"])

    def test_kind_filter_keeps_full_list(self):
        items = [
            _Exp("2026-12-01 10:00", "chat", "聊天", "u1"),
            _Exp("2026-12-02 10:00", "proactive", "主动", ""),
        ]
        out = _pages(_mem_core(items)).memory_payload("r1", kind="chat")
        self.assertEqual(out["experience"]["matched"], 1)
        # 下拉要列全部类型，不能只列过滤后的那一类，否则没法切回去
        self.assertEqual(out["experience"]["kinds"], ["chat", "proactive"])

    def test_page_has_kind_select(self):
        html = PAGE.read_text(encoding="utf-8")
        for token in ("memKind", "mem_kind", "全部类型"):
            self.assertIn(token, html)


class FrontWiringTest(unittest.TestCase):
    def setUp(self):
        self.html = PAGE.read_text(encoding="utf-8")

    def test_all_toggle_wired(self):
        for token in ("rel_all", "显示全部", "只看一页", "all=1"):
            self.assertIn(token, self.html)

    def test_goal_enter_bound(self):
        self.assertIn("goalQ", self.html)
        self.assertIn("goal_search", self.html)
        self.assertIn('t.id === "goalQ"', self.html)

    def test_paging_disabled_in_all_mode(self):
        self.assertIn("!rl.all", self.html)


if __name__ == "__main__":
    unittest.main()
