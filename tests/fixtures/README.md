# 音频样例

`short.wav` 是从 OpenAI Whisper 仓库 `tests/jfk.flac` 转换而来的 11 秒单声道 WAV 样例。录音内容为约翰·肯尼迪 1961 年就职演说中的一句话。演说文本属于美国政府作品，可在美国自由使用。上游样例地址为 <https://github.com/openai/whisper/blob/main/tests/jfk.flac>，上游仓库使用 MIT 许可证。

该真实音频样例也用于网页音频摘录冒烟测试。测试只固定转写片段时间，上传、时长探测、音频裁切和 M4A 编码均通过真实 WAV 与本机 FFmpeg 执行。

`search-and-correction.wav` 是用于浏览器端真实转写冒烟测试的原创英文录音。脚本会上传该音频，以 faster-whisper `tiny.en` 执行真实转写，再验证搜索回听、批量修订、恢复原文和导出流程。首次运行时会下载并缓存模型。复现步骤见 `scripts/smoke_transcript_search.py`，需要安装 `browser-smoke` 开发依赖、Playwright Chromium 浏览器和 FFmpeg：

```sh
uv sync --extra browser-smoke
uv run playwright install chromium
uv run python scripts/smoke_transcript_search.py
```
