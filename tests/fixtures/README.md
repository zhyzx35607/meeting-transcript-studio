# 音频样例

`short.wav` 是从 OpenAI Whisper 仓库 `tests/jfk.flac` 转换而来的 11 秒单声道 WAV 样例。录音内容为约翰·肯尼迪 1961 年就职演说中的一句话。演说文本属于美国政府作品，可在美国自由使用。上游样例地址为 <https://github.com/openai/whisper/blob/main/tests/jfk.flac>，上游仓库使用 MIT 许可证。

该真实音频样例也用于网页音频摘录冒烟测试。测试只固定转写片段时间，上传、时长探测、音频裁切和 M4A 编码均通过真实 WAV 与本机 FFmpeg 执行。

`search-and-correction.wav` 是用于浏览器端转写及术语纠错冒烟测试的原创英文演示录音，内容为 “The project is called Orion, Orion will launch in April.”。`search-and-correction-transcript.json` 保存了该音频对应的演示转写片段，供纠词浏览器脚本在不调用语音识别的情况下检查文本修订与字幕导出。该素材是演示录音，不属于业务会议录音。

`smoke_transcript_search.py` 会上传该音频，以 faster-whisper `tiny.en` 执行真实转写，再验证搜索回听、批量修订、恢复原文和导出流程。首次运行时会下载并缓存模型。复现步骤见 `scripts/smoke_transcript_search.py`，需要安装 `browser-smoke` 开发依赖、Playwright Chromium 浏览器和 FFmpeg：

```sh
uv sync --extra browser-smoke
uv run playwright install chromium
uv run python scripts/smoke_transcript_search.py
```

2026-12-12 验证记录：`scripts/smoke_terminology_correction.py` 使用这组演示素材完成了命中播放、单项勾选、服务重启后文本核对及 SRT/VTT 导出；纠词与字幕测试为 7 项通过，Ruff 检查通过。转写样例的个人信息扫描和暂存改动的 Gitleaks 扫描均未发现问题。工作区没有可用的真实业务会议录音及其已有转写，因此此记录不构成真实会议素材验收。
