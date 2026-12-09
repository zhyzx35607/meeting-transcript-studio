# 听记：本地会议转写工作台

听记是一款在本机运行的会议录音转写与整理工具。导入音频或视频后，可查看带时间戳的转写片段，校对文字、拆分段落、标记说话人、搜索内容，并导出常见文本和字幕格式。

## 功能

- 浏览器工作台可导入 WAV、MP3、M4A、MP4 等常见音视频文件，并播放原始录音。
- 转写结果按时间戳分段显示。点击片段可跳转到对应音频位置，文字可直接校对和拆分，也可手动填写说话人。
- 支持全文检索和复制片段。
- 支持导出 Markdown、TXT、SRT、VTT 和 JSON。
- 转写由本机 CPU 上的 faster-whisper 模型完成，默认使用多语言 `tiny` 模型。首次运行会下载模型文件，之后从本机缓存加载。

## 安装与启动

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，然后在仓库目录运行：

```bash
uv run meeting-transcript-studio
```

命令会准备 Python 环境并启动本地网页工作台，默认监听 `127.0.0.1:8000`。在浏览器打开终端显示的本地地址，选择录音文件即可开始转写。首次启动需要网络连接以安装依赖和下载语音模型。

需要指定端口时可使用：

```bash
uv run meeting-transcript-studio --port 8080
```

## 使用命令行转写

不启动网页，也可以直接转写录音并生成全部支持的导出文件：

```bash
uv run meeting-transcript-studio \
  --input tests/fixtures/short.wav \
  --output ./会议记录
```

输出目录会包含 `transcript.md`、`transcript.txt`、`transcript.srt`、`transcript.vtt` 和 `transcript.json`。也可以把输入路径换成自己的音频或视频文件。

## 本地模型设置

默认模型是多语言 `tiny`，在常见 CPU 上以 int8 方式运行。首次使用时，模型会下载到系统临时目录下的 `meeting-transcript-studio/models`，后续运行会复用缓存。可以通过环境变量调整模型和模型缓存目录：

```bash
MTS_MODEL=base MTS_MODEL_CACHE=./models uv run meeting-transcript-studio
```

模型支持的尺寸取决于 faster-whisper 提供的 Whisper 模型。更大的模型通常需要更多下载空间、内存和转写时间。设置语言可避免自动检测，例如：

```bash
MTS_LANGUAGE=zh uv run meeting-transcript-studio
```

## 隐私与数据

转写推理在本机完成。网页工作台向本机启动的服务上传所选文件用于转写，服务将上传文件暂存于系统临时目录，并在处理后清理。首次安装依赖或下载模型时需要访问网络。导出文件由浏览器下载到用户选择的位置；命令行模式则将文件写入 `--output` 指定的目录。

## 开发与验证

```bash
uv run ruff check .
uv run pytest -q
```
