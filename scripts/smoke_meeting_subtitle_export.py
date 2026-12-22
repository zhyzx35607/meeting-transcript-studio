"""字幕导出的兼容冒烟入口。

实现位于 ``smoke_transcript_subtitle_export.py``，此入口保留会议字幕冒烟
脚本的命名，供 CI 和手动验证命令使用。
"""

from smoke_transcript_subtitle_export import run

if __name__ == "__main__":
    run()
