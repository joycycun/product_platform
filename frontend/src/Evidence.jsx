import { shallowRef, watch, onMounted, defineComponent } from 'vue';
export const evidenceNames = {
  need: '需求',
  proposal: '功能方案',
  prd: 'PRD',
  baseline: '设计基准',
  product_tone: '产品基调',
  upload: '设计文件',
  validation: '验证结论',
  review: '评审记录',
  work_item: '业务记录',
  feedback: '客户反馈',
  feedback_source: '反馈文件',
  test_run_result: '测试结果',
  pilot_file: '试点文件',
  release_checklist: '发布清单',
  release_material: '发布资料',
  company_reference: '知识库资料',
};
export const evidenceLabel = (r) =>
  r.data.title || r.data.name || r.data.filename || r.data.product_name || evidenceNames[r.kind] || '项目资料';
export function currentEvidence(rows) {
  const unique = [...new Map(rows.map((r) => [r.id, r])).values()];
  const replaced = new Set(unique.flatMap((r) => [r.data.supersedes, r.data.previous_id]));
  return unique.filter((r) => !replaced.has(r.id));
}
export function uniqueKnowledge(rows) {
  const groups = new Map();
  for (const row of rows) {
    const key = [row.data.document_id || row.id, row.data.component_id || ''].join(':');
    groups.set(key, [...(groups.get(key) || []), row]);
  }
  return [...groups.values()].map((group) => ({
    ...group.at(-1),
    reference_history: group.slice(0, -1),
    reference_ids: group.map((r) => r.id),
  }));
}
export function confirmedEvidence(rows) {
  const tone = rows.filter((r) => r.kind === 'product_tone').at(-1);
  return currentEvidence(rows.filter((r) => r.kind === 'need')).filter(
    (r) => r.data.status === 'confirmed' && (!tone || r.data.tone_id === tone.id),
  );
}
export function designDecision(rows, decision) {
  const confirmed = confirmedEvidence(rows),
    baselines = ['baseline', 'product_tone'].flatMap((kind) => rows.filter((r) => r.kind === kind).slice(-1));
  const selection = rows.filter((r) => r.kind === 'selection').at(-1);
  const target =
    decision === 'prd_approval'
      ? rows.filter((r) => r.kind === 'prd').at(-1)
      : decision === 'technical_feasibility'
        ? rows.find((r) => r.id === selection?.data.proposal_id) ||
          rows.filter((r) => r.kind === 'proposal').at(-1)
        : undefined;
  const linkedIds = target?.data.need_ids || target?.data.features?.flatMap((f) => f.need_ids || []);
  const needs = Array.isArray(linkedIds) ? confirmed.filter((r) => linkedIds.includes(r.id)) : confirmed;
  return {
    needs,
    baselines,
    target,
    ids: [...new Set([...needs, ...baselines, ...(target ? [target] : [])].map((r) => r.id))],
  };
}
export const PrdFiles = defineComponent({
  name: 'PrdFiles',
  inheritAttrs: false,
  props: ['pid', 'rows', 'request'],
  setup(props) {
    const files = shallowRef([]);
    const error = shallowRef('');
    const render = (f) => (
      <p key={f.id}>
        {f.filename} · 文件版本 v{f.version} · 上传人：{f.author} · 评审状态：{f.review_status}
        {f.file_id && (
          <>
            {' '}
            · <a href={'/api/files/' + f.file_id}>下载原文件</a>
          </>
        )}
        {!!f.saved_versions.length && <> · PRD v{f.saved_versions.join('、v')}</>}
      </p>
    );
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows],
        () => {
          props
            .request('/projects/' + props.pid + '/prd/files')
            .then((next) => {
              files.value = next;
            })
            .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      return (
        <article>
          <h3>PRD 上传文件与版本</h3>
          {error.value && <p role="alert">{error.value}</p>}
          {files.value.length ? (
            render(files.value.at(-1))
          ) : (
            <p>此处仅显示导入的 DOCX。已保存的 PRD 请在当前版本和历史版本中查看。</p>
          )}
          {files.value.length > 1 && (
            <details>
              <summary>历史文件版本 · {files.value.length - 1}</summary>
              {files.value.slice(0, -1).reverse().map(render)}
            </details>
          )}
        </article>
      );
    };
  },
});
export const TaskKnowledgePicker = defineComponent({
  name: 'TaskKnowledgePicker',
  inheritAttrs: false,
  props: ['pid', 'rows', 'request', 'onSelect', 'refresh'],
  setup(props) {
    const query = shallowRef('');
    const results = shallowRef();
    const error = shallowRef('');
    const busy = shallowRef(false);
    async function search() {
      busy.value = true;
      error.value = '';
      try {
        results.value = await props.request('/company-directory-search?q=' + encodeURIComponent(query.value));
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    async function select(doc, component) {
      busy.value = true;
      error.value = '';
      try {
        const old = props.rows.find(
          (r) =>
            r.kind === 'company_reference' &&
            r.data.document_id === doc.document_id &&
            (r.data.component_id || '') === component,
        );
        const row =
          old ||
          (await props.request('/company-directory/' + doc.model_id + '/references', {
            project_id: props.pid,
            document_id: doc.document_id,
            component_id: component,
            conditions: '用于研发任务，依据具体资料版本核对实现',
          }));
        props.onSelect(row.id);
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    return () => {
      return (
        <details>
          <summary>从公司知识库选择资料</summary>
          <label>
            搜索产品、部件或规格
            <input value={query.value} onInput={(e) => (query.value = e.target.value)} />
          </label>
          <button type="button" class="secondary" disabled={busy.value} onClick={search}>
            检索已核对资料
          </button>
          {error.value && <p role="alert">{error.value}</p>}
          {results.value?.length === 0 && <p>未找到当前权限内已核对的资料。</p>}
          {results.value?.map((doc) => (
            <div key={doc.document_id}>
              <p>
                {doc.product_name} · {doc.product_model} · {doc.document_title} · 资料版本 {doc.document_version}
              </p>
              {[...new Set(doc.facts.map((f) => f.component_id || ''))].map((component) => (
                <button
                  key={component}
                  type="button"
                  class="secondary"
                  disabled={busy.value}
                  onClick={() => select(doc, component)}
                >
                  关联{doc.facts.find((f) => (f.component_id || '') === component)?.component_name || '产品资料'}
                </button>
              ))}
            </div>
          ))}
        </details>
      );
    };
  },
});
