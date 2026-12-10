"""发言人颜色校验与会议记录清理。"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def normalize_speaker_colors(
    value: object, speakers: Sequence[str]
) -> dict[str, str]:
    """保留当前会议发言人的有效自定义颜色，统一为大写十六进制。"""
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise TypeError("发言人颜色必须是姓名到颜色值的对象")

    current_speakers = set(speakers)
    colors: dict[str, str] = {}
    for raw_name, raw_color in value.items():
        if not isinstance(raw_name, str) or not isinstance(raw_color, str):
            raise TypeError("发言人颜色格式无效")
        name = raw_name.strip()
        if not _HEX_COLOR.fullmatch(raw_color):
            raise ValueError("发言人颜色必须使用 #RRGGBB 格式")
        if name in current_speakers:
            colors[name] = raw_color.upper()
    return colors
