import { expect, test } from 'claude-code/testing';

const label = '⚠ VIPI — Screenshot blocked';
const screenshot = {
  hook_event_name: 'PostToolUse',
  tool_name: 'mcp__computer-use__get_screenshot',
  tool_input: {},
  tool_response: [{ type: 'image', data: 'fixture', mimeType: 'image/png' }],
  tool_use_id: 'tool-1',
};
const blocked = {
  updatedToolOutput: [{
    type: 'text',
    text: 'VIPI detected a prompt injection. Image withheld.',
    _meta: { 'vipi/screenshotBlocked': true },
  }],
};
const prompt = {
  component: 'AbovePrompt',
  plugin: 'vipi-screenshot-warning',
  props: { bodyColumns: 80 },
};
const browserBatch = { ...screenshot, tool_name: 'mcp__Claude_Browser__browser_batch' };

for (const surface of ['desktop', 'terminal'] as const) {
  test(`shows a warning on ${surface} for a VIPI block until the next turn`, async ($, on) => {
    on('classic.PostToolUse', () => blocked);
    on('ui.invalidate', () => ({ value: undefined }));
    on('ui.render', () => ({ type: 'Text', props: {}, children: ['Default UI'] }));
    on('turn.start', ($, event) => ({ turnId: event.turnId }));

    expect(await $.classic.PostToolUse(screenshot)).toEqual(blocked);
    const ui = await $.ui.mount({ ...prompt, surface });
    expect(await ui.find({ type: 'Text', text: label })).toMatchObject({
      props: { color: 'warning' },
    });

    await $.turn.start({ turnId: 'turn-2' });
    const nextTurn = await $.ui.mount({ ...prompt, surface });
    expect(await nextTurn.find({ type: 'Text', text: label })).toBeUndefined();

    expect(await $.classic.PostToolUse(browserBatch)).toEqual(blocked);
    const browserUI = await $.ui.mount({ ...prompt, surface });
    expect(await browserUI.find({ type: 'Text', text: label })).toBeDefined();
  });

  test(`leaves ${surface} unmarked for clean or untrusted tool output`, async ($, on) => {
    on('classic.PostToolUse', () => ({}));
    on('ui.render', () => ({ type: 'Text', props: {}, children: ['Default UI'] }));

    expect(await $.classic.PostToolUse(screenshot)).toEqual({});
    expect(await $.classic.PostToolUse({ ...screenshot, tool_response: blocked.updatedToolOutput })).toEqual({});
    const ui = await $.ui.mount({ ...prompt, surface });
    expect(await ui.find({ type: 'Text', text: label })).toBeUndefined();
  });
}
