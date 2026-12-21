import { shallowRef, computed, watch, onMounted, defineComponent } from 'vue';
import FilePicker from './FilePicker.vue';
const departments = {
  product: '产品',
  engineering: '研发',
  sales: '销售',
  marketing: '市场',
  support: '售后',
  test: '测试',
  release: '发布',
};
const ReleasePreparation = defineComponent({
  name: 'ReleasePreparation',
  inheritAttrs: false,
  props: ['pid', 'roles', 'userId', 'request', 'refresh'],
  setup(props) {
    const data = shallowRef();
    const error = shallowRef('');
    const busy = shallowRef(false);
    const root = computed(() => `/projects/${props.pid}/release-checklist`);
    async function load() {
      data.value = await props.request(root.value);
    }
    async function act(fn) {
      busy.value = true;
      error.value = '';
      try {
        await fn();
        await load();
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    const items = computed(() => data.value?.items || []);
    const filter = shallowRef('all');
    const visible = computed(() =>
      items.value.filter(
        (i) =>
          filter.value === 'all' ||
          (filter.value === 'mine'
            ? i.assignment?.data.assignee_id === props.userId && !i.completed
            : filter.value === 'unassigned'
              ? !i.assignment?.data.assignee_id
              : filter.value === 'waiting'
                ? !!i.assignment?.data.assignee_id && !i.completed
                : i.completed),
      ),
    );
    const done = computed(() => items.value.filter((i) => i.completed).length);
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
        <section>
          <article>
            <h2>项目发布准备总清单</h2>
            <p>
              产品设计完成后即可与研发并行准备资料。产品经理导入
              Excel，确认部门、负责人和截止日期；指定负责人上传后自动完成。
            </p>
            {error.value && (
              <p class="error" role="alert">
                {error.value}
              </p>
            )}
            <a href={'/api' + root.value + '/template'}>下载 Excel 清单模板</a>
            {props.roles.includes('product') && (
              <label class="upload">
                上传 Excel 生成项目清单
                <FilePicker
                  maxMB={15}
                  accept=".xlsx"
                  disabled={busy.value}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) {
                      const b = new FormData();
                      b.append('file', file);
                      void act(() => props.request(root.value + '/import', b));
                    }
                    e.currentTarget.value = '';
                  }}
                />
              </label>
            )}
            <p class="release-progress">
              {items.value.length > 0 && (
                <progress max={items.value.length} value={done.value} aria-label="发布资料完成进度" />
              )}
              已完成 {done.value} / {items.value.length} · 延期 {items.value.filter((i) => i.overdue).length}
            </p>
            <p>
              Excel
              需包含“资料名称”“负责部门”，可附负责人、要求和截止日期。负责人和时间须由产品经理保存确认；重新导入不同文件将建立新清单版本，历史资料保留。
            </p>
          </article>
          {!items.value.length && <p>尚未导入发布准备清单。</p>}
          {!!items.value.length && (
            <div class="toolbar">
              {Object.entries({
                all: '全部资料',
                mine: '待我上传',
                unassigned: '未分配',
                waiting: '待上传',
                done: '已完成',
              }).map(([key, title]) => (
                <button
                  class={filter.value === key ? '' : 'secondary'}
                  aria-pressed={filter.value === key}
                  onClick={() => (filter.value = key)}
                >
                  {title}
                </button>
              ))}
            </div>
          )}
          {!!items.value.length && !visible.value.length && <p>当前筛选下没有资料。</p>}
          {visible.value.map((item) => (
            <article
              class="release-item"
              key={item.id}
              data-state={item.completed ? 'done' : item.overdue ? 'late' : 'waiting'}
            >
              <div class="section-top">
                <h3>{item.title}</h3>
                <span class="badge">
                  {item.completed
                    ? '已完成'
                    : !item.assignment?.data.assignee_id
                      ? '未分配'
                      : item.overdue
                        ? '已延期'
                        : '待上传'}
                </span>
              </div>
              <p>
                {item.department} · {item.sheet} · 第 {item.row} 行
              </p>
              <p>{item.detail}</p>
              <p>
                负责人：
                {data.value.members.find((m) => m.id === item.assignment?.data.assignee_id)?.name ||
                  item.owner ||
                  '待分配'}{' '}
                · 截止日期：{item.assignment?.data.due_date || '待设置'}
              </p>
              {props.roles.includes('product') && (
                <Assignment
                  key={item.assignment?.id || item.id}
                  item={item}
                  members={data.value.members}
                  disabled={busy.value}
                  save={(values) => act(() => props.request(root.value + '/' + item.id + '/assign', values))}
                />
              )}
              {item.assignment?.data.assignee_id === props.userId && (
                <label class="upload">
                  上传此项发布资料
                  <FilePicker
                    maxMB={30}
                    accept=""
                    disabled={busy.value}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) {
                        const b = new FormData();
                        b.append('file', file);
                        void act(() => props.request(root.value + '/' + item.id + '/upload', b));
                      }
                      e.currentTarget.value = '';
                    }}
                  />
                </label>
              )}
              {item.files.map((r) => (
                <p key={r.id}>
                  <a href={'/api/files/' + r.data.file_id}>{r.data.filename}</a> · v{r.data.version} ·{' '}
                  {r.author} · {r.created_at.slice(0, 16).replace('T', ' ')}
                </p>
              ))}
            </article>
          ))}
          {!!data.value?.history?.length && (
            <details>
              <summary>历史清单版本与来源</summary>
              {data.value.history
                .slice()
                .reverse()
                .map((r) => (
                  <details key={r.id}>
                    <summary>
                      {r.data.filename} · {r.author} · {r.created_at.slice(0, 16)}
                    </summary>
                    {r.data.items.map((i) => (
                      <p key={i.id}>
                        {i.title} · {i.department}
                      </p>
                    ))}
                    <a href={'/api' + root.value + '/' + r.id + '/history'} target="_blank">
                      查看该版清单与资料记录
                    </a>
                  </details>
                ))}
            </details>
          )}
        </section>
      );
    };
  },
});
export default ReleasePreparation;
const Assignment = defineComponent({
  name: 'Assignment',
  inheritAttrs: false,
  props: ['item', 'members', 'disabled', 'save'],
  setup(props) {
    const a = computed(() => props.item.assignment?.data || {});
    const role = shallowRef(a.value.department_role || props.item.suggested_role || '');
    return () => {
      return (
        <details>
          <summary>设置负责人和截止日期</summary>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const v = Object.fromEntries(new FormData(e.currentTarget));
              props.save({
                ...v,
                department_role: role.value,
                base_id: props.item.assignment?.id || '',
              });
            }}
          >
            <div class="grid">
              <label>
                负责部门对应角色
                <select required value={role.value} onChange={(e) => (role.value = e.target.value)}>
                  <option value="">请选择</option>
                  {Object.entries(departments).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                指定负责人
                <select
                  name="assignee_id"
                  required
                  key={role.value}
                  onVnodeMounted={(vnode) =>
                    (vnode.el.value =
                      a.value.assignee_id ||
                      props.members.find((m) => m.name === props.item.owner && m.roles.includes(role.value))
                        ?.id ||
                      '')
                  }
                >
                  <option value="">请选择</option>
                  {props.members
                    .filter((m) => m.roles.includes(role.value))
                    .map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                截止日期
                <input
                  type="date"
                  name="due_date"
                  required
                  defaultValue={a.value.due_date || /^\d{4}-\d{2}-\d{2}/.exec(props.item.due_date)?.[0] || ''}
                />
              </label>
            </div>
            <button disabled={props.disabled}>保存分工和时间</button>
          </form>
        </details>
      );
    };
  },
});
