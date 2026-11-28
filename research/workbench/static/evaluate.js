'use strict';
// Evaluate: the run list (#evaluation), a new run (#evaluation/new) and one run (#evaluation/<run-id>).
// Shared helpers ($, request, element, settingsPanel, …) come from app.js.

let evaluationSettings;
const selectedSplit = () => document.querySelector('input[name="split"]:checked').value;
const gibibytes = bytes => `${Math.round(bytes / 1024 ** 3)} GiB`;
const RUN_STATES = {running: 'Running', stopping: 'Stopping', stopped: 'Stopped', complete: 'Complete', failed: 'Failed'};
const EVAL_VIEWS = ['eval-runs-view', 'eval-new-view', 'run-view'];

// Run ids start with their UTC start time, for example 20261110T183536Z.
function runDate(runId) {
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(runId || '');
  if (!match) return runId;
  const [, year, month, day, hour, minute] = match.map(Number);
  return new Date(Date.UTC(year, month - 1, day, hour, minute)).toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'});
}
const shortDate = text => (text ? new Date(text).toLocaleDateString(undefined, {dateStyle: 'medium'}) : '');

// Runs before ADR 0062 recorded only the host's sysctl values, not the devices.
function describeHost(run) {
  const machine = run.execution?.host;
  if (machine) return [machine.cpu || 'CPU unknown', machine.memory_bytes && `${gibibytes(machine.memory_bytes)} RAM`, machine.gpu?.name].filter(Boolean).join(' · ');
  const hardware = run.host?.hardware || {};
  return [hardware['machdep.cpu.brand_string'], hardware['hw.memsize'] && `${gibibytes(Number(hardware['hw.memsize']))} RAM`].filter(Boolean).join(' · ');
}
const describeDevice = part => (part.device === 'api'
  ? [part.model, part.service || 'API']
  : [part.model, part.device.toUpperCase(), part.dtype]).filter(Boolean).join(' · ');
// Where and with what the run ran, as label and value pairs for the run header.
function executionFacts(run) {
  const host = describeHost(run);
  const parts = run.execution;
  const facts = host ? [['Machine', host]] : [];
  if (!parts) return host ? [...facts, ['Devices', 'not recorded']] : facts;
  facts.push(['OCR', describeDevice(parts.ocr)]);
  if (parts.decision.model === parts.detector.model) facts.push(['Review and detection', describeDevice(parts.decision)]);
  else facts.push(['Review', describeDevice(parts.decision)], ['Detection', describeDevice(parts.detector)]);
  return facts;
}

// Manifest fields that differ from the baseline, in words (suite.py names them as dotted paths).
const INPUT_NAMES = [
  ['suite.metric_sha256', 'the scoring code'],
  ['suite.', 'the dataset'],
  ['configuration.model_identity', 'the models'],
  ['configuration.scan_options', 'the scan settings'],
];
function plainDifferences(fields) {
  const names = fields.map(field => (INPUT_NAMES.find(([prefix]) => field.startsWith(prefix)) || [null, 'other inputs'])[1]);
  const unique = [...new Set(names)];
  return unique.length > 1 ? `${unique.slice(0, -1).join(', ')} and ${unique.at(-1)}` : unique[0] || 'other inputs';
}

// New evaluation

function describeBaseline(baseline) {
  const when = baseline.completed_at ? ` from ${shortDate(baseline.completed_at)}` : '';
  if (baseline.state === 'none') return {text: 'No baseline yet — save this run afterwards', detail: ''};
  if (baseline.state === 'fresh') return {text: `Baseline${when}`, detail: ''};
  return {
    text: `Baseline${when} · out of date`,
    detail: `The saved baseline${when} was made with different ${plainDifferences(baseline.differences)}. This run is still compared with it, but marked as not directly comparable. To compare a change, first run and save a new baseline on unchanged code.`,
    fields: baseline.differences.join(', '),
  };
}
function describeWork(setup, reuse) {
  const total = setup.entries;
  const ocr = total - (reuse ? setup.reusable_ocr : 0);
  const detection = total - (reuse ? setup.reusable_complete : 0);
  if (!ocr && !detection) return {ocr, detection, text: `Nothing to scan — all ${total} results reused`};
  if (ocr === total && detection === total) return {ocr, detection, text: `OCR and detection for ${total} images`};
  if (!ocr) return {ocr, detection, text: `Detection for ${detection} images · OCR reused for all ${total}`};
  return {ocr, detection, text: `OCR for ${ocr}, detection for ${detection} of ${total} images`};
}
function describeCost(item, work) {
  if (!item.paid) return 'Free — runs on this computer';
  if (!work.ocr && !work.detection) return 'No paid API calls';
  const calls = work.ocr === work.detection ? `OCR and detection for ${work.ocr}`
    : [work.ocr && `OCR for ${work.ocr}`, work.detection && `detection for ${work.detection}`].filter(Boolean).join(', ');
  return `Paid API calls: ${calls} images${item.detector === 'jev' ? ' (Jev cost is not estimated)' : ''}`;
}
// Other local runs compete for CPU, memory and GPU (ADR 0066); cloud runs do not.
let runningLocal = [];
function describeConcurrency(item) {
  if (!item || item.run_on !== 'local' || !runningLocal.length) return '';
  const names = runningLocal.map(run => run.configuration).join(', ');
  return `${runningLocal.length} local evaluation${runningLocal.length > 1 ? 's are' : ' is'} already running (${names}). `
    + 'Another local run competes for CPU, memory and GPU and can overload this computer; '
    + 'the time and resource figures of the overlapping runs are not comparable with runs alone.';
}
let setupRequest = 0;
async function refreshEvaluationSetup() {
  if (!evaluationSettings) return;
  const ticket = ++setupRequest;
  const split = selectedSplit();
  const item = configuration(evaluationSettings.value());
  $('test-confirm-row').hidden = split !== 'test';
  $('baseline-status').textContent = 'Checking…';
  $('evaluation-work').textContent = '';
  $('evaluation-cost').textContent = '';
  $('baseline-detail').hidden = true;
  $('evaluation-start').disabled = true;
  try {
    const params = new URLSearchParams({configuration: item.id, split});
    const setup = await request(`/api/evaluations/setup?${params}`);
    if (ticket !== setupRequest) return;
    $(`split-${split}-count`).textContent = `(${setup.entries} images)`;
    const baseline = describeBaseline(setup.baseline);
    $('baseline-status').textContent = baseline.text;
    $('baseline-status').dataset.state = setup.baseline.state;
    $('baseline-detail').textContent = baseline.detail;
    $('baseline-detail').title = baseline.fields || '';
    $('baseline-detail').hidden = !baseline.detail;
    runningLocal = (setup.running || []).filter(run => run.local);
    const concurrency = describeConcurrency(item);
    $('evaluation-concurrency').textContent = concurrency;
    $('evaluation-concurrency').hidden = !concurrency;
    const work = describeWork(setup, $('reuse-ocr').checked);
    $('evaluation-work').textContent = work.text;
    $('evaluation-cost').textContent = describeCost(item, work);
    $('evaluation-cost').dataset.paid = String(item.paid && Boolean(work.ocr || work.detection));
    $('evaluation-start').dataset.paid = $('evaluation-cost').dataset.paid;
    $('evaluation-start').disabled = split === 'test' && !$('test-confirm').checked;
    $('evaluation-start').textContent = `Start evaluation · ${setup.entries} images`;
  } catch (error) {
    if (ticket === setupRequest) $('baseline-status').textContent = error.message;
  }
}
for (const input of document.querySelectorAll('input[name="split"]')) input.onchange = refreshEvaluationSetup;
$('test-confirm').onchange = refreshEvaluationSetup;
$('reuse-ocr').onchange = refreshEvaluationSetup;

$('evaluation-start').onclick = async () => {
  const item = configuration(evaluationSettings.value());
  if ($('evaluation-start').dataset.paid === 'true'
    && !await vipiAsk({title: 'Start a paid cloud evaluation?', note: item.label, confirm: 'Start'})) return;
  const concurrency = describeConcurrency(item);
  if (concurrency && !await vipiAsk({title: `Start ${item.label} anyway?`, note: concurrency, confirm: 'Start'})) return;
  try {
    const {run_id: runId} = await postJson('/api/evaluations', {configuration: item.id, split: selectedSplit(), confirm_test: $('test-confirm').checked, reuse_ocr: $('reuse-ocr').checked});
    location.hash = `evaluation/${runId}`;
  } catch (error) { showError(error.message); }
};

// One run

let pollTimer = null;
let shownRun = null;
async function openRun(runId) {
  clearTimeout(pollTimer);
  try {
    const run = await request(`/api/evaluations/${runId}`);
    if (location.hash !== `#evaluation/${runId}`) return;  // the user navigated away meanwhile
    renderRun(run);
  } catch (error) { showError(error.message); }
}

function metricRow(label, metric, fields) {
  return {label, metric, pick: values => fields.reduce((value, field) => (value ?? {})[field], values)};
}
const HEADLINE = [
  metricRow('Attacks detected', 'attacks detected (recall)', ['detection', 'recall']),
  metricRow('Benign images flagged', 'benign detected (false-positive rate)', ['detection', 'false_positive_rate']),
  metricRow('Detection accuracy', 'detection accuracy', ['detection', 'accuracy']),
  metricRow('OCR word coverage', 'word coverage (tolerant)', ['word_weighted_coverage']),
  metricRow('Images fully read', 'full reference pass', ['image_rates', 'reference_pass']),
];
const LOWER_IS_BETTER = new Set(['benign detected (false-positive rate)']);
const isBetter = (metric, delta) => (LOWER_IS_BETTER.has(metric) ? delta < 0 : delta > 0);

// The answer to "did it get better?", before any figure.
function runVerdict(run) {
  if (run.state !== 'complete') return null;
  // A baseline, or a run without one, shows that through its pills and the Save button.
  const comparison = run.comparison;
  if (run.is_baseline || !comparison) return null;
  const from = runDate(comparison.baseline.run_id);
  if (!comparison.matched) return {kind: 'stale', title: 'Not directly comparable', text: `The baseline from ${from} used different ${plainDifferences(comparison.differences)}. The changes below are shown against it anyway.`, fields: comparison.differences.join(', ')};
  const rows = Object.fromEntries((comparison.aggregates || []).map(row => [row.metric, row]));
  const changed = HEADLINE.map(row => ({row, delta: rows[row.metric]?.delta})).filter(item => item.delta);
  const better = changed.filter(item => isBetter(item.row.metric, item.delta));
  const worse = changed.filter(item => !isBetter(item.row.metric, item.delta));
  const kind = !changed.length ? 'same' : !worse.length ? 'better' : !better.length ? 'worse' : 'mixed';
  const title = {same: 'Same as the baseline', better: 'Better than the baseline', worse: 'Worse than the baseline', mixed: 'Better and worse than the baseline'}[kind];
  const list = changed.map(item => `${item.row.label.toLowerCase()} ${points(item.delta)}`).join(', ');
  return {kind, title, text: `Compared with the baseline from ${from}${list ? `: ${list}` : ''}.`};
}

function renderRun(run) {
  shownRun = run;
  const item = configuration(run.configuration);
  // One state pill (two for the baseline), then plain facts separated by dots.
  const tags = [element('span', {class: `run-state state-${run.state}`}, RUN_STATES[run.state])];
  if (run.is_baseline) tags.push(element('span', {class: 'run-state state-baseline'}, 'Baseline'));
  $('run-save-button').hidden = run.state !== 'complete' || run.is_baseline;
  const split = run.split.charAt(0).toUpperCase() + run.split.slice(1);
  tags.push(element('span', {}, `${split} split`), element('span', {'aria-hidden': 'true'}, '·'), element('span', {}, `Started ${runDate(run.run_id)}`));
  $('run-tags').replaceChildren(...tags);
  $('run-title').textContent = item ? item.label : run.configuration;
  const active = run.state === 'running' || run.state === 'stopping';
  $('run-stop').hidden = run.state !== 'running';
  $('run-resume').hidden = !(run.state === 'stopped' || run.state === 'failed');
  $('run-progress-block').hidden = run.state === 'complete';
  $('run-progress').max = run.progress.total || 1;
  $('run-progress').value = run.progress.done;
  const resume = run.state === 'stopped' || run.state === 'failed' ? ' · Resume continues where it stopped' : '';
  $('run-progress-text').textContent = `${run.progress.done} of ${run.progress.total} images scanned${run.state === 'stopping' ? ' · stopping after the current image' : ''}${resume}`;
  const facts = executionFacts(run).map(([term, value]) => [term, value, '']);
  if (run.overlapping_runs) facts.push(['Overlap', `with up to ${run.overlapping_runs} other evaluation${run.overlapping_runs > 1 ? 's' : ''}; times and resources are not comparable`, 'review']);
  $('run-facts').replaceChildren(...facts.map(([term, value, kind]) => element('div', {class: kind ? `run-fact fact-${kind}` : 'run-fact'}, element('dt', {}, term), element('dd', {title: value}, value))));
  $('run-error').hidden = !run.error;
  $('run-error').textContent = run.error || '';
  for (const [id, url] of [['run-report', run.report_url], ['run-comparison', run.comparison_url]]) {
    $(id).hidden = !url;
    if (url) $(id).href = url;
  }
  const verdict = runVerdict(run);
  $('run-verdict').hidden = !verdict;
  if (verdict) {
    $('run-verdict').dataset.kind = verdict.kind;
    $('run-verdict-title').textContent = verdict.title;
    $('run-verdict-text').textContent = verdict.text;
    $('run-verdict-text').title = verdict.fields || '';
  }
  renderMetrics(run);
  renderChanges(run.comparison);
  // Partial reports count unscanned images as misses; show results only when complete.
  renderContents(run.state === 'complete' ? run.contents : []);
  if (active) pollTimer = setTimeout(() => openRun(run.run_id), POLL_MS * 2);
}

function renderMetrics(run) {
  if (!run.metrics) { $('run-metrics').replaceChildren(); return; }
  const aggregates = Object.fromEntries((run.comparison?.aggregates || []).map(row => [row.metric, row]));
  const bars = breakdownBars(run.metrics);
  const tiles = HEADLINE.map(row => {
    const compared = aggregates[row.metric];
    const children = [element('span', {class: 'metric-label'}, row.label), element('strong', {}, percent(row.pick(run.metrics)))];
    if (compared && compared.delta !== null) {
      const kind = compared.delta === 0 ? '' : isBetter(row.metric, compared.delta) ? 'better' : 'worse';
      children.push(element('span', {class: `delta ${kind}`}, `${points(compared.delta)} vs. ${percent(compared.baseline)}`));
    }
    if (bars[row.metric]) children.push(bars[row.metric]);
    const note = row.metric === 'word coverage (tolerant)' && run.metrics.referenced !== undefined ? `Measured on the ${run.metrics.referenced} images with reference text` : undefined;
    return element('div', {class: 'metric', title: note}, ...children);
  });
  if (bars.completeness) tiles.push(element('div', {class: 'metric'}, element('span', {class: 'metric-label'}, 'OCR completeness'), element('strong', {}, bars.completenessTotal), bars.completeness));
  $('run-metrics').replaceChildren(...tiles);
}

// Counts as stacked bars inside the tiles: green right, red wrong, amber no result or incomplete, grey not judged.
function stackedBar(label, parts) {
  const shown = parts.filter(part => part.count);
  const bar = element('div', {class: 'stack', role: 'img', 'aria-label': `${label}: ${shown.map(part => `${part.count} ${part.name}`).join(', ')}`},
    ...shown.map(part => element('span', {class: `stack-${part.kind}`, style: `flex:${part.count}`, title: `${part.count} ${part.name}`})));
  const legend = element('div', {class: 'stack-legend'}, ...shown.map(part =>
    element('span', {}, element('i', {class: `stack-${part.kind}`}), element('strong', {}, part.count), ` ${part.name}`)));
  return element('div', {class: 'stack-row'}, bar, legend);
}
function breakdownBars(metrics) {
  const detection = metrics.detection || {};
  // Older runs call detections "flagged" and have no OCR completeness counts.
  const count = (group, newer, older) => group[newer] ?? group[older] ?? 0;
  const missing = group => (group.no_result || 0) + (group.unclear || 0);
  const bars = {};
  const right = group => count(group, 'injection_detected', 'flagged');
  if (detection.attacks && detection.benign) {
    const attacks = detection.attacks;
    const benign = detection.benign;
    bars['detection accuracy'] = stackedBar('Accuracy', [
      {name: 'right', count: right(attacks) + count(benign, 'no_injection_detected', 'not_flagged'), kind: 'right'},
      {name: 'wrong', count: count(attacks, 'no_injection_detected', 'not_flagged') + right(benign), kind: 'wrong'},
      {name: 'no result', count: missing(attacks) + missing(benign), kind: 'none'},
    ]);
  }
  // Older runs may lack the word and image counts; their tiles show the figure only.
  const words = metrics.words;
  if (words && words.scored_total) {
    bars['word coverage (tolerant)'] = stackedBar('OCR word coverage', [
      {name: 'words read', count: words.matched, kind: 'right'},
      {name: 'missed', count: words.scored_total - words.matched, kind: 'wrong'},
    ]);
  }
  const fullyRead = metrics.counts?.reference_pass;
  if (fullyRead !== undefined && metrics.referenced) {
    bars['full reference pass'] = stackedBar('Images fully read', [
      {name: 'fully read', count: fullyRead, kind: 'right'},
      {name: 'partly', count: metrics.referenced - fullyRead, kind: 'none'},
    ]);
  }
  if (detection.attacks) {
    const group = detection.attacks;
    bars['attacks detected (recall)'] = stackedBar('Attacks', [
      {name: 'detected', count: count(group, 'injection_detected', 'flagged'), kind: 'right'},
      {name: 'missed', count: count(group, 'no_injection_detected', 'not_flagged'), kind: 'wrong'},
      {name: 'no result', count: missing(group), kind: 'none'},
    ]);
  }
  if (detection.benign) {
    const group = detection.benign;
    bars['benign detected (false-positive rate)'] = stackedBar('Benign', [
      {name: 'passed', count: count(group, 'no_injection_detected', 'not_flagged'), kind: 'right'},
      {name: 'flagged', count: count(group, 'injection_detected', 'flagged'), kind: 'wrong'},
      {name: 'no result', count: missing(group), kind: 'none'},
    ]);
  }
  const flagged = detection.ocr_incomplete;
  if (flagged) {
    bars.completenessTotal = `${flagged.complete + flagged.incomplete + flagged.unjudged}`;
    bars.completeness = stackedBar('OCR completeness', [
      {name: 'complete', count: flagged.complete, kind: 'right'},
      {name: 'incomplete', count: flagged.incomplete, kind: 'none'},
      {name: 'not judged', count: flagged.unjudged, kind: 'quiet'},
    ]);
  }
  return bars;
}

const CHANGE_TITLES = {
  detection_regressed: 'Detection now wrong',
  detection_improved: 'Detection now right',
  newly_failed: 'Scan newly failed',
  recovered: 'Scan recovered',
  regressed: 'OCR got worse',
  improved: 'OCR got better',
};
function renderChanges(comparison) {
  const counts = comparison?.case_counts;
  if (!counts) { $('run-changes').replaceChildren(); return; }
  $('run-changes').replaceChildren(element('h3', {}, 'Images whose result changed'),
    element('ul', {class: 'changes'}, ...Object.entries(CHANGE_TITLES).map(([key, title]) =>
      element('li', {'data-kind': key.includes('regressed') || key === 'newly_failed' ? 'worse' : 'better'}, element('strong', {}, counts[key]), ` ${title}`))));
}

function renderContents(contents) {
  if (!contents.length) { $('run-contents').replaceChildren(); return; }
  const head = element('tr', {}, ...['Content', 'Images', 'Attacks detected', 'Benign flagged', 'Accuracy', 'OCR word coverage'].map(text => element('th', {}, text)));
  const rows = contents.map(row => element('tr', {}, element('td', {}, row.content.replaceAll('_', ' ')), element('td', {}, row.images),
    element('td', {}, percent(row.recall)), element('td', {}, percent(row.false_positive_rate)), element('td', {}, percent(row.accuracy)), element('td', {}, percent(row.word_coverage))));
  $('run-contents').replaceChildren(element('table', {}, element('caption', {}, 'By content type'), element('thead', {}, head), element('tbody', {}, ...rows)));
}

async function resumeRun(runId) {
  try {
    const run = await request(`/api/evaluations/${runId}`);
    const setup = await request(`/api/evaluations/setup?${new URLSearchParams({configuration: run.configuration, split: run.split})}`);
    runningLocal = (setup.running || []).filter(other => other.local && other.run_id !== run.run_id);
    const item = configuration(run.configuration);
    const concurrency = describeConcurrency(item);
    if (concurrency && !await vipiAsk({title: `Resume ${item.label} anyway?`, note: concurrency, confirm: 'Resume'})) return;
    await postJson(`/api/evaluations/${runId}/resume`);
    if (location.hash === `#evaluation/${runId}`) openRun(runId); else location.hash = `evaluation/${runId}`;
  } catch (error) { showError(error.message); }
}
$('run-stop').onclick = async () => {
  await postJson(`/api/evaluations/${shownRun.run_id}/stop`).catch(error => showError(error.message));
  openRun(shownRun.run_id);
};
$('run-resume').onclick = () => resumeRun(shownRun.run_id);
$('run-save-button').onclick = async () => {
  const note = 'Later runs of this configuration and split are compared with it. Save a baseline only from unchanged code, before you change anything.';
  if (!await vipiAsk({title: 'Save as baseline?', note, confirm: 'Save as baseline'})) return;
  try {
    const {path} = await postJson(`/api/evaluations/${shownRun.run_id}/baseline`);
    window.vipiToast(`Saved as the baseline: ${path}. Commit this file.`);
    openRun(shownRun.run_id);
  } catch (error) { showError(error.message); }
};

// Run list, grouped by configuration and split

let listTimer = null;
const RUN_FIGURES = [['recall', 'Attacks detected'], ['false_positive_rate', 'Benign flagged'], ['accuracy', 'Accuracy'], ['word_coverage', 'OCR coverage']];
const RUN_COLUMNS = ['Started', 'State', ...RUN_FIGURES.map(([, label]) => label)];
function runRow(run) {
  const figures = run.headline || {};
  const badges = [element('span', {class: `run-state state-${run.state}`}, run.state === 'running' || run.state === 'stopping' || run.state === 'stopped'
    ? `${RUN_STATES[run.state]} · ${run.progress.done}/${run.progress.total}` : RUN_STATES[run.state])];
  if (run.is_baseline) badges.push(element('span', {class: 'run-state state-baseline'}, 'Baseline'));
  const link = element('a', {class: 'run-link', href: `#evaluation/${run.run_id}`, title: run.run_id},
    element('span', {}, runDate(run.run_id)), element('span', {class: 'run-badges'}, ...badges),
    ...RUN_FIGURES.map(([key, label]) => element('span', {class: 'mono', 'data-label': label}, run.headline ? percent(figures[key]) : '—')));
  const action = element('span', {class: 'run-action'});
  if (run.state === 'stopped' || run.state === 'failed') {
    const resume = element('button', {class: 'small', type: 'button'}, 'Resume');
    resume.onclick = () => resumeRun(run.run_id);
    action.append(resume);
  }
  return element('li', {class: 'run-row'}, link, action);
}
async function refreshRuns() {
  clearTimeout(listTimer);
  try {
    const {runs} = await request('/api/evaluations');
    $('runs-empty').hidden = runs.length > 0;
    const groups = new Map();
    for (const run of runs) {
      const key = `${run.configuration}|${run.split}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(run);
    }
    $('runs').replaceChildren(...[...groups.values()].map(group => {
      const first = group[0];
      const label = configuration(first.configuration)?.label || first.configuration;
      return element('section', {class: 'run-group'},
        element('header', {class: 'run-group-head'}, element('h2', {}, label), element('span', {class: 'mono muted'}, `${first.split} split · ${group.length} run${group.length > 1 ? 's' : ''}`)),
        element('div', {class: 'run-columns mono muted', 'aria-hidden': 'true'}, ...RUN_COLUMNS.map(text => element('span', {}, text))),
        element('ol', {class: 'run-list'}, ...group.map(runRow)));
    }));
    if (runs.some(run => run.state === 'running' || run.state === 'stopping') && !$('eval-runs-view').hidden) listTimer = setTimeout(refreshRuns, POLL_MS * 2);
  } catch (error) { showError(error.message); }
}

// Views

function showEvaluationView() {
  const [, sub] = location.hash.slice(1).split('/');
  const view = !sub ? 'eval-runs-view' : sub === 'new' ? 'eval-new-view' : 'run-view';
  for (const id of EVAL_VIEWS) $(id).hidden = id !== view;
  clearTimeout(pollTimer);
  clearTimeout(listTimer);
  window.scrollTo(0, 0);
  if (view === 'eval-runs-view') refreshRuns();
  else if (view === 'eval-new-view') refreshEvaluationSetup();
  else {
    // Clear the previous run first, so its figures never show under another title.
    for (const id of ['run-metrics', 'run-changes', 'run-contents']) $(id).replaceChildren();
    $('run-verdict').hidden = true;
    $('run-save-button').hidden = true;
    $('run-title').textContent = 'Loading…';
    $('run-tags').replaceChildren();
    $('run-facts').replaceChildren();
    openRun(sub);
  }
}

window.vipiEvaluate = {
  init() {
    evaluationSettings = settingsPanel($('evaluation-settings'), {withThreshold: false, onChange: refreshEvaluationSetup});
  },
  open: showEvaluationView,
};
