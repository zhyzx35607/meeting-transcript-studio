"""通过真实本地工作台验证转写行动项的时间戳、状态和 Markdown 导出。"""

import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("smoke_action_items.py")), run_name="__main__")
