() => {
  const reject = /^(alle ablehnen|ablehnen|nur notwendige|nur essenzielle|nur erforderliche|nur technisch notwendige|notwendige cookies|reject all|reject|decline|deny)/i;
  const accept = /(alle akzeptieren|akzeptieren|zustimmen|einverstanden|accept all|allow all|alle zulassen)/i;
  const roots = [document];
  const candidates = [];
  while (roots.length > 0) {
    const root = roots.pop();
    for (const element of root.querySelectorAll('*')) {
      if (element.shadowRoot) roots.push(element.shadowRoot);
      if (element.matches('button, a, [role=button], input[type=button], input[type=submit]')) candidates.push(element);
    }
  }
  const label = (element) => (element.innerText || element.value || element.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };
  const banner = candidates.some((element) => visible(element) && accept.test(label(element)));
  const button = candidates.find((element) => visible(element) && reject.test(label(element)));
  if (button === undefined) return { banner, rejected: false };
  button.click();
  return { banner: true, rejected: true };
}
