# 会议行动项 Round 2 复核证据

## 完整差异

`1916fd3.diff` 是以下命令从父提交生成的完整二进制安全差异，未截断、未改写：

```bash
git diff --binary --full-index --no-ext-diff --no-color \
  a26a69c257be432e2963d9af457bbe61980e6dd6 \
  1916fd3ee76931ec211c8740ccd4414504830b77
```

- 父提交：`a26a69c257be432e2963d9af457bbe61980e6dd6`
- 目标提交：`1916fd3ee76931ec211c8740ccd4414504830b77`
- 文件数：10
- 差异大小：672 行、40,591 字节
- SHA-256：`25b5d42952819ba4d3259b93bc1484271cd9c662bcf580eb55259e7724f42806`
- 文件：`.github/workflows/ci.yml`、`README.md`、`meeting_transcript_studio/action_items/items.py`、`meeting_transcript_studio/static/app.js`、`meeting_transcript_studio/static/index.html`、`scripts/smoke_meeting_action_items.py`、`scripts/smoke_transcript_action_items.py`、`tests/test_action_items_core.py`、`tests/test_transcript_action_items_browser.py`、`tests/test_transcript_markdown_export_web.py`

## 工作流与测试

`.github/workflows/ci.yml` 在现有同步、浏览器安装、Ruff/pytest 和筛选导出检查之后新增：

```bash
uv run --locked python scripts/smoke_meeting_action_items.py
```

本轮按工作流原样执行了全部命令，输出见 [`ci-sync.log`](ci-sync.log)、[`ci-playwright-install.log`](ci-playwright-install.log)、[`ci-ruff-pytest.log`](ci-ruff-pytest.log)、[`ci-filtered-export.log`](ci-filtered-export.log) 和 [`action-items-smoke.log`](action-items-smoke.log)。Ruff 通过，pytest 为 `197 passed`，两个真实应用冒烟均以退出码 `0` 成功。

既有测试断言数量（目标提交相对父提交）如下：

| 文件 | 父提交 | 目标提交 | 复核重点 |
| --- | ---: | ---: | --- |
| `tests/test_action_items_core.py` | 25 | 33 | 提取语义、负责人/截止日期缺失、Markdown “未指定” |
| `tests/test_transcript_action_items_browser.py` | 16 | 32 | UI 占位符、候选确认、字段编辑和持久化 |
| `tests/test_transcript_markdown_export_web.py` | 21 | 21 | 已有完整 Markdown 导出断言更新为“未指定” |

## 待办提取语义

- 仅在明确的行动/承诺语境中生成候选；普通叙述不会自动写入行动项，候选在用户确认前不会保存。
- 日期只有出现在“截至 / 截止 / 不晚于 / 最迟于 / before / by”等明确截止语境时才归一化；普通日期和“周五前”等相对日期不臆造截止日期。
- 中文负责人需要明确分工或动作结构；“请、需要、麻烦”等请求词不能当负责人。英文 `I`、`we`、`you`、`they`、`he`、`she`、`it` 也不能当负责人。
- 第一人称承诺使用当前片段的发言人；无法确定负责人或截止日期时，数据保留空字符串，UI 和 Markdown 统一显示“未指定”。

## 真实应用冒烟

`action-items-smoke.log` 记录真实 Chromium、真实本地工作台和临时数据目录的成功输出，覆盖：

1. 从会议搜索结果打开会议详情，读取本地 `transcript.json` 的两段脱敏转录；不运行 ASR。
2. 从选区创建行动项，编辑事项、负责人和截止日期，标记完成，刷新后检查持久化。
3. 根据本地转录生成两条候选；确认前 API/列表仍只有已有事项，确认后共三条事项。
4. 检查缺失负责人和截止日期的候选在候选卡、已保存卡和导出的 Markdown 中均显示“未指定”。
5. 精确定位两段原文并让播放器跳到 `00:04`、`00:08`；下载真实 `会议行动项.md`，核对状态、来源原文和起止时间戳。
6. 对照 UI、API 和磁盘 `action_items.json`，并确认浏览器错误与 HTTP 5xx 均为 `0`。

`会议行动项.md` 和 `action-items.png` 是该次成功冒烟留下的脱敏产物。数据为本地合成/脱敏转录，不代表客户会议，也不调用 ASR 或外部模型。第一次 Playwright 安装因外部 `apt` 锁等待失败，释放后同一命令重跑成功；远程工作进程超时不会重判本地已成功的 CI 结果。

秘密扫描结果见 [`secret-scan.log`](secret-scan.log)。
