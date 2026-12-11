"""保留旧包名的术语纠正接口。"""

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
