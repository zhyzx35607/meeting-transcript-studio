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
const emptySearch = document.querySelector('#empty-search');
const statusBox = document.querySelector('#status');
const exportFormat = document.querySelector('#export-format');
const segments = [];
let mediaUrl = null;
let activePlayer = audioPlayer;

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
  setStatus('正在准备录音…');
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = URL.createObjectURL(file);
  const isVideo = file.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(file.name);
  activePlayer = isVideo ? videoPlayer : audioPlayer;
  audioPlayer.hidden = isVideo;
  videoPlayer.hidden = !isVideo;
  activePlayer.src = mediaUrl;
  playerCard.hidden = false;
  fileName.textContent = file.name;
  fileSize.textContent = formatFileSize(file.size);
  transcriptCard.hidden = false;
  segments.splice(0, segments.length);
  renderSegments();

  const formData = new FormData();
  formData.append('file', file);
  setStatus('正在转写录音，请稍候…');
  try {
    const response = await fetch('/api/transcribe', { method: 'POST', body: formData });
    const result = await response.json();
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
    renderSegments();
    setStatus(`转写完成，共 ${segments.length} 段。`);
  } catch (error) {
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
    meta.append(timeField('起', segment.start, 'start'), timeField('止', segment.end, 'end'));

    const speaker = document.createElement('input');
    speaker.className = 'speaker-input';
    speaker.type = 'text';
    speaker.maxLength = 40;
    speaker.placeholder = '说话人';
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

  segmentCount.textContent = `${segments.length} 段`;
  updateSearchVisibility();
}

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
  if (field === 'text' || field === 'speaker') segment[field] = event.target.value;
  if (field === 'start' || field === 'end') {
    const parsed = parseTimestamp(event.target.value);
    if (parsed !== null) segment[field] = parsed;
  }
  if (field === 'text') updateSearchVisibility();
});

segmentList.addEventListener('change', (event) => {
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
});

segmentList.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const row = button.closest('.segment');
  const index = Number(row.dataset.index);
  const segment = segments[index];

  if (button.dataset.action === 'seek') {
    if (Number.isFinite(segment.start)) {
      activePlayer.currentTime = segment.start;
      activePlayer.play().catch(() => {});
    }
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
  segments.splice(index, 1,
    { ...current, text: firstText, end: splitTime, editing: false },
    { ...current, text: secondText, start: splitTime, editing: false },
  );
  renderSegments();
  setStatus('已拆分段落，可继续调整时间戳。');
}

searchInput.addEventListener('input', updateSearchVisibility);
function updateSearchVisibility() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  let matches = 0;
  for (const row of segmentList.querySelectorAll('.segment')) {
    const segment = segments[Number(row.dataset.index)];
    const isMatch = !query || segment.text.toLocaleLowerCase().includes(query) || segment.speaker.toLocaleLowerCase().includes(query);
    row.hidden = !isMatch;
    if (isMatch) matches += 1;
  }
  searchCount.textContent = query ? `${matches} 段` : '';
  emptySearch.hidden = !query || matches > 0;
}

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
