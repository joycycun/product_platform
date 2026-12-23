import { shallowRef, watch, computed, onMounted, defineComponent } from 'vue';
import { evidenceNames, evidenceLabel, currentEvidence } from './Evidence';
const defaultLabels = {
  requirements: '需求收集',
  positioning: '产品定位与 Premier／基调',
  scope: '需求与版本范围',
  solution_prd: '方案与 PRD',
  development: '设计与开发',
  testing: '测试与试点',
  release_readiness: '发布准备（与研发并行）',
  release: '正式发布',
  software: '软件',
  hardware: '硬件',
  structure: '结构',
  main: '主进度',
};
const statuses = {
  not_started: '未开始',
  in_progress: '进行中',
  pending_review: '待审核',
  blocked: '已阻塞',
  returned: '已退回',
  completed: '已完成',
};
const decisions = {
  scope_approval: '产品确认版本范围',
  technical_feasibility: '研发确认技术可行',
  prd_approval: '产品批准 PRD',
  verification: '研发确认验证通过',
  release_approval: '产品批准发布',
  support_ready: '售后材料就绪',
  marketing_ready: '市场材料就绪',
  sales_ready: '销售材料就绪',
};
const LifecyclePanel = defineComponent({
  name: 'LifecyclePanel',
  inheritAttrs: false,
  props: ['pid', 'records', 'roles', 'request', 'onNavigate', 'availableTabs'],
  setup(props) {
    const timeline = shallowRef();
    const stage = shallowRef('requirements');
    const track = shallowRef('main');
    const status = shallowRef('in_progress');
    const owner = shallowRef('');
    const start = shallowRef('');
    const end = shallowRef('');
    const actual = shallowRef('');
    const blocker = shallowRef('');
    const reason = shallowRef('');
    const decision = shallowRef('');
    const outputs = shallowRef([]);
    const hardware = shallowRef('');
    const firmware = shallowRef('');
    const date = shallowRef('');
    const change = shallowRef('');
    const error = shallowRef('');
    const busy = shallowRef(false);
    async function load() {
      timeline.value = await props.request('/projects/' + props.pid + '/timeline');
    }
    async function submit(work) {
      busy.value = true;
      error.value = '';
      try {
        await work();
        await load();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    const labels = computed(() => ({
      ...defaultLabels,
      ...(timeline.value?.product_line === 'PBX'
        ? {
            development: '软件开发与集成',
            testing: '软件测试与客户试点',
          }
        : {}),
    }));
    const choices = computed(() =>
      currentEvidence(props.records)
        .filter((r) => ['need', 'prd', 'upload', 'validation', 'review'].includes(r.kind))
        .slice(-60),
    );
    const stageTab = computed(() => ({
      requirements: 14,
      positioning: 3,
      scope: 34,
      solution_prd: 7,
      development: 15,
      testing: 18,
      release_readiness: 22,
      release: 24,
    }));
    const recordTab = computed(() => ({
      need: 34,
      proposal: 6,
      selection: 6,
      prd: 7,
      upload: 8,
      validation: 19,
      review: 23,
    }));
    const workItemTab = computed(() => ({
      market_feedback: 12,
      support_feedback: 13,
      raw_requirement: 14,
      engineering_task: 15,
      technical_assessment: 16,
      prototype_integration: 41,
      test_plan: 18,
      test_result: 18,
      issue: 20,
      pilot: 21,
      release_preparation: 22,
      delivery_material: 25,
      test_handoff: 41,
      test_handoff_review: 41,
      test_case: 18,
      test_conclusion: 44,
      release_check: 45,
      release_review: 23,
      component_candidate: 47,
      component_assessment: 48,
    }));
    const canWrite = computed(() =>
      props.roles.some((r) =>
        ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'].includes(r),
      ),
    );
    onMounted(() => {
      watch(
        [() => props.pid, () => props.records.length],
        () => {
          timeline.value = undefined;
          load().catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      return (
        <article class="lifecycle">
          <h3>产品生命周期</h3>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {!timeline.value ? (
            <p>正在读取时间线…</p>
          ) : (
            <>
              <p>
                {timeline.value.project_type === 'iteration' ? '迭代项目' : '新产品项目'} ·
                计划与实际分别记录；候选内容和仅上传的文件不会自动视为人工批准。
              </p>
              <div class="lifecycle-grid">
                {timeline.value.stages.map((item) => (
                  <details key={item.stage + item.track} data-status={item.status}>
                    <summary>
                      <strong>
                        {labels.value[item.stage]}
                        {item.track !== 'main' && ' · ' + labels.value[item.track]}
                      </strong>
                      <span class="badge">{statuses[item.status]}</span>
                    </summary>
                    <p>负责人：{item.owner || '待指定'}</p>
                    <p>
                      计划：{item.plan_start || '待排期'} → {item.plan_end || '待排期'}；实际完成：
                      {item.actual_done || '未完成'}
                    </p>
                    {item.blocker && <p>阻塞：{item.blocker}</p>}
                    {item.reason && <p>最近说明：{item.reason}</p>}
                    {item.output_ids?.length > 0 && (
                      <p>
                        产出物：
                        {item.output_ids.map((id) => {
                          const row = props.records.find((r) => r.id === id),
                            asset = props.records.find((r) => r.data?.asset_id === id);
                          const destination =
                            row?.kind === 'work_item'
                              ? workItemTab.value[row.data.kind] || stageTab.value[item.stage]
                              : recordTab.value[row?.kind] || stageTab.value[item.stage];
                          return row ? (
                            props.availableTabs?.includes(destination) ? (
                              <button
                                class="secondary"
                                key={id}
                                onClick={() => props.onNavigate(destination)}
                              >
                                {evidenceLabel(row)}
                              </button>
                            ) : (
                              <span key={id}>{evidenceLabel(row)}</span>
                            )
                          ) : (
                            <a key={id} href={asset ? '/api/files/' + id : '/api/product-files/' + id}>
                              {asset?.data?.name || '产品文件 ' + id.slice(0, 8)}
                            </a>
                          );
                        })}
                      </p>
                    )}
                    <details>
                      <summary>查看阶段记录 · {item.history.length}</summary>
                      {item.history.map((event) => (
                        <p key={event.id}>
                          {event.created_at.slice(0, 10)} · {statuses[event.status]} · {event.author} ·{' '}
                          {event.reason}
                          {event.decision && ' · ' + decisions[event.decision]}
                          {event.can_delete_duplicate && (
                            <button class="danger" disabled={busy.value}
                              onClick={() => submit(() => props.request(`/projects/${props.pid}/stages/${event.id}`, undefined, 'DELETE'))}>
                              删除重复审批
                            </button>
                          )}
                        </p>
                      ))}
                    </details>
                    {props.availableTabs?.includes(stageTab.value[item.stage]) && (
                      <button class="secondary" onClick={() => props.onNavigate(stageTab.value[item.stage])}>
                        进入对应工作区
                      </button>
                    )}
                    {canWrite.value && (
                      <button
                        class="secondary"
                        onClick={() => {
                          stage.value = item.stage;
                          track.value = item.track;
                          status.value = item.status === 'completed' ? 'in_progress' : item.status;
                          owner.value = item.owner;
                          start.value = item.plan_start || '';
                          end.value = item.plan_end || '';
                          blocker.value = item.blocker || '';
                          reason.value = '';
                          decision.value = '';
                          outputs.value = item.output_ids || [];
                        }}
                      >
                        调整此阶段
                      </button>
                    )}
                  </details>
                ))}
              </div>
              {canWrite.value && (
                <details>
                  <summary>记录进度、评审或计划调整</summary>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      submit(() =>
                        props.request('/projects/' + props.pid + '/stages', {
                          stage: stage.value,
                          track: track.value,
                          status: status.value,
                          owner: owner.value,
                          plan_start: start.value || null,
                          plan_end: end.value || null,
                          actual_done: actual.value || null,
                          blocker: blocker.value,
                          reason: reason.value,
                          output_ids: outputs.value,
                          decision: decision.value,
                        }),
                      );
                    }}
                  >
                    <label>
                      阶段
                      <select
                        value={stage.value}
                        onChange={(e) => {
                          stage.value = e.target.value;
                          track.value = e.target.value === 'development' ? 'software' : 'main';
                        }}
                      >
                        {Object.keys(labels.value)
                          .filter((key) => timeline.value.stages.some((s) => s.stage === key))
                          .map((key) => (
                            <option key={key} value={key}>
                              {labels.value[key]}
                            </option>
                          ))}
                      </select>
                    </label>
                    {stage.value === 'development' && (
                      <label>
                        并行进度
                        <select value={track.value} onChange={(e) => (track.value = e.target.value)}>
                          <option value="software">软件</option>
                          {(timeline.value?.product_line !== 'PBX' || timeline.value?.hardware_change) && (
                            <>
                              <option value="hardware">硬件</option>
                              <option value="structure">结构</option>
                            </>
                          )}
                        </select>
                      </label>
                    )}
                    <label>
                      状态
                      <select value={status.value} onChange={(e) => (status.value = e.target.value)}>
                        {Object.entries(statuses).map(([key, label]) => (
                          <option key={key} value={key}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      负责人
                      <input required value={owner.value} onInput={(e) => (owner.value = e.target.value)} />
                    </label>
                    <div class="grid">
                      <label>
                        计划开始
                        <input
                          type="date"
                          value={start.value}
                          onInput={(e) => (start.value = e.target.value)}
                        />
                      </label>
                      <label>
                        计划结束
                        <input type="date" value={end.value} onInput={(e) => (end.value = e.target.value)} />
                      </label>
                    </div>
                    <label>
                      实际完成
                      <input
                        type="date"
                        value={actual.value}
                        onInput={(e) => (actual.value = e.target.value)}
                      />
                    </label>
                    <label>
                      阻塞原因
                      <input value={blocker.value} onInput={(e) => (blocker.value = e.target.value)} />
                    </label>
                    <label>
                      进展／延期或调整理由
                      <textarea
                        required
                        minLength={2}
                        value={reason.value}
                        onInput={(e) => (reason.value = e.target.value)}
                      />
                    </label>
                    <p>此处只记录进度。请前往对应页面审核。</p>
                    <div class="toolbar">
                      {{ scope: [34], solution_prd: [16, 7], testing: [44], release_readiness: [22, 23] }[
                        stage.value
                      ]
                        ?.filter((id) => props.availableTabs?.includes(id))
                        .map((id) => (
                          <button type="button" class="secondary" onClick={() => props.onNavigate(id)}>
                            {
                              {
                                34: '需求范围',
                                16: '技术评估',
                                7: 'PRD 文档',
                                44: '测试结论',
                                22: '发布准备',
                                23: '发布评审',
                              }[id]
                            }
                          </button>
                        ))}
                    </div>
                    <fieldset>
                      <legend>关联产出物</legend>
                      {choices.value.map((r) => (
                        <label class="check" key={r.id}>
                          <input
                            type="checkbox"
                            checked={outputs.value.includes(r.id)}
                            onInput={(e) =>
                              (outputs.value = e.target.checked
                                ? [...outputs.value, r.id]
                                : outputs.value.filter((id) => id !== r.id))
                            }
                          />
                          {evidenceNames[r.kind] || '项目资料'} · {evidenceLabel(r)}
                        </label>
                      ))}
                    </fieldset>
                    <button disabled={busy.value}>保存阶段记录</button>
                  </form>
                </details>
              )}
              {props.availableTabs?.includes(24) && (
                <button class="secondary" onClick={() => props.onNavigate(24)}>
                  前往正式发布工作区
                </button>
              )}
              {!!timeline.value.releases.length && (
                <p>
                  已发布：
                  {timeline.value.releases
                    .map(
                      (v) =>
                        `${v.hardware_version || '—'} / ${v.firmware_version || '—'}（${v.released_at}）`,
                    )
                    .join('、')}
                </p>
              )}
            </>
          )}
        </article>
      );
    };
  },
});
export default LifecyclePanel;
