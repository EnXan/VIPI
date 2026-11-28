'use strict';
// Questions in the page's own design instead of window.confirm and window.prompt.
(() => {
  function make(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    if (text != null) item.textContent = text;
    return item;
  }

  /**
   * Ask in a modal dialog. Resolves to null when cancelled; otherwise to true
   * (no fields) or to {name: value} for the fields.
   * @param {{title: string, note?: string, image?: string, confirm?: string, danger?: boolean,
   *   fields?: {name: string, label: string, value?: string, placeholder?: string, required?: boolean,
   *     options?: [string, string][]}[]}} options  (with options, the field is a select)
   * @returns {Promise<true | Record<string, string> | null>}
   */
  window.vipiAsk = ({title, note, image, confirm = 'OK', danger = false, fields = []}) => new Promise(resolve => {
    const dialog = make('dialog', 'page-dialog ask-dialog');
    const form = make('form');
    const head = make('div', 'ask-head');
    if (image) {
      const picture = make('img', 'ask-image');
      picture.src = image; picture.alt = '';
      head.append(picture);
    }
    const heading = make('h2', 'card-title', title);
    heading.id = `ask-${Date.now()}`;
    dialog.setAttribute('aria-labelledby', heading.id);
    head.append(heading);
    form.append(head);
    if (note) form.append(make('p', 'ask-note', note));
    const inputs = fields.map(field => {
      const label = make('label', 'field', field.label);
      const input = make(field.options ? 'select' : 'input');
      if (field.options) {
        input.append(new Option('Choose…', ''), ...field.options.map(([value, text]) => new Option(text, value)));
      } else {
        input.type = 'text'; input.placeholder = field.placeholder || '';
      }
      input.name = field.name;
      input.value = field.value || '';
      input.required = Boolean(field.required);
      label.append(input);
      form.append(label);
      return input;
    });
    const actions = make('div', 'actions-row');
    const ok = make('button', danger ? 'primary danger' : 'primary', confirm);
    ok.type = 'submit';
    const cancel = make('button', 'secondary', 'Cancel');
    cancel.type = 'button';
    actions.append(ok, cancel);
    form.append(actions);
    dialog.append(form);

    const ready = () => { ok.disabled = inputs.some(input => input.required && !input.value.trim()); };
    for (const input of inputs) input.oninput = input.onchange = ready;
    ready();
    let answer = null;
    form.onsubmit = event => {
      event.preventDefault();
      if (ok.disabled) return;
      answer = inputs.length ? Object.fromEntries(inputs.map(input => [input.name, input.value.trim()])) : true;
      dialog.close();
    };
    cancel.onclick = () => dialog.close();
    dialog.addEventListener('close', () => { dialog.remove(); resolve(answer); });
    document.body.append(dialog);
    dialog.showModal();
    (inputs[0] || ok).focus();
    if (inputs[0] instanceof HTMLInputElement) inputs[0].select();
  });
})();
