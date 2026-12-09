"""设置页数据源与面板功耗的回归测试。

两个真机故障：
1) 4.3.11 的 load_schema 只认 {"plugin_config_schema": {"items": ...}} 这种包装，
   而本插件的 _conf_schema.json 顶层直接就是 key -> {...}，于是设置页显示
   「共 0 项配置」（用户截图反馈）。
2) 面板原来每张卡片都挂 backdrop-filter，背景还有三团永不停止的全屏动画，
   笔记本 GPU 一直跑满（用户反馈「面板对设备 gpu 消耗太高」）。改成静态光斑 +
   预混半透明之后不再占合成器。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from humanoid.panel_api import SETTING_GROUPS, group_of, load_schema

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "_conf_schema.json"
PAGE = ROOT / "views" / "panel" / "index.html"


class LoadSchemaTest(unittest.TestCase):
    def test_flat_schema_is_read(self):
        """真机形态：顶层就是 key -> {type, default, description}。"""
        items = load_schema(ROOT)
        raw = json.loads(SCHEMA.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(items), len(raw))
        self.assertGreater(len(items), 100)
        for key in raw:
            self.assertIn(key, items)

    def test_wrapped_schema_is_read(self):
        payload = {"plugin_config_schema": {"items": {"alpha": {"type": "bool", "default": True}}}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "_conf_schema.json").write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(load_schema(Path(tmp)), {"alpha": {"type": "bool", "default": True}})

    def test_items_wrapper_is_read(self):
        payload = {"items": {"beta": {"type": "int", "default": 3}}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "_conf_schema.json").write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(load_schema(Path(tmp)), {"beta": {"type": "int", "default": 3}})

    def test_missing_dir_returns_empty(self):
        self.assertEqual(load_schema(None), {})
        self.assertEqual(load_schema(ROOT / "no_such_dir"), {})

    def test_every_key_has_a_group(self):
        """任何一项都不许掉进 other——other 组没有说明，排在最后。"""
        orphans = [key for key in load_schema(ROOT) if group_of(key) == "other"]
        self.assertEqual(orphans, [])

    def test_groups_have_unique_ids_and_titles(self):
        ids = [gid for gid, _t, _p, _n in SETTING_GROUPS]
        self.assertEqual(len(ids), len(set(ids)))
        titles = [title for _g, title, _p, _n in SETTING_GROUPS]
        self.assertEqual(len(titles), len(set(titles)))


class PanelPowerTest(unittest.TestCase):
    """面板不许有任何常驻的合成开销：打开就停在那儿，GPU 该回 0。"""

    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")

    def test_no_backdrop_filter(self):
        self.assertNotIn("backdrop-filter", self.html)

    def test_no_infinite_animation(self):
        self.assertNotIn("infinite", self.html)

    def test_background_orbits_are_static(self):
        """三团光斑保留（视觉靠它），但一行都不许挂 animation。"""
        lines = [ln for ln in self.html.splitlines() if ".aurora i:nth-child" in ln]
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertNotIn("animation", line)

    def test_intro_layer_is_removed_after_animation(self):
        self.assertIn("removeChild(intro)", self.html)
        self.assertIn("visibilitychange", self.html)

    def test_hidden_class_pauses_animations(self):
        self.assertIn("hc-hidden", self.html)
