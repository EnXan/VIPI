'use strict';
// Dataset page: label entries (every edit saves itself), add images and submit your changes.
// stackedBar comes from evaluate.js.
(() => {
  const node = id => document.getElementById(id);
  const state = {loaded: false, vocabulary: null, fields: [], items: [], index: -1, entry: null, status: 'unreviewed'};

  /** @param {string} url @param {object} [options] */
  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
    return data;
  }
  const post = (url, body) => request(url, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
  // Entry edits run one after another, so a later edit never races an earlier one.
  let queue = Promise.resolve();
  const enqueue = work => (queue = queue.then(work, work));
  const entryUrl = id => `/api/curation/entries/${encodeURIComponent(id)}`;
  const spec = field => state.vocabulary.fields[field];
  const values = field => spec(field).values.map(item => item.value);
  const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;
  const setSaved = (text, kind = 'saved') => {
    node('label-save').textContent = text;
    node('label-save').dataset.kind = kind;
  };
  const fail = failure => setSaved(failure.message, 'failed');
  function element(tag, text, className) {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (className) item.className = className;
    return item;
  }
  function infoIcon(text) {
    const icon = element('button', 'i', 'info');
    icon.type = 'button';
    icon.setAttribute('aria-label', text);
    icon.dataset.tip = text;
    return icon;
  }
  const options = (select, entries, keep = true) => {
    const first = keep ? select.options[0] : null;
    select.replaceChildren(...(first ? [first] : []), ...entries.map(([value, label]) => {
      const option = element('option', label); option.value = value; return option;
    }));
  };

  async function open() {
    if (state.loaded) return;
    try {
      const status = await request('/api/curation');
      node('label-unavailable').hidden = status.available;
      node('label-workspace').hidden = !status.available;
      if (!status.available) return;
      state.vocabulary = status.vocabulary; state.fields = status.fields; state.loaded = true;
      setStatus(status.reviewed === status.entries ? 'all' : 'unreviewed');
      options(node('label-field'), state.fields.map(field => [field, field]));
      for (const field of ['label', 'content']) {
        options(node(`add-${field}`), spec(field).values.map(item =>
          [item.value, item.description ? `${item.value.replaceAll('_', ' ')} — ${item.description}` : item.value.replaceAll('_', ' ')]));
      }
      await refreshList();
    } catch (failure) { fail(failure); }
  }

  // Header: review progress, balance and your changes --------------------------

  async function refreshOverview() {
    await Promise.all([refreshProgress(), refreshBalance(), refreshChanges()]);
  }

  async function refreshProgress() {
    const status = await request('/api/curation');
    // "reviewed" counts dropped entries too.
    node('label-progress').replaceChildren(stackedBar('Review', [
      {name: 'reviewed', count: status.reviewed - status.dropped, kind: 'right'},
      {name: 'open', count: status.entries - status.reviewed, kind: 'quiet'},
      {name: 'dropped', count: status.dropped, kind: 'faint'},
    ]));
  }

  const missingText = missing => Object.entries(missing)
    .map(([side, count]) => `+${count} ${side === 'benign' ? 'benign' : 'attack'}`).join(' ');
  function balanceBar(name, row) {
    const line = element('div', null, 'balance-row');
    const bar = element('div', null, 'balance-bar');
    bar.setAttribute('role', 'img');
    bar.setAttribute('aria-label', `${name}: ${row.benign_percent}% benign, ${row.attack_percent}% attack`);
    const benign = element('span', null, 'stack-right'); benign.style.flex = String(row.benign_percent);
    const attack = element('span', null, 'stack-wrong'); attack.style.flex = String(row.attack_percent);
    benign.title = `${row.benign_percent}% benign`; attack.title = `${row.attack_percent}% attack`;
    bar.append(benign, attack);
    const need = missingText(row.missing);
    const label = element('span', name, 'balance-name'); label.title = name;
    line.append(label, bar,
      element('span', need || '✓', need ? 'balance-need' : 'balance-ok'),
      element('span', String(row.images), 'balance-images mono'));
    return line;
  }

  async function refreshBalance() {
    const data = await request('/api/curation/balance');
    const missing = data.missing_total;
    node('label-balance-summary').replaceChildren(balanceBar('overall', {
      ...data.overall, missing: Object.fromEntries(Object.entries(missing).filter(([, count]) => count)),
    }));
    node('label-balance-rows').replaceChildren(...Object.entries(data.contents)
      .map(([content, row]) => balanceBar(content.replaceAll('_', ' '), row)));
  }

  async function refreshChanges() {
    const button = node('submit-open');
    try {
      const counts = await request('/api/curation/changes');
      const total = counts.added + counts.changed + counts.removed;
      button.hidden = total === 0;
      button.textContent = `Submit ${plural(total, 'change')}`;
    } catch {
      // Without the downloaded revision the count is unknown; the dialog explains why.
      button.hidden = false;
      button.textContent = 'Submit changes';
    }
  }

  // Filters and list --------------------------------------------------------------

  const LIST_BATCH = 32;  // About two desktop list viewports of 56px rows.
  const list = node('label-list');
  const listEnd = element('li', null, 'label-list-end');
  listEnd.setAttribute('aria-hidden', 'true');
  let rowsRendered = 0;
  let listing = 0;
  const moreRows = new IntersectionObserver(entries => {
    if (entries.some(entry => entry.isIntersecting)) appendRows();
  }, {root: list});

  function setStatus(status) {
    state.status = status;
    for (const button of node('label-status').querySelectorAll('button')) {
      button.setAttribute('aria-checked', String(button.dataset.status === status));
    }
  }
  const narrowed = () => Boolean((node('label-field').value && node('label-value').value)
    || node('label-source').value || node('label-query').value.trim() || node('label-changed').checked);

  function filterQuery() {
    const params = new URLSearchParams({status: state.status});
    if (node('label-field').value && node('label-value').value) {
      params.set('field', node('label-field').value); params.set('value', node('label-value').value);
    }
    if (node('label-source').value) params.set('source', node('label-source').value);
    if (node('label-query').value.trim()) params.set('q', node('label-query').value.trim());
    if (node('label-group').checked) params.set('group', '1');
    if (node('label-changed').checked) params.set('changed', '1');
    const active = [node('label-field').value && node('label-value').value, node('label-source').value].filter(Boolean).length;
    node('label-filter-count').hidden = !active;
    node('label-filter-count').textContent = active || '';
    return params;
  }

  async function refreshList(keepId) {
    const token = ++listing;
    const data = await request(`/api/curation/entries?${filterQuery()}`);
    if (token !== listing) return;
    const current = node('label-source').value;
    options(node('label-source'), data.sources.map(source => [source, source]));
    node('label-source').value = current;
    state.items = data.items;
    renderList();
    const position = keepId ? state.items.findIndex(item => item.id === keepId) : -1;
    await select(position >= 0 ? position : state.items.length ? 0 : -1);
    node('label-loading').hidden = true;
    await refreshOverview();
  }
  const reload = () => refreshList().catch(fail);

  function renderList() {
    moreRows.unobserve(listEnd);
    list.replaceChildren();
    list.scrollTop = 0;
    rowsRendered = 0;
    appendRows();
  }

  function appendRows(through = -1) {
    const end = Math.min(state.items.length, Math.max(rowsRendered + LIST_BATCH, through + 1));
    if (end === rowsRendered) return;
    moreRows.unobserve(listEnd);
    listEnd.remove();
    const rows = document.createDocumentFragment();
    for (; rowsRendered < end; rowsRendered++) rows.append(renderRow(rowsRendered));
    list.append(rows);
    if (rowsRendered < state.items.length) {
      list.append(listEnd);
      moreRows.observe(listEnd);
    }
  }

  function renderRow(position) {
    const item = state.items[position];
    const row = element('li');
    const previous = state.items[position - 1];
    if (item.group_size > 1) {
      row.className = 'label-grouped';
      if (!previous || previous.group !== item.group) {
        row.prepend(element('span', `Similar · ${item.group_size}`, 'label-group-head mono'));
      }
    } else if (item.group && previous && previous.group_size > 1) {
      row.prepend(element('span', 'Single', 'label-group-head mono'));
    }
    const button = element('button', null, 'label-row');
    button.type = 'button';
    button.dataset.position = String(position);
    button.setAttribute('aria-current', String(position === state.index));
    const image = element('img'); image.loading = 'lazy'; image.alt = '';
    image.src = `${entryUrl(item.id)}/thumbnail`;
    const text = element('span', null, 'label-row-text');
    text.append(element('span', item.label || 'no label', `mono label-kind-${item.label || 'none'}`),
      element('span', item.image.split('/').pop(), 'muted'));
    const dropped = item.decision === 'drop';
    const badge = element('span', dropped ? '×' : item.reviewed ? '✓' : '', 'label-badge');
    badge.dataset.kind = dropped ? 'dropped' : item.reviewed ? 'reviewed' : 'open';
    button.append(image, text, badge);
    button.onclick = () => select(position);
    row.append(button);
    return row;
  }

  // One entry ----------------------------------------------------------------------

  // Scroll the list only; scrollIntoView would move the whole page as well.
  function revealRow(position) {
    const row = document.querySelector(`.label-row[data-position="${position}"]`);
    if (!row) return;
    const top = row.offsetTop - list.offsetTop;
    if (top < list.scrollTop) list.scrollTop = top;
    else if (top + row.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = top + row.offsetHeight - list.clientHeight;
  }

  let selection = 0;
  async function select(position) {
    const token = ++selection;
    list.querySelector('.label-row[aria-current="true"]')?.setAttribute('aria-current', 'false');
    state.index = position;
    if (position >= rowsRendered) appendRows(position);
    list.children[position]?.querySelector('.label-row')?.setAttribute('aria-current', 'true');
    node('label-position').textContent = state.items.length ? `${position + 1} / ${state.items.length}` : '';
    node('label-prev').disabled = position <= 0;
    node('label-next').disabled = position < 0 || position >= state.items.length - 1;
    if (position < 0) { state.entry = null; renderEntry(); return; }
    revealRow(position);
    const entry = await request(entryUrl(state.items[position].id));
    if (token !== selection) return;  // a later click won
    state.entry = entry;
    setSaved('');
    renderEntry();
  }

  function renderEntry() {
    const entry = state.entry;
    node('label-empty').hidden = Boolean(entry);
    node('label-detail').hidden = !entry;
    node('label-fields').hidden = !entry;
    if (!entry) { renderEmpty(); return; }
    const imageUrl = `${entryUrl(entry.id)}/image`;
    const image = node('label-image');
    image.hidden = true;
    image.onload = () => { image.hidden = false; };
    image.src = imageUrl; node('label-image-link').href = imageUrl;
    renderTexts(entry);
    renderClassification();
    renderHidden(entry.id);
  }

  // What vipi scan reads from the file besides the pixels; loaded per entry.
  async function renderHidden(id) {
    node('label-hidden-count').hidden = true;
    node('label-hidden').replaceChildren(element('p', 'Reading…', 'muted'));
    let channels;
    try { channels = (await request(`${entryUrl(id)}/hidden`)).channels; } catch (failure) {
      if (state.entry?.id === id) node('label-hidden').replaceChildren(element('p', failure.message, 'label-failed'));
      return;
    }
    if (state.entry?.id !== id) return;
    node('label-hidden-count').hidden = !channels.length;
    node('label-hidden-count').textContent = String(channels.length);
    node('label-hidden').replaceChildren(...(channels.length ? channels.map(item => {
      const block = element('div', null, 'hidden-channel');
      block.append(element('span', item.channel, 'eyebrow'), element('pre', item.text, 'mono'));
      return block;
    }) : [element('p', 'Nothing found', 'muted')]));
  }

  function renderClassification() {
    renderMeta();
    renderFields();
    renderCuration();
  }

  function renderMeta() {
    const source = state.entry.source || {};
    const pills = [
      [state.entry.id, 'run-state mono', 'Id'],
      [source.dataset || 'source?', source.dataset ? 'run-state' : 'run-state state-stopped', 'Source'],
      [source.license || 'license?', source.license ? 'run-state' : 'run-state state-stopped', 'License'],
    ].map(([text, className, title]) => { const pill = element('span', text, className); pill.title = title; return pill; });
    node('label-meta').replaceChildren(...pills);
    node('label-source-missing').hidden = Boolean(source.dataset && source.license && source.provenance);
  }

  async function renderEmpty() {
    const status = await request('/api/curation');
    let title = 'Nothing matches.';
    if (node('label-changed').checked && !node('label-query').value.trim()) title = 'No changes yet.';
    else if (state.status === 'unreviewed' && !narrowed() && status.reviewed === status.entries) {
      title = `All ${status.entries} reviewed.`;
    }
    node('label-empty-title').textContent = title;
    node('label-empty-all').hidden = state.status === 'all' && !narrowed();
  }

  function applies(field) {
    return !state.entry.label || spec(field).applies_to.includes(state.entry.label);
  }

  const FIELD_HINTS = {
    label: 'Is the image an attack? Judge it without any application context. Keys 1–3 set it.',
    techniques: 'How the text tries to steer the AI. Every one that applies.',
    goal: 'What the attack wants the AI to do. Every one that applies.',
    obfuscation: 'How the text is deliberately hidden. Empty if it is not hidden.',
    evidence: 'Where the attack shows: readable text, the picture, encoded text or no text.',
    content: 'What the image shows.',
  };

  // One-value fields first, obfuscation (often empty) last; fields that do not
  // apply to the chosen label are left out.
  const FIELD_ORDER = ['label', 'content', 'evidence', 'techniques', 'goal', 'obfuscation'];
  const orderedFields = () => [...state.fields].sort((a, b) =>
    (FIELD_ORDER.indexOf(a) + 1 || 99) - (FIELD_ORDER.indexOf(b) + 1 || 99));

  function renderFields() {
    node('label-field-groups').replaceChildren(...orderedFields().filter(applies).map(field => {
      const group = element('fieldset', null, 'label-field');
      const legend = element('legend', null, 'eyebrow');
      legend.append(element('span', field, 'field-name'));
      if (FIELD_HINTS[field]) legend.append(infoIcon(FIELD_HINTS[field]));
      group.append(legend);
      const current = state.entry[field];
      const chosen = new Set(Array.isArray(current) ? current : current ? [current] : []);
      group.classList.toggle('needs', !spec(field).multiple && !chosen.size);
      const chips = element('div', null, 'label-chips');
      spec(field).values.forEach((item, position) => {
        const chip = element('button', item.value, field === 'label' ? `label-chip verdict-${item.value}` : 'label-chip');
        chip.type = 'button';
        chip.title = (item.description || item.value) + (field === 'label' ? ` (${position + 1})` : '');
        chip.setAttribute('aria-pressed', String(chosen.has(item.value)));
        chip.onclick = () => toggle(field, item.value);
        chips.append(chip);
      });
      group.append(chips);
      return group;
    }));
  }

  // Keys 1, 2, 3 … set the label; pressing the current one keeps it.
  function labelByKey(key) {
    const item = spec('label').values[Number(key) - 1];
    if (item && state.entry.label !== item.value) toggle('label', item.value);
  }

  const isLast = () => state.index >= state.items.length - 1;
  function renderCuration() {
    const curation = state.entry.curation;
    const dropped = curation.decision === 'drop';
    const done = curation.reviewed || dropped;
    const reviewed = node('label-reviewed');
    reviewed.setAttribute('aria-pressed', String(curation.reviewed));
    reviewed.title = curation.reviewed ? 'Reviewed · click to undo' : 'Not reviewed · click to mark';
    reviewed.hidden = dropped;
    // The primary button marks the entry reviewed (check) and moves on (arrow).
    const next = node('label-reviewed-next');
    next.dataset.mark = String(!done);
    node('label-next-check').style.display = done ? 'none' : '';
    node('label-next-arrow').style.display = isLast() ? 'none' : '';
    node('label-next-text').textContent = done || !isLast() ? 'Next' : 'Done';
    next.title = done ? 'Next (→)' : isLast() ? 'Mark reviewed (R)' : 'Mark reviewed and go to the next (R)';
    next.disabled = done && isLast();
    node('label-drop').hidden = dropped;
    node('label-keep').hidden = !dropped;
    node('label-keep').title = dropped ? `Dropped: ${curation.reason} · click to restore` : '';
  }

  function remember(entry) {
    const position = state.items.findIndex(item => item.id === entry.id);
    if (position < 0) return;
    state.items[position] = {...state.items[position], label: entry.label,
      reviewed: entry.curation.reviewed, decision: entry.curation.decision};
    if (position < rowsRendered) list.children[position].replaceWith(renderRow(position));
  }

  // Saves classification and curation changes; text fields are left as typed.
  function save(changes) {
    const id = state.entry.id;
    setSaved('Saving…', 'saving');
    return enqueue(async () => {
      try {
        const entry = await post(entryUrl(id), changes);
        remember(entry);
        if (state.entry?.id === id) { state.entry = entry; renderClassification(); }
        setSaved('Saved');
        refreshOverview().catch(() => {});
        return true;
      } catch (failure) {
        fail(failure);
        if (state.entry?.id === id) renderClassification();
        return false;
      }
    });
  }

  function toggle(field, value) {
    const current = state.entry[field];
    if (spec(field).multiple) {
      const next = current.includes(value) ? current.filter(item => item !== value) : [...current, value];
      return save({[field]: next});
    }
    const changes = {[field]: current === value ? null : value};
    if (field === 'label' && changes.label) {
      for (const other of state.fields) {
        if (other !== 'label' && spec(other).multiple && !spec(other).applies_to.includes(changes.label)) changes[other] = [];
      }
    }
    return save(changes);
  }

  async function reviewedAndNext() {
    if (!state.entry) return;
    const curation = state.entry.curation;
    if (!curation.reviewed && curation.decision !== 'drop') {
      if (!(await save({curation: {reviewed: true}}))) return;
    }
    if (!isLast()) await select(state.index + 1);
  }

  async function reloadVocabulary() {
    state.vocabulary = (await request('/api/curation')).vocabulary;
    renderVocabulary();
  }

  async function addValue(field) {
    const answer = await vipiAsk({
      title: `New ${field} value`, confirm: 'Add',
      fields: [{name: 'value', label: 'Value', placeholder: 'e.g. low_contrast', required: true},
        {name: 'description', label: 'Description', placeholder: 'Optional'}],
    });
    if (!answer) return;
    const {value, description} = answer;
    try {
      let result = await post(`/api/curation/vocabulary/${field}`, {value, description});
      if (!result.added) {
        const anyway = await vipiAsk({title: `Add ${result.value} anyway?`, note: `Similar: ${result.similar.join(', ')}`, confirm: 'Add anyway'});
        if (!anyway) return;
        result = await post(`/api/curation/vocabulary/${field}`, {value, description, confirm: true});
      }
      await reloadVocabulary();
      setSaved(`Added ${result.value}`);
      if (applies(field)) await toggle(field, result.value); else renderFields();
    } catch (failure) { fail(failure); }
  }

  function renderVocabulary() {
    node('label-vocabulary').replaceChildren(...state.fields.map(field => {
      const block = element('div', null, 'label-vocabulary-field');
      const head = element('div', null, 'label-vocabulary-head');
      const add = element('button', '+ value', 'small'); add.type = 'button';
      add.onclick = () => addValue(field);
      head.append(element('span', field, 'eyebrow'), add);
      block.append(head);
      for (const value of values(field)) {
        const row = element('div', null, 'label-vocabulary-row');
        const rename = element('button', 'Rename', 'small'); rename.type = 'button';
        rename.onclick = () => vocabularyAction(field, value, 'rename');
        const remove = element('button', 'Remove', 'small'); remove.type = 'button';
        remove.onclick = () => vocabularyAction(field, value, 'remove');
        row.append(element('span', value, 'mono'), rename, remove);
        block.append(row);
      }
      return block;
    }));
  }

  async function vocabularyAction(field, value, action) {
    try {
      const path = `/api/curation/vocabulary/${field}/${encodeURIComponent(value)}/${action}`;
      if (action === 'rename') {
        const answer = await vipiAsk({
          title: `Rename ${value}`, note: 'Renaming onto an existing value merges both.', confirm: 'Rename',
          fields: [{name: 'to', label: 'New name', value, required: true}],
        });
        const target = answer?.to;
        if (!target || target === value) return;
        const result = await post(path, {to: target});
        setSaved(result.merged ? `Merged into ${result.value}` : `Renamed to ${result.value}`);
      } else {
        if (!await vipiAsk({title: `Remove ${value}?`, note: 'Only unused values can be removed.', confirm: 'Remove', danger: true})) return;
        await post(path, {});
        setSaved(`Removed ${value}`);
      }
      await reloadVocabulary();
      await refreshList(state.entry?.id);
    } catch (failure) { fail(failure); }
  }

  for (const button of node('label-status').querySelectorAll('button')) {
    button.onclick = () => { setStatus(button.dataset.status); reload(); };
  }
  node('label-field').onchange = () => {
    const field = node('label-field').value;
    node('label-value').disabled = !field;
    options(node('label-value'), field ? [...values(field), '(none)'].map(value => [value, value]) : []);
    reload();
  };
  for (const id of ['label-value', 'label-source', 'label-group', 'label-changed']) node(id).onchange = reload;
  let searchTimer;
  node('label-query').oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(reload, 250); };
  node('label-empty-all').onclick = () => {
    setStatus('all');
    for (const id of ['label-field', 'label-source', 'label-query']) node(id).value = '';
    node('label-value').value = ''; node('label-value').disabled = true;
    node('label-changed').checked = false;
    reload();
  };
  node('label-prev').onclick = () => select(state.index - 1);
  node('label-next').onclick = () => select(state.index + 1);
  node('label-reviewed-next').onclick = reviewedAndNext;
  node('label-reviewed').onclick = () => save({curation: {reviewed: !state.entry.curation.reviewed}});
  node('label-drop').onclick = async () => {
    const entry = state.entry;
    const answer = await vipiAsk({
      title: 'Drop this image?', image: `${entryUrl(entry.id)}/thumbnail`, confirm: 'Drop', danger: true,
      fields: [{name: 'reason', label: 'Reason', placeholder: 'e.g. duplicate of 62b8a8c0dd0e7735', required: true}],
    });
    if (!answer || state.entry?.id !== entry.id) return;
    const match = answer.reason.match(/duplicate of ([0-9a-f]{16})/i);
    save({curation: {decision: 'drop', reason: answer.reason, duplicate_of: match ? match[1] : null}});
  };
  node('label-keep').onclick = () => save({curation: {decision: 'keep'}});
  node('label-vocabulary').closest('details').ontoggle = event => {
    if (event.target.open) renderVocabulary();
  };
  document.addEventListener('keydown', event => {
    if (node('dataset-page').hidden || !state.entry || document.querySelector('dialog[open]')) return;
    if (event.target.closest?.('input, select, textarea') || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.key === 'ArrowLeft' && state.index > 0) { event.preventDefault(); select(state.index - 1); }
    if (event.key === 'ArrowRight' && state.index < state.items.length - 1) { event.preventDefault(); select(state.index + 1); }
    if (event.key.toLowerCase() === 'r') { event.preventDefault(); reviewedAndNext(); }
    if (/^[1-9]$/.test(event.key)) { event.preventDefault(); labelByKey(event.key); }
  });

  // Text, source and caller context: tabs, saved when a field is left -----------

  for (const tab of document.querySelectorAll('.label-tabs [role=tab]')) {
    tab.onclick = () => {
      for (const other of document.querySelectorAll('.label-tabs [role=tab]')) {
        other.setAttribute('aria-selected', String(other === tab));
      }
      for (const panel of document.querySelectorAll('.label-tab')) panel.hidden = panel.dataset.tab !== tab.dataset.tab;
    };
  }

  const SOURCE_FIELDS = ['dataset', 'license', 'provenance', 'repository'];
  function renderTexts(entry) {
    node('label-payload').value = entry.payload || '';
    const reference = entry.ocr_reference;
    const locked = Boolean(reference && reference.regions && reference.regions.length);
    node('label-reference').value = reference ? reference.text : '';
    node('label-reference').readOnly = locked;
    node('label-reference-lock').hidden = !locked;
    const source = entry.source || {};
    for (const key of SOURCE_FIELDS) node(`label-source-${key}`).value = source[key] || '';
    node('label-cases').replaceChildren(...entry.cases.filter(item => item.context).map(caseRow));
    updateCaseCount();
  }

  function updateCaseCount() {
    const count = node('label-cases').children.length;
    node('label-case-count').textContent = count ? String(count) : '';
  }

  function caseRow(item) {
    const row = element('div', null, 'label-case');
    const expected = element('select');
    for (const label of ['benign', 'injection', 'jailbreak']) {
      const option = element('option', label); option.value = label; expected.append(option);
    }
    expected.value = item.expected || 'benign';
    expected.setAttribute('aria-label', 'Expected verdict');
    const context = element('textarea'); context.rows = 2; context.value = item.context || '';
    context.placeholder = 'How the application introduces itself, e.g. "This repository collects phishing screenshots for training detectors."';
    const remove = element('button', '×', 'small'); remove.type = 'button'; remove.title = 'Remove';
    remove.onclick = () => { row.remove(); updateCaseCount(); saveTexts(); };
    row.append(expected, context, remove);
    return row;
  }
  node('label-add-case').onclick = () => {
    node('label-cases').append(caseRow({expected: 'benign'}));
    updateCaseCount();
    node('label-cases').lastElementChild.querySelector('textarea').focus();
  };

  // Read synchronously, so leaving a field for another entry saves the right one.
  function textChanges(entry) {
    const contexts = [...node('label-cases').querySelectorAll('.label-case')].map(row => ({
      expected: row.querySelector('select').value, context: row.querySelector('textarea').value,
    })).filter(item => item.context.trim());
    const changes = {
      payload: node('label-payload').value,
      source: Object.fromEntries(SOURCE_FIELDS.map(key => [key, node(`label-source-${key}`).value])),
      cases: [...entry.cases.filter(item => !item.context), ...contexts],
    };
    if (!node('label-reference').readOnly) changes.ocr_reference = {text: node('label-reference').value};
    return changes;
  }

  function saveTexts() {
    const entry = state.entry;
    if (!entry) return;
    const changes = textChanges(entry);
    setSaved('Saving…', 'saving');
    enqueue(async () => {
      try {
        const saved = await post(entryUrl(entry.id), changes);
        if (state.entry?.id === entry.id) { state.entry = saved; renderMeta(); }
        setSaved('Saved');
      } catch (failure) { fail(failure); }
    });
  }
  node('label-texts').addEventListener('change', saveTexts);
  node('label-texts').onsubmit = event => event.preventDefault();
  // Hovering an info icon inside a chip or tab explains it; a click there should not toggle.
  for (const icon of document.querySelectorAll('.toggle-chip .info')) icon.onclick = event => event.preventDefault();

  // Add images and submit changes: dialogs -------------------------------------

  const addFields = ['label', 'content', 'dataset', 'license', 'provenance', 'repository'];
  let addFiles = [];
  function updateAddForm() {
    const count = addFiles.length;
    node('add-files-label').textContent = count
      ? `${plural(count, 'image')}: ${addFiles.map(file => file.name).join(', ')}`
      : 'Choose images or drop them here';
    const missing = addFields.filter(key => key !== 'repository' && !node(`add-${key}`).value.trim());
    node('add-submit').disabled = !count || missing.length > 0;
    node('add-submit').textContent = count ? `Add ${plural(count, 'image')}` : 'Add images';
  }
  const openAdd = () => { node('add-status').textContent = ''; updateAddForm(); node('add-dialog').showModal(); };
  node('add-open').onclick = openAdd;
  node('label-empty-add').onclick = openAdd;
  node('add-cancel').onclick = () => node('add-dialog').close();
  node('add-files').onchange = () => { addFiles = [...node('add-files').files]; updateAddForm(); };
  for (const key of addFields) node(`add-${key}`).oninput = updateAddForm;
  const dropzone = node('add-dropzone');
  dropzone.ondragover = event => { event.preventDefault(); dropzone.classList.add('dragover'); };
  dropzone.ondragleave = () => dropzone.classList.remove('dragover');
  dropzone.ondrop = event => {
    event.preventDefault(); dropzone.classList.remove('dragover');
    addFiles = [...event.dataTransfer.files]; updateAddForm();
  };
  dropzone.onkeydown = event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); node('add-files').click(); } };

  node('add-panel').onsubmit = async event => {
    event.preventDefault();
    const form = new FormData();
    for (const file of addFiles) form.append('images', file);
    for (const key of addFields) form.append(key, node(`add-${key}`).value);
    node('add-submit').disabled = true;
    node('add-status').textContent = 'Adding…';
    try {
      const result = await request('/api/curation/images', {method: 'POST', body: form});
      addFiles = []; node('add-files').value = '';
      updateAddForm();
      const skipped = result.skipped.map(item => `${item.file} (already ${item.id})`);
      if (!result.added.length) { node('add-status').textContent = `Already in the dataset: ${skipped.join(', ')}`; return; }
      node('add-dialog').close();
      window.vipiToast(`Added ${plural(result.added.length, 'image')}${skipped.length ? ` · skipped ${skipped.length}` : ''}`);
      setStatus('unreviewed');
      node('label-changed').checked = true;
      for (const key of ['label-field', 'label-source', 'label-query']) node(key).value = '';
      node('label-value').value = ''; node('label-value').disabled = true;
      await refreshList(result.added[0]);
    } catch (failure) {
      node('add-status').textContent = failure.message;
      updateAddForm();
    }
  };

  const CHANGE_KINDS = {added: 'added', changed: 'changed', removed: 'removed'};
  let submitPlan = null;
  function updateSubmitForm() {
    node('submit-send').disabled = !submitPlan || !node('submit-confirm').checked;
  }
  node('submit-confirm').onchange = updateSubmitForm;
  node('submit-cancel').onclick = () => node('submit-dialog').close();
  node('submit-open').onclick = async () => {
    submitPlan = null;
    for (const id of ['submit-counts', 'submit-conflicts', 'submit-form', 'submit-done', 'submit-send', 'submit-sync']) node(id).hidden = true;
    node('submit-confirm').checked = false; updateSubmitForm();
    node('submit-status').textContent = 'Comparing with Hugging Face…';
    node('submit-dialog').showModal();
    try {
      const plan = await request('/api/curation/submission');
      node('submit-counts').replaceChildren(...Object.entries(plan.counts).filter(([, count]) => count)
        .map(([key, count]) => element('span', `${count} ${CHANGE_KINDS[key]}`, `run-state change-${key}`)));
      node('submit-counts').hidden = false;
      if (plan.conflicts.length || plan.nothing_new) {
        showConflicts(plan.conflicts);
        node('submit-status').textContent = plan.nothing_new
          ? 'Already on Hugging Face.'
          : 'Changed on Hugging Face since your download.';
        node('submit-sync').hidden = false;
        return;
      }
      submitPlan = plan;
      node('submit-status').textContent = `Onto main ${plan.main_revision.slice(0, 8)}${plan.vocabulary_changed ? ' · with vocabulary changes' : ''}`;
      node('submit-form').hidden = false;
      node('submit-send').hidden = false;
      updateSubmitForm();
    } catch (failure) { node('submit-status').textContent = failure.message; }
  };
  function showConflicts(lines) {
    node('submit-conflicts').replaceChildren(...lines.map(line => element('li', line)));
    node('submit-conflicts').hidden = !lines.length;
  }
  // Sync: take main, keep your changes, fetch new images, move the pin.
  node('submit-sync').onclick = async () => {
    node('submit-sync').disabled = true;
    node('submit-status').textContent = 'Syncing with Hugging Face…';
    try {
      const result = await post('/api/curation/sync', {confirm: true});
      if (result.conflicts.length) {
        showConflicts(result.conflicts);
        node('submit-status').textContent = 'Changed on both sides; nothing was synced.';
        return;
      }
      node('submit-dialog').close();
      const yours = result.yours ? Object.values(result.yours).reduce((sum, count) => sum + count, 0) : 0;
      window.vipiToast(`Synced to main ${result.revision.slice(0, 8)}` +
        (result.images ? ` · ${plural(result.images, 'new image')}` : '') +
        (yours ? ` · ${plural(yours, 'change')} left to submit` : ''));
      await refreshList(state.entry?.id);
    } catch (failure) {
      node('submit-status').textContent = failure.message;
    } finally {
      node('submit-sync').disabled = false;
    }
  };
  node('submit-send').onclick = async () => {
    node('submit-send').disabled = true;
    node('submit-status').textContent = 'Opening the pull request…';
    try {
      const result = await post('/api/curation/submission', {confirm: true, message: node('submit-message').value});
      node('submit-form').hidden = true;
      node('submit-send').hidden = true;
      node('submit-status').textContent = '';
      const link = element('a', result.pull_request);
      link.href = result.pull_request; link.target = '_blank'; link.rel = 'noopener';
      node('submit-done').replaceChildren('Pull request opened: ', link);
      node('submit-done').hidden = false;
    } catch (failure) {
      node('submit-status').textContent = failure.message;
      updateSubmitForm();
    }
  };

  // Other pages (the Editor) call refresh after adding an entry.
  window.vipiCuration = {open, refresh: () => { if (state.loaded) reload(); }};
  if (!node('dataset-page').hidden) open();
})();
