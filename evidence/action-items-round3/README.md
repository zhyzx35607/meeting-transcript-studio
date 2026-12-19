# 会议待办导出 Round 3 差异复审

## 复审范围

本复审逐项比对基线 `a26a69c257be432e2963d9af457bbe61980e6dd6` 与目标 `7dcea0d4269bce66936ae200f96f14df29b82781`，重点检查 CI、既有测试、待办提取、页面和冒烟脚本。功能代码没有在本轮重写；以下列出实际旧新行为和断言，不以证据文件路径代替差异说明。

## CI 工作流

`.github/workflows/ci.yml` 原有顺序为锁定依赖安装、Chromium 安装、`ruff check . && pytest -q`、筛选导出冒烟。本次保留这些步骤和变量，末尾新增行动项真实浏览器冒烟：

```yaml
- run: uv run --locked python scripts/smoke_transcript_filtered_export.py
  env:
    UV_PROJECT_ENVIRONMENT: ${{ runner.temp }}/venv
- run: uv run --locked python scripts/smoke_meeting_action_items.py
  env:
    UV_PROJECT_ENVIRONMENT: ${{ runner.temp }}/venv
```

pytest 步骤原有 `MTS_MODEL_CACHE`、`MTS_LANGUAGE=en`、`MTS_MODEL=tiny.en`、`MTS_REQUIRE_BROWSER_SMOKE=1` 未删减。Round 3 本地按 workflow 的五个 `run` 命令及对应环境变量执行；结果和退出状态记录于同目录的 CI / 冒烟日志。

## 既有测试：旧断言 → 新断言

对基线与目标的 `def test_` 名称逐一核对，三个已修改测试文件都没有删除原测试函数。

| 文件 | 基线 → 目标函数数 | 旧新断言对应与覆盖核对 |
| --- | ---: | --- |
| `tests/test_action_items_core.py` | 8 → 13 | 原 8 个函数及其负责人承诺、筛选删除、说话人重命名、来源锚点和失败不落盘断言原样保留；新增 5 个函数覆盖未明示字段、请求词误判、明确截止语境、英文代词及 Markdown 缺省值。 |
| `tests/test_transcript_action_items_browser.py` | 1 → 1 | 原空状态、创建并保存、来源原文、Markdown 下载流程保留。原 `负责人：未分配` 改为精确检查 `负责人：未指定；截止日期：未指定`；新增空输入、`未指定` 占位符、日期标签随编辑变化、候选确认前不保存、确认后负责人/截止日期仍为空等断言。 |
| `tests/test_transcript_markdown_export_web.py` | 4 → 4 | 唯一改动是完整导出测试中缺省行的显示文案：`负责人：未分配；截止日期：未设置` → `负责人：未指定；截止日期：未指定`。状态、原文来源、时间戳、下载响应头及其余格式排除行动项的测试均保留。 |

核心提取测试增加的直接断言包括：

```python
assert candidate["assignee"] == candidate["due_date"] == ""
assert [candidate["due_date"] for candidate in candidates] == ["", "2026-12-20"]
assert candidate["assignee"] == assignee  # We/It 为空，Alice 被识别
assert "负责人：未指定；截止日期：未指定" in markdown
```

相应输入分别是“普通发言人提到要在周五前更新议程”、没有负责人主语的“请整理/需要整理”、正文普通叙述日期“2026年12月20日开会讨论”以及明确的“在2026年12月20日前提交”。这直接锁定无根据负责人或截止日不得生成，同时保留真实明确分工和截止日期可提取。

## 提取逻辑与页面

- `meeting_transcript_studio/action_items/items.py`：基线对 `_DATE_IN_TEXT` 的首个匹配直接解析日期；目标遍历日期匹配，并要求其前有“截至 / 截止 / 最迟 / 不晚于 / by / before / deadline”等截止上下文，或后有“之前 / 以前 / 前 / by / no later than”等明确期限后缀。普通日期及相对“周五前”不会生成 `due_date`。
- 负责人逻辑增加非负责人请求词集合（`请`、`需要`、`需`、`麻烦`、`要`等）排除，并排除 `I`、`we`、`you`、`they`、`he`、`she`、`it` 等英语代词。明确姓名和原有明确承诺/分工规则仍保留。没有依据时字段仍为 `""`。
- Markdown 缺省显示由基线负责人“未分配”、日期“未设置”统一改为目标的“未指定”；不将展示标签写回数据字段。
- `meeting_transcript_studio/static/app.js`：基线手工表单负责人占位符“待认领”改为“未指定”；行动项和候选卡负责人空值也展示该占位符。空截止日期显示“截止日期（未指定）”，填写日期时恢复“截止日期”、清空时重新显示缺省提示；负责人筛选项由“未分配”改为“未指定”。`static/index.html` 的筛选初始选项同步更新。
- `scripts/smoke_transcript_action_items.py` 中既有导出断言由 `负责人：未分配` 改成 `负责人：未指定`；候选、发言人、时间戳和 Markdown 内容断言未删。

## 真实浏览器冒烟变化

`scripts/smoke_meeting_action_items.py` 的旧场景是一段脱敏本地转录，验证从选区创建、编辑事项/负责人/日期、完成状态、刷新持久化和原文音频定位。目标保留这些动作，并扩展为两段脱敏转录：第一段有明确负责人和绝对截止日，第二段“普通发言人提到要在周五前更新议程”没有明确负责人/日期。

新增流程实际先请求候选并断言 API/页面仍只有已有事项；用户确认后再断言新候选被保存。冒烟分别核对 UI、API 与磁盘 `action_items.json` 的空负责人/日期、来源片段和索引、发言人、字符位置、音频起止时间；确认两处原文跳转正确；最后实际下载 Markdown 并断言三条事项、状态、来源、时间戳以及缺省标签。浏览器错误和 HTTP 5xx 仍须为零。脚本扩展而非移除原选区创建、编辑、完成、持久化、来源跳转覆盖。

## 本地验证记录

执行顺序及命令对应 `.github/workflows/ci.yml`：

1. `uv sync --locked --extra browser-smoke` → `ci-sync.log`。
2. `uv run --locked playwright install --with-deps chromium` → `ci-playwright-install.log`。
3. `uv run --locked ruff check . && uv run --locked pytest -q`，按 workflow 设置模型缓存和 browser smoke 环境变量 → `ci-ruff-pytest.log`。
4. `uv run --locked python scripts/smoke_transcript_filtered_export.py` → `ci-filtered-export.log`。
5. `uv run --locked python scripts/smoke_meeting_action_items.py` → `action-items-smoke.log`。

最终记录以每个命令日志及退出码为准；不得以中断或无 pytest 汇总的旧运行记录作为通过依据。
