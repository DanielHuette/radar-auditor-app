() => {
  const text = (value) => (value || '').replace(/\s+/g, ' ').trim().slice(0, 120);
  const labelOf = (field) => {
    if (field.getAttribute('aria-labelledby')) {
      return text(field.getAttribute('aria-labelledby').split(/\s+/).map((id) => (document.getElementById(id) || {}).innerText || '').join(' '));
    }
    if (field.getAttribute('aria-label')) return text(field.getAttribute('aria-label'));
    if (field.id) {
      const label = document.querySelector(`label[for="${CSS.escape(field.id)}"]`);
      if (label !== null) return text(label.innerText);
    }
    const wrapping = field.closest('label');
    if (wrapping !== null) return text(wrapping.innerText);
    return text(field.getAttribute('title'));
  };
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0 && getComputedStyle(element).visibility !== 'hidden';
  };
  const groups = new Map();
  for (const field of document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea')) {
    if (!visible(field)) continue;
    const form = field.closest('form') || document.body;
    if (!groups.has(form)) groups.set(form, []);
    groups.get(form).push({
      kind: field.tagName === 'INPUT' ? (field.type || 'text') : field.tagName.toLowerCase(),
      label: labelOf(field),
      name: text(field.name),
      placeholder: text(field.placeholder),
      required: field.required || field.getAttribute('aria-required') === 'true',
    });
  }
  return Array.from(groups.entries()).slice(0, 5).map(([form, fields]) => {
    const button = form.querySelector('button[type=submit], input[type=submit], button:not([type])');
    return { fields: fields.slice(0, 20), submit: button === null ? '' : text(button.innerText || button.value) };
  });
}
