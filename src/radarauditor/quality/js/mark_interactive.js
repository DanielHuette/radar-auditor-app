(selector) => {
  const label = __DESCRIBE__;
  const signature = (style) => [style.outlineStyle, style.outlineWidth, style.outlineColor, style.boxShadow,
    style.borderTopColor, style.borderBottomColor, style.borderBottomWidth, style.backgroundColor, style.color,
    style.textDecorationLine].join('|');
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none'
      && element.closest('[aria-hidden="true"], [inert]') === null;
  };
  const marked = [];
  let index = 0;
  for (const element of document.querySelectorAll(selector)) {
    if (!visible(element) || element.disabled) continue;
    const native = element.matches('a[href], button, input, select, textarea, summary, iframe');
    element.dataset.qIndex = String(index);
    window.__qBaseline = window.__qBaseline || {};
    window.__qBaseline[index] = signature(getComputedStyle(element));
    marked.push({ index, description: label(element), focusable: element.tabIndex >= 0, native });
    index += 1;
  }
  return marked;
}
