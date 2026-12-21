# 真实音频端到端实跑证据（Round 2）

## 结论

本轮已用公开短音频通过正式 HTTP 上传入口实跑，确认真实 `ffmpeg` 规范化、浏览器文件选择、`POST /api/transcribe` 和任务状态轮询均已执行，并且首次失败后点击“重试此文件”确实生成了新的任务。

**本轮没有真实 faster-whisper 推理成功、搜索命中或跳转回听成功证据。** 两次任务都在模型准备阶段失败，因此不能将本轮表述为真实转写成功。

## 音频与 FFmpeg

- 音频文件：仓库公开 fixture `tests/fixtures/short.wav`。
- 来源：OpenAI Whisper 仓库 `tests/jfk.flac` 转换的公开 JFK 演说片段；上游仓库为 MIT 许可证，来源说明见 `tests/fixtures/README.md`。
- 本次在上传前再次用真实 FFmpeg 规范化：`-ar 16000 -ac 1 -c:a pcm_s16le`。
- FFprobe 结果：时长 `11.0` 秒、`16000 Hz`、单声道、`pcm_s16le`。
- 版本与命令输出：`ffmpeg-version.log`、`ffprobe-version.log`、`ffmpeg-normalize.log`、`ffprobe.json`、`recording-preparation.json`。

## 正式 HTTP 与任务状态

真实 Playwright Chromium 页面经正式上传入口调用 `POST /api/transcribe`，并持续读取 `/api/transcription/status`：

1. 首次上传任务 `7fd76ebf5a3840fe979c36c7818dc6ca`：先用空模型缓存并启用离线模式，约 `4.094` 秒后在 `preparing_model` 阶段失败；页面显示模型准备失败、恢复提示和“重试此文件”。
2. 点击页面上的“重试此文件”后，任务变为新的 `7d3ccd31eb0d4c048f5a804345d83919`；本次移除离线标志并使用另一空模型缓存，约 `142.904` 秒后仍在 `preparing_model` 阶段失败。

两个应用进程退出码均为 `0`。HTTP、状态时间线、耗时和截图见 `browser.log`、`status-details.json`、`stage-timeline.json`、`timings.json`、`model-preparation-failure.png`、`failure-state.png` 及 `app-phase-1.raw`/`app-phase-2.raw`。

## 失败原因

`tiny.en` 没有进入 faster-whisper 推理，未生成 `result.json`，也没有生成可供搜索的转写片段。在线重试的完整错误为：

```text
Got: ConnectError: [Errno 101] Network is unreachable
An error happened while trying to locate the files on the Hub, and we cannot find the appropriate snapshot folder for the specified revision on the local disk.
```

首次离线阶段的错误是本地缓存找不到合适的 snapshot，且 outgoing traffic 已禁用。脱敏后的完整状态和错误见 `failure.txt`、`status-details.json`、`online-failure.json`、`browser-errors.txt`。

## 运行环境与恢复步骤

- Python 依赖：`uv sync --locked --extra browser-smoke` 成功，耗时 `25.818` 秒，见 `bootstrap.json` 和 `uv-sync.log`。
- 浏览器：现有 Playwright Chromium；浏览器网络/控制台记录见 `browser.log` 和 `browser-errors.txt`。
- 模型：`tiny.en`，语言 `en`；每个阶段使用独立且为空的模型缓存目录，避免把预置缓存误当成下载成功。
- 运行环境、浏览器设置和秘密记录状态见 `environment.json`；日志和截图均已脱敏，未保留临时 WAV、模型缓存或虚拟环境。

恢复后应执行以下任一方案再重跑同一脚本：

1. 恢复可访问 Hugging Face Hub 的网络，确保应用进程可下载 `tiny.en`，然后重新运行真实冒烟脚本。
2. 在 `MTS_MODEL_CACHE` 预置与 `tiny.en` 修订版匹配且可读的完整本地模型 snapshot，确认缓存路径有写入/读取权限后重新运行。

恢复后只有在状态进入完成、产生新的 `result.json`，并在真实浏览器中搜索 `Americans`、命中转写片段且成功跳转回听时，才能记录为真实推理、搜索与回听成功。本轮搜索词为 `Americans`，但因没有转写结果，**没有搜索命中或跳转回听成功证据**。
