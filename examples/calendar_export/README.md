# 会议日历导出样例

三个 UTF-8 JSON 文件都是虚构的合成会议记录，可用于核对会议日历导出字段。

- `normal.json` 提供会名、日期、开始时间、时长、IANA 时区和纪要摘要。
- `missing-optionals.json` 保留日历事件所需的会议信息，并省略可选的 `minutes_summary`。
- `cross-timezone.json` 使用 `America/Los_Angeles`，用于检查日历在不同查看时区下的本地时间显示。

导出从会议记录副本读取信息并生成 `.ics` 下载，不修改保存的 JSON。导出的来源链接由会议结果路由生成，样例不保存 `source_url`。

可将任一样例复制到临时会议库中，再通过工作台检查导出。下面用 `normal.json` 创建一条样例记录。

```bash
export TMPDIR="${TMPDIR:-/tmp}"
export MTS_DATA_DIR="$TMPDIR/calendar-export-example"
MEETING_ID=0123456789abcdef0123456789abcdef
mkdir -p "$MTS_DATA_DIR/meetings/$MEETING_ID"
cp examples/calendar_export/normal.json "$MTS_DATA_DIR/meetings/$MEETING_ID/transcript.json"
uv run --locked meeting-transcript-studio --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000/?meeting=0123456789abcdef0123456789abcdef`，在会议纪要区域确认会议日程信息，然后点击“下载日历 ICS”。可在浏览器中导入下载的文件，也可在该工作台运行期间直接请求导出接口：

```bash
curl --fail --location \
  --output "$TMPDIR/meeting-calendar.ics" \
  "http://127.0.0.1:8000/api/meeting-calendar/export?format=ics&meeting=$MEETING_ID"
```
