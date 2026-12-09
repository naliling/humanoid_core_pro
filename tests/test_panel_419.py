"""4.3.19 的回归测试：bootstrap 读到的是方法而不是属性。

真实 CoreFacade 的 api_version / capabilities 是普通方法（humanoid/api.py 里没有
@property），旧代码 getattr 拿到绑定方法再 list() 就 TypeError，bootstrap 500，
页面 boot() 拿不到 roles，十一个页签全空。旧测试的假门面没定义这两个成员，
默认值恰好让问题不可见——这里把假门面的签名改成和真实门面一致。
"""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from humanoid.panel_api import PanelApi

ROOT = Path(__file__).resolve().parent.parent


class _MethodFacade:
    """与 CoreFacade 一致：这两个是可调用的方法，不是属性。"""

    def api_version(self):
        return 3

    def capabilities(self):
        return ["brief", "psyche"]


class _AttrFacade:
    """将来若改成属性也要照常工作——助手不能只认一种形态。"""

    api_version = 4
    capabilities = ["brief"]


class _RaisingFacade:
    def api_version(self):
        raise RuntimeError("boom")

    @property
    def capabilities(self):
        raise RuntimeError("boom")


def _api(facade):
    live = SimpleNamespace(role_id="r1", char_name=lambda: "娜莉灵")
    plugin = SimpleNamespace(
        facade=lambda: facade,
        role_manager=SimpleNamespace(
            get_all=lambda: [live],
            get_existing=lambda rid: live if rid == "r1" else None,
            _preset_role_ids=lambda: ["r2"],
            _known_role_ids=lambda: [],
        ),
        _config=SimpleNamespace(preset_role_ids=["r2"]),
        _state_store=SimpleNamespace(path=None, data=None),
    )
    api = PanelApi(plugin, None, ROOT)
    api._who = lambda: "tester"
    return api


class BootstrapFacadeTest(unittest.TestCase):
    def test_methods_are_called_not_serialised(self):
        out = asyncio.run(_api(_MethodFacade()).h_bootstrap())
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["data"]["api_version"], 3)
        self.assertEqual(out["data"]["capabilities"], ["brief", "psyche"])

    def test_response_is_json_serialisable(self):
        # 旧代码把绑定方法塞进返回体，这里会在 json.dumps 时炸出来
        out = asyncio.run(_api(_MethodFacade()).h_bootstrap())
        text = json.dumps(out, ensure_ascii=False)
        self.assertIn("brief", text)

    def test_plain_attributes_still_work(self):
        out = asyncio.run(_api(_AttrFacade()).h_bootstrap())
        self.assertEqual(out["data"]["api_version"], 4)
        self.assertEqual(out["data"]["capabilities"], ["brief"])

    def test_failing_getters_fall_back(self):
        out = asyncio.run(_api(_RaisingFacade()).h_bootstrap())
        self.assertEqual(out["status"], "ok")
        self.assertIsNone(out["data"]["api_version"])
        self.assertEqual(out["data"]["capabilities"], [])

    def test_no_facade_is_fine(self):
        out = asyncio.run(_api(None).h_bootstrap())
        self.assertEqual(out["status"], "ok")
        self.assertIsNone(out["data"]["api_version"])
        self.assertEqual(out["data"]["capabilities"], [])

    def test_roles_listed(self):
        out = asyncio.run(_api(_MethodFacade()).h_bootstrap())
        ids = [row["role_id"] for row in out["data"]["roles"]]
        self.assertIn("r1", ids)
        self.assertEqual(out["data"]["roles"][0]["char_name"], "娜莉灵")
        self.assertTrue(out["data"]["roles"][0]["live"])


class ValueOfTest(unittest.TestCase):
    def test_helper_handles_all_three_shapes(self):
        api = _api(None)
        self.assertEqual(api._value_of(_MethodFacade(), "api_version", None), 3)
        self.assertEqual(api._value_of(_AttrFacade(), "api_version", None), 4)
        self.assertEqual(api._value_of(object(), "missing", "dflt"), "dflt")

    def test_helper_swallows_exceptions(self):
        api = _api(None)
        self.assertIsNone(api._value_of(_RaisingFacade(), "api_version", None))
        self.assertEqual(api._value_of(_RaisingFacade(), "capabilities", []), [])


class RealFacadeContractTest(unittest.TestCase):
    def test_real_facade_members_are_methods(self):
        # 锁住「真实门面这两个成员是什么形态」：形态变了这条会先失败，
        # 而不是等到真机上 bootstrap 500
        from humanoid.api import CoreFacade

        self.assertTrue(callable(getattr(CoreFacade, "api_version", None)))
        self.assertTrue(callable(getattr(CoreFacade, "capabilities", None)))

    def test_page_reads_bootstrap_roles(self):
        html = (ROOT / "views" / "panel" / "index.html").read_text(encoding="utf-8")
        self.assertIn("bootstrap", html)


class PageErrorSurfaceTest(unittest.TestCase):
    """bootstrap 500 时页面不能只闪一个 toast 就留白。"""

    def _html(self):
        return (ROOT / "views" / "panel" / "index.html").read_text(encoding="utf-8")

    def test_boot_remembers_error(self):
        html = self._html()
        self.assertIn("bootError", html)
        self.assertIn("state.bootError = String(", html)

    def test_empty_state_renders_error_card(self):
        html = self._html()
        self.assertIn("初始化失败了", html)
        self.assertIn("errCard", html)

    def test_reload_reruns_bootstrap(self):
        html = self._html()
        self.assertIn('go === "reload"' , html)
        self.assertIn("boot(); return;", html)


class BootstrapRouteContractTest(unittest.TestCase):
    def test_bootstrap_route_registered_with_panel_prefix(self):
        api = _api(None)
        names = [row[1] for row in api.routes()]
        self.assertIn("bootstrap", names)


if __name__ == "__main__":
    unittest.main()
