# 当前 CI 与音频下载闭环证据（2026-12-20）

## 原失败记录与取证阻塞

- 原运行：GitHub Actions `CI` #213，run ID `50534371129`；完整 `head_sha`：`ffd028cbb61d99e06e3e291b45eae08529c75129`。
- Job：`test`，job ID `155927795086`。第 9 步 `Run ffmpeg -version && ffprobe -version` 失败；GitHub 可见 annotation 原文为 `Process completed with exit code 127.`。
- **原步骤的 stderr、底层异常原文和完整日志未能取得。** 复核 GitHub Actions 日志下载端点返回 HTTP 403，响应为 `Must have admin rights to Repository.`；`gh auth status` 显示未登录，匿名 Actions 页面只显示上述 annotation。因此不能确认是 `ffmpeg` 还是 `ffprobe` 缺失，也不把本地模拟的 `command not found` 当作原始异常。该项是明确的证据阻塞。

## FFmpeg 修复范围与复验结论

修复提交 `65db6b70e70ca938a3d3e505e9013b33e7d886d0` 对 `.github/workflows/ci.yml` 做了以下改动：

1. 在 `ubuntu-latest` 上通过 `apt-get install --no-install-recommends -y ffmpeg` 显式安装 FFmpeg，不再依赖 runner 镜像恰好预装。
2. 在调用 smoke 前检查 `ffmpeg`、`ffprobe` 都能从 `PATH` 找到、均可执行，并验证版本首行格式。
3. 保持实际音频摘录 smoke 在检查之后运行，并用 `if: always()` 上传诊断工件。

**本轮解决/未复现：** 在代码基线 `e8fb7ee83ded8f89f542e2bd154e1e40878309d5`，严格照当前 `.github/workflows/ci.yml` 的全部 9 条 shell 命令本地执行，9 个 `.status` 均为 `0`；显式安装与 ffmpeg/ffprobe 检查均通过，音频摘录 smoke 通过。旧的 exit `127` 在本地没有复现。

**仍未解决的证据缺口：** 因原始 stderr 不可得，无法证明原 #213 的具体缺失可执行文件或 exception；只能确认新环境设置消除了对 runner 预装依赖的隐式假设。官方 Actions 成功是另外的验证，不会反向补出旧失败的原始异常。

## 本地 CI 命令记录

`ci/` 中每个步骤分别保留 `.command`、`.status` 和 `.combined.log`，执行内容与当时的 `.github/workflows/ci.yml` 一致：

| 步骤 | 工作流命令 | 状态 |
| --- | --- | --- |
| 1 | `uv sync --locked --extra browser-smoke` | 0 |
| 2 | `uv run --locked playwright install --with-deps chromium` | 0 |
| 3 | `uv run --locked ruff check . && uv run --locked pytest -q` | 0 |
| 4 | `uv run --locked python scripts/smoke_transcript_filtered_export.py` | 0 |
| 5 | `uv run --locked python scripts/smoke_meeting_speaker_filter_export.py` | 0 |
| 6 | `uv run --locked python scripts/smoke_meeting_action_items.py` | 0 |
| 7 | `sudo apt-get update`，然后 `sudo apt-get install --no-install-recommends -y ffmpeg` | 0 |
| 8 | PATH、可执行位、版本命令及版本格式断言 | 0 |
| 9 | `uv run --locked python scripts/smoke_meeting_audio_excerpt.py` | 0 |

## 脱敏与秘密扫描

- 对本证据目录执行 `gitleaks detect --no-git --source evidence/ci-audio-recovery-round2-2026-12-20 --report-format json --report-path /tmp/round2-gitleaks.json --redact`。扫描器报 2 条 `generic-api-key`：均在 `smoke/run-report.json`（第 43、70 行），命中的是合成冒烟报告中用于前后数据完整性比对的 SHA-256 摘要，不是认证凭证；原始扫描退出码为 `1`，因此如实保留为人工确认的误报，不把它写成扫描器零发现。
- 对证据文本做邮箱和北美电话号码模式检查，均无命中。未发现凭证、真实个人联系方式或需要脱敏的个人信息；报告中的音频、会议和发言人均为本地合成冒烟数据。

官方已有成功基线：CI run #219，run ID `50566778961`，触发方式 `pull_request`，PR #110，关联完整 head SHA `e8fb7ee83ded8f89f542e2bd154e1e40878309d5`；run 状态 `Success`，唯一 workflow job `test` 于 2026-12-20 成功。Actions 同时显示两个非阻断 warning：Node.js 20 弃用提示，以及 `Post Run actions/checkout@v4` 中 `/usr/bin/git` exit 128；它们未使 `test` job 或 run 失败。该官方记录是证据，不应与本地 9 条命令混称为同一运行。

提交 `a3b12971369c93820617ba68fb67cfcdbb8d6f7a` 的官方成功记录：CI run #220，run ID `50570864025`，事件 `pull_request`，PR #110。GitHub Actions API 记录 run 与唯一必需 job `test` 均为 `completed` / `success`；job 的全部 13 个编号步骤（包括依赖安装、Ruff/pytest、三个既有冒烟、FFmpeg 安装与校验、音频摘录冒烟、工件上传）均为 `completed` / `success`。该 run 与本地九条命令日志分别记录远端和本地验证，不混为一谈。

后续补证提交 `3ae44b20bceaf684ccf2e7e86ad6ca1b772b9f84` 的官方记录：CI run #221，run ID `50571943236`，事件 `pull_request`，完整 `head_sha` 与该提交一致；唯一必需 job `test` 已成功（2m15s），官方运行摘要显示该 run 为 `Success`。该成功记录发生在本补充说明提交之前，不将其冒充为后续提交的检查结果。

## 正式应用音频上传与下载冒烟

复验命令（退出码 `0`）：

```bash
uv run --locked python scripts/smoke_meeting_audio_excerpt.py
```

`smoke/formal-app-startup.execve.log` 是 `strace` 从真实进程 exec 记录提取的启动行；命令为：

```text
/tmp/ci-audio-recovery-round2-2026-12-20/venv/bin/meeting-transcript-studio --host 127.0.0.1 --port 49669
```

该烟测通过正式 FastAPI CLI 启动应用及真实 HTTP 路由。`smoke/server.log` 记录到：

```text
127.0.0.1 - - [20/Dec/2026 02:14:55] "POST /api/transcribe HTTP/1.1" 200 -
127.0.0.1 - - [20/Dec/2026 02:15:11] "POST /api/audio-quote/range-wav HTTP/1.1" 200 -
```

本地合成 WAV 上传成功，正式导入得到 3 段转录；随后选择连续区间 `2.000–6.800 s`，预览并下载 `smoke/downloads/continuous-range.wav`。下载文件 `ffprobe` 信息（完整 JSON 见 `smoke/ffprobe.json`）：

- 编码：`pcm_s16le`（PCM signed 16-bit little-endian）；WAV，16 kHz，单声道，16-bit。
- 实际时长：`4.800000 s`；预期 `6.800 - 2.000 = 4.800 s`；样本数 `76800`，与预期一致。
- `audio-boundary-report.json` 验证样本与源录音对应区间逐样本完全一致，首尾边界检查通过；`browser-errors.json` 为空。
- 转录正文、章节书签、源录音引用与源 WAV SHA-256 均保持不变。

可复核产物：上传的 `smoke/uploaded-tone-recording.wav`、下载的 `smoke/downloads/continuous-range.wav`、`smoke/run-report.json`、`smoke/audio-boundary-report.json`、`smoke/run.log`、`smoke/server.log` 及三张 `smoke/range-wav-*.png` 截图。该闭环为验证证据；本轮没有重复开发摘录功能，也没有修改排队中的时间戳回听功能。
