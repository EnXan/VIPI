'use strict';
// Editor: select background text lines to copy their OCR text or remove them.
(() => {
  const {element} = window.vipiEditorUi;
  const PAD = 3;       // px around a line, so anti-aliased glyph edges are removed too
  const HIT_SLOP = 4;  // screen px a pointer may be outside a line and still pick it
  const ACTION_GAP = 8;  // screen px between the action buttons and the selection point

  /** @param {object} ctx editor state and helpers from editor.js */
  window.vipiEditorText = ({state, canvas, node, draw, canvasPoint, scale, status, heal, onStart}) => {
    let found = {key: null, status: 'idle', lines: []};  // status: idle | loading | ready | unavailable | failed
    let active = false, hovered = null, drag = null;
    let selected = new Set(), anchor = null, copying = false;
    let hinted = false;
    const pill = node('editor-select-text');
    const actions = node('editor-text-actions');
    const frame = actions.parentElement;
    const viewport = node('editor-viewport');
    const copy = node('editor-copy-text');
    const remove = node('editor-delete-text');

    const keyOf = () => state.background ? JSON.stringify([state.background.id, state.doc.width, state.doc.height, state.doc.background]) : null;
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    /** Lines not yet in the Removed areas layer. */
    const remaining = () => found.lines.filter(line => !heal.marks().some(mark => mark.polygon && same(mark.polygon, line)));

    // Geometry: inside the polygon, or within `slop` document px of its edges.
    function inside([x, y], polygon) {
      let hit = false;
      for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
        const [xi, yi] = polygon[i], [xj, yj] = polygon[j];
        if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) hit = !hit;
      }
      return hit;
    }
    function distance([x, y], polygon) {
      let best = Infinity;
      for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
        const [ax, ay] = polygon[j], [bx, by] = polygon[i];
        const length = (bx - ax) ** 2 + (by - ay) ** 2;
        const t = length ? Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length)) : 0;
        best = Math.min(best, Math.hypot(x - (ax + t * (bx - ax)), y - (ay + t * (by - ay))));
      }
      return best;
    }
    const near = (point, polygon, slop) => inside(point, polygon) || distance(point, polygon) <= slop;
    const lineAt = ({x, y}) => remaining().find(line => near([x, y], line, HIT_SLOP / scale())) ?? null;

    // Detection, once per background image
    async function detect(key) {
      found = {key, status: 'loading', lines: []};
      renderPill();
      try {
        const image = await heal.originalBlob();
        const form = new FormData();
        form.append('image', image, 'background.png');
        const response = await fetch('/api/fixtures/text-lines', {method: 'POST', body: form});
        const data = await response.json().catch(() => ({}));
        if (found.key !== key) return;  // the background changed meanwhile
        if (!response.ok) throw new Error(data.error || `Finding text failed (${response.status}).`);
        found = {key, status: data.available ? 'ready' : 'unavailable', lines: data.lines, image};
        if (!data.available && !hinted) { hinted = true; status(data.hint); }
      } catch (error) {
        if (found.key === key) found = {key, status: 'failed', lines: []};
        status(error.message, true);
      }
      renderPill();
    }
    /** Called on every editor refresh: start detection for a new background, update the pill. */
    function sync() {
      const key = keyOf();
      if (key !== found.key) {
        if (active) setActive(false);
        if (key) detect(key); else found = {key: null, status: 'idle', lines: []};
      }
      if (active) {
        const lines = remaining();
        if (state.view.mode !== 'original' || !lines.length) setActive(false);
        else selected = new Set(lines.filter(line => selected.has(line)));
      }
      renderPill();
    }
    function renderPill() {
      const count = remaining().length;
      pill.hidden = !(state.view.mode === 'original' && found.status === 'ready' && (count || active));
      pill.setAttribute('aria-pressed', String(active));
      pill.replaceChildren(
        element('span', {class: 'editor-pill-icon', 'aria-hidden': 'true'}, active ? '✓' : '⌗'),
        active ? 'Done' : `Select text · ${count} ${count === 1 ? 'line' : 'lines'}`);
      node('editor-brush-snap').disabled = found.status !== 'ready';
      renderActions();
    }

    function renderActions() {
      if (!active || !selected.size || !anchor) {
        actions.hidden = true;
        return;
      }

      const image = canvas.getBoundingClientRect();
      const x = image.left + anchor.x * image.width / canvas.width;
      const y = image.top + anchor.y * image.height / canvas.height;
      const bounds = viewport.getBoundingClientRect();
      const left = Math.max(bounds.left, 0), right = Math.min(bounds.right, window.innerWidth);
      const top = Math.max(bounds.top, 0), bottom = Math.min(bounds.bottom, window.innerHeight);
      actions.hidden = x < left || x > right || y < top || y > bottom;
      if (actions.hidden) return;

      actions.setAttribute('aria-busy', String(copying));
      copy.disabled = remove.disabled = copying;
      const {width, height} = actions.getBoundingClientRect();
      const origin = frame.getBoundingClientRect();
      const above = y - height - ACTION_GAP;
      const placement = above >= top + ACTION_GAP ? above : y + ACTION_GAP;
      const menuX = Math.max(left + ACTION_GAP, Math.min(x, right - width - ACTION_GAP));
      const menuY = Math.max(top + ACTION_GAP, Math.min(placement, bottom - height - ACTION_GAP));
      actions.style.left = `${menuX - origin.left}px`;
      actions.style.top = `${menuY - origin.top}px`;
    }

    function setActive(next) {
      if (next && !remaining().length) return;
      active = next;
      if (active) onStart?.();
      hovered = null;
      drag = null;
      anchor = null;
      selected.clear();
      canvas.classList.toggle('editor-selecting', active);
      renderPill();
      draw();
    }

    async function readSelection() {
      const form = new FormData();
      form.append('image', found.image, 'background.png');
      form.append('lines', JSON.stringify([...selected].map(line => found.lines.indexOf(line))));
      const response = await fetch('/api/fixtures/read-text-lines', {method: 'POST', body: form});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `Reading text failed (${response.status}).`);
      if (!data.text?.trim()) throw new Error('No text was recognized in the selection.');
      return new Blob([data.text], {type: 'text/plain'});
    }

    copy.onclick = async () => {
      if (!navigator.clipboard?.write || !window.ClipboardItem) {
        status('Clipboard access is unavailable in this browser.', true);
        return;
      }
      copying = true;
      renderActions();
      let readingError;
      const content = readSelection().catch(error => { readingError = error; throw error; });
      try {
        // Start the clipboard write during the click while recognition runs.
        await Promise.all([content, navigator.clipboard.write([new ClipboardItem({'text/plain': content})])]);
        status('Text copied.');
      } catch {
        status(readingError?.message || 'Could not copy text to the clipboard.', true);
      } finally {
        copying = false;
        renderActions();
      }
    };
    remove.onclick = () => {
      const marks = [...selected].map(polygon => ({polygon, pad: PAD}));
      selected.clear();
      heal.addMarks(marks);
    };

    /** Outlines of the available lines with the selection filled. */
    function overlay(target) {
      if (!active) return;
      const width = 1.5 / scale();
      target.save();
      for (const line of remaining()) {
        const chosen = line === hovered || (drag?.lines ?? selected).has(line);
        target.beginPath();
        line.forEach(([x, y], index) => (index ? target.lineTo(x, y) : target.moveTo(x, y)));
        target.closePath();
        if (chosen) { target.fillStyle = 'rgba(128, 128, 128, 0.35)'; target.fill(); }
        target.lineWidth = width;
        target.setLineDash([4 / scale(), 3 / scale()]);
        for (const [colour, offset] of [['#0B0C10', 0], ['#F2F3F5', 4 / scale()]]) {
          target.strokeStyle = colour;
          target.lineDashOffset = offset;
          target.stroke();
        }
      }
      target.restore();
    }
    /** Found lines a brush stroke touches, as marks (for "Snap to text"). */
    function touching(stroke) {
      if (found.status !== 'ready') return [];
      return remaining()
        .filter(line => stroke.points.some(point => near(point, line, stroke.size / 2)))
        .map(polygon => ({polygon, pad: PAD}));
    }

    // Pointer: these run before the editor's own listeners and take over while active.
    canvas.addEventListener('pointerdown', event => {
      if (!active || event.button !== 0 || drag) return;
      event.stopImmediatePropagation();
      event.preventDefault();
      const point = canvasPoint(event);
      const line = lineAt(point);
      drag = {pointerId: event.pointerId, lines: new Set(line ? [line] : []), anchor: line ? point : null};
      selected.clear();
      canvas.setPointerCapture(event.pointerId);
      renderActions();
      draw();
    }, {capture: true});
    canvas.addEventListener('pointermove', event => {
      if (!active) return;
      event.stopImmediatePropagation();
      const point = canvasPoint(event);
      const line = lineAt(point);
      if (drag?.pointerId === event.pointerId && line) {
        drag.lines.add(line);
        drag.anchor = point;
      }
      if (line !== hovered || drag) { hovered = line; draw(); }
    }, {capture: true});
    canvas.addEventListener('pointerup', event => {
      if (!active) return;
      event.stopImmediatePropagation();
      if (drag?.pointerId !== event.pointerId) return;
      selected = drag.lines;
      anchor = drag.anchor;
      drag = null;
      renderActions();
      draw();
    }, {capture: true});
    canvas.addEventListener('lostpointercapture', event => {
      if (drag?.pointerId !== event.pointerId) return;
      drag = null;
      hovered = null;
      draw();
    });
    canvas.addEventListener('dblclick', event => { if (active) event.stopImmediatePropagation(); }, {capture: true});
    canvas.addEventListener('pointerleave', () => { if (active && hovered) { hovered = null; draw(); } });
    viewport.addEventListener('scroll', renderActions, {passive: true});
    window.addEventListener('scroll', renderActions, {passive: true});
    const layout = new ResizeObserver(renderActions);
    layout.observe(canvas);
    layout.observe(frame);
    document.addEventListener('keydown', event => {
      if (!active || node('editor-page').hidden || event.key !== 'Escape') return;
      if (event.target.closest?.('input, textarea, select, [contenteditable]')) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      setActive(false);
    }, {capture: true});
    pill.onclick = () => setActive(!active);

    return {sync, overlay, touching, setActive, isActive: () => active};
  };
})();
