# 行动项合成样例

`transcript.json` 使用正式会议转写格式。中文原文为专为演示编写的原创合成内容，人物称呼和会议信息均为虚构，按 CC0 1.0 贡献。样例工作台直接载入这份预置文字，演示过程无需运行语音识别。

第 1 段在 00:04–00:07，明确指定“参会者甲”和截止日期“2026-12-20”。第 2 段在 00:08–00:10，未明确指定负责人，仅有“周五”的相对日期，生成候选时负责人和截止日期均留空。用户确认后可编辑这些字段。

从仓库根目录运行以下命令，在 `TMPDIR` 下的临时会议库启动正式工作台。项目依赖与安装步骤见仓库 README。

```bash
uv run --locked python examples/action_items/demo.py
```

打开 `http://127.0.0.1:8765`，在“跨会议搜索”中输入“预算方案”，点击结果打开“行动项合成样例会议”。在行动项区域点击“生成候选”，勾选候选并确认加入。随后可编辑事项、负责人和截止日期，勾选完成，点击来源时间戳定位原文与音频时间点，复制或下载 Markdown。可使用 `--port` 指定端口，按 Ctrl+C 退出后临时会议库自动清理。

播放器复用仓库内的 11 秒英语录音夹具 `tests/fixtures/short.wav`，内容为约翰·肯尼迪 1961 年就职演说。中文合成文字与该音频独立编写，时间戳供界面定位与跳转验证使用。录音来源与许可详见夹具说明。[夹具说明](../../tests/fixtures/README.md)

真实 Chromium 冒烟复用同一份 `transcript.json`，验证行动项字段、编辑与刷新持久化、未指定字段、来源时间戳、Markdown 下载与复制。运行前按仓库 README 安装 `browser-smoke` 依赖，并将 `PLAYWRIGHT_BROWSERS_PATH` 指向已安装的 Chromium。

```bash
uv run --locked python scripts/smoke_meeting_action_items.py
```
