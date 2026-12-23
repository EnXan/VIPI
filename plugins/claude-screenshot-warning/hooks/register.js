const IMAGE_TOOL = /^(?:Read$|mcp__(?:computer[-_]use|Claude_Browser)__)/;
const BLOCK_MARKER = 'vipi/screenshotBlocked';

export function register(on) {
  let blocked = null;

  on('turn.start', ($, event, next) => {
    if (!event.agentId && blocked) {
      blocked = null;
      $.ui.invalidate('ui.render');
    }
    return next(event);
  });

  on('classic.PostToolUse', { tool_name: IMAGE_TOOL }, async ($, event, next) => {
    const outcome = await next(event);
    const output = outcome.updatedToolOutput;
    // MCP tools return content blocks; Read returns a single object.
    const hasBlock = [output].flat().some(
      block => block?.type === 'text' && block._meta?.[BLOCK_MARKER] === true,
    );
    if (hasBlock) {
      blocked = event.tool_name === 'Read' ? 'Image' : 'Screenshot';
      $.ui.invalidate('ui.render');
    }
    return outcome;
  });

  on('ui.render', { component: 'AbovePrompt' }, ($, event, next) => {
    if (!blocked) return next(event);
    const { Text } = $.ui.resolve(event);
    return Text({ bold: true, color: 'warning', children: [`⚠ VIPI — ${blocked} blocked`] });
  });
}
