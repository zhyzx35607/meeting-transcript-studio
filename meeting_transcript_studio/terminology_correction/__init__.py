"""按预览结果批量修正转写中的人名和专业词。"""

from .corrections import (
    apply_selected_replacements,
    build_undo_patches,
    preview_replacements,
)

__all__ = [
    "apply_selected_replacements",
    "build_undo_patches",
    "preview_replacements",
]
