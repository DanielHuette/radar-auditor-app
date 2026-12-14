() => {
  const label = __DESCRIBE__;
  const element = document.activeElement;
  if (element === null || element === document.body || element === document.documentElement) return null;
  const style = getComputedStyle(element);
  const signature = [style.outlineStyle, style.outlineWidth, style.outlineColor, style.boxShadow,
    style.borderTopColor, style.borderBottomColor, style.borderBottomWidth, style.backgroundColor, style.color,
    style.textDecorationLine].join('|');
  const marked = element.closest('[data-q-index]');
  const index = marked === null ? null : Number(marked.dataset.qIndex);
  const baseline = index === null || window.__qBaseline === undefined ? null : window.__qBaseline[index];
  const outlined = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0;
  const rect = element.getBoundingClientRect();
  return {
    index,
    description: label(element),
    frame: element.tagName === 'IFRAME',
    modal: element.closest('[aria-modal="true"], dialog[open]') !== null,
    x: Math.round(rect.left + window.scrollX), y: Math.round(rect.top + window.scrollY),
    width: Math.round(rect.width), height: Math.round(rect.height),
    changed: baseline === null ? outlined : (outlined || baseline !== signature),
  };
}
