const fileInput = document.querySelector('#file-input');
const importCard = document.querySelector('#import-card');
const chooseFileButton = document.querySelector('#choose-file');
const replaceFileButton = document.querySelector('#replace-file');
const transcriptionProgress = document.querySelector('#transcription-progress');
const transcriptionProgressStage = document.querySelector('#transcription-progress-stage');
const transcriptionProgressMessage = document.querySelector('#transcription-progress-message');
const transcriptionProgressDetails = document.querySelector('#transcription-progress-details');
const transcriptionProgressRecovery = document.querySelector('#transcription-progress-recovery');
const retryUploadButton = document.querySelector('#retry-upload');
const playerCard = document.querySelector('#player-card');
const audioPlayer = document.querySelector('#audio-player');
const videoPlayer = document.querySelector('#video-player');
const playbackLocation = document.querySelector('#playback-location');
const playbackLocationTime = document.querySelector('#playback-location-time');
const playbackSpeaker = document.querySelector('#playback-speaker');
const playbackSpeakerName = document.querySelector('#playback-speaker-name');
const playbackLocationText = document.querySelector('#playback-location-text');
const fileName = document.querySelector('#file-name');
const fileSize = document.querySelector('#file-size');
const transcriptCard = document.querySelector('#transcript-card');
const segmentList = document.querySelector('#segment-list');
const segmentCount = document.querySelector('#segment-count');
const previousSegmentButton = document.querySelector('#previous-segment');
const segmentLoopToggle = document.querySelector('#segment-loop-toggle');
const nextSegmentButton = document.querySelector('#next-segment');
const exitSegmentLoopButton = document.querySelector('#exit-segment-loop');
const segmentLoopStatus = document.querySelector('#segment-loop-status');
const chapterList = document.querySelector('#chapter-list');
const chapterEmpty = document.querySelector('#chapter-empty');
const chapterStatus = document.querySelector('#chapter-status');
const chapterCreateForm = document.querySelector('#chapter-create-form');
const newChapterTitle = document.querySelector('#new-chapter-title');
const addChapterMarkerButton = document.querySelector('#add-chapter-marker');
const topicChapterList = document.querySelector('#topic-chapter-list');
const topicChapterEmpty = document.querySelector('#topic-chapter-empty');
const topicChapterStatus = document.querySelector('#topic-chapter-status');
const topicChapterCreateForm = document.querySelector('#topic-chapter-create-form');
const newTopicChapterTitle = document.querySelector('#new-topic-chapter-title');
const newTopicChapterStart = document.querySelector('#new-topic-chapter-start');
const newTopicChapterEnd = document.querySelector('#new-topic-chapter-end');
const saveChaptersButton = document.querySelector('#save-chapters');
const searchInput = document.querySelector('#search-input');
const searchCount = document.querySelector('#search-count');
const searchResultsBox = document.querySelector('#search-results');
const transcriptQuotePanel = document.querySelector('#transcript-quote-panel');
const transcriptQuoteCount = document.querySelector('#transcript-quote-count');
const transcriptQuotePreviewText = document.querySelector('#quote-preview');
const transcriptQuoteCopyButton = document.querySelector('#quote-copy');
const transcriptQuoteDownloadButton = document.querySelector('#quote-download');
const transcriptQuoteStatus = document.querySelector('#transcript-quote-status');
const clearSearchButton = document.querySelector('#search-clear');
const searchPrevious = document.querySelector('#search-prev');
const searchNext = document.querySelector('#search-next');
const emptySearch = document.querySelector('#empty-search');
const meetingSearchInput = document.querySelector('#meeting-search-query');
const meetingSearchSelect = document.querySelector('#meeting-search-meeting');
const meetingSearchSpeaker = document.querySelector('#meeting-search-speaker');
const meetingSearchDateFrom = document.querySelector('#meeting-search-date-from');
const meetingSearchDateTo = document.querySelector('#meeting-search-date-to');
const meetingSearchCount = document.querySelector('#meeting-search-count');
const meetingSearchStatus = document.querySelector('#meeting-search-status');
const meetingSearchResults = document.querySelector('#meeting-search-results');
const meetingSearchEmpty = document.querySelector('#meeting-search-empty');
const findInput = document.querySelector('#replace-find');
const replacementInput = document.querySelector('#replace-with');
const previewButton = document.querySelector('#preview-replacement');
const previewBox = document.querySelector('#correction-preview');
const previewStatus = document.querySelector('#replacement-status');
const correctionActions = document.querySelector('#correction-actions');
const applyButton = document.querySelector('#apply-corrections');
const cancelPreviewButton = document.querySelector('#cancel-replacement-preview');
const undoButton = document.querySelector('#undo-correction');
const statusBox = document.querySelector('#status');
const minutesName = document.querySelector('#minutes-name');
const minutesDate = document.querySelector('#minutes-date');
const minutesStartTime = document.querySelector('#minutes-start-time');
const minutesDuration = document.querySelector('#minutes-duration');
const minutesTimezone = document.querySelector('#minutes-timezone');
const minutesSummary = document.querySelector('#minutes-summary');
const minutesShowSpeakers = document.querySelector('#minutes-show-speakers');
const minutesShowTimestamps = document.querySelector('#minutes-show-timestamps');
const minutesIncludeTranscript = document.querySelector('#minutes-include-transcript');
const minutesStatus = document.querySelector('#minutes-status');
const minutesSaveButton = document.querySelector('#minutes-save');
const minutesCalendarExportButton = document.querySelector('#minutes-calendar-export');
const minutesCalendarStatus = document.querySelector('#minutes-calendar-status');
const minutesExportButton = document.querySelector('#minutes-export');
const followUpGenerateButton = document.querySelector('#follow-up-generate');
const followUpDraft = document.querySelector('#follow-up-draft');
const followUpCopyButton = document.querySelector('#follow-up-copy');
const followUpDownloadButton = document.querySelector('#follow-up-download');
const followUpStatus = document.querySelector('#follow-up-status');
const minutesPreviewName = document.querySelector('#minutes-preview-name');
const minutesPreviewDate = document.querySelector('#minutes-preview-date');
const minutesPreviewSummary = document.querySelector('#minutes-preview-summary');
const minutesPreviewTranscriptSection = document.querySelector('#minutes-preview-transcript-section');
const minutesPreviewSegments = document.querySelector('#minutes-preview-segments');
const exportFormat = document.querySelector('#export-format');
const markdownExportButton = document.querySelector('#export-markdown');
const srtExportButton = document.querySelector('#export-srt');
const vttExportButton = document.querySelector('#export-vtt');
const translationSourceLanguage = document.querySelector('#translation-source-language');
const translationLanguage = document.querySelector('#translation-language');
const translationSelectionCount = document.querySelector('#translation-selection-count');
const translationStatus = document.querySelector('#translation-status');
const translateSelectedButton = document.querySelector('#translate-selected');
const selectAllTranslationButton = document.querySelector('#select-all-for-translation');
const exportBilingualButton = document.querySelector('#export-bilingual');
const speakerFilter = document.querySelector('#speaker-filter');
const speakerExportFormat = document.querySelector('#speaker-export-format');
const speakerExportButton = document.querySelector('#speaker-export');
const speakerExportStatus = document.querySelector('#speaker-export-status');
const speakerExportStatusText = document.querySelector('#speaker-export-status-message');
const speakerExportRetryButton = document.querySelector('#speaker-export-retry');
const timeRangeStartInput = document.querySelector('#time-range-start');
const timeRangeEndInput = document.querySelector('#time-range-end');
const timeRangeExportButton = document.querySelector('#time-range-export');
const timeRangeExportStatus = document.querySelector('#time-range-export-status');
const speakerSummary = document.querySelector('#speaker-summary');
const speakerNameInput = document.querySelector('#new-speaker-name');
const addSpeakerButton = document.querySelector('#add-speaker');
const speakerList = document.querySelector('#speaker-list');
const applySpeakerRenamesButton = document.querySelector('#apply-speaker-renames');
const speakerMergeSource = document.querySelector('#speaker-merge-source');
const speakerMergeTarget = document.querySelector('#speaker-merge-target');
const previewSpeakerMergeButton = document.querySelector('#preview-speaker-merge');
const speakerMergePreview = document.querySelector('#speaker-merge-preview');
const speakerMergeStatus = document.querySelector('#speaker-merge-status');
const speakerMergeSegments = document.querySelector('#speaker-merge-segments');
const cancelSpeakerMergeButton = document.querySelector('#cancel-speaker-merge');
const confirmSpeakerMergeButton = document.querySelector('#confirm-speaker-merge');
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
const quoteTitleList = document.querySelector('#quote-title-list');
const quoteRanges = document.querySelector('#quote-ranges');
const quoteRangeList = document.querySelector('#quote-range-list');
const rangeWavStart = document.querySelector('#range-wav-start');
const rangeWavEnd = document.querySelector('#range-wav-end');
const rangeWavBeforeInput = document.querySelector('#range-wav-before');
const rangeWavAfterInput = document.querySelector('#range-wav-after');
const rangeWavPreviewButton = document.querySelector('#preview-range-wav');
const rangeZipDownloadButton = document.querySelector('#download-range-zip');
const rangeWavPreviewAudio = document.querySelector('#range-wav-preview-audio');
const rangeWavSummaryNote = document.querySelector('#range-wav-summary-note');
const rangeWavStartTime = document.querySelector('#range-wav-start-time');
const rangeWavEndTime = document.querySelector('#range-wav-end-time');
const rangeWavDuration = document.querySelector('#range-wav-duration');
const rangeWavStatus = document.querySelector('#range-wav-status');
const actionItemsSuggestButton = document.querySelector('#action-items-suggest');
const actionItemCandidatesPanel = document.querySelector('#action-item-candidates');
const actionItemCandidatesStatus = document.querySelector('#action-item-candidates-status');
const actionItemCandidatesList = document.querySelector('#action-item-candidates-list');
const actionItemCandidatesAddButton = document.querySelector('#action-item-candidates-add');
const actionItemCandidatesClearButton = document.querySelector('#action-item-candidates-clear');
const actionItemsList = document.querySelector('#action-items-list');
const actionItemsFilter = document.querySelector('#action-items-filter');
const actionItemsAssigneeFilter = document.querySelector('#action-items-assignee-filter');
const actionItemsDueDateFilter = document.querySelector('#action-items-due-date-filter');
const actionItemsCopyMarkdown = document.querySelector('#action-items-copy-markdown');
const actionItemsExportMarkdown = document.querySelector('#action-items-export-markdown');
const actionItemsExportCsv = document.querySelector('#action-items-export-csv');
const actionItemsExportIcs = document.querySelector('#action-items-export-ics');
const actionItemsExportStatus = document.querySelector('#action-items-export-status');
const decisionList = document.querySelector('#decision-list');
const segments = [];
const selectedSpeakerSegments = new Set();
const selectedQuoteSegments = new Set();
const selectedQuoteTitles = new Map();
const selectedTranslationSegments = new Set();
const speakers = [];
const speakerColors = {};
let speakerStats = null;
let speakerMergeRequestId = 0;
let speakerMergePreviewData = null;
let speakerMergeLoading = false;
let speakerMergeSaving = false;
let speakerExporting = false;
let speakerExportStatusMessage = '';
let pendingSubtitleExport = null;
let subtitleExportInProgress = false;
let subtitleExportContextVersion = 0;
let timeRangeExporting = false;
const speakerColorPalette = ['#C96F57', '#4F7C91', '#8B6EAD', '#7B8E46', '#B2783D', '#4D8A78', '#B15F82', '#6B75A8'];
let actionItems = [];
let decisions = [];
let actionItemCandidates = [];
let actionItemCandidateRevision = null;
let mediaUrl = null;
let quotePreview = null;
let rangeWavPreview = null;
let rangeWavRequestRevision = 0;
let rangeWavGenerating = false;
let rangeZipRequestRevision = 0;
let rangeZipGenerating = false;
let rangeWavMeetingLoading = false;
let activePlayer = audioPlayer;
let activePlaybackIndex = -1;
let activePlaybackRow = null;
let segmentLoopIndex = -1;
let focusedTranscriptRow = null;
let transcriptFocusTimer = null;
let transcriptSourceAnchor = null;
let searchMatches = [];
let allSearchMatches = [];
let activeSearchIndex = -1;
const transcriptSelectedQuoteSegments = new Set();
let previewMatches = [];
let replacementPreviewMeetingId = null;
let replacementPreviewSnapshot = null;
let searchRequestId = 0;
let previewRequestId = 0;
let transcriptRevision = 0;
let searchPending = false;
let searchTimer = null;
let meetingSearchTimer = null;
let meetingSearchRequestId = 0;
let meetingSelectionRequestId = 0;
let meetingSelectionPending = false;
let meetingsRequestId = 0;
let meetingSearchResultsData = [];
let activeMeetingId = null;
let applicationReadyForUrlSync = false;
let applicationInitialization = Promise.resolve();
let meetingSelectionQueue = Promise.resolve();
let saveTimer = null;
let saveQueue = Promise.resolve();
let savedTranscriptRevision = 0;
let uploadRevision = 0;
let currentTranscriptionRequestId = null;
let mediaRevision = 0;
let seekGeneration = 0;
let pendingSeekCleanup = null;
let transcriptionAbort = null;
let transcriptionStatusAbort = null;
let audioAvailable = false;
let quoteRequestRevision = 0;
let chapterMarkers = [];
let chapterLoadRevision = 0;
let chapterCreateTime = null;
let topicChapters = [];
let topicChapterLoadRevision = 0;
let chaptersDirty = false;
let minutesLoadRevision = 0;
let followUpDraftRequestId = 0;

for (const player of [audioPlayer, videoPlayer]) {
  player.addEventListener('timeupdate', () => handlePlayerTimeUpdate(player));
  player.addEventListener('seeked', () => {
    updatePlaybackLocation();
    updateSegmentLoopControls();
  });
}

previousSegmentButton.addEventListener('click', () => navigateSegment(-1));
segmentLoopToggle.addEventListener('click', () => {
  const index = currentSegmentIndex();
  if (segmentLoopIndex >= 0) stopSegmentLoop();
  else if (index >= 0) startSegmentLoop(index);
});
nextSegmentButton.addEventListener('click', () => navigateSegment(1));
exitSegmentLoopButton.addEventListener('click', stopSegmentLoop);

applicationInitialization = initializeApplication();

meetingSearchInput.addEventListener('input', scheduleMeetingSearch);
for (const filter of [
  meetingSearchSelect,
  meetingSearchSpeaker,
  meetingSearchDateFrom,
  meetingSearchDateTo,
]) {
  filter.addEventListener('change', scheduleMeetingSearch);
}
meetingSearchResults.addEventListener('click', (event) => {
  const resultButton = event.target.closest('button[data-result-index]');
  if (!resultButton) return;
  const result = meetingSearchResultsData[Number(resultButton.dataset.resultIndex)];
  if (result) openMeetingSearchResult(result);
});

for (const input of [
  minutesName,
  minutesDate,
  minutesStartTime,
  minutesDuration,
  minutesTimezone,
  minutesSummary,
]) {
  input.addEventListener('input', renderMinutesPreview);
  input.addEventListener('change', renderMinutesPreview);
}
for (const input of [minutesShowSpeakers, minutesShowTimestamps, minutesIncludeTranscript]) {
  input.addEventListener('change', renderMinutesPreview);
}
minutesSaveButton.addEventListener('click', saveMinutes);
minutesCalendarExportButton.addEventListener('click', exportMeetingCalendar);
minutesExportButton.addEventListener('click', exportMinutes);
followUpGenerateButton.addEventListener('click', generateFollowUpDraft);
followUpDraft.addEventListener('input', updateFollowUpActions);
followUpCopyButton.addEventListener('click', copyFollowUpDraft);
followUpDownloadButton.addEventListener('click', downloadFollowUpDraft);
renderMinutesPreview();
updateFollowUpActions();

chooseFileButton.addEventListener('click', () => fileInput.click());
replaceFileButton.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) loadFile(fileInput.files[0]);
  fileInput.value = '';
});
retryUploadButton.addEventListener('click', () => {
  retryTranscription();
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

function createTranscriptionRequestId() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID().replaceAll('-', '');
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return [...bytes].map((value) => value.toString(16).padStart(2, '0')).join('');
}

function setTranscriptionProgress(stage, message = '', options = {}) {
  const { state = 'active', modelName = '', modelPath = '', recovery = '', retryable = false } = options;
  transcriptionProgress.hidden = false;
  transcriptionProgress.classList.toggle('is-active', state === 'active');
  transcriptionProgress.classList.toggle('is-error', state === 'error');
  transcriptionProgress.classList.toggle('is-complete', state === 'complete');
  transcriptionProgressStage.textContent = stage;
  transcriptionProgressMessage.textContent = message;
  const details = [];
  if (modelName) details.push(`模型：${modelName}`);
  if (modelPath) details.push(`模型路径：${modelPath}`);
  transcriptionProgressDetails.textContent = details.join(' · ');
  transcriptionProgressDetails.hidden = details.length === 0;
  transcriptionProgressRecovery.textContent = recovery;
  transcriptionProgressRecovery.hidden = !recovery;
  retryUploadButton.hidden = !retryable || !currentTranscriptionRequestId;
}

function transcriptionStageLabel(stage) {
  const labels = {
    idle: '等待服务端开始处理',
    uploading: '服务端正在接收文件',
    receiving_upload: '服务端正在接收文件',
    upload_received: '文件已收到，正在准备处理',
    processing_subtitles: '正在读取字幕内容',
    preparing_model: '正在准备本地语音模型',
    loading_model: '正在准备本地语音模型',
    processing_audio: '正在处理音频',
    transcribing: '正在识别语音内容',
    complete: '服务端已完成转写',
    completed: '服务端已完成转写',
    failed: '服务端处理失败',
    error: '服务端处理失败',
  };
  return labels[stage] || `服务端阶段：${stage}`;
}

function applyTranscriptionStatus(status, revision) {
  if (revision !== uploadRevision || !status || typeof status !== 'object') return false;
  const stage = String(status.stage || 'idle');
  const isError = ['failed', 'error'].includes(stage);
  const isComplete = ['complete', 'completed', 'succeeded'].includes(stage);
  const message = String(status.message || '').trim()
    || (stage === 'idle' ? '服务端尚未报告处理阶段。' : '');
  setTranscriptionProgress(transcriptionStageLabel(stage), message, {
    state: isError ? 'error' : isComplete ? 'complete' : 'active',
    modelName: status.model_name || status.model || '',
    modelPath: status.model_path || '',
    recovery: isError
      ? status.retry_available
        ? '请按错误提示修复模型或网络问题，然后使用本任务保留的音频重试；无需重新上传。'
        : '请按错误提示修复问题；当前任务没有可重试的保留音频，请重新选择文件创建任务。'
      : '',
    retryable: isError && status.retry_available === true,
  });
  return isError || isComplete;
}

function waitForTranscriptionPoll(delay, signal) {
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', finish);
      resolve();
    };
    const timer = setTimeout(finish, delay);
    signal.addEventListener('abort', finish, { once: true });
    if (signal.aborted) finish();
  });
}

async function pollTranscriptionStatus(requestId, revision, signal, onStatus = () => {}) {
  while (!signal.aborted && revision === uploadRevision) {
    try {
      const response = await fetch(`/api/transcription/status?id=${encodeURIComponent(requestId)}`, { signal });
      if (response.ok) {
        const status = await response.json();
        if (status.request_id && status.request_id !== requestId) return;
        onStatus(status);
        if (applyTranscriptionStatus(status, revision)) return;
      }
    } catch (error) {
      if (error.name === 'AbortError') return;
    }
    await waitForTranscriptionPoll(1500, signal);
  }
}

async function loadFile(file) {
  const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
  const supportedExtensions = ['.wav', '.mp3', '.m4a', '.mp4', '.mov', '.mkv', '.flac', '.ogg', '.webm', '.aac', '.srt', '.vtt'];
  const isSubtitle = extension === '.srt' || extension === '.vtt';
  if (!supportedExtensions.includes(extension)) {
    setStatus('请选择音视频文件或 SRT、VTT 字幕文件。', true);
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
  stopSegmentLoop();
  const revision = ++uploadRevision;
  invalidateFollowUpDraft();
  resetChapterMarkerCreationTime();
  minutesLoadRevision += 1;
  chapterLoadRevision += 1;
  topicChapterLoadRevision += 1;
  chapterMarkers = [];
  topicChapters = [];
  chaptersDirty = false;
  renderChapterMarkers();
  renderTopicChapters();
  mediaRevision += 1;
  cancelPendingSeek();
  invalidateQuotePreview();
  activePlaybackRow?.classList.remove('is-playing');
  activePlaybackRow = null;
  activePlaybackIndex = -1;
  playbackLocation.hidden = true;
  playbackLocationTime.textContent = '';
  playbackSpeakerName.textContent = '';
  playbackLocationText.textContent = '';
  playbackLocation.style.removeProperty('--speaker-color');
  playbackSpeaker.style.removeProperty('--speaker-color');
  segmentList.inert = false;
  selectedQuoteSegments.clear();
  audioAvailable = false;
  invalidateRangeWavPreview();
  speakerStats = null;
  if (transcriptionAbort) transcriptionAbort.abort();
  if (transcriptionStatusAbort) transcriptionStatusAbort.abort();
  const requestId = createTranscriptionRequestId();
  currentTranscriptionRequestId = requestId;

  setStatus(isSubtitle ? '正在准备字幕…' : '正在准备录音…');
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = null;
  for (const player of [audioPlayer, videoPlayer]) {
    player.pause();
    player.removeAttribute('src');
    player.load();
  }
  const isVideo = file.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(file.name);
  activePlayer = isVideo ? videoPlayer : audioPlayer;
  audioPlayer.hidden = isVideo;
  videoPlayer.hidden = !isVideo;
  if (!isSubtitle) {
    mediaUrl = URL.createObjectURL(file);
    activePlayer.src = mediaUrl;
    activePlayer.load();
  } else {
    activePlayer = audioPlayer;
    audioPlayer.hidden = false;
    videoPlayer.hidden = true;
  }
  playerCard.hidden = isSubtitle;
  fileName.textContent = file.name;
  fileSize.textContent = formatFileSize(file.size);
  transcriptCard.hidden = false;
  segments.splice(0, segments.length);
  speakers.splice(0, speakers.length);
  Object.keys(speakerColors).forEach((name) => delete speakerColors[name]);
  selectedSpeakerSegments.clear();
  selectedTranslationSegments.clear();
  translationStatus.textContent = '';
  speakerFilter.value = 'all';
  resetTimeRange();
  invalidateReplacementPreview();
  renderSegments();

  const formData = new FormData();
  formData.append('file', file);
  setStatus(isSubtitle ? '正在读取字幕，请稍候…' : '正在转写录音，请稍候…');
  setTranscriptionProgress('正在上传文件', '正在将文件发送到本地服务。');
  await submitTranscription(requestId, revision, formData);
}

async function retryTranscription() {
  const requestId = currentTranscriptionRequestId;
  if (!requestId) return;

  const revision = uploadRevision;
  setStatus('正在重试转写…');
  setTranscriptionProgress('正在重试转写', '正在继续处理服务端保留的文件，无需重新上传。');
  await submitTranscription(requestId, revision);
}

async function submitTranscription(requestId, revision, formData = null) {
  if (transcriptionAbort) transcriptionAbort.abort();
  const requestAbort = new AbortController();
  transcriptionAbort = requestAbort;
  if (transcriptionStatusAbort) transcriptionStatusAbort.abort();
  const statusAbort = new AbortController();
  transcriptionStatusAbort = statusAbort;
  let latestTranscriptionStatus = null;
  const statusPoll = pollTranscriptionStatus(
    requestId,
    revision,
    statusAbort.signal,
    (status) => { latestTranscriptionStatus = status; },
  );
  try {
    const endpoint = formData
      ? '/api/transcribe'
      : `/api/transcription/retry?id=${encodeURIComponent(requestId)}`;
    const options = {
      method: 'POST',
      signal: requestAbort.signal,
    };
    if (formData) {
      options.body = formData;
      options.headers = { 'X-MTS-Transcription-Id': requestId };
    }
    const response = await fetch(endpoint, options);
    const result = await response.json();
    if (revision !== uploadRevision) return;
    if (!response.ok) throw new Error(result.detail || result.error || '转写失败，请检查文件格式后重试。');
    const receivedSegments = Array.isArray(result) ? result : result.segments;
    if (!Array.isArray(receivedSegments)) throw new Error('服务返回了无法识别的转写结果。');
    if (!Array.isArray(result) && typeof result.meeting_id === 'string' && result.meeting_id) {
      if (activeMeetingId !== result.meeting_id) invalidateSubtitleExportContext();
      activeMeetingId = result.meeting_id;
      syncMeetingResultUrl();
    }
    receivedSegments.forEach((segment) => segments.push({
      start: Number(segment.start ?? segment.start_time ?? 0),
      end: Number(segment.end ?? segment.end_time ?? segment.start ?? 0),
      text: String(segment.text ?? '').trim(),
      speaker: String(segment.speaker ?? ''),
      translation: String(segment.translation ?? ''),
      translation_language: String(segment.translation_language ?? ''),
      editing: false,
    }));
    audioAvailable = !Array.isArray(result) && result.audio_available === true;
    speakerStats = !Array.isArray(result) && Array.isArray(result.speaker_stats)
      ? result.speaker_stats
      : null;
    mergeSpeakerNames([]);
    undoButton.disabled = true;
    renderSegments();
    await loadMinutes();
    await refreshActionItems();
    await refreshDecisions();
    await loadTopicChapters();
    await loadChapterMarkers();
    applyTranscriptionStatus({
      request_id: requestId,
      stage: 'completed',
      message: '转写和保存已完成。',
      model: latestTranscriptionStatus?.model,
      model_path: latestTranscriptionStatus?.model_path,
    }, revision);
    setStatus(`转写完成，共 ${segments.length} 段。`);
  } catch (error) {
    if (revision !== uploadRevision || error.name === 'AbortError') return;
    if (!latestTranscriptionStatus || !['failed', 'error'].includes(latestTranscriptionStatus.stage)) {
      try {
        const statusResponse = await fetch(
          `/api/transcription/status?id=${encodeURIComponent(requestId)}`,
        );
        if (statusResponse.ok) {
          const status = await statusResponse.json();
          if (status.request_id === requestId) latestTranscriptionStatus = status;
        }
      } catch (statusError) {
        if (statusError.name === 'AbortError') return;
      }
    }
    if (revision !== uploadRevision) return;
    const failureMessage = latestTranscriptionStatus
      && ['failed', 'error'].includes(latestTranscriptionStatus.stage)
      ? latestTranscriptionStatus.message || error.message
      : error.message || '转写失败，请重试。';
    setTranscriptionProgress('转写失败', failureMessage, {
      state: 'error',
      modelName: latestTranscriptionStatus?.model_name || latestTranscriptionStatus?.model || '',
      modelPath: latestTranscriptionStatus?.model_path || '',
      recovery: latestTranscriptionStatus?.retry_available
        ? '请按错误提示修复模型或网络问题，然后使用本任务保留的音频重试；无需重新上传。'
        : '请按错误提示修复问题；当前任务没有可重试的保留音频，请重新选择文件创建任务。',
      retryable: latestTranscriptionStatus?.retry_available === true,
    });
    setStatus(failureMessage, true);
  } finally {
    statusAbort.abort();
    await statusPoll;
    if (transcriptionStatusAbort === statusAbort) transcriptionStatusAbort = null;
    if (transcriptionAbort === requestAbort) transcriptionAbort = null;
  }
}

async function loadTopicChapters() {
  const requestRevision = ++topicChapterLoadRevision;
  const meetingRevision = uploadRevision;
  topicChapterStatus.textContent = '正在读取议题章节…';
  try {
    const result = await getJson('/api/topic-chapters');
    if (requestRevision !== topicChapterLoadRevision || meetingRevision !== uploadRevision) return;
    topicChapters = (Array.isArray(result.chapters) ? result.chapters : []).map((chapter) => ({
      title: String(chapter.title ?? '').trim(),
      start: Number(chapter.start),
      end: Number(chapter.end),
    })).filter((chapter) => chapter.title && Number.isFinite(chapter.start) && Number.isFinite(chapter.end) && chapter.start < chapter.end);
    chaptersDirty = false;
    renderTopicChapters();
    topicChapterStatus.classList.remove('is-error');
    topicChapterStatus.textContent = topicChapters.length
      ? `已载入 ${topicChapters.length} 个议题章节。`
      : segments.length ? '当前没有议题章节，可手动新增。' : '转写完成后会自动整理议题章节。';
  } catch (error) {
    if (requestRevision !== topicChapterLoadRevision || meetingRevision !== uploadRevision) return;
    topicChapterStatus.textContent = error.message || '读取议题章节失败。';
    topicChapterStatus.classList.add('is-error');
  }
}

function renderTopicChapters() {
  topicChapterList.replaceChildren();
  topicChapters.forEach((chapter, index) => {
    const item = document.createElement('li');
    item.className = 'chapter-item';
    item.dataset.chapterIndex = String(index);

    const heading = document.createElement('div');
    heading.className = 'chapter-item-heading';
    const titleInput = document.createElement('input');
    titleInput.className = 'chapter-title-input';
    titleInput.type = 'text';
    titleInput.maxLength = 160;
    titleInput.value = chapter.title;
    titleInput.dataset.chapterField = 'title';
    titleInput.setAttribute('aria-label', `第 ${index + 1} 个议题章节标题`);
    heading.append(titleInput);

    const seekButton = document.createElement('button');
    seekButton.className = 'chapter-seek';
    seekButton.type = 'button';
    seekButton.dataset.chapterAction = 'seek';
    seekButton.textContent = formatChapterTimestamp(chapter.start);
    seekButton.title = '跳转到章节起点并播放';
    seekButton.setAttribute('aria-label', `跳转到第 ${index + 1} 个议题章节 ${formatChapterTimestamp(chapter.start)}`);
    heading.append(seekButton);
    item.append(heading);

    const range = document.createElement('div');
    range.className = 'chapter-range';
    for (const [field, labelText, value] of [['start', '起', chapter.start], ['end', '止', chapter.end]]) {
      const label = document.createElement('label');
      label.textContent = labelText;
      const input = document.createElement('input');
      input.type = 'number';
      input.min = '0';
      input.step = '0.1';
      input.value = value.toFixed(1);
      input.dataset.chapterField = field;
      input.setAttribute('aria-label', `第 ${index + 1} 个议题章节${labelText}时间（秒）`);
      label.append(input);
      range.append(label);
    }
    item.append(range);

    const chapterSegments = segments.filter((segment) => (
      Number(segment.start) < chapter.end
      && Number(segment.end ?? segment.start) > chapter.start
      && String(segment.text ?? '').trim()
    ));
    const transcriptRange = document.createElement('p');
    transcriptRange.className = 'topic-chapter-transcript';
    if (chapterSegments.length) {
      const excerpt = chapterSegments.slice(0, 2)
        .map((segment) => String(segment.text).trim())
        .join(' / ');
      const clippedExcerpt = excerpt.length > 150 ? `${excerpt.slice(0, 147)}…` : excerpt;
      transcriptRange.textContent = `对应 ${chapterSegments.length} 段转写：${clippedExcerpt}`;
    } else {
      transcriptRange.textContent = '此时间范围内暂无匹配转写片段。';
    }
    item.append(transcriptRange);

    const actions = document.createElement('div');
    actions.className = 'chapter-actions';
    const splitButton = document.createElement('button');
    splitButton.className = 'quiet-button';
    splitButton.type = 'button';
    splitButton.dataset.chapterAction = 'split';
    splitButton.textContent = '拆分章节';
    actions.append(splitButton);
    if (index < topicChapters.length - 1) {
      const mergeButton = document.createElement('button');
      mergeButton.className = 'quiet-button';
      mergeButton.type = 'button';
      mergeButton.dataset.chapterAction = 'merge';
      mergeButton.textContent = '合并相邻章节';
      actions.append(mergeButton);
    }
    const deleteButton = document.createElement('button');
    deleteButton.className = 'quiet-button';
    deleteButton.type = 'button';
    deleteButton.dataset.chapterAction = 'delete';
    deleteButton.textContent = '删除章节';
    deleteButton.setAttribute('aria-label', `删除第 ${index + 1} 个议题章节`);
    actions.append(deleteButton);
    item.append(actions);
    topicChapterList.append(item);
  });
  topicChapterEmpty.hidden = topicChapters.length > 0;
  topicChapterEmpty.textContent = segments.length
    ? '当前没有议题章节，可手动新增。'
    : '转写完成后会自动整理议题章节。';
  saveChaptersButton.disabled = !topicChapters.length && !chaptersDirty;
  topicChapterStatus.classList.toggle('is-dirty', chaptersDirty);
  if (chaptersDirty) topicChapterStatus.textContent = '有未保存的章节修改。';
}

function markChaptersChanged() {
  topicChapterLoadRevision += 1;
  chaptersDirty = true;
  topicChapterStatus.classList.remove('is-error');
  renderTopicChapters();
}

topicChapterList.addEventListener('input', (event) => {
  const input = event.target.closest('[data-chapter-field="title"]');
  if (!input) return;
  const item = input.closest('[data-chapter-index]');
  const chapter = topicChapters[Number(item.dataset.chapterIndex)];
  chapter.title = input.value;
  topicChapterLoadRevision += 1;
  chaptersDirty = true;
  topicChapterStatus.classList.remove('is-error');
  topicChapterStatus.classList.add('is-dirty');
  topicChapterStatus.textContent = '有未保存的章节修改。';
});

topicChapterList.addEventListener('change', (event) => {
  const input = event.target.closest('[data-chapter-field="start"], [data-chapter-field="end"]');
  if (!input) return;
  const item = input.closest('[data-chapter-index]');
  const chapter = topicChapters[Number(item.dataset.chapterIndex)];
  const value = Number(input.value);
  const field = input.dataset.chapterField;
  const start = field === 'start' ? value : chapter.start;
  const end = field === 'end' ? value : chapter.end;
  const previousChapter = topicChapters[Number(item.dataset.chapterIndex) - 1];
  const nextChapter = topicChapters[Number(item.dataset.chapterIndex) + 1];
  if (!Number.isFinite(value) || value < 0 || start >= end
    || (previousChapter && start < previousChapter.end)
    || (nextChapter && end > nextChapter.start)
    || value > chapterTimeLimit() + 0.1) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = value > chapterTimeLimit() + 0.1
      ? '章节时间不能超过录音时长。'
      : '章节时间须有效、按顺序排列且不能与相邻章节重叠。';
    input.value = chapter[field].toFixed(1);
    return;
  }
  chapter[field] = value;
  markChaptersChanged();
});

topicChapterList.addEventListener('click', (event) => {
  const button = event.target.closest('[data-chapter-action]');
  if (!button) return;
  const item = button.closest('[data-chapter-index]');
  const index = Number(item.dataset.chapterIndex);
  const chapter = topicChapters[index];
  if (button.dataset.chapterAction === 'seek') {
    focusTranscriptAt(chapter.start);
    return;
  }
  if (button.dataset.chapterAction === 'delete') {
    topicChapters.splice(index, 1);
    markChaptersChanged();
    return;
  }
  if (button.dataset.chapterAction === 'split') {
    const midpoint = Number(((chapter.start + chapter.end) / 2).toFixed(2));
    if (midpoint <= chapter.start || midpoint >= chapter.end) {
      topicChapterStatus.classList.add('is-error');
      topicChapterStatus.textContent = '章节时长太短，无法拆分。';
      return;
    }
    const continuation = { title: `${chapter.title}（续）`, start: midpoint, end: chapter.end };
    chapter.end = midpoint;
    topicChapters.splice(index + 1, 0, continuation);
    markChaptersChanged();
    return;
  }
  if (button.dataset.chapterAction === 'merge') {
    const next = topicChapters[index + 1];
    if (!next) return;
    chapter.title = [chapter.title.trim(), next.title.trim()].filter(Boolean).join(' / ');
    chapter.start = Math.min(chapter.start, next.start);
    chapter.end = Math.max(chapter.end, next.end);
    topicChapters.splice(index + 1, 1);
    markChaptersChanged();
  }
});

topicChapterCreateForm.addEventListener('submit', (event) => {
  event.preventDefault();
  const title = newTopicChapterTitle.value.trim();
  const start = Number(newTopicChapterStart.value);
  const end = Number(newTopicChapterEnd.value);
  if (!title || !Number.isFinite(start) || !Number.isFinite(end) || start < 0 || start >= end
    || end > chapterTimeLimit() + 0.1) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = !title
      ? '章节标题不能为空。'
      : end > chapterTimeLimit() + 0.1
        ? '章节时间不能超过录音时长。'
        : '请输入有效的章节起止时间。';
    return;
  }
  const overlaps = topicChapters.some((chapter) => start < chapter.end && end > chapter.start);
  if (overlaps) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = '新章节与现有章节时间重叠。';
    return;
  }
  topicChapters.push({ title, start, end });
  topicChapters.sort((left, right) => left.start - right.start);
  markChaptersChanged();
  topicChapterStatus.classList.remove('is-error');
  newTopicChapterTitle.value = '';
  newTopicChapterStart.value = '';
  newTopicChapterEnd.value = '';
  newTopicChapterTitle.focus();
});

saveChaptersButton.addEventListener('click', async () => {
  const chaptersOverlap = topicChapters.some((chapter, index) => (
    index > 0 && chapter.start < topicChapters[index - 1].end
  ));
  const invalidChapter = topicChapters.find((chapter) => !chapter.title.trim() || !Number.isFinite(chapter.start)
    || !Number.isFinite(chapter.end) || chapter.start < 0 || chapter.start >= chapter.end
    || chapter.end > chapterTimeLimit() + 0.1);
  if (chaptersOverlap) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = '章节时间须按顺序排列且不能重叠。';
    return;
  }
  if (invalidChapter) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = invalidChapter.title.trim() ? '请检查章节起止时间是否有效。' : '章节标题不能为空。';
    return;
  }
  saveChaptersButton.disabled = true;
  saveChaptersButton.textContent = '保存中…';
  topicChapterList.inert = true;
  try {
    const result = await postJson('/api/topic-chapters', {
      chapters: topicChapters.map(({ title, start, end }) => ({ title: title.trim(), start, end })),
    });
    topicChapters = result.chapters.map((chapter) => ({ title: chapter.title, start: Number(chapter.start), end: Number(chapter.end) }));
    chaptersDirty = false;
    renderTopicChapters();
    topicChapterStatus.classList.remove('is-error');
    topicChapterStatus.textContent = '议题章节已保存。';
  } catch (error) {
    topicChapterStatus.classList.add('is-error');
    topicChapterStatus.textContent = error.message || '保存议题章节失败。';
  } finally {
    topicChapterList.inert = false;
    saveChaptersButton.textContent = '保存章节';
    saveChaptersButton.disabled = !topicChapters.length && !chaptersDirty;
  }
});

async function loadChapterMarkers() {
  const requestRevision = ++chapterLoadRevision;
  const meetingRevision = uploadRevision;
  chapterStatus.textContent = '正在读取会议章节…';
  try {
    const result = await getJson('/api/chapter-markers');
    if (requestRevision !== chapterLoadRevision || meetingRevision !== uploadRevision) return;
    chapterMarkers = (Array.isArray(result.markers) ? result.markers : []).map((marker) => ({
      id: String(marker.id ?? ''),
      title: String(marker.title ?? '').trim(),
      time: Number(marker.time),
    })).filter((marker) => marker.id && marker.title && Number.isFinite(marker.time) && marker.time >= 0);
    renderChapterMarkers();
    chapterStatus.classList.remove('is-error');
    chapterStatus.textContent = chapterMarkers.length ? `已载入 ${chapterMarkers.length} 个会议章节。` : '还没有添加会议章节。';
  } catch (error) {
    if (requestRevision !== chapterLoadRevision || meetingRevision !== uploadRevision) return;
    chapterStatus.textContent = error.message || '读取会议章节失败。';
    chapterStatus.classList.add('is-error');
  }
}

function renderChapterMarkers() {
  chapterList.replaceChildren();
  chapterMarkers.forEach((marker, index) => {
    const item = document.createElement('li');
    item.className = 'chapter-item';
    item.dataset.markerId = marker.id;

    const heading = document.createElement('div');
    heading.className = 'chapter-item-heading';
    const titleInput = document.createElement('input');
    titleInput.className = 'chapter-title-input';
    titleInput.type = 'text';
    titleInput.maxLength = 160;
    titleInput.value = marker.title;
    titleInput.dataset.chapterField = 'title';
    titleInput.setAttribute('aria-label', `第 ${index + 1} 个会议章节标题`);
    heading.append(titleInput);

    const seekButton = document.createElement('button');
    seekButton.className = 'chapter-seek';
    seekButton.type = 'button';
    seekButton.dataset.chapterAction = 'seek';
    seekButton.textContent = formatChapterTimestamp(marker.time);
    seekButton.title = audioAvailable
      ? '跳转到章节起点并播放'
      : '定位到对应转写；当前会议没有可播放录音';
    seekButton.setAttribute(
      'aria-label',
      audioAvailable
        ? `跳转到第 ${index + 1} 个会议章节 ${formatChapterTimestamp(marker.time)}`
        : `定位到第 ${index + 1} 个会议章节 ${formatChapterTimestamp(marker.time)} 的转写；当前没有可播放录音`,
    );
    heading.append(seekButton);
    item.append(heading);

    const tools = document.createElement('div');
    tools.className = 'chapter-item-tools';
    const timeInput = document.createElement('input');
    timeInput.className = 'chapter-time-input';
    timeInput.type = 'number';
    timeInput.min = '0';
    timeInput.step = '0.1';
    timeInput.value = marker.time.toFixed(1);
    timeInput.dataset.chapterField = 'time';
    timeInput.setAttribute('aria-label', `第 ${index + 1} 个会议章节时间（秒）`);
    tools.append(timeInput);

    const deleteButton = document.createElement('button');
    deleteButton.className = 'chapter-delete';
    deleteButton.type = 'button';
    deleteButton.dataset.chapterAction = 'delete';
    deleteButton.textContent = '删除';
    deleteButton.setAttribute('aria-label', `删除第 ${index + 1} 个会议章节`);
    tools.append(deleteButton);
    item.append(tools);
    chapterList.append(item);
  });
  chapterEmpty.hidden = chapterMarkers.length > 0;
}

async function mutateChapterMarkers(operation, successMessage) {
  chapterList.inert = true;
  chapterCreateForm.inert = true;
  addChapterMarkerButton.disabled = true;
  try {
    const result = await operation();
    chapterMarkers = result.markers;
    renderChapterMarkers();
    chapterStatus.classList.remove('is-error');
    chapterStatus.textContent = successMessage;
  } catch (error) {
    renderChapterMarkers();
    chapterStatus.textContent = error.message || '保存会议章节失败。';
    chapterStatus.classList.add('is-error');
  } finally {
    chapterList.inert = false;
    chapterCreateForm.inert = false;
    addChapterMarkerButton.disabled = false;
  }
}

function resetChapterMarkerCreationTime() {
  chapterCreateTime = null;
  addChapterMarkerButton.textContent = '在当前播放位置添加';
}

chapterCreateForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const title = newChapterTitle.value.trim();
  if (!title) {
    chapterStatus.textContent = '章节标题不能为空。';
    chapterStatus.classList.add('is-error');
    newChapterTitle.focus();
    return;
  }
  const currentTime = Number(activePlayer?.currentTime ?? 0);
  const sourceTime = chapterCreateTime ?? currentTime;
  const time = Math.max(0, Number((Number.isFinite(sourceTime) ? sourceTime : 0).toFixed(1)));
  addChapterMarkerButton.disabled = true;
  await mutateChapterMarkers(
    () => postJson('/api/chapter-markers', { title, time }),
    `已在 ${formatChapterTimestamp(time)} 添加“${title}”。`,
  );
  if (!chapterStatus.classList.contains('is-error')) {
    resetChapterMarkerCreationTime();
    newChapterTitle.value = '';
    newChapterTitle.focus();
  }
});

chapterList.addEventListener('change', async (event) => {
  const input = event.target.closest('[data-chapter-field]');
  const item = input?.closest('.chapter-item[data-marker-id]');
  const marker = chapterMarkers.find(({ id }) => id === item?.dataset.markerId);
  if (!input || !marker) return;
  const markerUrl = `/api/chapter-markers/${encodeURIComponent(marker.id)}`;

  if (input.dataset.chapterField === 'title') {
    const title = input.value.trim();
    if (!title) {
      chapterStatus.textContent = '章节标题不能为空。';
      chapterStatus.classList.add('is-error');
      input.value = marker.title;
      return;
    }
    if (title === marker.title) return;
    await mutateChapterMarkers(
      () => patchJson(markerUrl, { title }),
      `已重命名章节为“${title}”。`,
    );
    return;
  }

  if (input.dataset.chapterField !== 'time') return;
  const time = Number(input.value);
  if (!Number.isFinite(time) || time < 0 || time > chapterTimeLimit()) {
    chapterStatus.textContent = time > chapterTimeLimit() ? '章节时间不能超过录音时长。' : '请输入有效的章节时间。';
    chapterStatus.classList.add('is-error');
    input.value = marker.time.toFixed(1);
    return;
  }
  if (time === marker.time) return;
  await mutateChapterMarkers(
    () => patchJson(markerUrl, { time }),
      `已调整章节时间至 ${formatChapterTimestamp(time)}。`,
  );
});

chapterList.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-chapter-action="delete"]');
  if (!button) return;
  const item = button.closest('.chapter-item[data-marker-id]');
  const marker = chapterMarkers.find(({ id }) => id === item?.dataset.markerId);
  if (!marker) return;
  await mutateChapterMarkers(
    () => deleteJson(`/api/chapter-markers/${encodeURIComponent(marker.id)}`),
    `已删除“${marker.title}”。`,
  );
});

function chapterTimeLimit() {
  if (Number.isFinite(activePlayer.duration)) return activePlayer.duration;
  return segments.reduce((maximum, segment) => Math.max(maximum, segment.end), 0);
}

function renderSegments() {
  segmentList.replaceChildren();
  segments.forEach((segment, index) => {
    const row = document.createElement('article');
    row.className = 'segment';
    row.classList.toggle('is-editing', Boolean(segment.editing));
    row.dataset.index = String(index);
    if (segment.speaker) {
      row.dataset.speaker = segment.speaker;
      row.style.setProperty('--speaker-color', getSpeakerColor(segment.speaker));
    }

    const seekButton = document.createElement('button');
    seekButton.className = 'segment-time';
    seekButton.type = 'button';
    seekButton.dataset.action = 'seek';
    seekButton.textContent = formatTimestamp(segment.start);
    seekButton.title = '跳转到这一段';
    row.append(seekButton);

    const content = document.createElement('div');
    content.className = 'segment-main';
    const comparison = document.createElement('div');
    comparison.className = segment.translation ? 'segment-comparison has-translation' : 'segment-comparison';
    const body = document.createElement('div');
    body.className = 'segment-body segment-source';
    const sourceLabel = document.createElement('span');
    sourceLabel.className = 'translation-column-label';
    sourceLabel.textContent = '原文';
    body.append(sourceLabel);
    if (segment.speaker) {
      const label = document.createElement('span');
      label.className = 'segment-speaker-label';
      label.textContent = segment.speaker;
      label.title = `发言人：${segment.speaker}`;
      styleSpeakerLabel(label, segment.speaker);
      body.append(label);
    }
    if (segment.editing) {
      const editor = document.createElement('textarea');
      editor.className = 'segment-editor';
      editor.value = segment.textDraft ?? segment.text;
      editor.disabled = Boolean(segment.textSaving);
      editor.dataset.field = 'text';
      editor.setAttribute('aria-label', `校对第 ${index + 1} 段文字`);
      body.append(editor);
    } else {
      const textButton = document.createElement('button');
      textButton.className = 'segment-text';
      textButton.type = 'button';
      textButton.dataset.action = 'seek';
      textButton.title = '点击跳转到录音位置';
      appendHighlightedText(
        textButton,
        segment.text,
        searchInput.value.trim(),
        transcriptSourceRange(index, segment),
      );
      body.append(textButton);
    }
    comparison.append(body);
    if (segment.translation || segment.translationEditing) {
      const translated = document.createElement('div');
      translated.className = 'segment-body segment-translation';
      const translationLabel = document.createElement('span');
      translationLabel.className = 'translation-column-label';
      translationLabel.textContent = segment.translation_language
        ? `译文 · ${translationLanguageName(segment.translation_language)}`
        : '译文';
      translated.append(translationLabel);
      if (segment.translationEditing) {
        const editor = document.createElement('textarea');
        editor.className = 'segment-editor translation-editor';
        editor.value = segment.translation;
        editor.dataset.field = 'translation';
        editor.setAttribute('aria-label', `编辑第 ${index + 1} 段译文`);
        translated.append(editor);
      } else {
        const translationText = document.createElement('p');
        translationText.className = 'segment-translation-text';
        translationText.textContent = segment.translation;
        translated.append(translationText);
      }
      comparison.append(translated);
    }
    content.append(comparison);
    if (segment.textSaveError) {
      const error = document.createElement('p');
      error.className = 'segment-save-error';
      error.textContent = segment.textSaveError;
      error.setAttribute('role', 'alert');
      content.append(error);
    }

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
    const translationSelectLabel = document.createElement('label');
    translationSelectLabel.className = 'segment-select-label translation-select-label';
    const translationCheckbox = document.createElement('input');
    translationCheckbox.type = 'checkbox';
    translationCheckbox.checked = selectedTranslationSegments.has(index);
    translationCheckbox.dataset.translationSelect = String(index);
    translationCheckbox.setAttribute('aria-label', `选择第 ${index + 1} 段用于翻译`);
    translationSelectLabel.append(translationCheckbox, document.createTextNode('翻译'));
    meta.append(translationSelectLabel);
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
    if (segment.editing) {
      const saveButton = actionButton(segment.textSaving ? '保存中…' : '保存', 'save-text');
      saveButton.disabled = Boolean(segment.textSaving);
      saveButton.classList.add('segment-action-primary');
      const cancelButton = actionButton('取消', 'cancel-text');
      const splitButton = actionButton('拆分', 'split');
      cancelButton.disabled = Boolean(segment.textSaving);
      splitButton.disabled = Boolean(segment.textSaving);
      actions.append(saveButton, cancelButton, splitButton);
    } else {
      actions.append(actionButton('校对', 'edit'));
    }
    actions.append(actionButton(segment.translationEditing ? '完成译文' : '编辑译文', 'edit-translation'));
    const addActionItemButton = actionButton('添加行动项', 'add-action-item');
    addActionItemButton.classList.add('segment-action-add');
    actions.append(addActionItemButton);
    const addDecisionButton = actionButton('添加决策', 'add-decision');
    addDecisionButton.dataset.createDecision = '';
    actions.append(addDecisionButton);
    actions.append(actionButton('添加章节', 'add-chapter-marker'));
    const loopButton = actionButton('循环本段', 'loop');
    loopButton.disabled = !audioAvailable;
    loopButton.setAttribute('aria-pressed', String(segmentLoopIndex === index));
    loopButton.title = audioAvailable ? '从本段起点播放并在本段结束时循环' : '当前会议没有可播放的录音';
    actions.append(loopButton);
    actions.append(actionButton('复制', 'copy'));
    meta.append(actions);
    content.append(meta);
    row.append(content);
    if (segment.actionDraft) row.append(renderActionItemForm(index, segment.actionDraft));
    if (segment.decisionDraft) row.append(renderDecisionForm(index, segment.decisionDraft));
    segmentList.append(row);
  });

  renderSpeakerControls();
  updateSpeakerSelectionUI();
  updateQuoteSelectionUI();
  updateRangeWavUI();
  updateTranslationSelectionUI();
  updateTimeRangeControls();
  updateSegmentLoopControls();
  updateSearchVisibility();
  renderMinutesPreview();
}

function renderMinutesPreview() {
  minutesPreviewName.textContent = minutesName.value.trim() || '未命名会议';
  minutesPreviewDate.textContent = minutesDate.value;
  if (minutesDate.value) minutesPreviewDate.setAttribute('datetime', minutesDate.value);
  else minutesPreviewDate.removeAttribute('datetime');
  minutesPreviewSummary.textContent = minutesSummary.value.trim();
  minutesPreviewTranscriptSection.hidden = !minutesIncludeTranscript.checked;
  minutesPreviewSegments.replaceChildren();
  if (!minutesIncludeTranscript.checked || !segments.length) return;

  segments.forEach((segment) => {
    const row = document.createElement('p');
    row.className = 'minutes-preview-segment';
    const metadata = [];
    if (minutesShowTimestamps.checked) metadata.push(formatTimestamp(segment.start));
    if (minutesShowSpeakers.checked && segment.speaker) metadata.push(segment.speaker);
    if (metadata.length) {
      const label = document.createElement('strong');
      label.textContent = `${metadata.join(' · ')}：`;
      row.append(label, document.createTextNode(' '));
    }
    row.append(document.createTextNode(segment.text));
    minutesPreviewSegments.append(row);
  });
}

async function loadMinutes() {
  const requestRevision = ++minutesLoadRevision;
  const meetingRevision = uploadRevision;
  try {
    const result = await getJson('/api/minutes');
    if (requestRevision !== minutesLoadRevision || meetingRevision !== uploadRevision) return;
    minutesName.value = typeof result.meeting_name === 'string' ? result.meeting_name : '';
    minutesDate.value = typeof result.meeting_date === 'string' ? result.meeting_date : '';
    minutesStartTime.value = typeof result.meeting_start_time === 'string'
      ? result.meeting_start_time
      : '';
    minutesDuration.value = Number.isInteger(result.meeting_duration_minutes)
      ? String(result.meeting_duration_minutes)
      : '';
    minutesTimezone.value = typeof result.meeting_timezone === 'string'
      ? result.meeting_timezone
      : '';
    minutesSummary.value = typeof result.summary === 'string' ? result.summary : '';
    renderMinutesPreview();
    setMinutesStatus('');
    setMinutesCalendarStatus('');
  } catch (error) {
    if (requestRevision !== minutesLoadRevision || meetingRevision !== uploadRevision) return;
    setMinutesStatus(error.message || '读取会议纪要失败。', true);
  }
}

async function saveMinutes() {
  minutesSaveButton.disabled = true;
  setMinutesStatus('正在保存会议纪要…');
  try {
    const result = await postJson('/api/minutes/save', {
      meeting_name: minutesName.value,
      meeting_date: minutesDate.value,
      meeting_start_time: minutesStartTime.value,
      meeting_duration_minutes: minutesDuration.value
        ? Number(minutesDuration.value)
        : null,
      meeting_timezone: minutesTimezone.value,
      summary: minutesSummary.value,
    });
    minutesName.value = result.meeting_name;
    minutesDate.value = result.meeting_date;
    minutesStartTime.value = typeof result.meeting_start_time === 'string'
      ? result.meeting_start_time
      : '';
    minutesDuration.value = Number.isInteger(result.meeting_duration_minutes)
      ? String(result.meeting_duration_minutes)
      : '';
    minutesTimezone.value = typeof result.meeting_timezone === 'string'
      ? result.meeting_timezone
      : '';
    minutesSummary.value = result.summary;
    renderMinutesPreview();
    setMinutesStatus('会议纪要已保存。');
    return true;
  } catch (error) {
    setMinutesStatus(error.message || '保存会议纪要失败，请重试。', true);
    return false;
  } finally {
    minutesSaveButton.disabled = false;
  }
}

async function exportMinutes() {
  if (!await saveMinutes()) return;
  minutesExportButton.disabled = true;
  setMinutesStatus('正在生成 PDF…');
  try {
    const response = await fetch(meetingRequestUrl('/api/minutes/export'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        show_speakers: minutesShowSpeakers.checked,
        show_timestamps: minutesShowTimestamps.checked,
        include_transcript: minutesIncludeTranscript.checked,
      }),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || 'PDF 导出失败。');
    }
    const name = (minutesName.value.trim() || '会议纪要').replace(/[\\/:*?"<>|]/g, '_');
    downloadUrl(URL.createObjectURL(await response.blob()), `${name}.pdf`, true);
    setMinutesStatus('PDF 已导出。');
  } catch (error) {
    setMinutesStatus(error.message || 'PDF 导出失败，请重试。', true);
  } finally {
    minutesExportButton.disabled = false;
  }
}

function setMinutesStatus(message, isError = false) {
  minutesStatus.textContent = message;
  minutesStatus.classList.toggle('is-error', isError);
}

function setMinutesCalendarStatus(message, isError = false) {
  minutesCalendarStatus.textContent = message;
  minutesCalendarStatus.classList.toggle('is-error', isError);
}

function meetingCalendarFilename(response) {
  const disposition = response.headers.get('Content-Disposition') || '';
  const encodedFilename = disposition.match(/(?:^|;)\s*filename\*\s*=\s*([^;]+)/i)?.[1];
  if (encodedFilename) {
    const encodedValue = encodedFilename.trim().replace(/^"|"$/g, '');
    const encodedParts = encodedValue.match(/^([^']*)'[^']*'(.*)$/);
    if (encodedParts?.[1].toLowerCase() === 'utf-8') {
      try {
        const filename = decodeURIComponent(encodedParts[2])
          .replace(/[\\/\u0000-\u001f\u007f]/g, '_')
          .trim();
        if (filename) return filename;
      } catch {
      }
    }
  }

  const plainFilename = disposition.match(/(?:^|;)\s*filename\s*=\s*("(?:\\.|[^"])*"|[^;]+)/i)?.[1];
  if (plainFilename) {
    const filename = plainFilename.trim().replace(/^"|"$/g, '').replace(/\\(.)/g, '$1');
    if (filename) return filename;
  }
  return '会议日历.ics';
}

async function exportMeetingCalendar() {
  minutesCalendarExportButton.disabled = true;
  setMinutesCalendarStatus('正在保存纪要并生成日历…');
  try {
    if (!await saveMinutes()) {
      setMinutesCalendarStatus(minutesStatus.textContent || '保存会议纪要失败。', true);
      return;
    }
    const response = await fetch(meetingRequestUrl('/api/meeting-calendar/export?format=ics'));
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || result.error || '日历导出失败。');
    }
    const blob = await response.blob();
    if (!blob.size) throw new Error('服务器返回了空日历文件。');
    downloadUrl(URL.createObjectURL(blob), meetingCalendarFilename(response), true);
    setMinutesCalendarStatus('日历已导出。');
  } catch (error) {
    setMinutesCalendarStatus(error.message || '日历导出失败，请重试。', true);
  } finally {
    minutesCalendarExportButton.disabled = false;
  }
}

async function generateFollowUpDraft() {
  const requestId = ++followUpDraftRequestId;
  const selectionRequestId = meetingSelectionRequestId;
  followUpGenerateButton.disabled = true;
  setFollowUpStatus(meetingSelectionPending ? '正在切换会议，切换完成后生成草稿…' : '正在生成草稿…');
  try {
    if (meetingSelectionPending) await meetingSelectionQueue;
    if (requestId !== followUpDraftRequestId
      || selectionRequestId !== meetingSelectionRequestId
      || meetingSelectionPending) return;
    const result = await getJson('/api/follow-up-draft');
    if (requestId !== followUpDraftRequestId
      || selectionRequestId !== meetingSelectionRequestId
      || meetingSelectionPending) return;
    if (typeof result.draft !== 'string') throw new Error('服务返回了无法识别的跟进草稿。');
    followUpDraft.value = result.draft;
    updateFollowUpActions();
    setFollowUpStatus('草稿已生成，可继续编辑后复制或下载。');
  } catch (error) {
    if (requestId !== followUpDraftRequestId || selectionRequestId !== meetingSelectionRequestId) return;
    setFollowUpStatus(error.message || '生成跟进草稿失败，请重试。', true);
  } finally {
    if (requestId === followUpDraftRequestId) followUpGenerateButton.disabled = false;
  }
}

async function copyFollowUpDraft() {
  const draft = followUpDraft.value;
  if (!draft.trim()) return;
  try {
    await copyText(draft);
    setFollowUpStatus('当前草稿已复制。');
  } catch (error) {
    setFollowUpStatus(error.message || '复制草稿失败，请重试。', true);
  }
}

function downloadFollowUpDraft() {
  const draft = followUpDraft.value;
  if (!draft.trim()) return;
  const name = (minutesName.value.trim() || '会议跟进草稿').replace(/[\\/:*?"<>|]/g, '_');
  const blob = new Blob([draft], { type: 'text/plain;charset=utf-8' });
  downloadUrl(URL.createObjectURL(blob), `${name}.txt`, true);
  setFollowUpStatus('当前草稿已下载为 TXT。');
}

function updateFollowUpActions() {
  const hasDraft = Boolean(followUpDraft.value.trim());
  followUpCopyButton.disabled = !hasDraft;
  followUpDownloadButton.disabled = !hasDraft;
}

function invalidateFollowUpDraft() {
  followUpDraftRequestId += 1;
  followUpDraft.value = '';
  followUpGenerateButton.disabled = false;
  updateFollowUpActions();
  setFollowUpStatus('');
}

function setFollowUpStatus(message, isError = false) {
  followUpStatus.textContent = message;
  followUpStatus.classList.toggle('is-error', isError);
}

function renderActionItemForm(index, draft) {
  const form = document.createElement('div');
  form.className = 'action-item-form';
  form.innerHTML = `
    <label>行动项内容<textarea name="text" maxlength="1000" required></textarea></label>
    <label>负责人<input name="assignee" maxlength="100" placeholder="未指定" /></label>
    <label>截止日期<input name="due_date" type="date" /></label>
    <button class="button button-dark" type="button" data-action="save-action-item">保存行动项</button>
    <button class="button button-outline" type="button" data-action="cancel-action-item">取消</button>`;
  form.querySelector('[name="text"]').value = draft.text;
  form.querySelector('[name="assignee"]').value = draft.assignee;
  form.querySelector('[name="due_date"]').value = draft.due_date;
  return form;
}

function renderDecisionForm(index, draft) {
  const form = document.createElement('div');
  form.className = 'decision-form';
  form.innerHTML = `
    <label>决策内容<input name="title" maxlength="1000" required placeholder="例如：确定下季度优先支持移动端" /></label>
    <span class="decision-form-source"></span>
    <button class="button button-dark" type="button" data-decision-create>保存决策</button>
    <button class="button button-outline" type="button" data-action="cancel-decision">取消</button>`;
  form.querySelector('[name="title"]').value = draft.title;
  form.querySelector('.decision-form-source').textContent = `依据：${draft.source_text}`;
  return form;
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
  merged.forEach((name, index) => {
    if (!speakerColors[name]) speakerColors[name] = speakerColorPalette[index % speakerColorPalette.length];
  });
}

function getSpeakerColor(name) {
  if (speakerColors[name]) return speakerColors[name];
  const index = speakers.indexOf(name);
  return speakerColorPalette[(index < 0 ? 0 : index) % speakerColorPalette.length];
}

function styleSpeakerLabel(element, name) {
  const color = getSpeakerColor(name);
  element.style.backgroundColor = color;
  element.style.color = readableTextColor(color);
}

function readableTextColor(hexColor) {
  const value = hexColor.replace('#', '');
  const luminanceOf = (color) => {
    const channels = [0, 2, 4].map((offset) => Number.parseInt(color.slice(offset, offset + 2), 16) / 255);
    return channels.map((channel) => (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4))
      .reduce((total, channel, index) => total + channel * [0.2126, 0.7152, 0.0722][index], 0);
  };
  const backgroundLuminance = luminanceOf(value);
  const darkLuminance = luminanceOf('000000');
  const contrastRatio = (first, second) => (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
  return contrastRatio(backgroundLuminance, darkLuminance) >= contrastRatio(backgroundLuminance, 1)
    ? '#000000'
    : '#ffffff';
}

function updateSegmentSpeakerLabel(row, name) {
  const body = row.querySelector('.segment-body');
  let label = row.querySelector('.segment-speaker-label');
  if (!name) {
    row.removeAttribute('data-speaker');
    row.style.removeProperty('--speaker-color');
    label?.remove();
    return;
  }

  row.dataset.speaker = name;
  row.style.setProperty('--speaker-color', getSpeakerColor(name));
  if (!label) {
    label = document.createElement('span');
    label.className = 'segment-speaker-label';
    body.prepend(label);
  }
  label.textContent = name;
  label.title = `发言人：${name}`;
  styleSpeakerLabel(label, name);
}

function restoreSpeakerColors(value) {
  Object.keys(speakerColors).forEach((name) => delete speakerColors[name]);
  if (!value || typeof value !== 'object' || Array.isArray(value)) return;
  Object.entries(value).forEach(([name, color]) => {
    if (typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color)) speakerColors[name] = color.toUpperCase();
  });
}

function setSpeakerExportStatus(message, isError = false) {
  speakerExportStatusMessage = message;
  speakerExportStatusText.textContent = message;
  speakerExportStatus.hidden = false;
  speakerExportStatus.classList.toggle('error', isError);
  setStatus(message, isError);
}

function clearSpeakerExportStatus() {
  if (pendingSubtitleExport) return;
  const previousMessage = speakerExportStatusMessage;
  speakerExportStatusMessage = '';
  speakerExportStatusText.textContent = '';
  speakerExportStatus.hidden = true;
  speakerExportStatus.classList.remove('error');
  if (previousMessage && statusBox.textContent === previousMessage) setStatus('');
}

function clearPendingSubtitleExport() {
  pendingSubtitleExport = null;
  speakerExportRetryButton.hidden = true;
  speakerExportRetryButton.disabled = false;
  if (!speakerExportStatusText.textContent) speakerExportStatus.hidden = true;
}

function setPendingSubtitleExport(request) {
  pendingSubtitleExport = request;
  speakerExportRetryButton.hidden = false;
  speakerExportStatus.hidden = false;
}

function invalidateSubtitleExportContext() {
  subtitleExportContextVersion += 1;
  clearPendingSubtitleExport();
  clearSpeakerExportStatus();
}

function readTimeRangeFilter() {
  const startText = timeRangeStartInput.value.trim();
  const endText = timeRangeEndInput.value.trim();
  if (!startText && !endText) return { range: null, error: '' };
  if (!startText || !endText) {
    return { range: null, error: '请同时填写起始和结束时间，时间范围筛选暂未生效。' };
  }
  const start = Number(startText);
  const end = Number(endText);
  const decimalPattern = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i;
  if (!decimalPattern.test(startText) || !decimalPattern.test(endText)
    || !isValidTimestamp(start) || !isValidTimestamp(end)) {
    return { range: null, error: '时间范围必须填写有限的非负秒数，当前时间范围筛选暂未生效。' };
  }
  if (start > end) {
    return { range: null, error: '起始时间不能晚于结束时间，时间范围筛选暂未生效。' };
  }
  return { range: { start, end }, error: '' };
}

function segmentMatchesTimeRange(segment, range) {
  if (!range) return true;
  return Boolean(segment)
    && isValidTimestamp(segment.start) && isValidTimestamp(segment.end)
    && segment.start <= segment.end
    && segment.start <= range.end && segment.end >= range.start;
}

function setTimeRangeExportStatus(message, isError = false) {
  timeRangeExportStatus.textContent = message;
  timeRangeExportStatus.classList.toggle('error', isError);
}

function updateTimeRangeControls(clearStatus = false) {
  const { error } = readTimeRangeFilter();
  timeRangeExportButton.disabled = timeRangeExporting || !segments.length;
  for (const input of [timeRangeStartInput, timeRangeEndInput]) {
    input.setAttribute('aria-invalid', String(Boolean(error)));
  }
  if (error) setTimeRangeExportStatus(error, true);
  else if (clearStatus) setTimeRangeExportStatus('');
}

async function exportTimeRangeTranscript() {
  const { range, error } = readTimeRangeFilter();
  if (error) {
    setTimeRangeExportStatus(error, true);
    return;
  }
  if (!range) {
    setTimeRangeExportStatus('请填写有效的起始和结束时间后再导出。', true);
    return;
  }
  if (!segmentList.querySelector('.segment:not([hidden])')) {
    setTimeRangeExportStatus(
      '指定时间范围内没有找到符合条件的转写片段，请调整时间或筛选条件后重试。',
      true,
    );
    return;
  }

  timeRangeExporting = true;
  updateTimeRangeControls();
  setTimeRangeExportStatus('正在导出时间范围 TXT…');
  try {
    await saveCurrentTranscript();
    const filterValue = speakerFilter.value || 'all';
    const speaker = filterValue.startsWith('speaker:') ? filterValue.slice(8).trim() : '';
    const query = searchInput.value.trim();
    const payload = { format: 'txt', start: range.start, end: range.end };
    if (query) payload.query = query;
    if (speaker) payload.speaker = speaker;
    if (filterValue === 'unlabeled') payload.unlabeled = true;

    const response = await fetch(meetingRequestUrl('/api/export'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || result.error || '导出时间范围失败，请重试。');
    }
    const blob = await response.blob();
    downloadUrl(URL.createObjectURL(blob), '会议记录-时间范围.txt', true);
    setTimeRangeExportStatus('已导出时间范围 TXT。');
  } catch (error) {
    setTimeRangeExportStatus(error.message || '导出时间范围失败，请重试。', true);
  } finally {
    timeRangeExporting = false;
    updateTimeRangeControls();
  }
}

function resetTimeRange() {
  timeRangeStartInput.value = '';
  timeRangeEndInput.value = '';
  updateTimeRangeControls(true);
}

function updateSpeakerExportControls(announce = false) {
  const namedSpeakers = speakers.filter((name) => typeof name === 'string' && name.trim());
  const filterValue = speakerFilter.value || 'all';
  const selectedSpeaker = filterValue.startsWith('speaker:') ? filterValue.slice(8).trim() : '';
  const query = searchInput.value.trim();
  const { range } = readTimeRangeFilter();
  const canExport = Boolean(query)
    || Boolean(range)
    || filterValue === 'unlabeled'
    || namedSpeakers.includes(selectedSpeaker);
  const formatLabel = ({
    txt: 'TXT',
    markdown: 'Markdown',
    srt: 'SRT',
    vtt: 'WebVTT',
  })[speakerExportFormat?.value] || 'TXT';
  speakerExportButton.textContent = `导出筛选结果 ${formatLabel}`;
  speakerExportButton.disabled = !canExport || speakerExporting;

  if (speakerExporting) return;

  let message = '';
  if (!canExport) message = `请输入搜索关键词或选择发言人筛选，再导出筛选结果 ${formatLabel}。`;

  if (message) {
    speakerExportStatusText.textContent = message;
    speakerExportStatus.hidden = false;
    speakerExportStatus.classList.remove('error');
    if (announce || !statusBox.textContent || statusBox.textContent === speakerExportStatusMessage) {
      setSpeakerExportStatus(message);
    }
  } else {
    clearSpeakerExportStatus();
  }
}

function renderSpeakerControls() {
  const previousFilter = speakerFilter.value || 'all';
  const previousBulkSpeaker = bulkSpeaker.value;
  const previousMergeSource = speakerMergeSource.value;
  const previousMergeTarget = speakerMergeTarget.value;
  const mergeSpeakers = [...new Set(speakers.filter((name) => typeof name === 'string' && name.trim()))];
  const renameDrafts = new Map([...speakerList.querySelectorAll('[data-original-speaker]')]
    .map((input) => [input.dataset.originalSpeaker, input.value]));
  speakerFilter.replaceChildren(
    speakerOption('all', '全部发言人'),
    speakerOption('unlabeled', '未标注'),
  );
  speakers.forEach((name) => speakerFilter.append(speakerOption(`speaker:${name}`, name)));
  speakerFilter.value = [...speakerFilter.options].some((option) => option.value === previousFilter)
    ? previousFilter
    : 'all';
  if (speakerFilter.value !== previousFilter) invalidateSubtitleExportContext();
  updateSpeakerExportControls();

  speakerList.replaceChildren();
  speakers.forEach((name) => {
    const row = document.createElement('div');
    row.className = 'speaker-name-row';
    const input = document.createElement('input');
    input.type = 'text';
    input.maxLength = 40;
    input.value = renameDrafts.get(name) ?? name;
    input.dataset.originalSpeaker = name;
    input.setAttribute('aria-label', `修改发言人姓名：${name}`);
    const colorLabel = document.createElement('label');
    colorLabel.className = 'speaker-color-control';
    colorLabel.title = `设置${name}的颜色`;
    const color = document.createElement('input');
    color.type = 'color';
    color.className = 'speaker-color-input';
    color.value = getSpeakerColor(name);
    color.dataset.speakerColor = name;
    color.setAttribute('aria-label', `设置发言人“${name}”的颜色`);
    colorLabel.append(color);
    row.append(colorLabel, input);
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

  speakerMergeSource.replaceChildren(speakerOption('', '选择发言人'));
  speakerMergeTarget.replaceChildren(speakerOption('', '选择目标发言人'));
  mergeSpeakers.forEach((name) => {
    speakerMergeSource.append(speakerOption(name, name));
    speakerMergeTarget.append(speakerOption(name, name));
  });
  if (mergeSpeakers.includes(previousMergeSource)) {
    speakerMergeSource.value = previousMergeSource;
  } else if (mergeSpeakers.length) {
    speakerMergeSource.value = mergeSpeakers[0];
  }
  if (mergeSpeakers.includes(previousMergeTarget) && previousMergeTarget !== speakerMergeSource.value) {
    speakerMergeTarget.value = previousMergeTarget;
  } else {
    speakerMergeTarget.value = mergeSpeakers.find((name) => name !== speakerMergeSource.value) || '';
  }
  updateSpeakerMergeControls();
  renderSpeakerSummary();
  updateSpeakerRenameButton();
}

function updateSpeakerMergeControls() {
  const hasDistinctSpeakers = speakers.length > 1
    && speakers.includes(speakerMergeSource.value)
    && speakers.includes(speakerMergeTarget.value)
    && speakerMergeSource.value !== speakerMergeTarget.value;
  speakerMergeSource.disabled = speakers.length < 2 || speakerMergeSaving;
  speakerMergeTarget.disabled = speakers.length < 2 || speakerMergeSaving;
  previewSpeakerMergeButton.disabled = !hasDistinctSpeakers || speakerMergeLoading || speakerMergeSaving;
  confirmSpeakerMergeButton.disabled = !speakerMergePreviewData?.preview_token || speakerMergeSaving;
  cancelSpeakerMergeButton.disabled = speakerMergeSaving;
}

function invalidateSpeakerMergePreview() {
  speakerMergeRequestId += 1;
  speakerMergePreviewData = null;
  speakerMergeLoading = false;
  speakerMergePreview.hidden = true;
  speakerMergeStatus.textContent = '';
  speakerMergeSegments.replaceChildren();
  updateSpeakerMergeControls();
}

function renderSpeakerMergeSegments(affectedSegments) {
  speakerMergeSegments.replaceChildren();
  if (!affectedSegments.length) {
    const empty = document.createElement('p');
    empty.textContent = '该发言人没有可调整的片段。';
    speakerMergeSegments.append(empty);
    return;
  }

  affectedSegments.forEach((segment) => {
    const row = document.createElement('div');
    const start = Number(segment.start);
    const timestamp = document.createElement('button');
    timestamp.className = 'segment-time speaker-merge-segment-time';
    timestamp.type = 'button';
    timestamp.textContent = formatTimestamp(start);
    timestamp.title = '跳转到这一段';
    timestamp.dataset.speakerMergeSeek = Number.isFinite(start) ? String(start) : '';
    timestamp.disabled = !Number.isFinite(start);
    const text = document.createElement('p');
    text.textContent = String(segment.text ?? '');
    row.append(timestamp, text);
    speakerMergeSegments.append(row);
  });
}

async function previewSpeakerMerge() {
  const source = speakerMergeSource.value;
  const target = speakerMergeTarget.value;
  if (!source || !target || source === target || !speakers.includes(source) || !speakers.includes(target)) return;

  const requestId = ++speakerMergeRequestId;
  speakerMergePreviewData = null;
  speakerMergeLoading = true;
  speakerMergePreview.hidden = false;
  speakerMergeStatus.textContent = '正在生成合并预览…';
  speakerMergeSegments.replaceChildren();
  updateSpeakerMergeControls();
  try {
    await saveCurrentTranscript();
    if (requestId !== speakerMergeRequestId) return;
    const result = await postJson('/api/speakers/merge/preview', { source, target });
    if (requestId !== speakerMergeRequestId) return;
    if (typeof result.preview_token !== 'string' || !result.preview_token) {
      throw new Error('服务未返回有效的合并预览。');
    }
    speakerMergePreviewData = { ...result, source, target };
    speakerMergeLoading = false;
    renderSpeakerMergeSegments(Array.isArray(result.affected_segments) ? result.affected_segments : []);
    speakerMergeStatus.textContent = `将把“${source}”合并到“${target}”，涉及 ${Number(result.count) || 0} 段，时长 ${formatDuration(Number(result.duration_seconds))}。`;
    updateSpeakerMergeControls();
  } catch (error) {
    if (requestId !== speakerMergeRequestId) return;
    speakerMergePreviewData = null;
    speakerMergeLoading = false;
    speakerMergeStatus.textContent = error.message || '生成合并预览失败，请重试。';
    speakerMergeSegments.replaceChildren();
    updateSpeakerMergeControls();
    setStatus(speakerMergeStatus.textContent, true);
  }
}

async function confirmSpeakerMerge() {
  const preview = speakerMergePreviewData;
  if (!preview?.preview_token || preview.source !== speakerMergeSource.value || preview.target !== speakerMergeTarget.value) return;

  speakerMergeRequestId += 1;
  speakerMergeSaving = true;
  speakerMergeStatus.textContent = '正在保存并合并发言人…';
  updateSpeakerMergeControls();
  try {
    await saveCurrentTranscript();
    if (speakerMergePreviewData !== preview) {
      throw new Error('会议内容已变化，请重新预览合并内容。');
    }
    const result = await postJson('/api/speakers/merge', {
      source: preview.source,
      target: preview.target,
      preview_token: preview.preview_token,
    });
    restoreSpeakerColors(result.speaker_colors);
    speakers.splice(0, speakers.length, ...(Array.isArray(result.speakers) ? result.speakers : []));
    if (Array.isArray(result.segments)) replaceCurrentSegments(result.segments);
    speakerStats = Array.isArray(result.speaker_stats) ? result.speaker_stats : null;
    invalidateReplacementPreview();
    invalidateSpeakerMergePreview();
    renderSegments();
    scheduleSearch();
    updatePlaybackLocation();
    await refreshActionItems({ refreshAssignees: true });
    await refreshDecisions();
    setStatus(`已将“${preview.source}”合并到“${preview.target}”。`);
  } catch (error) {
    speakerMergePreviewData = null;
    speakerMergeStatus.textContent = error.message || '合并发言人失败，请重新预览后重试。';
    speakerMergeSegments.replaceChildren();
    updateSpeakerMergeControls();
    setStatus(speakerMergeStatus.textContent, true);
  } finally {
    speakerMergeSaving = false;
    updateSpeakerMergeControls();
  }
}

speakerMergeSource.addEventListener('change', invalidateSpeakerMergePreview);
speakerMergeTarget.addEventListener('change', invalidateSpeakerMergePreview);
previewSpeakerMergeButton.addEventListener('click', previewSpeakerMerge);
cancelSpeakerMergeButton.addEventListener('click', invalidateSpeakerMergePreview);
confirmSpeakerMergeButton.addEventListener('click', confirmSpeakerMerge);
speakerMergeSegments.addEventListener('click', (event) => {
  const timestamp = event.target.closest('[data-speaker-merge-seek]');
  if (!timestamp || timestamp.disabled) return;
  seekTo(Number(timestamp.dataset.speakerMergeSeek));
});

function renderSpeakerSummary() {
  const entries = speakerStats || calculateSpeakerStats();
  speakerSummary.replaceChildren();
  for (const entry of entries) {
    const isUnlabeled = typeof entry.speaker !== 'string' || !entry.speaker;
    const name = isUnlabeled ? '未标注' : entry.speaker;
    const item = document.createElement('button');
    item.className = 'speaker-stat-item';
    item.type = 'button';
    item.disabled = Number(entry.count) <= 0;
    item.dataset.speakerStat = isUnlabeled ? '' : name;
    if (isUnlabeled) item.dataset.speakerStatUnlabeled = 'true';
    item.setAttribute('aria-label', `${name}，发言时长 ${formatDuration(Number(entry.duration_seconds))}，${entry.count} 轮，占总时长 ${formatShare(entry.duration_share)}，占总轮次 ${formatShare(entry.count_share)}；点击定位第一段`);
    if (!isUnlabeled) {
      const dot = document.createElement('span');
      dot.className = 'speaker-color-dot';
      dot.style.backgroundColor = getSpeakerColor(name);
      item.append(dot);
    } else {
      const dot = document.createElement('span');
      dot.className = 'speaker-color-dot';
      dot.style.backgroundColor = '#a3a79d';
      item.append(dot);
    }
    const label = document.createElement('span');
    label.className = 'speaker-stat-name';
    label.textContent = name;
    const duration = speakerStatValue(`时长 ${formatDuration(Number(entry.duration_seconds))}`);
    const turns = speakerStatValue(`轮次 ${entry.count}`);
    const durationShare = speakerStatValue(`时长占比 ${formatShare(entry.duration_share)}`);
    durationShare.classList.add('speaker-stat-share');
    const countShare = speakerStatValue(`轮次占比 ${formatShare(entry.count_share)}`);
    countShare.classList.add('speaker-stat-share');
    item.append(label, duration, turns, durationShare, countShare);
    speakerSummary.append(item);
  }
}

function calculateSpeakerStats() {
  const names = [...new Set([
    ...speakers,
    ...segments.map((segment) => String(segment.speaker ?? '').trim()).filter(Boolean),
  ])];
  const totals = new Map(names.map((name) => [name, { speaker: name, count: 0, duration_seconds: 0 }]));
  totals.set(null, { speaker: null, count: 0, duration_seconds: 0 });
  let totalCount = 0;
  let totalDuration = 0;
  for (const segment of segments) {
    const name = String(segment.speaker ?? '').trim() || null;
    const row = totals.get(name) || { speaker: name, count: 0, duration_seconds: 0 };
    const duration = Math.max(0, Number(segment.end) - Number(segment.start));
    row.count += 1;
    row.duration_seconds += Number.isFinite(duration) ? duration : 0;
    totals.set(name, row);
    totalCount += 1;
    totalDuration += Number.isFinite(duration) ? Math.max(0, duration) : 0;
  }
  return [...totals.values()].map((entry) => ({
    ...entry,
    duration_share: totalDuration ? entry.duration_seconds / totalDuration : 0,
    count_share: totalCount ? entry.count / totalCount : 0,
  }));
}

function speakerStatValue(text) {
  const value = document.createElement('span');
  value.className = 'speaker-stat-value';
  value.textContent = text;
  return value;
}

function formatShare(value) {
  const share = Number(value);
  return `${(Number.isFinite(share) ? Math.max(0, share) * 100 : 0).toFixed(1)}%`;
}

function invalidateSpeakerStats() {
  speakerStats = null;
}

speakerSummary.addEventListener('click', (event) => {
  const button = event.target.closest('.speaker-stat-item');
  if (!button) return;
  const speaker = button.dataset.speakerStatUnlabeled === 'true' ? '' : button.dataset.speakerStat;
  const index = segments.findIndex((segment) => String(segment.speaker ?? '').trim() === speaker);
  if (index < 0) return;
  resetTimeRange();
  if (speakerFilter.value !== 'all') speakerFilter.value = 'all';
  if (searchInput.value) {
    searchInput.value = '';
    scheduleSearch();
  } else {
    updateSearchVisibility();
  }
  const target = segmentList.querySelector(`[data-index="${index}"]`);
  target?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  if (target) {
    target.classList.remove('is-stat-target');
    requestAnimationFrame(() => target.classList.add('is-stat-target'));
    window.setTimeout(() => target.classList.remove('is-stat-target'), 1500);
  }
  seekTo(segments[index].start);
});

function updateSpeakerSelectionUI() {
  speakerSelectionCount.textContent = `已选择 ${selectedSpeakerSegments.size} 段`;
  applySpeakerButton.disabled = !speakers.length || !bulkSpeaker.value || !selectedSpeakerSegments.size;
}

function updateSpeakerRenameButton() {
  applySpeakerRenamesButton.disabled = ![...speakerList.querySelectorAll('[data-original-speaker]')]
    .some((input) => input.value.trim() !== input.dataset.originalSpeaker);
}

function formatDuration(seconds) {
  const safeSeconds = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const minutes = Math.floor(safeSeconds / 60);
  const remainder = safeSeconds - minutes * 60;
  return minutes ? `${minutes}分 ${remainder.toFixed(2)}秒` : `${remainder.toFixed(2)}秒`;
}

addSpeakerButton.addEventListener('click', addSpeaker);
speakerList.addEventListener('input', updateSpeakerRenameButton);
applySpeakerRenamesButton.addEventListener('click', renameSpeakers);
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
  invalidateSpeakerStats();
  speakerNameInput.value = '';
  renderSegments();
  scheduleSave();
  setStatus(`已添加发言人“${name}”。`);
}

async function renameSpeakers() {
  const inputs = [...speakerList.querySelectorAll('[data-original-speaker]')];
  const renames = inputs.map((input) => ({
    from: input.dataset.originalSpeaker,
    to: input.value.trim(),
  })).filter(({ from, to }) => from !== to);
  if (!renames.length) return;

  const changedInputs = new Map(inputs.map((input) => [input.dataset.originalSpeaker, input]));
  const finalNames = speakers.map((name) => changedInputs.get(name)?.value.trim() || name);
  if (renames.some(({ to }) => !to)) {
    const invalidInput = renames.map(({ from }) => changedInputs.get(from)).find((input) => !input.value.trim());
    setStatus('发言人姓名不能为空。', true);
    invalidInput?.focus();
    return;
  }
  if (new Set(finalNames).size !== finalNames.length) {
    const duplicatedName = finalNames.find((name, index) => finalNames.indexOf(name) !== index);
    const invalidInput = renames.map(({ from, to }) => to === duplicatedName ? changedInputs.get(from) : null).find(Boolean);
    setStatus('发言人姓名不能重复。', true);
    invalidInput?.focus();
    return;
  }

  applySpeakerRenamesButton.disabled = true;
  applySpeakerRenamesButton.textContent = '正在同步…';
  try {
    await saveCurrentTranscript();
    const result = await postJson('/api/speakers/rename', { renames });
    restoreSpeakerColors(result.speaker_colors);
    speakers.splice(0, speakers.length, ...(Array.isArray(result.speakers) ? result.speakers : finalNames));
    if (Array.isArray(result.segments)) replaceCurrentSegments(result.segments);
    speakerStats = Array.isArray(result.speaker_stats) ? result.speaker_stats : null;
    renderSegments();
    updatePlaybackLocation();
    await refreshActionItems({ refreshAssignees: true });
    await refreshDecisions();
    setStatus(`已统一更新 ${renames.length} 位发言人的姓名。`);
  } catch (error) {
    setStatus(error.message || '批量更新发言人姓名失败，请重试。', true);
  } finally {
    applySpeakerRenamesButton.textContent = '保存姓名并同步';
    updateSpeakerRenameButton();
  }
}

speakerList.addEventListener('change', (event) => {
  const colorInput = event.target.closest('[data-speaker-color]');
  if (!colorInput) return;
  const name = colorInput.dataset.speakerColor;
  speakerColors[name] = colorInput.value.toUpperCase();
  renderSegments();
  scheduleSave();
  updatePlaybackLocation();
  setStatus(`已更新“${name}”的显示颜色。`);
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
  invalidateSpeakerStats();
  selectedSpeakerSegments.clear();
  renderSegments();
  scheduleSave();
  updatePlaybackLocation();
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

segmentList.addEventListener('mousedown', (event) => {
  if (event.target.closest('[data-action="add-action-item"], [data-action="add-decision"]')) {
    event.preventDefault();
  }
});

segmentList.addEventListener('input', (event) => {
  const field = event.target.dataset.field;
  if (!field) return;
  const row = event.target.closest('.segment');
  const segment = segments[Number(row.dataset.index)];
  if (field === 'text') {
    segment.textDraft = event.target.value;
    delete segment.textSaveError;
    row.querySelector('.segment-save-error')?.remove();
    saveTranscriptDraft(segment);
    invalidateReplacementPreview();
    return;
  }
  if (field === 'translation') segment.translation = event.target.value;
  if (field === 'start' || field === 'end') {
    const parsed = parseTimestamp(event.target.value);
    if (parsed !== null) {
      segment[field] = parsed;
      invalidateSpeakerStats();
      renderSpeakerSummary();
    }
    invalidateQuotePreview();
    invalidateRangeWavPreview();
    updateQuoteSelectionUI();
    updateRangeWavUI();
  }
  invalidateReplacementPreview();
  if (field === 'translation' || segment[field] !== undefined) scheduleSave();
  if (field === 'translation') updateTranslationSelectionUI();
});

segmentList.addEventListener('change', (event) => {
  if (event.target.matches('[data-translation-select]')) {
    const index = Number(event.target.dataset.translationSelect);
    if (event.target.checked) selectedTranslationSegments.add(index);
    else selectedTranslationSegments.delete(index);
    updateTranslationSelectionUI();
    return;
  }
  if (event.target.matches('[data-quote-select]')) {
    const index = Number(event.target.dataset.quoteSelect);
    if (event.target.checked) selectedQuoteSegments.add(index);
    else {
      selectedQuoteSegments.delete(index);
      selectedQuoteTitles.delete(index);
    }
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
    invalidateSpeakerStats();
    updateSegmentSpeakerLabel(row, segment.speaker);
    invalidateReplacementPreview();
    renderSpeakerSummary();
    updateSearchVisibility();
    scheduleSave();
    updatePlaybackLocation();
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
  invalidateSpeakerStats();
  renderSpeakerSummary();
  invalidateQuotePreview();
  updateQuoteSelectionUI();
  invalidateReplacementPreview();
  scheduleSave();
});

segmentList.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-action], button[data-decision-create]');
  if (!button) return;
  const row = button.closest('.segment');
  const index = Number(row.dataset.index);
  const segment = segments[index];

  if (button.dataset.action === 'add-chapter-marker') {
    chapterCreateTime = Math.max(0, Number(Number(segment.start).toFixed(1)));
    newChapterTitle.value = '';
    addChapterMarkerButton.textContent = `在 ${formatChapterTimestamp(chapterCreateTime)} 添加章节`;
    chapterStatus.classList.remove('is-error');
    chapterStatus.textContent = `已选中 ${formatChapterTimestamp(chapterCreateTime)} 的转写段落，请输入章节标题。`;
    chapterCreateForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
    newChapterTitle.focus({ preventScroll: true });
  } else if (button.dataset.action === 'add-decision') {
    const textButton = row.querySelector('.segment-text');
    const selection = window.getSelection();
    const selectedRange = selection?.rangeCount ? selection.getRangeAt(0) : null;
    const hasSelection = selectedRange && textButton
      && textButton.contains(selectedRange.startContainer)
      && textButton.contains(selectedRange.endContainer);
    const rawSelection = hasSelection ? selectedRange.toString() : '';
    const selectedText = rawSelection.trim();
    let sourceText = segment.text.trim();
    let charStart = codePointLength(segment.text.slice(
      0, segment.text.length - segment.text.trimStart().length,
    ));
    if (selectedText && segment.text.includes(selectedText)) {
      const prefixRange = document.createRange();
      prefixRange.selectNodeContents(textButton);
      prefixRange.setEnd(selectedRange.startContainer, selectedRange.startOffset);
      const leadingWhitespace = rawSelection.length - rawSelection.trimStart().length;
      const utf16Start = prefixRange.toString().length + leadingWhitespace;
      charStart = codePointLength(segment.text.slice(0, utf16Start));
      sourceText = selectedText;
    }
    segment.decisionDraft = {
      title: '',
      source_text: sourceText,
      char_start: charStart,
      char_end: charStart + codePointLength(sourceText),
    };
    renderSegments();
    segmentList.querySelector(`[data-index="${index}"] .decision-form [name="title"]`)?.focus();
  } else if (button.dataset.action === 'add-action-item') {
    const selection = window.getSelection();
    const textButton = row.querySelector('.segment-text');
    const selectedRange = selection?.rangeCount ? selection.getRangeAt(0) : null;
    const hasSelection = selectedRange && textButton
      && textButton.contains(selectedRange.startContainer)
      && textButton.contains(selectedRange.endContainer);
    const rawSelection = hasSelection ? selectedRange.toString() : '';
    const selectedText = rawSelection.trim();
    let sourceText = segment.text.trim();
    let charStart = codePointLength(segment.text.slice(
      0, segment.text.length - segment.text.trimStart().length,
    ));
    if (selectedText && segment.text.includes(selectedText)) {
      const prefixRange = document.createRange();
      prefixRange.selectNodeContents(textButton);
      prefixRange.setEnd(selectedRange.startContainer, selectedRange.startOffset);
      const leadingWhitespace = rawSelection.length - rawSelection.trimStart().length;
      const utf16Start = prefixRange.toString().length + leadingWhitespace;
      charStart = codePointLength(segment.text.slice(0, utf16Start));
      sourceText = selectedText;
    }
    const text = selectedText && segment.text.includes(selectedText) ? selectedText : segment.text;
    segment.actionDraft = {
      text,
      source_text: sourceText,
      char_start: charStart,
      char_end: charStart + codePointLength(sourceText),
      assignee: '',
      due_date: '',
    };
    renderSegments();
    const editor = segmentList.querySelector(`[data-index="${index}"] .action-item-form [name="text"]`);
    editor?.focus();
  } else if (button.dataset.action === 'save-action-item') {
    const form = row.querySelector('.action-item-form');
    const text = form.querySelector('[name="text"]').value.trim();
    const assignee = form.querySelector('[name="assignee"]').value.trim();
    const dueDate = form.querySelector('[name="due_date"]').value;
    if (!text) {
      setStatus('请输入行动项内容。', true);
      form.querySelector('[name="text"]').focus();
      return;
    }
    try {
      await saveCurrentTranscript();
      await postJson('/api/action-items', {
        segment_index: index,
        text,
        source_text: segment.actionDraft?.source_text || segment.text,
        char_start: segment.actionDraft?.char_start ?? 0,
        char_end: segment.actionDraft?.char_end ?? codePointLength(segment.text),
        assignee,
        due_date: dueDate,
      });
      delete segment.actionDraft;
      await refreshActionItems({ refreshAssignees: true });
      renderSegments();
      setStatus('已从转写中添加行动项。');
    } catch (error) {
      setStatus(error.message || '保存行动项失败，请重试。', true);
    }
  } else if (button.dataset.action === 'cancel-action-item') {
    delete segment.actionDraft;
    renderSegments();
  } else if (button.dataset.action === 'cancel-decision') {
    delete segment.decisionDraft;
    renderSegments();
  } else if (button.matches('[data-decision-create]')) {
    const form = row.querySelector('.decision-form');
    const title = form.querySelector('[name="title"]').value.trim();
    if (!title) {
      setStatus('请输入决策内容。', true);
      form.querySelector('[name="title"]').focus();
      return;
    }
    button.disabled = true;
    try {
      await saveCurrentTranscript();
      await postJson('/api/decisions', {
        segment_index: index,
        title,
        source_text: segment.decisionDraft?.source_text || segment.text,
        char_start: segment.decisionDraft?.char_start ?? 0,
        char_end: segment.decisionDraft?.char_end ?? codePointLength(segment.text),
      });
      delete segment.decisionDraft;
      await refreshDecisions();
      renderSegments();
      setStatus('已从转写中添加决策。');
    } catch (error) {
      button.disabled = false;
      setStatus(error.message || '保存决策失败，请重试。', true);
    }
  } else if (button.dataset.action === 'seek') {
    seekTo(segment.start);
  } else if (button.dataset.action === 'loop') {
    if (segmentLoopIndex === index) stopSegmentLoop();
    else startSegmentLoop(index);
  } else if (button.dataset.action === 'edit') {
    if (segment.textDraft === undefined) segment.textDraft = segment.text;
    delete segment.textSaveError;
    segment.editing = true;
    renderSegments();
    const editor = segmentList.querySelector(`[data-index="${index}"] .segment-editor`);
    editor?.focus();
  } else if (button.dataset.action === 'save-text') {
    if (segment.textSaving) return;
    const text = segment.textDraft ?? segment.text;
    if (text === segment.text) {
      segment.editing = false;
      delete segment.textDraft;
      removeTranscriptDraft(index);
      delete segment.textSaveError;
      renderSegments();
      return;
    }
    segment.textSaving = true;
    delete segment.textSaveError;
    renderSegments();
    try {
      await saveTranscriptText(segment, text);
      segment.editing = false;
      segment.textSaving = false;
      delete segment.textDraft;
      delete segment.textSaveError;
      invalidateQuotePreview();
      invalidateReplacementPreview();
      updateSearchVisibility();
      scheduleSearch();
      renderSegments();
      setStatus('段落文字已保存。');
    } catch (error) {
      segment.textSaving = false;
      segment.textSaveError = error.message || '保存失败，请重试。';
      renderSegments();
      segmentList.querySelector(`[data-index="${segments.indexOf(segment)}"] .segment-editor`)?.focus();
      setStatus(segment.textSaveError, true);
    }
  } else if (button.dataset.action === 'cancel-text') {
    if (segment.textSaving) return;
    segment.editing = false;
    delete segment.textDraft;
    removeTranscriptDraft(index);
    delete segment.textSaveError;
    renderSegments();
  } else if (button.dataset.action === 'edit-translation') {
    segment.translationEditing = !segment.translationEditing;
    renderSegments();
    if (segment.translationEditing) {
      const editor = segmentList.querySelector(`[data-index="${index}"] .translation-editor`);
      editor?.focus();
    } else {
      scheduleSave();
    }
  } else if (button.dataset.action === 'split') {
    await splitSegment(index, row.querySelector('.segment-editor'));
  } else if (button.dataset.action === 'copy') {
    try {
      await copyText(segment.text);
      setStatus('已复制这一段。');
    } catch (error) {
      setStatus(error.message || '复制这一段失败，请重试。', true);
    }
  }
});

for (const filter of [actionItemsFilter, actionItemsAssigneeFilter, actionItemsDueDateFilter]) {
  filter.addEventListener('change', () => refreshActionItems());
}
actionItemsSuggestButton.addEventListener('click', generateActionItemCandidates);
actionItemCandidatesAddButton.addEventListener('click', addSelectedActionItemCandidates);
actionItemCandidatesClearButton.addEventListener('click', () => {
  actionItemCandidates = [];
  actionItemCandidateRevision = null;
  actionItemCandidatesPanel.hidden = true;
  actionItemCandidatesList.replaceChildren();
  actionItemsSuggestButton.disabled = false;
});
actionItemCandidatesList.addEventListener('click', (event) => {
  const sourceButton = event.target.closest('[data-action-item-candidate-seek]');
  if (!sourceButton) return;
  const candidate = actionItemCandidates.find(
    ({ candidate_index }) => String(candidate_index) === sourceButton.dataset.actionItemCandidateSeek,
  );
  if (!candidate) return;
  if (actionItemCandidateRevision !== transcriptRevision) {
    actionItemCandidatesStatus.textContent = '转写已更改，请清除候选并重新生成，以保持原文位置准确。';
    return;
  }
  const segment = segments[candidate.segment_index];
  if (!segment) return;
  focusTranscriptSource(candidate.segment_index, candidate);
  seekTo(segment.start);
});
actionItemsCopyMarkdown.addEventListener('click', copyActionItemsMarkdown);
for (const [link, format] of [[actionItemsExportMarkdown, 'markdown'], [actionItemsExportCsv, 'csv']]) {
  link.addEventListener('click', () => {
    link.href = actionItemsExportUrl(format);
  });
}
actionItemsExportIcs.addEventListener('click', (event) => {
  event.preventDefault();
  exportActionItemsIcs();
});
actionItemsList.addEventListener('click', async (event) => {
  const sourceButton = event.target.closest('[data-action-item-seek]');
  if (sourceButton) {
    const item = actionItems.find(({ id }) => String(id) === sourceButton.dataset.actionItemSeek);
    if (!item) return;
    focusTranscriptSource(item.segment_index, item);
    seekTo(item.start);
    return;
  }
  const saveButton = event.target.closest('[data-action-item-save]');
  if (saveButton) {
    const row = saveButton.closest('.action-item');
    const payload = {
      text: row.querySelector('[name="text"]').value.trim(),
      assignee: row.querySelector('[name="assignee"]').value.trim(),
      due_date: row.querySelector('[name="due_date"]').value,
    };
    if (!payload.text) {
      setStatus('请输入行动项内容。', true);
      row.querySelector('[name="text"]').focus();
      return;
    }
    try {
      await patchJson(`/api/action-items/${encodeURIComponent(row.dataset.itemId)}`, payload);
      await refreshActionItems({ refreshAssignees: true });
      setStatus('行动项已更新。');
    } catch (error) {
      setStatus(error.message || '更新行动项失败，请重试。', true);
    }
    return;
  }
  const deleteButton = event.target.closest('[data-action-item-delete]');
  if (deleteButton) {
    const row = deleteButton.closest('.action-item');
    try {
      await deleteJson(`/api/action-items/${encodeURIComponent(row.dataset.itemId)}`);
      await refreshActionItems({ refreshAssignees: true });
      setStatus('行动项已删除。');
    } catch (error) {
      setStatus(error.message || '删除行动项失败，请重试。', true);
    }
  }
});
actionItemsList.addEventListener('change', async (event) => {
  if (!event.target.matches('[data-action-item-status]')) return;
  const row = event.target.closest('.action-item');
  try {
    await patchJson(`/api/action-items/${encodeURIComponent(row.dataset.itemId)}`, {
      status: event.target.checked ? 'done' : 'open',
    });
    await refreshActionItems();
  } catch (error) {
    event.target.checked = !event.target.checked;
    setStatus(error.message || '更新行动项状态失败，请重试。', true);
  }
});

async function generateActionItemCandidates() {
  if (actionItemCandidates.length) {
    setStatus('请先添加或清除当前候选，再重新生成。', true);
    return;
  }
  if (!segments.length) {
    setStatus('请先导入并转写会议音频。', true);
    return;
  }

  actionItemsSuggestButton.disabled = true;
  actionItemsSuggestButton.textContent = '正在生成…';
  try {
    await saveCurrentTranscript();
    const requestedRevision = transcriptRevision;
    const { candidates } = await postJson('/api/action-items/suggest', {});
    if (requestedRevision !== transcriptRevision) {
      throw new Error('转写已更改，请重新生成行动项候选。');
    }
    actionItemCandidates = (Array.isArray(candidates) ? candidates : []).map(
      (candidate, candidate_index) => ({ ...candidate, candidate_index }),
    );
    actionItemCandidateRevision = requestedRevision;
    actionItemCandidatesPanel.hidden = false;
    actionItemCandidatesStatus.textContent = actionItemCandidates.length
      ? `已生成 ${actionItemCandidates.length} 条候选，请核对后添加。`
      : '没有发现明确的待办表述。你可以从某段转写旁手动添加。';
    renderActionItemCandidates();
    setStatus(actionItemCandidates.length
      ? `已生成 ${actionItemCandidates.length} 条行动项候选。`
      : '没有发现明确的行动项候选。');
  } catch (error) {
    setStatus(error.message || '生成行动项候选失败，请重试。', true);
  } finally {
    actionItemsSuggestButton.disabled = actionItemCandidates.length > 0;
    actionItemsSuggestButton.textContent = '从转写生成候选';
  }
}

function readActionItemCandidateInputs() {
  for (const card of actionItemCandidatesList.querySelectorAll('[data-candidate-index]')) {
    const candidate = actionItemCandidates.find(
      ({ candidate_index }) => candidate_index === Number(card.dataset.candidateIndex),
    );
    if (!candidate) continue;
    candidate.selected = card.querySelector('[data-candidate-selected]').checked;
    candidate.text = card.querySelector('[name="text"]').value.trim();
    candidate.assignee = card.querySelector('[name="assignee"]').value.trim();
    candidate.due_date = card.querySelector('[name="due_date"]').value;
  }
}

async function addSelectedActionItemCandidates() {
  readActionItemCandidateInputs();
  const selected = actionItemCandidates.filter(({ selected }) => selected);
  if (!selected.length) {
    actionItemCandidatesStatus.textContent = '请先勾选要添加的候选。';
    return;
  }
  if (actionItemCandidateRevision !== transcriptRevision) {
    actionItemCandidatesStatus.textContent = '转写已更改，请清除候选并重新生成，以保持原文位置准确。';
    return;
  }
  const invalidCandidate = selected.find(({ text, assignee }) => (
    !text || text.length > 1000 || assignee.length > 100
  ));
  if (invalidCandidate) {
    actionItemCandidatesStatus.textContent = '请填写行动项内容，并确保内容不超过 1000 字、负责人不超过 100 字。';
    return;
  }

  actionItemCandidatesAddButton.disabled = true;
  actionItemCandidatesClearButton.disabled = true;
  let added = 0;
  const addedCandidateIndexes = new Set();
  try {
    await saveCurrentTranscript();
    if (actionItemCandidateRevision !== transcriptRevision) {
      throw new Error('转写已更改，请清除候选并重新生成，以保持原文位置准确。');
    }
    for (const candidate of selected) {
      if (actionItemCandidateRevision !== transcriptRevision) {
        throw new Error('转写已更改，请清除候选并重新生成，以保持原文位置准确。');
      }
      await postJson('/api/action-items', {
        segment_index: candidate.segment_index,
        text: candidate.text,
        source_text: candidate.source_text,
        char_start: candidate.char_start,
        char_end: candidate.char_end,
        assignee: candidate.assignee,
        due_date: candidate.due_date,
      });
      added += 1;
      addedCandidateIndexes.add(candidate.candidate_index);
      if (actionItemCandidateRevision !== transcriptRevision) {
        throw new Error('转写已更改，已停止添加剩余候选。请清除候选并重新生成，以保持原文位置准确。');
      }
    }
    actionItemCandidates = actionItemCandidates.filter(
      ({ candidate_index }) => !addedCandidateIndexes.has(candidate_index),
    );
    if (!actionItemCandidates.length) {
      actionItemCandidatesPanel.hidden = true;
      actionItemCandidateRevision = null;
    } else {
      renderActionItemCandidates();
    }
    await refreshActionItems({ refreshAssignees: true });
    setStatus(`已添加 ${added} 条行动项。`);
  } catch (error) {
    actionItemCandidates = actionItemCandidates.filter(
      ({ candidate_index }) => !addedCandidateIndexes.has(candidate_index),
    );
    if (!actionItemCandidates.length) {
      actionItemCandidatesPanel.hidden = true;
      actionItemCandidateRevision = null;
    } else {
      actionItemCandidatesStatus.textContent = `已添加 ${added} 条，剩余候选仍可编辑。${error.message || '保存失败，请重试。'}`;
      renderActionItemCandidates();
    }
    await refreshActionItems({ refreshAssignees: true });
    setStatus(error.message || `已添加 ${added} 条，其余候选保存失败。`, true);
  } finally {
    actionItemCandidatesAddButton.disabled = false;
    actionItemCandidatesClearButton.disabled = false;
    actionItemsSuggestButton.disabled = actionItemCandidates.length > 0;
  }
}

function renderActionItemCandidates() {
  actionItemCandidatesList.replaceChildren();
  actionItemsSuggestButton.disabled = actionItemCandidates.length > 0;
  actionItemCandidatesAddButton.disabled = !actionItemCandidates.length;
  actionItemCandidatesClearButton.disabled = !actionItemCandidates.length;
  if (!actionItemCandidates.length) {
    const empty = document.createElement('p');
    empty.className = 'action-item-empty';
    empty.textContent = '没有待确认的候选。';
    actionItemCandidatesList.append(empty);
    return;
  }

  for (const candidate of actionItemCandidates) {
    const card = document.createElement('article');
    card.className = 'action-item-candidate';
    card.dataset.candidateIndex = String(candidate.candidate_index);

    const source = document.createElement('div');
    source.className = 'action-item-candidate-source';
    const selectLabel = document.createElement('label');
    const selected = document.createElement('input');
    selected.type = 'checkbox';
    selected.checked = candidate.selected !== false;
    selected.dataset.candidateSelected = '';
    selectLabel.append(selected, document.createTextNode('添加'));
    const sourceButton = document.createElement('button');
    sourceButton.type = 'button';
    sourceButton.dataset.actionItemCandidateSeek = String(candidate.candidate_index);
    const sourceSegment = segments[candidate.segment_index];
    const location = sourceSegment
      ? [sourceSegment.speaker, formatTimestamp(sourceSegment.start)].filter(Boolean).join(' · ')
      : '';
    sourceButton.textContent = `${location ? `${location} · ` : ''}原文：${candidate.source_text}`;
    source.append(selectLabel, sourceButton);

    const editor = document.createElement('div');
    editor.className = 'action-item-candidate-editor';
    const taskLabel = document.createElement('label');
    taskLabel.textContent = '行动项内容';
    const taskText = document.createElement('textarea');
    taskText.name = 'text';
    taskText.maxLength = 1000;
    taskText.value = candidate.text || '';
    taskLabel.append(taskText);
    const ownerLabel = document.createElement('label');
    ownerLabel.textContent = '负责人';
    const owner = document.createElement('input');
    owner.name = 'assignee';
    owner.maxLength = 100;
    owner.placeholder = '未指定';
    owner.value = candidate.assignee || '';
    ownerLabel.append(owner);
    const dueDateLabel = document.createElement('label');
    dueDateLabel.textContent = candidate.due_date ? '截止日期' : '截止日期（未指定）';
    const dueDate = document.createElement('input');
    dueDate.type = 'date';
    dueDate.name = 'due_date';
    dueDate.value = candidate.due_date || '';
    dueDate.addEventListener('input', () => {
      dueDateLabel.firstChild.textContent = dueDate.value ? '截止日期' : '截止日期（未指定）';
    });
    dueDateLabel.append(dueDate);
    editor.append(taskLabel, ownerLabel, dueDateLabel);
    card.append(source, editor);
    actionItemCandidatesList.append(card);
  }
}

async function refreshActionItems({ refreshAssignees = false } = {}) {
  try {
    if (refreshAssignees) {
      const { items: allItems } = await getJson('/api/action-items?status=all');
      const selected = actionItemsAssigneeFilter.value;
      const assignees = [...new Set((Array.isArray(allItems) ? allItems : [])
        .map(({ assignee }) => String(assignee || '').trim())
        .filter(Boolean))].sort((left, right) => left.localeCompare(right, 'zh-CN'));
      actionItemsAssigneeFilter.replaceChildren(
        speakerOption('all', '全部负责人'),
        speakerOption('', '未指定'),
        ...assignees.map((assignee) => speakerOption(assignee, assignee)),
      );
      if (selected !== 'all' && selected !== '' && !assignees.includes(selected)) {
        actionItemsAssigneeFilter.value = 'all';
      } else {
        actionItemsAssigneeFilter.value = selected;
      }
    }
    const query = new URLSearchParams({
      status: actionItemsFilter.value || 'all',
      assignee: actionItemsAssigneeFilter.value,
    });
    if (actionItemsDueDateFilter.value) query.set('due_date', actionItemsDueDateFilter.value);
    const { items } = await getJson(`/api/action-items?${query}`);
    actionItems = Array.isArray(items) ? items : [];
    updateActionItemExportLinks();
    renderActionItems();
  } catch (error) {
    actionItemsList.replaceChildren();
    const empty = document.createElement('p');
    empty.className = 'action-item-empty';
    empty.textContent = '行动项读取失败，请刷新页面重试。';
    actionItemsList.append(empty);
    setStatus(error.message || '读取行动项失败。', true);
  }
}

async function refreshDecisions() {
  try {
    const { decisions: records } = await getJson('/api/decisions');
    decisions = Array.isArray(records) ? records : [];
    renderDecisions();
  } catch (error) {
    decisions = [];
    renderDecisions('决策读取失败，请刷新页面重试。');
    setStatus(error.message || '读取决策失败。', true);
  }
}

function renderDecisions(errorMessage = '') {
  decisionList.replaceChildren();
  if (!decisions.length) {
    const empty = document.createElement('p');
    empty.className = 'decision-empty';
    empty.textContent = errorMessage || '还没有决策，从已拍板事项对应的转写片段旁添加一条。';
    decisionList.append(empty);
    return;
  }

  for (const decision of decisions) {
    const row = document.createElement('article');
    row.className = 'decision-item';
    row.dataset.decisionId = String(decision.id);

    const editor = document.createElement('div');
    editor.className = 'decision-editor';
    const title = document.createElement('input');
    title.type = 'text';
    title.name = 'title';
    title.maxLength = 1000;
    title.value = decision.title || '';
    title.dataset.decisionTitle = '';
    title.setAttribute('aria-label', '决策内容');
    editor.append(title);
    const save = document.createElement('button');
    save.type = 'button';
    save.className = 'button button-outline';
    save.dataset.decisionSave = '';
    save.textContent = '保存修改';
    editor.append(save);

    const details = document.createElement('div');
    details.className = 'decision-source';
    const sourceButton = document.createElement('button');
    sourceButton.type = 'button';
    sourceButton.dataset.decisionSeek = '';
    const location = [decision.speaker, formatTimestamp(decision.start)].filter(Boolean).join(' · ');
    sourceButton.textContent = `${location ? `${location} · ` : ''}原文：${decision.source_text || decision.segment_text || ''}`;
    sourceButton.title = '跳转到原声位置';
    details.append(sourceButton);
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'button button-outline decision-delete';
    remove.dataset.decisionDelete = '';
    remove.textContent = '删除';
    remove.setAttribute('aria-label', `删除决策：${decision.title || ''}`);
    details.append(remove);
    row.append(editor, details);
    decisionList.append(row);
  }
}

decisionList.addEventListener('click', async (event) => {
  const button = event.target.closest('button');
  if (!button) return;
  const row = button.closest('[data-decision-id]');
  if (!row) return;
  const decision = decisions.find((item) => String(item.id) === row.dataset.decisionId);
  if (!decision) return;

  if (button.matches('[data-decision-seek]')) {
    seekTo(decision.start);
  } else if (button.matches('[data-decision-save]')) {
    const title = row.querySelector('[data-decision-title]').value.trim();
    if (!title) {
      setStatus('请输入决策内容。', true);
      row.querySelector('[data-decision-title]').focus();
      return;
    }
    button.disabled = true;
    try {
      await patchJson(`/api/decisions/${encodeURIComponent(decision.id)}`, { title });
      await refreshDecisions();
      setStatus('已保存决策修改。');
    } catch (error) {
      button.disabled = false;
      setStatus(error.message || '保存决策修改失败，请重试。', true);
    }
  } else if (button.matches('[data-decision-delete]')) {
    button.disabled = true;
    try {
      await deleteJson(`/api/decisions/${encodeURIComponent(decision.id)}`);
      await refreshDecisions();
      setStatus('已删除决策。');
    } catch (error) {
      button.disabled = false;
      setStatus(error.message || '删除决策失败，请重试。', true);
    }
  }
});

function renderActionItems() {
  actionItemsList.replaceChildren();
  if (!actionItems.length) {
    const empty = document.createElement('p');
    empty.className = 'action-item-empty';
    empty.textContent = !segments.length ? '尚无转录内容，请先导入会议音频或字幕。'
      : actionItemsFilter.value === 'done' ? '还没有已完成的行动项。'
      : actionItemsFilter.value === 'open' ? '没有未完成的行动项。'
        : actionItemsAssigneeFilter.value !== 'all' || actionItemsDueDateFilter.value
          ? '没有符合筛选条件的行动项。' : '还没有行动项，从某段转写旁添加一条吧。';
    actionItemsList.append(empty);
    return;
  }

  for (const item of actionItems) {
    const row = document.createElement('article');
    row.className = `action-item${item.status === 'done' ? ' is-done' : ''}`;
    row.dataset.itemId = String(item.id);

    const source = document.createElement('div');
    source.className = 'action-item-source';
    const location = [item.speaker, formatTimestamp(item.start)].filter(Boolean).join(' · ');
    const sourceButton = document.createElement('button');
    sourceButton.type = 'button';
    sourceButton.dataset.actionItemSeek = String(item.id);
    sourceButton.textContent = `${location ? `${location} · ` : ''}原文：${item.source_text || item.text}`;
    source.append(sourceButton);

    const editor = document.createElement('div');
    editor.className = 'action-item-editor';
    const taskLabel = document.createElement('label');
    taskLabel.textContent = '行动项内容';
    const taskText = document.createElement('textarea');
    taskText.name = 'text';
    taskText.maxLength = 1000;
    taskText.value = item.text || '';
    taskLabel.append(taskText);
    const ownerLabel = document.createElement('label');
    ownerLabel.textContent = '负责人';
    const owner = document.createElement('input');
    owner.name = 'assignee';
    owner.maxLength = 100;
    owner.placeholder = '未指定';
    owner.value = item.assignee || '';
    ownerLabel.append(owner);
    const dateLabel = document.createElement('label');
    dateLabel.textContent = item.due_date ? '截止日期' : '截止日期（未指定）';
    const dueDate = document.createElement('input');
    dueDate.type = 'date';
    dueDate.name = 'due_date';
    dueDate.value = item.due_date || '';
    dueDate.addEventListener('input', () => {
      dateLabel.firstChild.textContent = dueDate.value ? '截止日期' : '截止日期（未指定）';
    });
    dateLabel.append(dueDate);
    const save = document.createElement('button');
    save.type = 'button';
    save.className = 'button button-outline';
    save.dataset.actionItemSave = '';
    save.textContent = '保存修改';
    editor.append(taskLabel, ownerLabel, dateLabel, save);

    const footer = document.createElement('div');
    footer.className = 'action-item-footer';
    const doneLabel = document.createElement('label');
    doneLabel.className = 'action-item-done';
    const done = document.createElement('input');
    done.type = 'checkbox';
    done.checked = item.status === 'done';
    done.dataset.actionItemStatus = '';
    doneLabel.append(done, document.createTextNode('已完成'));
    footer.append(doneLabel);
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'button button-outline action-item-delete';
    remove.dataset.actionItemDelete = '';
    remove.textContent = '删除';
    remove.setAttribute('aria-label', `删除行动项：${item.text || ''}`);
    footer.append(remove);
    row.append(source, editor, footer);
    actionItemsList.append(row);
  }
}

function actionItemsExportUrl(format) {
  const query = new URLSearchParams({
    format,
    status: actionItemsFilter.value || 'all',
    assignee: actionItemsAssigneeFilter.value,
  });
  if (actionItemsDueDateFilter.value) query.set('due_date', actionItemsDueDateFilter.value);
  return meetingRequestUrl(`/api/action-items/export?${query}`);
}

function updateActionItemExportLinks() {
  actionItemsExportMarkdown.href = actionItemsExportUrl('markdown');
  actionItemsExportCsv.href = actionItemsExportUrl('csv');
  actionItemsExportIcs.href = actionItemsExportUrl('ics');
}

async function copyActionItemsMarkdown() {
  const selectionRequestId = meetingSelectionRequestId;
  actionItemsCopyMarkdown.disabled = true;
  actionItemsExportStatus.hidden = false;
  actionItemsExportStatus.textContent = '正在复制行动项…';
  try {
    if (meetingSelectionPending) await meetingSelectionQueue;
    if (selectionRequestId !== meetingSelectionRequestId || meetingSelectionPending) {
      throw new Error('会议已切换，请重新复制行动项。');
    }
    const response = await fetch(actionItemsExportUrl('markdown'));
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '复制行动项失败。');
    }
    const markdown = await response.text();
    if (selectionRequestId !== meetingSelectionRequestId || meetingSelectionPending) {
      throw new Error('会议已切换，请重新复制行动项。');
    }
    await copyText(markdown);
    actionItemsExportStatus.textContent = '当前筛选的行动项已复制为 Markdown。';
  } catch (error) {
    actionItemsExportStatus.textContent = error.message || '复制行动项失败，请重试。';
  } finally {
    actionItemsCopyMarkdown.disabled = false;
  }
}

async function exportActionItemsIcs() {
  actionItemsExportIcs.disabled = true;
  actionItemsExportStatus.hidden = false;
  actionItemsExportStatus.textContent = '正在导出日历…';
  try {
    const response = await fetch(actionItemsExportUrl('ics'));
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '日历导出失败。');
    }
    const exportedCount = Number(response.headers.get('X-MTS-ICS-Exported-Count'));
    const skippedCount = Number(response.headers.get('X-MTS-ICS-Skipped-Count'));
    const url = URL.createObjectURL(await response.blob());
    downloadUrl(url, '会议行动项.ics', true);
    actionItemsExportStatus.textContent = `已导出 ${exportedCount} 项日历行动项，${skippedCount} 项因缺少有效截止日期而跳过。`;
  } catch (error) {
    actionItemsExportStatus.textContent = error.message || '日历导出失败，请重试。';
  } finally {
    actionItemsExportIcs.disabled = false;
  }
}

function selectedQuoteRange() {
  const selected = [...selectedQuoteSegments].filter((index) => segments[index]);
  return selected.length ? { selected } : null;
}

function readQuoteRanges(response) {
  const header = response.headers.get('X-Audio-Quote-Ranges');
  if (!header) throw new Error('服务端未返回音频摘录边界。');
  let ranges;
  try {
    ranges = JSON.parse(header);
  } catch {
    throw new Error('服务端返回的音频摘录边界无效。');
  }
  if (!Array.isArray(ranges) || ranges.some((range) => (
    !Number.isInteger(range.index)
      || !Number.isFinite(range.source_start)
      || !Number.isFinite(range.source_end)
      || !Number.isFinite(range.start)
      || !Number.isFinite(range.end)
      || range.source_start < 0
      || range.source_end <= range.source_start
      || range.start < 0
      || range.end <= range.start
  ))) {
    throw new Error('服务端返回的音频摘录边界无效。');
  }
  return ranges;
}

function renderQuoteRanges(ranges) {
  quoteRangeList.replaceChildren();
  ranges.forEach((range, position) => {
    const item = document.createElement('li');
    const title = range.title || `转写第 ${range.index + 1} 段`;
    item.textContent = `${position + 1}. ${title} · 原文 ${formatQuoteTime(range.source_start)}–${formatQuoteTime(range.source_end)} · 实际截取 ${formatQuoteTime(range.start)}–${formatQuoteTime(range.end)}`;
    quoteRangeList.append(item);
  });
  quoteRanges.hidden = ranges.length === 0;
}

function quoteFilenameBase(ranges, selection) {
  const firstRange = ranges[0];
  const firstIndex = firstRange?.index ?? selection?.selected?.[0];
  const title = firstRange?.title || (Number.isInteger(firstIndex) ? `发言${firstIndex + 1}` : '会议音频摘录');
  const safeTitle = title
    .replace(/[\u0000-\u001f<>:"/\\|?*]/g, '-')
    .replace(/[. ]+$/g, '')
    .trim()
    .slice(0, 48);
  return `${safeTitle || '会议音频摘录'}-${ranges.length || 1}段`;
}

function formatQuoteTime(seconds) {
  const milliseconds = Math.max(0, Math.round(Number(seconds) * 1000));
  const hours = Math.floor(milliseconds / 3_600_000);
  const minutes = Math.floor(milliseconds % 3_600_000 / 60_000);
  const wholeSeconds = Math.floor(milliseconds % 60_000 / 1000);
  const fraction = milliseconds % 1000;
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(wholeSeconds).padStart(2, '0')}.${String(fraction).padStart(3, '0')}`;
}

function updateQuoteSelectionUI() {
  audioQuotePanel.hidden = !audioAvailable;
  const selection = selectedQuoteRange();
  quoteSelectionCount.textContent = `已选择 ${selectedQuoteSegments.size} 段，按勾选顺序导出`;
  quoteTitleList.replaceChildren();
  quoteTitleList.hidden = !selection;
  selection?.selected.forEach((index, position) => {
    const label = document.createElement('label');
    label.className = 'quote-title-item';
    const caption = document.createElement('span');
    caption.textContent = `第 ${position + 1} 段标题`;
    const input = document.createElement('input');
    input.type = 'text';
    input.maxLength = 80;
    input.value = selectedQuoteTitles.get(index) ?? '';
    input.placeholder = `发言 ${index + 1}`;
    input.dataset.quoteTitle = String(index);
    input.setAttribute('aria-label', `第 ${position + 1} 段音频标题`);
    label.append(caption, input);
    quoteTitleList.append(label);
  });
  quotePreviewButton.disabled = !audioAvailable || !selection;
  quoteNoteButton.disabled = !audioAvailable || !selection;
  if (!selection && !quotePreview) {
    quoteStatus.textContent = '在转写列表中勾选要摘录的发言。';
  }
  quoteDownloadButton.disabled = !quotePreview || !isCurrentQuotePreview(selection);
}

function rangeWavSelection() {
  const startIndex = Number(rangeWavStart.value);
  const endIndex = Number(rangeWavEnd.value);
  if (!Number.isInteger(startIndex) || !Number.isInteger(endIndex)
    || startIndex < 0 || endIndex < startIndex || endIndex >= segments.length) {
    return null;
  }
  return { startIndex, endIndex };
}

function rangeWavSignature(selection = rangeWavSelection()) {
  if (!selection) return '';
  return JSON.stringify({
    startIndex: selection.startIndex,
    endIndex: selection.endIndex,
    before: rangeWavBeforeInput.value,
    after: rangeWavAfterInput.value,
    segments: segments.map((segment) => [segment.start, segment.end]),
  });
}

function isCurrentRangeWavPreview() {
  return Boolean(audioAvailable && rangeWavPreview
    && rangeWavPreview.signature === rangeWavSignature());
}

function clearRangeWavPreview() {
  if (rangeWavPreview) URL.revokeObjectURL(rangeWavPreview.url);
  rangeWavPreview = null;
  rangeWavPreviewAudio.pause();
  rangeWavPreviewAudio.removeAttribute('src');
  rangeWavPreviewAudio.load();
  rangeWavPreviewAudio.hidden = true;
}

function invalidateRangeWavPreview() {
  rangeWavRequestRevision += 1;
  rangeWavGenerating = false;
  rangeZipRequestRevision += 1;
  rangeZipGenerating = false;
  clearRangeWavPreview();
}

function updateRangeWavUI() {
  const previousStart = Number(rangeWavStart.value);
  const previousEnd = Number(rangeWavEnd.value);
  const hadOptions = rangeWavStart.options.length > 0;
  const startValue = hadOptions && Number.isInteger(previousStart) ? previousStart : 0;
  const endValue = hadOptions && Number.isInteger(previousEnd) ? previousEnd : Math.max(0, segments.length - 1);

  rangeWavStart.replaceChildren();
  rangeWavEnd.replaceChildren();
  segments.forEach((segment, index) => {
    const text = String(segment.text || '').replace(/\s+/g, ' ').trim();
    const label = `第 ${index + 1} 段 · ${formatQuoteTime(segment.start)}–${formatQuoteTime(segment.end)}${text ? ` · ${text.slice(0, 36)}` : ''}`;
    for (const select of [rangeWavStart, rangeWavEnd]) {
      const option = document.createElement('option');
      option.value = String(index);
      option.textContent = label;
      select.append(option);
    }
  });

  if (segments.length) {
    rangeWavStart.value = String(Math.min(Math.max(startValue, 0), segments.length - 1));
    rangeWavEnd.value = String(Math.min(Math.max(endValue, 0), segments.length - 1));
    if (Number(rangeWavEnd.value) < Number(rangeWavStart.value)) {
      rangeWavEnd.value = rangeWavStart.value;
    }
  }

  const hasAudio = audioAvailable && segments.length > 0 && !rangeWavMeetingLoading;
  for (const control of [rangeWavStart, rangeWavEnd, rangeWavBeforeInput, rangeWavAfterInput]) {
    control.disabled = !hasAudio;
  }
  if (rangeWavPreview && !isCurrentRangeWavPreview()) clearRangeWavPreview();

  const selection = rangeWavSelection();
  const before = Number(rangeWavBeforeInput.value);
  const after = Number(rangeWavAfterInput.value);
  const validPadding = rangeWavBeforeInput.value.trim() !== ''
    && rangeWavAfterInput.value.trim() !== ''
    && Number.isFinite(before) && Number.isFinite(after)
    && before >= 0 && after >= 0 && before <= 5 && after <= 5;
  const selectedSegments = selection
    ? segments.slice(selection.startIndex, selection.endIndex + 1)
    : [];
  const hasValidSegmentTimes = Boolean(selection)
    && selectedSegments.length === selection.endIndex - selection.startIndex + 1
    && selectedSegments.every((segment) => {
      if (!segment || segment.start === null || segment.start === undefined || segment.start === ''
        || segment.end === null || segment.end === undefined || segment.end === '') {
        return false;
      }
      const start = Number(segment.start);
      const end = Number(segment.end);
      return Number.isFinite(start) && Number.isFinite(end) && start >= 0 && end > start;
    });
  rangeWavStartTime.textContent = '—';
  rangeWavEndTime.textContent = '—';
  rangeWavDuration.textContent = '—';

  if (rangeWavMeetingLoading) {
    rangeWavSummaryNote.textContent = '正在读取当前会议的转写与音频信息。';
    rangeWavStatus.textContent = '正在读取当前会议…';
  } else if (!segments.length) {
    rangeWavSummaryNote.textContent = '当前会议没有可导出的转写片段。';
    rangeWavStatus.textContent = '当前会议没有可用的转写片段。';
  } else if (selection && !hasValidSegmentTimes) {
    rangeWavSummaryNote.textContent = '所选片段的时间信息无效，无法计算连续导出范围。';
    rangeWavStatus.textContent = audioAvailable
      ? '所选片段的时间信息无效，无法试听或下载。'
      : '当前会议没有可用的源音频，不能试听或下载连续片段。';
  } else if (selection) {
    const sourceStart = Math.min(...selectedSegments.map((segment) => Number(segment.start)));
    const sourceEnd = Math.max(...selectedSegments.map((segment) => Number(segment.end)));
    const mediaDuration = Number(activePlayer.duration);
    const hasMediaDuration = Number.isFinite(mediaDuration) && mediaDuration > 0;
    const boundedStart = Math.max(0, hasMediaDuration ? Math.min(mediaDuration, sourceStart) : sourceStart);
    const boundedEnd = Math.max(boundedStart, hasMediaDuration ? Math.min(mediaDuration, sourceEnd) : sourceEnd);
    const estimatedStart = Math.max(0, boundedStart - (validPadding ? before : 0));
    const estimatedEnd = Math.max(estimatedStart, hasMediaDuration
      ? Math.min(mediaDuration, boundedEnd + (validPadding ? after : 0))
      : boundedEnd + (validPadding ? after : 0));
    const estimatedDuration = Math.max(0, estimatedEnd - estimatedStart);
    rangeWavStartTime.textContent = formatQuoteTime(estimatedStart);
    rangeWavEndTime.textContent = formatQuoteTime(estimatedEnd);
    rangeWavDuration.textContent = formatDuration(estimatedDuration);
    rangeWavSummaryNote.textContent = `第 ${selection.startIndex + 1} 段至第 ${selection.endIndex + 1} 段，包含中间全部原声。ZIP 包含 WAV 音频和对应 SRT 字幕。`;
    if (!audioAvailable) {
      rangeWavStatus.textContent = '当前会议没有可用的源音频，不能试听或下载连续片段。';
    } else if (!validPadding) {
      rangeWavStatus.textContent = '首尾留白须为 0 至 5 秒。';
    } else if (rangeZipGenerating) {
      rangeWavStatus.textContent = '正在生成 WAV 与 SRT 字幕 ZIP…';
    } else if (rangeWavGenerating) {
      rangeWavStatus.textContent = '正在生成连续 WAV 试听…';
    } else if (isCurrentRangeWavPreview()) {
      rangeWavStatus.textContent = '连续 WAV 试听已生成，可试听；ZIP 下载会包含 WAV 音频和 SRT 字幕。';
    } else {
      rangeWavStatus.textContent = '范围已就绪，可试听或下载 WAV 与 SRT 字幕 ZIP。';
    }
  } else if (!audioAvailable) {
    rangeWavSummaryNote.textContent = '导入转写记录后选择片段范围。';
    rangeWavStatus.textContent = '当前会议没有可用的源音频，不能试听或下载连续片段。';
  } else {
    rangeWavSummaryNote.textContent = '请选择有效的连续片段范围。';
    rangeWavStatus.textContent = '请选择有效的连续片段范围。';
  }

  rangeWavPreviewButton.disabled = !hasAudio || !selection || !hasValidSegmentTimes || !validPadding || rangeWavGenerating;
  rangeZipDownloadButton.disabled = !hasAudio || !selection || !hasValidSegmentTimes || !validPadding || rangeZipGenerating;
}

function rangeWavChanged() {
  if (Number(rangeWavEnd.value) < Number(rangeWavStart.value)) {
    if (document.activeElement === rangeWavStart) rangeWavEnd.value = rangeWavStart.value;
    else rangeWavStart.value = rangeWavEnd.value;
  }
  invalidateRangeWavPreview();
  updateRangeWavUI();
}

function rangeExportFilename(response, selection, extension) {
  const disposition = response.headers.get('Content-Disposition') || '';
  const encodedFilename = disposition.match(/(?:^|;)\s*filename\*\s*=\s*([^;]+)/i)?.[1];
  if (encodedFilename) {
    const encodedValue = encodedFilename.trim().replace(/^"|"$/g, '');
    const encodedParts = encodedValue.match(/^([^']*)'[^']*'(.*)$/);
    if (encodedParts?.[1].toLowerCase() === 'utf-8') {
      try {
        return decodeURIComponent(encodedParts[2]).replace(/[\\/\u0000-\u001f\u007f]/g, '_');
      } catch {
      }
    }
  }
  return `meeting-range-${String(selection.startIndex + 1).padStart(3, '0')}-${String(selection.endIndex + 1).padStart(3, '0')}.${extension}`;
}

rangeWavStart.addEventListener('change', rangeWavChanged);
rangeWavEnd.addEventListener('change', rangeWavChanged);
rangeWavBeforeInput.addEventListener('input', rangeWavChanged);
rangeWavAfterInput.addEventListener('input', rangeWavChanged);
rangeWavPreviewButton.addEventListener('click', createRangeWavPreview);
rangeZipDownloadButton.addEventListener('click', downloadRangeZip);

async function createRangeWavPreview() {
  if (!audioAvailable) {
    rangeWavStatus.textContent = '当前会议没有可用的源音频，不能试听或下载连续 WAV。';
    return;
  }
  const selection = rangeWavSelection();
  const before = Number(rangeWavBeforeInput.value);
  const after = Number(rangeWavAfterInput.value);
  if (!selection) {
    rangeWavStatus.textContent = '请选择有效的连续片段范围。';
    return;
  }
  if (!rangeWavBeforeInput.value.trim() || !rangeWavAfterInput.value.trim()
    || !Number.isFinite(before) || !Number.isFinite(after)
    || before < 0 || after < 0 || before > 5 || after > 5) {
    rangeWavStatus.textContent = '首尾留白须为 0 至 5 秒。';
    return;
  }

  const requestRevision = ++rangeWavRequestRevision;
  const signature = rangeWavSignature(selection);
  rangeWavGenerating = true;
  clearRangeWavPreview();
  rangeWavStatus.textContent = '正在生成连续 WAV…';
  updateRangeWavUI();
  try {
    await saveCurrentTranscript();
    if (requestRevision !== rangeWavRequestRevision) return;
    const response = await fetch(meetingRequestUrl('/api/audio-quote/range-wav'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_index: selection.startIndex,
        end_index: selection.endIndex,
        before_seconds: before,
        after_seconds: after,
      }),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '连续 WAV 生成失败。');
    }
    const blob = await response.blob();
    if (requestRevision !== rangeWavRequestRevision) return;
    const url = URL.createObjectURL(blob);
    rangeWavPreview = {
      url,
      filename: rangeExportFilename(response, selection, 'wav'),
      signature,
    };
    rangeWavPreviewAudio.src = url;
    rangeWavPreviewAudio.hidden = false;
    rangeWavStatus.textContent = '连续 WAV 已生成，可试听并下载。';
  } catch (error) {
    if (requestRevision !== rangeWavRequestRevision) return;
    rangeWavStatus.textContent = error.message || '连续 WAV 生成失败，请重试。';
    setStatus(error.message || '连续 WAV 生成失败，请重试。', true);
  } finally {
    if (requestRevision === rangeWavRequestRevision) {
      rangeWavGenerating = false;
      updateRangeWavUI();
    }
  }
}

async function downloadRangeZip() {
  if (!audioAvailable) {
    rangeWavStatus.textContent = '当前会议没有可用的源音频，不能试听或下载连续片段。';
    return;
  }
  const selection = rangeWavSelection();
  const before = Number(rangeWavBeforeInput.value);
  const after = Number(rangeWavAfterInput.value);
  if (!selection) {
    rangeWavStatus.textContent = '请选择有效的连续片段范围。';
    return;
  }
  if (!rangeWavBeforeInput.value.trim() || !rangeWavAfterInput.value.trim()
    || !Number.isFinite(before) || !Number.isFinite(after)
    || before < 0 || after < 0 || before > 5 || after > 5) {
    rangeWavStatus.textContent = '首尾留白须为 0 至 5 秒。';
    return;
  }

  const requestRevision = ++rangeZipRequestRevision;
  rangeZipGenerating = true;
  rangeWavStatus.textContent = '正在生成 WAV 与 SRT 字幕 ZIP…';
  updateRangeWavUI();
  try {
    const response = await fetch(meetingRequestUrl('/api/audio-quote/range-zip'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_index: selection.startIndex,
        end_index: selection.endIndex,
        before_seconds: before,
        after_seconds: after,
      }),
    });
    if (!response.ok) {
      let result = {};
      try {
        result = await response.json();
      } catch {
      }
      throw new Error(result.detail || result.error || '连续片段 ZIP 生成失败。');
    }
    const blob = await response.blob();
    if (requestRevision !== rangeZipRequestRevision) return;
    const url = URL.createObjectURL(blob);
    downloadUrl(url, rangeExportFilename(response, selection, 'zip'), true);
    rangeWavStatus.textContent = '已下载连续片段 ZIP，包含 WAV 音频和 SRT 字幕。';
  } catch (error) {
    if (requestRevision !== rangeZipRequestRevision) return;
    rangeWavStatus.textContent = error.message || '连续片段 ZIP 生成失败，请重试。';
    setStatus(error.message || '连续片段 ZIP 生成失败，请重试。', true);
  } finally {
    if (requestRevision === rangeZipRequestRevision) {
      rangeZipGenerating = false;
      updateRangeWavUI();
    }
  }
}

function currentQuoteSignature(selection) {
  return selection.selected.map((index) => `${index}:${segments[index].start}:${segments[index].end}:${segments[index].text}`).join('|');
}

function isCurrentQuotePreview(selection = selectedQuoteRange()) {
  return Boolean(quotePreview && selection
    && quotePreview.indices.join(',') === selection.selected.join(',')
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
  quoteRanges.hidden = true;
  quoteRangeList.replaceChildren();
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
    selected_indices: selection.selected,
    titles: selection.selected.map((index) => selectedQuoteTitles.get(index) || ''),
    before_seconds: before,
    after_seconds: after,
    format,
  };
}

quoteTitleList.addEventListener('input', (event) => {
  if (event.target.matches('[data-quote-title]')) {
    selectedQuoteTitles.set(Number(event.target.dataset.quoteTitle), event.target.value.trim());
  }
});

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
    quoteStatus.textContent = '请先勾选要摘录的发言。';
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
    const response = await fetch('/api/audio-quote' + meetingRequestQuery('/api/audio-quote'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '音频摘录生成失败。');
    }
    const blob = await response.blob();
    const ranges = readQuoteRanges(response);
    if (requestRevision !== quoteRequestRevision) return;
    clearAudioQuotePreview();
    const url = URL.createObjectURL(blob);
    quotePreview = {
      url,
      indices: [...selection.selected],
      ranges,
      before: quoteBeforeInput.value,
      after: quoteAfterInput.value,
      signature: currentQuoteSignature(selection),
    };
    quotePreviewAudio.src = url;
    quotePreviewAudio.hidden = false;
    quoteDownloadButton.hidden = false;
    renderQuoteRanges(ranges);
    quoteStatus.textContent = '已按勾选顺序生成原声，可试听并下载音频和 Markdown 摘录。';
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

async function downloadAudioQuote() {
  const selection = selectedQuoteRange();
  if (!quotePreview || !isCurrentQuotePreview(selection)) return;
  const filenameBase = quoteFilenameBase(quotePreview.ranges, selection);
  await downloadAudioQuoteNote(selection, `${filenameBase}.md`, quotePreview.url, `${filenameBase}.m4a`);
}

async function downloadAudioQuoteNote(selection = selectedQuoteRange(), filename = '', audioUrl = '', audioFilename = '') {
  if (!selection) {
    quoteStatus.textContent = '请先勾选要摘录的发言。';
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
    const response = await fetch('/api/audio-quote' + meetingRequestQuery('/api/audio-quote'), {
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
    const ranges = readQuoteRanges(response);
    if (ranges.length) renderQuoteRanges(ranges);
    const filenameBase = filename || quoteFilenameBase(ranges, selection);
    if (audioUrl && isCurrentQuotePreview(selection)) downloadUrl(audioUrl, audioFilename || `${filenameBase}.m4a`);
    downloadUrl(URL.createObjectURL(blob), filename || `${filenameBase}.md`, true);
    quoteStatus.textContent = audioUrl
      ? '已下载原声和 Markdown 摘录。'
      : '已下载 Markdown 文字摘录。';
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

async function splitSegment(index, editor) {
  const current = segments[index];
  const currentText = editor.value;
  let splitAt = editor.selectionStart;
  if (splitAt <= 0 || splitAt >= currentText.length) {
    const midpoint = Math.floor(currentText.length / 2);
    const nextSpace = currentText.indexOf(' ', midpoint);
    const previousSpace = currentText.lastIndexOf(' ', midpoint);
    splitAt = nextSpace >= 0 ? nextSpace : previousSpace >= 0 ? previousSpace : midpoint;
  }
  const rawFirst = currentText.slice(0, splitAt);
  const rawSecond = currentText.slice(splitAt);
  const firstText = rawFirst.trim();
  const secondText = rawSecond.trim();
  if (!firstText || !secondText) {
    setStatus('请将光标放在段落中间再拆分。', true);
    return;
  }
  const firstStart = rawFirst.indexOf(firstText);
  const firstEnd = firstStart + firstText.length;
  const secondStart = splitAt + rawSecond.indexOf(secondText);
  const secondEnd = secondStart + secondText.length;
  const duration = Math.max(0, current.end - current.start);
  const ratio = Math.min(1, Math.max(0, splitAt / Math.max(1, currentText.length)));
  const splitTime = current.start + duration * ratio;

  let actionAnchors = [];
  let decisionAnchors = [];
  try {
    const [{ items }, { decisions: savedDecisions }] = await Promise.all([
      getJson('/api/action-items?status=all'),
      getJson('/api/decisions'),
    ]);
    actionAnchors = (Array.isArray(items) ? items : [])
      .filter((item) => Number.isInteger(item.segment_index) && item.segment_index >= index)
      .map((item) => {
        const oldIndex = item.segment_index;
        const oldText = segments[oldIndex]?.text;
        if (typeof oldText !== 'string') throw new Error('行动项关联的原文片段已失效，请刷新后重试。');
        const [sourceStart, sourceEnd] = sourceSpanForAnchor(item, oldText, '行动项');
        if (oldIndex > index) {
          return {
            id: item.id,
            segment_index: oldIndex + 1,
            char_start: codePointLength(oldText.slice(0, sourceStart)),
            char_end: codePointLength(oldText.slice(0, sourceEnd)),
          };
        }
        if (currentText.slice(sourceStart, sourceEnd) !== item.source_text) {
          throw new Error('请先保存原文修改，再调整行动项关联位置。');
        }

        const fitsLeft = sourceStart >= firstStart && sourceEnd <= firstEnd;
        const fitsRight = sourceStart >= secondStart && sourceEnd <= secondEnd;
        if (!fitsLeft && !fitsRight) {
          throw new Error('拆分位置切开了行动项关联的原文，请将光标移到引用范围之外。');
        }
        const useLeft = fitsLeft;
        const segmentStart = useLeft ? firstStart : secondStart;
        const targetIndex = useLeft ? index : index + 1;
        return {
          id: item.id,
          segment_index: targetIndex,
          char_start: codePointLength(currentText.slice(segmentStart, sourceStart)),
          char_end: codePointLength(currentText.slice(segmentStart, sourceEnd)),
        };
      });
    decisionAnchors = (Array.isArray(savedDecisions) ? savedDecisions : [])
      .filter((decision) => Number.isInteger(decision.segment_index) && decision.segment_index >= index)
      .map((decision) => {
        const oldIndex = decision.segment_index;
        const oldText = segments[oldIndex]?.text;
        if (typeof oldText !== 'string') throw new Error('决策关联的原文片段已失效，请刷新后重试。');
        const [sourceStart, sourceEnd] = sourceSpanForAnchor(decision, oldText, '决策');
        if (oldIndex > index) {
          return {
            id: decision.id,
            segment_index: oldIndex + 1,
            char_start: codePointLength(oldText.slice(0, sourceStart)),
            char_end: codePointLength(oldText.slice(0, sourceEnd)),
          };
        }
        if (currentText.slice(sourceStart, sourceEnd) !== decision.source_text) {
          throw new Error('请先保存原文修改，再调整决策关联位置。');
        }

        const fitsLeft = sourceStart >= firstStart && sourceEnd <= firstEnd;
        const fitsRight = sourceStart >= secondStart && sourceEnd <= secondEnd;
        if (!fitsLeft && !fitsRight) {
          throw new Error('拆分位置切开了决策关联的原文，请将光标移到引用范围之外。');
        }
        const useLeft = fitsLeft;
        const segmentStart = useLeft ? firstStart : secondStart;
        return {
          id: decision.id,
          segment_index: useLeft ? index : index + 1,
          char_start: codePointLength(currentText.slice(segmentStart, sourceStart)),
          char_end: codePointLength(currentText.slice(segmentStart, sourceEnd)),
        };
      });
  } catch (error) {
    setStatus(error.message || '拆分前无法确认关联原文位置。', true);
    return;
  }

  invalidateQuotePreview();
  selectedQuoteSegments.clear();
  transcriptSelectedQuoteSegments.clear();
  invalidateSpeakerStats();
  invalidateReplacementPreview();
  const splitBase = { ...current };
  delete splitBase.textDraft;
  delete splitBase.textSaving;
  delete splitBase.textSaveError;
  segments.splice(index, 1,
    { ...splitBase, text: firstText, end: splitTime, translation: '', translation_language: '', editing: false, translationEditing: false },
    { ...splitBase, text: secondText, start: splitTime, translation: '', translation_language: '', editing: false, translationEditing: false },
  );
  selectedSpeakerSegments.clear();
  selectedTranslationSegments.clear();
  renderSegments();
  scheduleSave();
  scheduleSearch();
  try {
    await saveCurrentTranscript();
    if (actionAnchors.length) await postJson('/api/action-items/reanchor', { anchors: actionAnchors });
    if (decisionAnchors.length) await postJson('/api/decisions/reanchor', { anchors: decisionAnchors });
    await refreshActionItems();
    await refreshDecisions();
    setStatus('已拆分段落，可继续调整时间戳。');
  } catch (error) {
    setStatus(error.message || '段落已拆分，但关联原文位置保存失败，请重试。', true);
  }
}

function sourceSpanForAnchor(item, segmentText, label) {
  const start = item.char_start;
  const end = item.char_end;
  if (item.segment_text === segmentText
      && Number.isInteger(start) && Number.isInteger(end)
      && start >= 0 && end > start && end <= codePointLength(segmentText)) {
    return [codePointOffsetToUtf16(segmentText, start), codePointOffsetToUtf16(segmentText, end)];
  }

  const quote = String(item.source_text || '');
  const approximateStart = Number.isInteger(start) && start >= 0
    ? codePointOffsetToUtf16(segmentText, Math.min(start, codePointLength(segmentText)))
    : 0;
  const matches = [];
  for (let matchAt = quote ? segmentText.indexOf(quote) : -1;
    matchAt >= 0;
    matchAt = segmentText.indexOf(quote, matchAt + Math.max(1, quote.length))) {
    matches.push(matchAt);
  }
  if (!matches.length) throw new Error(`${label}关联的原文与当前片段不匹配，请先更新原文再拆分。`);
  const matchAt = matches.reduce((best, candidate) =>
    Math.abs(candidate - approximateStart) < Math.abs(best - approximateStart) ? candidate : best);
  return [matchAt, matchAt + quote.length];
}

function codePointLength(value) {
  return Array.from(value).length;
}

function codePointOffsetToUtf16(value, offset) {
  return Array.from(value).slice(0, offset).join('').length;
}

searchInput.addEventListener('input', () => {
  invalidateSubtitleExportContext();
  updateSpeakerExportControls();
  updateTimeRangeControls(true);
  updateSearchVisibility();
  scheduleSearch();
  syncMeetingResultUrl();
});
speakerFilter.addEventListener('change', () => {
  invalidateSubtitleExportContext();
  updateSpeakerExportControls(true);
  updateTimeRangeControls(true);
  scheduleSearch();
});
speakerExportFormat?.addEventListener('change', () => {
  invalidateSubtitleExportContext();
  updateSpeakerExportControls(true);
  syncMeetingResultUrl();
});
exportFormat?.addEventListener('change', invalidateSubtitleExportContext);
for (const input of [timeRangeStartInput, timeRangeEndInput]) {
  input.addEventListener('input', () => {
    invalidateSubtitleExportContext();
    updateTimeRangeControls(true);
    updateSpeakerExportControls();
    filterSearchResults();
  });
}
function updateSearchVisibility() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  const { range } = readTimeRangeFilter();
  let visibleCount = 0;
  const filterValue = speakerFilter.value;
  const matchingSegmentIndexes = searchPending
    ? null
    : new Set(searchMatches.map(({ segment_index }) => segment_index));
  for (const row of segmentList.querySelectorAll('.segment')) {
    const segment = segments[Number(row.dataset.index)];
    const matchesText = !query || (searchPending
      ? segment.text.toLocaleLowerCase().includes(query)
      : matchingSegmentIndexes.has(Number(row.dataset.index)));
    const speakerName = normalizedSpeakerName(segment.speaker);
    const matchesSpeaker = filterValue === 'all'
      || (filterValue === 'unlabeled' && !speakerName)
      || (filterValue.startsWith('speaker:') && speakerName === filterValue.slice(8));
    const isMatch = matchesText && matchesSpeaker && segmentMatchesTimeRange(segment, range);
    row.hidden = !isMatch;
    if (isMatch) visibleCount += 1;
  }
  segmentCount.textContent = filterValue === 'all' && !query && !range
    ? `${segments.length} 段`
    : `${visibleCount} / ${segments.length} 段`;
  emptySearch.textContent = query || filterValue !== 'all' || range
    ? '没有找到符合条件的片段'
    : '当前还没有转写片段';
  emptySearch.hidden = visibleCount > 0;
}

function normalizedSpeakerName(value) {
  return typeof value === 'string' ? value.trim() : '';
}

function scheduleSearch() {
  const requestId = ++searchRequestId;
  searchPending = true;
  allSearchMatches = [];
  searchMatches = [];
  activeSearchIndex = -1;
  transcriptSelectedQuoteSegments.clear();
  updateQuoteExportUI();
  renderSearchResults(0);
  updateSearchVisibility();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => runSearch(requestId), 180);
}

async function runSearch(requestId) {
  const query = searchInput.value.trim();
  if (!query) {
    searchPending = false;
    allSearchMatches = [];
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
    const searchPayload = { query: requestQuery };
    const filterValue = speakerFilter.value;
    if (filterValue === 'unlabeled') {
      searchPayload.unlabeled = true;
    } else if (filterValue.startsWith('speaker:')) {
      searchPayload.speaker = filterValue.slice(8);
    }
    const result = await postJson('/api/search', searchPayload);
    if (requestId !== searchRequestId || searchInput.value.trim() !== requestQuery) return;
    searchPending = false;
    allSearchMatches = Array.isArray(result.results) ? result.results : [];
    filterSearchResults();
    updateSearchVisibility();
  } catch (error) {
    if (requestId === searchRequestId) {
      searchPending = false;
      allSearchMatches = [];
      renderSearchResults(0);
      updateSearchVisibility();
      setStatus(error.message || '搜索失败，请重试。', true);
    }
  }
}

function filterSearchResults() {
  const filterValue = speakerFilter.value;
  const { range } = readTimeRangeFilter();
  searchMatches = allSearchMatches.filter((result) => (
    (filterValue === 'all'
      || (filterValue === 'unlabeled' && !normalizedSpeakerName(result.speaker))
      || (filterValue.startsWith('speaker:')
        && normalizedSpeakerName(result.speaker) === filterValue.slice(8)))
    && segmentMatchesTimeRange(segments[result.segment_index], range)
  ));
  const matchingSegments = new Set(searchMatches.map(({ segment_index }) => segment_index));
  for (const index of transcriptSelectedQuoteSegments) {
    if (!matchingSegments.has(index)) transcriptSelectedQuoteSegments.delete(index);
  }
  activeSearchIndex = searchMatches.length ? Math.min(Math.max(activeSearchIndex, 0), searchMatches.length - 1) : -1;
  renderSearchResults(searchMatches.length);
}

function renderSearchResults(count) {
  searchResultsBox.replaceChildren();
  searchCount.textContent = searchInput.value.trim() ? `${count} 处` : '';
  clearSearchButton.hidden = !searchInput.value.trim();
  searchResultsBox.hidden = !searchMatches.length;
  searchMatches.forEach((result, index) => {
    const row = document.createElement('article');
    row.className = `search-result-row${index === activeSearchIndex ? ' is-current' : ''}`;
    const selection = document.createElement('label');
    selection.className = 'search-result-selection';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = transcriptSelectedQuoteSegments.has(result.segment_index);
    checkbox.dataset.quoteSelect = String(result.segment_index);
    checkbox.setAttribute('aria-label', `选择第 ${result.segment_index + 1} 段作为引用`);
    selection.append(checkbox, document.createTextNode('引用'));
    const button = document.createElement('button');
    button.className = 'search-result';
    button.type = 'button';
    button.dataset.resultIndex = String(index);
    const timestamp = document.createElement('time');
    timestamp.textContent = formatTimestamp(result.start);
    if (!isValidTimestamp(result.start)) {
      timestamp.classList.add('is-unavailable');
      timestamp.setAttribute('aria-label', '无可用时间戳');
      timestamp.title = result.timestamp_message || '该命中片段无法跳转播放';
    }
    const context = document.createElement('span');
    appendContextMarkup(context, result.context || result.text || '');
    button.append(timestamp, context);
    row.append(selection, button);
    searchResultsBox.append(row);
  });
  searchPrevious.disabled = searchMatches.length < 2;
  searchNext.disabled = searchMatches.length < 2;
  updateSearchVisibility();
  updateQuoteExportUI();
}

function selectedQuoteText() {
  return [...transcriptSelectedQuoteSegments]
    .sort((left, right) => left - right)
    .map((index) => segments[index])
    .filter(Boolean)
    .map((segment) => {
      const start = formatTimestamp(segment.start);
      const end = formatTimestamp(segment.end);
      const timestamp = isValidTimestamp(segment.end) ? `${start}–${end}` : start;
      const speaker = normalizedSpeakerName(segment.speaker) || '未标注';
      return `[${timestamp}] ${speaker}：${segment.text}`;
    })
    .join('\n');
}

function updateQuoteExportUI() {
  const quoteText = selectedQuoteText();
  const selectedCount = transcriptSelectedQuoteSegments.size;
  transcriptQuotePreviewText.value = quoteText;
  transcriptQuotePanel.hidden = selectedCount === 0;
  transcriptQuoteCount.textContent = `已选择 ${selectedCount} 段`;
  transcriptQuoteCopyButton.disabled = !quoteText;
  transcriptQuoteDownloadButton.disabled = !quoteText;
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
  mark.className = 'search-match';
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
  focusTranscriptSegment(result.segment_index);
  searchResultsBox.children[index]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  if (isValidTimestamp(result.start)) seekToSearchResult(result.start);
}

function seekToSearchResult(seconds) {
  const target = Number(seconds);
  if (!Number.isFinite(target) || !activePlayer.src) return false;
  cancelPendingSeek();
  const player = activePlayer;
  const revision = mediaRevision;
  const generation = seekGeneration;
  let loadedMetadataHandler = null;
  const isCurrent = () => (
    revision === mediaRevision
    && generation === seekGeneration
    && player === activePlayer
    && Boolean(player.src)
  );
  const cleanup = () => {
    if (loadedMetadataHandler) player.removeEventListener('loadedmetadata', loadedMetadataHandler);
    if (pendingSeekCleanup === cleanup) pendingSeekCleanup = null;
  };
  const seekWithoutPlayback = () => {
    if (!isCurrent()) {
      cleanup();
      return;
    }
    try {
      player.pause();
      player.currentTime = target;
      cleanup();
    } catch {
      cleanup();
      if (isCurrent()) setStatus('录音尚未准备好，请稍后再试。', true);
    }
  };
  pendingSeekCleanup = cleanup;
  if (player.readyState >= 1) seekWithoutPlayback();
  else {
    loadedMetadataHandler = seekWithoutPlayback;
    player.addEventListener('loadedmetadata', loadedMetadataHandler, { once: true });
  }
  return true;
}

function focusTranscriptSegment(index) {
  const segmentIndex = Number(index);
  if (!Number.isInteger(segmentIndex) || segmentIndex < 0) return false;
  clearTranscriptSourceAnchor();
  const target = segmentList.querySelector(`[data-index="${segmentIndex}"]`);
  if (target?.hidden) {
    searchInput.value = '';
    speakerFilter.value = 'all';
    resetTimeRange();
    scheduleSearch();
  }
  focusTranscriptRow(target);
  return Boolean(target);
}

function focusTranscriptAt(time) {
  const targetTime = Number(time);
  if (!Number.isFinite(targetTime)) return;
  clearTranscriptSourceAnchor();
  const audioSeekStarted = seekTo(targetTime);
  if (!segments.length) return;

  let index = segments.findIndex((segment) => (
    Number(segment.start) <= targetTime && Number(segment.end ?? segment.start) > targetTime
  ));
  if (index < 0) {
    index = segments.findIndex((segment) => Number(segment.start) >= targetTime);
    if (index < 0) index = segments.length - 1;
  }
  const target = segmentList.querySelector(`[data-index="${index}"]`);
  if (target?.hidden) {
    searchInput.value = '';
    speakerFilter.value = 'all';
    resetTimeRange();
    scheduleSearch();
  }
  focusTranscriptRow(target);
  if (!audioSeekStarted) {
    chapterStatus.classList.remove('is-error');
    chapterStatus.textContent = '已定位到对应转写文本；当前会议没有可播放录音。';
  }
}

function focusTranscriptSource(index, anchor) {
  const segmentIndex = Number(index);
  const segment = segments[segmentIndex];
  if (!segment || !Number.isInteger(segmentIndex) || segmentIndex < 0) return false;
  if (!focusTranscriptSegment(segmentIndex)) return false;
  transcriptSourceAnchor = { segmentIndex, item: anchor };
  renderTranscriptSegmentText(segmentIndex);
  return true;
}

function clearTranscriptSourceAnchor() {
  if (!transcriptSourceAnchor) return;
  const { segmentIndex } = transcriptSourceAnchor;
  transcriptSourceAnchor = null;
  renderTranscriptSegmentText(segmentIndex);
}

function transcriptSourceRange(index, segment) {
  if (transcriptSourceAnchor?.segmentIndex !== index) return null;
  try {
    return sourceSpanForAnchor(transcriptSourceAnchor.item, segment.text, '原文');
  } catch {
    return null;
  }
}

function renderTranscriptSegmentText(index) {
  const segment = segments[index];
  const textButton = segmentList.querySelector(`[data-index="${index}"] .segment-text`);
  if (!segment || !textButton) return;
  textButton.replaceChildren();
  appendHighlightedText(
    textButton,
    segment.text,
    searchInput.value.trim(),
    transcriptSourceRange(index, segment),
  );
}

function focusTranscriptRow(row) {
  if (!row) return;
  clearTimeout(transcriptFocusTimer);
  focusedTranscriptRow?.classList.remove('is-targeted');
  focusedTranscriptRow = row;
  row.classList.add('is-targeted');
  row.scrollIntoView({ behavior: 'smooth', block: 'center' });
  transcriptFocusTimer = setTimeout(() => {
    row.classList.remove('is-targeted');
    if (focusedTranscriptRow === row) focusedTranscriptRow = null;
  }, 2600);
}

function clearPlaybackLocation() {
  activePlaybackRow?.classList.remove('is-playing');
  activePlaybackRow = null;
  activePlaybackIndex = -1;
  playbackLocation.hidden = true;
  playbackLocationTime.textContent = '';
  playbackSpeakerName.textContent = '';
  playbackLocationText.textContent = '';
  playbackLocation.style.removeProperty('--speaker-color');
  playbackSpeaker.style.removeProperty('--speaker-color');
}

function updatePlaybackLocation() {
  const time = Number(activePlayer?.currentTime);
  if (!Number.isFinite(time) || !segments.length) {
    activePlaybackRow?.classList.remove('is-playing');
    activePlaybackRow = null;
    activePlaybackIndex = -1;
    playbackLocation.hidden = true;
    return;
  }

  let currentIndex = -1;
  for (let index = 0; index < segments.length; index += 1) {
    const segment = segments[index];
    if (time >= Number(segment.start) && time <= Number(segment.end)) currentIndex = index;
  }
  if (currentIndex < 0) {
    activePlaybackRow?.classList.remove('is-playing');
    activePlaybackRow = null;
    activePlaybackIndex = -1;
    playbackLocation.hidden = true;
    return;
  }

  const segment = segments[currentIndex];
  const color = segment.speaker ? getSpeakerColor(segment.speaker) : '#77816f';
  if (currentIndex !== activePlaybackIndex || !activePlaybackRow?.isConnected) {
    activePlaybackRow?.classList.remove('is-playing');
    activePlaybackRow = segmentList.querySelector(`[data-index="${currentIndex}"]`);
    activePlaybackIndex = currentIndex;
  }
  const row = activePlaybackRow;
  if (row) {
    row.classList.add('is-playing');
    row.style.setProperty('--speaker-color', color);
  }
  playbackLocation.hidden = false;
  playbackLocation.style.setProperty('--speaker-color', color);
  playbackLocationTime.textContent = formatTimestamp(time);
  playbackSpeakerName.textContent = segment.speaker || '未标注';
  playbackSpeaker.style.setProperty('--speaker-color', color);
  playbackLocationText.textContent = segment.text;
}

function currentSegmentIndex() {
  if (segmentLoopIndex >= 0 && segmentLoopIndex < segments.length) return segmentLoopIndex;
  if (activePlaybackIndex >= 0 && activePlaybackIndex < segments.length) return activePlaybackIndex;
  const time = Number(activePlayer?.currentTime);
  if (!Number.isFinite(time)) return -1;
  for (let index = 0; index < segments.length; index += 1) {
    if (time >= Number(segments[index].start) && time <= Number(segments[index].end)) return index;
  }
  return -1;
}

function updateSegmentLoopControls() {
  const hasPlayableSegments = audioAvailable && Boolean(activePlayer?.src) && segments.length > 0;
  const index = currentSegmentIndex();
  previousSegmentButton.disabled = !hasPlayableSegments || index <= 0;
  nextSegmentButton.disabled = !hasPlayableSegments || index >= segments.length - 1;
  segmentLoopToggle.disabled = !hasPlayableSegments;
  exitSegmentLoopButton.disabled = !hasPlayableSegments || segmentLoopIndex < 0;
  segmentLoopToggle.setAttribute('aria-pressed', String(segmentLoopIndex >= 0));
  for (const [segmentIndex, button] of segmentList.querySelectorAll('[data-action="loop"]').entries()) {
    button.disabled = !hasPlayableSegments;
    button.setAttribute('aria-pressed', String(segmentLoopIndex === segmentIndex));
  }
  if (!hasPlayableSegments) {
    segmentLoopStatus.textContent = segments.length
      ? '当前会议没有可播放的录音，无法使用段落循环。'
      : '导入带有时间戳的转写片段后即可循环试听。';
  } else if (segmentLoopIndex >= 0 && segments[segmentLoopIndex]) {
    segmentLoopStatus.textContent = `段落循环：第 ${segmentLoopIndex + 1} 段（${formatTimestamp(segments[segmentLoopIndex].start)}–${formatTimestamp(segments[segmentLoopIndex].end)}）`;
  } else {
    segmentLoopStatus.textContent = '段落循环已关闭';
  }
}

function handlePlayerTimeUpdate(player) {
  if (player !== activePlayer) return;
  updatePlaybackLocation();
  if (segmentLoopIndex >= 0) {
    const segment = segments[segmentLoopIndex];
    if (!audioAvailable || !segment || !player.src) {
      stopSegmentLoop();
      return;
    }
    if (Number(player.currentTime) >= Number(segment.end)) {
      player.currentTime = Number(segment.start);
      player.play().catch(() => {});
    }
  }
  updateSegmentLoopControls();
}

function startSegmentLoop(index) {
  const segment = segments[index];
  if (!audioAvailable || !activePlayer?.src || !segment) return;
  segmentLoopIndex = index;
  updateSegmentLoopControls();
  seekTo(segment.start);
}

function stopSegmentLoop() {
  segmentLoopIndex = -1;
  updateSegmentLoopControls();
}

function navigateSegment(offset) {
  if (!audioAvailable || !segments.length) return;
  const currentIndex = currentSegmentIndex();
  const targetIndex = Math.max(0, Math.min(segments.length - 1, currentIndex + offset));
  if (targetIndex === currentIndex) return;
  if (segmentLoopIndex >= 0) startSegmentLoop(targetIndex);
  else seekTo(segments[targetIndex].start);
}

function seekTo(seconds) {
  const target = Number(seconds);
  if (!Number.isFinite(target) || !activePlayer.src) return false;
  cancelPendingSeek();
  const player = activePlayer;
  player.pause();
  const revision = mediaRevision;
  const generation = seekGeneration;
  let loadedMetadataHandler = null;
  let seekedHandler = null;
  const isCurrent = () =>
    revision === mediaRevision
    && generation === seekGeneration
    && player === activePlayer
    && Boolean(player.src);
  const cleanup = () => {
    if (loadedMetadataHandler) player.removeEventListener('loadedmetadata', loadedMetadataHandler);
    if (seekedHandler) player.removeEventListener('seeked', seekedHandler);
    if (pendingSeekCleanup === cleanup) pendingSeekCleanup = null;
  };
  pendingSeekCleanup = cleanup;
  const playAfterSeek = () => {
    if (!isCurrent()) {
      cleanup();
      return;
    }
    cleanup();
    player.play().catch(() => {});
  };
  const seekAndPlay = () => {
    if (!isCurrent()) {
      cleanup();
      return;
    }
    try {
      const alreadyAtTarget = Math.abs(Number(player.currentTime) - target) < 0.001;
      if (!alreadyAtTarget) {
        seekedHandler = playAfterSeek;
        player.addEventListener('seeked', seekedHandler, { once: true });
      }
      player.currentTime = target;
      if (alreadyAtTarget) playAfterSeek();
    } catch {
      cleanup();
      if (isCurrent()) setStatus('录音尚未准备好，请稍后再试。', true);
    }
  };
  if (player.readyState >= 1) seekAndPlay();
  else {
    loadedMetadataHandler = seekAndPlay;
    player.addEventListener('loadedmetadata', loadedMetadataHandler, { once: true });
  }
  return true;
}

function cancelPendingSeek() {
  seekGeneration += 1;
  pendingSeekCleanup?.();
  pendingSeekCleanup = null;
}

previewButton.addEventListener('click', previewReplacements);
applyButton.addEventListener('click', applyReplacements);
cancelPreviewButton.addEventListener('click', () => {
  if (applyButton.disabled) return;
  invalidateReplacementPreview();
  previewStatus.textContent = '已取消预览，未应用任何更正。';
});
undoButton.addEventListener('click', undoReplacements);

async function previewReplacements() {
  const find = findInput.value;
  const replacement = replacementInput.value;
  const meetingId = activeMeetingId;
  const selectionRequestId = meetingSelectionRequestId;
  const requestId = ++previewRequestId;
  if (meetingSelectionPending) {
    previewMatches = [];
    replacementPreviewMeetingId = null;
    replacementPreviewSnapshot = null;
    renderReplacementPreview();
    previewStatus.textContent = '会议切换中，请稍后重新预览。';
    return;
  }
  if (!find) {
    previewMatches = [];
    replacementPreviewMeetingId = null;
    replacementPreviewSnapshot = null;
    renderReplacementPreview();
    previewStatus.textContent = '请输入要查找的文字。';
    return;
  }
  try {
    const snapshot = transcriptSaveSnapshot(true).payload;
    const snapshotKey = JSON.stringify(snapshot);
    const result = await postJson('/api/replace/preview', {
      find,
      replacement,
      segments: snapshot.segments,
    });
    if (
      !isReplacementPreviewRequestCurrent(requestId, meetingId, selectionRequestId)
      || findInput.value !== find
      || replacementInput.value !== replacement
    ) return;
    if (JSON.stringify(transcriptSaveSnapshot(true).payload) !== snapshotKey) {
      previewMatches = [];
      replacementPreviewSnapshot = null;
      replacementPreviewMeetingId = null;
      renderReplacementPreview();
      previewStatus.textContent = '会议记录在预览期间发生变化，请重新预览。';
      return;
    }
    previewMatches = Array.isArray(result.matches) ? result.matches : [];
    replacementPreviewSnapshot = previewMatches.length ? snapshot : null;
    replacementPreviewMeetingId = previewMatches.length ? meetingId : null;
    renderReplacementPreview();
    const affectedSegments = new Set(previewMatches.map((match) => match.segment_index)).size;
    previewStatus.textContent = previewMatches.length
      ? `找到 ${previewMatches.length} 处匹配，分布在 ${affectedSegments} 段。勾选要修改的命中；预览尚未写入会议记录。`
      : '未找到匹配项（0 处、0 段），未写入会议记录。';
  } catch (error) {
    if (isReplacementPreviewRequestCurrent(requestId, meetingId, selectionRequestId)) {
      previewStatus.textContent = error.message || '预览失败，请重试。';
    }
  }
}

function isMeetingSelectionCurrent(meetingId, selectionRequestId) {
  return !meetingSelectionPending
    && selectionRequestId === meetingSelectionRequestId
    && meetingId === activeMeetingId;
}

function isReplacementPreviewRequestCurrent(requestId, meetingId, selectionRequestId) {
  return requestId === previewRequestId
    && isMeetingSelectionCurrent(meetingId, selectionRequestId);
}

function invalidateReplacementPreview() {
  previewRequestId += 1;
  previewMatches = [];
  replacementPreviewMeetingId = null;
  replacementPreviewSnapshot = null;
  renderReplacementPreview();
  previewStatus.textContent = '';
}

findInput.addEventListener('input', invalidateReplacementPreview);
replacementInput.addEventListener('input', invalidateReplacementPreview);

function renderReplacementPreview() {
  previewBox.replaceChildren();
  previewBox.hidden = !previewMatches.length;
  correctionActions.hidden = !previewMatches.length;
  const groupedMatches = new Map();
  for (const match of previewMatches) {
    if (!groupedMatches.has(match.segment_index)) groupedMatches.set(match.segment_index, []);
    groupedMatches.get(match.segment_index).push(match);
  }
  for (const [segmentIndex, matches] of groupedMatches) {
    const segment = replacementPreviewSnapshot?.segments[segmentIndex];
    const group = document.createElement('section');
    group.className = 'replacement-segment';
    group.setAttribute('aria-label', `第 ${segmentIndex + 1} 段匹配预览`);
    const heading = document.createElement('div');
    heading.className = 'replacement-segment-heading';
    const location = document.createElement('strong');
    location.textContent = `第 ${segmentIndex + 1} 段`;
    const speaker = document.createElement('span');
    speaker.className = 'replacement-speaker';
    speaker.textContent = `发言人：${segment?.speaker || matches[0].speaker || '未标注'}`;
    heading.append(location, speaker);
    const matchList = document.createElement('div');
    matchList.className = 'replacement-segment-matches';
    for (const match of matches) {
      const row = document.createElement('div');
      row.className = 'replacement-row';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.checked = true;
      checkbox.id = `replacement-match-${match.id}`;
      checkbox.dataset.matchId = match.id;
      checkbox.setAttribute('aria-label', `选择第 ${match.segment_index + 1} 段第 ${match.occurrence} 处命中修正`);
      const timestamp = document.createElement('button');
      timestamp.type = 'button';
      timestamp.className = 'replacement-seek';
      timestamp.dataset.matchStart = String(match.start);
      timestamp.dataset.meetingId = replacementPreviewMeetingId || '';
      timestamp.textContent = formatTimestamp(match.start);
      timestamp.title = `跳转并播放第 ${segmentIndex + 1} 段原声`;
      timestamp.setAttribute(
        'aria-label',
        `跳转并播放第 ${segmentIndex + 1} 段第 ${match.occurrence} 处命中，${formatTimestamp(match.start)}`,
      );
      const comparison = document.createElement('label');
      comparison.className = 'replacement-copy';
      comparison.htmlFor = checkbox.id;
      const occurrence = document.createElement('strong');
      occurrence.textContent = `命中 ${match.occurrence}`;
      comparison.append(occurrence);
      appendReplacementLine(comparison, '原文', match.before, match.match_start, match.match_end);
      appendReplacementLine(
        comparison,
        '修订',
        match.after,
        match.match_start,
        match.match_start + replacementInput.value.length,
      );
      row.append(checkbox, timestamp, comparison);
      matchList.append(row);
    }
    group.append(heading, matchList);
    previewBox.append(group);
  }
}

previewBox.addEventListener('click', (event) => {
  const timestamp = event.target.closest('button[data-match-start]');
  if (
    !timestamp
    || meetingSelectionPending
    || !timestamp.dataset.meetingId
    || timestamp.dataset.meetingId !== activeMeetingId
    || timestamp.dataset.meetingId !== replacementPreviewMeetingId
  ) return;
  seekTo(timestamp.dataset.matchStart);
});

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
  if (applyButton.disabled) return;
  const previewId = previewRequestId;
  const meetingId = replacementPreviewMeetingId;
  const selectionRequestId = meetingSelectionRequestId;
  if (!meetingId || !isMeetingSelectionCurrent(meetingId, selectionRequestId)) return;
  const find = findInput.value;
  const replacement = replacementInput.value;
  const selected = [...previewBox.querySelectorAll('input[data-match-id]:checked')]
    .map((checkbox) => checkbox.dataset.matchId);
  if (!selected.length) {
    previewStatus.textContent = '请至少选择一处匹配。';
    return;
  }
  applyButton.disabled = true;
  cancelPreviewButton.disabled = true;
  try {
    await saveCurrentTranscript();
    if (!isMeetingSelectionCurrent(meetingId, selectionRequestId)) return;
    const selectedNow = [...previewBox.querySelectorAll('input[data-match-id]:checked')]
      .map((checkbox) => checkbox.dataset.matchId);
    if (
      previewId !== previewRequestId
      || findInput.value !== find
      || replacementInput.value !== replacement
      || selectedNow.length !== selected.length
      || selectedNow.some((id, index) => id !== selected[index])
      || selected.some((id) => !previewMatches.some((match) => match.id === id))
    ) {
      previewStatus.textContent = '会议记录或预览已变化，请重新预览后修正。';
      return;
    }
    const result = await postJson('/api/replace/apply', {
      find,
      replacement,
      selected,
    });
    if (
      !isMeetingSelectionCurrent(meetingId, selectionRequestId)
      || previewId !== previewRequestId
    ) return;
    if (!Array.isArray(result.segments)) throw new Error('服务未返回修订后的会议记录。');
    replaceCurrentSegments(result.segments, { restoreDrafts: true });
    const replaced = Number(result.replaced ?? selected.length);
    undoButton.disabled = replaced === 0;
    invalidateReplacementPreview();
    previewStatus.textContent = `已修正 ${replaced} 处。`;
    renderSegments();
    scheduleSearch();
    if (result.topic_chapters_invalidated && !chaptersDirty) await loadTopicChapters();
    if (!isMeetingSelectionCurrent(meetingId, selectionRequestId)) return;
    setStatus(`已修正 ${replaced} 处，时间戳和说话人信息保持原样。`);
  } catch (error) {
    setStatus(error.message || '修正失败，请重试。', true);
  } finally {
    applyButton.disabled = false;
    cancelPreviewButton.disabled = false;
  }
}

async function undoReplacements() {
  try {
    await saveCurrentTranscript();
    const result = await postJson('/api/undo', {});
    if (!result.undone || !Array.isArray(result.segments)) {
      undoButton.disabled = true;
      setStatus('没有可撤销的修正。');
      return;
    }
    replaceCurrentSegments(result.segments, { restoreDrafts: true });
    undoButton.disabled = true;
    invalidateReplacementPreview();
    renderSegments();
    scheduleSearch();
    if (result.topic_chapters_invalidated && !chaptersDirty) await loadTopicChapters();
    setStatus('已撤销上次批量修正。');
  } catch (error) {
    setStatus(error.message || '撤销失败，请重试。', true);
  }
}

function replaceCurrentSegments(receivedSegments, { restoreDrafts = false } = {}) {
  invalidateQuotePreview();
  invalidateRangeWavPreview();
  invalidateSpeakerMergePreview();
  invalidateSpeakerStats();
  selectedQuoteSegments.clear();
  transcriptSelectedQuoteSegments.clear();
  selectedTranslationSegments.clear();
  if (!restoreDrafts) writeTranscriptDrafts([]);
  segments.splice(0, segments.length, ...receivedSegments.map((segment) => ({
    id: segment.id,
    start: Number(segment.start ?? 0),
    end: Number(segment.end ?? segment.start ?? 0),
    text: String(segment.text ?? ''),
    speaker: String(segment.speaker ?? ''),
    translation: String(segment.translation ?? ''),
    translation_language: String(segment.translation_language ?? ''),
    editing: false,
  })));
  mergeSpeakerNames(speakers);
  selectedSpeakerSegments.clear();
  if (restoreDrafts) restoreTranscriptDrafts();
}

async function getJson(path, meetingId = undefined) {
  const response = await fetch(meetingRequestUrl(path, meetingId));
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

function meetingRequestUrl(path, meetingId = undefined) {
  const targetMeetingId = meetingId === undefined
    ? activeMeetingId ?? readMeetingResultUrlState().meetingId
    : meetingId;
  if (!targetMeetingId || path === '/api/meetings/select' || path === '/api/replace/apply') return path;
  const requestUrl = new URL(path, window.location.origin);
  requestUrl.searchParams.set('meeting', targetMeetingId);
  return `${requestUrl.pathname}${requestUrl.search}${requestUrl.hash}`;
}

function meetingRequestQuery(path, meetingId = undefined) {
  const targetMeetingId = meetingId === undefined
    ? activeMeetingId ?? readMeetingResultUrlState().meetingId
    : meetingId;
  if (!targetMeetingId) return '';
  const separator = path.includes('?') ? '&' : '?';
  const query = new URLSearchParams({ meeting: targetMeetingId });
  return `${separator}${query}`;
}

function readMeetingResultUrlState() {
  const parameters = new URLSearchParams(window.location.search);
  return {
    meetingId: parameters.get('meeting')?.trim() || '',
    speaker: parameters.get('speaker'),
    format: parameters.get('format'),
  };
}

async function initializeApplication() {
  const urlState = readMeetingResultUrlState();
  if (urlState.meetingId) {
    try {
      await postJson('/api/meetings/select', { meeting_id: urlState.meetingId });
    } catch (error) {
      showMeetingLinkError(error);
      return;
    }
  }

  const transcriptPromise = restoreTranscript(urlState.meetingId || undefined);
  refreshActionItems({ refreshAssignees: true });
  refreshDecisions();
  refreshMeetings();
  if (!await transcriptPromise) return;

  applyMeetingResultUrlState(urlState);
  applicationReadyForUrlSync = true;
  syncMeetingResultUrl();
}

function applyMeetingResultUrlState(urlState) {
  const speakerIsEncodedName = urlState.speaker?.startsWith('name:') === true;
  const speakerName = speakerIsEncodedName
    ? urlState.speaker.slice(5)
    : urlState.speaker;
  if (!speakerIsEncodedName && speakerName === 'unlabeled') {
    speakerFilter.value = 'unlabeled';
  } else if (speakerName && (speakerIsEncodedName || speakerName !== 'all')) {
    const speakerValue = `speaker:${speakerName}`;
    speakerFilter.value = [...speakerFilter.options]
      .some((option) => option.value === speakerValue) ? speakerValue : 'all';
  } else {
    speakerFilter.value = 'all';
  }
  speakerFilter.dispatchEvent(new Event('change', { bubbles: true }));

  const validFormat = ['txt', 'markdown', 'srt', 'vtt'];
  speakerExportFormat.value = validFormat.includes(urlState.format)
    ? urlState.format
    : 'txt';
  speakerExportFormat.dispatchEvent(new Event('change', { bubbles: true }));
}

function syncMeetingResultUrl() {
  if (!applicationReadyForUrlSync) return;
  const parameters = new URLSearchParams(window.location.search);
  if (activeMeetingId && activeMeetingId !== 'legacy') {
    parameters.set('meeting', activeMeetingId);
  } else {
    parameters.delete('meeting');
  }

  const filterValue = speakerFilter.value || 'all';
  parameters.delete('speaker');
  if (filterValue === 'unlabeled') {
    parameters.set('speaker', 'unlabeled');
  } else if (filterValue.startsWith('speaker:')) {
    const speakerName = filterValue.slice(8);
    parameters.set(
      'speaker',
      ['all', 'unlabeled'].includes(speakerName) || speakerName.startsWith('name:')
        ? `name:${speakerName}`
        : speakerName,
    );
  }

  if (speakerExportFormat.value && speakerExportFormat.value !== 'txt') {
    parameters.set('format', speakerExportFormat.value);
  } else {
    parameters.delete('format');
  }

  const query = parameters.toString();
  const url = `${window.location.pathname}${query ? `?${query}` : ''}${window.location.hash}`;
  window.history.replaceState(window.history.state, '', url);
}

function showMeetingLinkError(error) {
  const link = document.createElement('a');
  link.href = '/';
  link.textContent = '返回工作台首页';
  statusBox.replaceChildren(
    document.createTextNode(`无法打开链接中的会议：${error.message || '未找到该会议'}。`),
    document.createTextNode(' '),
    link,
  );
  statusBox.classList.add('error');
}

async function postJson(path, payload) {
  const response = await fetch(meetingRequestUrl(path), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

async function patchJson(path, payload) {
  const response = await fetch(meetingRequestUrl(path), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

async function deleteJson(path) {
  const response = await fetch(meetingRequestUrl(path), { method: 'DELETE' });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || result.error || '请求失败。');
  return result;
}

async function refreshMeetings() {
  const requestId = ++meetingsRequestId;
  try {
    const result = await getJson('/api/meetings');
    if (requestId !== meetingsRequestId) return;
    const selectedId = meetingSearchSelect.value;
    const selectedSpeaker = meetingSearchSpeaker.value;
    meetingSearchSelect.replaceChildren(new Option('全部会议', ''));
    meetingSearchSpeaker.replaceChildren(new Option('全部发言人', ''));
    const speakerNames = new Set();
    for (const meeting of Array.isArray(result.meetings) ? result.meetings : []) {
      const option = new Option(
        [meeting.meeting_name || '未命名会议', meeting.meeting_date].filter(Boolean).join(' · '),
        meeting.id,
      );
      meetingSearchSelect.add(option);
      for (const speaker of Array.isArray(meeting.speakers) ? meeting.speakers : []) {
        if (typeof speaker === 'string' && speaker.trim()) speakerNames.add(speaker.trim());
      }
    }
    for (const speaker of [...speakerNames].sort((first, second) => first.localeCompare(second))) {
      meetingSearchSpeaker.add(new Option(speaker, speaker));
    }
    meetingSearchSelect.value = [...meetingSearchSelect.options]
      .some((option) => option.value === selectedId) ? selectedId : '';
    meetingSearchSpeaker.value = [...meetingSearchSpeaker.options]
      .some((option) => option.value === selectedSpeaker) ? selectedSpeaker : '';
  } catch (error) {
    if (requestId === meetingsRequestId) {
      meetingSearchStatus.textContent = error.message || '读取会议列表失败。';
    }
  }
}

function scheduleMeetingSearch() {
  const requestId = ++meetingSearchRequestId;
  clearTimeout(meetingSearchTimer);
  const query = meetingSearchInput.value.trim();
  if (!query) {
    meetingSearchResultsData = [];
    meetingSearchResults.replaceChildren();
    meetingSearchResults.hidden = true;
    meetingSearchEmpty.hidden = true;
    meetingSearchCount.textContent = '';
    meetingSearchStatus.textContent = '';
    return;
  }
  meetingSearchStatus.textContent = '正在搜索会议…';
  meetingSearchTimer = setTimeout(() => runMeetingSearch(requestId), 180);
}

async function runMeetingSearch(requestId) {
  const query = meetingSearchInput.value.trim();
  if (!query) return;
  try {
    const result = await postJson('/api/search/all', {
      query,
      meeting_id: meetingSearchSelect.value || null,
      speaker: meetingSearchSpeaker.value || null,
      date_from: meetingSearchDateFrom.value || null,
      date_to: meetingSearchDateTo.value || null,
    });
    if (requestId !== meetingSearchRequestId || query !== meetingSearchInput.value.trim()) return;
    meetingSearchResultsData = Array.isArray(result.results) ? result.results : [];
    renderMeetingSearchResults(Number(result.count ?? meetingSearchResultsData.length));
    meetingSearchStatus.textContent = meetingSearchResultsData.length ? '' : '没有找到匹配内容。';
  } catch (error) {
    if (requestId !== meetingSearchRequestId) return;
    meetingSearchResultsData = [];
    renderMeetingSearchResults(0);
    meetingSearchStatus.textContent = error.message || '跨会议搜索失败，请重试。';
  }
}

function renderMeetingSearchResults(count) {
  meetingSearchResults.replaceChildren();
  meetingSearchCount.textContent = meetingSearchInput.value.trim() ? `${count} 处` : '';
  meetingSearchResults.hidden = meetingSearchResultsData.length === 0;
  meetingSearchEmpty.hidden = meetingSearchResultsData.length > 0
    || !meetingSearchInput.value.trim();
  meetingSearchResultsData.forEach((result, index) => {
    const button = document.createElement('button');
    button.className = 'meeting-search-result';
    button.type = 'button';
    button.dataset.resultIndex = String(index);
    button.dataset.searchResult = '';
    button.dataset.meetingId = String(result.meeting_id || '');
    button.dataset.start = String(result.start ?? '');
    const heading = document.createElement('span');
    heading.className = 'meeting-search-result-heading';
    const meeting = document.createElement('strong');
    meeting.textContent = result.meeting_name || '未命名会议';
    const date = document.createElement('time');
    date.textContent = result.meeting_date || '';
    const time = document.createElement('time');
    time.className = 'meeting-search-result-time';
    time.textContent = formatTimestamp(result.start);
    if (!isValidTimestamp(result.start)) {
      time.classList.add('is-unavailable');
      time.setAttribute('aria-label', '无可用时间戳');
      time.title = result.timestamp_message || '该命中片段无法跳转播放';
    }
    heading.append(meeting, date, time);
    const context = document.createElement('span');
    context.className = 'meeting-search-result-context';
    appendContextMarkup(context, result.context || result.text || '');
    if (result.speaker) {
      const speaker = document.createElement('span');
      speaker.className = 'meeting-search-result-speaker';
      speaker.textContent = result.speaker;
      button.append(heading, speaker, context);
    } else {
      button.append(heading, context);
    }
    meetingSearchResults.append(button);
  });
}

async function selectMeetingForSearch(meetingId) {
  await applicationInitialization;
  if (!meetingId || meetingId === activeMeetingId) return;
  const selectionRequestId = ++meetingSelectionRequestId;
  meetingSelectionPending = true;
  meetingSelectionQueue = meetingSelectionQueue.catch(() => {}).then(async () => {
    if (selectionRequestId !== meetingSelectionRequestId || meetingId === activeMeetingId) return;
    await saveCurrentTranscript();
    if (selectionRequestId !== meetingSelectionRequestId) return;

    const targetTranscript = await getJson('/api/transcript', meetingId);
    if (!Array.isArray(targetTranscript.segments)) {
      throw new Error('已保存的会议记录格式无效。');
    }
    if (selectionRequestId !== meetingSelectionRequestId) return;

    await postJson('/api/meetings/select', { meeting_id: meetingId });
    if (selectionRequestId !== meetingSelectionRequestId) return;
    speakerFilter.value = 'all';
    speakerExportFormat.value = 'txt';
    if (!await restoreTranscript(meetingId, selectionRequestId, targetTranscript)) {
      throw new Error('切换会议后无法读取会议记录。');
    }

    stopSegmentLoop();
    resetChapterMarkerCreationTime();
    invalidateFollowUpDraft();
    invalidateReplacementPreview();
    searchRequestId += 1;
    clearTimeout(searchTimer);
    searchPending = false;
    allSearchMatches = [];
    searchMatches = [];
    activeSearchIndex = -1;
    transcriptSelectedQuoteSegments.clear();
    renderSearchResults(0);
    updateQuoteExportUI();
    updateSearchVisibility();
    updateSpeakerExportControls();
    invalidateSubtitleExportContext();
    mediaRevision += 1;
    cancelPendingSeek();
    activePlayer?.pause();
    clearPlaybackLocation();
    speakerFilter.dispatchEvent(new Event('change', { bubbles: true }));
    speakerExportFormat.dispatchEvent(new Event('change', { bubbles: true }));
    syncMeetingResultUrl();
    await Promise.all([
      refreshActionItems({ refreshAssignees: true }),
      refreshDecisions(),
    ]);
  }).finally(() => {
    if (selectionRequestId === meetingSelectionRequestId) meetingSelectionPending = false;
  });
  return meetingSelectionQueue;
}

async function openMeetingSearchResult(result) {
  try {
    meetingSearchStatus.textContent = `正在打开“${result.meeting_name || '未命名会议'}”…`;
    await selectMeetingForSearch(result.meeting_id);
    if (activeMeetingId !== result.meeting_id) return;
    const transcriptHint = focusTranscriptSegment(result.segment_index)
      ? '已在转写中显示命中片段。'
      : '请在转写中查看命中内容。';
    if (!activePlayer.src) {
      meetingSearchStatus.textContent = `已打开“${result.meeting_name || '未命名会议'}”，但该会议没有可播放的录音，无法定位命中内容的播放时间。${transcriptHint}`;
      return;
    }
    if (!isValidTimestamp(result.start)) {
      meetingSearchStatus.textContent = `已打开“${result.meeting_name || '未命名会议'}”，该命中片段没有可用的时间戳，无法定位播放。${transcriptHint}`;
      return;
    }
    seekTo(result.start);
    meetingSearchStatus.textContent = `已定位到“${result.meeting_name || '未命名会议'}”的 ${formatTimestamp(result.start)}。`;
  } catch (error) {
    const message = error.message || '打开搜索结果失败。';
    meetingSearchStatus.textContent = message;
    if (message === '未找到该会议') showMeetingLinkError(error);
  }
}

async function restoreTranscript(meetingId = undefined, selectionRequestId = null, loadedTranscript = null) {
  invalidateRangeWavPreview();
  rangeWavMeetingLoading = true;
  updateRangeWavUI();
  try {
    const result = loadedTranscript || await getJson('/api/transcript', meetingId);
    if (!Array.isArray(result.segments)) throw new Error('已保存的会议记录格式无效。');
    if (selectionRequestId !== null && selectionRequestId !== meetingSelectionRequestId) {
      rangeWavMeetingLoading = false;
      updateRangeWavUI();
      return false;
    }
    if (meetingId !== undefined && (result.meeting_id || 'legacy') !== meetingId) {
      throw new Error('会议记录与所选会议不匹配。');
    }
    rangeWavMeetingLoading = false;
    if (activeMeetingId !== (result.meeting_id || 'legacy')) invalidateSubtitleExportContext();
    activeMeetingId = result.meeting_id || 'legacy';
    resetTimeRange();
    audioAvailable = result.audio_available === true;
    if (audioAvailable) restoreSavedPlayer(result.meeting_name);
    else clearSavedPlayer();
    restoreSpeakerColors(result.speaker_colors);
    speakers.splice(0, speakers.length, ...(Array.isArray(result.speakers) ? result.speakers : []));
    replaceCurrentSegments(result.segments, { restoreDrafts: true });
    speakerStats = Array.isArray(result.speaker_stats) ? result.speaker_stats : null;
    undoButton.disabled = result.can_undo !== true;
    transcriptCard.hidden = !segments.length;
    renderSegments();
    await loadMinutes();
    await loadTopicChapters();
    await loadChapterMarkers();
    return true;
  } catch (error) {
    rangeWavMeetingLoading = false;
    updateRangeWavUI();
    setStatus(error.message || '读取已保存的会议记录失败。', true);
    return false;
  }
}

function restoreSavedPlayer(meetingName) {
  mediaRevision += 1;
  cancelPendingSeek();
  invalidateQuotePreview();
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = null;
  const name = String(meetingName || '已保存的录音');
  const isVideo = /\.(mp4|mov|mkv|webm)$/i.test(name);
  activePlayer = isVideo ? videoPlayer : audioPlayer;
  audioPlayer.hidden = isVideo;
  videoPlayer.hidden = !isVideo;
  activePlayer.src = '/api/audio' + meetingRequestQuery('/api/audio');
  activePlayer.load();
  playerCard.hidden = false;
  fileName.textContent = name;
  fileSize.textContent = '';
}

function clearSavedPlayer() {
  mediaRevision += 1;
  cancelPendingSeek();
  invalidateQuotePreview();
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = null;
  for (const player of [audioPlayer, videoPlayer]) {
    player.pause();
    player.removeAttribute('src');
    player.load();
  }
  activePlayer = audioPlayer;
  audioPlayer.hidden = false;
  videoPlayer.hidden = true;
  playerCard.hidden = true;
  fileSize.textContent = '';
  clearPlaybackLocation();
}

function scheduleSave() {
  invalidateSpeakerMergePreview();
  transcriptRevision += 1;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    saveTimer = null;
    saveTranscript().catch((error) => setStatus(error.message || '保存失败，请重试。', true));
  }, 300);
}

function transcriptDraftStorageKey(meetingId = activeMeetingId) {
  return meetingId ? `meeting-transcript-studio:drafts:${meetingId}` : null;
}

function readTranscriptDrafts() {
  const key = transcriptDraftStorageKey();
  if (!key) return [];
  try {
    const drafts = JSON.parse(localStorage.getItem(key) || '[]');
    return Array.isArray(drafts) ? drafts : [];
  } catch {
    return [];
  }
}

function writeTranscriptDrafts(drafts) {
  const key = transcriptDraftStorageKey();
  if (!key) return;
  try {
    if (drafts.length) localStorage.setItem(key, JSON.stringify(drafts));
    else localStorage.removeItem(key);
  } catch {}
}

function transcriptDraftMatchesSegment(draft, segment, index) {
  return draft.index === index
    && draft.start === segment.start
    && draft.end === segment.end
    && draft.speaker === segment.speaker
    && draft.originalText === segment.text
    && typeof draft.text === 'string';
}

function saveTranscriptDraft(segment) {
  const index = segments.indexOf(segment);
  if (index < 0) return;
  const drafts = readTranscriptDrafts().filter((draft) => draft.index !== index);
  if (segment.textDraft !== segment.text) {
    drafts.push({
      index,
      start: segment.start,
      end: segment.end,
      speaker: segment.speaker,
      originalText: segment.text,
      text: segment.textDraft,
    });
  }
  writeTranscriptDrafts(drafts);
}

function removeTranscriptDraft(index) {
  if (index < 0) return;
  writeTranscriptDrafts(readTranscriptDrafts().filter((draft) => draft.index !== index));
}

function restoreTranscriptDrafts() {
  const drafts = readTranscriptDrafts();
  const validDrafts = [];
  for (const draft of drafts) {
    const segment = Number.isInteger(draft.index) ? segments[draft.index] : null;
    if (!segment || !transcriptDraftMatchesSegment(draft, segment, draft.index)) continue;
    segment.textDraft = draft.text;
    segment.editing = true;
    validDrafts.push(draft);
  }
  writeTranscriptDrafts(validDrafts);
}

function transcriptSaveSnapshot(includeDrafts = false) {
  const savedDrafts = [];
  const snapshot = segments.map((segment, index) => {
    const text = includeDrafts ? segment.textDraft ?? segment.text : segment.text;
    if (includeDrafts && segment.textDraft !== undefined) {
      savedDrafts.push({ segment, index, text });
    }
    return {
      id: segment.id,
      start: segment.start,
      end: segment.end,
      text,
      speaker: segment.speaker,
      translation: segment.translation || '',
      translation_language: segment.translation_language || '',
    };
  });
  return {
    payload: {
      segments: snapshot,
      speakers: [...speakers],
      speaker_colors: { ...speakerColors },
    },
    savedDrafts,
  };
}

function reconcileSavedTranscriptDrafts(savedDrafts) {
  for (const { segment, index, text } of savedDrafts) {
    if (segments[index] !== segment) continue;
    segment.text = text;
    if (segment.textDraft === text) {
      delete segment.textDraft;
      removeTranscriptDraft(index);
    } else if (segment.textDraft !== undefined) {
      saveTranscriptDraft(segment);
    }
  }
}

function flushPendingTranscriptSave() {
  clearTimeout(saveTimer);
  saveTimer = null;
  if (savedTranscriptRevision >= transcriptRevision) return;

  const body = JSON.stringify(transcriptSaveSnapshot().payload);
  try {
    if (navigator.sendBeacon?.(
      meetingRequestUrl('/api/transcript/save'),
      new Blob([body], { type: 'application/json' }),
    )) return;
  } catch {}

  try {
    const request = new XMLHttpRequest();
    request.open('POST', meetingRequestUrl('/api/transcript/save'), false);
    request.setRequestHeader('Content-Type', 'application/json');
    request.send(body);
  } catch {}
}

window.addEventListener('pagehide', flushPendingTranscriptSave);

function saveTranscript({ includeDrafts = false } = {}) {
  clearTimeout(saveTimer);
  saveTimer = null;
  const request = saveQueue.catch(() => {}).then(async () => {
    const revision = transcriptRevision;
    const { payload, savedDrafts } = transcriptSaveSnapshot(includeDrafts);
    const result = await postJson('/api/transcript/save', payload);
    if (includeDrafts) reconcileSavedTranscriptDrafts(savedDrafts);
    savedTranscriptRevision = Math.max(savedTranscriptRevision, revision);
    if (result.topic_chapters_invalidated && !chaptersDirty) await loadTopicChapters();
    return revision;
  });
  saveQueue = request;
  return request;
}

function saveTranscriptText(segment, text) {
  clearTimeout(saveTimer);
  saveTimer = null;
  transcriptRevision += 1;
  const request = saveQueue.catch(() => {}).then(async () => {
    const index = segments.indexOf(segment);
    if (index < 0) throw new Error('段落已发生变化，请刷新后重试。');
    const revision = transcriptRevision;
    const payload = transcriptSaveSnapshot().payload;
    payload.segments[index].text = text;
    const result = await postJson('/api/transcript/save', payload);
    segment.text = text;
    if (segment.textDraft === text) {
      delete segment.textDraft;
      removeTranscriptDraft(index);
    } else if (segment.textDraft !== undefined) {
      saveTranscriptDraft(segment);
    }
    savedTranscriptRevision = Math.max(savedTranscriptRevision, revision);
    if (result.topic_chapters_invalidated && !chaptersDirty) await loadTopicChapters();
    return revision;
  });
  saveQueue = request;
  return request;
}

async function saveCurrentTranscript() {
  let savedRevision;
  do {
    savedRevision = await saveTranscript({ includeDrafts: true });
  } while (savedRevision !== transcriptRevision);
}

searchPrevious.addEventListener('click', () => moveSearchResult(-1));
searchNext.addEventListener('click', () => moveSearchResult(1));
clearSearchButton.addEventListener('click', () => {
  searchInput.value = '';
  updateSearchVisibility();
  scheduleSearch();
  searchInput.focus();
});
searchResultsBox.addEventListener('click', (event) => {
  const resultButton = event.target.closest('[data-result-index]');
  if (resultButton) focusSearchResult(Number(resultButton.dataset.resultIndex));
});
searchResultsBox.addEventListener('change', (event) => {
  const checkbox = event.target.closest('[data-quote-select]');
  if (!checkbox) return;
  const index = Number(checkbox.dataset.quoteSelect);
  if (checkbox.checked) transcriptSelectedQuoteSegments.add(index);
  else transcriptSelectedQuoteSegments.delete(index);
  transcriptQuoteStatus.textContent = '';
  updateQuoteExportUI();
});
transcriptQuoteCopyButton.addEventListener('click', async () => {
  try {
    await copyText(transcriptQuotePreviewText.value);
    transcriptQuoteStatus.textContent = '已复制所选引用。';
  } catch (error) {
    transcriptQuoteStatus.textContent = error.message || '复制引用失败，请重试。';
  }
});
transcriptQuoteDownloadButton.addEventListener('click', () => {
  const blob = new Blob([transcriptQuotePreviewText.value], { type: 'text/plain;charset=utf-8' });
  downloadUrl(URL.createObjectURL(blob), '会议关键词引用.txt', true);
  transcriptQuoteStatus.textContent = '已下载所选引用。';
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
  try {
    await copyText(text);
    setStatus('已复制全部会议记录。');
  } catch (error) {
    setStatus(error.message || '复制会议记录失败，请重试。', true);
  }
});

document.querySelector('.export-button').addEventListener('click', () => exportTranscript());
markdownExportButton.addEventListener('click', () => exportTranscript('md'));
srtExportButton.addEventListener('click', () => exportTranscript('srt'));
vttExportButton.addEventListener('click', () => exportTranscript('vtt'));
speakerExportButton.addEventListener('click', exportSpeakerTranscript);
timeRangeExportButton.addEventListener('click', exportTimeRangeTranscript);

chapterList.addEventListener('click', (event) => {
  const button = event.target.closest('[data-chapter-action="seek"]');
  if (!button) return;
  const item = button.closest('.chapter-item');
  const marker = chapterMarkers.find(({ id }) => id === item?.dataset.markerId);
  if (marker) focusTranscriptAt(marker.time);
});

document.querySelector('#export-chapters')?.addEventListener('click', async () => {
  try {
    const response = await fetch(meetingRequestUrl('/api/chapter-markers.md'));
    if (!response.ok) {
      const body = await response.text();
      let message = body;
      try {
        const result = JSON.parse(body);
        message = result.detail || result.error || body;
      } catch {
        // Keep a plain-text error response as-is.
      }
      throw new Error(message || '章节目录导出失败。');
    }
    downloadUrl(
      URL.createObjectURL(await response.blob()),
      '会议章节目录.md',
      true,
    );
    setStatus('已导出会议章节 Markdown 目录。');
  } catch (error) {
    setStatus(error.message || '章节目录导出失败，请重试。', true);
  }
});

selectAllTranslationButton.addEventListener('click', () => {
  if (selectedTranslationSegments.size === segments.length) {
    selectedTranslationSegments.clear();
  } else {
    selectedTranslationSegments.clear();
    segments.forEach((_, index) => selectedTranslationSegments.add(index));
  }
  renderSegments();
});

translateSelectedButton.addEventListener('click', translateSelectedSegments);
exportBilingualButton.addEventListener('click', exportBilingualSubtitles);
translationLanguage.addEventListener('change', updateTranslationSelectionUI);

async function translateSelectedSegments() {
  const indexes = [...selectedTranslationSegments].filter((index) => segments[index]);
  if (!indexes.length) {
    setTranslationStatus('请先勾选要翻译的片段。', true);
    return;
  }
  const targetLanguage = translationLanguage.value;
  const sourceLanguage = translationSourceLanguage.value;
  const requested = indexes.map((index) => ({ index, segment: segments[index], text: segments[index].text }));
  translateSelectedButton.disabled = true;
  exportBilingualButton.disabled = true;
  setTranslationStatus(`正在翻译 ${indexes.length} 段…`);
  try {
    await saveCurrentTranscript();
    const result = await postJson('/api/translate', {
      target_language: targetLanguage,
      source_language: sourceLanguage,
      segments: requested.map(({ index, segment }) => ({
        id: String(index),
        start: segment.start,
        end: segment.end,
        text: segment.text,
      })),
    });
    if (!Array.isArray(result.translations)) throw new Error('服务未返回有效的译文。');
    const translated = new Map(result.translations.map((item) => [String(item.id), String(item.text ?? '')]));
    let count = 0;
    for (const { index, segment, text } of requested) {
      const translation = translated.get(String(index));
      if (translation === undefined || segments[index] !== segment || segment.text !== text) continue;
      segment.translation = translation;
      segment.translation_language = targetLanguage;
      segment.translationEditing = false;
      count += 1;
    }
    scheduleSave();
    renderSegments();
    setTranslationStatus(`已翻译 ${count} 段，可在对应片段中编辑译文。`);
    updateTranslationSelectionUI();
  } catch (error) {
    setTranslationStatus(error.message || '翻译失败，请重试。', true);
  } finally {
    updateTranslationSelectionUI();
  }
}

async function exportBilingualSubtitles() {
  const translatedSegments = segments.filter((segment) => (
    segment.translation_language === translationLanguage.value
    && String(segment.translation || '').trim()
  ));
  if (!translatedSegments.length) {
    setTranslationStatus('当前目标语言下还没有可导出的译文。', true);
    return;
  }
  try {
    await saveCurrentTranscript();
    const response = await fetch(meetingRequestUrl('/api/export/bilingual'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        format: 'srt',
        segments: translatedSegments.map((segment, index) => ({
          id: String(index),
          start: segment.start,
          end: segment.end,
          text: segment.text,
          translation: segment.translation,
        })),
      }),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '导出双语字幕失败。');
    }
    const url = URL.createObjectURL(await response.blob());
    const download = document.createElement('a');
    download.href = url;
    download.download = '会议双语字幕.srt';
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setTranslationStatus(`已导出 ${translatedSegments.length} 段双语 SRT，原文和译文共用原时间轴。`);
  } catch (error) {
    setTranslationStatus(error.message || '导出双语字幕失败，请重试。', true);
  }
}

function updateTranslationSelectionUI() {
  const count = selectedTranslationSegments.size;
  translationSelectionCount.textContent = `已选择 ${count} 段`;
  translateSelectedButton.disabled = count === 0;
  selectAllTranslationButton.textContent = segments.length > 0 && count === segments.length ? '清空选择' : '全选片段';
  exportBilingualButton.disabled = !segments.some((segment) => (
    segment.translation_language === translationLanguage.value
    && String(segment.translation || '').trim()
  ));
}

function setTranslationStatus(message, isError = false) {
  translationStatus.textContent = message;
  translationStatus.classList.toggle('error', isError);
}

function translationLanguageName(code) {
  return ({ en: '英语', zh: '简体中文', 'zh-CN': '简体中文', ja: '日语', ko: '韩语', fr: '法语', de: '德语', es: '西班牙语' })[code] || code;
}

function sanitizeSpeakerExportFilename(value, fallback) {
  const filename = String(value || '')
    .replace(/[\u0000-\u001f\u007f/\\:*?"<>|]/g, '_')
    .replace(/^\.+/, '')
    .trim()
    .replace(/[. ]+$/, '')
    .slice(0, 160);
  return filename || fallback;
}

function speakerExportFilename(response, fallbackName, formatName = 'txt') {
  const extension = ({ markdown: 'md', md: 'md', srt: 'srt', vtt: 'vtt' })[formatName]
    || 'txt';
  const fallback = sanitizeSpeakerExportFilename(
    `${fallbackName || 'search-results'}-transcript.${extension}`,
    `search-results-transcript.${extension}`,
  );
  const disposition = response.headers.get('Content-Disposition') || '';
  const encodedFilename = disposition.match(/(?:^|;)\s*filename\*\s*=\s*([^;]+)/i)?.[1];
  if (encodedFilename) {
    const encodedValue = encodedFilename.trim().replace(/^"|"$/g, '');
    const encodedParts = encodedValue.match(/^([^']*)'[^']*'(.*)$/);
    if (encodedParts?.[1].toLowerCase() === 'utf-8') {
      try {
        return sanitizeSpeakerExportFilename(decodeURIComponent(encodedParts[2]), fallback);
      } catch {
      }
    }
  }

  const plainFilename = disposition.match(/(?:^|;)\s*filename\s*=\s*("(?:\\.|[^"])*"|[^;]+)/i)?.[1];
  if (plainFilename) {
    const unquoted = plainFilename.trim().replace(/^"|"$/g, '').replace(/\\(.)/g, '$1');
    return sanitizeSpeakerExportFilename(unquoted, fallback);
  }
  return fallback;
}

function subtitleContentMatchesFormat(content, format) {
  if (format === 'srt') {
    return /^\uFEFF?1\r?\n\d{2,}:\d{2}:\d{2},\d{3} --> \d{2,}:\d{2}:\d{2},\d{3}\r?\n/.test(content);
  }
  return /^\uFEFF?WEBVTT(?:[ \t][^\r\n]*)?\r?\n/.test(content);
}

async function downloadSubtitleExport(request) {
  if (subtitleExportInProgress) return false;
  subtitleExportInProgress = true;
  clearPendingSubtitleExport();
  speakerExportRetryButton.disabled = true;
  try {
    if (request.meetingId !== activeMeetingId) {
      throw new Error('当前会议已切换，请切回发起导出时的会议后重试。');
    }

    const response = await fetch(meetingRequestUrl('/api/export'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: request.body,
    });
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || result.error || '字幕导出失败，请重试。');
    }

    const contentType = (response.headers.get('Content-Type') || '')
      .split(';', 1)[0]
      .trim()
      .toLowerCase();
    const expectedContentType = request.format === 'srt' ? 'application/x-subrip' : 'text/vtt';
    if (contentType !== expectedContentType) {
      throw new Error('服务器返回的字幕格式与所请求的格式不符，请重试。');
    }

    const blob = await response.blob();
    if (!blob.size) throw new Error('服务器返回了空字幕文件，请重试。');
    if (!subtitleContentMatchesFormat(await blob.text(), request.format)) {
      throw new Error('服务器返回的字幕内容格式无效，请重试。');
    }

    const filename = request.filenameForResponse
      ? request.filenameForResponse(response)
      : request.filename;
    downloadUrl(URL.createObjectURL(blob), filename, true);
    if (request.contextVersion === subtitleExportContextVersion) {
      setSpeakerExportStatus(request.successMessage);
    }
    return true;
  } catch (error) {
    if (request.contextVersion === subtitleExportContextVersion) {
      setPendingSubtitleExport(request);
      setSpeakerExportStatus(error.message || '字幕导出失败，请重试。', true);
    }
    return false;
  } finally {
    subtitleExportInProgress = false;
    speakerExportRetryButton.disabled = false;
  }
}

speakerExportRetryButton.addEventListener('click', async () => {
  if (!pendingSubtitleExport || subtitleExportInProgress) return;
  await downloadSubtitleExport(pendingSubtitleExport);
});

async function exportSpeakerTranscript() {
  const requestContextVersion = subtitleExportContextVersion;
  const meetingId = activeMeetingId;
  const filterValue = speakerFilter.value || 'all';
  const query = searchInput.value.trim();
  const speaker = filterValue.startsWith('speaker:') ? filterValue.slice(8).trim() : '';
  const unlabeled = filterValue === 'unlabeled';
  const { range } = readTimeRangeFilter();
  const timeRangeStart = timeRangeStartInput.value.trim();
  const timeRangeEnd = timeRangeEndInput.value.trim();
  const formatName = speakerExportFormat?.value || 'txt';
  const formatLabel = ({
    txt: 'TXT',
    markdown: 'Markdown',
    srt: 'SRT',
    vtt: 'WebVTT',
  })[formatName] || 'TXT';
  const canExport = Boolean(query)
    || Boolean(range)
    || unlabeled
    || (Boolean(speaker) && speakers.includes(speaker));
  if (!canExport) {
    updateSpeakerExportControls(true);
    return;
  }
  if (!segmentList.querySelector('.segment:not([hidden])')) {
    setSpeakerExportStatus(
      '没有找到符合筛选条件的转写片段，请检查关键词和筛选条件后重试',
      true,
    );
    return;
  }

  const exportContext = {
    filterValue,
    query,
    speaker,
    unlabeled,
    timeRangeStart,
    timeRangeEnd,
  };
  const contextLabel = [
    query ? `关键词“${query}”` : '',
    speaker ? `发言人“${speaker}”` : '',
    unlabeled ? '未标注片段' : '',
    range ? `时间 ${range.start}–${range.end} 秒` : '',
  ].filter(Boolean).join(' · ');
  const isCurrentContext = () => (
    speakerFilter.value === exportContext.filterValue
    && searchInput.value.trim() === exportContext.query
    && timeRangeStartInput.value.trim() === exportContext.timeRangeStart
    && timeRangeEndInput.value.trim() === exportContext.timeRangeEnd
  );

  speakerExporting = true;
  speakerExportButton.disabled = true;
  setSpeakerExportStatus(`正在导出（${contextLabel}）${formatLabel}…`);
  try {
    await saveCurrentTranscript();
    if (exportFormat.value === 'html' && !await saveMinutes()) return;
    const payload = { format: formatName };
    if (query) payload.query = query;
    if (speaker) payload.speaker = speaker;
    if (unlabeled) payload.unlabeled = true;
    if (range) {
      payload.start = range.start;
      payload.end = range.end;
    }
    if (formatName === 'srt' || formatName === 'vtt') {
      const fallbackName = speaker || (unlabeled ? 'unlabeled' : 'search-results');
      await downloadSubtitleExport({
        meetingId,
        format: formatName,
        body: JSON.stringify(payload),
        filenameForResponse: (response) => speakerExportFilename(response, fallbackName, formatName),
        successMessage: `已导出（${contextLabel}）${formatLabel}。`,
        contextVersion: requestContextVersion,
      });
      return;
    }
    const response = await fetch(meetingRequestUrl('/api/export', meetingId), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || result.error || '导出筛选结果失败，请重试。');
    }
    const blob = await response.blob();
    const filename = speakerExportFilename(
      response,
      speaker || (unlabeled ? 'unlabeled' : 'search-results'),
      formatName,
    );
    downloadUrl(URL.createObjectURL(blob), filename, true);
    if (isCurrentContext()) setSpeakerExportStatus(`已导出（${contextLabel}）${formatLabel}。`);
  } catch (error) {
    const message = error.message || '导出筛选结果失败，请重试。';
    if (isCurrentContext()) setSpeakerExportStatus(message, true);
  } finally {
    speakerExporting = false;
    if (isCurrentContext()) {
      const currentFilter = speakerFilter.value || 'all';
      const currentSpeaker = currentFilter.startsWith('speaker:') ? currentFilter.slice(8).trim() : '';
      speakerExportButton.disabled = !(
        searchInput.value.trim()
        || Boolean(readTimeRangeFilter().range)
        || currentFilter === 'unlabeled'
        || speakers.includes(currentSpeaker)
      );
    } else {
      updateSpeakerExportControls();
    }
  }
}

async function exportTranscript(format = exportFormat.value) {
  if (!segments.length) {
    setStatus('当前会议没有可导出的转录内容。', true);
    return;
  }
  const formatName = String(format).toLowerCase();
  const requestContextVersion = subtitleExportContextVersion;
  const subtitleRequest = formatName === 'srt' || formatName === 'vtt'
    ? {
      meetingId: activeMeetingId,
      format: formatName,
      body: JSON.stringify({ segments, format: formatName }),
      filename: `会议记录.${formatName}`,
      successMessage: formatName === 'srt' ? '已导出 字幕 SRT。' : '已导出 WebVTT 字幕。',
      contextVersion: requestContextVersion,
    }
    : null;
  try {
    await saveCurrentTranscript();
    if (subtitleRequest) {
      await downloadSubtitleExport(subtitleRequest);
      return;
    }
    const response = await fetch(meetingRequestUrl('/api/export'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segments, format }),
    });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || result.error || '导出失败。');
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const download = document.createElement('a');
    download.href = url;
    const extension = formatName === 'markdown' || formatName === 'md' ? 'md' : formatName;
    download.download = `会议记录.${extension}`;
    download.click();
    URL.revokeObjectURL(url);
    const formatLabels = {
      md: 'Markdown',
      markdown: 'Markdown',
      srt: '字幕 SRT',
      vtt: 'WebVTT 字幕',
    };
    const formatLabel = formatLabels[formatName]
      || exportFormat.options[exportFormat.selectedIndex]?.text
      || formatName;
    setStatus(`已导出 ${formatLabel}。`);
  } catch (error) {
    setStatus(error.message || '导出失败，请重试。', true);
  }
}

function appendHighlightedText(parent, text, query, sourceRange = null) {
  const highlights = [];
  if (query) {
    const lowerText = text.toLocaleLowerCase();
    const lowerQuery = query.toLocaleLowerCase();
    for (let found = lowerText.indexOf(lowerQuery); found >= 0;
      found = lowerText.indexOf(lowerQuery, found + query.length)) {
      highlights.push({ start: found, end: found + query.length, type: 'search' });
    }
  }
  if (sourceRange && sourceRange[0] >= 0 && sourceRange[1] > sourceRange[0]
      && sourceRange[1] <= text.length) {
    highlights.push({ start: sourceRange[0], end: sourceRange[1], type: 'source' });
  }
  if (!highlights.length) {
    parent.textContent = text;
    return;
  }

  const boundaries = [...new Set([0, text.length, ...highlights.flatMap(({ start, end }) => [start, end])])]
    .sort((left, right) => left - right);
  for (let index = 0; index < boundaries.length - 1; index += 1) {
    const start = boundaries[index];
    const end = boundaries[index + 1];
    const activeTypes = new Set(highlights
      .filter((highlight) => highlight.start <= start && highlight.end >= end)
      .map(({ type }) => type));
    if (!activeTypes.size) {
      parent.append(document.createTextNode(text.slice(start, end)));
      continue;
    }
    const mark = document.createElement('mark');
    if (activeTypes.has('source')) mark.classList.add('action-item-source-highlight');
    if (activeTypes.has('search')) mark.classList.add('transcript-search-highlight');
    mark.textContent = text.slice(start, end);
    parent.append(mark);
  }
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
  if (!isValidTimestamp(seconds)) return '无时间戳';
  const value = Math.floor(seconds);
  const minutes = Math.floor(value / 60);
  const remainingSeconds = value % 60;
  return `${String(minutes).padStart(2, '0')}:${String(remainingSeconds).padStart(2, '0')}`;
}

function isValidTimestamp(seconds) {
  return typeof seconds === 'number' && Number.isFinite(seconds) && seconds >= 0;
}

function formatChapterTimestamp(seconds) {
  const value = Math.max(0, Math.floor(Number(seconds) || 0));
  const hours = Math.floor(value / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  const remainingSeconds = value % 60;
  return [hours, minutes, remainingSeconds].map((part) => String(part).padStart(2, '0')).join(':');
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
    try {
      if (!document.execCommand('copy')) throw new Error('复制失败，请重试。');
    } finally {
      temporary.remove();
    }
  }
}

function setStatus(message, isError = false) {
  statusBox.textContent = message;
  statusBox.classList.toggle('error', isError);
}
