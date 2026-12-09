"""自由台与诊断接口的回归测试（4.3.11）。

背景：自由台从四个数字输入框重做成六块，每块都必须落到插件既有的服务方法上；
诊断从两个列表重做成六块，每块都必须当场真读。这里锁住的是「不虚表」：
动作名与处理器一一对应、越界整批拒绝、面板记事真的进提示词、一块坏掉不塌整页。
"""

from __future__ import annotations

import re
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from humanoid.panel_api import FREE_ACTIONS, FREE_HANDLERS, PanelApi

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "views" / "panel" / "index.html"


class _Scope:
    """角色作用域的替身：只实现面板用到的那几个方法。"""

    def __init__(self, data=None):
        self.data = dict(data or {})
        self.dirty = 0

    def get_self(self, key, default=None):
        return self.data.get(key, default)

    def set_self(self, key, value):
        self.data[key] = value

    def mark_dirty(self):
        self.dirty += 1


class _Soma:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.applied = None
        self.resets = 0

    def set_values(self, changes):
        self.applied = dict(changes)
        self.values.update(changes)
        return dict(self.values)

    def reset(self):
        self.resets += 1
        self.values = {}
        return None

    def snapshot(self):
        return dict(self.values)


def _api():
    api = PanelApi(object(), None, ROOT)
    api._who = lambda: "tester"  # 测试里没有请求上下文
    return api


class FreeActionTableTest(unittest.TestCase):
    def test_every_action_maps_to_a_callable(self):
        for action, name in FREE_HANDLERS.items():
            self.assertTrue(callable(getattr(PanelApi, name, None)), action)

    def test_page_only_sends_known_actions(self):
        html = PAGE.read_text(encoding="utf-8")
        sent = set(re.findall(r'freeWrite\("([a-z_]+)"', html))
        sent |= set(re.findall(r"data-act='([a-z_]+)'", html))
        # 有些 data-act 走的是 handleNewAct 的分支（接入角色、导出、自我页操作…），
        # 它们不经过 freeWrite，所以白名单要并上页面里那些 act === "x" 的分支。
        branches = set(re.findall(r'act === "([a-z_]+)"', html))
        self.assertTrue(sent)
        self.assertEqual(sorted(sent - set(FREE_ACTIONS) - branches), [])

    def test_unknown_action_is_not_accepted(self):
        self.assertNotIn("affection_v2", FREE_ACTIONS)


class BodyWriteTest(unittest.TestCase):
    def test_out_of_range_rejects_whole_batch(self):
        soma = _Soma()
        out = _api()._free_body(SimpleNamespace(soma=soma), {"values": {"hunger": 120, "chill": 30}})
        self.assertIn("error", out)
        self.assertIsNone(soma.applied)

    def test_unknown_field_rejected(self):
        soma = _Soma()
        out = _api()._free_body(SimpleNamespace(soma=soma), {"values": {"asleep": 1}})
        self.assertIn("error", out)
        self.assertIsNone(soma.applied)

    def test_valid_values_apply(self):
        soma = _Soma()
        out = _api()._free_body(SimpleNamespace(soma=soma), {"values": {"hunger": 70}})
        self.assertNotIn("error", out)
        self.assertEqual(soma.applied, {"hunger": 70.0})

    def test_empty_values_rejected(self):
        out = _api()._free_body(SimpleNamespace(soma=_Soma()), {"values": {}})
        self.assertIn("error", out)


class NoteQueueTest(unittest.TestCase):
    def test_note_carries_ts_and_queues(self):
        scope = _Scope()
        out = _api()._free_note(SimpleNamespace(_scope=scope), {"text": "你上次说想去看海"})
        self.assertNotIn("error", out)
        queue = scope.data["panel_notes"]
        self.assertEqual(len(queue), 1)
        self.assertGreater(queue[0]["ts"], 0)

    def test_empty_note_rejected(self):
        out = _api()._free_note(SimpleNamespace(_scope=_Scope()), {"text": "  "})
        self.assertIn("error", out)

    def test_expired_notes_dropped_on_write(self):
        scope = _Scope({"panel_notes": [{"text": "旧话", "ts": time.time() - 7200}]})
        _api()._free_note(SimpleNamespace(_scope=scope), {"text": "新话"})
        self.assertNotIn("旧话", [n["text"] for n in scope.data["panel_notes"]])


class PanelNoteInjectionTest(unittest.TestCase):
    def _core(self):
        from .test_main_integration import main_module

        return main_module.HumanoidCore

    def test_note_reaches_prompt_block(self):
        core = SimpleNamespace(_scope=_Scope({"panel_notes": [{"text": "记得看海", "ts": time.time()}]}))
        self.assertIn("记得看海", self._core()._panel_note_block(object(), core))

    def test_expired_note_not_injected(self):
        core = SimpleNamespace(_scope=_Scope({"panel_notes": [{"text": "旧话", "ts": time.time() - 7200}]}))
        self.assertEqual(self._core()._panel_note_block(object(), core), "")

    def test_missing_scope_is_safe(self):
        self.assertEqual(self._core()._panel_note_block(object(), SimpleNamespace()), "")


class SafeBlockTest(unittest.TestCase):
    def test_exception_kept_inside_block(self):
        out = PanelApi._safe_block("health", lambda: 1 / 0)
        self.assertIn("_error", out)
        self.assertIn("ZeroDivisionError", out["_error"])

    def test_success_passes_through(self):
        self.assertEqual(PanelApi._safe_block("health", lambda: [1]), [1])


class HealthMatrixTest(unittest.TestCase):
    def test_flags_carry_level_and_text(self):
        api = _api()
        core = SimpleNamespace(
            char_name=lambda: "她",
            energy=SimpleNamespace(energy=9.0),
            soma=SimpleNamespace(
                snapshot=lambda: {"hunger": 92, "sleep_debt": 10, "discomfort": 0, "asleep": False}
            ),
            schedule=SimpleNamespace(
                status=lambda: {"slots": 0, "activity": "", "wake_at": ""},
                suspended_info=lambda: {},
            ),
        )
        api._role_ids = lambda: ["r1"]
        api._core = lambda rid: core
        rows = api._diag_health()
        self.assertEqual(len(rows), 1)
        levels = {f["level"] for f in rows[0]["flags"]}
        self.assertIn("bad", levels)
        self.assertTrue(all(f.get("text") for f in rows[0]["flags"]))


if __name__ == "__main__":
    unittest.main()