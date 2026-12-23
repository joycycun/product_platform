import EngineeringDrafts from './EngineeringDrafts.vue';
import TaskSource from './TaskSource.vue';
import { trackNames } from './engineeringTasks';
import { nextTick, shallowRef, watch, computed, onMounted, defineComponent } from 'vue';
import { interfaceLanguage } from './i18n';
import FilePicker from './FilePicker.vue';
import {
  TaskKnowledgePicker,
  evidenceNames,
  evidenceLabel,
  currentEvidence,
  uniqueKnowledge,
  confirmedEvidence,
  designDecision,
} from './Evidence';
import { RecordContent } from './BusinessUI';
import { HandoffDetails, resolveHandoff } from './TestHandoff';
const statusNames = {
  open: '待处理',
  in_progress: '进行中',
  blocked: '已阻塞',
  pending_review: '待审核',
  returned: '需修改',
  completed: '已完成',
  closed: '已关闭',
};
const projectRoles = {
  market_feedback: ['product', 'marketing'],
  support_feedback: ['product', 'support'],
  raw_requirement: ['product', 'sales', 'marketing', 'support'],
  engineering_task: ['engineering'],
  technical_assessment: ['engineering'],
  test_plan: ['engineering', 'test'],
  test_result: ['engineering', 'support', 'test'],
  issue: ['product', 'engineering', 'support', 'test'],
  pilot: ['test'],
  release_preparation: ['product', 'sales', 'marketing', 'engineering', 'support', 'release'],
  delivery_material: ['product', 'sales', 'marketing', 'support', 'release'],
  test_handoff: ['engineering'],
  test_handoff_review: ['test'],
  test_case: ['test'],
  test_conclusion: ['test'],
  release_check: ['product', 'release'],
  release_review: ['product', 'release'],
  component_candidate: ['product'],
  component_assessment: ['engineering'],
};
const productRoles = {
  known_issue: ['product', 'engineering', 'support'],
  support_feedback: ['product', 'sales', 'support'],
  improvement_request: ['product', 'sales', 'marketing', 'support'],
};
const referenceKinds = new Set([
  'feedback',
  'need',
  'proposal',
  'prd',
  'upload',
  'validation',
  'review',
  'work_item',
  'feedback_source',
  'test_run_result',
  'pilot_file',
  'release_checklist',
  'release_material',
]);
const current = (rows) => {
  const replaced = new Set(rows.map((r) => r.data.previous_id).filter(Boolean));
  return rows.filter((r) => !replaced.has(r.id));
};
const historyFor = (row, rows) => {
  const byId = new Map(rows.map((item) => [item.id, item]));
  const result = [];
  const seen = new Set();
  let previous = row.data.previous_id;
  while (previous && !seen.has(previous) && byId.has(previous)) {
    seen.add(previous);
    const item = byId.get(previous);
    result.push(item);
    previous = item.data.previous_id;
  }
  return result;
};
function ModuleFields({ kind, editing, rows, catalogs, line }) {
  const data = editing?.data || {};
  const items = (name) =>
    current(rows.filter((row) => row.kind === 'work_item' && row.data.kind === name))
      .filter((r) => name !== 'test_conclusion' || r.data.status === 'completed')
      .reverse();
  const link = (name, title, kindName, required = true) => (
    <label key={name}>
      {title}
      <select name={name} onVnodeMounted={(vnode) => (vnode.el.value = data[name] || '')} required={required}>
        <option value="">请选择</option>
        {items(kindName).map((row) => (
          <option key={row.id} value={row.id}>
            {row.data.title} · {row.created_at.slice(0, 10)}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      {['engineering_task', 'test_case'].includes(kind) && (
        <fieldset>
          <legend>任务依据：按需关联已确认需求</legend>
          {confirmedEvidence(rows).map((row) => (
            <label class="check" key={row.id}>
              <input
                type="checkbox"
                name="need_id"
                value={row.id}
                defaultChecked={(data.need_ids || []).includes(row.id)}
              />
              {row.data.title}
            </label>
          ))}
        </fieldset>
      )}
      {kind === 'engineering_task' && (
        <label>
          目标版本
          <input name="target_version" defaultValue={data.target_version || ''} />
        </label>
      )}
      {kind === 'test_handoff' && (
        <>
          <input type="hidden" name="prototype_id" value={data.prototype_id || ''} />
          <div class="grid">
            {[
              ['software_version', '软件／固件版本'],
              ['hardware_version', '硬件版本'],
              ['structure_version', '结构版本'],
            ].map(([key, title]) => (
              <label key={key}>
                {title}
                <input
                  name={key}
                  required={
                    key === 'software_version' ||
                    line !== 'PBX' ||
                    current(rows.filter((r) => r.kind === 'software_profile')).at(-1)?.data
                      .hardware_strategy === 'change'
                  }
                  defaultValue={data[key] || ''}
                />
              </label>
            ))}
          </div>
          {line === 'PBX' && <p>默认复用硬件时，硬件和结构版本可按需填写；发生硬件变更时须填写。</p>}
          <div class="grid">
            <label>
              设备编号（可选）
              <input name="device_id" maxLength={120} defaultValue={data.device_id || ''} />
            </label>
            <label>
              样机批次（可选）
              <input name="batch" defaultValue={data.batch || ''} />
            </label>
          </div>
          <label>
            可测试功能范围
            <textarea name="scope" required defaultValue={data.scope || ''} />
          </label>
          <label>
            已知问题和注意事项
            <textarea
              name="excluded_scope"
              required
              placeholder="没有已知问题时请填写“无”"
              defaultValue={data.excluded_scope || ''}
            />
          </label>
        </>
      )}
      {kind === 'test_plan' && (
        <>
          {link('handoff_id', '测试移交记录', 'test_handoff', false)}
          <label>
            本轮测试范围
            <textarea name="scope" defaultValue={data.scope || ''} />
          </label>
          <label>
            本轮不测试的内容
            <textarea name="excluded_scope" defaultValue={data.excluded_scope || ''} />
          </label>
        </>
      )}
      {kind === 'test_case' && (
        <>
          <label>
            操作步骤
            <textarea name="steps" required defaultValue={data.steps || ''} />
          </label>
          <label>
            预期结果
            <textarea name="expected" required defaultValue={data.expected || ''} />
          </label>
        </>
      )}
      {kind === 'test_result' && (
        <>
          {link('case_id', '测试用例', 'test_case')}
          {link('handoff_id', '测试移交记录', 'test_handoff')}
          <label>
            执行结论
            <select name="outcome" required onVnodeMounted={(vnode) => (vnode.el.value = data.outcome || '')}>
              <option value="">请选择</option>
              {[
                ['passed', '通过'],
                ['failed', '失败'],
                ['blocked', '阻塞'],
                ['not_run', '未执行'],
              ].map(([key, title]) => (
                <option value={key} key={key}>
                  {title}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      {kind === 'pilot' && (
        <>
          {link('case_id', '关联测试用例或客户测试点', 'test_case', false)}
          <label>
            客户场景及测试结论
            <textarea name="scope" defaultValue={data.scope || ''} />
          </label>
        </>
      )}
      {kind === 'issue' && (
        <>
          {link('result_id', '失败的测试结果（手动问题可不选）', 'test_result', false)}
          <label>
            严重程度
            <select name="severity" onVnodeMounted={(vnode) => (vnode.el.value = data.severity || '')}>
              <option value="">待评估</option>
              {[
                ['low', '低'],
                ['medium', '中'],
                ['high', '高'],
                ['critical', '严重'],
              ].map(([key, title]) => (
                <option value={key} key={key}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <label>
            修复版本
            <input name="fix_version" defaultValue={data.fix_version || ''} />
          </label>
          <label>
            通过的复测结果
            <select
              name="retest_result_id"
              onVnodeMounted={(vnode) => (vnode.el.value = data.retest_result_id || '')}
            >
              <option value="">待复测</option>
              {items('test_result')
                .filter((row) => row.data.outcome === 'passed')
                .map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.data.title}
                  </option>
                ))}
            </select>
          </label>
        </>
      )}
      {kind === 'test_conclusion' && (
        <>
          <p>
            请关联本轮 Excel
            判定记录；保存时系统统计测试点覆盖、通过数量和未关闭问题。如有遗留问题，请填写影响与风险处理决定。
          </p>
          <label>
            遗留问题及风险说明
            <textarea name="risk_decision" defaultValue={data.risk_decision || ''} />
          </label>
        </>
      )}
      {kind === 'release_check' && (
        <>
          <label>
            发布范围与资料清单
            <textarea name="scope" required defaultValue={data.scope || ''} />
          </label>
          <label>
            未解决问题及处理决定
            <textarea name="risk_decision" defaultValue={data.risk_decision || ''} />
          </label>
        </>
      )}
      {kind === 'release_review' && (
        <>
          {link('result_id', '已确认测试结论', 'test_conclusion')}
          <label>
            限制条件及风险处理决定
            <textarea name="risk_decision" required defaultValue={data.risk_decision || ''} />
          </label>
        </>
      )}
      {['component_candidate', 'component_assessment'].includes(kind) && (
        <>
          <label>
            公司知识库部件版本
            <select
              name="component_choice"
              required
              onVnodeMounted={(vnode) =>
                (vnode.el.value = data.catalog_id
                  ? `${data.catalog_id}|${data.product_index}|${data.component_index}`
                  : '')
              }
            >
              <option value="">请选择准确的部件版本</option>
              {catalogs.flatMap((c) =>
                (c.data.products || []).flatMap((p, pi) =>
                  (p.components || []).map((part, ci) => (
                    <option key={`${c.id}|${pi}|${ci}`} value={`${c.id}|${pi}|${ci}`}>
                      {p.name} / {part.name} · {part.model || '型号待核对'} ·{' '}
                      {c.data.source_title || '来源文件'}
                    </option>
                  )),
                ),
              )}
            </select>
          </label>
          {kind === 'component_assessment' && (
            <label>
              研发采用结论
              <select
                name="adoption"
                required
                onVnodeMounted={(vnode) => (vnode.el.value = data.adoption || '')}
              >
                <option value="">请选择</option>
                <option value="adopted">采用</option>
                <option value="replaced">替换</option>
                <option value="rejected">弃用</option>
              </select>
            </label>
          )}
        </>
      )}
    </>
  );
}
export const ProjectWorkArea = defineComponent({
  name: 'ProjectWorkArea',
  inheritAttrs: false,
  props: [
    'pid',
    'kind',
    'title',
    'rows',
    'roles',
    'userName',
    'request',
    'refresh',
    'line',
    'mode',
    'analysis',
  ],
  setup(props) {
    const basis = shallowRef();
    const en = computed(() => interfaceLanguage.value === 'en');
    const editing = shallowRef();
    const opened = shallowRef(false),
      panel = shallowRef(),
      saved = shallowRef('');
    function begin(row) {
      editing.value = row;
      opened.value = true;
      saved.value = error.value = '';
      nextTick(() => {
        panel.value?.scrollIntoView({ block: 'start' });
        panel.value?.querySelector('input[name=title]')?.focus({ preventScroll: true });
      });
    }
    const sources = shallowRef([]);
    const catalogs = shallowRef([]);
    const participants = shallowRef([]);
    const error = shallowRef('');
    const busy = shallowRef(false);
    const all = computed(() =>
      props.rows
        .filter((r) => r.kind === 'work_item' && r.data.kind === props.kind)
        .map((r) =>
          props.kind === 'test_handoff'
            ? {
                ...r,
                data: resolveHandoff(r.data, props.rows),
              }
            : r,
        ),
    );
    const items = computed(() => current(all.value).slice().reverse());
    const handoffDecision = (id) =>
      current(props.rows.filter((r) => r.data.kind === 'test_handoff_review'))
        .filter((r) => r.data.source_ids?.includes(id))
        .at(-1);
    const reviewers = shallowRef([]);
    const review = computed(() =>
      ['test_handoff_review', 'release_review', 'test_conclusion', 'release_check'].includes(props.kind),
    );
    const entryName = computed(
      () =>
        ({
          issue: '问题',
          engineering_task: '研发任务',
          pilot: '试点反馈',
          test_conclusion: '测试结论',
          release_check: '发布检查',
          test_handoff_review: '移交审核',
        })[props.kind] || props.title,
    );
    const help = {
      test_handoff: '研发填写交付版本、测试范围和已知问题，提交后由测试人员审核。',
      test_handoff_review: '测试人员选择具体移交版本，核对交付范围后通过或退回。退回时请写明需补充的内容。',
      test_conclusion: '选择本轮测试结果，记录结论与遗留风险。确认后可用于发布评审。',
      release_check: '核对发布范围和交付资料，完成检查后进入发布评审。',
      release_review: '先评审已确认的测试结论和遗留风险。评审通过后，再由授权人员批准发布。',
      delivery_material: '上传交付文件后，新增记录并关联对应的文件版本。',
      engineering_task: '分配给研发成员后，任务会进入技术评估，并在候选部件评估中自动匹配公司部件。',
    };
    onMounted(async () => {
      if (review.value)
        try {
          const t = await props.request('/projects/' + props.pid + '/timeline');
          reviewers.value = t.reviewers?.[props.kind] || [];
        } catch (e) {
          error.value = e.message;
        }
    });
    const canWrite = computed(
      () =>
        (!reviewers.value.length || reviewers.value.includes(props.userName)) &&
        (projectRoles[props.kind] || []).some((role) => props.roles.includes(role)),
    );
    const references = computed(() =>
      props.kind === 'engineering_task'
        ? uniqueKnowledge(props.rows.filter((r) => r.kind === 'company_reference'))
        : currentEvidence(props.rows)
            .filter((r) => referenceKinds.has(r.kind) && r.data.kind !== props.kind && r.kind !== 'proposal')
            .filter((r) =>
              props.kind === 'test_handoff_review'
                ? r.data.kind === 'test_handoff' &&
                  (!handoffDecision(r.id) || editing.value?.data.source_ids.includes(r.id)) &&
                  ['pending_review', 'completed'].includes(r.data.status)
                : props.kind === 'test_conclusion'
                  ? r.kind === 'test_run_result' || r.data.kind === 'test_result'
                  : props.kind === 'component_assessment'
                    ? r.data.kind === 'component_candidate'
                    : ['release_check', 'release_review'].includes(props.kind)
                      ? ['prd', 'upload', 'release_material', 'release_checklist'].includes(r.kind) ||
                        ['test_conclusion', 'release_check', 'delivery_material'].includes(r.data.kind)
                      : true,
            )
            .reverse(),
    );
    const uploadPurpose = computed(() =>
      ['test_case', 'test_result', 'issue', 'test_conclusion', 'test_plan', 'pilot'].includes(props.kind)
        ? 'test'
        : ['release_preparation', 'delivery_material', 'release_check', 'release_review'].includes(props.kind)
          ? 'release'
          : '',
    );
    async function submit(e) {
      e.preventDefault();
      const form = e.currentTarget;
      busy.value = true;
      error.value = '';
      try {
        const formData = new FormData(form),
          values = Object.fromEntries(formData),
          choice = String(formData.get('component_choice') || '').split('|');
        if (review.value || props.kind === 'test_handoff')
          values.status = e.submitter?.value || (review.value ? 'returned' : 'open');
        if (props.kind === 'test_handoff_review' && !editing.value) {
          const previous = handoffDecision(sources.value[0]);
          if (previous) throw Error('此版本已有审核结果，请展开审核记录更新，或等待研发提交新版。');
        }
        if (review.value && !e.submitter?.value) throw Error('请选择审核操作');
        if (
          ['test_handoff_review', 'test_conclusion', 'release_check', 'component_assessment'].includes(
            props.kind,
          ) &&
          !sources.value.length
        )
          throw Error('请先选择关联依据');
        delete values.component_choice;
        delete values.need_id;
        await props.request('/projects/' + props.pid + '/work-items', {
          ...values,
          kind: props.kind,
          need_ids: formData.getAll('need_id'),
          ...(choice[0]
            ? {
                catalog_id: choice[0],
                product_index: Number(choice[1]),
                component_index: Number(choice[2]),
              }
            : {}),
          source_ids:
            props.kind === 'engineering_task'
              ? references.value
                  .filter((r) => r.reference_ids.some((id) => sources.value.includes(id)))
                  .map((r) => r.id)
              : sources.value,
          previous_id: editing.value?.id || '',
        });
        editing.value = undefined;
        sources.value = [];
        await props.refresh();
        form.reset();
        opened.value = false;
        saved.value = values.title + ' · ' + (statusNames[values.status] || '已保存');
      } catch (ex) {
        error.value = ex.message;
      } finally {
        busy.value = false;
      }
    }
    onMounted(() => {
      watch(
        [() => props.pid, () => props.kind, () => props.rows.length],
        () => {
          if (props.kind === 'engineering_task')
            props
              .request('/projects/' + props.pid + '/design-basis')
              .then((next) => {
                basis.value = next;
              })
              .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => props.pid, () => props.kind],
        () => {
          if (['component_candidate', 'component_assessment'].includes(props.kind))
            props
              .request('/company-products')
              .then((next) => {
                catalogs.value = next;
              })
              .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => props.pid, () => props.kind],
        () => {
          if (props.kind === 'engineering_task')
            props
              .request('/projects/' + props.pid + '/participants')
              .then((next) => {
                participants.value = next;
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
        <>
          {props.kind === 'engineering_task' && (
            <EngineeringDrafts
              pid={props.pid}
              mode={props.mode}
              analysis={props.analysis}
              rows={props.rows}
              tasks={items.value}
              request={props.request}
              refresh={props.refresh}
            />
          )}
          <article class="flow-head">
            <div>
              <h3>
                {props.title} · {items.value.length}
              </h3>
              <p>
                {help[props.kind] ||
                  (props.kind === 'issue'
                    ? 'Excel 中未通过、待审核或缺少结果的测试点会自动生成问题；测试人员也可手动新增，修复和复测继续保留版本记录。'
                    : '展开记录查看详情或更新进度，历史版本自动保留。')}
              </p>
              {!!reviewers.value.length && <p>指定审核人 · {reviewers.value.join('、')}</p>}
            </div>
            {canWrite.value && !opened.value && (
              <button
                onClick={() => {
                  sources.value = [];
                  begin();
                }}
              >
                {review.value ? '开始' + entryName.value : '＋ 新增' + entryName.value}
              </button>
            )}
          </article>
          {saved.value && (
            <p class="notice" role="status">
              {saved.value}
            </p>
          )}
          {!opened.value && error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {canWrite.value && uploadPurpose.value && !review.value && (
            <article>
              <h3>上传证据或交付资料</h3>
              <p>上传后在记录表单中勾选对应文件版本作为依据。</p>
              <FilePicker
                aria-label="上传证据或交付资料"
                disabled={busy.value}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  busy.value = true;
                  error.value = '';
                  try {
                    const form = new FormData();
                    form.append('file', file);
                    form.append(
                      'metadata',
                      JSON.stringify({
                        purpose: uploadPurpose.value,
                        note: '业务记录附件',
                      }),
                    );
                    await props.request('/projects/' + props.pid + '/files', form);
                    await props.refresh();
                  } catch (ex) {
                    error.value = ex.message;
                  } finally {
                    busy.value = false;
                  }
                }}
              />
            </article>
          )}
          {canWrite.value && opened.value && (
            <article ref={panel} class="flow-edit">
              <h3>
                {editing.value ? '更新' : review.value ? '填写' : '新增'}
                {entryName.value}
              </h3>

              <form key={editing.value?.id || props.kind} onSubmit={submit}>
                <label>
                  标题
                  <input
                    name="title"
                    required
                    minLength={2}
                    defaultValue={
                      editing.value?.data.title ||
                      (review.value ? entryName.value + ' · ' + new Date().toLocaleDateString() : '')
                    }
                  />
                </label>
                <label>
                  {review.value ? '审核意见与依据' : '内容与处理依据'}
                  <textarea
                    name="detail"
                    required
                    minLength={2}
                    defaultValue={editing.value?.data.detail || ''}
                  />
                </label>
                <div class="grid">
                  <label style={review.value ? { display: 'none' } : {}}>
                    来源
                    <input
                      name="source"
                      required
                      minLength={2}
                      defaultValue={editing.value?.data.source || (en.value ? 'Manual entry' : '人工录入')}
                    />
                  </label>
                  <label>
                    {review.value ? '审核人' : '负责人'}
                    {props.kind === 'engineering_task' && basis.value?.engineers?.length ? (
                      <select
                        name="owner"
                        required
                        onVnodeMounted={(v) => (v.el.value = editing.value?.data.owner || '')}
                      >
                        <option value="">请选择研发成员</option>
                        {basis.value.engineers.map((e) => (
                          <option key={e.id} value={e.name}>
                            {e.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        name="owner"
                        readOnly={review.value}
                        required
                        defaultValue={
                          review.value ? props.userName : editing.value?.data.owner || props.userName
                        }
                      />
                    )}
                  </label>
                </div>
                <div class="grid">
                  {!review.value && props.kind !== 'test_handoff' && (
                    <label>
                      状态
                      <select
                        name="status"
                        onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.status || 'open')}
                      >
                        {Object.entries(statusNames).map(([key, value]) => (
                          <option value={key} key={key}>
                            {value}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <label>
                    计划完成日期
                    <input name="due_date" type="date" defaultValue={editing.value?.data.due_date || ''} />
                  </label>
                </div>
                {props.kind === 'engineering_task' && (
                  <>
                    {props.line === 'PBX' && (
                      <label>
                        软件任务分类
                        <select
                          name="software_area"
                          onVnodeMounted={(vnode) =>
                            (vnode.el.value = editing.value?.data.software_area || 'frontend')
                          }
                        >
                          <option value="frontend">前端与界面</option>
                          <option value="backend">后端服务</option>
                          <option value="app">App 客户端</option>
                          <option value="integration">API / SIP 集成</option>
                          <option value="deployment">部署与升级</option>
                        </select>
                      </label>
                    )}
                    <label>
                      任务方向
                      <select
                        name="track"
                        onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.track || 'software')}
                      >
                        <option value="software">软件</option>
                        <option value="hardware">硬件</option>
                        <option value="structure">结构</option>
                      </select>
                    </label>
                    <label>
                      结构外协负责人
                      <select
                        name="assignee_id"
                        onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.assignee_id || '')}
                      >
                        <option value="">内部负责人</option>
                        {participants.value.map((person) => (
                          <option key={person.id} value={person.id}>
                            {person.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </>
                )}
                {props.kind !== 'engineering_task' && <input type="hidden" name="track" value="general" />}
                <ModuleFields
                  line={props.line}
                  kind={props.kind}
                  editing={editing.value}
                  rows={props.rows}
                  catalogs={catalogs.value}
                />
                {props.kind === 'engineering_task' ? (
                  <>
                    <section>
                      <h4>项目依据</h4>
                      {basis.value?.approved_prd ? (
                        <p>
                          自动关联已批准 PRD v{basis.value.prd_version} · {basis.value.approved_prd.author} ·{' '}
                          {basis.value.approved_prd.created_at.slice(0, 10)}
                        </p>
                      ) : (
                        <p>尚无已批准 PRD，请先完成产品设计阶段评审。</p>
                      )}
                    </section>
                    <details>
                      <summary>任务依据：复用部件或技术资料（可选）</summary>
                      <TaskKnowledgePicker
                        pid={props.pid}
                        rows={props.rows}
                        request={props.request}
                        refresh={props.refresh}
                        onSelect={(id) => (sources.value = [...new Set([...sources.value, id])])}
                      />
                      <p>选择具体资料版本后关联到当前任务。</p>
                      {references.value.map((row) => (
                        <div key={row.id}>
                          <label class="check">
                            <input
                              type="checkbox"
                              checked={row.reference_ids.some((id) => sources.value.includes(id))}
                              onInput={(e) =>
                                (sources.value = [
                                  ...sources.value.filter((id) => !row.reference_ids.includes(id)),
                                  ...(e.target.checked ? [row.id] : []),
                                ])
                              }
                            />
                            {evidenceLabel(row)} · 资料版本 {row.data.document_version}
                          </label>
                          {row.reference_history.length > 0 && (
                            <details>
                              <summary>历史引用 · {row.reference_history.length}</summary>
                              {row.reference_history.map((r) => (
                                <p key={r.id}>
                                  {r.created_at.slice(0, 16)} · {r.data.conditions}
                                </p>
                              ))}
                            </details>
                          )}
                        </div>
                      ))}
                    </details>
                  </>
                ) : (
                  <details open={review.value || props.kind === 'component_assessment'}>
                    <summary>关联依据 · {sources.value.length}</summary>
                    {!references.value.length && (
                      <p>
                        {props.kind === 'test_handoff_review'
                          ? '暂无可审核的移交版本，请研发先提交移交。'
                          : props.kind === 'test_conclusion'
                            ? '请先在测试任务与结果中导入报告。'
                            : '暂无可关联的资料。'}
                      </p>
                    )}
                    {references.value.map((row) => (
                      <label class="check" key={row.id}>
                        <input
                          type={props.kind === 'test_handoff_review' ? 'radio' : 'checkbox'}
                          checked={sources.value.includes(row.id)}
                          onInput={(e) =>
                            (sources.value = e.target.checked
                              ? props.kind === 'test_handoff_review'
                                ? [row.id]
                                : [...sources.value, row.id]
                              : sources.value.filter((id) => id !== row.id))
                          }
                        />
                        {evidenceLabel(row)} ·{' '}
                        {row.data.software_version || (row.data.status && statusNames[row.data.status])} ·{' '}
                        {row.author} · {row.created_at.slice(0, 16)}
                      </label>
                    ))}
                  </details>
                )}
                {error.value && <p class="error">{error.value}</p>}
                {props.kind === 'test_handoff_review' &&
                  references.value
                    .filter((r) => sources.value.includes(r.id))
                    .map((r) => <HandoffDetails data={resolveHandoff(r, props.rows)} />)}
                {review.value ? (
                  <div class="toolbar">
                    <button disabled={busy.value} value="completed">
                      {
                        {
                          test_handoff_review: '通过移交',
                          release_review: '评审通过',
                          test_conclusion: '确认测试结论',
                          release_check: '完成检查',
                        }[props.kind]
                      }
                    </button>
                    <button disabled={busy.value} class="secondary" value="returned">
                      退回修改
                    </button>
                  </div>
                ) : props.kind === 'test_handoff' ? (
                  <div class="toolbar">
                    <button value="pending_review" disabled={busy.value}>
                      提交测试审核
                    </button>
                    <button value="open" class="secondary" disabled={busy.value}>
                      保存草稿
                    </button>
                  </div>
                ) : (
                  <button disabled={busy.value}>
                    {editing.value ? '保存更新' : '保存' + entryName.value}
                  </button>
                )}
                {opened.value && (
                  <button
                    type="button"
                    class="secondary"
                    onClick={() => {
                      opened.value = false;
                      error.value = '';
                      editing.value = undefined;
                      sources.value = [];
                    }}
                  >
                    取消
                  </button>
                )}
              </form>
            </article>
          )}
          <article class="flow-list">
            <h3>{props.title}记录</h3>
            {!items.value.length && <p>当前没有记录。</p>}
            {items.value.map((row) => (
              <details key={row.id}>
                <summary>
                  {row.data.title} ·{' '}
                  {props.kind === 'test_handoff' && handoffDecision(row.id)
                    ? handoffDecision(row.id).data.status === 'completed'
                      ? '移交已通过'
                      : '已退回'
                    : statusNames[row.data.status] || row.data.status}{' '}
                  · {row.data.owner}
                </summary>
                <p>{row.data.detail}</p>
                {row.data.risk_decision && <p>风险处理 · {row.data.risk_decision}</p>}
                {props.kind === 'test_handoff' &&
                  current(props.rows.filter((r) => r.data.kind === 'test_handoff_review'))
                    .filter((r) => r.data.source_ids?.includes(row.id))
                    .map((r) => (
                      <p class="notice">
                        {statusNames[r.data.status]} · {r.author} · {r.data.detail}
                      </p>
                    ))}
                {props.kind === 'engineering_task' && row.data.draft_id && (
                  <TaskSource task={row.data} rows={props.rows} pid={props.pid} />
                )}
                {props.kind === 'engineering_task' && row.data.prd_id && !row.data.draft_id && (
                  <p>
                    项目依据：PRD v
                    {props.rows.filter((r) => r.kind === 'prd').findIndex((r) => r.id === row.data.prd_id) +
                      1}{' '}
                    · 保存时采用的已批准版本
                  </p>
                )}
                {props.kind === 'test_handoff' && <HandoffDetails data={row.data} />}
                {row.data.coverage && (
                  <p>
                    测试覆盖：已确认用例 {row.data.coverage.confirmed_cases} · 已执行{' '}
                    {row.data.coverage.executed_cases} · 通过 {row.data.coverage.passed_cases} · 未关闭问题{' '}
                    {row.data.coverage.unresolved_issues}
                  </p>
                )}
                <p>
                  来源：{row.data.source} · 记录人：{row.author} ·{' '}
                  {row.created_at.slice(0, 16).replace('T', ' ')}
                </p>
                {row.data.due_date && <p>计划完成：{row.data.due_date}</p>}
                {row.data.track !== 'general' && <p>方向：{trackNames[row.data.track] || row.data.track}</p>}
                {row.data.source_ids?.length > 0 && (
                  <p>
                    关联依据：
                    {row.data.source_ids
                      .map(
                        (id) =>
                          (row.data.prd_id === id ? 'PRD' : null) ||
                          props.rows.find((r) => r.id === id)?.data.title ||
                          props.rows.find((r) => r.id === id)?.data.name ||
                          id.slice(0, 8),
                      )
                      .join('、')}
                  </p>
                )}
                {canWrite.value && (
                  <button
                    class="secondary"
                    onClick={() => {
                      begin(row);
                      sources.value = row.data.source_ids || [];
                    }}
                  >
                    更新此记录
                  </button>
                )}
                {row.data.previous_id && (
                  <details>
                    <summary>历史版本</summary>
                    {historyFor(row, all.value).map((old) => (
                      <div key={old.id}>
                        <p>
                          {old.created_at.slice(0, 16)} · {old.author} · {statusNames[old.data.status]} ·{' '}
                          {old.data.detail}
                        </p>
                        {props.kind === 'test_handoff' && <HandoffDetails data={old.data} />}
                      </div>
                    ))}
                  </details>
                )}
              </details>
            ))}
          </article>
          {props.kind === 'test_handoff' && (
            <HandoffHistory pid={props.pid} rows={props.rows} request={props.request} />
          )}
        </>
      );
    };
  },
});
const HandoffHistory = defineComponent({
  name: 'HandoffHistory',
  inheritAttrs: false,
  props: ['pid', 'rows', 'request'],
  setup(props) {
    const events = shallowRef([]);
    const error = shallowRef('');
    const legacy = computed(() =>
      props.rows.filter((r) => r.kind === 'work_item' && r.data.kind === 'prototype_integration'),
    );
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows.length],
        () => {
          props
            .request('/projects/' + props.pid + '/timeline')
            .then((x) => (events.value = x.historical_integration_events || []))
            .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      if (!legacy.value.length && !events.value.length && !error.value) return null;
      return (
        <details>
          <summary>历史集成记录（只读） · {legacy.value.length + events.value.length}</summary>
          {error.value && <p role="alert">{error.value}</p>}
          {legacy.value
            .slice()
            .reverse()
            .map((r) => (
              <details key={r.id}>
                <summary>
                  {r.data.title} · {r.created_at.slice(0, 16)}
                </summary>
                <p>{r.data.detail}</p>
                <HandoffDetails data={r.data} />
                <p>
                  记录人：{r.author} · {r.id}
                </p>
                {r.data.source_ids?.length > 0 && (
                  <p>
                    关联依据：
                    {r.data.source_ids
                      .map((id) => props.rows.find((x) => x.id === id)?.data.title || id)
                      .join('、')}
                  </p>
                )}
              </details>
            ))}
          {events.value.map((e) => (
            <div key={e.id}>
              <p>
                {e.created_at.slice(0, 16)} · {e.author} · {e.owner} · {statusNames[e.status] || e.status}
              </p>
              <p>
                {e.reason} {e.blocker}
              </p>
              <p>
                {e.plan_start} — {e.plan_end} · {e.actual_done}
              </p>
              {e.output_ids?.map((id) => (
                <p key={id}>{props.rows.find((r) => r.id === id)?.data.title || id}</p>
              ))}
            </div>
          ))}
        </details>
      );
    };
  },
});
export const ContractorWorkspace = defineComponent({
  name: 'ContractorWorkspace',
  inheritAttrs: false,
  props: ['pid', 'rows', 'request', 'refresh'],
  setup(props) {
    const error = shallowRef('');
    const busy = shallowRef(false);
    const tasks = computed(() =>
      current(
        props.rows.filter(
          (r) => r.kind === 'work_item' && r.data.kind === 'engineering_task' && r.data.track === 'structure',
        ),
      ),
    );
    const uploads = computed(() => props.rows.filter((r) => r.kind === 'upload'));
    const taskVersions = (task) => new Set([task.id, ...historyFor(task, props.rows).map((old) => old.id)]);
    async function update(task, detail, status) {
      busy.value = true;
      error.value = '';
      try {
        const { decision, source_line, provenance, ...data } = task.data;
        await props.request('/projects/' + props.pid + '/work-items', {
          ...data,
          detail,
          status,
          previous_id: task.id,
        });
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    async function upload(task, file) {
      busy.value = true;
      error.value = '';
      try {
        const body = new FormData();
        body.append('file', file);
        body.append(
          'metadata',
          JSON.stringify({
            purpose: 'design',
            task_id: task.id,
            note: '结构任务交付物',
          }),
        );
        await props.request('/projects/' + props.pid + '/files', body);
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    return () => {
      return (
        <>
          <p>仅显示分配给你的结构任务与授权设计文件。设计文件请在专业工具中修改后上传新版本。</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {!tasks.value.length && (
            <article>
              <p>当前没有分配的结构任务。</p>
            </article>
          )}
          {tasks.value.map((task) => (
            <article key={task.id}>
              <h3>{task.data.title}</h3>
              <p>{task.data.detail}</p>
              <p>
                目标版本：{task.data.target_version} · 计划完成：{task.data.due_date || '待确定'} · 状态：
                {statusNames[task.data.status]}
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const data = new FormData(e.currentTarget);
                  void update(task, String(data.get('detail') || ''), String(data.get('status') || ''));
                }}
              >
                <label>
                  处理进展与评审意见回复
                  <textarea name="detail" required minLength={2} defaultValue={task.data.detail} />
                </label>
                <label>
                  任务状态
                  <select name="status" onVnodeMounted={(vnode) => (vnode.el.value = task.data.status)}>
                    <option value="in_progress">进行中</option>
                    <option value="blocked">已阻塞</option>
                    <option value="pending_review">提交审核</option>
                  </select>
                </label>
                <button disabled={busy.value}>保存进展</button>
              </form>
              <label>
                上传结构交付物
                <FilePicker
                  disabled={busy.value}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) void upload(task, file);
                  }}
                />
              </label>
              {uploads.value
                .filter((row) => taskVersions(task).has(row.data.task_id))
                .map((row) => (
                  <p key={row.id}>
                    {row.data.name} · v{row.data.version} · {row.data.status}{' '}
                    {props.rows
                      .filter((review) => review.kind === 'review' && review.data.target_id === row.id)
                      .map((review) => (
                        <span key={review.id}>
                          {' '}
                          · {review.data.conclusion}：{review.data.comment}
                        </span>
                      ))}
                    {props.rows.find((file) => file.kind === 'upload_file' && file.data.upload_id === row.id)
                      ?.data.file?.id && (
                      <a
                        href={
                          '/api/files/' +
                          props.rows.find(
                            (file) => file.kind === 'upload_file' && file.data.upload_id === row.id,
                          ).data.file.id
                        }
                      >
                        下载
                      </a>
                    )}
                  </p>
                ))}
            </article>
          ))}
        </>
      );
    };
  },
});
export const ProductServiceArea = defineComponent({
  name: 'ProductServiceArea',
  inheritAttrs: false,
  props: ['kind', 'title', 'roles', 'userName', 'request'],
  setup(props) {
    const en = computed(() => interfaceLanguage.value === 'en');
    const products = shallowRef([]);
    const selected = shallowRef('');
    const items = shallowRef([]);
    const detail = shallowRef();
    const editing = shallowRef();
    const opened = shallowRef(false),
      panel = shallowRef(),
      saved = shallowRef('');
    function begin(row) {
      editing.value = row;
      opened.value = true;
      saved.value = error.value = '';
      nextTick(() => {
        panel.value?.scrollIntoView({ block: 'start' });
        panel.value?.querySelector('input[name=title]')?.focus({ preventScroll: true });
      });
    }
    const error = shallowRef('');
    const busy = shallowRef(false);
    const canWrite = computed(() =>
      (productRoles[props.kind] || []).some((role) => props.roles.includes(role)),
    );
    async function load(id = selected.value) {
      const list = await props.request('/products');
      products.value = list;
      const chosen = id || list[0]?.id || '';
      if (chosen) {
        selected.value = chosen;
        const [work, archive] = await Promise.all([
          props.request('/products/' + chosen + '/work-items'),
          props.request('/products/' + chosen),
        ]);
        items.value = work;
        detail.value = archive;
      }
    }
    async function submit(e) {
      e.preventDefault();
      const form = e.currentTarget;
      busy.value = true;
      error.value = '';
      try {
        const formData = new FormData(form),
          values = Object.fromEntries(formData);
        delete values.feedback_id;
        delete values.file_id;
        await props.request('/products/' + selected.value + '/work-items', {
          ...values,
          feedback_ids: formData.getAll('feedback_id'),
          file_ids: formData.getAll('file_id'),
          kind: props.kind,
          previous_id: editing.value?.id || '',
        });
        editing.value = undefined;
        await load(selected.value);
        form.reset();
        opened.value = false;
        saved.value = values.title + ' · ' + (statusNames[values.status] || '已保存');
      } catch (ex) {
        error.value = ex.message;
      } finally {
        busy.value = false;
      }
    }
    onMounted(() => {
      watch(
        [() => props.kind],
        () => {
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
        <>
          <p>记录关联具体产品和已知版本；来源、处理状态与每次修改都保留。</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <article>
            <h3>选择产品</h3>
            {!products.value.length && <p>当前产品线没有获授权的产品档案。</p>}
            <select
              aria-label="在售产品"
              value={selected.value}
              onChange={(e) => {
                opened.value = false;
                saved.value = '';
                selected.value = e.target.value;
                editing.value = undefined;
                load(e.target.value).catch((ex) => (error.value = ex.message));
              }}
            >
              {products.value.map((product) => (
                <option key={product.id} value={product.id}>
                  {product.name} · {product.model || '型号待补充'}
                </option>
              ))}
            </select>
          </article>
          {selected.value && (
            <>
              {props.kind === 'support_feedback' && canWrite.value && (
                <article>
                  <h3>上传售后附件</h3>
                  <FilePicker
                    aria-label="上传售后附件"
                    disabled={busy.value}
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      busy.value = true;
                      error.value = '';
                      try {
                        const form = new FormData();
                        form.append('file', file);
                        form.append('category', '售后附件');
                        await props.request('/products/' + selected.value + '/files', form);
                        await load(selected.value);
                      } catch (ex) {
                        error.value = ex.message;
                      } finally {
                        busy.value = false;
                      }
                    }}
                  />
                </article>
              )}
              {props.kind === 'support_feedback' && detail.value?.feedbacks?.length > 0 && (
                <article>
                  <h3>已归档客户与售后反馈</h3>
                  {detail.value.feedbacks.map((row) => (
                    <blockquote key={row.id}>
                      {row.quote}
                      <small>
                        {' '}
                        · {row.source} · {row.created_at.slice(0, 10)}
                      </small>
                    </blockquote>
                  ))}
                </article>
              )}
              {canWrite.value && !opened.value && (
                <button onClick={() => begin()}>＋ 新增{props.title}</button>
              )}
              {saved.value && (
                <p role="status" class="notice">
                  {saved.value}
                </p>
              )}
              {canWrite.value && opened.value && (
                <article ref={panel} class="flow-edit">
                  <h3>
                    {editing.value ? '更新' : '新增'}
                    {props.title}
                  </h3>
                  <form key={editing.value?.id || selected.value + props.kind} onSubmit={submit}>
                    <label>
                      标题
                      <input
                        name="title"
                        required
                        minLength={2}
                        defaultValue={editing.value?.data.title || ''}
                      />
                    </label>
                    <label>
                      内容与处理依据
                      <textarea
                        name="detail"
                        required
                        minLength={2}
                        defaultValue={editing.value?.data.detail || ''}
                      />
                    </label>
                    <div class="grid">
                      <label>
                        来源
                        <input
                          name="source"
                          required
                          minLength={2}
                          defaultValue={
                            editing.value?.data.source || (en.value ? 'Manual entry' : '人工录入')
                          }
                        />
                      </label>
                      <label>
                        负责人
                        <input
                          name="owner"
                          required
                          defaultValue={editing.value?.data.owner || props.userName}
                        />
                      </label>
                    </div>
                    <div class="grid">
                      <label>
                        状态
                        <select
                          name="status"
                          onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.status || 'open')}
                        >
                          {Object.entries(statusNames).map(([key, value]) => (
                            <option key={key} value={key}>
                              {value}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        计划完成日期
                        <input
                          name="due_date"
                          type="date"
                          defaultValue={editing.value?.data.due_date || ''}
                        />
                      </label>
                    </div>
                    <label>
                      关联产品版本
                      <select
                        name="version_id"
                        onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.version_id || '')}
                      >
                        <option value="">版本待核对</option>
                        {detail.value?.versions
                          ?.filter((v) => props.kind !== 'support_feedback' || v.kind === 'formal')
                          .map((v) => (
                            <option value={v.id} key={v.id}>
                              {v.hardware_version || '—'} / {v.firmware_version || '—'} ·{' '}
                              {v.released_at || '日期待补充'}
                            </option>
                          ))}
                      </select>
                    </label>
                    {props.kind === 'support_feedback' && (
                      <>
                        <label>
                          客户名称
                          <input name="customer" required defaultValue={editing.value?.data.customer || ''} />
                        </label>
                        <label>
                          使用场景
                          <input name="scenario" required defaultValue={editing.value?.data.scenario || ''} />
                        </label>
                        <label>
                          设备序列号（可选）
                          <input
                            name="serial_number"
                            defaultValue={editing.value?.data.serial_number || ''}
                          />
                        </label>
                        <label>
                          影响范围
                          <textarea name="impact" defaultValue={editing.value?.data.impact || ''} />
                        </label>
                        <label>
                          反馈分类
                          <select
                            name="category"
                            required
                            onVnodeMounted={(vnode) => (vnode.el.value = editing.value?.data.category || '')}
                          >
                            <option value="">请选择</option>
                            <option value="consultation">使用咨询</option>
                            <option value="defect">产品缺陷</option>
                            <option value="improvement">改进建议</option>
                          </select>
                        </label>
                        <label>
                          处理方案与答复
                          <textarea name="resolution" defaultValue={editing.value?.data.resolution || ''} />
                        </label>
                      </>
                    )}
                    {props.kind === 'support_feedback' && (
                      <fieldset>
                        <legend>关联已上传附件版本</legend>
                        {detail.value?.files?.map((file) => (
                          <label class="check" key={file.id}>
                            <input
                              name="file_id"
                              type="checkbox"
                              value={file.id}
                              defaultChecked={(editing.value?.data.file_ids || []).includes(file.id)}
                            />
                            {file.name} · v{file.file_version}
                          </label>
                        ))}
                      </fieldset>
                    )}
                    {props.kind === 'improvement_request' && (
                      <>
                        <fieldset>
                          <legend>关联客户原始反馈</legend>
                          {items.value
                            .filter((item) => item.kind === 'support_feedback')
                            .map((item) => (
                              <label class="check" key={item.id}>
                                <input
                                  name="feedback_id"
                                  type="checkbox"
                                  value={item.id}
                                  defaultChecked={(editing.value?.data.feedback_ids || []).includes(item.id)}
                                />
                                {item.data.customer} · {item.data.title}
                              </label>
                            ))}
                        </fieldset>
                        <label>
                          优先级
                          <select
                            name="priority"
                            onVnodeMounted={(vnode) =>
                              (vnode.el.value = editing.value?.data.priority || 'medium')
                            }
                          >
                            <option value="low">低</option>
                            <option value="medium">中</option>
                            <option value="high">高</option>
                            <option value="critical">紧急</option>
                          </select>
                        </label>
                        <label>
                          目标版本
                          <input
                            name="target_version"
                            defaultValue={editing.value?.data.target_version || ''}
                          />
                        </label>
                      </>
                    )}
                    <button disabled={busy.value}>保存{props.title}</button>
                    {opened.value && (
                      <button
                        type="button"
                        class="secondary"
                        onClick={() => {
                          editing.value = undefined;
                          opened.value = false;
                        }}
                      >
                        取消
                      </button>
                    )}
                  </form>
                </article>
              )}
              <article>
                <h3>{props.title}记录</h3>
                {!items.value.length && <p>当前没有记录。</p>}
                {items.value
                  .slice()
                  .reverse()
                  .map((row) => (
                    <details key={row.id}>
                      <summary>
                        {row.data.title} · {statusNames[row.data.status]} · {row.data.owner}
                      </summary>
                      <p>{row.data.detail}</p>
                      {row.data.customer && (
                        <p>
                          客户：{row.data.customer} · 场景：{row.data.scenario} · 分类：{row.data.category} ·
                          设备：{row.data.serial_number || '未提供'}
                        </p>
                      )}
                      {row.data.impact && <p>影响范围：{row.data.impact}</p>}
                      {row.data.resolution && <p>处理方案：{row.data.resolution}</p>}
                      {row.data.feedback_ids?.length > 0 && (
                        <p>
                          原始反馈：
                          {row.data.feedback_ids
                            .map((id) => items.value.find((x) => x.id === id)?.data.title || id.slice(0, 8))
                            .join('、')}
                        </p>
                      )}
                      {row.data.file_ids?.map((id) => (
                        <p key={id}>
                          <a href={'/api/product-files/' + id}>下载关联附件版本</a>
                        </p>
                      ))}
                      <p>
                        来源：{row.data.source} · 记录人：{row.author} ·{' '}
                        {row.created_at.slice(0, 16).replace('T', ' ')}
                      </p>
                      {row.data.version_id && (
                        <p>
                          关联版本：
                          {detail.value?.versions.find((v) => v.id === row.data.version_id)
                            ?.hardware_version || '待核对'}
                        </p>
                      )}
                      {canWrite.value && (
                        <button class="secondary" onClick={() => begin(row)}>
                          更新此记录
                        </button>
                      )}
                      {(row.history?.length || 0) > 0 && (
                        <details>
                          <summary>历史版本</summary>
                          {row.history?.map((old) => (
                            <p key={old.id}>
                              {old.created_at.slice(0, 16)} · {old.author} · {statusNames[old.data.status]} ·{' '}
                              {old.data.detail}
                            </p>
                          ))}
                        </details>
                      )}
                    </details>
                  ))}
              </article>
            </>
          )}
        </>
      );
    };
  },
});
export const SalesSummary = defineComponent({
  name: 'SalesSummary',
  inheritAttrs: false,
  props: ['pid', 'matches', 'roles', 'request', 'refresh'],
  setup(props) {
    const error = shallowRef('');
    return () => {
      return (
        <>
          <p>仅展示销售平台推送的商机匹配摘要及来源，不在此建立客户主档。</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {!props.matches.length && (
            <article>
              <p>当前项目尚无销售平台推送的商机摘要。</p>
            </article>
          )}
          {props.matches.map((row, i) => (
            <article key={row.external_customer_id || i}>
              <h3>{row.customer_name || row.external_customer_id || '商机摘要'}</h3>
              <p>
                {row.source_system} · {row.updated_at}
              </p>
              {row.reasons?.map((reason) => (
                <p key={reason}>{reason}</p>
              ))}
              {row.preferences?.length > 0 && <p>偏好：{row.preferences.join('；')}</p>}
              {row.source_url && (
                <a href={row.source_url} target="_blank" rel="noreferrer">
                  打开上游来源
                </a>
              )}
              {props.roles.some((role) => ['product', 'sales'].includes(role)) && (
                <div>
                  <button
                    onClick={async () => {
                      try {
                        await props.request('/projects/' + props.pid + '/match-decisions', {
                          external_customer_id: row.external_customer_id,
                          decision: 'followup',
                          reason: '跟进核对',
                        });
                        await props.refresh();
                      } catch (e) {
                        error.value = e.message;
                      }
                    }}
                  >
                    标记跟进
                  </button>
                  <button
                    class="secondary"
                    onClick={async () => {
                      try {
                        await props.request('/projects/' + props.pid + '/match-decisions', {
                          external_customer_id: row.external_customer_id,
                          decision: 'exclude',
                          reason: '人工排除',
                        });
                        await props.refresh();
                      } catch (e) {
                        error.value = e.message;
                      }
                    }}
                  >
                    排除匹配
                  </button>
                </div>
              )}
            </article>
          ))}
        </>
      );
    };
  },
});
export const ProductBaselinePicker = defineComponent({
  name: 'ProductBaselinePicker',
  inheritAttrs: false,
  props: ['pid', 'roles', 'request', 'refresh'],
  setup(props) {
    const products = shallowRef([]);
    const productId = shallowRef('');
    const versions = shallowRef([]);
    const versionId = shallowRef('');
    const reason = shallowRef('');
    const retained = shallowRef('');
    const changed = shallowRef('');
    const error = shallowRef('');
    onMounted(() => {
      watch(
        [() => props.pid],
        () => {
          props
            .request('/products')
            .then((next) => {
              products.value = next;
            })
            .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => productId.value],
        () => {
          if (productId.value)
            props
              .request('/products/' + productId.value)
              .then((x) => (versions.value = x.versions))
              .catch((e) => (error.value = e.message));
          else versions.value = [];
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      if (!props.roles.includes('product')) return null;
      return (
        <details>
          <summary>以公司已有产品或版本为设计基准</summary>
          <p>记录借鉴与改变的内容；历史版本及资料仍须人工核对。确认产品基调后进入需求拆解。</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await props.request('/projects/' + props.pid + '/reference-baselines', {
                  product_id: productId.value,
                  version_id: versionId.value,
                  reason: reason.value,
                  retained: retained.value,
                  changed: changed.value,
                });
                await props.refresh();
              } catch (ex) {
                error.value = ex.message;
              }
            }}
          >
            <label>
              参考产品
              <select
                required
                value={productId.value}
                onChange={(e) => {
                  productId.value = e.target.value;
                  versionId.value = '';
                }}
              >
                <option value="">请选择授权产品</option>
                {products.value.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} · {p.model}
                  </option>
                ))}
              </select>
            </label>
            <label>
              参考版本
              <select value={versionId.value} onChange={(e) => (versionId.value = e.target.value)}>
                <option value="">不指定历史版本</option>
                {versions.value.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.hardware_version || '—'} / {v.firmware_version || '—'} · {v.released_at || '待核对'}
                  </option>
                ))}
              </select>
            </label>
            <label>
              选择理由
              <textarea
                required
                minLength={2}
                value={reason.value}
                onInput={(e) => (reason.value = e.target.value)}
              />
            </label>
            <label>
              拟保留特性
              <textarea value={retained.value} onInput={(e) => (retained.value = e.target.value)} />
            </label>
            <label>
              拟改变特性
              <textarea value={changed.value} onInput={(e) => (changed.value = e.target.value)} />
            </label>
            <button>保存设计基准</button>
          </form>
        </details>
      );
    };
  },
});
export const MilestoneDecision = defineComponent({
  name: 'MilestoneDecision',
  inheritAttrs: false,
  props: ['pid', 'rows', 'roles', 'request', 'refresh', 'decision', 'stage', 'title', 'prd', 'onApproved'],
  setup(props) {
    const role = computed(() => ({
      scope_approval: ['product'],
      technical_feasibility: ['engineering'],
      prd_approval: ['product'],
      verification: ['engineering', 'test'],
      release_approval: ['product', 'release'],
      sales_ready: ['sales'],
      marketing_ready: ['marketing'],
      support_ready: ['support'],
    }));
    const timeline = shallowRef();
    const outputs = shallowRef([]);
    const reason = shallowRef('');
    const owner = shallowRef('');
    const error = shallowRef('');
    const busy = shallowRef(false);
    const history = computed(() =>
      (timeline.value?.stages || [])
        .filter((item) => item.stage === props.stage)
        .flatMap((item) => item.history || [])
        .filter((event) => event.decision === props.decision),
    );
    const design = computed(() =>
      ['scope_approval', 'technical_feasibility', 'prd_approval'].includes(props.decision),
    );
    const basis = computed(() => designDecision(props.rows, props.decision));
    const labels = {
      technical_feasibility: '确认技术可行',
      release_approval: '批准发布',
      scope_approval: '确认需求范围',
      verification: '确认验证通过',
      sales_ready: '确认销售资料就绪',
      marketing_ready: '确认市场资料就绪',
      support_ready: '确认售后资料就绪',
    };
    const reviewers = computed(() => timeline.value?.reviewers?.[props.decision] || []);
    const authorized = computed(
      () =>
        timeline.value &&
        (!reviewers.value.length || reviewers.value.includes(timeline.value.viewer)) &&
        (role.value[props.decision] || []).some((r) => props.roles.includes(r)),
    );
    const release = computed(() => props.decision === 'release_approval');
    const choices = computed(() =>
      currentEvidence(props.rows)
        .filter((r) => {
          if (release.value)
            return (
              r.id === timeline.value?.approved_prd_id ||
              (r.data.kind === 'release_review' && r.data.status === 'completed')
            );
          if (props.decision === 'verification') return r.kind === 'validation' && r.data.status === '通过';
          return (
            ['release_material', 'release_checklist', 'upload'].includes(r.kind) ||
            ['delivery_material', 'release_preparation', 'release_check'].includes(r.data.kind)
          );
        })
        .reverse(),
    );
    const latestReview = computed(() =>
      currentEvidence(props.rows)
        .filter((r) => r.data.kind === 'release_review')
        .at(-1),
    );
    const selectedOutputs = computed(() =>
      design.value
        ? basis.value.ids
        : release.value
          ? [timeline.value?.approved_prd_id, latestReview.value?.id].filter(Boolean)
          : outputs.value.filter((id) => choices.value.some((r) => r.id === id)),
    );
    const missing = computed(() => {
      if (release.value && latestReview.value?.data.status !== 'completed')
        return '请先完成上方发布评审并通过。';
      if (release.value && !timeline.value?.approved_prd_id) return '请先批准 PRD。';
      if (props.decision === 'technical_feasibility' && !basis.value.target) return '请先确认功能方案。';
      if (!design.value && !selectedOutputs.value.length)
        return choices.value.length ? '请选择本次审核依据。' : '暂无可审核的依据。';
      return '';
    });
    const expanded = shallowRef(false);
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows.length],
        () => {
          props
            .request('/projects/' + props.pid + '/timeline')
            .then((next) => {
              timeline.value = next;
              owner.value ||= next.viewer || '';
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
          <div class="flow-head">
            <h3>{props.title}</h3>
            <span class="badge">{history.value.length ? '已有批准记录' : '待确认'}</span>
          </div>
          {props.decision === 'technical_feasibility' && (
            <p>此处确认整体功能方案的技术可行性。单项评估由上方各负责人分别提交。</p>
          )}
          {release.value && <p>批准将关联最新评审与已批准的 PRD。正式发布需进入下一页操作。</p>}
          {!!reviewers.value.length && <p>指定审核人 · {reviewers.value.join('、')}</p>}
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {props.prd && (
            <p class="notice">
              批准对象为编辑区正文，保存后自动解析。<b>{props.prd.content.trim().length}</b> 字符 ·{' '}
              {props.prd.mode === 'demo' ? '演示模式' : '真实模型'}
            </p>
          )}
          {!!history.value.length && (
            <details>
              <summary>
                批准历史 · {history.value.length} · {history.value.at(-1).author}
              </summary>
              {history.value
                .slice()
                .reverse()
                .map((event) => (
                  <p key={event.id}>
                    {props.prd &&
                      props.rows
                        .filter((r) => r.kind === 'prd')
                        .map(
                          (r, i) =>
                            event.output_ids.includes(r.id) && (
                              <a key={r.id} href={'/api/projects/' + props.pid + '/prd/' + r.id + '/docx'}>
                                PRD v{i + 1}
                              </a>
                            ),
                        )}
                    {event.created_at.slice(0, 16)} · {event.author} · {event.owner} · {event.reason}
                    {event.can_delete_duplicate && (
                      <button class="danger" disabled={busy.value} onClick={async () => {
                        busy.value = true;
                        error.value = '';
                        try {
                          await props.request(`/projects/${props.pid}/stages/${event.id}`, undefined, 'DELETE');
                          timeline.value = await props.request('/projects/' + props.pid + '/timeline');
                          await props.refresh();
                        } catch (ex) {
                          error.value = ex.message;
                        } finally {
                          busy.value = false;
                        }
                      }}>删除重复审批</button>
                    )}
                  </p>
                ))}
            </details>
          )}
          {release.value && missing.value && !!history.value.length && <p class="notice">{missing.value}</p>}
          {authorized.value &&
            !(release.value && missing.value) &&
            !!history.value.length &&
            !expanded.value &&
            !props.prd && (
              <button class="secondary" onClick={() => (expanded.value = true)}>
                重新审核
              </button>
            )}
          {release.value && !!missing.value && !history.value.length && <p class="notice">{missing.value}</p>}
          {authorized.value &&
            !(release.value && missing.value) &&
            (!history.value.length || expanded.value || props.prd) && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  busy.value = true;
                  error.value = '';
                  try {
                    const result = await props.request('/projects/' + props.pid + '/stages', {
                      ...(props.prd ? { prd: props.prd } : {}),
                      stage: props.stage,
                      track: 'main',
                      status: 'completed',
                      owner: owner.value,
                      reason: reason.value,
                      decision: props.decision,
                      output_ids: selectedOutputs.value,
                    });
                    timeline.value = await props.request('/projects/' + props.pid + '/timeline');
                    await props.refresh();
                    if (result.duplicate) error.value = '相同依据已审批，已保留原审批记录。';
                    if (result.prd) {
                      props.onApproved(result.prd);
                      document.querySelector('.prd-analysis')?.scrollIntoView({ block: 'center' });
                    }
                    expanded.value = false;
                    outputs.value = [];
                    reason.value = '';
                  } catch (ex) {
                    error.value = ex.message;
                  } finally {
                    busy.value = false;
                  }
                }}
              >
                <label>
                  决定负责人
                  <input required value={owner.value} onInput={(e) => (owner.value = e.target.value)} />
                </label>
                <label>
                  结论与依据
                  <textarea
                    required
                    minLength={2}
                    value={reason.value}
                    onInput={(e) => (reason.value = e.target.value)}
                  />
                </label>
                <fieldset>
                  <legend>本次决策依据</legend>
                  {design.value ? (
                    <details>
                      <summary>
                        已确认需求 {basis.value.needs.length} 项 · 设计基准 {basis.value.baselines.length} 项
                      </summary>
                      {basis.value.needs.map((r) => (
                        <details key={r.id}>
                          <summary>{evidenceLabel(r)}</summary>
                          <p>{r.data.description}</p>
                          <p>目标版本：{r.data.target_version || '待明确'}</p>
                        </details>
                      ))}
                      {basis.value.baselines.map((r) => (
                        <details key={r.id}>
                          <summary>{evidenceNames[r.kind]}</summary>
                          <RecordContent row={r} records={props.rows} />
                        </details>
                      ))}
                    </details>
                  ) : release.value ? (
                    <p>
                      {choices.value
                        .filter((r) => selectedOutputs.value.includes(r.id))
                        .map((r) => evidenceLabel(r) + ' · ' + r.created_at.slice(0, 10))
                        .join(' / ')}
                    </p>
                  ) : (
                    choices.value.map((row) => (
                      <label key={row.id} class="check">
                        <input
                          type="checkbox"
                          checked={outputs.value.includes(row.id)}
                          onInput={(e) =>
                            (outputs.value = e.target.checked
                              ? [...outputs.value, row.id]
                              : outputs.value.filter((id) => id !== row.id))
                          }
                        />
                        {evidenceLabel(row)} ·{' '}
                        {row.data.software_version || (row.data.status && statusNames[row.data.status])} ·{' '}
                        {row.author} · {row.created_at.slice(0, 16)}
                      </label>
                    ))
                  )}
                </fieldset>
                {design.value && props.decision === 'technical_feasibility' && basis.value.target && (
                  <details>
                    <summary>本次评审方案：{evidenceLabel(basis.value.target)}</summary>
                    <RecordContent row={basis.value.target} records={props.rows} />
                  </details>
                )}
                {missing.value && <p class="notice">{missing.value}</p>}
                <button
                  disabled={
                    busy.value ||
                    !!missing.value ||
                    (props.prd
                      ? !props.prd.content.trim()
                      : !selectedOutputs.value.length ||
                        (design.value && props.decision !== 'scope_approval' && !basis.value.target))
                  }
                >
                  {props.prd ? '保存并批准 PRD，生成研发草案' : labels[props.decision] || '确认通过'}
                </button>
              </form>
            )}
        </article>
      );
    };
  },
});
export const ReleasePanel = defineComponent({
  name: 'ReleasePanel',
  inheritAttrs: false,
  props: ['pid', 'rows', 'roles', 'isOwner', 'request', 'line', 'availableTabs', 'onNavigate'],
  setup(props) {
    const timeline = shallowRef();
    const hardware = shallowRef('');
    const firmware = shallowRef('');
    const structure = shallowRef('');
    const scope = shallowRef('');
    const market = shallowRef('');
    const planned = shallowRef('');
    const date = shallowRef('');
    const change = shallowRef('');
    const files = shallowRef([]);
    const error = shallowRef('');
    const busy = shallowRef(false);
    async function load() {
      timeline.value = await props.request('/projects/' + props.pid + '/timeline');
    }
    const uploads = computed(() => [
      ...props.rows.filter((row) => row.kind === 'upload_file' && row.data.file?.id),
      ...props.rows
        .filter((row) => row.kind === 'release_material')
        .map((row) => ({
          ...row,
          data: {
            ...row.data,
            file: {
              id: row.data.file_id,
              name: row.data.filename + ' · v' + row.data.version,
            },
          },
        })),
    ]);
    const currentRows = computed(() => current(props.rows.filter((row) => row.kind === 'work_item')));
    const latest = (kind) => currentRows.value.filter((r) => r.data.kind === kind).at(-1);
    const checks = computed(() => {
      const approval = timeline.value?.stages
        .flatMap((s) => s.history)
        .filter((r) => r.decision === 'release_approval')
        .at(-1);
      const review = latest('release_review');
      const currentReview =
        review?.data.status === 'completed' &&
        review.data.result_id === latest('test_conclusion')?.id &&
        !(latest('release_check')?.created_at > review.created_at);
      return [
        [44, '测试结论', latest('test_conclusion')?.data.status === 'completed'],
        [45, '发布检查', latest('release_check')?.data.status === 'completed'],
        [23, '发布评审', currentReview],
        [
          23,
          '产品发布批准',
          currentReview &&
            approval?.output_ids.includes(timeline.value?.approved_prd_id) &&
            (!props.rows.some(
              (r) => r.data.kind === 'release_review' && approval.output_ids.includes(r.id),
            ) ||
              approval.output_ids.includes(review.id)),
        ],
      ];
    });
    const canPublish = computed(
      () =>
        (props.isOwner || props.roles.includes('release')) &&
        (!timeline.value?.reviewers?.formal_release?.length ||
          timeline.value.reviewers.formal_release.includes(timeline.value.viewer)),
    );
    onMounted(() => {
      watch(
        [() => props.pid],
        () => {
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
        <>
          <p>
            资料齐备、测试结论、发布评审与正式发布分别记录。实际发布时间及最终文件版本将固定在产品版本快照中。
          </p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <article>
            <h3>发布条件</h3>
            {checks.value.map(([id, title, ok]) => (
              <div class="flow-head" key={title}>
                <p>
                  <span class="badge">{ok ? '已完成' : '待处理'}</span> {title}
                </p>
                {!ok && props.availableTabs?.includes(id) && (
                  <button class="secondary" onClick={() => props.onNavigate(id)}>
                    前往{title}
                  </button>
                )}
              </div>
            ))}
            {!!timeline.value?.reviewers?.formal_release?.length && (
              <p>指定发布人 · {timeline.value.reviewers.formal_release.join('、')}</p>
            )}
          </article>
          {timeline.value?.releases?.length > 0 && (
            <article>
              <h3>发布历史</h3>
              {timeline.value.releases.map((v) => (
                <p key={v.id}>
                  {v.kind === 'demo' && '模拟发布 · '}
                  {v.released_at} · {v.release_scope || '历史范围待核对'} · 硬件 {v.hardware_version || '—'} /
                  固件 {v.firmware_version || '—'} / 结构 {v.structure_version || '—'} · {v.change_note}
                </p>
              ))}
            </article>
          )}
          {canPublish.value && (
            <article>
              <h3>创建正式发布版本</h3>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  busy.value = true;
                  error.value = '';
                  try {
                    await props.request('/projects/' + props.pid + '/release', {
                      hardware_version: hardware.value,
                      firmware_version: firmware.value,
                      structure_version: structure.value,
                      release_scope: scope.value,
                      target_market: market.value,
                      plan_release_at: planned.value,
                      released_at: date.value,
                      final_file_ids: files.value,
                      previous_id: timeline.value?.releases?.at(-1)?.id || '',
                      change_note: change.value,
                    });
                    await load();
                    hardware.value = '';
                    firmware.value = '';
                    structure.value = '';
                    change.value = '';
                    files.value = [];
                  } catch (ex) {
                    error.value = ex.message;
                  } finally {
                    busy.value = false;
                  }
                }}
              >
                <label>
                  {props.line === 'PBX' ? '复用硬件版本（按需填写）' : '硬件版本'}
                  <input
                    required={props.line !== 'PBX'}
                    value={hardware.value}
                    onInput={(e) => (hardware.value = e.target.value)}
                  />
                </label>
                <label>
                  {props.line === 'PBX' ? '软件发布版本' : '软件／固件版本'}
                  <input required value={firmware.value} onInput={(e) => (firmware.value = e.target.value)} />
                </label>
                <label>
                  {props.line === 'PBX' ? '结构版本（变更时填写）' : '结构版本'}
                  <input
                    required={props.line !== 'PBX'}
                    value={structure.value}
                    onInput={(e) => (structure.value = e.target.value)}
                  />
                </label>
                <label>
                  发布范围
                  <select required value={scope.value} onChange={(e) => (scope.value = e.target.value)}>
                    <option value="">请选择</option>
                    <option value="internal">对内</option>
                    <option value="external">对外</option>
                  </select>
                </label>
                <label>
                  目标市场
                  <input value={market.value} onInput={(e) => (market.value = e.target.value)} />
                </label>
                <div class="grid">
                  <label>
                    计划发布时间
                    <input
                      type="date"
                      value={planned.value}
                      onInput={(e) => (planned.value = e.target.value)}
                    />
                  </label>
                  <label>
                    实际发布日期
                    <input
                      required
                      type="date"
                      value={date.value}
                      onInput={(e) => (date.value = e.target.value)}
                    />
                  </label>
                </div>
                <fieldset>
                  <legend>锁定最终交付资料版本</legend>
                  {uploads.value.map((row) => (
                    <label class="check" key={row.data.file.id}>
                      <input
                        type="checkbox"
                        checked={files.value.includes(row.data.file.id)}
                        onInput={(e) =>
                          (files.value = e.target.checked
                            ? [...files.value, row.data.file.id]
                            : files.value.filter((id) => id !== row.data.file.id))
                        }
                      />
                      {row.data.file.name || row.data.name || row.id.slice(0, 8)}
                    </label>
                  ))}
                </fieldset>
                <label>
                  版本说明与变更内容
                  <textarea
                    required
                    minLength={2}
                    value={change.value}
                    onInput={(e) => (change.value = e.target.value)}
                  />
                </label>
                <button disabled={busy.value || !files.value.length || checks.value.some((c) => !c[2])}>
                  正式发布
                </button>
              </form>
            </article>
          )}
        </>
      );
    };
  },
});
export const ValidationForm = defineComponent({
  name: 'ValidationForm',
  inheritAttrs: false,
  props: ['pid', 'rows', 'roles', 'request', 'refresh'],
  setup(props) {
    const target = shallowRef('');
    const result = shallowRef('');
    const status = shallowRef('待验证');
    const error = shallowRef('');
    const targets = computed(() =>
      props.rows
        .filter(
          (row) => (row.kind === 'work_item' && row.data.kind === 'test_result') || row.kind === 'upload',
        )
        .slice(-40),
    );
    return () => {
      return (
        <article>
          <h3>验证结论</h3>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {props.rows
            .filter((row) => row.kind === 'validation')
            .map((row) => (
              <p key={row.id}>
                {row.created_at.slice(0, 16)} · {row.author} · {row.data.status} · {row.data.result}
              </p>
            ))}
          {props.roles.some((role) => ['engineering', 'support', 'test'].includes(role)) && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await props.request('/projects/' + props.pid + '/validations', {
                    target_id: target.value,
                    result: result.value,
                    status: status.value,
                  });
                  await props.refresh();
                  result.value = '';
                } catch (ex) {
                  error.value = ex.message;
                }
              }}
            >
              <label>
                关联测试结果或设计文件
                <select required value={target.value} onChange={(e) => (target.value = e.target.value)}>
                  <option value="">请选择产出物</option>
                  {targets.value.map((row) => (
                    <option key={row.id} value={row.id}>
                      {row.data.title || row.data.name || row.id.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                验证结果
                <textarea
                  required
                  minLength={2}
                  value={result.value}
                  onInput={(e) => (result.value = e.target.value)}
                />
              </label>
              <label>
                结论
                <select value={status.value} onChange={(e) => (status.value = e.target.value)}>
                  <option value="待验证">待验证</option>
                  <option value="通过">通过</option>
                  <option value="失败">失败</option>
                </select>
              </label>
              <button>保存验证结果</button>
            </form>
          )}
        </article>
      );
    };
  },
});
export const WorkQueue = defineComponent({
  name: 'WorkQueue',
  inheritAttrs: false,
  props: ['pid', 'rows', 'name', 'request'],
  setup(props) {
    const timeline = shallowRef();
    const active = computed(() =>
      current(props.rows.filter((r) => r.kind === 'work_item' && r.data.kind !== 'prototype_integration')),
    );
    const mine = computed(() =>
      active.value.filter(
        (r) =>
          r.data.owner === props.name &&
          ['open', 'in_progress', 'blocked', 'pending_review'].includes(r.data.status),
      ),
    );
    const pending = computed(() => [
      ...active.value.filter((r) => r.data.status === 'pending_review'),
      ...(timeline.value?.stages || []).filter((r) => r.status === 'pending_review'),
    ]);
    const today = computed(() => new Date().toISOString().slice(0, 10));
    const blocked = computed(() => [
      ...active.value.filter(
        (r) =>
          r.data.status === 'blocked' ||
          (r.data.due_date &&
            r.data.due_date < today.value &&
            !['completed', 'closed'].includes(r.data.status)),
      ),
      ...(timeline.value?.stages || []).filter(
        (r) =>
          r.status === 'blocked' ||
          (r.plan_end && r.plan_end < today.value && !['completed', 'not_started'].includes(r.status)),
      ),
    ]);
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows.length],
        () => {
          props
            .request('/projects/' + props.pid + '/timeline')
            .then((next) => {
              timeline.value = next;
            })
            .catch(() => {});
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      return (
        <div class="work-queue">
          <article>
            <h3>
              我的待办 <b>{mine.value.length}</b>
            </h3>
            {mine.value.map((r) => (
              <p key={r.id}>
                {r.data.title} · {statusNames[r.data.status]}
              </p>
            ))}
          </article>
          <article>
            <h3>
              待审核事项 <b>{pending.value.length}</b>
            </h3>
            {pending.value.map((r, i) => (
              <p key={r.id || i}>
                {r.data?.title || r.stage} · {r.data?.owner || r.owner}
              </p>
            ))}
          </article>
          <article>
            <h3>
              延期与阻塞 <b>{blocked.value.length}</b>
            </h3>
            {blocked.value.map((r, i) => (
              <p key={r.id || i}>
                {r.data?.title || r.stage} · {r.data?.due_date || r.plan_end || '待处理'}
              </p>
            ))}
          </article>
          <article>
            <h3>交付与近期发布</h3>
            <p>
              文件已上传：{props.rows.filter((r) => r.kind === 'upload').length} · 文件评审通过：
              {props.rows.filter((r) => r.kind === 'review' && r.data.conclusion === '通过').length}
            </p>
            <p>
              测试结论：
              {
                active.value.filter((r) => r.data.kind === 'test_conclusion' && r.data.status === 'completed')
                  .length
              }{' '}
              · 发布评审：
              {
                active.value.filter((r) => r.data.kind === 'release_review' && r.data.status === 'completed')
                  .length
              }
            </p>
            {(timeline.value?.releases || [])
              .slice(-3)
              .reverse()
              .map((v) => (
                <p key={v.id}>
                  {v.kind === 'demo' ? '模拟发布' : '实际发布'} {v.released_at} · {v.hardware_version || '—'}{' '}
                  / {v.firmware_version || '—'} / {v.structure_version || '—'}
                </p>
              ))}
          </article>
        </div>
      );
    };
  },
});
