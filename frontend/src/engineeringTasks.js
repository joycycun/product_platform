export const trackNames = { software: '软件', hardware: '硬件', structure: '结构' };
export const fields = {
  title: '任务名称',
  track: '任务分类',
  priority: '优先级',
  detail: '工作内容',
  deliverables: '预期交付物',
  acceptance: '验收要点',
  dependencies: '依赖关系',
  specifications: '规格与参数',
  sections: 'PRD 章节',
};
export const taskApi = (request, pid) => ({
  list: () => request('/projects/' + pid + '/engineering-drafts'),
  generate: (mode) => request('/projects/' + pid + '/engineering-drafts/generate', { mode }),
  change: (body) => request('/projects/' + pid + '/engineering-drafts/change', body),
});
export function sectionList(prd) {
  return (prd?.data.content || '')
    .trim()
    .split(/(?=^#{1,6}[ \t]+)/m)
    .filter((block) => block.trim())
    .map((text) => ({
      title:
        text
          .split('\n')[0]
          .replace(/^[# ]+|[# ]+$/g, '')
          .slice(0, 100) || 'PRD',
      text,
    }));
}
