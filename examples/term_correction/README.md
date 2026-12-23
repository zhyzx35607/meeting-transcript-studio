# 术语批量修正样例

`transcript.json` 是两段虚构的合成会议记录，使用工作台保存会议的 JSON 结构。它只包含合成文字和脱敏发言人，不包含真实会议数据或录音；导入工作台时不调用 ASR。

可将样例复制到隔离的临时会议库中体验批量修正。以下步骤会把“星宇”替换为“星屿”；预览将列出 3 处命中，取消勾选第 2 段中的命中后，确认只修改前两处。样例没有源录音，因此时间戳不能用于试听。

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export MTS_DATA_DIR="$TMPDIR/term-correction-example"
MEETING_ID=0123456789abcdef0123456789abcdef
mkdir -p "$MTS_DATA_DIR/meetings/$MEETING_ID"
cp examples/term_correction/transcript.json \
  "$MTS_DATA_DIR/meetings/$MEETING_ID/transcript.json"
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000/?meeting=0123456789abcdef0123456789abcdef`，在“批量修正术语”输入查找文字“星宇”和替换文字“星屿”，点击“预览匹配”。取消勾选第 2 段的命中后，点击“修正所选内容”。结果仍保持相同的片段时间戳和发言人：

| 片段 | 修正前 | 修正后 |
| --- | --- | --- |
| 1 | 星宇项目由演示团队甲介绍，星宇计划周五上线。 | 星屿项目由演示团队甲介绍，星屿计划周五上线。 |
| 2 | 演示发言人乙确认，星宇试点按期启动。 | 演示发言人乙确认，星宇试点按期启动。 |

点击“撤销上次修正”可恢复最近一次修正前的文字。刷新页面后可核对保存结果；导出的字幕和文字稿也会包含修正后的正文。
