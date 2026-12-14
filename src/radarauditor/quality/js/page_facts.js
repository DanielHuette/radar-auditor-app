() => {
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
  };
  const jsonLd = [];
  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    try { jsonLd.push(JSON.parse(script.textContent)); } catch (error) { }
  }
  const root = document.querySelector('main') || document.body;
  const shape = (element, depth) => {
    const parts = [];
    for (const child of element.children) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'LINK'].includes(child.tagName)) continue;
      const tag = child.tagName.toLowerCase() + (child.getAttribute('role') ? `:${child.getAttribute('role')}` : '');
      const inner = depth > 1 ? `(${shape(child, depth - 1)})` : '';
      const part = tag + inner;
      if (parts[parts.length - 1] !== part) parts.push(part);
    }
    return parts.join(',');
  };
  const frame = Array.from(document.body.children).filter((child) => ['HEADER', 'NAV', 'FOOTER', 'MAIN', 'ASIDE'].includes(child.tagName))
    .map((child) => child.tagName.toLowerCase()).join(',');
  const links = Array.from(document.querySelectorAll('a[href]')).map((anchor) => ({
    text: (anchor.innerText || anchor.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 120),
    href: anchor.href,
  }));
  const frames = Array.from(document.querySelectorAll('iframe[src]')).map((element) => element.src);
  return {
    title: document.title || '',
    jsonLd,
    signature: `${frame}|${shape(root, 2)}`,
    links,
    frames,
    text: (document.body.innerText || '').slice(0, 5000),
    hasForm: Array.from(document.querySelectorAll('input:not([type=hidden]), textarea, select')).some(visible),
  };
}
