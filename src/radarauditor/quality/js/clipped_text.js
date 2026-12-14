() => {
  const label = __DESCRIBE__;
  const found = [];
  for (const element of document.body.querySelectorAll('*')) {
    const own = Array.from(element.childNodes).some((node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim().length > 1);
    if (!own) continue;
    const style = getComputedStyle(element);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const hides = (value) => value === 'hidden' || value === 'clip';
    const cutX = hides(style.overflowX) && element.scrollWidth > element.clientWidth + 1;
    const cutY = hides(style.overflowY) && element.scrollHeight > element.clientHeight + 1;
    const ellipsis = style.textOverflow === 'ellipsis' && element.scrollWidth > element.clientWidth + 1;
    if (cutX || cutY || ellipsis) found.push(label(element));
  }
  return found;
}
