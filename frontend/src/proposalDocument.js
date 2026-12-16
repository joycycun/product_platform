// Derive the reader-facing check from stored links, never the model's coverage claim.
export function proposalDocument(plan, records) {
  const features = Array.isArray(plan.data.features) ? plan.data.features : [];
  const needs = records.filter((r) => r.kind === 'need');
  const declared = Array.isArray(plan.data.need_ids)
    ? plan.data.need_ids
    : features.flatMap((f) => f.need_ids || []);
  const ids = new Set(declared);
  // Current-tone confirmed needs must also be checked when the model omitted them.
  for (const n of needs)
    if (
      n.data.status === 'confirmed' &&
      n.data.tone_id === plan.data.tone_id &&
      !needs.some((x) => x.data.supersedes === n.id)
    )
      ids.add(n.id);
  const selected = needs.filter((n) => ids.has(n.id));
  const confirmed = selected.filter((n) => n.data.status === 'confirmed');
  const usable = features.filter((f) => typeof f.name === 'string' && f.name.trim() && Array.isArray(f.need_ids));
  const missing = confirmed.filter((n) => !usable.some((f) => f.need_ids.includes(n.id)));
  const linked = usable.filter((f) => confirmed.some((n) => f.need_ids.includes(n.id))).length;
  const source = String(plan.data.document || '');
  const section = /^##\s+(?:\d+[.、．]?\s*)?(?:需求覆盖|需求关联检查)\s*\r?\n[\s\S]*?(?=^##\s|$(?![\s\S]))/m;
  const old = source.match(section)?.[0] || '';
  const exceptions = [];
  for (const need of selected) {
    const reasons = [];
    if (missing.includes(need)) reasons.push('尚未关联有效功能项，请补充对应功能或调整关联');
    if (need.data.status !== 'confirmed') reasons.push('需求尚未确认，请先确认需求取舍');
    if (needs.some((n) => n.data.supersedes === need.id))
      reasons.push('需求已有新版本，请核对功能关联是否需要更新');
    if (usable.some((f) => f.need_ids.includes(need.id) && f.requires_review === true))
      reasons.push('关联功能项标记为需人工确认，请核对实现范围');
    const manual = old
      .split('\n')
      .find(
        (line) =>
          (line.includes(need.id) || (need.data.title && line.includes(need.data.title))) &&
          /需人工|待人工|待确认|待核对|待审核/.test(line),
      );
    if (manual)
      reasons.push(
        '原方案中的关联结论仍需人工核对：' +
          manual
            .split('|')
            .map((x) => x.trim())
            .filter((x) => x && x !== need.data.title && !/^[a-f\d-]{32,36}$/i.test(x))
            .join('；'),
      );
    if (reasons.length) exceptions.push('- ' + (need.data.title || '未命名需求') + '：' + reasons.join('；'));
  }
  const unknown = [...ids].filter((id) => !needs.some((n) => n.id === id)).length;
  if (unknown) exceptions.push('- ' + unknown + ' 条关联需求无法读取：请核对需求是否已删除或资料是否完整');
  const check =
    '## 2. 需求关联检查\n\n已确认需求数：' +
    confirmed.length +
    ' · 已关联功能项数：' +
    linked +
    ' · 未关联需求数：' +
    missing.length +
    '\n\n' +
    (exceptions.length
      ? exceptions.join('\n')
      : confirmed.length
        ? '已确认需求均已关联功能项'
        : '暂无已确认需求，需先确认需求后再检查关联') +
    '\n\n';
  let content;
  if (section.test(source)) content = source.replace(section, () => check);
  else {
    const headings = [...source.matchAll(/^##\s+.+$/gm)];
    const position = headings[1]?.index ?? source.length;
    const tail = source
      .slice(position)
      .replace(/^##\s+(\d+)\.\s/gm, (heading, n) => (Number(n) >= 2 ? '## ' + (Number(n) + 1) + '. ' : heading));
    content = source.slice(0, position) + '\n' + check + tail;
  }
  // Remove internal linkage explanations, while leaving structured records intact.
  content = content
    .split('\n')
    .filter((line) => !/features[.\s中]*.*need_ids|features\.need_ids/.test(line))
    .join('\n');
  const names = new Map(records.map((r) => [r.id, r.data.title || r.data.name || '关联记录']));
  return content.replace(
    /\b[\da-f]{32}\b|\b[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}\b/gi,
    (id) => names.get(id) || '关联记录',
  );
}
