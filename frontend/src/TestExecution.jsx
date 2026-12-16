import { shallowRef, computed, watch, onMounted, defineComponent } from 'vue';
import FilePicker from './FilePicker.vue';
import { HandoffDetails } from './TestHandoff';
import { ClipboardCheck, FileSpreadsheet, Send, UploadCloud } from 'lucide-vue-next';
const statusNames = {
  passed: '通过',
  failed: '失败',
  pending: '待审核',
  blocked: '阻塞',
  not_run: '未执行',
};
export const TestRuns = defineComponent({
  name: 'TestRuns',
  inheritAttrs: false,
  props: ['pid', 'roles', 'mode', 'rows', 'request', 'refresh', 'onIssues', 'line'],
  setup(props) {
    const context = shallowRef();
    const runs = shallowRef([]);
    const contextError = shallowRef('');
    const error = shallowRef('');
    const busy = shallowRef(false);
    const progress = shallowRef('');
    const canWrite = computed(() => props.roles.includes('test'));
    async function load() {
      runs.value = await props.request(`/projects/${props.pid}/test-runs`);
      try {
        context.value = await props.request(`/projects/${props.pid}/test-runs/context`);
        contextError.value = '';
      } catch (e) {
        context.value = undefined;
        contextError.value = e.message;
      }
    }
    async function run(fn) {
      busy.value = true;
      error.value = '';
      progress.value = '';
      try {
        let result = await fn();
        if (result?.job_id) {
          progress.value = '已发送，正在等待测试平台返回 Excel';
          let completed = false;
          for (let i = 0; i < 240; i++) {
            await new Promise((resolve) => setTimeout(resolve, 1000));
            const job = await props.request('/jobs/' + result.job_id);
            if (job.status === 'failed') throw new Error(job.error);
            if (job.status === 'completed') {
              result = job.result;
              completed = true;
              break;
            }
          }
          if (!completed) throw new Error('测试仍在后台运行，请稍后刷新查看结果');
        }
        await props.refresh();
        await load();
        progress.value = '';
        return result;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    async function upload(runId, file) {
      const body = new FormData();
      body.append('file', file);
      await run(() => props.request(`/projects/${props.pid}/test-runs/${runId}/results`, body));
    }
    const legacy = computed(() =>
      props.rows.filter(
        (row) =>
          row.kind === 'work_item' &&
          ['test_plan', 'test_case', 'test_result'].includes(row.data.kind) &&
          row.data.provenance !== 'external_excel' &&
          !row.data.run_id,
      ),
    );
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows.length],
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
        <section class="test-execution">
          <div class="directory-top">
            <div>
              <span class="eyebrow">PRODUCT TESTING</span>
              <h2>{props.line === 'PBX' ? '软件测试任务与结果' : '测试任务与结果'}</h2>
              <p>
                {props.line === 'PBX'
                  ? '冻结软件范围、构建版本、部署环境和功能点，验证权限、接口、兼容性及升级回滚；全部测试点通过才判通过。'
                  : '按单个产品冻结设备信息、功能点和测试流程，发送后读取 Excel；全部测试点通过才判本轮通过。'}
              </p>
            </div>
          </div>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {progress.value && (
            <p class="notice" role="status">
              {progress.value}
            </p>
          )}
          <article class="test-device">
            <div class="section-top">
              <h3>本轮测试输入</h3>
              <span class="badge">单产品</span>
            </div>
            {context.value ? (
              <>
                <p>
                  <b>{context.value.device.name}</b> · {context.value.device.model || '型号待补充'} ·{' '}
                  {context.value.device.line}
                </p>
                <p>产品方向：{context.value.device.project_direction || '待补充'}</p>
                {context.value.device.handoff ? (
                  <HandoffDetails data={context.value.device.handoff} />
                ) : (
                  <p class="notice">请在测试移交登记交付版本与已知问题。</p>
                )}
                <p>
                  方案版本：{context.value.proposal_id.slice(0, 8)} · {context.value.features.length} 个 AI 功能点
                </p>
                <div class="test-feature-list">
                  {context.value.features.map((feature) => (
                    <span key={feature.index}>
                      {feature.index + 1}. {feature.name}
                    </span>
                  ))}
                </div>
                {canWrite.value && (
                  <div class="toolbar">
                    <button
                      disabled={busy.value}
                      onClick={() =>
                        run(() =>
                          props.request(`/projects/${props.pid}/test-runs`, {
                            mode: props.mode,
                          }),
                        )
                      }
                    >
                      <ClipboardCheck size={17} />
                      自动规划并保存测试流程
                    </button>
                    <small>
                      {props.mode === 'demo'
                        ? '当前为演示规划；正式发送前请切换真实模式并核对测试点。'
                        : '模型规划后由测试人员核对，再发送。'}
                    </small>
                  </div>
                )}
              </>
            ) : (
              <p class="notice">
                {contextError.value || '正在读取产品与功能方案。'}
                {!contextError.value && '请先确认完整功能方案。'}
              </p>
            )}
          </article>
          <article>
            <h3>测试任务记录</h3>
            {!runs.value.length && <p>尚无测试任务。先确认功能方案，再生成一次完整测试流程。</p>}
            {runs.value.map((run) => (
              <details class="test-run" key={run.id} open={run === runs.value[0]}>
                <summary>
                  <span>
                    <b>
                      {run.data.device.name} · {run.data.device.model || '型号待补充'}
                    </b>
                    <small>
                      {run.created_at.slice(0, 16).replace('T', ' ')} · {run.data.points.length} 个测试点 · 方案{' '}
                      {run.data.proposal_id.slice(0, 8)}
                    </small>
                  </span>
                  <span
                    class={
                      'badge ' +
                      (run.result?.data.status === 'failed'
                        ? 'test-failed'
                        : run.result?.data.status === 'passed'
                          ? 'test-passed'
                          : '')
                    }
                  >
                    {run.result ? statusNames[run.result.data.status] : '待执行'}
                  </span>
                </summary>
                <p>产品信息与功能方案已冻结在本次任务中；新方案或复测请创建新任务。</p>
                {(run.data.device.handoff || run.data.device.prototype) && (
                  <HandoffDetails data={run.data.device.handoff || run.data.device.prototype} />
                )}
                {run.result && (
                  <div class="test-result-summary">
                    <strong>Excel 判定：{statusNames[run.result.data.status]}</strong>
                    <span>
                      通过 {run.result.data.counts.passed} / {run.result.data.total} · 失败{' '}
                      {run.result.data.counts.failed} · 待审核 {run.result.data.counts.pending} · 未执行{' '}
                      {run.result.data.counts.not_run}
                    </span>
                    <a href={'/api/files/' + run.result.data.file_id}>
                      <FileSpreadsheet size={16} />
                      下载原始 Excel
                    </a>
                    {!!run.result.data.issue_ids.length && props.onIssues && (
                      <button class="secondary" onClick={props.onIssues}>
                        查看 {run.result.data.issue_ids.length} 个自动识别的问题
                      </button>
                    )}
                  </div>
                )}
                <div class="test-point-table">
                  <div class="test-point-header">
                    <span>序号 / 功能点</span>
                    <span>测试步骤与预期</span>
                    <span>结果</span>
                  </div>
                  {run.data.points.map((point) => (
                    <div class="test-point-row" key={point.id}>
                      <div>
                        <b>
                          {point.number}. {point.title}
                        </b>
                        <small>
                          {point.id} · 功能点 {point.feature_index + 1}
                        </small>
                      </div>
                      <div>
                        <p>{point.steps}</p>
                        <small>预期：{point.expected}</small>
                      </div>
                      <span class="badge">
                        {statusNames[
                          props.rows.find(
                            (row) =>
                              row.kind === 'work_item' &&
                              row.data.kind === 'test_result' &&
                              row.data.run_id === run.id &&
                              row.data.point_id === point.id,
                          )?.data.raw_outcome
                        ] ||
                          props.rows.find(
                            (row) =>
                              row.kind === 'work_item' &&
                              row.data.kind === 'test_result' &&
                              row.data.run_id === run.id &&
                              row.data.point_id === point.id,
                          )?.data.raw_outcome ||
                          '待返回'}
                      </span>
                    </div>
                  ))}
                </div>
                {canWrite.value && !run.result && (
                  <div class="test-actions">
                    <button
                      disabled={busy.value || !context.value?.configured || run.data.mode !== 'live'}
                      onClick={() => runSend(run.id)}
                    >
                      <Send size={16} />
                      发送到测试平台并读取 Excel
                    </button>
                    {run.data.mode !== 'live' && <span class="notice">演示测试流程不能发送到真实平台。</span>}
                    {!context.value?.configured && (
                      <span class="notice">尚未配置测试平台接口；可导入平台返回的 XLSX。</span>
                    )}
                    <label class="upload">
                      <UploadCloud size={16} />
                      手动导入返回的 Excel
                      <FilePicker
                        maxMB={15}
                        accept=".xlsx"
                        disabled={busy.value}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) void upload(run.id, file);
                          e.currentTarget.value = '';
                        }}
                      />
                    </label>
                  </div>
                )}
              </details>
            ))}
          </article>
          {!!legacy.value.length && (
            <details class="test-legacy">
              <summary>原有测试计划、用例与结果 · {legacy.value.length} 条</summary>
              {legacy.value
                .slice()
                .reverse()
                .map((row) => (
                  <details key={row.id}>
                    <summary>
                      {row.created_at.slice(0, 16)} · {row.data.kind} · {row.data.title} ·{' '}
                      {row.data.outcome || row.data.status}
                    </summary>
                    <p>{row.data.detail}</p>
                    {row.data.steps && <p>步骤：{row.data.steps}</p>}
                    {row.data.expected && <p>预期：{row.data.expected}</p>}
                    {row.data.source && <p>来源：{row.data.source}</p>}
                    <p>记录人：{row.author || '待核对'}</p>
                  </details>
                ))}
            </details>
          )}
        </section>
      );
      function runSend(id) {
        void run(() => props.request(`/projects/${props.pid}/test-runs/${id}/send`, {}));
      }
    };
  },
});
export const PilotUploads = defineComponent({
  name: 'PilotUploads',
  inheritAttrs: false,
  props: ['pid', 'roles', 'rows', 'request', 'refresh'],
  setup(props) {
    const runs = shallowRef([]);
    const customer = shallowRef('');
    const scenario = shallowRef('');
    const summary = shallowRef('');
    const runId = shallowRef('');
    const file = shallowRef();
    const busy = shallowRef(false);
    const error = shallowRef('');
    const pilots = computed(() =>
      props.rows
        .filter((row) => row.kind === 'work_item' && row.data.kind === 'pilot')
        .slice()
        .reverse(),
    );
    async function upload(event) {
      event.preventDefault();
      if (!file.value) return;
      busy.value = true;
      error.value = '';
      try {
        const body = new FormData();
        body.append('file', file.value);
        body.append('customer', customer.value);
        body.append('scenario', scenario.value);
        body.append('summary', summary.value);
        body.append('run_id', runId.value);
        await props.request(`/projects/${props.pid}/pilots/upload`, body);
        await props.refresh();
        customer.value = '';
        scenario.value = '';
        summary.value = '';
        file.value = undefined;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    onMounted(() => {
      watch(
        [() => props.pid, () => props.rows.length],
        () => {
          props
            .request(`/projects/${props.pid}/test-runs`)
            .then((next) => {
              runs.value = next;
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
        <section>
          <div class="directory-top">
            <div>
              <span class="eyebrow">CUSTOMER PILOT</span>
              <h2>客户试点及反馈</h2>
              <p>由测试人员上传客户试点文件，登记客户、场景与反馈摘要；原件和关联测试任务保留在项目中。</p>
            </div>
          </div>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {props.roles.includes('test') && (
            <article>
              <h3>上传客户试点反馈</h3>
              <form onSubmit={upload}>
                <div class="grid">
                  <label>
                    客户名称
                    <input
                      required
                      minLength={2}
                      value={customer.value}
                      onInput={(e) => (customer.value = e.target.value)}
                    />
                  </label>
                  <label>
                    关联测试任务
                    <select value={runId.value} onChange={(e) => (runId.value = e.target.value)}>
                      <option value="">不关联</option>
                      {runs.value.map((run) => (
                        <option key={run.id} value={run.id}>
                          {run.data.device.name} · {run.created_at.slice(0, 16)}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <label>
                  试点场景
                  <textarea
                    required
                    minLength={2}
                    value={scenario.value}
                    onInput={(e) => (scenario.value = e.target.value)}
                  />
                </label>
                <label>
                  客户反馈摘要
                  <textarea
                    required
                    minLength={2}
                    value={summary.value}
                    onInput={(e) => (summary.value = e.target.value)}
                  />
                </label>
                <label>
                  试点附件
                  <FilePicker
                    manual
                    selected={file.value}
                    disabled={busy.value}
                    aria-label="试点附件"
                    accept=".xlsx,.pdf,.docx,.txt,.md,.csv,.png,.jpg,.jpeg"
                    required
                    onChange={(e) => (file.value = e.target.files?.[0])}
                  />
                </label>
                <button disabled={busy.value || !file.value}>上传并登记</button>
              </form>
            </article>
          )}
          <article>
            <h3>客户试点记录</h3>
            {!pilots.value.length && <p>尚无客户试点反馈。</p>}
            {pilots.value.map((row) => (
              <details key={row.id}>
                <summary>
                  {row.data.title} · {row.created_at.slice(0, 16)}
                </summary>
                <p>场景：{row.data.scope}</p>
                <p>反馈：{row.data.detail}</p>
                <p>
                  上传人：{row.author} · 状态：{row.data.status}
                </p>
                {row.data.file_id && <a href={'/api/files/' + row.data.file_id}>下载试点原件</a>}
              </details>
            ))}
          </article>
        </section>
      );
    };
  },
});
