# 听记：本地会议转写工作台

听记可以在本机将会议录音或视频转成带时间戳的文字稿。用户可在浏览器中校对片段、搜索会议原话并定位回听，也可预览并选择性地批量修正反复识别错误的人名、产品名或缩写。

## 功能

- 导入 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM 或 AAC 音视频文件，并在工作台播放录音。
- 按时间戳查看转写片段，点击片段可定位播放进度。文字、片段起止时间和说话人均可编辑。
- 在当前会议中进行全文搜索，查看匹配计数和上下文，并在匹配结果间跳转。点击结果会定位到原录音的对应时间。
- 按字面查找和替换术语，先预览匹配位置及替换后的内容，再逐条选择要应用的修改。替换仅修改文字，不改动时间戳或说话人信息，并支持一次撤销。
- 保存修改后的会议记录。保存后搜索和导出会使用修订内容，重启工作台后可恢复记录。
- 导出 Markdown、TXT、SRT、VTT 和 JSON 格式的文字稿。
- 使用本机 CPU 上的 faster-whisper 进行语音识别，默认采用多语言 `tiny` 模型。

## 安装与启动

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，再在仓库目录运行：

```bash
uv run meeting-transcript-studio
```

首次启动时，uv 会准备 Python 环境和依赖，faster-whisper 会下载语音模型。服务默认只监听本机地址 `127.0.0.1:8000`。在浏览器打开终端显示的地址，选择会议录音即可开始转写。

可指定其他端口：

```bash
uv run meeting-transcript-studio --port 8080
```

## 搜索、回听与修订

转写完成后，在搜索框输入会议中出现的词语或短句。结果会显示匹配所在的片段及上下文，选择结果即可从对应音频位置回听。

需要批量纠正常见识别错误时，在查找替换区输入原词和新名称，先检查预览，再选择需要修改的匹配项并应用。可撤销最近一次批量修改。保存后，工作台中的文字稿、搜索内容和后续导出都会使用修订后的文字。

## 使用命令行转写

不启动浏览器工作台时，可直接转写文件并生成全部导出格式：

```bash
uv run meeting-transcript-studio \
  --input tests/fixtures/short.wav \
  --output ./会议记录
```

输出目录会包含 `transcript.md`、`transcript.txt`、`transcript.srt`、`transcript.vtt` 和 `transcript.json`。命令行模式导出转写结果，不提供网页中的搜索和批量修订操作。

## 本地模型设置

默认使用多语言 `tiny` 模型，并以 int8 模式在 CPU 上运行。首次使用会下载模型，之后从系统临时目录中的 `meeting-transcript-studio/models` 缓存加载。可用环境变量调整模型尺寸和缓存目录：

```bash
MTS_MODEL=base MTS_MODEL_CACHE=./models uv run meeting-transcript-studio
```

更大的模型通常需要更多下载空间、内存和转写时间。也可指定语言以跳过自动检测：

```bash
MTS_LANGUAGE=zh uv run meeting-transcript-studio
```

## 隐私与数据

语音识别在本机完成。浏览器工作台将所选文件上传至本机服务用于转写，服务会将上传文件暂存于系统临时目录，并在处理后清理。当前会议记录默认保存在启动目录下的 `.meeting-transcript-studio/transcript.json`，重启应用后可继续使用。可通过 `MTS_DATA_DIR` 指定其他数据目录，例如 `MTS_DATA_DIR=./会议数据 uv run meeting-transcript-studio`。首次安装依赖或下载模型时需要网络连接。

## 开发与验证

```bash
uv run ruff check .
uv run pytest -q
python scripts/smoke_transcript_search.py
```
