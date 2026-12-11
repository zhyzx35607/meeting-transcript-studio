"""兼容旧接口的术语纠正模块。"""

from ..terminology_correction.corrections import (
    apply_selected_replacements,
    build_undo_patches,
    preview_replacements,
)

__all__ = [
    "apply_selected_replacements",
    "build_undo_patches",
    "preview_replacements",
]
