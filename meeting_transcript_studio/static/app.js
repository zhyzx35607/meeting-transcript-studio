const fileInput = document.querySelector('#file-input');
const importCard = document.querySelector('#import-card');
const chooseFileButton = document.querySelector('#choose-file');
const replaceFileButton = document.querySelector('#replace-file');
const playerCard = document.querySelector('#player-card');
const audioPlayer = document.querySelector('#audio-player');
const videoPlayer = document.querySelector('#video-player');
const fileName = document.querySelector('#file-name');
const fileSize = document.querySelector('#file-size');
const transcriptCard = document.querySelector('#transcript-card');
const segmentList = document.querySelector('#segment-list');
const segmentCount = document.querySelector('#segment-count');
const searchInput = document.querySelector('#search-input');
const searchCount = document.querySelector('#search-count');
const searchResultsBox = document.querySelector('#search-results');
const searchPrevious = document.querySelector('#search-prev');
const searchNext = document.querySelector('#search-next');
const emptySearch = document.querySelector('#empty-search');
const findInput = document.querySelector('#replace-find');
const replacementInput = document.querySelector('#replace-with');
const previewButton = document.querySelector('#preview-replacement');
const previewBox = document.querySelector('#correction-preview');
const previewStatus = document.querySelector('#replacement-status');
const correctionActions = document.querySelector('#correction-actions');
const applyButton = document.querySelector('#apply-corrections');
const undoButton = document.querySelector('#undo-correction');
const statusBox = document.querySelector('#status');
const exportFormat = document.querySelector('#export-format');
const speakerFilter = document.querySelector('#speaker-filter');
const speakerSummary = document.querySelector('#speaker-summary');
const speakerNameInput = document.querySelector('#new-speaker-name');
const addSpeakerButton = document.querySelector('#add-speaker');
const speakerList = document.querySelector('#speaker-list');
const bulkSpeaker = document.querySelector('#bulk-speaker');
const applySpeakerButton = document.querySelector('#apply-speaker');
const speakerSelectionCount = document.querySelector('#speaker-selection-count');
const audioQuotePanel = document.querySelector('#audio-quote-panel');
const quoteSelectionCount = document.querySelector('#quote-selection-count');
const quoteBeforeInput = document.querySelector('#quote-before');
const quoteAfterInput = document.querySelector('#quote-after');
const quotePreviewButton = document.querySelector('#preview-quote');
const quoteDownloadButton = document.querySelector('#download-quote');
const quoteNoteButton = document.querySelector('#download-quote-note');
const quoteStatus = document.querySelector('#quote-status');
const quotePreviewAudio = document.querySelector('#quote-preview-audio');
const segments = [];
const selectedSpeakerSegments = new Set();
const selectedQuoteSegments = new Set();
const speakers = [];
let mediaUrl = null;
let quotePreview = null;
let activePlayer = audioPlayer;
let searchMatches = [];
let activeSearchIndex = -1;
let previewMatches = [];
let searchRequestId = 0;
let previewRequestId = 0;
let transcriptRevision = 0;
let searchPending = false;
let searchTimer = null;
let saveTimer = null;
let saveQueue = Promise.resolve();
let uploadRevision = 0;
let mediaRevision = 0;
let transcriptionAbort = null;
let audioAvailable = false;
let quoteRequestRevision = 0;

restoreTranscript();

chooseFileButton.addEventListener('click', () => fileInput.click());
replaceFileButton.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) loadFile(fileInput.files[0]);
  fileInput.value = '';
});

for (const eventName of ['dragenter', 'dragover']) {
  importCard.addEventListener(eventName, (event) => {
    event.preventDefault();
    importCard.classList.add('is-dragging');
  });
}
for (const eventName of ['dragleave', 'drop']) {
  importCard.addEventListener(eventName, (event) => {
    event.preventDefault();
    importCard.classList.remove('is-dragging');
  });
}
importCard.addEventListener('drop', (event) => {
  const file = event.dataTransfer.files[0];
  if (file) loadFile(file);
});

async function loadFile(file) {
  const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
  const supportedExtensions = ['.wav', '.mp3', '.m4a', '.mp4', '.mov', '.mkv', '.flac', '.ogg', '.webm', '.aac'];
  if (!supportedExtensions.includes(extension)) {
    setStatus('请选择 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM 或 AAC 文件。', true);
    return;
  }
  if (!file.size) {
    setStatus('所选文件为空，请重新选择。', true);
    return;
  }
  if (file.size > 2 * 1024 * 1024 * 1024) {
    setStatus('文件超过 2 GB 上传限制。', true);
    return;
  }
  const revision = ++uploadRevision;
  mediaRevision += 1;
  invalidateQuotePreview();
  segmentList.inert = false;
  selectedQuoteSegments.clear();
  audioAvailable = false;
  if (transcriptionAbort) transcriptionAbort.abort();
  transcriptionAbort = new AbortController();

  setStatus('正在准备录音…');
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = URL.createObjectURL(file);
  const isVideo = file.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(file.name);
  activePlayer = isVideo ? videoPlayer : audioPlayer;
  audioPlayer.hidden = isVideo;
  videoPlayer.hidden = !isVideo;
  activePlayer.src = mediaUrl;
  activePlayer.load();
  playerCard.hidden = false;
  fileName.textContent = file.name;
  fileSize.textContent = formatFileSize(file.size);
  transcriptCard.hidden = false;
  segments.splice(0, segments.length);
  speakers.splice(0, speakers.length);
  selectedSpeakerSegments.clear();
  speakerFilter.value = 'all';
  invalidateReplacementPreview();
  renderSegments();

  const formData = new FormData();
  formData.append('file', file);
  setStatus('正在转写录音，请稍候…');
  try {
    const response = await fetch('/api/transcribe', {
      method: 'POST',
      body: formData,
      signal: transcriptionAbort.signal,
    });
    const result = await response.json();
    if (revision !== uploadRevision) return;
    if (!response.ok) throw new Error(result.detail || result.error || '转写失败，请检查文件格式后重试。');
    const receivedSegments = Array.isArray(result) ? result : result.segments;
    if (!Array.isArray(receivedSegments)) throw new Error('服务返回了无法识别的转写结果。');
    receivedSegments.forEach((segment) => segments.push({
      start: Number(segment.start ?? segment.start_time ?? 0),
      end: Number(segment.end ?? segment.end_time ?? segment.start ?? 0),
      text: String(segment.text ?? '').trim(),
      speaker: String(segment.speaker ?? ''),
      editing: false,
    }));
    audioAvailable = !Array.isArray(result) && result.audio_available === true;
    mergeSpeakerNames([]);
    undoButton.disabled = true;
    renderSegments();
    setStatus(`转写完成，共 ${segments.length} 段。`);
  } catch (error) {
    if (revision !== uploadRevision || error.name === 'AbortError') return;
    setStatus(error.message || '转写失败，请重试。', true);
  }
}

function renderSegments() {
  segmentList.replaceChildren();
  segments.forEach((segment, index) => {
    const row = document.createElement('article');
    row.className = 'segment';
    row.dataset.index = String(index);

    const seekButton = document.createElement('button');
    seekButton.className = 'segment-time';
    seekButton.type = 'button';
    seekButton.dataset.action = 'seek';
    seekButton.textContent = formatTimestamp(segment.start);
    seekButton.title = '跳转到这一段';
    row.append(seekButton);

    const content = document.createElement('div');
    content.className = 'segment-main';
    const body = document.createElement('div');
    body.className = 'segment-body';
    if (segment.editing) {
      const editor = document.createElement('textarea');
      editor.className = 'segment-editor';
      editor.value = segment.text;
      editor.dataset.field = 'text';
      editor.setAttribute('aria-label', `校对第 ${index + 1} 段文字`);
      body.append(editor);
    } else {
      const textButton = document.createElement('button');
      textButton.className = 'segment-text';
      textButton.type = 'button';
      textButton.dataset.action = 'seek';
      textButton.title = '点击跳转到录音位置';
      appendHighlightedText(textButton, segment.text, searchInput.value.trim());
      body.append(textButton);
    }
    content.append(body);

    const meta = document.createElement('div');
    meta.className = 'segment-meta';
    const selectLabel = document.createElement('label');
    selectLabel.className = 'segment-select-label';
    const selectCheckbox = document.createElement('input');
    selectCheckbox.type = 'checkbox';
    selectCheckbox.checked = selectedSpeakerSegments.has(index);
    selectCheckbox.dataset.segmentSelect = String(index);
    selectCheckbox.setAttribute('aria-label', `选择第 ${index + 1} 段用于连续批量标注`);
    selectLabel.append(selectCheckbox, document.createTextNode('批量'));
    meta.append(selectLabel);
    if (audioAvailable) {
      const quoteLabel = document.createElement('label');
      quoteLabel.className = 'segment-select-label quote-select-label';
      const quoteCheckbox = document.createElement('input');
      quoteCheckbox.type = 'checkbox';
      quoteCheckbox.checked = selectedQuoteSegments.has(index);
      quoteCheckbox.dataset.quoteSelect = String(index);
      quoteCheckbox.setAttribute('aria-label', `选择第 ${index + 1} 段用于音频摘录`);
      quoteLabel.append(quoteCheckbox, document.createTextNode('摘录'));
      meta.append(quoteLabel);
    }
    meta.append(timeField('起', segment.start, 'start'), timeField('止', segment.end, 'end'));

    const speaker = document.createElement('select');
    speaker.className = 'speaker-input';
    speaker.append(speakerOption('', '未标注'));
    speakers.forEach((name) => speaker.append(speakerOption(name, name)));
    speaker.value = segment.speaker;
    speaker.dataset.field = 'speaker';
    speaker.setAttribute('aria-label', `第 ${index + 1} 段说话人`);
    meta.append(speaker);

    const actions = document.createElement('div');
    actions.className = 'segment-actions';
    const editButton = actionButton(segment.editing ? '完成' : '校对', 'edit');
    actions.append(editButton);
    if (segment.editing) actions.append(actionButton('拆分', 'split'));
    actions.append(actionButton('复制', 'copy'));
    meta.append(actions);
    content.append(meta);
    row.append(content);
    segmentList.append(row);
  });

  renderSpeakerControls();
  updateSpeakerSelectionUI();
  updateQuoteSelectionUI();
  updateSearchVisibility();
}

function speakerOption(value, label) {
  const option = document.createElement('option');
  option.value = value;
  option.textContent = label;
  return option;
}

function mergeSpeakerNames(names) {
  const merged = [];
  [...(Array.isArray(names) ? names : []), ...segments.map((segment) => segment.speaker)]
    .forEach((name) => {
      const value = String(name ?? '').trim();
      if (value && !merged.includes(value)) merged.push(value);
    });
  speakers.splice(0, speakers.length, ...merged);
}

function renderSpeakerControls() {
  const previousFilter = speakerFilter.value || 'all';
  const previousBulkSpeaker = bulkSpeaker.value;
  speakerFilter.replaceChildren(
    speakerOption('all', '全部发言人'),
    speakerOption('unlabeled', '未标注'),
  );
  speakers.forEach((name) => speakerFilter.append(speakerOption(`speaker:${name}`, name)));
  speakerFilter.value = [...speakerFilter.options].some((option) => option.value === previousFilter)
    ? previousFilter
    : 'all';

  speakerList.replaceChildren();
  speakers.forEach((name) => {
    const row = document.createElement('div');
    row.className = 'speaker-name-row';
    const input = document.createElement('input');
    input.type = 'text';
    input.maxLength = 40;
    input.value = name;
    input.dataset.originalSpeaker = name;
    input.setAttribute('aria-label', `修改发言人姓名：${name}`);
    const rename = document.createElement('button');
    rename.type = 'button';
    rename.className = 'quiet-button';
    rename.dataset.action = 'rename-speaker';
    rename.textContent = '改名';
    row.append(input, rename);
    speakerList.append(row);
  });

  bulkSpeaker.replaceChildren();
  if (speakers.length) {
    bulkSpeaker.append(speakerOption('', '选择发言人'));
    speakers.forEach((name) => bulkSpeaker.append(speakerOption(name, name)));
  } else {
    bulkSpeaker.append(speakerOption('', '先添加发言人'));
  }
  if (speakers.includes(previousBulkSpeaker)) bulkSpeaker.value = previousBulkSpeaker;
  applySpeakerButton.disabled = !speakers.length || !bulkSpeaker.value || !selectedSpeakerSegments.size;
  renderSpeakerSummary();
}

function renderSpeakerSummary() {
  const totals = new Map(speakers.map((name) => [name, { count: 0, duration: 0 }]));
  const unlabeled = { count: 0, duration: 0 };
  for (const segment of segments) {
    const duration = Math.max(0, Number(segment.end) - Number(segment.start));
    const total = segment.speaker ? totals.get(segment.speaker) : unlabeled;
    if (!total) continue;
    total.count += 1;
    total.duration += Number.isFinite(duration) ? duration : 0;
  }
  const entries = [...totals.entries()].map(([name, total]) => ({ name, ...total }));
  entries.push({ name: '未标注', ...unlabeled });
  speakerSummary.replaceChildren();
  for (const entry of entries) {
    const item = document.createElement('span');
    item.className = 'speaker-summary-item';
    item.textContent = `${entry.name} · ${entry.count} 段 · ${formatDuration(entry.duration)}`;
    speakerSummary.append(item);
  }
}

function updateSpeakerSelectionUI() {
  speakerSelectionCount.textContent = `已选择 ${selectedSpeakerSegments.size} 段`;
  applySpeakerButton.disabled = !speakers.length || !bulkSpeaker.value || !selectedSpeakerSegments.size;
}

function formatDuration(seconds) {
  const safeSeconds = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const minutes = Math.floor(safeSeconds / 60);
  const remainder = safeSeconds - minutes * 60;
  return minutes ? `${minutes}分 ${remainder.toFixed(2)}秒` : `${remainder.toFixed(2)}秒`;
}

addSpeakerButton.addEventListener('click', addSpeaker);
speakerNameInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') addSpeaker();
});

function addSpeaker() {
  const name = speakerNameInput.value.trim();
  if (!name) {
    setStatus('请输入发言人姓名。', true);
    speakerNameInput.focus();
    return;
  }
  if (speakers.includes(name)) {
    setStatus('这个发言人姓名已存在。', true);
    speakerNameInput.focus();
    return;
  }
  speakers.push(name);
  speakerNameInput.value = '';
  renderSegments();
  scheduleSave();
  setStatus(`已添加发言人“${name}”。`);
}

speakerList.addEventListener('click', (event) => {
  const button = event.target.closest('[data-action="rename-speaker"]');
  if (!button) return;
  const row = button.closest('.speaker-name-row');
  const input = row.querySelector('input');
  const previous = input.dataset.originalSpeaker;
  const next = input.value.trim();
  if (!next) {
    setStatus('发言人姓名不能为空。', true);
    input.focus();
    return;
  }
  if (next !== previous && speakers.includes(next)) {
    setStatus('这个发言人姓名已存在。', true);
    input.focus();
    return;
  }
  if (next === previous) return;

  const speakerIndex = speakers.indexOf(previous);
  if (speakerIndex >= 0) speakers[speakerIndex] = next;
  segments.forEach((segment) => {
    if (segment.speaker === previous) segment.speaker = next;
  });
  if (speakerFilter.value === `speaker:${previous}`) speakerFilter.value = `speaker:${next}`;
  if (bulkSpeaker.value === previous) bulkSpeaker.value = next;
  renderSegments();
  scheduleSave();
  setStatus(`已将“${previous}”改名为“${next}”，相关片段也已更新。`);
});

bulkSpeaker.addEventListener('change', updateSpeakerSelectionUI);
applySpeakerButton.addEventListener('click', () => {
  const selected = [...selectedSpeakerSegments].sort((left, right) => left - right);
  if (!selected.length) return;
  if (selected.some((index, position) => position > 0 && index !== selected[position - 1] + 1)) {
    setStatus('请只选择连续的片段后再批量标注。', true);
    return;
  }
  const name = bulkSpeaker.value;
  if (!speakers.includes(name)) {
    setStatus('请选择要标注的发言人。', true);
    return;
  }
  selected.forEach((index) => {
    if (segments[index]) segments[index].speaker = name;
  });
  selectedSpeakerSegments.clear();
  renderSegments();
  scheduleSave();
  setStatus(`已将连续 ${selected.length} 段标注为“${name}”。`);
});

function timeField(label, value, field) {
  const wrapper = document.createElement('label');
  wrapper.className = 'time-field';
  wrapper.append(document.createTextNode(label));
  const input = document.createElement('input');
  input.type = 'text';
  input.inputMode = 'decimal';
  input.value = formatPreciseTime(value);
  input.dataset.field = field;
  input.setAttribute('aria-label', `${label === '起' ? '开始' : '结束'}时间，支持秒数或分:秒`);
  wrapper.append(input);
  return wrapper;
}

function actionButton(label, action) {
  const button = document.createElement('button');
  button.className = 'segment-action';
  button.type = 'button';
  button.dataset.action = action;
  button.textContent = label;
  return button;
}

segmentList.addEventListener('input', (event) => {
  const field = event.target.dataset.field;
  if (!field) return;
  const row = event.target.closest('.segment');
  const segment = segments[Number(row.dataset.index)];
  if (field === 'text') segment.text = event.target.value;
  if (field === 'start' || field === 'end') {
    const parsed = parseTimestamp(event.target.value);
    if (parsed !== null) segment[field] = parsed;
    invalidateQuotePreview();
    updateQuoteSelectionUI();
  }
  if (field === 'text') {
    if (selectedQuoteSegments.has(Number(row.dataset.index))) invalidateQuotePreview();
    updateSearchVisibility();
    scheduleSearch();
  }
  invalidateReplacementPreview();
  if (field === 'text' || segment[field] !== undefined) scheduleSave();
});

segmentList.addEventListener('change', (event) => {
  if (event.target.matches('[data-quote-select]')) {
    const index = Number(event.target.dataset.quoteSelect);
    if (event.target.checked) selectedQuoteSegments.add(index);
    else selectedQuoteSegments.delete(index);
    invalidateQuotePreview();
    quoteStatus.textContent = '';
    updateQuoteSelectionUI();
    return;
  }
  if (event.target.matches('[data-segment-select]')) {
    const index = Number(event.target.dataset.segmentSelect);
    if (event.target.checked) selectedSpeakerSegments.add(index);
    else selectedSpeakerSegments.delete(index);
    updateSpeakerSelectionUI();
    return;
  }
  if (event.target.dataset.field === 'speaker') {
    const row = event.target.closest('.segment');
    const segment = segments[Number(row.dataset.index)];
    segment.speaker = event.target.value;
    invalidateReplacementPreview();
    renderSpeakerSummary();
    updateSearchVisibility();
    scheduleSave();
    return;
  }
  const field = event.target.dataset.field;
  if (field !== 'start' && field !== 'end') return;
  const row = event.target.closest('.segment');
  const segment = segments[Number(row.dataset.index)];
  const parsed = parseTimestamp(event.target.value);
  if (parsed === null) {
    event.target.value = formatPreciseTime(segment[field]);
    return;
  }
  segment[field] = parsed;
  event.target.value = formatPreciseTime(parsed);
  row.querySelector('.segment-time').textContent = formatTimestamp(segment.start);
  invalidateQuotePreview();
  updateQuoteSelectionUI();
  invalidateReplacementPreview();
  scheduleSave();
});

segmentList.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const row = button.closest('.segment');
  const index = Number(row.dataset.index);
  const segment = segments[index];

  if (button.dataset.action === 'seek') {
    seekTo(segment.start);
  } else if (button.dataset.action === 'edit') {
    segment.editing = !segment.editing;
    renderSegments();
    if (segment.editing) {
      const editor = segmentList.querySelector(`[data-index="${index}"] .segment-editor`);
      editor.focus();
    }
  } else if (button.dataset.action === 'split') {
    splitSegment(index, row.querySelector('.segment-editor'));
  } else if (button.dataset.action === 'copy') {
    await copyText(segment.text);
    setStatus('已复制这一段。');
  }
});

function selectedQuoteRange() {
  const selected = [...selectedQuoteSegments].sort((left, right) => left - right);
  if (!selected.length) return null;
  if (selected.some((index, position) => position > 0 && index !== selected[position - 1] + 1)) {
    return null;
  }
  return { startIndex: selected[0], endIndex: selected[selected.length - 1], selected };
}

function updateQuoteSelectionUI() {
  audioQuotePanel.hidden = !audioAvailable;
  const selection = selectedQuoteRange();
  quoteSelectionCount.textContent = `已选择 ${selectedQuoteSegments.size} 段`;
  quotePreviewButton.disabled = !audioAvailable || !selection;
  quoteNoteButton.disabled = !audioAvailable || !selection;
  if (selectedQuoteSegments.size && !selection) {
    quoteStatus.textContent = '请选择连续的转写片段。';
  } else if (!selectedQuoteSegments.size && !quotePreview) {
    quoteStatus.textContent = '在转写列表中勾选连续片段。';
  }
  quoteDownloadButton.disabled = !quotePreview || !isCurrentQuotePreview(selection);
}

function currentQuoteSignature(selection) {
  return selection.selected.map((index) => `${segments[index].start}:${segments[index].end}`).join('|');
}

function isCurrentQuotePreview(selection = selectedQuoteRange()) {
  return Boolean(quotePreview && selection
    && quotePreview.startIndex === selection.startIndex
    && quotePreview.endIndex === selection.endIndex
    && quotePreview.before === quoteBeforeInput.value
    && quotePreview.after === quoteAfterInput.value
    && quotePreview.signature === currentQuoteSignature(selection));
}

function clearAudioQuotePreview() {
  if (quotePreview) URL.revokeObjectURL(quotePreview.url);
  quotePreview = null;
  quotePreviewAudio.pause();
  quotePreviewAudio.removeAttribute('src');
  quotePreviewAudio.load();
  quotePreviewAudio.hidden = true;
  quoteDownloadButton.hidden = true;
  quoteDownloadButton.disabled = true;
}

function invalidateQuotePreview() {
  quoteRequestRevision += 1;
  clearAudioQuotePreview();
}

function quotePayload(selection, format) {
  const before = Number(quoteBeforeInput.value);
  const after = Number(quoteAfterInput.value);
  if (!quoteBeforeInput.value.trim() || !quoteAfterInput.value.trim()
    || !Number.isFinite(before) || !Number.isFinite(after)
    || before < 0 || after < 0 || before > 5 || after > 5) {
    throw new Error('首尾留白须为 0 至 5 秒。');
  }
  return {
    start_index: selection.startIndex,
    end_index: selection.endIndex,
    before_seconds: before,
    after_seconds: after,
    format,
  };
}

quoteBeforeInput.addEventListener('input', quotePaddingChanged);
quoteAfterInput.addEventListener('input', quotePaddingChanged);
function quotePaddingChanged() {
  invalidateQuotePreview();
  quoteStatus.textContent = '';
  updateQuoteSelectionUI();
}

quotePreviewButton.addEventListener('click', () => createAudioQuotePreview());
quoteDownloadButton.addEventListener('click', downloadAudioQuote);
quoteNoteButton.addEventListener('click', () => downloadAudioQuoteNote());

async function createAudioQuotePreview() {
  if (!audioAvailable) {
    setStatus('没有可用的源录音，请重新导入并转写文件。', true);
    return;
  }
  const selection = selectedQuoteRange();
  if (!selection) {
    quoteStatus.textContent = '请选择连续的转写片段。';
    return;
  }
  let payload;
  try {
    payload = quotePayload(selection, 'm4a');
  } catch (error) {
    quoteStatus.textContent = error.message;
    return;
  }

  const requestRevision = ++quoteRequestRevision;
  quotePreviewButton.disabled = true;
  quoteNoteButton.disabled = true;
  quoteStatus.textContent = '正在生成音频预听…';
  try {
    await saveCurrentTranscript();
    if (requestRevision !== quoteRequestRevision) return;
    const response = await fetch('/api/audio-quote', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '音频摘录生成失败。');
    }
    const blob = await response.blob();
    if (requestRevision !== quoteRequestRevision) return;
    clearAudioQuotePreview();
    const url = URL.createObjectURL(blob);
    quotePreview = {
      url,
      startIndex: selection.startIndex,
      endIndex: selection.endIndex,
      before: quoteBeforeInput.value,
      after: quoteAfterInput.value,
      signature: currentQuoteSignature(selection),
    };
    quotePreviewAudio.src = url;
    quotePreviewAudio.hidden = false;
    quoteDownloadButton.hidden = false;
    quoteStatus.textContent = '已生成所选范围，可预听或下载 M4A。';
    updateQuoteSelectionUI();
  } catch (error) {
    if (requestRevision !== quoteRequestRevision) return;
    quoteStatus.textContent = error.message || '音频摘录生成失败，请重试。';
    setStatus(error.message || '音频摘录生成失败，请重试。', true);
  } finally {
    if (requestRevision === quoteRequestRevision) {
      updateQuoteSelectionUI();
    }
  }
}

function downloadAudioQuote() {
  const selection = selectedQuoteRange();
  if (!quotePreview || !isCurrentQuotePreview(selection)) return;
  downloadUrl(quotePreview.url, `会议音频摘录-${String(selection.startIndex + 1).padStart(3, '0')}-${String(selection.endIndex + 1).padStart(3, '0')}.m4a`);
}

async function downloadAudioQuoteNote() {
  const selection = selectedQuoteRange();
  if (!selection) {
    quoteStatus.textContent = '请选择连续的转写片段。';
    return;
  }
  let payload;
  try {
    payload = quotePayload(selection, 'note');
  } catch (error) {
    quoteStatus.textContent = error.message;
    return;
  }
  const requestRevision = ++quoteRequestRevision;
  quoteNoteButton.disabled = true;
  quoteStatus.textContent = '正在生成文字说明…';
  try {
    await saveCurrentTranscript();
    if (requestRevision !== quoteRequestRevision) return;
    const response = await fetch('/api/audio-quote', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '文字说明生成失败。');
    }
    const blob = await response.blob();
    if (requestRevision !== quoteRequestRevision) return;
    downloadUrl(URL.createObjectURL(blob), '会议音频摘录说明.txt', true);
    quoteStatus.textContent = '已下载中文摘录说明。';
  } catch (error) {
    if (requestRevision !== quoteRequestRevision) return;
    quoteStatus.textContent = error.message || '文字说明生成失败，请重试。';
    setStatus(error.message || '文字说明生成失败，请重试。', true);
  } finally {
    if (requestRevision === quoteRequestRevision) updateQuoteSelectionUI();
  }
}

function downloadUrl(url, filename, revoke = false) {
  const download = document.createElement('a');
  download.href = url;
  download.download = filename;
  document.body.append(download);
  download.click();
  download.remove();
  if (revoke) setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function splitSegment(index, editor) {
  const current = segments[index];
  const text = editor.value.trim();
  let splitAt = editor.selectionStart;
  if (splitAt <= 0 || splitAt >= editor.value.length) {
    const midpoint = Math.floor(editor.value.length / 2);
    const nextSpace = editor.value.indexOf(' ', midpoint);
    const previousSpace = editor.value.lastIndexOf(' ', midpoint);
    splitAt = nextSpace >= 0 ? nextSpace : previousSpace >= 0 ? previousSpace : midpoint;
  }
  const firstText = editor.value.slice(0, splitAt).trim();
  const secondText = editor.value.slice(splitAt).trim();
  if (!firstText || !secondText) {
    setStatus('请将光标放在段落中间再拆分。', true);
    return;
  }
  const duration = Math.max(0, current.end - current.start);
  const ratio = Math.min(1, Math.max(0, splitAt / Math.max(1, editor.value.length)));
  const splitTime = current.start + duration * ratio;
  invalidateQuotePreview();
  selectedQuoteSegments.clear();
  segments.splice(index, 1,
    { ...current, text: firstText, end: splitTime, editing: false },
    { ...current, text: secondText, start: splitTime, editing: false },
  );
  selectedSpeakerSegments.clear();
  renderSegments();
  scheduleSave();
  scheduleSearch();
  setStatus('已拆分段落，可继续调整时间戳。');
}

searchInput.addEventListener('input', () => {
  updateSearchVisibility();
  scheduleSearch();
});
speakerFilter.addEventListener('change', updateSearchVisibility);
function updateSearchVisibility() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  let visibleCount = 0;
  const filterValue = speakerFilter.value;
  for (const row of segmentList.querySelectorAll('.segment')) {
    const segment = segments[Number(row.dataset.index)];
    const matchesText = !query || segment.text.toLocaleLowerCase().includes(query);
    const matchesSpeaker = filterValue === 'all'
      || (filterValue === 'unlabeled' && !segment.speaker)
      || (filterValue.startsWith('speaker:') && segment.speaker === filterValue.slice(8));
    const isMatch = matchesText && matchesSpeaker;
    row.hidden = !isMatch;
    if (isMatch) visibleCount += 1;
  }
  segmentCount.textContent = filterValue === 'all' && !query
    ? `${segments.length} 段`
    : `${visibleCount} / ${segments.length} 段`;
  emptySearch.textContent = query || filterValue !== 'all'
    ? '没有找到符合条件的片段'
    : '当前还没有转写片段';
  emptySearch.hidden = visibleCount > 0;
}

function scheduleSearch() {
  const requestId = ++searchRequestId;
  searchPending = true;
  searchMatches = [];
  activeSearchIndex = -1;
  renderSearchResults(0);
  updateSearchVisibility();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => runSearch(requestId), 180);
}

async function runSearch(requestId) {
  const query = searchInput.value.trim();
  if (!query) {
    searchPending = false;
    searchMatches = [];
    activeSearchIndex = -1;
    renderSearchResults(0);
    updateSearchVisibility();
    return;
  }
  const requestQuery = query;
  try {
    await saveCurrentTranscript();
    if (requestId !== searchRequestId || searchInput.value.trim() !== requestQuery) return;
    const result = await postJson('/api/search', { query: requestQuery });
    if (requestId !== searchRequestId || searchInput.value.trim() !== requestQuery) return;
    searchPending = false;
    searchMatches = Array.isArray(result.results) ? result.results : [];
    activeSearchIndex = searchMatches.length ? 0 : -1;
    renderSearchResults(Number(result.count ?? searchMatches.length));
    updateSearchVisibility();
  } catch (error) {
    if (requestId === searchRequestId) {
      searchPending = false;
      renderSearchResults(0);
      updateSearchVisibility();
      setStatus(error.message || '搜索失败，请重试。', true);
    }
  }
}

function renderSearchResults(count) {
  searchResultsBox.replaceChildren();
  searchCount.textContent = searchInput.value.trim() ? `${count} 处` : '';
  searchResultsBox.hidden = !searchMatches.length;
  searchMatches.forEach((result, index) => {
    const button = document.createElement('button');
    button.className = `search-result${index === activeSearchIndex ? ' is-current' : ''}`;
    button.type = 'button';
    button.dataset.resultIndex = String(index);
    const timestamp = document.createElement('time');
    timestamp.textContent = formatTimestamp(result.start);
    const context = document.createElement('span');
    appendContextMarkup(context, result.context || result.text || '');
    button.append(timestamp, context);
    searchResultsBox.append(button);
  });
  searchPrevious.disabled = searchMatches.length < 2;
  searchNext.disabled = searchMatches.length < 2;
  emptySearch.hidden = !searchInput.value.trim() || searchPending || searchMatches.length > 0;
}

function appendContextMarkup(parent, context) {
  const startMarker = context.indexOf('⟦');
  const endMarker = context.indexOf('⟧', startMarker + 1);
  if (startMarker < 0 || endMarker < 0) {
    parent.textContent = context;
    return;
  }
  parent.append(document.createTextNode(context.slice(0, startMarker)));
  const mark = document.createElement('mark');
  mark.textContent = context.slice(startMarker + 1, endMarker);
  parent.append(mark, document.createTextNode(context.slice(endMarker + 1)));
}

function moveSearchResult(direction) {
  if (!searchMatches.length) return;
  const nextIndex = (activeSearchIndex + direction + searchMatches.length) % searchMatches.length;
  focusSearchResult(nextIndex);
}

function focusSearchResult(index) {
  const result = searchMatches[index];
  if (!result) return;
  activeSearchIndex = index;
  for (const [resultIndex, row] of [...searchResultsBox.children].entries()) {
    row.classList.toggle('is-current', resultIndex === index);
  }
  const target = segmentList.querySelector(`[data-index="${Number(result.segment_index)}"]`);
  if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
  seekTo(result.start);
}

function seekTo(seconds) {
  const target = Number(seconds);
  if (!Number.isFinite(target) || !activePlayer.src) return;
  const player = activePlayer;
  const revision = mediaRevision;
  const seekAndPlay = () => {
    if (revision !== mediaRevision || player !== activePlayer || !player.src) return;
    try {
      player.currentTime = target;
      player.play().catch(() => {});
    } catch {
      setStatus('录音尚未准备好，请稍后再试。', true);
    }
  };
  if (player.readyState >= 1) seekAndPlay();
  else player.addEventListener('loadedmetadata', seekAndPlay, { once: true });
}

previewButton.addEventListener('click', previewReplacements);
applyButton.addEventListener('click', applyReplacements);
undoButton.addEventListener('click', undoReplacements);

async function previewReplacements() {
  const find = findInput.value;
  const replacement = replacementInput.value;
  const requestId = ++previewRequestId;
  if (!find) {
    previewMatches = [];
    renderReplacementPreview();
    previewStatus.textContent = '请输入要查找的文字。';
    return;
  }
  try {
    await saveCurrentTranscript();
    if (requestId !== previewRequestId || findInput.value !== find || replacementInput.value !== replacement) return;
    const result = await postJson('/api/replace/preview', {
      find,
      replacement,
    });
    if (requestId !== previewRequestId || findInput.value !== find || replacementInput.value !== replacement) return;
    previewMatches = Array.isArray(result.matches) ? result.matches : [];
    renderReplacementPreview();
    previewStatus.textContent = `找到 ${Number(result.count ?? previewMatches.length)} 处匹配。`;
  } catch (error) {
    if (requestId === previewRequestId) previewStatus.textContent = error.message || '预览失败，请重试。';
  }
}

function invalidateReplacementPreview() {
  previewRequestId += 1;
  previewMatches = [];
  renderReplacementPreview();
  previewStatus.textContent = '';
}

findInput.addEventListener('input', invalidateReplacementPreview);
replacementInput.addEventListener('input', invalidateReplacementPreview);

function renderReplacementPreview() {
  previewBox.replaceChildren();
  previewBox.hidden = !previewMatches.length;
  correctionActions.hidden = !previewMatches.length;
  for (const match of previewMatches) {
    const row = document.createElement('label');
    row.className = 'replacement-row';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = true;
    checkbox.dataset.matchId = match.id;
    checkbox.setAttribute('aria-label', `选择第 ${match.segment_index + 1} 段第 ${match.occurrence} 处修正`);
    const timestamp = document.createElement('time');
    timestamp.textContent = formatTimestamp(match.start);
    const comparison = document.createElement('span');
    comparison.className = 'replacement-copy';
    appendReplacementLine(comparison, '原文', match.before, match.match_start, match.match_end);
    appendReplacementLine(
      comparison,
      '修订',
      match.after,
      match.match_start,
      match.match_start + replacementInput.value.length,
    );
    row.append(checkbox, timestamp, comparison);
    previewBox.append(row);
  }
}

function appendReplacementLine(parent, label, text, start, end) {
  const line = document.createElement('span');
  line.append(document.createTextNode(`${label}：`));
  if (start < 0 || end < start) {
    line.append(document.createTextNode(text));
  } else {
    line.append(document.createTextNode(text.slice(0, start)));
    const mark = document.createElement('mark');
    mark.className = 'replacement-match';
    mark.textContent = text.slice(start, end);
    line.append(mark, document.createTextNode(text.slice(end)));
  }
  parent.append(line);
}

async function applyReplacements() {
  const selected = [...previewBox.querySelectorAll('input[data-match-id]:checked')]
    .map((checkbox) => checkbox.dataset.matchId);
  if (!selected.length) {
    previewStatus.textContent = '请至少选择一处匹配。';
    return;
  }
  try {
    const result = await postJson('/api/replace/apply', {
      find: findInput.value,
      replacement: replacementInput.value,
      selected,
    });
    if (!Array.isArray(result.segments)) throw new Error('服务未返回修订后的会议记录。');
    replaceCurrentSegments(result.segments);
    const replaced = Number(result.replaced ?? selected.length);
    undoButton.disabled = replaced === 0;
    invalidateReplacementPreview();
    previewStatus.textContent = `已修正 ${replaced} 处。`;
    renderSegments();
    scheduleSearch();
    setStatus(`已修正 ${replaced} 处，时间戳和说话人信息保持原样。`);
  } catch (error) {
    setStatus(error.message || '修正失败，请重试。', true);
  }
}

async function undoReplacements() {
  try {
    const result = await postJson('/api/undo', {});
    if (!result.undone || !Array.isArray(result.segments)) {
      undoButton.disabled = true;
      setStatus('没有可撤销的修正。');
      return;
    }
    replaceCurrentSegments(result.segments);
    undoButton.disabled = true;
    invalidateReplacementPreview();
    renderSegments();
    scheduleSearch();
    setStatus('已撤销上次批量修正。');
  } catch (error) {
    setStatus(error.message || '撤销失败，请重试。', true);
  }
}

function replaceCurrentSegments(receivedSegments) {
  invalidateQuotePreview();
  selectedQuoteSegments.clear();
  segments.splice(0, segments.length, ...receivedSegments.map((segment) => ({
    start: Number(segment.start ?? 0),
    end: Number(segment.end ?? segment.start ?? 0),
    text: String(segment.text ?? ''),
    speaker: String(segment.speaker ?? ''),
    editing: false,
  })));
  mergeSpeakerNames(speakers);
  selectedSpeakerSegments.clear();
}

async function getJson(path) {
  const response = await fetch(path);
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

async function postJson(path, payload) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

async function restoreTranscript() {
  try {
    const result = await getJson('/api/transcript');
    if (!Array.isArray(result.segments)) throw new Error('已保存的会议记录格式无效。');
    audioAvailable = result.audio_available === true;
    if (audioAvailable) restoreSavedPlayer(result.meeting_name);
    speakers.splice(0, speakers.length, ...(Array.isArray(result.speakers) ? result.speakers : []));
    replaceCurrentSegments(result.segments);
    undoButton.disabled = result.can_undo !== true;
    transcriptCard.hidden = !segments.length;
    renderSegments();
  } catch (error) {
    setStatus(error.message || '读取已保存的会议记录失败。', true);
  }
}

function restoreSavedPlayer(meetingName) {
  mediaRevision += 1;
  invalidateQuotePreview();
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = null;
  const name = String(meetingName || '已保存的录音');
  const isVideo = /\.(mp4|mov|mkv|webm)$/i.test(name);
  activePlayer = isVideo ? videoPlayer : audioPlayer;
  audioPlayer.hidden = isVideo;
  videoPlayer.hidden = !isVideo;
  activePlayer.src = '/api/audio';
  activePlayer.load();
  playerCard.hidden = false;
  fileName.textContent = name;
  fileSize.textContent = '';
}

function scheduleSave() {
  transcriptRevision += 1;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    saveTimer = null;
    saveTranscript().catch((error) => setStatus(error.message || '保存失败，请重试。', true));
  }, 300);
}

function saveTranscript() {
  clearTimeout(saveTimer);
  saveTimer = null;
  const revision = transcriptRevision;
  const snapshot = segments.map(({ start, end, text, speaker }) => ({ start, end, text, speaker }));
  const request = saveQueue.catch(() => {}).then(() => postJson('/api/transcript/save', {
    segments: snapshot,
    speakers: [...speakers],
  }));
  saveQueue = request;
  return request.then(() => revision);
}

async function saveCurrentTranscript() {
  let savedRevision;
  do {
    savedRevision = await saveTranscript();
  } while (savedRevision !== transcriptRevision);
}

searchPrevious.addEventListener('click', () => moveSearchResult(-1));
searchNext.addEventListener('click', () => moveSearchResult(1));
searchResultsBox.addEventListener('click', (event) => {
  const resultButton = event.target.closest('[data-result-index]');
  if (resultButton) focusSearchResult(Number(resultButton.dataset.resultIndex));
});

document.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'f') {
    event.preventDefault();
    searchInput.focus();
  }
});

document.querySelector('#copy-all').addEventListener('click', async () => {
  const text = segments.map((segment) => {
    const speaker = segment.speaker ? `${segment.speaker}：` : '';
    return `[${formatTimestamp(segment.start)}] ${speaker}${segment.text}`;
  }).join('\n');
  await copyText(text);
  setStatus('已复制全部会议记录。');
});

document.querySelector('.export-button').addEventListener('click', exportTranscript);
async function exportTranscript() {
  if (!segments.length) {
    setStatus('当前没有可导出的会议记录。', true);
    return;
  }
  try {
    await saveCurrentTranscript();
    const response = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segments, format: exportFormat.value }),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '导出失败。');
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const download = document.createElement('a');
    download.href = url;
    download.download = `会议记录.${exportFormat.value}`;
    download.click();
    URL.revokeObjectURL(url);
    setStatus(`已导出 ${exportFormat.options[exportFormat.selectedIndex].text}。`);
  } catch (error) {
    setStatus(error.message || '导出失败，请重试。', true);
  }
}

function appendHighlightedText(parent, text, query) {
  if (!query) {
    parent.textContent = text;
    return;
  }
  const lowerText = text.toLocaleLowerCase();
  const lowerQuery = query.toLocaleLowerCase();
  let position = 0;
  let found = lowerText.indexOf(lowerQuery, position);
  while (found >= 0) {
    parent.append(document.createTextNode(text.slice(position, found)));
    const mark = document.createElement('mark');
    mark.textContent = text.slice(found, found + query.length);
    parent.append(mark);
    position = found + query.length;
    found = lowerText.indexOf(lowerQuery, position);
  }
  parent.append(document.createTextNode(text.slice(position)));
}

function parseTimestamp(value) {
  const parts = value.trim().split(':');
  if (parts.length > 3 || !parts.length) return null;
  const numbers = parts.map(Number);
  if (numbers.some((number) => !Number.isFinite(number) || number < 0)) return null;
  if (parts.length === 1) return numbers[0];
  if (parts.length === 2) return numbers[0] * 60 + numbers[1];
  return numbers[0] * 3600 + numbers[1] * 60 + numbers[2];
}

function formatTimestamp(seconds) {
  const value = Math.max(0, Math.floor(Number(seconds) || 0));
  const minutes = Math.floor(value / 60);
  const remainingSeconds = value % 60;
  return `${String(minutes).padStart(2, '0')}:${String(remainingSeconds).padStart(2, '0')}`;
}

function formatPreciseTime(seconds) {
  const value = Math.max(0, Number(seconds) || 0);
  return value.toFixed(2);
}

function formatFileSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function copyText(value) {
  try {
    await navigator.clipboard.writeText(value);
  } catch {
    const temporary = document.createElement('textarea');
    temporary.value = value;
    temporary.style.position = 'fixed';
    temporary.style.opacity = '0';
    document.body.append(temporary);
    temporary.select();
    document.execCommand('copy');
    temporary.remove();
  }
}

function setStatus(message, isError = false) {
  statusBox.textContent = message;
  statusBox.classList.toggle('error', isError);
}
