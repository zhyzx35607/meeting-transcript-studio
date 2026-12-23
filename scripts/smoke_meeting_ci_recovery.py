"""用真实工作台回放会议结果重开、字幕下载及时间范围导出入口。"""

from __future__ import annotations

from smoke_meeting_result_reopen import run as run_meeting_result_reopen
from smoke_meeting_segment_ci_recovery import run as run_meeting_segment_export


def main() -> None:
    print("[1/2] 回放会议结果读取、重开与字幕下载", flush=True)
    run_meeting_result_reopen()
    print("[2/2] 回放会议片段时间范围 TXT 导出", flush=True)
    run_meeting_segment_export()
    print("[通过] 会议结果读取与导出入口回放完成")


if __name__ == "__main__":
    main()
