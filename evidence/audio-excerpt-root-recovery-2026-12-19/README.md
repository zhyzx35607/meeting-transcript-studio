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

已核对的失败运行上下文如下：

- Workflow `CI`，Run `#213`（run ID `50534371129`），PR `#106`。
- 失败提交：`ffd028cbb61d99e06e3e291b45eae08529c75129`。
- Job `test`（job ID `155927795086`）；失败时间 `2026-12-19T20:14:59Z`。
- 第 `9` 步 `Run ffmpeg -version && ffprobe -version` 失败，GitHub annotation 为 `Process completed with exit code 127.`。
- 前置步骤 1–8（检出、uv 环境、依赖/浏览器安装、静态检查与测试、两个已有 smoke）成功；音频摘录 smoke 第 10 步被跳过；第 11 步 artifact 上传成功。

这是完整的可观察错误上下文。GitHub 匿名访问该 run 的原始日志端点受认证和 rate limit 限制，未能取得该步骤的 stderr 或完整日志包；因此不编造诸如 `command not found` 的具体原文。exit code `127` 说明该复合命令中至少一个可执行文件未能由 shell 执行；原 workflow 未显式安装 FFmpeg，只依赖 `ubuntu-latest` 镜像预装工具，故工具可用性不受工作流控制。

`.github/workflows/ci.yml` 现先通过 `apt-get` 显式安装 `ffmpeg`，再保留裸命令 `ffmpeg -version && ffprobe -version`，并断言两个命令均在 `PATH` 中、目标为可执行文件且版本首行符合 FFmpeg/FFprobe 版本格式。安装依赖和 Chromium 后仍运行同一烟测。脚本在运行中保留 `run.log`、`server.log`、`failure.json`、`browser-errors.json` 等诊断；workflow 使用 `if: always()` 上传 `$RUNNER_TEMP/meeting-audio-excerpt-smoke-*`，保留 7 天。这样后续失败可下载完整运行证据，而不仅依赖 Actions 摘要中的退出码。
