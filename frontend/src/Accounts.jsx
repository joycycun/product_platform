import { shallowRef, watch, onMounted, defineComponent } from 'vue';
const roleNames = {
  product: '产品',
  sales: '销售',
  marketing: '市场',
  engineering: '研发',
  support: '技术支持／售后',
  test: '测试',
  release: '发布',
  contractor: '结构外包',
};
const Accounts = defineComponent({
  name: 'Accounts',
  inheritAttrs: false,
  props: ['request', 'currentUserId', 'onSessionRevoked'],
  setup(props) {
    const accounts = shallowRef([]);
    const projects = shallowRef([]);
    const products = shallowRef([]);
    const unclassified = shallowRef([]);
    const id = shallowRef('');
    const name = shallowRef('');
    const password = shallowRef('');
    const roles = shallowRef(['sales']);
    const lines = shallowRef([]);
    const projectIds = shallowRef([]);
    const productIds = shallowRef([]);
    const active = shallowRef(true);
    const busy = shallowRef(false);
    const error = shallowRef('');
    const notice = shallowRef('');
    const classifications = shallowRef({});
    const approverProject = shallowRef('');
    const approverDecision = shallowRef('formal_release');
    const approverMap = shallowRef({});
    const approverIds = shallowRef([]);
    async function load() {
      const result = await props.request('/admin/accounts');
      accounts.value = result.accounts;
      projects.value = result.projects;
      products.value = result.products || [];
      unclassified.value = result.unclassified_projects || [];
    }
    function reset() {
      id.value = '';
      name.value = '';
      password.value = '';
      roles.value = ['sales'];
      lines.value = [];
      projectIds.value = [];
      productIds.value = [];
      active.value = true;
    }
    function edit(a) {
      id.value = a.id;
      name.value = a.name;
      password.value = '';
      roles.value = a.roles?.length ? a.roles : [a.role].filter((x) => x !== 'admin');
      lines.value = a.product_lines || [];
      projectIds.value = a.project_ids || [];
      productIds.value = a.product_ids || [];
      active.value = Boolean(a.active);
      error.value = '';
      notice.value = '';
    }
    function toggle(value, list, set) {
      set(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
    }
    async function save(e) {
      e.preventDefault();
      busy.value = true;
      error.value = '';
      notice.value = '';
      try {
        if (!roles.value.length) throw Error('请至少选择一个业务角色');
        await props.request('/admin/accounts' + (id.value ? '/' + id.value : ''), {
          ...(!id.value
            ? {
                name: name.value,
              }
            : {}),
          role: roles.value[0],
          roles: roles.value,
          product_lines: lines.value,
          project_ids: projectIds.value,
          product_ids: productIds.value,
          active: active.value,
          password: password.value,
        });
        if (id.value && id.value === props.currentUserId) {
          props.onSessionRevoked?.();
          return;
        }
        await load();
        reset();
        notice.value = '账户配置已保存；该账户须重新登录。';
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    onMounted(() => {
      (() => {
        load().catch((e) => (error.value = e.message));
      })();
      watch(
        [() => approverProject.value],
        () => {
          if (approverProject.value)
            props
              .request('/admin/projects/' + approverProject.value + '/approvers')
              .then((next) => {
                approverMap.value = next;
              })
              .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => approverMap.value, () => approverDecision.value],
        () => {
          approverIds.value = approverMap.value[approverDecision.value] || [];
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
            管理员配置业务角色、PA/PBX
            产品线及具体项目或产品授权。旧项目须先由管理员明确归类，平台不会根据名称猜测产品线。
          </p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {notice.value && (
            <p class="notice" role="status">
              {notice.value}
            </p>
          )}
          {!!unclassified.value.length && (
            <article>
              <h3>待归类的旧项目</h3>
              {unclassified.value.map((project) => (
                <div class="account-row" key={project.id}>
                  <strong>{project.name}</strong>
                  <select
                    aria-label={'归类 ' + project.name}
                    value={classifications.value[project.id] || ''}
                    onChange={(e) =>
                      (classifications.value = {
                        ...classifications.value,
                        [project.id]: e.target.value,
                      })
                    }
                  >
                    <option value="">选择产品线</option>
                    <option value="PA">PA</option>
                    <option value="PBX">PBX</option>
                  </select>
                  <button
                    disabled={busy.value || !classifications.value[project.id]}
                    onClick={async () => {
                      busy.value = true;
                      error.value = '';
                      try {
                        await props.request('/admin/projects/' + project.id + '/classify', {
                          product_line: classifications.value[project.id],
                        });
                        await load();
                        notice.value = '项目已归类；请检查成员的产品线授权。';
                      } catch (e) {
                        error.value = e.message;
                      } finally {
                        busy.value = false;
                      }
                    }}
                  >
                    确认归类
                  </button>
                </div>
              ))}
            </article>
          )}
          <div class="grid">
            <article>
              <h3>{id.value ? '编辑账户' : '添加账户'}</h3>
              <form onSubmit={save}>
                <label>
                  登录账户
                  <input
                    required
                    minLength={2}
                    maxLength={80}
                    value={name.value}
                    disabled={!!id.value}
                    onInput={(e) => (name.value = e.target.value)}
                  />
                </label>
                <label>
                  {id.value ? '重置密码（留空保留原密码）' : '初始密码（至少 8 位）'}
                  <input
                    type="password"
                    required={!id.value}
                    minLength={8}
                    value={password.value}
                    onInput={(e) => (password.value = e.target.value)}
                  />
                </label>
                <fieldset>
                  <legend>业务角色（可多选）</legend>
                  {Object.entries(roleNames).map(([key, label]) => (
                    <label class="check" key={key}>
                      <input
                        type="checkbox"
                        checked={roles.value.includes(key)}
                        onInput={() =>
                          toggle(key, roles.value, (next) => {
                            roles.value = next;
                          })
                        }
                      />
                      {label}
                    </label>
                  ))}
                </fieldset>
                <fieldset>
                  <legend>可访问产品线</legend>
                  {['PA', 'PBX'].map((line) => (
                    <label class="check" key={line}>
                      <input
                        type="checkbox"
                        checked={lines.value.includes(line)}
                        onInput={() => {
                          toggle(line, lines.value, (next) => {
                            lines.value = next;
                          });
                          projectIds.value = projectIds.value.filter(
                            (pid) => projects.value.find((p) => p.id === pid)?.product_line !== line,
                          );
                          productIds.value = productIds.value.filter(
                            (pid) => products.value.find((p) => p.id === pid)?.line !== line,
                          );
                        }}
                      />
                      {line}
                    </label>
                  ))}
                </fieldset>
                <fieldset>
                  <legend>可访问项目</legend>
                  {projects.value
                    .filter((p) => lines.value.includes(p.product_line || ''))
                    .map((p) => (
                      <label class="check" key={p.id}>
                        <input
                          type="checkbox"
                          checked={projectIds.value.includes(p.id)}
                          onInput={() =>
                            toggle(p.id, projectIds.value, (next) => {
                              projectIds.value = next;
                            })
                          }
                        />
                        {p.name} · {p.product_line}
                      </label>
                    ))}
                </fieldset>
                <fieldset>
                  <legend>可访问产品档案</legend>
                  {products.value
                    .filter((p) => lines.value.includes(p.line || ''))
                    .map((p) => (
                      <label class="check" key={p.id}>
                        <input
                          type="checkbox"
                          checked={productIds.value.includes(p.id)}
                          onInput={() =>
                            toggle(p.id, productIds.value, (next) => {
                              productIds.value = next;
                            })
                          }
                        />
                        {p.name} · {p.line}
                      </label>
                    ))}
                </fieldset>
                <label class="check">
                  <input
                    type="checkbox"
                    checked={active.value}
                    onInput={(e) => (active.value = e.target.checked)}
                  />
                  启用账户
                </label>
                <button disabled={busy.value}>{id.value ? '保存配置' : '创建账户'}</button>
                {id.value && (
                  <button type="button" class="secondary" onClick={reset}>
                    取消编辑
                  </button>
                )}
              </form>
            </article>
            <article>
              <h3>已有账户 · {accounts.value.length}</h3>
              {accounts.value.map((a) => (
                <div class="account-row" key={a.id}>
                  <div>
                    <strong>{a.name}</strong>
                    <p>
                      {a.role === 'admin' ? '管理员 · ' : ''}
                      {(a.roles || []).map((r) => roleNames[r] || r).join('、') || '未配置业务角色'} ·{' '}
                      {a.active ? '启用' : '停用'}
                    </p>
                    <small>
                      {a.product_lines?.join('、') || '无产品线'} · {a.project_ids?.length || 0} 个项目 ·{' '}
                      {a.product_ids?.length || 0} 个产品
                    </small>
                  </div>
                  <button disabled={busy.value} onClick={() => edit(a)}>
                    配置
                  </button>
                </div>
              ))}
            </article>
          </div>
          <article>
            <h3>项目指定评审人与发布人员</h3>
            <p>未指定时按项目角色执行；设置后仅名单内且同时具备对应业务角色的成员可以确认。</p>
            <label>
              项目
              <select value={approverProject.value} onChange={(e) => (approverProject.value = e.target.value)}>
                <option value="">选择项目</option>
                {projects.value.map((p) => (
                  <option value={p.id} key={p.id}>
                    {p.name} · {p.product_line}
                  </option>
                ))}
              </select>
            </label>
            {approverProject.value && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await props.request('/admin/projects/' + approverProject.value + '/approvers', {
                      decision: approverDecision.value,
                      user_ids: approverIds.value,
                    });
                    approverMap.value = {
                      ...approverMap.value,
                      [approverDecision.value]: approverIds.value,
                    };
                    notice.value = '指定审批人已保存';
                  } catch (ex) {
                    error.value = ex.message;
                  }
                }}
              >
                <label>
                  审批节点
                  <select
                    value={approverDecision.value}
                    onChange={(e) => (approverDecision.value = e.target.value)}
                  >
                    {[
                      ['scope_approval', '需求范围'],
                      ['technical_feasibility', '技术可行'],
                      ['prd_approval', 'PRD 基线'],
                      ['test_handoff_review', '研发移交'],
                      ['test_conclusion', '测试结论'],
                      ['verification', '验证'],
                      ['release_review', '发布评审'],
                      ['release_approval', '发布批准'],
                      ['formal_release', '正式发布'],
                    ].map(([key, label]) => (
                      <option value={key} key={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <fieldset>
                  <legend>指定人员</legend>
                  {accounts.value
                    .filter((a) => a.active && a.project_ids.includes(approverProject.value))
                    .map((a) => (
                      <label class="check" key={a.id}>
                        <input
                          type="checkbox"
                          checked={approverIds.value.includes(a.id)}
                          onInput={() =>
                            toggle(a.id, approverIds.value, (next) => {
                              approverIds.value = next;
                            })
                          }
                        />
                        {a.name} · {(a.roles || []).map((r) => roleNames[r] || r).join('、')}
                      </label>
                    ))}
                </fieldset>
                <button>保存指定人员</button>
              </form>
            )}
          </article>
        </>
      );
    };
  },
});
export default Accounts;
