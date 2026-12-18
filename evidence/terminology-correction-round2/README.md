# 转录稿批量纠词复核证据

本目录记录 Round 2 的完整提交差异、真实服务与 Playwright 隔离冒烟结果、关键截图、实际导出文件及 CI 工作流输出。

## 正文差异与测试断言

- `feature-commit-full.diff` 是功能提交 `fb81f543a5dfa6f6123d5268a57c9b6cdda7430f` 的完整 `git show --format=fuller` 差异，包含 README、前端、服务端和测试文件修改；SHA-256 为 `07f2f65f513900630fd0ce121d85d8747c69141e8f76350191f5efd78ea0500f`。
- `tests/test_terminology_correction_web.py` 的 `assert` 数量由父提交的 39 条增至 48 条；完整测试差异只有新增断言，没有删除或放宽既有断言。

## 隔离冒烟结果

- `result.json` 为机器可读的完整结果；使用隔离临时数据目录、合成会议和脱敏 WAV，不调用 ASR，浏览器错误为零。
- 页面预览命中 3 处；取消后内容未变；无匹配结果为 0 且内容未变；取消其中一处后确认实际修正 2 处。
- API 与页面共同核验修正后正文；两个段落 ID、起止时间、发言人保持原值。章节书签 ID、标题及 `1.8` 秒时间保持不变，仍落在 `synthetic-segment-2` 上。
- 刷新及停止并重启真实本地服务后，修正内容与书签均仍在。导出的 SRT 和 WebVTT 各含 2 个字幕条目，正文、发言人及精确时间码均已核对，文件分别见 `exports/transcript.srt` 和 `exports/transcript.vtt`。
- 关键截图：`screenshots/01-预览-三处命中.png`、`02-取消预览-未应用.png`、`03-无匹配-零处命中.png`、`04-确认前-选择两处.png`、`05-确认-实际修正两处.png`、`06-刷新后-正文与书签.png`、`07-导出-SRT.png`、`08-导出-WebVTT.png`、`09-服务重启后-正文与书签.png`。

## CI 与安全检查

- `.github/workflows/ci.yml` 各步骤均通过：锁定依赖同步、Ruff、pytest（167 passed）、Playwright Chromium 依赖安装、既有 filtered-export 冒烟；对应输出分别保存在 `ci-sync.log`、`ci-ruff.log`、`ci-pytest.log`、`ci-playwright-install.log` 和 `ci-filtered-export.log`。
- `git diff --check` 通过；`gitleaks detect --source . --no-git --redact --no-banner` 未发现泄漏。
