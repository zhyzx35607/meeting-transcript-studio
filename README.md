# 听记：本地会议转写工作台

听记（Meeting Transcript Studio）是一款在本机运行的会议转写与整理工具。导入音视频后，应用使用本地 faster-whisper 模型生成带时间戳的文字稿。也可以直接导入 SRT 或 WebVTT，在浏览器中校对、搜索、标注发言人，并导出文档、字幕和音频片段。

## 功能亮点

- 支持 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM 和 AAC 音视频，以及 SRT 和 VTT 字幕。
- 逐段编辑正文、起止时间和发言人。音频会议可以点击片段定位并回听源录音。
- 按关键词和发言人筛选会议记录，查看发言时长、片段数以及占比。
- 按秒数指定时间范围并导出 TXT。筛选可以叠加关键词和发言人条件。
- 选择起始片段和结束片段，保留两者之间的全部原声，生成连续 WAV 试听或下载。
- 选择连续或不连续的片段生成 M4A 音频精华和 Markdown 摘录。
- 管理章节、行动项、决策记录和会议纪要，支持 Markdown、CSV、ICS 和 PDF 等导出。
- 导出 Markdown、TXT、SRT、VTT、JSON 或单文件 HTML。字幕导出会保留时间戳、发言人和校对后的正文。

## 系统要求

- Python 3.10 或更高版本。
- [uv](https://docs.astral.sh/uv/) 用于创建环境和安装锁定依赖。
- 生成连续 WAV 需要本机同时提供 `ffmpeg` 和 `ffprobe`，并且它们位于工作台进程的 `PATH` 中。

首次安装依赖和首次使用模型需要联网。语音识别模型随后可以在本机离线运行。

## 安装与启动

在仓库根目录执行以下命令

```bash
python3 --version
uv --version
uv sync --locked
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。服务默认只监听本机。需要使用其他端口时可以运行

```bash
uv run --locked meeting-transcript-studio --port 8080
```

首次导入音视频时，默认的多语言 `tiny` 模型会下载到模型缓存目录。直接导入 SRT 或 VTT 不会调用语音识别模型。

安装 FFmpeg 后可以确认两个命令都可用

```bash
ffmpeg -version
ffprobe -version
```

## 浏览器工作台

### 导入会议

从文件选择入口上传音视频或字幕，也可以拖放文件。音视频会创建一场带源录音的会议，字幕会创建一场没有源录音的会议。字幕文件需要使用 UTF-8 编码，导入后会保留片段的时间戳和正文。SRT 中的 `发言人：正文` 或 WebVTT 中的 `<v 发言人>正文</v>` 会自动识别发言人。

### 校对与搜索

在“会议记录”中编辑文字、时间戳和发言人。可以在“发言统计与标注”中统一修改或合并发言人，查看每位发言人的发言时长、片段数、时长占比和轮次占比。点击统计项或片段文字会定位到对应时间。

在“搜索会议原话”中输入关键词，并从发言人菜单选择具体发言人或“未标注”。关键词和发言人筛选可以同时使用。当前筛选结果可以导出为 TXT 或 Markdown。

## 指定时间范围导出 TXT

在会议记录上方填写以下控件

- `#time-range-start`，起始时间，单位为秒。
- `#time-range-end`，结束时间，单位为秒。
- `#time-range-export`，按钮文字为“导出时间范围 TXT”。

例如，输入 `120` 和 `180` 会导出大约第 2 到第 3 分钟内的转写。有效范围必须是非负有限秒数，且起始时间不能晚于结束时间。范围使用闭区间相交规则，和范围有重叠的片段都会保留。跨过边界的片段会完整导出，原始时间戳和正文不会被截断。

时间范围会叠加当前的关键词和发言人筛选。没有匹配片段时页面会显示提示，不会下载空文件。空白、非法或逆序输入会显示错误，不会误隐藏已有片段。这个入口只导出文字，不会裁剪源录音。

## 导出连续片段 WAV

带源录音的会议详情页包含“导出连续片段 WAV”区域。该区域的按钮文字和控件如下

- “起始片段”和“结束片段”选择连续范围的两端。
- “起点留白”和“终点留白”可以分别设置 0 到 5 秒的留白。
- “生成连续 WAV”生成试听文件。
- “下载 WAV”下载当前试听文件。

选择起止片段后，应用会保留两段之间的全部原声，并按照设置增加首尾留白。生成 WAV 需要本机可执行的 `ffmpeg` 和 `ffprobe`。没有源音频时页面会提示“当前会议没有可用的源音频，不能试听或下载连续 WAV。”

连续 WAV 导出不会修改源录音、转写正文或章节书签。时间范围 TXT 和连续 WAV 的含义不同，前者筛选文字片段，后者从源录音生成连续音频。

网页使用 `POST /api/audio-quote/range-wav` 生成同一段连续原声。请求体是 JSON，`start_index` 和 `end_index` 是从 `0` 开始且包含首尾的片段索引，`before_seconds` 和 `after_seconds` 是首尾留白秒数，留白范围为 `0` 到 `5` 秒。例如，在当前会议上下文中请求第 2 到第 3 段，并各增加 0.5 秒留白

```bash
curl -X POST http://127.0.0.1:8000/api/audio-quote/range-wav \
  -H 'Content-Type: application/json' \
  -d '{"start_index":1,"end_index":2,"before_seconds":0.5,"after_seconds":0.5}' \
  -o meeting-range.wav
```

成功响应的 `Content-Type` 是 `audio/wav`，响应体为 PCM s16le WAV 二进制，`Content-Disposition` 会提供下载文件名。请求无效、会议没有源音频或源文件缺失时，接口返回 JSON 错误，例如 `{"error":"当前会议没有可用的源音频，无法生成连续 WAV。"}`。

## 命令行转写

不启动浏览器时，可以直接转写音频或视频

```bash
uv run --locked meeting-transcript-studio \
  --input /path/to/meeting.wav \
  --output ./transcript-output
```

`--input` 和 `--output` 必须同时提供。命令会在输出目录写入以下文件

```text
transcript.md
transcript.html
transcript.txt
transcript.srt
transcript.vtt
transcript.json
```

成功时终端输出中的段数由输入文件实际识别出的片段数量决定。下面的 `N` 是占位符，不代表固定测试结果

```text
正在转写：/path/to/meeting.wav
转写完成，共 N 段，文件已保存到：./transcript-output
```

各文件分别保存 Markdown 文档、单文件离线 HTML、带时间戳的纯文本、SRT 字幕、WebVTT 字幕和 JSON 结构化片段。转写失败或无法保存文件时，错误信息写入标准错误流并以非零状态退出。

不带 `--input` 和 `--output` 时，命令启动浏览器工作台。网页监听地址可以通过 `--host` 和 `--port` 修改。

## 模型、数据目录与隐私

应用通过环境变量读取模型和数据配置

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `MTS_MODEL` | `tiny` | faster-whisper 模型名称 |
| `MTS_LANGUAGE` | 未设置（传入 `None`） | faster-whisper 的识别语言。未设置时由模型处理语言 |
| `MTS_MODEL_CACHE` | `${tempdir}/meeting-transcript-studio/models` | 模型下载和缓存目录，其中 `${tempdir}` 是 Python `tempfile.gettempdir()` 返回的系统临时目录 |
| `MTS_DATA_DIR` | 当前目录下 `.meeting-transcript-studio/` | 会议 JSON、源音频和其他持久化数据目录 |

例如，可以把模型放在指定目录并固定识别语言

```bash
export MTS_MODEL_CACHE="$HOME/.cache/meeting-transcript-studio/models"
export MTS_LANGUAGE=zh
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

语音识别由本机的 faster-whisper 执行。导入的源音频和会议数据会保存到 `MTS_DATA_DIR`，请按需要备份或清理该目录。

## 自动化验证

### 时间范围 TXT 浏览器冒烟

先准备锁定环境和 Chromium

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-time-range-venv"
export UV_CACHE_DIR="$TMPDIR/meeting-time-range-uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"

uv sync --locked --extra browser-smoke
uv run --locked playwright install --with-deps chromium
uv run --locked python scripts/smoke_transcript_time_range_export.py
```

脚本会在临时数据目录中创建字幕会议，检查 `1` 到 `6` 秒范围、跨边界片段、组合筛选、清空范围和无匹配提示。它不调用语音识别模型。

### 连续 WAV 浏览器冒烟

以下命令与 CI 使用相同的烟测和证据恢复步骤；需要安装 `ffmpeg`、`ffprobe`，并且只会在临时目录生成测试录音。

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-audio-excerpt-venv"
export UV_CACHE_DIR="$TMPDIR/meeting-audio-excerpt-uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
export MTS_SMOKE_EVIDENCE_DIR="$TMPDIR/meeting-audio-excerpt-ci-evidence"
rm -rf "$MTS_SMOKE_EVIDENCE_DIR"

uv sync --locked --extra browser-smoke
uv run --locked playwright install --with-deps chromium
uv run --locked python scripts/smoke_meeting_audio_excerpt.py
uv run --locked python scripts/smoke_audio_excerpt_ci_recovery.py
```

烟测使用测试音频和预置转写，检查连续片段选择、首尾留白、试听、下载、重启后的数据和无源音频提示。恢复脚本校验烟测报告、会议内容未改写、边界样本逐样本一致、浏览器无错误，并使用 `ffmpeg` 实际解码下载文件；CI 会保留 7 天证据包。

2026-12-19 本地复跑结果：烟测成功，导出 `continuous-range.wav` 为 16 kHz、单声道 PCM s16le，时长 4.8 秒、大小 153678 字节；`ffmpeg -v error -i "$MTS_SMOKE_EVIDENCE_DIR/downloads/continuous-range.wav" -f null -` 退出码为 0。报告显示 76800 个导出采样与源录音选区逐样本一致，8 项边界检查、6 项会议保全检查、5 项无源音频检查均通过，浏览器错误为空。脚本输出为：

```text
通过：连续 WAV 浏览器冒烟完成；证据保存在 $MTS_SMOKE_EVIDENCE_DIR
通过：会议片段恢复证据完整；连续 WAV 可解码，时长 4.8 秒，大小 153678 字节。
证据目录：$MTS_SMOKE_EVIDENCE_DIR
```

### CI 失败复盘

已知失败运行是 GitHub Actions run `50484963807`、job `155774891033`，失败步骤为 `uv run --locked python scripts/smoke_meeting_audio_excerpt.py`。可见的步骤摘要只有 `Process completed with exit code 1.`；当前环境未登录 GitHub CLI，读取原始日志时 GitHub API 返回 403/速率限制，因此无法取得该次完整 stderr，也不能据此断言其具体根因。相同烟测在本地复跑通过，说明该失败目前不可复现；不得把未经日志证实的猜测记录为根因。此次修复让 CI 将烟测证据写入共享目录，并增加完整报告与 WAV 解码恢复门禁；失败时会上传证据包以便后续直接定位。

### 相关测试

```bash
uv run --locked pytest -q \
  tests/test_selected_audio_clips.py \
  tests/test_selected_audio_clips_audio.py \
  tests/test_selected_audio_clips_web.py
```

导入音视频时，应用使用 `ffprobe` 读取媒体时长。生成连续 WAV 时，应用使用 `ffmpeg` 从源录音裁切起止范围，并编码为 PCM s16le WAV。可以先确认两个可执行文件都在 `PATH` 中

```bash
command -v ffmpeg
command -v ffprobe
ffmpeg -version
ffprobe -version
```

## 开发检查

运行全部静态检查和测试

```bash
uv run --locked ruff check . && uv run --locked pytest -q
```

项目运行依赖为 `faster-whisper>=1.1,<2` 和 `reportlab>=4,<5`。浏览器冒烟测试依赖通过 `browser-smoke` 可选依赖安装。
