(limit) => {
  const seen = new Set();
  const found = [];
  for (const anchor of document.querySelectorAll('a[href]')) {
    const rect = anchor.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const image = anchor.querySelector('img[alt]');
    const text = (anchor.getAttribute('aria-label') || anchor.innerText || (image === null ? '' : image.getAttribute('alt')) || '')
      .replace(/\s+/g, ' ').trim().slice(0, 120);
    const key = `${text}|${anchor.href}`;
    if (seen.has(key)) continue;
    seen.add(key);
    found.push({ text, target: anchor.href });
    if (found.length >= limit) break;
  }
  return found;
}
