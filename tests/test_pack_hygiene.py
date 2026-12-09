"""发布包洁净度：运行时产物与测试输出不许进源码树，更不许进 zip。

历史上已经三次把 `panel_audit.jsonl` 打进包：测试把仓库根当成 PanelApi 的数据
目录，审计文件就写在源码树里，打包脚本又照单全收。这里同时锁三件事——
审计拒写插件目录、打包脚本按名字拦住、仓库根不留这类文件。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from humanoid.panel_api import PanelApi, PanelAudit

ROOT = Path(__file__).resolve().parent.parent
PACK_SCRIPT = ROOT.parent.parent / "misc" / "_dev" / "pack_hc.py"


class RepoResidueTest(unittest.TestCase):
    def test_no_audit_file_at_repo_root(self):
        leftovers = [p.name for p in ROOT.glob("panel_audit.jsonl*")]
        self.assertEqual(leftovers, [], "面板审计又被写进源码树了：%s" % leftovers)

    def test_no_scratch_data_dir(self):
        data = ROOT / "data"
        if data.exists():
            self.fail("仓库根又出现 data/ 了（测试输出残渣）：%s" % [p.name for p in data.iterdir()])


class AuditGuardTest(unittest.TestCase):
    def test_audit_refuses_plugin_directory(self):
        audit = PanelAudit(ROOT, None, guard_dir=ROOT)
        self.assertIsNone(audit._path, "审计不该往插件包目录里写")

    def test_audit_refuses_subdirectory_of_plugin(self):
        audit = PanelAudit(ROOT / "views", None, guard_dir=ROOT)
        self.assertIsNone(audit._path)

    def test_real_data_dir_still_writes(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            audit = PanelAudit(Path(tmp), None, guard_dir=ROOT)
            self.assertIsNotNone(audit._path, "正常数据目录必须照旧落盘")
            audit.note("setting:test", {"k": 1}, who="tester")
            self.assertTrue((Path(tmp) / "panel_audit.jsonl").exists())

    def test_panel_api_passes_guard(self):
        api = PanelApi(object(), None, ROOT)
        self.assertIsNone(api._audit._path)


class PackScriptTest(unittest.TestCase):
    def setUp(self):
        self.src = PACK_SCRIPT.read_text(encoding="utf-8")

    def test_excludes_audit_by_name(self):
        self.assertIn("panel_audit.jsonl", self.src)
        self.assertIn("EXCLUDE_NAME_PREFIX", self.src)

    def test_excludes_root_data_dir(self):
        self.assertIn("EXCLUDE_ROOT_DIRS", self.src)

    def test_still_excludes_scripts(self):
        self.assertIn("scripts", self.src)


if __name__ == "__main__":
    unittest.main()
