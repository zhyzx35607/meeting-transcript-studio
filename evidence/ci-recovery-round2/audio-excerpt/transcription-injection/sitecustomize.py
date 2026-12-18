import json
import os

import meeting_transcript_studio.transcription as _transcription


def _smoke_transcribe_audio(audio_path):
    marker = os.environ["MTS_SMOKE_TRANSCRIPTION_MARKER"]
    with open(marker, "w", encoding="utf-8") as output:
        json.dump({"uploaded_audio": str(audio_path), "segments": 3}, output)
    return [{'start': 2.0, 'end': 2.8, 'text': '确认本周发布计划。', 'speaker': '甲'}, {'start': 4.0, 'end': 4.8, 'text': '研发团队完成测试。', 'speaker': '乙'}, {'start': 6.0, 'end': 6.8, 'text': '下周同步最终结果。', 'speaker': '丙'}]

_transcription.transcribe_audio = _smoke_transcribe_audio
