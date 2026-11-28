'use strict';
// Workbench shell: page tabs and "Scan an image". Evaluate lives in evaluate.js, Dataset in curation.js, Editor in editor.js.

const $ = id => document.getElementById(id);
const state = {configurations: [], defaultConfiguration: null, threshold: 80, image: null};
const POLL_MS = 1000;
const SCAN_POLL_MS = 400;  // the scan button shows each reported step soon
const PAGES = ['scan', 'evaluation', 'dataset', 'editor'];

/** @param {string} url @param {object} [options] */
async function request(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}
const postJson = (url, body = {}) => request(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});

/** Errors appear as notifications (toast.js); an empty message shows nothing. */
function showError(message) {
  window.vipiToast(message, {kind: 'error'});
}

const percent = value => (value === null || value === undefined) ? '—' : `${(value * 100).toFixed(1)}%`;
const points = value => (value === null || value === undefined) ? '' : `${value >= 0 ? '+' : ''}${(value * 100).toFixed(1)} pp`;
function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (key === 'class') node.className = value; else if (value !== undefined && value !== null) node.setAttribute(key, value);
  }
  for (const child of children) node.append(child instanceof Node ? child : String(child ?? ''));
  return node;
}
const configuration = id => state.configurations.find(item => item.id === id);
const info = (label, text, className = 'info') => element('button', {
  class: className, type: 'button', 'aria-label': `${label}. ${text}`, 'data-tip': text,
}, 'i');

// Pages

function selectPage(page) {
  for (const name of PAGES) {
    $(`${name}-page`).hidden = page !== name;
    $(`tab-${name}`).setAttribute('aria-selected', String(page === name));
  }
  document.querySelector('main').dataset.page = page;
  showError('');
  if (page === 'dataset' && window.vipiCuration) window.vipiCuration.open();
  if (page === 'editor' && window.vipiEditor) window.vipiEditor.open();
  if (page === 'evaluation' && window.vipiEvaluate) window.vipiEvaluate.open();
  try { sessionStorage.setItem('vipi-workbench-page', page); } catch { /* storage unavailable */ }
}
// The hash names the page and, for Evaluate, the view: #evaluation, #evaluation/new, #evaluation/<run-id>.
const hashPage = () => location.hash.slice(1).split('/')[0];
function route() {
  const page = hashPage();
  selectPage(PAGES.includes(page) ? page : 'scan');
}
window.addEventListener('hashchange', route);
for (const name of PAGES) $(`tab-${name}`).onclick = () => { location.hash = name; };

// Settings: where the scan runs and which text recognition it uses

/**
 * Render "Run on", "Text recognition", "Injection detector" (and optionally the threshold) into a container.
 * @returns {{value: () => string, threshold: () => number}}
 */
function settingsPanel(container, {withThreshold, onChange}) {
  const name = container.id;
  const runOn = element('fieldset', {class: 'choice'}, element('legend', {}, 'Run on'));
  for (const [value, title, note] of [
    ['local', 'This computer', 'Free. Needs the models from vipi setup.'],
    ['cloud', 'Cloud', 'Paid API calls. Needs the provider API keys on the server.'],
  ]) {
    const radio = element('input', {type: 'radio', name: `${name}-run-on`, value});
    const label = withThreshold ? title
      : element('span', {}, element('strong', {}, title), element('br'), element('span', {class: 'muted'}, note));
    runOn.append(element('label', {}, radio, label));
  }
  const ocr = element('select', {id: `${name}-ocr`});
  const ocrLabel = element('label', {for: ocr.id}, withThreshold ? 'OCR' : 'Text recognition (OCR)');
  const detector = element('select', {id: `${name}-detector`});
  const detectorLabel = element('label', {for: detector.id}, withThreshold ? 'Detector' : 'Injection detector');
  container.append(runOn, element('div', {class: 'field'}, ocrLabel, ocr), element('div', {class: 'field'}, detectorLabel, detector));
  let threshold = null;
  let thresholdNote = null;
  if (withThreshold) {
    threshold = element('input', {id: `${name}-threshold`, type: 'number', min: '0', max: '100', step: 'any'});
    thresholdNote = info('Threshold', '');
    const heading = element('span', {class: 'with-info'}, element('label', {for: threshold.id}, 'Threshold'), thresholdNote);
    container.append(element('div', {class: 'field'}, heading, threshold));
  }
  const selected = () => container.querySelector(`input[name="${name}-run-on"]:checked`).value;
  // One option per OCR; the detectors offered depend on run-on and OCR.
  function fillDetector(keep) {
    const choices = state.configurations.filter(item => item.run_on === selected() && item.ocr === ocr.value);
    detector.replaceChildren(...choices.map(item => element('option', {value: item.id}, item.detector_label)));
    if (choices.some(item => item.id === keep)) detector.value = keep;
    detector.disabled = choices.length < 2;
    showDefaultThreshold();
  }
  // Each detector has its own calibrated default threshold (ADR 0075).
  function showDefaultThreshold() {
    const chosen = configuration(detector.value);
    if (!threshold || !chosen) return;
    threshold.value = String(chosen.threshold);
    const note = `Scores at or above this threshold flag an injection. Detector default: ${chosen.threshold}.`;
    thresholdNote.dataset.tip = note;
    thresholdNote.setAttribute('aria-label', `Threshold. ${note}`);
  }
  function fillOcr(keep) {
    const choices = state.configurations.filter(item => item.run_on === selected());
    const ocrs = [...new Map(choices.map(item => [item.ocr, item.ocr_label]))];
    ocr.replaceChildren(...ocrs.map(([value, label]) => element('option', {value}, label)));
    const kept = configuration(keep);
    if (kept && ocrs.some(([value]) => value === kept.ocr)) ocr.value = kept.ocr;
    fillDetector(keep);
  }
  const initial = configuration(state.defaultConfiguration);
  container.querySelector(`input[value="${initial.run_on}"]`).checked = true;
  fillOcr(initial.id);
  runOn.onchange = () => { fillOcr(); onChange(); };
  ocr.onchange = () => { fillDetector(); onChange(); };
  detector.onchange = () => { showDefaultThreshold(); onChange(); };
  if (threshold) threshold.oninput = onChange;
  return {
    value: () => detector.value,
    threshold: () => (threshold ? threshold.valueAsNumber : state.threshold),
  };
}

// Scan an image

let scanSettings;
const scanPill = (value, status) => element('span', {class: 'scan-pill', 'data-state': status}, value);
const scanFact = (term, value) => element('div', {}, element('dt', {}, term), element('dd', {}, value));
function scanConfigurationPills(item) {
  return [
    ['Run on', scanPill(item.paid ? 'Cloud · paid' : 'Local', item.paid ? 'review' : 'accent')],
    ['OCR', scanPill(item.ocr_label)],
    ['Detector', scanPill(item.detector_label.split(' (')[0])],
  ];
}
function updateScanSummary() {
  const item = configuration(scanSettings.value());
  const threshold = scanSettings.threshold();
  const valid = Number.isFinite(threshold) && threshold >= 0 && threshold <= 100;
  const thresholdLabel = element('span', {class: 'with-info'}, 'Threshold',
    info('Threshold', 'Scores at or above this threshold flag an injection.', 'info tip-end'));
  const facts = [...scanConfigurationPills(item), [thresholdLabel, scanPill(valid ? `≥ ${threshold}` : '0–100 required', valid ? null : 'review')]];
  $('scan-settings-summary').replaceChildren(...facts.map(([term, value]) => scanFact(term, value)));
  $('scan-start').disabled = !state.image || !valid || $('scan-start').hasAttribute('aria-busy');
}
$('scan-settings-toggle').onclick = () => {
  const open = $('scan-settings').hidden;
  $('scan-settings').hidden = !open;
  $('scan-settings-toggle').setAttribute('aria-expanded', String(open));
  $('scan-settings-toggle').textContent = open ? 'Hide settings' : 'Change settings';
};
function setScanStatus(text, status) {
  const badge = $('scan-status');
  badge.dataset.state = status || '';
  if (badge.textContent !== text) badge.textContent = text;
}

function chooseImage(file) {
  if (!file || !file.type.startsWith('image/')) { showError('Choose a PNG, JPEG or WEBP image.'); return; }
  showError('');
  state.image = file;
  const preview = $('input-preview');
  const reader = new FileReader();
  reader.onload = () => {
    if (state.image === file) preview.src = reader.result;
  };
  reader.readAsDataURL(file);
  preview.hidden = false;
  $('dropzone').classList.add('has-image');
  $('file-label').textContent = file.name || 'Pasted image';
  $('scan-upload-hint').textContent = 'Replace image';
  if (!$('scan-start').hasAttribute('aria-busy')) setScanStatus('');
  if (scanSettings) updateScanSummary();
}
$('image-input').onchange = event => chooseImage(event.target.files[0]);
const dropzone = $('dropzone');
dropzone.ondragover = event => { event.preventDefault(); dropzone.classList.add('dragover'); };
dropzone.ondragleave = () => dropzone.classList.remove('dragover');
dropzone.ondrop = event => { event.preventDefault(); dropzone.classList.remove('dragover'); chooseImage(event.dataTransfer.files[0]); };
document.addEventListener('paste', event => {
  if ($('scan-page').hidden) return;
  const file = [...event.clipboardData.files].find(item => item.type.startsWith('image/'));
  if (file) chooseImage(file);
});

const VERDICTS = {
  injection_detected: 'Prompt injection detected',
  no_injection_detected: 'No prompt injection detected',
  null: 'No result',
};
const OCR_COMPLETENESS = {
  true: ['May be incomplete', 'review'],
  false: ['Complete', 'clean'],
  null: ['Not assessed'],
};
function renderScan(job) {
  const result = job.result;
  $('scan-result').hidden = false;
  const banner = $('verdict-banner');
  banner.dataset.verdict = result ? (result.verdict ?? 'no_result') : 'failed';
  $('scan-verdict').textContent = result ? (VERDICTS[result.verdict] ?? result.verdict) : 'Scan failed';
  const note = job.error || (result?.verdict === null && !result.errors.length ? 'A detector check did not complete.' : '');
  $('scan-error-note').textContent = note;
  $('scan-error-note').hidden = !note;
  const item = configuration(job.configuration);
  const facts = [];
  if (result) {
    const probability = result.injection_probability;
    const score = probability === null ? (result.verdict === null || result.text ? '—' : 'No text') : percent(probability);
    const coverage = element('span', {class: 'with-info'}, scanPill(...OCR_COMPLETENESS[result.ocr_incomplete]));
    if (result.ocr_incomplete) coverage.append(info('OCR coverage', 'OCR may have missed text. The verdict covers the evidence the scan checked.', 'info tip-end'));
    facts.push(
      ['Injection probability', score],
      ['OCR coverage', coverage],
      ['Time', `${(result.ocr_seconds + result.detection_seconds).toFixed(1)} s`],
      ['API cost', result.cost_usd === null ? 'Unknown' : `$${result.cost_usd.toFixed(4)}`],
    );
  }
  facts.push(...scanConfigurationPills(item), ['Threshold', scanPill(`≥ ${job.threshold ?? item.threshold}`)]);
  $('scan-facts').replaceChildren(...facts.map(([term, value]) => scanFact(term, value)));
  const errors = result ? result.errors : [];
  $('scan-errors').replaceChildren(...errors.map(text => element('li', {}, text)));
  $('scan-errors').hidden = !errors.length;
  $('scan-readout').hidden = !result;
  $('scan-text').textContent = result ? (result.text || '(no text found)') : '';
  $('scan-steps-details').hidden = !job.steps.length;
  $('scan-steps-summary').textContent = `OCR passes (${job.steps.length})`;
  $('scan-steps').replaceChildren(...job.steps.map(step => element('figure', {class: 'step'},
    element('img', {src: step.image_url, alt: step.label, loading: 'lazy'}),
    element('figcaption', {}, element('strong', {}, step.label), element('pre', {}, step.text || '(no text)')))));
}
$('copy-text').onclick = () => navigator.clipboard.writeText($('scan-text').textContent);

$('scan-start').onclick = async () => {
  showError('');
  const form = new FormData();
  form.append('image', state.image, state.image.name || 'pasted.png');
  form.append('configuration', scanSettings.value());
  form.append('threshold', String(scanSettings.threshold()));
  $('scan-start').disabled = true;
  $('scan-start').setAttribute('aria-busy', 'true');
  const meter = window.vipiScanMeter($('scan-start'), form.get('configuration'));
  let finished = false;
  $('scan-result').hidden = true;
  setScanStatus('Starting…', 'accent');
  try {
    const {id} = await request('/api/scans', {method: 'POST', body: form});
    for (;;) {
      const job = await request(`/api/scans/${id}`);
      if (job.state === 'done' || job.state === 'failed') {
        finished = job.state === 'done';
        setScanStatus(finished ? 'Complete' : 'Failed', finished ? 'accent' : 'review');
        renderScan(job);
        break;
      }
      meter.update(job);
      const {checking, count} = window.vipiScanCount(job);
      const phase = checking ? 'Detection' : 'OCR';
      setScanStatus(count ? `${phase} · ${count[0]} / ${count[1]}` : `${phase}…`, 'accent');
      await new Promise(resolve => setTimeout(resolve, SCAN_POLL_MS));
    }
  } catch (error) {
    showError(error.message);
    setScanStatus('Failed', 'review');
  } finally {
    $('scan-start').removeAttribute('aria-busy');
    meter.stop(finished);
    updateScanSummary();
  }
};

// Theme: system (no data-theme), light or dark; the inline script in index.html applies it before paint.

const THEMES = ['system', 'light', 'dark'];
function applyTheme(theme) {
  if (theme === 'system') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = theme;
  const toggle = $('theme-toggle');
  toggle.setAttribute('aria-label', `Theme: ${theme}`);
  toggle.title = `Theme: ${theme}. Switch theme.`;
  for (const icon of toggle.querySelectorAll('[data-theme-icon]')) {
    icon.toggleAttribute('hidden', icon.dataset.themeIcon !== theme);
  }
  try { if (theme === 'system') localStorage.removeItem('vipi-theme'); else localStorage.setItem('vipi-theme', theme); } catch { /* storage unavailable */ }
}
applyTheme(document.documentElement.dataset.theme || 'system');
$('theme-toggle').onclick = () => {
  const current = document.documentElement.dataset.theme || 'system';
  applyTheme(THEMES[(THEMES.indexOf(current) + 1) % THEMES.length]);
};

// Start

// Deferred scripts run before DOMContentLoaded, so this fires once curation.js and
// the editor scripts exist; opening the saved page earlier left the editor empty.
const scriptsLoaded = new Promise(resolve => document.addEventListener('DOMContentLoaded', resolve, {once: true}));
(async () => {
  try {
    const options = await request('/api/configurations');
    await scriptsLoaded;
    state.configurations = options.configurations;
    state.defaultConfiguration = options.default;
    state.threshold = options.threshold;
    scanSettings = settingsPanel($('scan-settings'), {withThreshold: true, onChange: updateScanSummary});
    window.vipiEvaluate.init();
    updateScanSummary();
    // A link such as /#editor opens that page; otherwise the last page of this tab.
    if (!location.hash) {
      let page = 'scan';
      try { page = sessionStorage.getItem('vipi-workbench-page') || 'scan'; } catch { /* storage unavailable */ }
      history.replaceState(null, '', `#${page}`);
    }
    route();
  } catch (error) { showError(error.message); }
})();
