const overlay = document.getElementById('overlay');
const templateImage = document.getElementById('templateImage');
const saveBtn = document.getElementById('saveLayoutBtn');
const addBtn = document.getElementById('addPlaceholderBtn');
const saveStatus = document.getElementById('saveStatus');
const addPanel = document.getElementById('addPanel');
const cancelModal = document.getElementById('cancelModal');
const confirmModal = document.getElementById('confirmModal');
const closeAddPanelBtn = document.getElementById('closeAddPanel');
const modalError = document.getElementById('modalError');
const sampleInputs = document.getElementById('sampleInputs');

const propPanel = document.getElementById('properties');
const noSelection = document.getElementById('noSelection');
const previewToggle = document.getElementById('previewToggle');

const propKey = document.getElementById('propKey');
const propX = document.getElementById('propX');
const propY = document.getElementById('propY');
const propW = document.getElementById('propW');
const propH = document.getElementById('propH');
const propFontFamily = document.getElementById('propFontFamily');
const propFontSize = document.getElementById('propFontSize');
const propFontSizeRange = document.getElementById('propFontSizeRange');
const propFontColor = document.getElementById('propFontColor');
const propBold = document.getElementById('propBold');
const propItalic = document.getElementById('propItalic');
const propUnderline = document.getElementById('propUnderline');
const propAlignment = document.getElementById('propAlignment');
const propWrap = document.getElementById('propWrap');
const propFitMode = document.getElementById('propFitMode');
const propLineSpacing = document.getElementById('propLineSpacing');
const propTransform = document.getElementById('propTransform');
const propPrefix = document.getElementById('propPrefix');
const propSuffix = document.getElementById('propSuffix');
const propSample = document.getElementById('propSample');
const deleteBtn = document.getElementById('deletePlaceholderBtn');

const newKey = document.getElementById('newKey');
const newSample = document.getElementById('newSample');
const newFontFamily = document.getElementById('newFontFamily');
const newFontSize = document.getElementById('newFontSize');
const newFontColor = document.getElementById('newFontColor');
const newAlignment = document.getElementById('newAlignment');

let layout = null;
let scale = 1;
let selectedId = null;
let dragging = null;
let resizing = null;
let saveTimer = null;
const sampleValues = {};
let previewMode = false;

function showStatus(text) {
  saveStatus.textContent = text;
  setTimeout(() => {
    if (saveStatus.textContent === text) {
      saveStatus.textContent = '';
    }
  }, 1500);
}

function allowedKey(key) {
  return /^[A-Z0-9_]+$/.test(key);
}

function sanitizeKey(value) {
  return value.toUpperCase().replace(/[^A-Z0-9_]/g, '');
}

function clearModalError() {
  if (!modalError) return;
  modalError.classList.add('hidden');
  modalError.textContent = '';
}

function setModalError(message) {
  if (modalError) {
    modalError.textContent = message;
    modalError.classList.remove('hidden');
  } else {
    alert(message);
  }
}

function getCanvasSize() {
  if (layout && layout.canvas) {
    return { width: layout.canvas.width_px, height: layout.canvas.height_px };
  }
  return { width: templateImage.naturalWidth, height: templateImage.naturalHeight };
}

function syncScale() {
  const canvas = getCanvasSize();
  if (!canvas.width || !templateImage.clientWidth) return;
  scale = templateImage.clientWidth / canvas.width;
  overlay.style.width = templateImage.clientWidth + 'px';
  overlay.style.height = templateImage.clientHeight + 'px';
  renderPlaceholders();
}

async function loadLayout() {
  const res = await fetch(`/api/projects/${window.PROJECT_ID}/layout`);
  layout = await res.json();
  syncScale();
  renderSampleInputs();
}

function renderPlaceholders() {
  if (!layout) return;
  overlay.innerHTML = '';
  overlay.classList.toggle('preview-mode', previewMode);
  layout.placeholders.forEach((ph) => {
    const el = document.createElement('div');
    el.className = 'placeholder';
    el.dataset.id = ph.id;

    const textEl = document.createElement('div');
    textEl.className = 'placeholder-text';
    el.appendChild(textEl);

    const handle = document.createElement('div');
    handle.className = 'resize-handle';
    el.appendChild(handle);

    applyPosition(el, ph);
    applyStyle(el, ph);

    el.addEventListener('click', (e) => {
      if (e.target.classList.contains('resize-handle')) return;
      selectPlaceholder(ph.id);
    });

    el.addEventListener('pointerdown', (e) => {
      if (e.target.classList.contains('resize-handle')) {
        startResize(e, ph);
      } else {
        startDrag(e, ph);
      }
    });

    overlay.appendChild(el);
  });

  if (selectedId) {
    const selectedEl = overlay.querySelector(`[data-id='${selectedId}']`);
    if (selectedEl) selectedEl.classList.add('selected');
  }
  updatePreviewTexts();
}

function applyPosition(el, ph) {
  el.style.left = ph.x * scale + 'px';
  el.style.top = ph.y * scale + 'px';
  el.style.width = ph.width * scale + 'px';
  el.style.height = ph.height * scale + 'px';
}

function applyStyle(el, ph) {
  const textEl = el.querySelector('.placeholder-text');
  const font = ph.font || {};
  const displaySize = Math.max(6, (font.size || 24) * scale);
  textEl.style.fontFamily = font.family || 'Arial';
  textEl.style.fontSize = displaySize + 'px';
  textEl.style.color = font.color || '#000';
  textEl.style.fontWeight = font.bold ? '700' : '400';
  textEl.style.fontStyle = font.italic ? 'italic' : 'normal';
  textEl.style.textDecoration = font.underline ? 'underline' : 'none';
  textEl.style.textAlign = ph.alignment || 'left';
  textEl.style.lineHeight = (ph.line_spacing || 1.2).toString();
  textEl.style.whiteSpace = ph.wrap ? 'pre-wrap' : 'nowrap';
  textEl.style.width = '100%';
  textEl.style.height = '100%';
}

function selectPlaceholder(id) {
  selectedId = id;
  overlay.querySelectorAll('.placeholder').forEach((el) => {
    el.classList.toggle('selected', el.dataset.id === id);
  });
  const ph = layout.placeholders.find((p) => p.id === id);
  if (!ph) return;
  noSelection.classList.add('hidden');
  propPanel.classList.remove('hidden');
  fillProperties(ph);
}

function fillProperties(ph) {
  propKey.value = ph.key || '';
  propX.value = ph.x || 0;
  propY.value = ph.y || 0;
  propW.value = ph.width || 0;
  propH.value = ph.height || 0;
  propFontFamily.value = (ph.font && ph.font.family) || 'Arial';
  const fontSize = (ph.font && ph.font.size) || 24;
  propFontSize.value = fontSize;
  propFontSizeRange.value = fontSize;
  propFontColor.value = (ph.font && ph.font.color) || '#000000';
  propBold.checked = !!(ph.font && ph.font.bold);
  propItalic.checked = !!(ph.font && ph.font.italic);
  propUnderline.checked = !!(ph.font && ph.font.underline);
  propAlignment.value = ph.alignment || 'left';
  propWrap.value = ph.wrap ? 'true' : 'false';
  propFitMode.value = ph.fit_mode || 'none';
  propLineSpacing.value = ph.line_spacing || 1.2;
  propTransform.value = ph.transform || 'none';
  propPrefix.value = ph.prefix || '';
  propSuffix.value = ph.suffix || '';
  propSample.value = ph.sample_text || '';
}

function updatePositionInputs(ph) {
  propX.value = ph.x || 0;
  propY.value = ph.y || 0;
  propW.value = ph.width || 0;
  propH.value = ph.height || 0;
}

function updateSelectedFromInputs() {
  if (!selectedId) return;
  const ph = layout.placeholders.find((p) => p.id === selectedId);
  if (!ph) return;

  const newKeyVal = propKey.value.trim().toUpperCase().replace(/[^A-Z0-9_]/g, '');
  propKey.value = newKeyVal;
  if (allowedKey(newKeyVal)) {
    ph.key = newKeyVal;
  }
  ph.x = parseInt(propX.value || '0', 10);
  ph.y = parseInt(propY.value || '0', 10);
  ph.width = parseInt(propW.value || '0', 10);
  ph.height = parseInt(propH.value || '0', 10);
  ph.font = ph.font || {};
  ph.font.family = propFontFamily.value;
  ph.font.size = parseInt(propFontSize.value || '24', 10);
  propFontSizeRange.value = propFontSize.value || '24';
  ph.font.color = propFontColor.value;
  ph.font.bold = propBold.checked;
  ph.font.italic = propItalic.checked;
  ph.font.underline = propUnderline.checked;
  ph.alignment = propAlignment.value;
  ph.wrap = propWrap.value === 'true';
  ph.fit_mode = propFitMode.value;
  ph.line_spacing = parseFloat(propLineSpacing.value || '1.2');
  ph.transform = propTransform.value;
  ph.prefix = propPrefix.value || '';
  ph.suffix = propSuffix.value || '';
  ph.sample_text = propSample.value || '';

  const el = overlay.querySelector(`[data-id='${selectedId}']`);
  if (el) {
    applyPosition(el, ph);
    applyStyle(el, ph);
  }
  renderSampleInputs();
  updatePreviewTexts();
  scheduleSave();
}

function buildUpdatePayload(ph) {
  return {
    id: ph.id,
    updated_fields: {
      key: ph.key,
      x: ph.x,
      y: ph.y,
      width: ph.width,
      height: ph.height,
      alignment: ph.alignment,
      wrap: ph.wrap,
      fit_mode: ph.fit_mode,
      line_spacing: ph.line_spacing,
      transform: ph.transform,
      prefix: ph.prefix,
      suffix: ph.suffix,
      sample_text: ph.sample_text,
      font: {
        family: ph.font.family,
        size: ph.font.size,
        color: ph.font.color,
        bold: ph.font.bold,
        italic: ph.font.italic,
        underline: ph.font.underline,
      },
    },
  };
}

async function savePlaceholder(ph) {
  const res = await fetch(`/api/projects/${window.PROJECT_ID}/placeholders/update`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(buildUpdatePayload(ph)),
  });
  if (!res.ok) {
    const data = await res.json();
    alert(data.error || 'Failed to update placeholder');
    await loadLayout();
  }
}

function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    if (!selectedId) return;
    const ph = layout.placeholders.find((p) => p.id === selectedId);
    if (ph) savePlaceholder(ph).then(() => showStatus('Saved'));
  }, 400);
}

async function saveLayout() {
  const res = await fetch(`/api/projects/${window.PROJECT_ID}/layout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(layout),
  });
  if (res.ok) {
    showStatus('Layout saved');
  } else {
    const data = await res.json();
    alert(data.errors ? data.errors.join('\n') : 'Failed to save layout');
  }
}

function startDrag(e, ph) {
  e.preventDefault();
  selectPlaceholder(ph.id);
  dragging = {
    id: ph.id,
    startX: e.clientX,
    startY: e.clientY,
    startLeft: ph.x,
    startTop: ph.y,
  };
  document.addEventListener('pointermove', onPointerMove);
  document.addEventListener('pointerup', onPointerUp, { once: true });
}

function startResize(e, ph) {
  e.preventDefault();
  selectPlaceholder(ph.id);
  resizing = {
    id: ph.id,
    startX: e.clientX,
    startY: e.clientY,
    startW: ph.width,
    startH: ph.height,
  };
  document.addEventListener('pointermove', onPointerMove);
  document.addEventListener('pointerup', onPointerUp, { once: true });
}

function onPointerMove(e) {
  if (dragging) {
    const ph = layout.placeholders.find((p) => p.id === dragging.id);
    if (!ph) return;
    ph.x = Math.max(0, Math.round(dragging.startLeft + (e.clientX - dragging.startX) / scale));
    ph.y = Math.max(0, Math.round(dragging.startTop + (e.clientY - dragging.startY) / scale));
    updatePositionInputs(ph);
    const el = overlay.querySelector(`[data-id='${ph.id}']`);
    if (el) applyPosition(el, ph);
  }
  if (resizing) {
    const ph = layout.placeholders.find((p) => p.id === resizing.id);
    if (!ph) return;
    ph.width = Math.max(20, Math.round(resizing.startW + (e.clientX - resizing.startX) / scale));
    ph.height = Math.max(20, Math.round(resizing.startH + (e.clientY - resizing.startY) / scale));
    updatePositionInputs(ph);
    const el = overlay.querySelector(`[data-id='${ph.id}']`);
    if (el) applyPosition(el, ph);
  }
}

function onPointerUp() {
  document.removeEventListener('pointermove', onPointerMove);
  if (dragging) {
    const ph = layout.placeholders.find((p) => p.id === dragging.id);
    if (ph) savePlaceholder(ph);
  }
  if (resizing) {
    const ph = layout.placeholders.find((p) => p.id === resizing.id);
    if (ph) savePlaceholder(ph);
  }
  dragging = null;
  resizing = null;
}

function renderSampleInputs() {
  if (!layout) return;
  sampleInputs.innerHTML = '';
  layout.placeholders.forEach((ph) => {
    const label = document.createElement('label');
    label.textContent = ph.key;
    const input = document.createElement('input');
    input.type = 'text';
    input.value = sampleValues[ph.key] || ph.sample_text || '';
    input.addEventListener('input', () => {
      sampleValues[ph.key] = input.value;
      updatePreviewTexts();
    });
    label.appendChild(input);
    sampleInputs.appendChild(label);
  });
}

function transformValue(value, mode) {
  if (mode === 'upper') return value.toUpperCase();
  if (mode === 'lower') return value.toLowerCase();
  if (mode === 'title') return value.replace(/\w\S*/g, (t) => t.charAt(0).toUpperCase() + t.substr(1).toLowerCase());
  return value;
}

function updatePreviewTexts() {
  if (!layout) return;
  layout.placeholders.forEach((ph) => {
    const el = overlay.querySelector(`[data-id='${ph.id}']`);
    if (!el) return;
    const textEl = el.querySelector('.placeholder-text');
    let value = sampleValues[ph.key] || ph.sample_text || ph.key;
    value = transformValue(value, ph.transform || 'none');
    value = `${ph.prefix || ''}${value}${ph.suffix || ''}`;
    textEl.textContent = value;
  });
}

function setPreviewMode(on) {
  previewMode = on;
  overlay.classList.toggle('preview-mode', previewMode);
  if (previewToggle) {
    previewToggle.textContent = previewMode ? 'Exit Preview' : 'Preview';
  }
  updatePreviewTexts();
}

function closeAddPanel() {
  clearModalError();
  if (addPanel) addPanel.classList.add('hidden');
}

function openAddPanel() {
  newKey.value = '';
  newSample.value = 'Sample';
  clearModalError();
  if (addPanel) addPanel.classList.remove('hidden');
}

async function addPlaceholder() {
  const keyVal = sanitizeKey(newKey.value.trim());
  newKey.value = keyVal;
  if (!allowedKey(keyVal)) {
    setModalError('Invalid key. Use A-Z, 0-9, underscore only.');
    return;
  }
  const canvas = getCanvasSize();
  const width = 400;
  const height = 80;
  const x = Math.round((canvas.width - width) / 2);
  const y = Math.round((canvas.height - height) / 2);

  const payload = {
    key: keyVal,
    x,
    y,
    width,
    height,
    font_family: newFontFamily.value,
    font_size: parseInt(newFontSize.value || '48', 10),
    font_color: newFontColor.value,
    alignment: newAlignment.value,
    sample_text: newSample.value || 'Sample',
  };

  const res = await fetch(`/api/projects/${window.PROJECT_ID}/placeholders/add`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  const data = await res.json();
  if (!res.ok || !data.ok) {
    setModalError(data.error || 'Failed to add placeholder');
    return;
  }
  layout.placeholders.push(data.placeholder);
  closeAddPanel();
  renderPlaceholders();
  renderSampleInputs();
  selectPlaceholder(data.placeholder.id);
}

saveBtn.addEventListener('click', saveLayout);
addBtn.addEventListener('click', () => {
  if (!addPanel) return;
  addPanel.classList.toggle('hidden');
});
if (previewToggle) {
  previewToggle.addEventListener('click', () => {
    setPreviewMode(!previewMode);
  });
}
if (closeAddPanelBtn) {
  closeAddPanelBtn.addEventListener('click', closeAddPanel);
}
cancelModal.addEventListener('click', closeAddPanel);
confirmModal.addEventListener('click', addPlaceholder);

window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && addPanel && !addPanel.classList.contains('hidden')) {
    closeAddPanel();
  }
});

newKey.addEventListener('input', () => {
  newKey.value = sanitizeKey(newKey.value);
});

propFontSize.addEventListener('input', () => {
  propFontSizeRange.value = propFontSize.value || '24';
});

propFontSizeRange.addEventListener('input', () => {
  propFontSize.value = propFontSizeRange.value || '24';
});

document.querySelectorAll('#properties input, #properties select').forEach((input) => {
  input.addEventListener('input', updateSelectedFromInputs);
  input.addEventListener('change', updateSelectedFromInputs);
});

deleteBtn.addEventListener('click', async () => {
  if (!selectedId) return;
  if (!confirm('Delete this placeholder?')) return;
  await fetch(`/api/projects/${window.PROJECT_ID}/placeholders/delete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id: selectedId }),
  });
  layout.placeholders = layout.placeholders.filter((p) => p.id !== selectedId);
  selectedId = null;
  propPanel.classList.add('hidden');
  noSelection.classList.remove('hidden');
  renderPlaceholders();
  renderSampleInputs();
});

window.addEventListener('resize', syncScale);

templateImage.addEventListener('load', () => {
  syncScale();
  loadLayout();
});

if (templateImage.complete) {
  syncScale();
  loadLayout();
}
