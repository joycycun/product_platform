import { shallowRef, computed, defineComponent } from 'vue';
import { proposalDocument } from './proposalDocument';
import { RecordContent, StructuredEditor } from './BusinessUI';
const ProposalWorkspace = defineComponent({
  name: 'ProposalWorkspace',
  inheritAttrs: false,
  props: ['pid', 'rows', 'mode', 'role', 'roles', 'request', 'refresh'],
  setup(props) {
    const busy = shallowRef(false);
    const error = shallowRef('');
    const tone = computed(() => props.rows.filter((r) => r.kind === 'product_tone').at(-1));
    const allNeeds = computed(() => props.rows.filter((r) => r.kind === 'need'));
    const superseded = computed(() => new Set(allNeeds.value.map((r) => r.data.supersedes).filter(Boolean)));
    const needs = computed(() =>
      allNeeds.value.filter((r) => !superseded.value.has(r.id) && r.data.tone_id === tone.value?.id),
    );
    const confirmed = computed(() => needs.value.filter((r) => r.data.status === 'confirmed'));
    const feedback = computed(() => props.rows.filter((r) => r.kind === 'feedback'));
    const processed = computed(() => new Set(needs.value.flatMap((r) => r.data.feedback_ids || [])));
    const missingFeedback = computed(() => feedback.value.filter((r) => !processed.value.has(r.id)));
    const ready = computed(
      () =>
        confirmed.value.length > 0 &&
        needs.value.every((r) => ['confirmed', 'deferred', 'rejected'].includes(r.data.status)) &&
        !missingFeedback.value.length,
    );
    const allPlans = computed(() => props.rows.filter((r) => r.kind === 'proposal'));
    const replaced = computed(() => new Set(allPlans.value.map((r) => r.data.supersedes).filter(Boolean)));
    const needIds = computed(() =>
      confirmed.value
        .map((r) => r.id)
        .sort()
        .join(','),
    );
    const feedbackIds = computed(() =>
      feedback.value
        .map((r) => r.id)
        .sort()
        .join(','),
    );
    const current = computed(() =>
      allPlans.value.filter(
        (r) =>
          ready.value &&
          !replaced.value.has(r.id) &&
          r.data.tone_id === tone.value?.id &&
          (r.data.need_ids || r.data.features?.flatMap((f) => f.need_ids) || []).slice().sort().join(',') ===
            needIds.value &&
          (r.data.feedback_ids
            ? r.data.feedback_ids.slice().sort().join(',') === feedbackIds.value
            : !feedback.value.some((f) => f.created_at > r.created_at)),
      ),
    );
    const showDrafts = shallowRef(false);
    const approved = computed(() => allPlans.value.find((r) => r.id === selection.value?.data.proposal_id));
    const plan = computed(() => showDrafts.value ? current.value.at(-1) : approved.value || current.value.at(-1));
    const historical = computed(() => allPlans.value.filter((r) => r.id !== plan.value?.id));
    const selection = computed(() => props.rows.filter((r) => r.kind === 'selection').at(-1));
    const canProduct = computed(() =>
      props.roles ? props.roles.includes('product') : ['owner', 'product'].includes(props.role),
    );
    const canReview = computed(() =>
      props.roles
        ? props.roles.some((r) => ['product', 'engineering'].includes(r))
        : ['owner', 'product', 'engineering'].includes(props.role),
    );
    const reviews = computed(() =>
      props.rows.filter((r) => r.kind === 'review' && r.data.target_id === plan.value?.id),
    );
    async function run(action) {
      busy.value = true;
      error.value = '';
      try {
        let result = await action();
        if (result?.job_id) {
          for (;;) {
            await new Promise((resolve) => setTimeout(resolve, 800));
            const job = await props.request('/jobs/' + result.job_id);
            if (job.status === 'failed') throw Error(job.error);
            if (job.status === 'completed') {
              result = job.result;
              break;
            }
          }
        }
        await props.refresh();
        return result;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    function download() {
      if (!plan.value) return;
      const blob = new Blob([proposalDocument(plan.value, props.rows)], {
        type: 'text/markdown;charset=utf-8',
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = (plan.value.data.name || '完整功能方案').replace(/[\\/:*?"<>|]/g, '_') + '.md';
      a.click();
      URL.revokeObjectURL(url);
    }
    return () => {
      return (
        <div class="proposal-workspace" data-error-fallback="selection">
          <span data-error-fallback="proposal" />
          <p>
            全部需求确认后生成一份完整功能方案。文档整合所有需求、软硬件拆解、公司部件建议与验收内容，供产品经理和研发共同评审。
          </p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <div class="toolbar">
            {approved.value && <button class="secondary" onClick={() => (showDrafts.value = !showDrafts.value)}>{showDrafts.value ? '返回已通过方案' : '查看修订与历史版本'}</button>}
            {canProduct.value && (!approved.value || showDrafts.value) && (
              <button
                disabled={busy.value || !ready.value}
                onClick={() =>
                  run(() =>
                    props.request(`/projects/${props.pid}/proposals/generate`, {
                      mode: props.mode,
                    }),
                  )
                }
              >
                {plan.value ? '更新完整功能方案' : '生成完整功能方案'}
              </button>
            )}
            <span>
              {confirmed.value.length} / {needs.value.length} 条需求已确认
            </span>
            {!!missingFeedback.value.length && (
              <span class="badge">{missingFeedback.value.length} 条反馈待进入需求</span>
            )}
          </div>
          {!ready.value && (
            <p class="notice">请先在需求与拆解中处理新增反馈，并确认、暂缓或不采用全部待定需求。</p>
          )}
          {!plan.value && !!historical.value.length && (
            <p class="notice">当前需求或反馈已变化。请生成新版完整方案并重新评审；历史方案保留供追溯。</p>
          )}
          {plan.value && (
            <article class="proposal-document-card">
              <div class="proposal-document-heading">
                <div>
                  <span class="badge">完整方案 · {plan.value.created_at.slice(0, 10)}</span>
                  <h2>{plan.value.data.name}</h2>
                  <p>
                    覆盖 {confirmed.value.length} 条已确认需求 · {plan.value.data.features?.length || 0} 个功能组 ·{' '}
                    {plan.value.data.component_recommendations?.length || 0} 项公司部件建议
                  </p>
                </div>
                <div class="toolbar">
                  <button class="secondary" onClick={download}>
                    下载 Markdown
                  </button>
                  {selection.value?.data.proposal_id === plan.value.id && <span class="badge">已审批通过 · 后续流程依据</span>}
                </div>
              </div>
              <RecordContent row={plan.value} records={props.rows} />
              {canReview.value && (!approved.value || showDrafts.value) && (
                <div class="proposal-actions">
                  <details>
                    <summary>修订完整文档</summary>
                    <p>修订会创建新版本，原文档和评审记录继续保留。功能与需求关联保持当前版本。</p>
                    <StructuredEditor
                      value={{
                        name: plan.value.data.name,
                        document: plan.value.data.document || '',
                        features: plan.value.data.features,
                      }}
                      onSave={(v) =>
                        run(() => props.request(`/projects/${props.pid}/proposals/${plan.value.id}/revise`, v))
                      }
                    />
                  </details>
                  <details>
                    <summary>提交评审</summary>
                    <StructuredEditor
                      value={{
                        target_id: plan.value.id,
                        discipline: '产品与工程',
                        conclusion: '待评估',
                        comment: '',
                      }}
                      label="提交评审"
                      onSave={(v) => run(() => props.request(`/projects/${props.pid}/reviews`, v))}
                    />
                  </details>
                </div>
              )}
              {reviews.value.map((r) => (
                <p key={r.id} class="proposal-review">
                  {r.data.discipline} · {r.data.conclusion}：{r.data.comment}
                </p>
              ))}
              {canProduct.value && (
                <button
                  data-error-target="selection"
                  disabled={busy.value || selection.value?.data.proposal_id === plan.value.id}
                  onClick={() =>
                    run(() => props.request(`/projects/${props.pid}/proposals/${plan.value.id}/select`, {}))
                  }
                >
                  {selection.value?.data.proposal_id === plan.value.id
                    ? '已确认最终方案'
                    : '确认最终方案，后续手动上传 PRD'}
                </button>
              )}
            </article>
          )}
          {!!historical.value.length && (!approved.value || showDrafts.value) && (
            <details class="proposal-history">
              <summary>历史方案版本 · {historical.value.length}</summary>
              {historical.value
                .slice()
                .reverse()
                .map((r) => (
                  <details key={r.id}>
                    <summary>
                      {r.data.name} · {r.created_at.slice(0, 10)}
                    </summary>
                    <RecordContent row={r} records={props.rows} />
                  </details>
                ))}
            </details>
          )}
        </div>
      );
    };
  },
});
export default ProposalWorkspace;
