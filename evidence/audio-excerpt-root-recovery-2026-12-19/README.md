# 连续 WAV 导出根因复核证据（2026-12-19）

## 结论

原 Issue #105 中缓存到的 GitHub 日志仅显示音频 smoke step 以 exit code 1 结束，没有原始 stderr 或可下载的日志包；因此未能确认当时的故障根因。本地正式 CLI + Chromium 冒烟完整通过，没有证据支持改动应用音频导出实现。本次以 CI 持续运行该浏览器烟测，并在成功或失败后保留其诊断工件，避免后续只剩退出码。

## 复验

环境：Ubuntu，CPython 3.12.16，uv 0.13.10；`ffmpeg` / `ffprobe` 6.1.1。

```bash
uv sync --locked
uv run --locked python scripts/smoke_meeting_audio_excerpt.py --evidence-dir "$TMPDIR/smoke"
```

本轮实际命令分别记录在 [`ci-sync.log`](ci-sync.log) 和 [`audio-excerpt-smoke.log`](audio-excerpt-smoke.log)，命令均退出码 `0`。烟测通过真实 CLI 启动应用，浏览器上传临时 WAV，选择 `2.000`–`6.800` 秒连续范围，试听并下载 WAV；`ffprobe` 与逐样本比较确认下载内容精确等于源音频选区，且转录、章节书签和源录音未变更。浏览器错误为零。无源字幕会议显示明确提示且禁用试听/下载。

机器报告见 [`run-report.json`](run-report.json)，区间检查见 [`audio-boundary-report.json`](audio-boundary-report.json)，服务和步骤日志见 [`audio-excerpt-server.log`](audio-excerpt-server.log) 与 [`audio-excerpt-run.log`](audio-excerpt-run.log)。截图、源 WAV 和实际下载文件也保存在本目录。

## CI 诊断改进

`.github/workflows/ci.yml` 在安装依赖和 Chromium 后运行同一烟测。脚本在运行中保留 `run.log`、`server.log`、`failure.json`、`browser-errors.json` 等诊断；workflow 使用 `if: always()` 上传 `$RUNNER_TEMP/meeting-audio-excerpt-smoke-*`，保留 7 天。这样后续失败可下载完整运行证据，而不仅依赖 Actions 摘要中的退出码。
