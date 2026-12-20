import csv
import io
import json
import re
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from meeting_transcript_studio import transcription
from meeting_transcript_studio.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


def test_pyav_19_compatibility_removes_unsupported_metadata_errors_keyword() -> None:
    calls: dict[str, object] = {}

    class PyAV:
        __version__ = "19.0.2"

        @staticmethod
        def open(*args: object, **options: object) -> str:
            calls["args"] = args
            calls["options"] = options
            return "container"

    compatible_av = transcription._compatible_av_module(PyAV)

    assert compatible_av.open("recording.wav", mode="r", metadata_errors="ignore") == "container"
    assert calls == {"args": ("recording.wav",), "options": {"mode": "r"}}


def test_cli_exports_transcription_without_downloading_a_model(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    output_dir = tmp_path / "transcript"
    model_cache = tmp_path / "models"
    calls: dict[str, object] = {}

    with wave.open(str(FIXTURE), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()

    class Model:
        def transcribe(self, audio_path: str, **options: object):
            calls["audio_path"] = audio_path
            calls["options"] = options
            return iter(
                [
                    SimpleNamespace(start=0.5, end=1.0, text=" Hello"),
                    SimpleNamespace(start=1.0, end=2.0, text="world "),
                ]
            ), None

    def load_model(model_size: str, download_root: str) -> Model:
        calls["model_size"] = model_size
        calls["download_root"] = download_root
        return Model()

    monkeypatch.setattr(transcription, "_model", load_model)
    monkeypatch.setenv("MTS_MODEL", "tiny.en")
    monkeypatch.setenv("MTS_MODEL_CACHE", str(model_cache))
    monkeypatch.setenv("MTS_LANGUAGE", "en")

    assert main(["--input", str(FIXTURE), "--output", str(output_dir)]) == 0
    assert calls == {
        "model_size": "tiny.en",
        "download_root": str(model_cache),
        "audio_path": str(FIXTURE),
        "options": {"language": "en", "beam_size": 5, "vad_filter": True},
    }

    assert {
        "transcript.md",
        "transcript.html",
        "transcript.txt",
        "transcript.srt",
        "transcript.vtt",
        "transcript.json",
    }.issubset({path.name for path in output_dir.iterdir()})

    markdown = (output_dir / "transcript.md").read_text(encoding="utf-8")
    html = (output_dir / "transcript.html").read_text(encoding="utf-8")
    subtitles = (output_dir / "transcript.srt").read_text(encoding="utf-8")
    segments = json.loads((output_dir / "transcript.json").read_text(encoding="utf-8"))

    assert markdown.strip()
    assert html.startswith("<!doctype html>")
    assert "Hello" in html and "world" in html
    assert re.search(
        r"\*\*\d{2}:\d{2}:\d{2}:\d{3}–\d{2}:\d{2}:\d{2}:\d{3}\*\*",
        markdown,
    )
    assert subtitles.startswith("1\n")
    assert " --> " in subtitles
    assert [segment["text"] for segment in segments] == ["Hello", "world"]
    assert all(0 <= segment["start"] <= segment["end"] <= duration + 1 for segment in segments)
    assert [segment["start"] for segment in segments] == sorted(
        segment["start"] for segment in segments
    )

    selected_output = tmp_path / "selected.csv"
    assert (
        main(
            [
                "--transcript",
                str(output_dir / "transcript.json"),
                "--search",
                "Hello",
                "--select",
                "1",
                "--format",
                "csv",
                "--export",
                str(selected_output),
            ]
        )
        == 0
    )
    assert "找到 1 个匹配片段" in capsys.readouterr().out
    assert list(csv.reader(io.StringIO(selected_output.read_text(encoding="utf-8")))) == [
        ["start", "end", "speaker", "text"],
        ["00:00:00:500", "00:00:01:000", "未标注", "Hello"],
    ]


def test_cli_searches_saved_transcript_by_speaker_without_keyword(
    tmp_path: Path, capsys
) -> None:
    transcript = tmp_path / "transcript.json"
    transcript.write_text(
        json.dumps(
            [
                {"start": 2.5, "end": 4, "speaker": "张敏", "text": "先核对合同。"},
                {"start": 4, "end": 5, "speaker": "李伟", "text": "收到。"},
            ]
        ),
        encoding="utf-8",
    )

    assert main(["--transcript", str(transcript), "--speaker", "张敏"]) == 0

    output = capsys.readouterr().out
    assert "找到 1 个匹配片段" in output
    assert "1. [00:00:02.500–00:00:04.000] 张敏：先核对合同。" in output
    assert "收到" not in output


def test_cli_exports_selected_search_hits_by_source_index(
    tmp_path: Path, capsys
) -> None:
    transcript = tmp_path / "transcript.json"
    transcript.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 0, "end": 1, "speaker": "张敏", "text": "推进计划。"},
                    {"start": 1, "end": 2, "speaker": "李伟", "text": "计划已收到。"},
                    {"start": 3, "end": 4, "speaker": "张敏", "text": "复核计划。"},
                    {"start": 5, "end": 6, "speaker": "张敏", "text": "本段不相关。"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    export_path = tmp_path / "exports" / "selected.csv"

    assert (
        main(
            [
                "--transcript",
                str(transcript),
                "--search",
                "计划",
                "--speaker",
                "张敏",
                "--select",
                "2,1,2",
                "--format",
                "csv",
                "--export",
                str(export_path),
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert "1. [00:00:00.000–00:00:01.000] 张敏：推进计划。" in output
    assert "2. [00:00:03.000–00:00:04.000] 张敏：复核计划。" in output
    assert list(csv.reader(io.StringIO(export_path.read_text(encoding="utf-8")))) == [
        ["start", "end", "speaker", "text"],
        ["00:00:00:000", "00:00:01:000", "张敏", "推进计划。"],
        ["00:00:03:000", "00:00:04:000", "张敏", "复核计划。"],
    ]


def test_cli_rejects_out_of_range_selection_without_creating_export(
    tmp_path: Path, capsys
) -> None:
    transcript = tmp_path / "transcript.json"
    transcript.write_text(
        json.dumps([{"start": 0, "end": 1, "speaker": "张敏", "text": "推进计划。"}]),
        encoding="utf-8",
    )
    export_path = tmp_path / "exports" / "selected.csv"

    with pytest.raises(SystemExit) as error:
        main(
            [
                "--transcript",
                str(transcript),
                "--search",
                "计划",
                "--select",
                "2",
                "--format",
                "csv",
                "--export",
                str(export_path),
            ]
        )

    assert error.value.code == 2
    assert "命中编号超出范围" in capsys.readouterr().err
    assert not export_path.exists()
    assert not export_path.parent.exists()


def test_cli_searches_unlabeled_speakers(tmp_path: Path, capsys) -> None:
    transcript = tmp_path / "transcript.json"
    transcript.write_text(
        json.dumps(
            [
                {"start": 0, "end": 1, "text": "缺失标签。"},
                {"start": 1, "end": 2, "speaker": None, "text": "空值标签。"},
                {"start": 2, "end": 3, "speaker": "", "text": "空白标签。"},
                {"start": 3, "end": 4, "speaker": "  ", "text": "空格标签。"},
                {"start": 4, "end": 5, "speaker": "张敏", "text": "已标注。"},
            ]
        ),
        encoding="utf-8",
    )

    assert main(["--transcript", str(transcript), "--speaker", "未标注"]) == 0

    output = capsys.readouterr().out
    assert "找到 4 个匹配片段" in output
    assert "未标注：缺失标签。" in output
    assert "未标注：空值标签。" in output
    assert "未标注：空白标签。" in output
    assert "未标注：空格标签。" in output
    assert "已标注。" not in output


@pytest.mark.parametrize("export_kind", ["same", "resolved", "symlink", "hardlink"])
def test_cli_cannot_overwrite_source_transcript(
    tmp_path: Path, capsys, export_kind: str
) -> None:
    transcript = tmp_path / "transcript.json"
    transcript.write_bytes((FIXTURE.parent / "short-transcript.json").read_bytes())
    original = transcript.read_bytes()
    export_path = transcript
    if export_kind == "resolved":
        export_path = tmp_path / "unused" / ".." / transcript.name
    elif export_kind == "symlink":
        export_path = tmp_path / "selected.json"
        export_path.symlink_to(transcript)
    elif export_kind == "hardlink":
        export_path = tmp_path / "selected.json"
        export_path.hardlink_to(transcript)

    with pytest.raises(SystemExit) as error:
        main(
            [
                "--transcript",
                str(transcript),
                "--search",
                "country",
                "--select",
                "1",
                "--export",
                str(export_path),
            ]
        )

    assert error.value.code == 2
    assert "不能覆盖原始转写 JSON" in capsys.readouterr().err
    assert transcript.read_bytes() == original
    assert not (tmp_path / "unused").exists()


def test_cli_reports_no_search_matches(capsys) -> None:
    assert main(
        [
            "--transcript",
            str(FIXTURE.parent / "short-transcript.json"),
            "--search",
            "不存在的关键词",
        ]
    ) == 0

    assert capsys.readouterr().out == "没有找到匹配片段。\n"


def test_cli_rejects_export_without_matches(tmp_path: Path, capsys) -> None:
    export_path = tmp_path / "exports" / "selected.csv"

    with pytest.raises(SystemExit) as error:
        main(
            [
                "--transcript",
                str(FIXTURE.parent / "short-transcript.json"),
                "--search",
                "不存在的关键词",
                "--select",
                "1",
                "--export",
                str(export_path),
            ]
        )

    assert error.value.code == 2
    assert "没有找到匹配片段，无法选择或导出" in capsys.readouterr().err
    assert not export_path.parent.exists()
