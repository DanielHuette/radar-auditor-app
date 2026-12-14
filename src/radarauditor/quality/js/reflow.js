(tolerance) => {
  const label = __DESCRIBE__;
  const width = window.innerWidth;
  const scrolls = (element) => {
    for (let node = element.parentElement; node !== null; node = node.parentElement) {
      const value = getComputedStyle(node).overflowX;
      if (value === 'auto' || value === 'scroll') return true;
    }
    return false;
  };
  const offenders = [];
  for (const element of document.body.querySelectorAll('*')) {
    const rect = element.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    if (rect.right <= width + tolerance || rect.left >= width) continue;
    const style = getComputedStyle(element);
    if (style.visibility === 'hidden' || style.position === 'fixed') continue;
    if (['TABLE', 'PRE', 'CODE', 'CANVAS', 'VIDEO', 'IFRAME'].includes(element.tagName) || element.closest('table, pre') !== null) continue;
    if (scrolls(element)) continue;
    const parent = element.parentElement;
    if (parent !== null && parent !== document.body && parent.getBoundingClientRect().right > width + tolerance) continue;
    offenders.push(label(element));
    if (offenders.length >= 10) break;
  }
  return { overflow: Math.max(document.documentElement.scrollWidth - width, 0), offenders };
}
