"""使用本地样例验证跨会议转录搜索和时间点定位。"""

from __future__ import annotations

import sys

from smoke_cross_meeting_search import run


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.append("--fixtures")
    run()
