# P0 本地验证证据（2026-12-15）

## 检查结果

- 按 `.github/workflows/ci.yml` 运行 `uv sync --locked`，随后运行 `uv run --locked ruff check . && uv run --locked pytest -q`：Ruff 通过，pytest 为 `106 passed`。
- 按项目 README 的浏览器冒烟流程运行 `scripts/smoke_terminology_correction.py` 和 `scripts/smoke_correction_delivery.py --launch`：均使用隔离临时数据目录与真实 Chromium，均通过；没有调用语音识别模型。
- 交付流程覆盖批量修订、保留未选命中、服务重启后刷新/重开、跨会议搜索和片段定位、片段文本与时间码/顺序核对，以及经页面真实导出入口下载 SRT/WebVTT 并逐字比较。
- 第二场会议使用独立 JFK 示例转写；脚本将其三个原文片段、发言人、顺序、时间码及 SRT/WebVTT 下载与预期逐字比较，确认没有被 Orion 修订污染。

## 下载核对

这四个字幕文件由本地工作台页面的下载入口实际生成，脚本对下载内容执行完整字符串比较；不是手工构造的下载结果。

- `orion-corrected.srt`、`orion-corrected.vtt`：Orion 示例的修订后正文为 `The project is called Orion, Aurora will launch in April.`，时间为 `00:00:00.000`–`00:00:04.160`。
- `jfk-speaker-labeled.srt`、`jfk-speaker-labeled.vtt`：保留 JFK 示例的三段原文及 `John F. Kennedy` 发言人标注，时间依序为 `00:00`–`00:02`、`00:03`–`00:05`、`00:09`–`00:11`。

本次可用素材为原创 Orion 演示录音及 JFK 公开演讲示例，不是实际客户会议录音或转写。因此，本次核验只证明工作台流程和导出未破坏另一份独立示例，不宣称已验收真实业务会议素材。

## 截图

- `orion-correction-reopened.png`：应用修订并重启服务后，工作台重新打开 Orion 会议的画面。
- `jfk-subtitles-verified.png`：跨会议搜索定位 JFK 示例并显示其字幕内容的画面。

## 日志

- `ci.log`：本地完整 CI 检查输出。
- `browser-smoke.log`：两项真实浏览器回放的命令与通过输出；已移除本机临时目录和绝对路径。
- `remote-ci-annotation.txt`：失败 GitHub Actions 运行可公开查看的注解摘要，不是完整远程日志。

完整 GitHub Actions 远程失败日志未能取回：`gh auth status` 显示未登录，`gh run view 49551058121 --log` 因未认证拒绝；匿名 GitHub API 请求也因出口 IP 的 API 限额返回 HTTP 403，Actions 页面要求登录后查看日志。`remote-ci-annotation.txt` 只记录可见注解。上述 `ci.log` 是本地按工作流命令重新运行的结果，不冒充远程运行日志。
