import { shallowRef, computed, watch, onMounted, defineComponent } from 'vue';
const profileFields = {
  user_roles: '用户角色与权限边界',
  deployment: '部署方式与运行环境',
  compatibility: '浏览器、操作系统与终端兼容性',
  integrations: 'API / SIP 与第三方集成',
  hardware_baseline: '复用硬件平台及版本／硬件变更范围',
  upgrade_rollback: '升级、数据迁移与回滚策略',
};
const screenFields = {
  title: '页面或功能名称',
  user_flow: '用户流程与操作路径',
  states: '页面状态、空状态与异常处理',
  permissions: '页面和操作权限',
  api_contract: '接口契约与前后端分工',
  acceptance: '验收标准',
};
const clients = {
  web: 'Web 管理界面',
  ios: 'iOS App',
  android: 'Android App',
  desktop: '桌面客户端',
  server: '服务端',
};
const SoftwareDesign = defineComponent({
  name: 'SoftwareDesign',
  inheritAttrs: false,
  props: ['pid', 'view', 'roles', 'rows', 'request', 'refresh'],
  setup(props) {
    const data = shallowRef();
    const editing = shallowRef();
    const busy = shallowRef(false);
    const error = shallowRef('');
    const root = computed(() => `/projects/${props.pid}/software-design`);
    async function load() {
      data.value = await props.request(root.value);
    }
    const current = computed(() => (props.view === 'profile' ? data.value?.software_profile : editing.value));
    const d = computed(() => current.value?.data || {});
    const canWrite = computed(() =>
      props.view === 'profile'
        ? props.roles.includes('product')
        : props.roles.some((r) => ['product', 'engineering'].includes(r)),
    );
    async function save(e) {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      busy.value = true;
      error.value = '';
      try {
        const values = Object.fromEntries(f);
        const b = {
          ...values,
          previous_id: current.value?.id || '',
          ...(props.view === 'profile'
            ? {
                clients: f.getAll('clients'),
              }
            : {
                need_ids: f.getAll('need_ids'),
              }),
        };
        await props.request(root.value + '/' + (props.view === 'profile' ? 'profile' : 'screens'), b);
        editing.value = undefined;
        await load();
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    const replaced = computed(
      () => new Set(props.rows.filter((r) => r.kind === 'need').map((r) => r.data.supersedes)),
    );
    onMounted(() => {
      watch(
        [() => props.pid, () => props.view, () => props.rows.length],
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
        <section>
          <article>
            <h2>{props.view === 'profile' ? 'PBX 软件范围与硬件复用' : 'PBX 界面与用户流程'}</h2>
            <p>
              以 Web、App 和服务端软件为主，硬件默认复用。保存变更会进入需求待确认流程，后续方案、PRD
              和测试须基于最新需求。
            </p>
            {error.value && (
              <p class="error" role="alert">
                {error.value}
              </p>
            )}
            {canWrite.value && (
              <form key={current.value?.id || props.view} onSubmit={save}>
                {props.view === 'profile' ? (
                  <>
                    <fieldset>
                      <legend>软件交付端</legend>
                      {Object.entries(clients).map(([key, label]) => (
                        <label class="check" key={key}>
                          <input
                            type="checkbox"
                            name="clients"
                            value={key}
                            defaultChecked={(d.value.clients || ['web', 'server']).includes(key)}
                          />
                          {label}
                        </label>
                      ))}
                    </fieldset>
                    <label>
                      硬件策略
                      <select
                        name="hardware_strategy"
                        onVnodeMounted={(vnode) => (vnode.el.value = d.value.hardware_strategy || 'reuse')}
                      >
                        <option value="reuse">复用已有硬件与结构</option>
                        <option value="change">本次涉及硬件变更</option>
                      </select>
                    </label>
                  </>
                ) : (
                  <>
                    <label>
                      所属软件端
                      <select name="client" onVnodeMounted={(vnode) => (vnode.el.value = d.value.client || 'web')}>
                        {Object.entries(clients).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </label>
                    <fieldset>
                      <legend>关联需求</legend>
                      {props.rows
                        .filter((r) => r.kind === 'need' && !replaced.value.has(r.id))
                        .map((r) => (
                          <label class="check" key={r.id}>
                            <input
                              type="checkbox"
                              name="need_ids"
                              value={r.id}
                              defaultChecked={(d.value.need_ids || []).includes(r.id)}
                            />
                            {r.data.title}
                          </label>
                        ))}
                    </fieldset>
                    <label>
                      设计状态
                      <select name="status" onVnodeMounted={(vnode) => (vnode.el.value = 'draft')}>
                        <option value="draft">草稿</option>
                        {props.roles.includes('product') && <option value="confirmed">产品经理已确认</option>}
                      </select>
                    </label>
                  </>
                )}
                {Object.entries(props.view === 'profile' ? profileFields : screenFields).map(([key, label]) => (
                  <label key={key}>
                    {label}
                    <textarea
                      name={key}
                      required={key !== 'integrations'}
                      minLength={key === 'integrations' ? 0 : 2}
                      defaultValue={d.value[key] || ''}
                    />
                  </label>
                ))}
                <button disabled={busy.value}>保存软件设计版本</button>
                {editing.value && (
                  <button type="button" class="secondary" onClick={() => (editing.value = undefined)}>
                    取消更新
                  </button>
                )}
              </form>
            )}
          </article>
          {(props.view === 'profile' ? data.value?.history || [] : data.value?.software_screens || [])
            .slice()
            .reverse()
            .map((r) => (
              <details key={r.id}>
                <summary>
                  {r.data.title || '软件范围'} · {r.created_at.slice(0, 16)} · {r.author}
                </summary>
                {Object.entries(props.view === 'profile' ? profileFields : screenFields).map(([key, label]) => (
                  <p key={key}>
                    <b>{label}：</b>
                    {r.data[key] || '待补充'}
                  </p>
                ))}
                {props.view === 'screens' && canWrite.value && (
                  <button onClick={() => (editing.value = r)}>修订此设计</button>
                )}
              </details>
            ))}
          <p>界面原型、设计稿、接口说明可在“软件设计文件与评审”上传，按版本关联需求、功能方案和 PRD。</p>
        </section>
      );
    };
  },
});
export default SoftwareDesign;
