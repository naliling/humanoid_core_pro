"""插件数据目录：与市场版共用，并接管旧 Pro 数据。

4.3.2 及更早的 Pro 版把状态写在 plugin_data/humanoid_pro/；4.3.3 起两版共用
plugin_data/humanoid_core/，切换版本时身体、情绪、关系、日程直接接上。
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from astrbot.api import logger

#: 旧 Pro 版的数据目录（相对 AstrBot 的 data/）。
LEGACY_DATA_SUBDIR = ("plugin_data", "humanoid_pro")


def adopt_legacy_data(data_root: Path, data_dir: Path, log: Any = logger) -> int:
    """把旧 Pro 数据目录搬进与市场版共用的目录，返回复制的文件数。

    只在目标还没有 state.json 时执行；逐个复制文件、不覆盖已存在的文件，这样两版
    交替安装时谁后启动都不会把对方的文件盖掉。失败只记日志，不阻断插件启动。
    """
    try:
        if (data_dir / "state.json").exists():
            return 0
        legacy = data_root.joinpath(*LEGACY_DATA_SUBDIR)
        if not (legacy / "state.json").exists():
            return 0
        data_dir.mkdir(parents=True, exist_ok=True)
        copied = 0
        for src in legacy.iterdir():
            if not src.is_file():
                continue
            dst = data_dir / src.name
            if dst.exists():
                continue
            shutil.copy2(src, dst)
            copied += 1
        if copied:
            log.info(
                "已把旧数据目录迁移到 %s（%d 个文件）；旧目录保留，回退 4.3.2 时仍可用",
                data_dir,
                copied,
            )
        return copied
    except Exception as exc:  # noqa: BLE001 - 数据目录失败不能拖垮插件启动
        log.warning("旧数据目录迁移失败（不影响启动）：%s", exc)
        return 0
