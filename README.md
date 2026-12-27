# 听记：本地会议转写与字幕工作台

听记（Meeting Transcript Studio）在本机完成会议音视频的转写、校对和整理。导入音视频后，使用本地 faster-whisper 模型生成带时间戳的文字稿，也可以直接导入已有的 SRT 或 WebVTT 字幕。网页工作台支持发言人标注、原话搜索、组合筛选和文档导出。会议包含源录音时，还可以从文字片段定位并回听。

音视频、字幕、模型缓存和会议库默认在本机处理和保存。网页服务默认只监听 `127.0.0.1`，需要对外提供页面时，请按部署环境配置监听地址和访问控制。

## 功能概览

- 导入 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM、AAC 等常见音视频，也可导入 UTF-8 编码的 SRT 和 WebVTT。
- 逐段校对文字、调整起止时间、拆分片段和标注发言人。发言统计显示时长、轮次及占比，点击统计项可以定位片段和录音。
- 在当前会议内搜索原话，并按发言人、关键词和时间范围组合筛选。筛选结果可以导出 TXT 或 Markdown，时间范围入口导出 TXT；也可在已保存转写结果中定位关键词命中，选择片段后复制或下载带时间戳和发言人的引用。
- 导出完整会议为 Markdown、TXT、SRT、VTT、JSON 或单文件 HTML，也可以生成会议纪要 PDF、整理行动项并复制或下载 Markdown、制作音频摘录。
- 支持跨会议搜索、章节标记、议题章节、双语字幕、术语批量修正、行动项、决策记录和跟进邮件草稿。

## 安装与启动

需要 Python 3.10 或更新版本和 uv。下方命令从仓库根目录同步锁定依赖并启动工作台。[uv 安装指南](https://docs.astral.sh/uv/getting-started/installation/)

```bash
python3 --version
uv --version
uv sync --locked
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

`--locked` 会校验 `uv.lock` 与 `pyproject.toml` 的一致性并安装锁定版本。首次安装需要联网获取依赖。浏览器打开 <http://127.0.0.1:8000>，按 `Ctrl+C` 可停止服务。

默认会议库位于当次启动目录的 `.meeting-transcript-studio/`；切换启动目录会使用另一份会议库。要从仓库外启动，可在仓库根目录安装命令行工具，将工具命令目录加入当前终端的 `PATH`，并查看中文命令帮助：

```bash
uv tool install .
export PATH="$(uv tool dir --bin):$PATH"
meeting-transcript-studio --help
```

安装后可从任意目录启动。若要跨目录或隔天继续使用同一会议库，每次启动都要把 `MTS_DATA_DIR` 设置为完全相同的绝对路径；例如 `$HOME/meeting-transcript-studio-data` 会展开为绝对路径：

```bash
mkdir -p "$HOME/meeting-start" "$HOME/meeting-resume"
cd "$HOME/meeting-start"
MTS_DATA_DIR="$HOME/meeting-transcript-studio-data" meeting-transcript-studio --host 127.0.0.1 --port 8000
```

保存会议后按 `Ctrl+C` 停止服务；下次启动时，即使换到另一个目录或重新打开终端，也要再次指定同一个绝对路径：

```bash
export PATH="$(uv tool dir --bin):$PATH"
cd "$HOME/meeting-resume"
MTS_DATA_DIR="$HOME/meeting-transcript-studio-data" meeting-transcript-studio --host 127.0.0.1 --port 8000
```

要验证安装后的跨目录启动和会议恢复，可在仓库根目录运行以下冒烟。脚本自行构建 wheel 并在临时隔离环境中安装锁定的浏览器测试依赖；需要已安装且与锁定版本匹配的 Playwright Chromium，不会下载浏览器。浏览器缓存在自定义目录时，先将 `PLAYWRIGHT_BROWSERS_PATH` 指向该目录。`TMPDIR` 必须位于仓库外；命令、退出码、服务与浏览器日志、截图和字幕下载会保留在脚本输出的产物目录中。它回放已保存的合成会议，不运行或验证 ASR：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
python3 scripts/smoke_meeting_installed_resume.py
```

首次导入音视频时，工作台会下载默认的多语言 `tiny` 模型，之后可以在本机离线转写。网页导入音视频需要 `ffprobe` 读取时长，试听或导出音频摘录还需要 `ffmpeg`。请安装这两个本机媒体工具，并确保它们都在运行工作台进程的 `PATH` 中。它们不是 Python 依赖。只导入 SRT 或 WebVTT 字幕时不需要 `ffmpeg` 和 `ffprobe`。

## SRT 和 WebVTT 快速流程

1. 启动工作台后，在上传区域选择或拖放 `.srt`、`.vtt` 文件。每个文件会创建一场独立会议，会议名称默认使用文件名。
2. 打开新会议，在“会议记录”中检查片段的正文、起止时间和发言人。可以继续校对文字、补充发言人、搜索原话和筛选片段。
3. 保存校对结果后，在“会议记录”中点击“下载完整 SRT”或“下载完整 WebVTT”。下载的字幕包含正文、起止时间和发言人信息。
4. 有源音视频的会议还支持回听和制作音频摘录。

## 首次体验

在仓库根目录运行下面这条命令启动本地样例；打开 <http://127.0.0.1:8765>，在页面顶部的“跨会议搜索”输入“发布计划”，再点击标有“预置样例”的结果。工作台会切换到样例会议、定位并高亮原文片段，跳到对应音频时间并开始回听：

```bash
uv run --locked python scripts/demo_meeting.py --host 127.0.0.1 --port 8765
```

样例使用本地合成音频和配套稿件；配套稿是预置内容，不是语音识别（ASR）结果。样例只写入退出即清理的隔离临时会议库，不会修改已有会议。此体验不需要下载或运行 ASR 模型，不调用外部转写服务，也不会上传音频。真实转写仍使用下文的音视频导入或“命令行转写”入口，需要原有依赖和 faster-whisper 模型；首次转写需下载模型，网页音视频导入还需 `ffprobe`，试听和音频摘录需 `ffmpeg`。

要在隔离的临时环境中验证安装、启动、搜索、定位和回听，可先安装浏览器测试依赖，再运行冒烟脚本。脚本会复用 `PLAYWRIGHT_BROWSERS_PATH` 指向的 Chromium，不会下载浏览器；日志、退出码和截图保存在 `$TMPDIR` 下：

```bash
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_meeting_first_run.py
```

要验证真实音频上传和本机 ASR，请运行真实转写冒烟；它不会用预置稿代替识别。脚本会在临时目录中同步锁定的浏览器测试依赖，但不会安装 Chromium；请确保 Playwright 能找到已安装的 Chromium，并将 `ffmpeg`、`ffprobe` 安装到运行脚本的 `PATH` 中。脚本不会下载模型，需将 `MTS_REAL_TRANSCRIPTION_MODEL_PATH` 指向本机完整的 `Systran/faster-whisper-tiny.en` 模型快照，目录中应有 `model.bin`、`config.json` 和 `tokenizer.json`：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export MTS_REAL_TRANSCRIPTION_MODEL_PATH="/absolute/path/to/models--Systran--faster-whisper-tiny.en/snapshots/<snapshot-id>"
uv run --locked python scripts/smoke_meeting_real_transcription.py
```

模型准备失败后修复问题，可用原上传请求的 32 位十六进制任务 ID 重试。重试请求不包含文件或其他正文，服务端从保留的上传副本继续处理：

```bash
TRANSCRIPTION_ID=0123456789abcdef0123456789abcdef
curl -X POST --data '' "http://127.0.0.1:8000/api/transcription/retry?id=$TRANSCRIPTION_ID"
```

## 样例与复跑速查

### 样例来源

- “一键示例”中的 `meeting.vtt` 是命令现场生成的两段合成 WebVTT 文本，不包含录音，也不调用语音识别，不代表客户会议。
- `tests/fixtures/short.wav` 是从 OpenAI Whisper 仓库的 `tests/jfk.flac` 转换而来的 11 秒单声道样例，内容为约翰·肯尼迪 1961 年就职演说中的一句话。来源、许可和转换说明见 `tests/fixtures/README.md`。
- `tests/fixtures/search-and-correction.wav` 是原创英文演示录音，内容为 “The project is called Orion, Orion will launch in April.”；配套的 `search-and-correction-transcript.json` 只用于不调用 ASR 的预置转写和纠词浏览器测试。
- `examples/filtered_subtitles/transcript.json` 是筛选字幕导出的合成预置转写，不含客户数据，也不是语音识别结果。
- 其他冒烟脚本使用临时合成或已脱敏的测试数据；仓库不提供真实客户业务会议录音。

### 导出步骤

1. 导入音视频并等待转写完成，或直接导入 SRT/WebVTT；先在“会议记录”中校对文字、时间戳和发言人，并保存修改。
2. 在“会议记录”中点击“下载完整 SRT”“下载完整 WebVTT”或“下载 Markdown”。也可在格式菜单选择 Markdown、离线 HTML、纯文本 TXT、字幕 SRT、WebVTT 字幕或 JSON，再点击“导出”。
3. 需要会议纪要时，先在“会议纪要”点击“保存纪要”，再点击“导出 PDF”；章节和双语内容分别使用“导出 Markdown”和“导出双语 SRT”。
4. 关键词、发言人和时间范围筛选后，选择 TXT、Markdown、SRT 或 WebVTT 并点击“导出筛选结果”；单独的时间范围按钮仅导出 TXT。
5. 在“会议行动项”核对并保存事项后，可按当前筛选导出 Markdown、CSV 或日历 `.ics`；音频摘录和连续片段 WAV + SRT ZIP 仅在会议包含源录音且本机有 `ffmpeg`、`ffprobe` 时可用。

### 复跑命令

基础检查和测试：

```bash
uv sync --locked
uv run --locked ruff check . && uv run --locked pytest -q
```

无需浏览器或 ASR 模型即可复跑的导出冒烟：

```bash
uv run --locked python scripts/smoke_transcript_markdown_export.py
uv run --locked python scripts/smoke_meeting_subtitle_export.py
uv run --locked python scripts/smoke_meeting_segment_ci_recovery.py
```

关键词定位与引用导出冒烟：

```bash
uv run --locked python scripts/smoke_meeting_transcript_quotes.py
```

会议片段恢复冒烟会真实启动服务，选择临时预置的合成会议，通过 `/api/export` 下载并校验与 2–5 秒闭区间相交的片段，包括恰好在起点结束或从终点开始的片段。它保留原始时间戳，不裁剪文本或音频，不调用 ASR，并在退出时清理临时文件和服务进程。需要另存真实下载文件和合成源记录用于复核时，可添加 `--artifacts-dir "$TMPDIR/meeting-segment-evidence"`。

复跑 CI 中的浏览器冒烟（Chromium 只需安装一次）：

```bash
uv sync --locked --extra browser-smoke
uv run --locked playwright install --with-deps chromium
uv run --locked python scripts/smoke_transcript_filtered_export.py
uv run --locked python scripts/smoke_meeting_speaker_export.py
uv run --locked python scripts/smoke_meeting_filtered_subtitles.py
uv run --locked python scripts/smoke_meeting_subtitle_export.py
uv run --locked python scripts/smoke_meeting_action_items.py
uv run --locked python scripts/smoke_meeting_action_items_export.py
```

`smoke_meeting_filtered_subtitles.py` 使用 `examples/filtered_subtitles/transcript.json` 的合成预置会议，在真实工作台页面复核筛选字幕导出；脚本无需额外命令行参数，也不调用 ASR。SRT/WebVTT 的筛选导出只包含当前匹配片段并保留原始时间戳；“下载完整 SRT”或“下载完整 WebVTT”用于整场会议，不受页面筛选影响。截图、实际下载和日志保留于输出提示的 `$TMPDIR/meeting-filtered-subtitles-smoke-*` 目录。

`smoke_meeting_result_reopen.py` 通过字幕导入 API 建立两个独立的合成会议（不调用 ASR），并用真实 Chromium 从当前会议跨会议搜索、点击结果重新打开存档会议。它校验重新打开后的会议 ID 和字幕片段，并在刷新后复核记录仍保持一致；截图、服务日志和导入记录保留于 `$TMPDIR/meeting-result-reopen-smoke-*`。

该重开冒烟可单独复跑，不属于当前 CI 的独立冒烟步骤：

```bash
uv run --locked python scripts/smoke_meeting_result_reopen.py
```

CI 还会检查本机媒体工具并执行音频摘录冒烟。先安装包含 `ffprobe` 的 FFmpeg（Ubuntu 可运行 `sudo apt-get update && sudo apt-get install --no-install-recommends -y ffmpeg`，其他平台使用各自的包管理器），再执行：

```bash
command -v ffmpeg
command -v ffprobe
test -x "$(command -v ffmpeg)"
test -x "$(command -v ffprobe)"
ffmpeg -version && ffprobe -version
uv run --locked python scripts/smoke_meeting_audio_excerpt.py
```

要复跑真实 CLI 转写，可直接使用 `tests/fixtures/short.wav`；首次运行会下载 `tiny.en` 模型，完整命令见“命令行转写”一节：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
MTS_MODEL=tiny.en MTS_LANGUAGE=en \
  uv run --locked meeting-transcript-studio \
  --input tests/fixtures/short.wav \
  --output "$TMPDIR/meeting-transcript-studio-output"
```

## 一键示例

以下命令会在 `$TMPDIR` 下创建隔离的虚拟环境、缓存、会议库和示例 WebVTT，然后启动工作台。启动后在页面中选择生成的 `$TMPDIR/meeting-transcript-studio-demo/meeting.vtt` 导入即可。

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-demo/venv"
export UV_CACHE_DIR="$TMPDIR/meeting-transcript-studio-demo/uv-cache"
export MTS_MODEL_CACHE="$TMPDIR/meeting-transcript-studio-demo/models"
export MTS_DATA_DIR="$TMPDIR/meeting-transcript-studio-demo/data"
mkdir -p "$TMPDIR/meeting-transcript-studio-demo"
cat > "$TMPDIR/meeting-transcript-studio-demo/meeting.vtt" <<'VTT'
WEBVTT

00:00:01.000 --> 00:00:03.000
<v 甲方>请先确认发布计划。</v>

00:00:03.500 --> 00:00:06.000
<v 乙方>我会在周五前完成。</v>
VTT
uv sync --locked
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

## 筛选与导出

在会议详情的“会议记录”区域使用“搜索会议原话”输入关键词，再从“筛选发言人”菜单选择具体发言人、`未标注` 或 `全部发言人`。关键词和发言人条件会同时生效；如果设置了有效时间范围，该范围也会同时筛选结果。选择 TXT、Markdown、SRT 或 WebVTT 后点击“导出筛选结果”，只会导出符合当前关键词、发言人（包括 `未标注`）和时间范围条件的片段。SRT/WebVTT 按匹配片段顺序导出，保留原始起止时间戳，不会把字幕时间轴重新起算或裁切片段。

筛选 SRT 或 WebVTT 下载失败时，状态提示旁会出现“重试字幕下载”。点击后会在当前会议、格式和筛选条件下重试同一只读 `/api/export` 请求。浏览器收到有效字幕内容后开始下载。

如果只需要某段会议内容，在“起始时间（秒）”和“结束时间（秒）”中填写非负有限秒数，再点击“导出时间范围 TXT”，或在格式菜单选择 TXT、Markdown、SRT、WebVTT 后点击“导出筛选结果”。开始时间不能晚于结束时间，范围按闭区间相交筛选片段。跨越边界的片段会完整导出，原始时间戳和正文保持不变。时间范围可以叠加关键词、发言人或 `未标注` 条件，组合条件会同时约束结果。

起止时间缺失、非法、负数、无穷或逆序时，时间范围筛选暂不生效并显示提示。没有符合条件的片段时不会下载文件。单独的“导出时间范围 TXT”只生成 TXT 文字稿，不会修改源录音，也不会剪切音频；SRT/WebVTT 等格式请用“导出筛选结果”。

## 快速上手

1. 启动工作台后选择或拖放音视频文件，等待本地转写完成，也可以导入已有的 SRT 或 WebVTT 字幕。
2. 在“会议记录”中校对文字、时间戳和发言人。会议有源录音时，点击片段文字或时间可以定位和回听。
3. 使用“搜索会议原话”“筛选发言人”和时间范围控件组合定位内容，可将当前匹配结果导出为 TXT、Markdown、SRT 或 WebVTT；需要整场字幕时，使用“下载完整 SRT”或“下载完整 WebVTT”，该操作不受页面筛选影响。
4. 在“会议行动项”中生成候选，核对事项、负责人和可选截止日期后保存，再按状态、负责人和截止日期筛选，复制 Markdown 或导出 Markdown、CSV、`.ics`。整理已保存会议时，可在页面顶部“跨会议搜索”输入原文关键词，点击结果打开。

## 导出会议日历

在已保存会议的“会议纪要”区域填写或核对会名、日期、开始时间、时长和时区，再点击“下载日历 ICS”。这会为整场会议生成一个有明确起止时间的 `.ics` 日历事件。导出的文件是下载副本，不会修改原会议记录。它与“会议行动项”中的 `.ics` 导出用途不同，后者会将带截止日期的行动项生成为全天事件。

日历事件使用保存字段 `meeting_date`、`meeting_start_time`、`meeting_duration_minutes` 和 `meeting_timezone`。开始时间采用 24 小时制 `HH:MM`，时长为正整数分钟，时区采用 IANA 名称，例如 `Asia/Shanghai`。日历结束时间由开始时间和时长计算。缺少开始时间或有效时长时，导出会显示错误，不会猜测时间。事件摘要使用会议名称，可选纪要摘要可作为事件说明；来源链接由当前会议结果路由生成。

也可从命令行启动工作台，再在浏览器中打开会议结果并下载日历文件。

```bash
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

如果需要直接从命令行调用下载接口，可在 URL 中传入当前会议的 `meeting` ID。ID 可从会议结果页地址中取得。

```bash
MEETING_ID=0123456789abcdef0123456789abcdef
curl --fail --location \
  --output "meeting-calendar.ics" \
  "http://127.0.0.1:8000/api/meeting-calendar/export?format=ics&meeting=$MEETING_ID"
```

在常用日历应用中选择导入或添加日历文件，再选取下载的 `.ics`。示例会议记录及其加载步骤见 [会议日历导出样例](examples/calendar_export/README.md)。

## 导入 SRT 或 WebVTT 字幕

在工作台的文件选择入口选取 `.srt` 或 `.vtt` 文件，也可拖放到上传区域。每次成功导入会创建一场独立会议，名称默认使用文件名。导入后可在“会议记录”中查看片段起止时间、正文和发言人，继续校对、修改发言人姓名、搜索原话并导出 Markdown、TXT、SRT、WebVTT 或 JSON。

独立字幕会议中的时间戳用于定位文字片段。原声回听和音频摘录需要会议包含源音视频。

SRT 正文开头的 `甲方：正文` 或 `甲方: 正文`、WebVTT 的 `<v 甲方>正文</v>` 会识别为发言人信息，并可在导入后统一更名。未带发言人信息的片段可在工作台补充标注。

在另一个终端执行以下命令，可生成内容对应的两份 UTF-8 示例字幕。

```bash
export TMPDIR="${TMPDIR:-/tmp}"
mkdir -p "$TMPDIR/fixtures"
cat > "$TMPDIR/fixtures/meeting.vtt" <<'VTT'
WEBVTT

00:00:01.000 --> 00:00:03.000
<v 甲方>请先确认发布计划。</v>

00:00:03.500 --> 00:00:06.000
<v 乙方>我会在周五前完成。</v>
VTT

cat > "$TMPDIR/fixtures/meeting.srt" <<'SRT'
1
00:00:01,000 --> 00:00:03,000
甲方：请先确认发布计划。

2
00:00:03,500 --> 00:00:06,000
乙方：我会在周五前完成。
SRT
```

从页面选择 `$TMPDIR/fixtures/meeting.srt` 或 `$TMPDIR/fixtures/meeting.vtt` 后等待导入完成。导入成功会显示会议记录，校验失败时可按页面提示修正文件。

### 格式限制与失败恢复

- 文件使用 UTF-8 编码，可带 BOM，支持 Windows 换行，扩展名为 `.srt` 或 `.vtt`。上传请求上限为 2 GiB。请将其他编码的字幕另存为 UTF-8 后导入。
- SRT 使用 `HH:MM:SS,mmm --> HH:MM:SS,mmm` 时间行，也兼容点号毫秒分隔符。WebVTT 以 `WEBVTT` 开头，时间戳使用 `HH:MM:SS.mmm` 或 `MM:SS.mmm`，例如 `00:00:01.000 --> 00:00:03.000`。
- 每个片段需要有效起止时间和正文，结束时间必须晚于开始时间。片段按源文件顺序保留，允许时间范围重叠。正文中的格式标签会移除，字符实体会解码，正文换行会保留。WebVTT 的 `NOTE`、`STYLE` 和 `REGION` 元数据块会跳过。
- 遇到空文件、空正文、损坏的字幕条目或无效时间戳时，整次导入会失败。按页面提示修正原文件，再从同一入口上传。
- 校验失败会显示错误并保留已有会议。保存失败时，先检查数据目录的写入权限和可用空间，恢复后重新导入。刷新页面或重启工作台后，可从会议列表重新打开已保存的记录。

## 校对与导出

转写完成后，可以点击“校对”修改片段文字，调整开始和结束时间，或拆分片段。需要标注新发言人时，可在单段的发言人选项中选择，也可先勾选连续片段再批量指定姓名。需要把“说话人 1”“说话人 2”等默认名称换成真实姓名或角色时，在工作台当前会议的“发言统计与标注”区域修改姓名并保存；无需逐段编辑姓名，工作台会同步更新该会议的关联转写片段、发言统计、行动项中的发言人引用和后续字幕导出。刷新页面后更名仍会保留。没有标注姓名的片段会显示为“未标注”。

在“会议记录”中找到要修正的片段，点击“校对”，直接修改文字，再点击“保存”；点击“取消”会丢弃本次未保存的文字。保存成功后页面立即显示新文本，并写入当前会议；刷新或重新打开会议后仍会保留。校对只更新该段文字，不重新转写，也不改变片段顺序、时间戳或已有发言人。若保存失败，页面会保留编辑内容并显示错误，不会提示保存成功；检查会议数据目录的写入权限和可用空间后，可再次点击“保存”。

校对完成后，可在“会议记录”中点击“下载完整 SRT”或“下载完整 WebVTT”。[字幕导出说明](#导出-srt-或-webvtt-字幕)

### 批量修正术语

在当前会议的“批量修正术语”中填写“查找文字”和“替换为”，点击“预览匹配”。预览按字面内容查找，不使用正则表达式，大小写不敏感；每处命中单独列出，默认勾选。检查原文和修订预览后，取消勾选不应修改的命中，再点击“修正所选内容”。有源录音时，可点击命中行的时间戳定位并回听对应片段。

点击“取消预览”不会更改会议。确认后，所选命中会立即保存到当前会议；片段顺序、时间戳和发言人保持不变。可点击“撤销上次修正”恢复最近一次批量修正，刷新或重启工作台后，已保存文字仍会保留。随后导出的 Markdown、TXT、SRT、WebVTT 或 JSON 会使用修正后的文字。可用 [术语批量修正合成样例](examples/term_correction/README.md) 查看示例记录和操作步骤。

### 循环试听片段并校对

可导入仓库中的演示录音 `tests/fixtures/search-and-correction.wav` 体验完整流程。首次导入音频需要等待本地转写完成，并确保 `ffprobe` 可从终端运行。打开该会议后，在播放器的片段控制中点击“上一段”或“下一段”定位并播放相邻片段，再点击“循环当前段”让当前片段从起点播放，并在片段结束时回到起点。循环开启时，点击“上一段”或“下一段”会切换到相邻片段并继续循环该段；点击“退出循环”会在当前位置继续播放。每个转写片段旁也有“循环本段”按钮。

点击片段的“校对”，修改示例文字并点击“保存”，再循环试听该片段核对。刷新会议后，已保存的文字仍会保留。字幕导入创建的会议没有源录音，仍可校对文字，但无法试听或循环播放。

运行真实浏览器冒烟可验证音频导入、片段循环、上一段/下一段切换、校对保存和刷新恢复。脚本通过文件选择上传 `tests/fixtures/short.wav` 并执行真实本地转写，再保存固定的短片段以便验证循环与校对。首次运行可能需要下载默认的 `tiny` 模型，且 `ffprobe` 必须位于 `PATH` 中。临时会议数据、服务日志、截图和 JSON 结果会保留在 `$TMPDIR/segment-loop-proofreading-*` 下。运行前安装浏览器冒烟依赖，并将 Playwright 指向已安装的 Chromium：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-loop-smoke-venv"
export MTS_MODEL_CACHE="${MTS_MODEL_CACHE:-$TMPDIR/models}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_segment_loop_proofreading.py
```

搜索修正内容时，在会议详情的“搜索会议原话”中输入新关键词；也可使用“跨会议搜索”查找已保存的文字。下载整场 Markdown 时，在“会议记录”区域点击“下载 Markdown”，或在格式菜单中选择“Markdown”后点击“导出”。搜索和导出读取已保存的片段文字。

### 跨会议搜索与回听

在工作台点击“选择文件”或拖放文件，即可导入各场会议的录音或 SRT、WebVTT 字幕。每个文件会创建一场独立会议，名称默认为文件名，日期默认为导入当天。需要按实际会议日期筛选时，可在“会议纪要”中修改日期。

在“跨会议搜索”中输入人名、产品名或短语，可按日期范围和会议筛选。结果会显示会议名称、会议日期、片段开始时间、已保存的发言人名称和命中上下文，并高亮关键词。点击结果后，工作台会打开对应会议、滚动到命中片段，并在播放器中定位到该片段的起点；不会自动播放，点击播放器的播放按钮后才会回听原声。转写编辑保存后，重新搜索即可查找更新后的文字。

没有匹配项时，工作台会显示“没有找到匹配内容。”缺少有效开始时间的结果显示“无时间戳”。会议有可播放的录音时，点击这类结果会提示“该命中片段没有可用的时间戳，无法定位播放。”会议缺少可播放的录音时，点击结果会提示“该会议没有可播放的录音，无法定位命中内容的播放时间。”

会议详情中的“搜索会议原话”可用于在当前会议内查找。输入关键词，并在“筛选发言人”中选择发言人，两项条件会同时生效；选择“全部发言人”可取消发言人限制。结果会显示命中数量、片段时间和带关键词高亮的上下文。点击命中或使用“上一个”和“下一个”按钮，可定位到对应转写片段及其时间戳；会议有源录音且片段时间有效时，也可回听原声。在筛选结果格式菜单中选择 TXT、Markdown、SRT 或 WebVTT，再点击“导出筛选结果”，即可导出当前匹配片段。导出内容仅包含同时符合当前关键词、发言人和有效时间范围的片段，并保留每段的发言人、起止时间戳和正文。

可直接用 [发言人筛选合成转写样例](examples/speaker_filter/transcript.json) 验证，无需上传真实会议或调用语音服务。在“会议记录”区域选择目标发言人，将格式切换为“Markdown”，再点击“导出筛选结果”，即可下载只含该发言人发言的 `.md` 文稿；每段均保留原始起止时间戳、发言人和正文。真实浏览器冒烟会启动临时工作台并读取该脱敏样例，核对页面筛选结果以及 TXT、Markdown 下载内容和时间戳：

```bash
uv run --locked python scripts/smoke_meeting_speaker_export.py
```

#### 关键词定位与引用导出

打开已保存会议的转写结果页，在关键词定位区域输入要查找的词语，再从命中结果中选择需要引用的片段。可复制引用内容，或下载所选片段；引用保留每段的起止时间戳、发言人和正文，便于在会议记录之外引用与核对。

#### 点击关键词命中片段并回听

先安装锁定依赖并启动工作台：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-search-listen-venv"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

在浏览器打开 `http://127.0.0.1:8000`，进入一场带源录音且转写中包含“发布计划”的会议，在“搜索会议原话”中输入“发布计划”，再点击对应命中项。工作台会定位到该转写片段及录音时间；随后主动点击播放器的播放按钮回听原声。单独导入 SRT 或 WebVTT 不包含源录音，不能用于回听。

可在另一个终端运行真实浏览器冒烟。它会自行启动隔离的工作台，使用两个项目样例会议验证跨会议搜索、点击命中后的定位和播放；示例关键词 `or` 同时命中这两份固定转写：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-search-listen-venv"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv run --locked python scripts/smoke_cross_meeting_search.py --fixtures --query or
```

`TMPDIR` 用于冒烟运行时的临时会议数据和服务日志目录，脚本结束会清理该目录。`PLAYWRIGHT_BROWSERS_PATH` 应指向已安装 Chromium 的 Playwright 浏览器缓存目录（常见 Linux 默认值如上）；本步骤复用现有浏览器，不安装 Chromium。样例录音配套的是预置转写文本，不代表 ASR 识别结果；脚本不运行 ASR，也不覆盖识别准确率。该脚本不保存截图或持久化完整日志；服务日志临时位于 `$TMPDIR/cross-meeting-search-smoke-*/server.log`，正常结束时随临时目录删除，检测到服务 traceback 时会将完整日志附在错误输出中。

可运行以下回归用例，检查关键词/发言人搜索过滤及筛选导出内容；它们覆盖 HTTP/API 行为，不替代浏览器中的点击定位检查：

```bash
uv run --locked pytest -q tests/test_transcript_search_web.py tests/test_speaker_filter_export_web.py
```

### 批量修改发言人姓名并同步整场会议

打开工作台当前会议，在“发言统计与标注”区域找到发言人列表。修改一位或多位发言人姓名或角色，再点击“保存姓名并同步”。更名会应用到这场会议所有使用该发言人的转写片段；统计列表、已保存行动项中的发言人引用及之后导出的 Markdown、TXT、SRT、VTT 和 JSON 都会读取更新后的名称。刷新页面后可确认保存结果。若只需给新片段标注发言人，仍可使用片段旁的发言人选项或批量标注工具。

### 合并重复发言人

在会议详情的“发言统计与标注”区域选择要合并的来源发言人和保留的目标发言人，点击预览后可检查即将转移的片段，再确认或取消。确认后，来源发言人的片段会归到目标发言人名下。合并只更新发言人归属，不改动转写片段文字和时间戳，也无需重新转写；发言统计、发言人筛选、行动项、决策及之后的导出会同步反映合并结果。

可运行冒烟脚本验证合并流程。脚本会在 `$TMPDIR` 中创建隔离环境，安装锁定的 `browser-smoke` 依赖，并运行本地 HTTP 测试和真实浏览器测试；需设置 `TMPDIR`，并确保 Playwright 可使用的 Chromium 已安装。浏览器测试使用 `tests/fixtures/short.wav` 和临时会议数据，不会启动语音识别：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
TMPDIR="${TMPDIR:-$(mktemp -d)}" bash scripts/smoke_speaker_correction.sh
```

浏览器检查会验证预览显示来源片段、取消不更改数据、确认后来源片段归入目标发言人、片段筛选及统计同步，以及片段文字、时间戳和全场总时长保持一致。随后会点击发言统计并检查播放器定位到对应片段，导出 JSON，刷新页面并重启工作台，确认统计、合并结果和音频仍可用，同时检查浏览器错误和服务器错误响应。

### 查看发言统计并定位回听

打开会议详情，在“发言统计与标注”区域查看每位发言人的发言时长、片段数（轮次）、时长占比和轮次占比。时长为该发言人所有片段的结束时间减开始时间之和；每个转写片段计作一轮。时长占比按全场片段的总时长计算，轮次占比按全场片段总数计算，未标注片段也计入全场总量。

点击发言人的统计项，工作台会清除当前搜索词和发言人筛选，显示该发言人的首个转写片段，并将播放器定位到片段起始时间。也可直接点击任意转写片段的文字或时间回听。

可使用真实本地工作台和示例会议运行浏览器冒烟，核对统计数据并点击统计项验证片段与音频定位：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv sync --locked --extra browser-smoke
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked pytest -q tests/test_speaker_stats_web.py
```

示例会议中，乙方有 5 秒发言、2 个片段，时长占比为 50%，轮次占比为 33.3%；点击乙方统计项会跳到首个乙方片段，并定位到 1 秒处。测试通过正式 CLI 启动工作台并加载示例录音和预置转写，不运行语音识别模型。

如需同时核对会议摘要、发言统计定位和发言人 TXT 导出，可运行独立的真实浏览器冒烟脚本。它会在 `$TMPDIR` 下创建临时会议数据，使用 `tests/fixtures/short.wav` 作为可回听的脱敏录音，不调用 ASR 模型；脚本结束后会自动清理临时目录：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-smoke-venv"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_speaker_summary.py
```

该冒烟会检查页面中的会议摘要和每位发言人的时长、轮次及占比，点击统计项后确认筛选被清除、转写片段恢复显示且播放器跳到首段；随后下载目标发言人的 TXT 并逐行核对。导出行格式为 `[HH:MM:SS:mmm–HH:MM:SS:mmm] 发言人：正文`，同时检查浏览器错误、页面异常和服务器 5xx 响应。

### 按发言人筛选并导出当前结果

在会议详情的“发言统计与标注”区域，从“筛选发言人”菜单中选择一位发言人或“未标注”，会议记录会只显示符合条件的片段；选择“全部发言人”可清除发言人筛选。在“搜索会议原话”中输入关键词，可同时叠加关键词筛选。选择 TXT、Markdown、SRT 或 WebVTT，再点击“导出筛选结果”，即可导出当前匹配片段；只输入关键词时会导出关键词匹配片段，选择“未标注”时可导出未标注片段。若设置了有效的起止时间范围，导出也会叠加该范围，与页面当前显示保持一致。导出内容保留每段的发言人、起止时间戳和正文；Markdown 还会包含会议或发言人标题，SRT/WebVTT 保留原时间轴。筛选结果为空时，页面会提示“没有找到符合条件的片段”，导出时会显示无匹配条件的错误说明。

### 按时间范围筛选并导出 TXT

在会议详情的时间范围控件中填写开始和结束秒数。例如，只分享会议第 2 到第 3 分钟的讨论时，输入开始 `120`、结束 `180`，再点击时间范围导出。只有两个输入都是非负有限秒数且开始不晚于结束时才会启用时间筛选；空白、不完整、非法或逆序的输入不会误隐藏片段，页面会显示相应提示。

有效范围按闭区间相交筛选转写片段：片段的有效起止时间与范围有任一点重叠即可保留，跨越边界的片段不会被切开，原始时间戳和正文会完整导出。时间范围会叠加当前关键词、发言人或“未标注”筛选；没有匹配片段时不会发起导出，并会在时间范围状态提示中说明。缺少有效非负起止时间的片段不会包含在结果中。

“导出时间范围 TXT”入口始终导出 TXT 转写内容，不会修改源录音，也不等同于“剪出这段原声”；后者用于生成音频摘录。需要将当前时间范围及其他筛选条件匹配的片段导出为 SRT 或 WebVTT 时，请在格式菜单选择对应格式并点击“导出筛选结果”。

按上文设置隔离环境并安装依赖后，可复用已有 Chromium 运行真实页面冒烟；脚本会通过工作台上传五段临时 VTT，按 Issue #72 的 `1`–`6` 秒范围筛选并下载，逐行核对 TXT 内容，同时保留原有 `3.5`–`5.5` 秒及未标注片段检查，再检查清空范围及无匹配提示，不调用语音模型：

```bash
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}" \
  uv run --locked python scripts/smoke_transcript_time_range_export.py
```

### 组合筛选与导出浏览器冒烟

按发言人和时间范围导出的网页入口及实现位置如下，便于从界面一路追到后端：

- 页面控件在 `meeting_transcript_studio/static/index.html` 的 `#time-range-start`、`#time-range-end`、`#time-range-export`、`#speaker-filter` 和 `#speaker-export`。
- 前端筛选与导出在 `meeting_transcript_studio/static/app.js` 的 `renderSegments`、`readTimeRangeFilter`、`exportTimeRangeTranscript` 和 `exportSpeakerTranscript`；有效范围按闭区间相交，导出保留原始时间戳。
- 组合筛选请求由 `meeting_transcript_studio/web.py` 的 `_export` 处理，时间范围校验和相交筛选由 `meeting_transcript_studio/transcript_time_range/time_range.py` 的 `filter_segments_by_time_range` 实现。
- 本节的简体中文操作说明对应前面的“按发言人筛选并导出当前结果”和“按时间范围筛选并导出 TXT”；可执行证据脚本为 `scripts/smoke_transcript_filtered_export.py`。

脚本使用 `tests/fixtures/short.wav` 和临时会议数据，不调用语音识别模型。它启动真实本地工作台，通过 `/api/meetings/select` 载入脱敏样例，选择“林然（产品）”，填写 `6.5`–`7.5` 秒，在浏览器中确认页面只显示第 4 段（`1 / 4 段`），然后实际下载 TXT 并逐行核验发言人、正文、原始起止时间戳及与范围相交关系。它还验证无匹配关键词、无匹配时间范围，以及缺少结束值、非法数字、负数、`Infinity` 和逆序范围提示；浏览器 `console.error`、页面异常、HTTP 5xx 或服务日志 `Traceback` 也会使脚本失败。

在仓库根目录执行以下命令即可复现（Chromium 可由最后一条命令安装）：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-smoke-venv"
uv sync --locked --extra browser-smoke
uv run --locked playwright install --with-deps chromium
uv run --locked python scripts/smoke_transcript_filtered_export.py
```

本次真实运行输出包含：

```text
通过：已通过会议选择接口载入脱敏样例并启动真实本地工作台。
通过：林然（产品）+ 6.5–7.5 秒实际下载 TXT，并核对发言人、正文和原始时间戳。
下载内容：[00:00:07:000–00:00:08:000] 林然（产品）：我再补充一项。
通过：无匹配关键词、无匹配时间范围及缺失/非法/负数/无穷/逆序范围提示均符合预期。
```

与本功能相关的 CI 冒烟步骤见 `.github/workflows/ci.yml`：工作流安装 `browser-smoke` 依赖和 Chromium，并运行 `scripts/smoke_transcript_filtered_export.py`；该步骤没有 `continue-on-error`，因此断言失败会以非零状态退出并阻断 CI job，而不是只记录警告。旧的 `scripts/smoke_speaker_transcript_export.py` 仍可用于兼容性的窄覆盖检查。

### 会议详情、转写与发言统计入口恢复冒烟

会议详情、逐段转写和发言统计都在同一工作台视图中：先打开或选择会议，在“会议纪要”查看会议名称和日期，在“会议记录”查看转写片段，再到“发言统计与标注”查看统计并点击发言人定位回听。可用以下命令运行对应的恢复冒烟；它会强制执行浏览器验证，并在临时目录写出脱敏截图和 `SMOKE_EVIDENCE` 验证日志：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
TMPDIR="${TMPDIR:-$(mktemp -d)}" bash scripts/smoke_meeting_view_recovery.sh
```

此冒烟使用合成的甲方/乙方中文转写和 11 秒静音音频验证会议详情、转写和发言统计视图的恢复，不含真实会议录音或个人信息，不执行音频识别，也不验证识别准确率。

### 会议章节书签

回听长会议时，可在播放器的当前位置添加章节书签并填写标题，例如“预算讨论”或“发布计划”；也可从目标转写段落旁直接添加书签。你可以在章节目录中改名、调整时间或删除书签。点击章节会定位到对应转写段落，并从该时间点回听录音；没有录音的会议仍可使用章节定位转写。书签保存在本机的会议数据中，刷新页面或重启工作台后仍会保留。使用目录的 Markdown 导出操作，可下载按时间排列的章节目录，便于分享或之后快速回听。

### 自动整理议题章节

完成一场会议的转写后，打开会议详情中的“自动议题章节”区域即可从转写片段整理章节建议。每章会显示从原文提取的标题和起止时间；点击时间按钮会从该章起点播放，并将转写列表滚动到对应片段。

你可以直接改标题和起止时间，也可以拆分、合并、删除章节，或填写标题与起止秒数手动新增章节。编辑完成后点击“保存章节”，章节会随当前会议保存，刷新后仍可查看。时间范围必须有效、按顺序排列且彼此不能重叠。自动议题章节覆盖一段转写范围；“会议章节”里的手工标记则只记录播放器时间轴上的定位点，两者各自保存。

要制作双语字幕，在片段列表勾选需要翻译的段落，选择原文语言和目标语言并点击“翻译所选片段”；也可点击“全选片段”一次选择整篇转写。默认原文语言为简体中文。译文会与原文并排显示，点击片段旁的“编辑译文”即可逐段修改，完成后自动保存。确认译文后点击“导出双语 SRT”，每个字幕条目会同时包含原文和译文，并沿用该片段的起止时间。未翻译的片段不会包含在双语字幕导出中。

翻译默认使用 MyMemory 免费服务，需要联网并受其服务可用性和额度限制。也可通过 `MTS_TRANSLATION_URL` 指向兼容 MyMemory `/get` 接口的自建翻译服务：

```bash
MTS_TRANSLATION_URL=https://translate.example.com/get uv run --locked meeting-transcript-studio
```

在“发言人标注”区域为每位发言人选择颜色，保存后，该发言人的转写片段和标签会使用同一颜色；音频定位视图也会显示对应颜色及发言人姓名，便于在较长的会议中辨认正在回听的对话。颜色属于当前会议，刷新页面或重启工作台后会恢复。点击片段或时间跳转播放时，可结合颜色和姓名确认定位到的发言人。

在搜索框中输入词语或短句，可查看命中位置并跳转回听。每段也有独立复制按钮，页面工具栏可复制全文。

### 批量纠正人名、产品名与专业词

在有转写结果的会议编辑器中打开“批量修正术语”，在“查找文字”输入识别错误的写法，在“替换为”输入正确写法，然后点击“预览匹配”。查找词按字面内容匹配，不作为正则表达式处理（英文字母大小写不敏感）；预览读取当前编辑器内容但不保存，随后显示命中总数，以及每处所在片段的时间和替换前后文本。查找词为空时会提示输入文字；没有命中时会显示“找到 0 处匹配”，不会应用更正。取消或离开预览不会保存本次预览或应用批量更正；取消勾选的命中也会保留原文。

确认点击“修正所选内容”后，仅修改所选片段的正文，保留原有段落标识、起止时间戳、发言人和会议章节书签，不需要重新转写。修改会保存到当前会议，刷新页面或重启服务后仍保留。如需撤回最近一次批量纠词，点击“撤销上次修正”；撤销只针对最近一次批量操作。在“跨会议搜索”中重新搜索修正后的文字，可确认结果上下文已更新并仍指向正确会议和片段。后续导出 Markdown、TXT、SRT、WebVTT 或 JSON 时会读取修正后的文字稿。

### 导出 SRT 或 WebVTT 字幕

打开会议详情，在“会议记录”中点击“下载完整 SRT”或“下载完整 WebVTT”，可下载本场会议的完整字幕；这两个按钮不受页面上的关键词、发言人（包括“未标注”）或时间范围筛选影响。工作台会先保存当前转写，再导出全部记录。

只导出当前筛选内容时，在发言人筛选旁的格式菜单选择“SRT”或“WebVTT”，再点击“导出筛选结果”。输出仅包含当前关键词、发言人和时间范围条件匹配的片段；SRT/WebVTT 保留这些片段原有的起止时间戳，不会重新起算时间轴或裁切跨越筛选范围边界的片段。筛选导出的用法见“按发言人筛选并导出当前结果”。

字幕按会议记录中的片段顺序排列，包含每段的起止时间和校对后的正文。带发言人标注的条目显示为 `发言人：正文`。SRT 使用序号和逗号毫秒时间戳，WebVTT 以 `WEBVTT` 开头并使用点号毫秒时间戳。下载的 `.srt` 或 `.vtt` 可导入支持该格式的视频播放器或剪辑软件。

导出需要带有效起止时间的转写片段。会议为空或片段时间戳有误时，可按页面提示补充或修正片段后重试。

### 导出带时间戳的 Markdown 转录

在会议详情页的“会议记录”区域，点击右上方的“下载 Markdown”即可直接导出；也可以在“格式”菜单选择“Markdown”，再点击“导出”。工作台会先保存当前转写，然后下载 `会议记录.md`。文件包含本场会议的完整转写；每段均列出起止时间戳、发言人和校对后的正文，未标注发言人的片段会注明“未标注”。文件还会附上当前会议已保存的行动项，包含负责人、截止日期和来源原文；尚未确认保存的候选不包含在内。如需只导出关键词搜索结果或指定发言人的片段，请使用前文对应的筛选导出功能；筛选导出仅包含匹配转录片段，不附加行动项。

同一格式菜单也可导出 TXT 和 JSON；TXT 会为每段列出发言人、起止时间和校对后的正文，未标注片段会注明状态。

### 导出带时间戳的会议纪要 PDF

在会议详情页打开“会议纪要”面板即可整理打印版纪要。预览会沿用当前会议名称、日期、已校对的转写片段和发言人标注，并把每段的开始时间显示在正文旁边。摘要编辑框支持直接输入会议背景、结论和后续安排，修改会保留在当前会议记录中。

在“段落显示”选项中选择是否显示说话人、时间戳及是否包含转写正文，再查看右侧预览确认分页和内容。点击“导出 PDF”会下载适合 A4 打印的中文纪要文件，文件名使用会议名称；会议日期显示在 PDF 正文中。导出前可先完成发言人更名和转写校对，预览与 PDF 会读取最新内容；需要重新整理时，回到面板编辑摘要或显示选项后再次导出即可。

### 导出单文件 HTML

在格式菜单中选择“离线 HTML”。导出前请先保存当前纪要；生成的 `transcript.html` 会包含会议名称、日期、摘要、章节、议题、发言人、片段时间戳和正文。文件内容自包含且不依赖外部资源，可直接离线打开。

单文件 HTML 不包含源音频，不能直接回听。双击 `transcript.html` 或使用浏览器打开后，可以搜索和打印；需要回听时请回到工作台或使用原始音频。

### 批量纠词冒烟流程

使用真实转写编辑入口验证完整流程：

1. 启动工作台并打开一场已转写、录音仍可播放的会议，记下将要修正片段的起止时间。
2. 在“批量修正术语”中输入反复出现的错词和正确写法，点击“预览匹配”，核对命中数量及每段修改前后的文字。
3. 取消勾选一处命中，点击“修正所选内容”。刷新页面或重启服务后重新打开同一会议，确认已选中的命中已修正、排除的命中仍保留原文。
4. 在“跨会议搜索”中重新搜索修正后的文字，确认命中上下文显示更新后的内容，并能打开正确会议和片段。
5. 点击已修正片段的文字或时间，确认播放器跳到对应位置并能播放原声；核对该片段的发言人和起止时间与修正前一致。
6. 在“会议记录”中分别点击“下载完整 SRT”和“下载完整 WebVTT”。打开两个文件，核对已选中的条目使用修正后的文字、排除项使用原文，并逐段核对发言人和起止时间。

### 批量纠词浏览器冒烟

在项目根目录同步锁定依赖后运行真实服务与 Chromium 浏览器冒烟。Playwright 会复用本机已有浏览器，不需要重新下载 Chromium：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-venv"
export UV_CACHE_DIR="$TMPDIR/uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_terminology_correction.py \
  --evidence-dir evidence/terminology-correction-round2
```

脚本使用隔离的合成会议与脱敏 WAV，通过会议详情页实际操作预览、取消、无匹配和部分确认（命中 3 处、实际修正 2 处），验证刷新及服务重启后的持久性，并从页面导出 SRT/WebVTT 核对正文、时间戳、发言人和章节书签。过程不调用语音识别或在线转录服务；截图、服务日志、导出字幕和 `result.json` 保存在指定证据目录。若需额外验证旧版字幕交付流程，可再运行：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv sync --locked --extra browser-smoke
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_terminology_correction.py
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_correction_delivery.py --launch
```

第一个脚本会启动本地工作台和真实 Chromium，打开带有预置转写的示例会议，在纠词面板中排除一处命中并应用其余修正。重启后检查保存结果、片段回听定位以及 SRT 和 WebVTT 字幕。第二个脚本使用两场预置会议，重启服务后确认修正内容仍可跨会议搜索并打开正确片段，再下载并逐字核对 SRT 和 WebVTT。两个流程都不运行语音识别模型，并使用临时数据目录。

### 发言人更名冒烟流程

手动验证时，在已有转写且至少标注两位发言人的会议中，记下原转写、统计和行动项里的名称。在发言人列表中把两位发言人改为姓名或角色并保存。刷新后确认关联片段、统计和行动项都显示新名称，并点击片段验证原声定位和播放。在“会议记录”中点击“下载完整 SRT”，核对字幕的发言人姓名和片段起止时间。

也可用真实 Chromium、项目服务和 faster-whisper 执行端到端冒烟。运行前安装浏览器依赖，并将 Playwright 指向机器上已安装的 Chromium：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv sync --locked --extra browser-smoke
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_speaker_renaming.py
```

脚本使用两段脱敏示例录音完成真实语音转写，添加两位发言人和一条行动项，再批量改名、刷新页面并检查统计、行动项、SRT 与 WebVTT。数据保存在独立临时目录，不会修改已有记录；首次运行可能需要下载 `tiny.en` 模型。

### 会议章节书签浏览器冒烟

安装 `browser-smoke` 依赖，并将 Playwright 指向机器上已安装的 Chromium 后，运行：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_meeting_chapter_bookmarks.py
```

该流程复用 `PLAYWRIGHT_BROWSERS_PATH` 中已安装的 Chromium，不会重复下载浏览器；以上命令只同步 Python 测试依赖并运行脚本，不要在每次运行前执行 `playwright install`。脚本使用独立临时数据验证章节书签流程，结束后会清理临时目录。

### 真实转写与议题章节端到端冒烟

使用真实 Chromium、项目本地服务和 faster-whisper 验证音频导入、议题章节编辑与逐章回听定位：

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv sync --locked --extra browser-smoke
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_topic_chapters.py
```

脚本会上传仓库提供的演示录音 `tests/fixtures/search-and-correction.wav` 并完成真实转写，再验证生成至少两章、改名、调时、拆分、合并、删除、新增、保存恢复以及逐章播放器和转写列表定位。脚本使用独立临时数据目录，不读取预置转写 JSON 或模拟接口。首次运行需要下载 `tiny.en` 模型。项目服务基于 Python 标准库 `ThreadingHTTPServer`。

### 从转写整理会议行动项

在页面顶部“跨会议搜索”输入原文关键词，点击结果打开已保存会议，即可查看转写和行动项。行动项功能直接复用已有转写，候选整理、编辑、复制和导出均在本机完成。

1. 在“会议行动项”面板点击“从转写生成候选”，查看事项建议及来源原文、起止时间戳和可用的发言人信息。
2. 核对并编辑事项、负责人和可选截止日期，勾选后点击“添加所选”保存。原文未明确的负责人或日期保持留空，界面和 Markdown 显示“未指定”，可在核对后补充。也可在转写片段中划选文字，点击“添加行动项”手动创建。
3. 在已保存清单中修改内容并点击“保存修改”，或勾选完成、删除条目。行动项随会议保存，刷新页面或重启工作台后可继续整理。点击来源原文可定位对应转写，会议包含源录音时还可跳转回听。
4. 按状态、负责人和截止日期筛选，再点击“复制 Markdown”复制到剪贴板，或点击“导出 Markdown”下载 `.md` 文件。两种方式都使用当前筛选下已保存的事项，包含完成状态、负责人、截止日期、来源原文和起止时间戳。

候选需人工确认后加入清单。没有明确待办时可从片段手动添加，空清单的 Markdown 显示“暂无行动项。”。现有 CSV 和日历 `.ics` 导出也沿用当前筛选，CSV 保留来源时间戳，`.ics` 将有截止日期的事项导出为全天事件，并提示跳过的无日期条目数。

#### 固定合成转写样例

在仓库根目录安装依赖后，可直接启动 `examples/action_items/` 中的样例。

```bash
uv sync --locked
uv run --locked python examples/action_items/demo.py
```

浏览器打开 <http://127.0.0.1:8765>，在“跨会议搜索”输入“预算方案”，点击结果打开样例，再按上面的步骤生成候选、核对保存、复制或下载 Markdown。`transcript.json` 包含两段固定合成转写，可核对明确负责人和日期，以及缺失字段显示“未指定”的情况。播放器复用 `tests/fixtures/short.wav` 中的 JFK 1961 年英语演讲夹具，中文合成转写与音频独立编写，时间戳用于验证定位与跳转。样例使用退出即清理的临时会议库，直接载入文字稿，整个行动项流程均在本机完成。可用 `--host` 和 `--port` 调整监听地址。样例来源说明见 [SOURCE.md](examples/action_items/SOURCE.md)。

#### 行动项浏览器冒烟

`scripts/smoke_meeting_action_items.py` 启动真实工作台与 Chromium，使用临时预置转写验证查看、候选确认、手动添加、编辑事项和负责人、完成状态、刷新恢复、来源定位，以及 Markdown 复制和实际下载。运行前安装浏览器测试依赖，并将 Playwright 指向已安装的 Chromium。

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_meeting_action_items.py
```

设置 `MTS_ACTION_ITEMS_SMOKE_ARTIFACTS` 可保留实际下载的 Markdown 和截图。脚本直接读取本地固定转写，并用样例音频验证来源时间定位。

#### 行动项编辑与导出专项浏览器冒烟

`scripts/smoke_meeting_action_items_export.py` 使用真实 Chromium 和隔离的临时会议库，验证读取已保存会议、人工确认候选、编辑保存后持久化，以及实际下载并核对包含时间戳和来源原文的简体中文 Markdown 与 CSV 文件；其中 CSV 还会校验 UTF-8 BOM 和中文字段，并确认两种文件均不导出未人工确认的候选。脚本自行启动本地工作台，使用固定合成转写，不需要语音识别模型或额外服务，也不会修改已有会议。

以下命令将 uv 虚拟环境和下载缓存放在 `$TMPDIR` 下，并复用 `PLAYWRIGHT_BROWSERS_PATH` 指向的已安装 Chromium；不运行浏览器安装命令：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-action-items-export-venv"
export UV_CACHE_DIR="$TMPDIR/meeting-transcript-studio-action-items-export-uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_meeting_action_items_export.py
```

### 生成会议后续跟进草稿

打开会议详情中的“跟进邮件草稿”区域生成草稿。内容基于当前会议名称、日期、已保存的纪要摘要和行动项，可直接编辑，再复制到剪贴板或下载为文本文件。生成时，负责人沿用已保存行动项中的负责人，转录来源时间戳取自该行动项关联转写片段的开始时间。

### 从转写整理会议决策

转写完成后，在转写列表中选中作出决定的片段，点击“添加决策”，填写决策表述后点击“保存决策”。记录会显示在会议详情的“会议决策”区域，可以编辑决策表述或删除记录。每条决策保留来源片段的时间戳和发言人信息。点击决策记录中的时间戳或原文，可让播放器跳到对应位置并播放原声，便于核对当时语境。决策随会议保存，刷新页面或重启工作台后仍可查看。

真实音频浏览器冒烟会启动本地工作台和 Chromium，上传录音并使用 faster-whisper 转写，创建多条决策，验证编辑、删除、重启恢复及播放器回听。默认录音是原创演示样例。要验证真实会议，请先准备本地会议录音，并通过 `MTS_SMOKE_AUDIO` 指定文件；中文录音可设置 `MTS_LANGUAGE=zh`。安装浏览器依赖，并将 Playwright 指向机器上已安装的 Chromium 后，运行以下命令。

```bash
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv sync --locked --extra browser-smoke
UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_decision_log.py
```

使用真实会议录音时运行：

```bash
MTS_SMOKE_AUDIO=/path/to/meeting.wav MTS_LANGUAGE=zh \
  UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-transcript-studio-smoke-venv" uv run --locked python scripts/smoke_decision_log.py
```

首次运行需要下载 faster-whisper 模型，耗时取决于网络、录音长度和机器性能。冒烟脚本将会议数据保存在独立临时目录，并在退出时清理。

### 选中发言剪出原声

在转写编辑器中选中需要分享的发言，点击“剪出这段原声”打开试听面板。连续片段和不连续片段都可以选；多个片段会按勾选顺序拼接，不要求按录音时间排序。每段都可设置标题和 0 至 5 秒的前后留白，面板会显示按原片段时间及留白计算出的实际截取边界；留白超出录音边界时会截到录音起止处。生成试听后，可播放并调整边界，确认后下载一条 M4A 精华音频，同时下载 Markdown 摘录。摘录会列出会议名称、每段原始时间范围和对应转写文字，方便收听者查找上下文。

剪辑和导出使用本机 FFmpeg（需提供 `ffmpeg` 和 `ffprobe` 命令）。首次导入时，网页会将源录音保存在工作台数据目录，以便稍后按转写时间生成和试听摘录。摘录需要会议包含源音视频；独立字幕会议无法生成原声。

### 连续片段 WAV 与 SRT 导出

在会议详情页“会议记录”下方的“连续片段导出”中，选择起始和结束转录片段。导出范围包含两端片段及其间的全部原声，可分别设置 0 至 5 秒的起点和终点留白；留白超出录音边界时会截到录音起止处。点击“试听连续片段”生成试听，点击“下载 WAV + SRT ZIP”下载压缩包。下载使用服务端已保存的校对稿；请先保存尚未保存的校对或时间戳修改。ZIP 内含 `audio.wav` 和 `subtitles.srt`，SRT 只列出所选转录片段，时间戳以导出 WAV 起点为零并与音频对齐。下载文件名包含会议名称、起止片段序号和精确时间范围。此导出不会修改原录音、转录正文或章节书签。

没有可用源录音（例如独立字幕会议）时，页面显示“当前会议没有可用的源音频，不能试听或下载连续片段。”连续片段裁切、试听和 ZIP 下载使用运行工作台的本机 `ffmpeg` 与 `ffprobe`，两条命令都须在工作台进程的 `PATH` 中可用。请按“安装与启动”一节安装 FFmpeg；Debian 或 Ubuntu 可用 `sudo apt install ffmpeg`，macOS 可用 `brew install ffmpeg`。安装后重启工作台以确保进程的 `PATH` 已更新。多片段编辑器“剪出这段原声”仍按勾选顺序拼接发言，下载 M4A 原声和 Markdown 摘录。预置音频与已保存稿件的回放步骤见[音频摘录样例](examples/audio_excerpt/README.md)。

#### 自动化真实浏览器冒烟

以下脚本启动本地工作台，并在正式会议结果页加载已保存的音频摘录样例。真实 Chromium 页面会选择连续片段、生成并播放试听、下载 WAV + SRT ZIP，并断言 ZIP 内含 `audio.wav` 与 `subtitles.srt`；脚本还会核验 WAV 的采样格式、时长和源音频裁切边界，并检查 SRT 片段范围及相对时间戳。同时导入无音频字幕会议检查中文提示。脚本检查浏览器控制台错误、页面异常和 HTTP 5xx。样例配套的是预置稿件，冒烟不调用 ASR。安装锁定依赖后运行（复用本机已有的 Chromium，不需要重新下载浏览器）：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-audio-excerpt-venv"
export UV_CACHE_DIR="$TMPDIR/meeting-audio-excerpt-uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_meeting_audio_excerpt.py
```

冒烟会将临时会议数据、结果页与导出操作截图、下载 ZIP、`ffprobe` 输出及 ZIP、WAV 和 SRT 核验结果保存在 `$TMPDIR/meeting-audio-excerpt-smoke-*/`，并在退出时停止本地服务。

成功时，`run-report.json` 汇总所选范围、ZIP 成员、音频边界与字幕时间戳核验、会议状态保持结果和浏览器错误；失败时，`failure.json` 记录异常类型与信息，`server.log`、`run.log` 和 `browser-errors.json` 保留服务端及浏览器诊断。CI 会在失败或成功后上传该证据目录为 `meeting-audio-excerpt-smoke-*` 工件；本地复验可直接使用脚本打印的目录路径，或通过 `--evidence-dir /path/to/evidence` 指定固定目录。

还可单独运行无浏览器的真实音频与 HTTP 导出测试：

```bash
uv run --locked pytest -q tests/test_selected_audio_clips.py tests/test_selected_audio_clips_audio.py tests/test_selected_audio_clips_web.py
```

## 命令行转写

不启动网页时，也可以直接转写文件。以下命令使用仓库内的真实短音频样例：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_CACHE_DIR="$TMPDIR/uv-cache"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
export MTS_MODEL_CACHE="$TMPDIR/models"
export MTS_MODEL=tiny.en
export MTS_LANGUAGE=en
OUTPUT_DIR="$TMPDIR/meeting-transcript-studio-output"
mkdir -p "$TMPDIR/fixtures"
cp tests/fixtures/short.wav "$TMPDIR/fixtures/short.wav"

uv sync --locked
uv run --locked meeting-transcript-studio \
  --input "$TMPDIR/fixtures/short.wav" \
  --output "$OUTPUT_DIR"

for file in transcript.md transcript.txt transcript.srt transcript.vtt transcript.json transcript.html; do
  test -s "$OUTPUT_DIR/$file"
done
rg -iq 'ask not what your country can do for you' "$OUTPUT_DIR/transcript.txt"
TRANSCRIPT_JSON="$OUTPUT_DIR/transcript.json" uv run --locked python -c 'import json, os; segments = json.load(open(os.environ["TRANSCRIPT_JSON"], encoding="utf-8")); assert segments and all(segment["text"].strip() for segment in segments); print(f"已核对 {len(segments)} 段有效转写")'
```

这条路径先按 `uv.lock` 冷安装，再通过正式 CLI 对仓库内 11 秒英语会议录音调用真实 `tiny.en` 模型，不使用预置转写 JSON 或模拟接口。首次运行需要联网下载模型。成功时会生成 `transcript.md`、`transcript.txt`、`transcript.srt`、`transcript.vtt`、`transcript.json` 和 `transcript.html`；命令会检查六个文件非空、TXT 中含有 JFK 演讲的 “ask not what your country can do for you”，并确认 JSON 中存在有效片段。替换 `--input` 后的路径即可处理自己的音视频文件。

## 模型设置

默认模型为多语言 `tiny`，通过 CPU 和 int8 模式运行。可用环境变量选择其他 faster-whisper 模型、指定模型缓存目录或设置识别语言：

```bash
MTS_MODEL=base MTS_MODEL_CACHE=./models MTS_LANGUAGE=zh \
  uv run --locked meeting-transcript-studio
```

`MTS_MODEL` 可设为 faster-whisper 支持的模型名称，例如 `tiny`、`base`、`small` 或 `medium`。模型越大通常需要更多内存、磁盘空间和转写时间。默认模型缓存在系统临时目录下的 `meeting-transcript-studio/models`。

首次使用模型时需要联网下载；遇到模型准备失败，请按错误信息检查网络，并确认模型缓存目录存在且当前用户可写。重试使用原任务 ID 和 `POST /api/transcription/retry?id=...`，服务端继续处理保留的上传文件，不会新建上传任务。

## 文件与隐私

语音识别在本机完成。网页上传期间先使用系统临时目录处理，转写开始前还会在会议数据目录的 `transcription-retries/<任务 ID>/` 保留一份上传文件，以便失败后重试；失败时该副本会继续保留，成功保存会议记录及源录音后会删除。工作台默认在启动目录下的 `.meeting-transcript-studio/` 保存会议库。每场会议都有独立记录，包含自己的文字稿、译文、校对内容和源录音，供重启后继续搜索、校对、预听和生成摘录。导入其他会议会新增记录并保留已有会议。可通过 `MTS_DATA_DIR` 指定会议库及录音的存储目录；使用同一会议库时需在每次启动时设置同一个绝对路径：

```bash
MTS_DATA_DIR="$HOME/meeting-transcript-studio-data" uv run --locked meeting-transcript-studio
```

首次安装依赖和下载模型时需要网络；语音识别在本机运行，不会将录音发送到远程转写服务。翻译是可选的在线功能：只有你选中并提交翻译的片段文字会发送给配置的翻译服务，音视频文件不会发送。使用默认设置时，该服务为 MyMemory。请勿提交不适合发送到第三方服务的敏感内容。

分享导出的 HTML 前，请检查会议名称、日期和摘要，确认姓名和角色、章节及精确时间戳，以及译文是否适合公开。HTML 不会自动脱敏；不要分享整个 `.meeting-transcript-studio/` 数据目录。

## 开发与验证

可运行以下冒烟脚本检查完整 Markdown 下载。脚本使用临时会议数据启动真实 HTTP 服务，验证页面中的下载入口，并核对导出内容包含标题、原始顺序、时间戳、发言人和正文，以及下载响应头和文件名。无需浏览器、音频或语音识别模型；临时数据会在运行结束后清理。

```bash
uv run --locked python scripts/smoke_transcript_markdown_export.py
```

运行 SRT 冒烟脚本可验证字幕导出：它启动真实本地工作台，通过 HTTP 保存带时间戳的多段转录稿，再从已保存记录下载 SRT 文件并检查序号、时间范围、正文和发言人；同时确认空转录稿可保存且会返回无片段状态。脚本使用 `$TMPDIR` 下的临时数据，不需要浏览器、音频或语音识别模型：

```bash
python scripts/smoke_transcript_srt_export.py
```

会议详情页字幕导出冒烟会启动本地工作台，通过真实 HTTP 请求选择临时会议并分别下载 SRT 与 WebVTT，检查正文、发言人、片段顺序和毫秒时间戳；也会确认空转录及缺失时间戳时返回清晰错误，不生成字幕文件。它不需要浏览器、音频或语音识别模型：

```bash
uv sync --locked
uv run --locked python scripts/smoke_meeting_subtitle_export.py
```

在仓库根目录用 Bash 运行以下命令，依次验证跨会议搜索结果重开、筛选字幕导出和字幕下载重试。每次运行都会在 `$TMPDIR`（默认 `/tmp`）下新建目录，用来存放 Python 虚拟环境、uv 缓存和冒烟产物。Playwright 会复用已安装且与锁定版本匹配的 Chromium。如果浏览器安装在自定义缓存目录，请先将 `PLAYWRIGHT_BROWSERS_PATH` 指向该目录。

```bash
(
  set -e
  smoke_tmpdir="$(mktemp -d "${TMPDIR:-/tmp}/meeting-subtitle-smoke.XXXXXX")"
  export TMPDIR="$smoke_tmpdir"
  export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
  export UV_CACHE_DIR="$TMPDIR/uv-cache"
  export PYTHONDONTWRITEBYTECODE=1
  printf '本次运行目录为 %s\n' "$TMPDIR"

  uv sync --locked --extra browser-smoke
  uv run --no-sync python scripts/smoke_meeting_result_reopen.py
  uv run --no-sync python scripts/smoke_meeting_filtered_subtitles.py
  uv run --no-sync python scripts/smoke_meeting_subtitle_retry.py
)
```

三个脚本会自行启动本地工作台，使用临时字幕或预置转写，无需 ASR 模型。下载重试脚本通过本地代理模拟首次 SRT 下载失败，检查页面提供“重试下载”，并核对重试是否沿用原会议和筛选条件及是否下载了正确的字幕。

脚本会打印产物目录，均位于命令中新建的临时目录下。

- `meeting-result-reopen-smoke-*` 保存截图、服务日志、导入记录和下载的 WebVTT。
- `meeting-filtered-subtitles-smoke-*` 保存截图、实际下载和服务日志。
- `meeting-subtitle-retry-smoke-*` 保存失败及恢复截图、服务和代理日志、下载的 SRT。

转录校对的真实浏览器冒烟会启动本地工作台并载入临时示例会议，验证取消、保存失败提示、校对保存、刷新恢复、关键词搜索和 Markdown 下载，同时检查片段顺序、时间戳及发言人信息未变。脚本不运行语音识别，也不访问外部服务；运行前需安装仓库依赖并准备可用的 Playwright Chromium。截图和导出的 Markdown 会保留在 `$TMPDIR/transcript-corrections-smoke-artifacts/`：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
export UV_CACHE_DIR="$TMPDIR/uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked
uv run --locked python scripts/smoke_transcript_corrections.py
```

跨会议搜索浏览器冒烟默认会启动真实本地工作台，使用本地音频和配套的预置转写文本夹具，检查跨会议关键词命中、会议和发言人信息、点击结果后定位转写片段、无音频提示、无时间戳提示和无匹配结果。夹具转写是预先提供的文本，不运行或验证 ASR；测试使用临时数据。干净环境可按下面的步骤安装锁定的浏览器测试依赖、安装 Chromium 并运行冒烟：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
export UV_CACHE_DIR="$TMPDIR/uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked playwright install chromium
uv run --locked python scripts/smoke_cross_meeting_transcript_search.py
```

如已安装 Playwright Chromium，可跳过安装浏览器的命令。传入 `--asr` 会运行原有的真实录音综合冒烟，调用 `tiny.en` 模型并验证搜索、议题章节、手工章节、批量修订与撤销、发言人标注和筛选、回听、导出及重启恢复：

```bash
uv run --locked python scripts/smoke_transcript_search.py --asr
```

跨会议转录搜索的端到端冒烟使用本地配对音频和预置转写文本，启动真实网页及 Chromium，验证两场会议的原文上下文、会议、发言人、时间点、关键词高亮、点击后的片段定位，以及编辑保存后的搜索更新。夹具文字是已提供的转写内容，不运行或验证 ASR：

```bash
uv run --locked python scripts/smoke_cross_meeting_transcript_search.py
```

GitHub Actions 工作流 `.github/workflows/ci.yml` 在推送到 `main` 或向 `main` 提交拉取请求时运行。工作流只有一个 `test` 作业，在 `ubuntu-latest` 上安装锁定的 `browser-smoke` 依赖和 Chromium，依次运行 Ruff、完整 pytest 测试集，以及转写筛选导出、发言人筛选、会议筛选字幕、会议字幕导出、行动项、行动项编辑与导出、会议日历导出专项冒烟；再安装并检查本机 `ffmpeg`、`ffprobe`，最后运行音频摘录冒烟。pytest 强制启用浏览器冒烟，识别测试环境设为英语 `tiny.en`；作业超时为 20 分钟，uv 依赖缓存由 Actions 按 `uv.lock` 复用。会议筛选字幕和音频摘录冒烟的证据目录会作为 Actions 工件上传，保留 7 天，即使前面步骤失败也会尝试上传。

可用以下入口从脱敏字幕样例回放真实工作台的会议结果读取与导出流程。它会启动隔离数据目录中的本地服务和真实 Chromium：通过正式字幕导入入口建立会议，从跨会议搜索打开已保存结果，刷新后校验记录和筛选状态，并下载发言人筛选字幕；随后再验证已保存会议的时间范围 TXT 下载。冒烟不会运行 ASR，也不会碰触已有会议数据，临时记录和日志都写入 `$TMPDIR`：

```bash
uv sync --locked --extra browser-smoke
export TMPDIR="${TMPDIR:-$(mktemp -d)}"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv run --locked python scripts/smoke_meeting_ci_recovery.py
```

若冒烟失败，先查看输出的 `meeting-result-reopen-smoke-*` 目录中的 `server.log`、`browser-errors.json` 和失败截图，再确认 Chromium 路径和 `TMPDIR` 可写；若错误发生在 TXT 导出阶段，检查 HTTP 状态与服务日志。不要删除或跳过失败断言。定位 CI 红灯时，应在 GitHub Actions 中查看失败 SHA 对应运行的首个失败步骤和日志；本地检查通过不能替代远端验证，历史成功运行也不能证明新提交已通过。用完整提交 SHA 执行 `gh run list --workflow CI --commit "$HEAD_SHA" --json databaseId,headSha,status,conclusion`，确认对应运行完成且结论成功。

本次定位记录：原始提交 `e7b1bf22cae58f549142688e26ee3535e45fc491` 对应的 GitHub Actions 运行 `#281`（运行 ID `51211092066`）实际为 `completed / success`，因此没有可报告的远端失败运行编号。该提交的本地完整 pytest 复跑首先暴露 `test_segment_loop_previous_next_change_loop_boundary`：点击“下一段”后读取到 `currentTime=4.446553`，而测试期望 4.0 秒。工作台在 `seeked` 后按设计立即恢复播放，测试却在稍后读取不断前进的播放时钟；同时首段 seek 可能仍未结束。测试现改为从稳定的非零位置开始，并在每次目标 seek 的 `seeked` 事件中记录目标时间，再验证按钮状态和目标边界，没有放宽时间容差或跳过断言。

要从干净的临时环境冷启动并复制 CI 检查，可在项目根目录用 Bash 执行：

```bash
CI_TMPDIR="$(mktemp -d "${TMPDIR:-/tmp}/meeting-transcript-studio-ci.XXXXXX")"
export UV_PROJECT_ENVIRONMENT="$CI_TMPDIR/venv"
export UV_CACHE_DIR="$CI_TMPDIR/uv-cache"
export UV_HTTP_TIMEOUT=180
export UV_HTTP_RETRIES=10
export MTS_MODEL_CACHE="$CI_TMPDIR/models"
export MTS_LANGUAGE=en
export MTS_MODEL=tiny.en
export MTS_REQUIRE_BROWSER_SMOKE=1
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
export TMPDIR="$CI_TMPDIR"

uv sync --locked --extra browser-smoke
uv run --locked playwright install --with-deps chromium
uv run --locked ruff check . && uv run --locked pytest -q
uv run --locked python scripts/smoke_transcript_filtered_export.py
uv run --locked python scripts/smoke_meeting_speaker_export.py
uv run --locked python scripts/smoke_meeting_filtered_subtitles.py
uv run --locked python scripts/smoke_meeting_subtitle_export.py
uv run --locked python scripts/smoke_meeting_action_items.py
uv run --locked python scripts/smoke_meeting_action_items_export.py
uv run --locked python scripts/smoke_meeting_calendar_export.py
sudo apt-get update
sudo apt-get install --no-install-recommends -y ffmpeg
command -v ffmpeg
command -v ffprobe
test -x "$(command -v ffmpeg)"
test -x "$(command -v ffprobe)"
ffmpeg -version && ffprobe -version
ffmpeg -version | grep -Eq '^ffmpeg version [0-9]+(\.[0-9]+)*([-.][^ ]+)? '
ffprobe -version | grep -Eq '^ffprobe version [0-9]+(\.[0-9]+)*([-.][^ ]+)? '
uv run --locked python scripts/smoke_meeting_audio_excerpt.py
```

以上系统依赖安装命令适用于 Ubuntu；其他系统请先安装可在 `PATH` 中运行的 `ffmpeg` 和 `ffprobe`。若只需运行 Ruff 与单元测试（不包括完整 CI 的浏览器及媒体冒烟），可执行：

```bash
uv sync --locked --extra browser-smoke
uv run --locked ruff check . && uv run --locked pytest -q
```

若裸 `pytest -q` 因系统 Python 启动器失效而无法启动，请不要改动或跳过测试，改用锁定环境中的 `uv run --locked pytest -q`。本地运行不会上传 Actions 工件；音频冒烟的证据保留在脚本输出的临时目录中。

如需验证离线转写数据的浏览器持久化恢复，可使用 Python 3.11 或更新版本单独运行恢复冒烟。它复用已安装的 Chromium，使用脱敏预置转写，不下载或运行语音识别模型，也不会改动现有会议数据。证据包（差异、服务日志、截图、错误检查结果和 Markdown 导出）保存在 `$TMPDIR`：

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/meeting-transcript-studio-recovery-venv"
export UV_CACHE_DIR="$TMPDIR/meeting-transcript-studio-uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
uv sync --locked --extra browser-smoke
uv run --locked python scripts/smoke_ci_transcript_recovery.py
```

其中恢复冒烟会先在跨会议搜索框输入脱敏转写内容，再点击搜索结果打开已保存会议；随后通过真实浏览器检查行动项生成与编辑、状态更新、服务重启后的数据恢复、来源音频定位及 Markdown 导出，并断言没有浏览器错误或 HTTP 5xx。脚本输出的证据目录包含页面操作与核验记录、当前分支可用基线的完整差异、截图、服务日志和导出文件；运行前后还需保存下方 CI 检查命令的终端日志，并单独核对该完整提交 SHA 的 GitHub Actions 状态。若要检查会议详情、转写与发言统计入口的恢复，可使用前文的 `scripts/smoke_meeting_view_recovery.sh` 命令。

以上检查也可在已安装项目依赖的环境中分别运行：

```bash
uv run --locked ruff check .
uv run --locked pytest -q
```
