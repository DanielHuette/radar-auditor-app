([home, top, menuPattern, aboutPattern, consentPattern, lawPattern, currentLawPattern]) => {
  const label = __DESCRIBE__;
  const width = window.innerWidth;
  const height = window.innerHeight;
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none'
      && Number(style.opacity) > 0;
  };
  const isHome = (anchor) => {
    try {
      const target = new URL(anchor.href, location.href);
      const start = new URL(home);
      return target.origin === location.origin && !target.hash
        && (target.pathname === '/' || target.pathname.replace(/\/$/, '') === start.pathname.replace(/\/$/, ''));
    } catch (error) {
      return false;
    }
  };
  const anchors = Array.from(document.querySelectorAll('a[href]')).filter(visible);
  const homeLinks = anchors.filter(isHome);
  const topLeftHome = homeLinks.some((anchor) => {
    const rect = anchor.getBoundingClientRect();
    return rect.top + window.scrollY < top && rect.left < width / 3;
  });
  const topLinks = anchors.filter((anchor) => {
    const rect = anchor.getBoundingClientRect();
    return rect.top + window.scrollY < top && anchor.origin === location.origin;
  }).length;
  const menu = new RegExp(menuPattern, 'i');
  const menuButton = Array.from(document.querySelectorAll('button, [role=button], a, summary')).filter(visible).some((element) => {
    const rect = element.getBoundingClientRect();
    const text = `${element.innerText || ''} ${element.getAttribute('aria-label') || ''} ${element.getAttribute('title') || ''}`;
    return rect.top + window.scrollY < top && (element.hasAttribute('aria-expanded') || menu.test(text));
  });
  const consent = new RegExp(consentPattern, 'i');
  let cover = 0;
  let coverWhat = '';
  for (const element of document.body.querySelectorAll('*')) {
    const style = getComputedStyle(element);
    if (style.position !== 'fixed' && style.position !== 'sticky') continue;
    if (!visible(element)) continue;
    const rect = element.getBoundingClientRect();
    const shownWidth = Math.max(0, Math.min(rect.right, width) - Math.max(rect.left, 0));
    const shownHeight = Math.max(0, Math.min(rect.bottom, height) - Math.max(rect.top, 0));
    const share = (shownWidth * shownHeight) / (width * height);
    if (share <= cover || shownWidth === 0 || shownHeight === 0) continue;
    const hit = document.elementFromPoint(Math.max(rect.left, 0) + shownWidth / 2, Math.max(rect.top, 0) + shownHeight / 2);
    if (hit === null || !element.contains(hit)) continue;
    if (consent.test(element.innerText || '')) continue;
    {
      cover = share;
      coverWhat = label(element);
    }
  }
  const about = new RegExp(aboutPattern, 'i');
  const aboutLink = anchors.some((anchor) => anchor.origin === location.origin
    && (about.test(anchor.innerText || '') || about.test(new URL(anchor.href).pathname)));
  const insecure = location.protocol === 'https:'
    ? performance.getEntriesByType('resource').map((entry) => entry.name).filter((name) => name.startsWith('http:')).slice(0, 5)
    : [];
  const autoplay = Array.from(document.querySelectorAll('video[autoplay]')).map((video) => ({
    source: video.currentSrc || video.getAttribute('src') || '',
    muted: video.muted || video.hasAttribute('muted'),
    controls: video.hasAttribute('controls'),
  }));
  const bodyText = document.body.innerText || '';
  const laws = Array.from(new Set((bodyText.match(new RegExp(lawPattern, 'gi')) || [])
    .map((found) => found.replace(/\s+/g, ' ')))).slice(0, 5);
  return {
    laws,
    currentLaw: new RegExp(currentLawPattern).test(bodyText),
    homeTopLeft: topLeftHome, topLinks, menuButton,
    cover: Math.round(cover * 1000) / 1000, coverWhat, aboutLink, insecure, autoplay, https: location.protocol === 'https:',
  };
}
