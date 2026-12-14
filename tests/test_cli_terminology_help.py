"""验证命令行帮助说明中文术语批量纠正入口。"""

import pytest

from meeting_transcript_studio.cli import main


def test_help_explains_batch_terminology_correction(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as result:
        main(["--help"])

    assert result.value.code == 0
    help_text = capsys.readouterr().out
    assert "批量修正术语" in help_text
    assert "排除个别片段后应用" in help_text
    assert "撤销上次批量修正" in help_text
    assert "会议纪要”查看摘要" in help_text
    assert "发言统计与标注”可查看发言时长、轮次和占比" in help_text
