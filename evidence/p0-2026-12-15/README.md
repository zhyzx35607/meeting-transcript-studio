# P0 本地验证证据（2026-12-15）

## 结论

P0 本地 CI、真实 Chromium 回放、下载内容核对和秘密扫描均通过。WorkBuddy 本机不可用，因此 WorkBuddy 回放未执行，不能将 Playwright Chromium 结果冒称为 WorkBuddy 结果。

## P0 检查清单

| 检查项 | 结果 | 实际覆盖与证据 |
| --- | --- | --- |
| 术语批量修订、保留未选命中 | PASS | `scripts/smoke_correction_delivery.py` 预览两处 `Orion`，取消第一处、只应用第二处；`orion-correction-reopened.png` |
| 刷新/重开后修订保留 | PASS | 保存后停止并重启服务，再 `page.reload()`；核对正文、时间码、`can_undo` 和撤销按钮；`orion-correction-reopened.png` |
| 搜索结果跨会议过滤 | PASS | 搜索 `ask not what your country` 只返回 JFK 示例；再搜索 `Aurora` 只返回 Orion 修订片段 |
| 搜索点击跳转时间点 | PASS | JFK 命中片段起点为 `3.0s`，点击后播放器断言 `3.0s <= currentTime < 5.0s`；`jfk-subtitles-verified.png` |
| 修订会议导出正文与时间顺序 | PASS | 页面真实下载 SRT/WebVTT，与 `orion-corrected.srt`、`orion-corrected.vtt` 完整字符串比较，并核对 cue 数量与时间码 |
| 另一会议不受影响 | PASS | 独立 JFK 会议仍保留三段原文、`John F. Kennedy` 发言人和 `0–2s`、`3–5s`、`9–11s` 顺序；导出与 `jfk-speaker-labeled.srt`、`jfk-speaker-labeled.vtt` 完整比较 |
| 工作流 CI 命令 | PASS | `ci.log`：`uv sync --locked`；`uv run --locked ruff check . && uv run --locked pytest -q`，`106 passed` |
| 真实 Chromium 回放 | PASS | `browser-smoke.log`：术语纠错与交付回放均通过 |
| 脱敏与秘密扫描 | PASS | `git diff --cached --check` 通过；`gitleaks detect --source . --no-git --redact --no-banner` 与 `gitleaks protect --staged --redact --no-banner` 均报告 `no leaks found`；日志无本机绝对临时路径；详见 `secret-scan.log` |
| WorkBuddy 本地回放 | 未执行（环境阻塞） | `workbuddy-availability.log` 记录 `command -v workbuddy`、`command -v WorkBuddy` 均未找到，`WorkBuddy --version` 为 `command not found` |

## 下载核对

以下四个字幕文件均由本地工作台页面的下载入口实际生成，脚本执行完整字符串比较，并核对 cue 数量和时间顺序；不是手工构造的下载结果。

- `orion-corrected.srt`、`orion-corrected.vtt`：修订后正文为 `The project is called Orion, Aurora will launch in April.`，单段时间为 `00:00:00.000`–`00:00:04.160`。
- `jfk-speaker-labeled.srt`、`jfk-speaker-labeled.vtt`：三段原文及 `John F. Kennedy` 发言人标注，时间依序为 `00:00`–`00:02`、`00:03`–`00:05`、`00:09`–`00:11`。

本次素材为原创 Orion 演示录音及 JFK 公开演讲示例，不是实际客户会议录音或转写。因此，本次核验只证明工作台流程、修订持久化、搜索跳转和导出未破坏另一份独立示例，不宣称已验收真实业务会议素材。

## 证据索引

- `ci.log`：按 `.github/workflows/ci.yml` 精确命令执行的脱敏 CI 日志，Ruff 通过、pytest `106 passed`。
- `browser-smoke.log`：真实 Chromium 两项回放命令及通过输出，覆盖刷新/重开、搜索跳转、跨会议隔离和 SRT/WebVTT 下载。
- `secret-scan.log`：提交前对工作树和暂存区执行的脱敏/秘密扫描结果。
- `workbuddy-availability.log`：WorkBuddy 可用性实测及未执行原因；未将 Playwright 结果冒称 WorkBuddy。
- `orion-correction-reopened.png`：修订并重启服务后重新打开 Orion 会议的截图。
- `jfk-subtitles-verified.png`：搜索 JFK 片段、跳转并核对字幕内容的截图。
- `orion-corrected.srt`、`orion-corrected.vtt`：Orion 修订后真实下载文件。
- `jfk-speaker-labeled.srt`、`jfk-speaker-labeled.vtt`：JFK 未受影响会议的真实下载文件。
- `remote-ci-annotation.txt`：可公开查看的远程 Actions 注解摘要；不冒充完整远程日志。由于未登录 GitHub CLI 且匿名 API 受限，远程完整日志未取回；本目录的 `ci.log` 是本地按工作流命令执行结果。
