async (locale) => {
  if (locale) axe.configure({ locale });
  const result = await axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] },
    resultTypes: ['violations', 'incomplete'],
  });
  const shorten = (text, limit) => (text || '').replace(/\s+/g, ' ').trim().slice(0, limit);
  const violations = result.violations.map((rule) => ({
    rule: rule.id,
    impact: rule.impact,
    tags: rule.tags,
    help: rule.help,
    count: rule.nodes.length,
    nodes: rule.nodes.slice(0, 5).map((node) => ({
      target: node.target.join(' '),
      html: shorten(node.html, 200),
      summary: shorten(node.failureSummary, 300),
    })),
  }));
  const unsure = [];
  for (const rule of result.incomplete) {
    if (rule.id !== 'color-contrast') continue;
    for (const node of rule.nodes) {
      const key = node.any.map((check) => (check.data && check.data.messageKey) || '').find((value) => value) || '';
      if (['bgImage', 'bgGradient', 'imgNode', 'bgOverlap', 'pseudoContent'].includes(key) && node.target.length === 1) {
        unsure.push(node.target[0]);
      }
    }
  }
  return { violations, unsure };
}
