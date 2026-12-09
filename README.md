# 听记：本地会议转写工作台

听记是一款在本机运行的会议音视频转写与记录工具。导入录音后，它会生成带时间戳的文字稿；你可以在浏览器中校对内容、调整片段、标记说话人、搜索原话并定位回听，最后导出为常用文档和字幕格式。

## 功能

- 支持导入 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM、AAC 等常见音视频文件。
- 使用本地 faster-whisper 模型识别语音，按片段显示起止时间；点击文字或时间即可跳回录音位置。
- 编辑文字和时间戳、拆分片段；创建或修改参会人姓名，为单段或连续片段标注发言人，未标注片段会明确显示。
- 按发言人筛选整场会议，并查看片段数和发言时长汇总；时长按片段起止时间区间计算。
- 搜索整篇记录并在匹配结果间跳转；可复制单个片段或全文。
- 批量修正反复识别错误的姓名、产品名或缩写。先预览匹配，再选择应用；支持撤销最近一次修正。
- 导出 Markdown、TXT、SRT、VTT 或 JSON；Markdown 和纯文本记录包含发言人、起止时间及校对后的正文。

## 安装与启动

需要 Python 3.10 或更新版本，以及 [uv](https://docs.astral.sh/uv/getting-started/installation/)。在项目目录执行下面这条命令即可启动：

```bash
uv run meeting-transcript-studio
```

`uv run` 会自动准备项目依赖。首次运行还会下载默认的多语言 `tiny` 语音模型，因此需要网络连接；下载完成后，后续转写可在本机离线进行。终端会显示本地地址，通常是 <http://127.0.0.1:8000>。服务默认只监听本机。

更换端口：

```bash
uv run meeting-transcript-studio --port 8080
```

打开页面后，点击“选择文件”或将音视频拖入页面即可开始转写。转写时间取决于录音时长、模型大小和电脑性能。

## 校对与导出

转写完成后，可以点击“校对”修改片段文字，调整开始和结束时间，或拆分片段。创建参会人姓名后，可在单段的发言人选项中标注，也可先勾选连续片段再批量指定姓名；需要更正姓名时可统一修改，所有对应片段会随之更新。没有标注姓名的片段会显示为“未标注”。修改会自动保存，重启工作台后仍会保留。

使用发言人筛选查看某位参会人的全部片段和时长汇总。发言时长是筛选结果中各片段结束时间减去开始时间的总和，不按正文字符数估算。点击片段文字或时间可从录音对应位置回听，筛选不会影响时间定位。

在搜索框中输入词语或短句，可查看命中位置并跳转回听。若要统一修正某个术语，在“批量修正术语”中输入原词和替换内容，检查预览后勾选需要修改的结果。每段也有独立复制按钮，页面工具栏可复制全文。

使用导出格式菜单选择 Markdown、TXT、SRT、VTT 或 JSON，再点击“导出”即可下载当前修订后的记录。Markdown 和 TXT 会为每段列出发言人、起止时间和校对后的正文；未标注片段也会注明状态。

## 命令行转写

不启动网页时，也可以直接转写文件。以下命令使用仓库内的真实短音频样例：

```bash
uv run meeting-transcript-studio \
  --input tests/fixtures/short.wav \
  --output ./会议记录
```

输出目录会生成 `transcript.md`、`transcript.txt`、`transcript.srt`、`transcript.vtt` 和 `transcript.json`。替换 `--input` 后的路径即可处理自己的音视频文件。

## 模型设置

默认模型为多语言 `tiny`，通过 CPU 和 int8 模式运行。可用环境变量选择其他 faster-whisper 模型、指定模型缓存目录或设置识别语言：

```bash
MTS_MODEL=base MTS_MODEL_CACHE=./models MTS_LANGUAGE=zh \
  uv run meeting-transcript-studio
```

`MTS_MODEL` 可设为 faster-whisper 支持的模型名称，例如 `tiny`、`base`、`small` 或 `medium`。模型越大通常需要更多内存、磁盘空间和转写时间。默认模型缓存在系统临时目录下的 `meeting-transcript-studio/models`。

## 文件与隐私

语音识别在本机完成。网页上传的录音会暂存在系统临时目录中，处理后清理；会议文字稿和校对内容保存在启动目录下的 `.meeting-transcript-studio/transcript.json`，重启工作台后仍可恢复。可通过 `MTS_DATA_DIR` 更改记录目录：

```bash
MTS_DATA_DIR=./会议数据 uv run meeting-transcript-studio
```

首次安装依赖和下载模型时需要网络；工作台不会将录音或转写内容发送到远程转写服务。

## 开发与验证

```bash
uv run ruff check .
uv run pytest -q
```
