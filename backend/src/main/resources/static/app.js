const NODE_LABELS = {
  parse: '解析 docx',
  chunk: '分块',
  extract: 'LLM 抽取',
  validate: 'Schema 校验',
  proofread: '规则校对',
  to_xml: '生成 XML'
};

const state = { currentJobId: null, timer: null, polling: false, uploading: false, xmlJobId: null };
const $ = (selector) => document.querySelector(selector);
const MAX_FILE_BYTES = 20 * 1024 * 1024;
const FILE_HINT = '松开即上传 · 支持 20 MB 以内';
const DROP_TITLE = '拖入 .docx，或点击选择';

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
}

function parseJson(text) {
  try { return text ? JSON.parse(text) : null; } catch { return null; }
}

function statusLabel(status) {
  return ({
    QUEUED: '排队中', RUNNING: '运行中', SUCCEEDED: '已完成',
    FAILED: '失败', REVIEWED: '已复核', PENDING: '等待', SKIPPED: '跳过'
  })[status] || status || '—';
}

function statusClass(status) {
  return ({
    QUEUED: 'queued', RUNNING: 'running', SUCCEEDED: 'succeeded',
    FAILED: 'failed', REVIEWED: 'reviewed', PENDING: 'pending'
  })[status] || 'pending';
}

function formatTime(ms) {
  return ms ? new Date(ms).toLocaleString('zh-CN', { hour12: false }) : '—';
}

function formatDuration(ms) {
  if (!ms) return '';
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
}

function severityLabel(severity) {
  return ({ error: '错误', warning: '警告', info: '提示' })[severity] || '提示';
}

function toast(message) {
  const el = $('#toast');
  el.textContent = message;
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 3500);
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let message = response.statusText || `HTTP ${response.status}`;
    try {
      const data = await response.json();
      if (data && data.error) message = data.error;
    } catch {}
    throw new Error(message);
  }
  return response;
}

const fileInput = $('#file');
const dropZone = $('#drop');
const dropTitle = $('#drop-title');

function formatFileSize(bytes) {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function validateFile(file) {
  if (!file) return '请选择 .docx 文件';
  if (!/\.docx$/i.test(file.name || '')) return '只支持 .docx 文件';
  if (file.size > MAX_FILE_BYTES) return '文件不能超过 20 MB';
  return '';
}

function showFileName(file) {
  $('#file-name').textContent = file ? `${file.name} · ${formatFileSize(file.size)}` : FILE_HINT;
}

async function uploadFile(file) {
  if (state.uploading) {
    toast('正在上传，请稍候');
    return;
  }
  const invalid = validateFile(file);
  if (invalid) {
    toast(invalid);
    return;
  }
  state.uploading = true;
  const button = $('#upload-btn');
  button.disabled = true;
  button.textContent = '上传中…';
  try {
    const form = new FormData();
    form.append('file', file);
    const response = await api('/api/jobs', { method: 'POST', body: form });
    const job = await response.json();
    fileInput.value = '';
    showFileName(null);
    await loadJobs();
    await selectJob(job.id);
    toast('任务已创建');
  } catch (error) {
    toast(error.message);
  } finally {
    state.uploading = false;
    button.disabled = false;
    button.textContent = '开始处理 →';
  }
}

fileInput.addEventListener('change', () => {
  const file = fileInput.files[0];
  const invalid = validateFile(file);
  if (file && invalid) {
    fileInput.value = '';
    showFileName(null);
    toast(invalid);
    return;
  }
  showFileName(file);
});

$('#upload-form').addEventListener('submit', (event) => {
  event.preventDefault();
  uploadFile(fileInput.files[0]);
});

// Dropping a file anywhere in the label should upload it directly, not just
// select it. Use a depth counter because dragleave fires when crossing children.
let dragDepth = 0;
function setDragState(active) {
  dropZone.classList.toggle('is-dragover', active);
  dropTitle.textContent = active ? '松开即可上传' : DROP_TITLE;
}

dropZone.addEventListener('dragenter', (event) => {
  event.preventDefault();
  event.stopPropagation();
  dragDepth += 1;
  setDragState(true);
});

dropZone.addEventListener('dragover', (event) => {
  event.preventDefault();
  event.stopPropagation();
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
  setDragState(true);
});

dropZone.addEventListener('dragleave', (event) => {
  event.preventDefault();
  event.stopPropagation();
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) setDragState(false);
});

dropZone.addEventListener('drop', (event) => {
  event.preventDefault();
  event.stopPropagation();
  dragDepth = 0;
  setDragState(false);
  const files = [...(event.dataTransfer?.files || [])];
  if (!files.length) {
    toast('没有读到文件，请重试');
    return;
  }
  if (files.length > 1) {
    toast('一次只能上传一份稿件');
    return;
  }
  const file = files[0];
  const invalid = validateFile(file);
  if (invalid) {
    toast(invalid);
    return;
  }
  try {
    const transfer = new DataTransfer();
    transfer.items.add(file);
    fileInput.files = transfer.files;
  } catch {}
  showFileName(file);
  uploadFile(file);
});

// Without this, dropping outside the upload label makes the browser navigate
// away and open the local file.
window.addEventListener('dragover', (event) => event.preventDefault());
window.addEventListener('drop', (event) => {
  dragDepth = 0;
  setDragState(false);
  if (event.target.closest?.('#drop')) return;
  event.preventDefault();
  toast('请把 .docx 文件拖到上传区域');
});

// Also clear the highlight when the pointer leaves the window entirely.
document.addEventListener('dragleave', (event) => {
  if (event.relatedTarget) return;
  dragDepth = 0;
  setDragState(false);
});

async function loadJobs() {
  try {
    const response = await api('/api/jobs');
    renderJobs(await response.json());
  } catch (error) {
    toast(error.message);
  }
}

function renderJobs(jobs) {
  const list = $('#jobs');
  if (!Array.isArray(jobs) || !jobs.length) {
    list.innerHTML = '<p class="empty-list">还没有任务，先上传一份 docx。</p>';
    return;
  }
  list.innerHTML = jobs.map((job) => `
    <button type="button" class="job-row ${job.id === state.currentJobId ? 'active' : ''}" data-open="${escapeHtml(job.id)}">
      <span class="job-main">
        <span class="job-name" title="${escapeHtml(job.originalFilename)}">${escapeHtml(job.originalFilename)}</span>
        <span class="job-time">${formatTime(job.createdAt)}</span>
        ${job.errorMessage ? `<span class="job-error-text" title="${escapeHtml(job.errorMessage)}">${escapeHtml(job.errorMessage.slice(0, 80))}</span>` : ''}
      </span>
      <span class="badge ${statusClass(job.status)}">${statusLabel(job.status)}</span>
    </button>`).join('');
}

$('#jobs').addEventListener('click', (event) => {
  const button = event.target.closest('[data-open]');
  if (button) selectJob(button.dataset.open);
});

async function selectJob(id) {
  state.currentJobId = id;
  state.xmlJobId = null;
  $('#empty').hidden = true;
  $('#detail').hidden = false;
  history.replaceState(null, '', `#job/${id}`);
  await refreshDetail();
  startPolling();
  await loadJobs();
}

const TABS = ['workflow', 'fields', 'artifact'];

function setTab(name, focus = false) {
  document.querySelectorAll('.tab').forEach((button) => {
    const active = button.dataset.tab === name;
    button.classList.toggle('is-active', active);
    button.setAttribute('aria-selected', String(active));
    if (active && focus) button.focus();
  });
  TABS.forEach((key) => {
    const panel = document.getElementById(`panel-${key}`);
    if (panel) panel.hidden = key !== name;
  });
}

document.querySelector('.detail-tabs')?.addEventListener('click', (event) => {
  const button = event.target.closest('[data-tab]');
  if (button) setTab(button.dataset.tab);
});

document.querySelector('.detail-tabs')?.addEventListener('keydown', (event) => {
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
  const tabs = [...document.querySelectorAll('.tab')];
  const current = tabs.findIndex((tab) => tab.classList.contains('is-active'));
  const offset = event.key === 'ArrowRight' ? 1 : -1;
  const next = (current + offset + tabs.length) % tabs.length;
  event.preventDefault();
  setTab(tabs[next].dataset.tab, true);
});

async function refreshDetail() {
  if (!state.currentJobId) return null;
  try {
    const response = await api(`/api/jobs/${state.currentJobId}`);
    const detail = await response.json();
    renderDetail(detail);
    return detail;
  } catch (error) {
    toast(error.message);
    return null;
  }
}

function startPolling() {
  stopPolling();
  poll();
  state.timer = setInterval(poll, 1200);
}

function stopPolling() {
  if (state.timer) clearInterval(state.timer);
  state.timer = null;
}

async function poll() {
  if (!state.currentJobId || state.polling) return;
  state.polling = true;
  try {
    const detail = await refreshDetail();
    if (!detail) { stopPolling(); return; }
    await loadJobs();
    if (['SUCCEEDED', 'FAILED', 'REVIEWED'].includes(detail.job.status)) {
      stopPolling();
      if (detail.job.status !== 'FAILED') loadXml(state.currentJobId);
    }
  } finally {
    state.polling = false;
  }
}

function renderDetail(detail) {
  const job = detail.job;
  const nodes = detail.nodes || [];
  const ready = job.status === 'SUCCEEDED' || job.status === 'REVIEWED';

  $('#job-id').textContent = `JOB ${String(job.id).slice(0, 8).toUpperCase()}`;
  $('#job-name').textContent = job.originalFilename;
  $('#job-updated').textContent = `UPDATED ${formatTime(job.updatedAt)}`;
  const status = $('#job-status');
  status.textContent = statusLabel(job.status);
  status.className = `badge ${statusClass(job.status)}`;

  const error = $('#job-error');
  error.hidden = !job.errorMessage;
  error.textContent = job.errorMessage || '';

  $('#confirm').hidden = job.status !== 'SUCCEEDED';
  const download = $('#download');
  download.hidden = !ready;
  if (ready) {
    download.href = `/api/jobs/${job.id}/xml`;
    download.setAttribute('download', 'article.xml');
  }

  $('#timeline').innerHTML = renderTimeline(nodes);
  const result = parseJson(detail.result);
  $('#front').innerHTML = renderFront(result);
  $('#source-map').textContent = renderSourceMap(result);
  $('#issues').innerHTML = renderIssues(parseJson(detail.issues));

  if (ready) {
    loadXml(job.id);
  } else {
    state.xmlJobId = null;
    $('#xml-content').textContent = job.status === 'FAILED' ? '任务失败，未生成 XML。' : '等待生成…';
  }
}

function renderTimeline(nodes) {
  if (!nodes.length) return '<li class="muted">等待节点初始化…</li>';
  return nodes.map((node) => {
    const meta = parseJson(node.metaJson);
    const detail = metaDetail(meta);
    return `<li class="node ${statusClass(node.status)}">
      <span class="dot"></span>
      <div class="node-body">
        <div class="node-head">
          <b>${NODE_LABELS[node.nodeName] || escapeHtml(node.nodeName)}</b>
          <span class="badge ${statusClass(node.status)}">${statusLabel(node.status)}</span>
          <span class="dur">${formatDuration(node.durationMs)}</span>
        </div>
        ${detail ? `<p class="node-meta">${detail}</p>` : ''}
        ${node.errorMessage ? `<pre class="err">${escapeHtml(node.errorMessage)}</pre>` : ''}
        <button type="button" class="link" data-log="${escapeHtml(node.nodeName)}">查看日志</button>
      </div>
    </li>`;
  }).join('');
}

function metaDetail(meta) {
  if (!meta) return '';
  const parts = [];
  const stats = meta.stats || {};
  if (stats.model) parts.push(`model: ${stats.model}`);
  if (stats.prompt_version) parts.push(`prompt: ${stats.prompt_version}`);
  if (stats.attempts) parts.push(`attempts: ${stats.attempts}`);
  if (stats.usage && stats.usage.total_tokens) parts.push(`tokens: ${stats.usage.total_tokens}`);
  if (stats.duration_ms) parts.push(`api: ${formatDuration(stats.duration_ms)}`);
  if (stats.paragraph_count) parts.push(`paragraphs: ${stats.paragraph_count}`);
  if (stats.formula_count) parts.push(`formulas: ${stats.formula_count}`);
  if (stats.front_paragraphs !== undefined) parts.push(`front: ${stats.front_paragraphs}`);
  if (stats.reference_paragraphs !== undefined) parts.push(`refs: ${stats.reference_paragraphs}`);
  if (stats.errors !== undefined) parts.push(`errors: ${stats.errors}`);
  if (stats.warnings !== undefined) parts.push(`warnings: ${stats.warnings}`);
  if (stats.bytes) parts.push(`xml bytes: ${stats.bytes}`);
  if (Array.isArray(meta.warnings) && meta.warnings.length) parts.push(meta.warnings.join(', '));
  if (meta.error) parts.push(meta.error);
  return parts.length ? escapeHtml(parts.join(' · ')) : '';
}

function renderFront(result) {
  const front = result?.data?.front;
  if (!front) return '<p class="muted">等待抽取结果…</p>';
  const authors = (front.authors || []).map((author) => {
    const affs = (author.aff_ids || []).map((id) => String(id).replace(/^aff-/, '')).join(',');
    const sup = affs ? `<sup>${escapeHtml(affs)}</sup>` : '';
    const corr = author.corresponding ? '<span class="corr" title="通讯作者">*</span>' : '';
    return `${escapeHtml(author.name)}${sup}${corr}`;
  }).join('，');
  const affiliations = (front.affiliations || []).map((aff, index) =>
    `<li><span class="num">${index + 1}</span>${escapeHtml(aff.text)}</li>`).join('');
  const keywords = (front.keywords || []).map((keyword) =>
    `<span class="chip">${escapeHtml(keyword)}</span>`).join('');
  const confidence = result.data.confidence || {};
  const conf = (label, key) => {
    const value = Number(confidence[key]);
    if (!Number.isFinite(value)) return '';
    return `<div class="conf"><span>${label}</span><div class="bar"><i style="width:${Math.round(value * 100)}%"></i></div><b>${Math.round(value * 100)}%</b></div>`;
  };
  return `
    <div class="field"><label>标题</label><h2>${escapeHtml(front.title || '—')}</h2></div>
    ${front.title_en ? `<div class="field"><label>英文标题</label><p>${escapeHtml(front.title_en)}</p></div>` : ''}
    <div class="field"><label>作者</label><p class="authors">${authors || '—'}</p></div>
    <div class="field"><label>单位</label><ol class="affs">${affiliations || '<li>—</li>'}</ol></div>
    <div class="field"><label>摘要</label><p class="abstract">${escapeHtml(front.abstract || '—')}</p></div>
    ${front.abstract_en ? `<div class="field"><label>Abstract</label><p class="abstract en">${escapeHtml(front.abstract_en)}</p></div>` : ''}
    <div class="field"><label>关键词</label><div class="chips">${keywords || '—'}</div></div>
    <div class="meta-grid">
      <div><label>DOI</label><p>${escapeHtml(front.doi || '—')}</p></div>
      <div><label>通讯作者</label><p>${escapeHtml(front.corresponding_author || '—')}</p></div>
      <div><label>收稿日期</label><p>${escapeHtml(front.received_date || '—')}</p></div>
      <div><label>录用日期</label><p>${escapeHtml(front.accepted_date || '—')}</p></div>
    </div>
    <div class="conf-grid">${conf('标题', 'title')}${conf('摘要', 'abstract')}${conf('作者', 'authors')}${conf('参考文献', 'references')}</div>
  `;
}

function renderSourceMap(result) {
  const sourceMap = result?.data?.source_map;
  if (!sourceMap || !Object.keys(sourceMap).length) return '';
  return Object.entries(sourceMap)
    .map(([field, indices]) => `${field}: [${indices.join(', ')}]`)
    .join(' · ');
}

function renderIssues(issues) {
  if (!issues || !Array.isArray(issues.issues) || !issues.issues.length) {
    return '<p class="muted">没有发现校对问题。</p>';
  }
  return `<ul class="issues">${issues.issues.map((issue) => `
    <li class="issue ${escapeHtml(issue.severity || 'info')}">
      <span class="sev">${severityLabel(issue.severity)}</span>
      <div><b>${escapeHtml(issue.code)}</b> ${escapeHtml(issue.message)}${issue.field ? `<span class="field-name">${escapeHtml(issue.field)}</span>` : ''}</div>
    </li>`).join('')}</ul>`;
}

async function loadXml(jobId) {
  if (state.xmlJobId === jobId) return;
  try {
    const response = await fetch(`/api/jobs/${jobId}/xml`);
    if (!response.ok) {
      $('#xml-content').textContent = 'XML 尚未生成。';
      return;
    }
    const text = await response.text();
    $('#xml-content').textContent = text;
    state.xmlJobId = jobId;
  } catch {}
}

document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-log]');
  if (!button || !state.currentJobId) return;
  const node = button.dataset.log;
  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/logs/${encodeURIComponent(node)}`);
    const text = response.ok ? await response.text() : '日志不存在。';
    $('#log-title').textContent = `${NODE_LABELS[node] || node} · 日志`;
    $('#log-content').textContent = text || '(空)';
    $('#log-dialog').showModal();
  } catch (error) {
    toast(error.message);
  }
});

$('#confirm').addEventListener('click', async () => {
  if (!state.currentJobId) return;
  try {
    await api(`/api/jobs/${state.currentJobId}/confirm`, { method: 'POST' });
    await refreshDetail();
    await loadJobs();
    toast('已标记为复核完成');
  } catch (error) {
    toast(error.message);
  }
});

$('#refresh').addEventListener('click', loadJobs);

loadJobs();
const hash = location.hash.match(/^#job\/(.+)$/);
if (hash) selectJob(hash[1]);
