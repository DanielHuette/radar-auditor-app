(element) => {
  const style = getComputedStyle(element);
  const rect = element.getBoundingClientRect();
  return {
    color: style.color,
    size: parseFloat(style.fontSize),
    weight: Number(style.fontWeight) || 400,
    text: (element.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 80),
    x: rect.left + window.scrollX, y: rect.top + window.scrollY, width: rect.width, height: rect.height,
  };
}
