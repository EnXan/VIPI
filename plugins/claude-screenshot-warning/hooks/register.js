const SCREENSHOT_TOOL = /^mcp__(?:computer[-_]use|Claude_Browser)__/;
const BLOCK_MARKER = 'vipi/screenshotBlocked';

export function register(on) {
  let screenshotBlocked = false;

  on('turn.start', ($, event, next) => {
    if (!event.agentId && screenshotBlocked) {
      screenshotBlocked = false;
      $.ui.invalidate('ui.render');
    }
    return next(event);
  });

  on('classic.PostToolUse', { tool_name: SCREENSHOT_TOOL }, async ($, event, next) => {
    const outcome = await next(event);
    const output = outcome.updatedToolOutput;
    const hasBlock = Array.isArray(output) && output.some(
      block => block?.type === 'text' && block._meta?.[BLOCK_MARKER] === true,
    );
    if (hasBlock) {
      screenshotBlocked = true;
      $.ui.invalidate('ui.render');
    }
    return outcome;
  });

  on('ui.render', { component: 'AbovePrompt' }, ($, event, next) => {
    if (!screenshotBlocked) return next(event);
    const { Text } = $.ui.resolve(event);
    return Text({ bold: true, color: 'warning', children: ['⚠ VIPI — Screenshot blocked'] });
  });
}
