# 音频摘录样例

此样例用于在本机查看保存的会议稿件和源音频，并体验连续片段试听及 WAV + SRT ZIP 导出。

## 文件

```text
meetings/9f4a7c2e8b1d4a6c9e0f123456789abc/
├── audio.wav
└── transcript.json
```

`audio.wav` 是本地 eSpeak NG 合成的单声道 PCM 音频，采样率为 22050 Hz，位深为 16 位，时长约 7.925 秒。`transcript.json` 中是预先编写并保存的中文示例稿件和对应时间戳，配有通用发言人称呼。回放直接读取预置稿件，不会重新识别音频。稿件不是 ASR 输出，不能用于评估语音识别准确率。样例不含真实会议录音、个人路径、邮箱或密钥。

## 在工作台中回放

在仓库根目录执行以下命令，将样例复制到隔离的临时会议库并启动工作台：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export DEMO_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/mts-audio-excerpt.XXXXXX")"
export MTS_DATA_DIR="$DEMO_ROOT/data"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/mts-audio-excerpt-venv"
export UV_CACHE_DIR="$TMPDIR/mts-audio-excerpt-uv-cache"
MEETING_ID="9f4a7c2e8b1d4a6c9e0f123456789abc"
mkdir -p "$MTS_DATA_DIR/meetings/$MEETING_ID"
cp "examples/audio_excerpt/meetings/$MEETING_ID/audio.wav" \
  "examples/audio_excerpt/meetings/$MEETING_ID/transcript.json" \
  "$MTS_DATA_DIR/meetings/$MEETING_ID/"
uv sync --locked
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

在浏览器打开 `http://127.0.0.1:8000/?meeting=9f4a7c2e8b1d4a6c9e0f123456789abc`。关闭工作台后，可删除 `$DEMO_ROOT` 清理临时会议库。
