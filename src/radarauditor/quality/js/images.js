(limit) => {
  const found = [];
  for (const image of document.querySelectorAll('img[alt]')) {
    const alt = image.getAttribute('alt').trim();
    const rect = image.getBoundingClientRect();
    if (alt === '' || rect.width < 48 || rect.height < 48) continue;
    if (getComputedStyle(image).visibility === 'hidden') continue;
    image.dataset.qImage = String(found.length);
    found.push({ index: found.length, alt: alt.slice(0, 300) });
    if (found.length >= limit) break;
  }
  return found;
}
