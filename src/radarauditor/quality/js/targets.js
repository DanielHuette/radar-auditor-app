([selector, minimum]) => {
  const label = __DESCRIBE__;
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none'
      && element.closest('[aria-hidden="true"], [inert]') === null;
  };
  const inlineInText = (element) => {
    if (getComputedStyle(element).display !== 'inline') return false;
    const parent = element.parentElement;
    if (parent === null) return false;
    return Array.from(parent.childNodes).some((node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim().length > 0);
  };
  const targets = Array.from(document.querySelectorAll(selector))
    .filter((element) => element.tagName !== 'IFRAME' && visible(element) && !inlineInText(element))
    .filter((element) => element.parentElement === null || !element.parentElement.closest(selector) || element.tagName === 'INPUT');
  const boxes = targets.map((element) => element.getBoundingClientRect());
  const centre = (box) => [box.left + box.width / 2, box.top + box.height / 2];
  const gap = (point, box) => {
    const dx = Math.max(box.left - point[0], 0, point[0] - box.right);
    const dy = Math.max(box.top - point[1], 0, point[1] - box.bottom);
    return Math.hypot(dx, dy);
  };
  const small = [];
  boxes.forEach((box, index) => {
    if (box.width >= minimum && box.height >= minimum) return;
    const point = centre(box);
    const crowded = boxes.some((other, otherIndex) => {
      if (otherIndex === index) return false;
      const undersized = other.width < minimum || other.height < minimum;
      if (undersized && Math.hypot(...centre(other).map((value, axis) => value - point[axis])) < minimum) return true;
      return gap(point, other) < minimum / 2;
    });
    if (crowded) small.push({ description: label(targets[index]), width: box.width, height: box.height });
  });
  return { total: targets.length, small: small.slice(0, 30), count: small.length };
}
