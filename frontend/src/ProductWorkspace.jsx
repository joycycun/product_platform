import { shallowRef, computed, watch, onMounted, defineComponent } from 'vue';
import { interfaceLanguage } from './i18n';
import FilePicker from './FilePicker.vue';
import ProjectCreate from './ProjectCreate';
import { setTranslationProject } from './i18n';
const productStatus = { developing: '研发中', on_sale: '在售', discontinued: '停止销售' };
const ProductWorkspace = defineComponent({
  name: 'ProductWorkspace',
  inheritAttrs: false,
  props: {
    line: String,
    roles: Array,
    request: Function,
    onProject: Function,
    onArchived: Function,
    view: { type: String, default: 'archive' },
    isAdmin: Boolean,
    onDeleted: Function,
  },
  setup(props) {
    const products = shallowRef([]);
    const selected = shallowRef('');
    const detail = shallowRef();
    const serviceItems = shallowRef([]);
    const selectedImprovements = shallowRef([]);
    const name = shallowRef('');
    const model = shallowRef('');
    const owner = shallowRef('');
    const scenario = shallowRef('');
    const market = shallowRef('');
    const start = shallowRef('');
    const end = shallowRef('');
    const status = shallowRef('on_sale');
    const error = shallowRef('');
    const busy = shallowRef(false);
    const hardware = shallowRef('');
    const firmware = shallowRef('');
    const releaseDate = shallowRef('');
    const category = shallowRef('规格书');
    const versionId = shallowRef('');
    const previousId = shallowRef('');
    const feedback = shallowRef('');
    const source = shallowRef('');
    const issue = shallowRef('');
    const iterationName = shallowRef('');
    const direction = shallowRef('');
    const en = computed(() => interfaceLanguage.value === 'en');
    const deleting = shallowRef(false);
    const deleteBusy = shallowRef(false);
    const notice = shallowRef('');
    const modelReason = shallowRef('');
    async function load(id = selected.value) {
      products.value = await props.request('/products');
      if (id) {
        const [archive, items] = await Promise.all([
          props.request('/products/' + id),
          props.request('/products/' + id + '/work-items'),
        ]);
        detail.value = archive;
        serviceItems.value = items;
      }
    }
    async function run(work) {
      busy.value = true;
      error.value = '';
      try {
        const result = await work();
        await load(result?.product?.id || result?.product_id || selected.value);
        return result;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    async function deleteArchive() {
      const product = detail.value?.product;
      if (!product || deleting.value) return;
      deleting.value = true;
      deleteBusy.value = true;
      error.value = '';
      notice.value = '';
      try {
        const result = await props.request(
          '/products/' + product.id,
          {
            confirm_name: product.name,
          },
          'DELETE',
        );
        products.value = products.value.filter((item) => item.id !== product.id);
        selected.value = '';
        detail.value = undefined;
        serviceItems.value = [];
        notice.value = '产品档案已删除';
        props.onDeleted?.(result.deleted_project_ids);
      } catch (e) {
        error.value = e.message;
      } finally {
        deleting.value = false;
        deleteBusy.value = false;
      }
    }
    const p = computed(() => detail.value?.product);
    onMounted(() => {
      watch(
        [() => props.line],
        () => {
          selected.value = '';
          detail.value = undefined;
          load('').catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => products.value, () => selected.value],
        () => {
          if (products.value.length) setTranslationProject('product:' + (selected.value || products.value[0].id));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => selected.value, () => detail.value?.jobs],
        (_, __, onCleanup) => {
          if (!selected.value) return;
          const timer = setInterval(() => {
            if (detail.value?.jobs?.some((j) => ['queued', 'running'].includes(j.status)))
              load(selected.value).catch(() => {});
          }, 1800);
          onCleanup(() => clearInterval(timer));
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
          <p>产品档案长期保存已有产品和新产品的资料、硬件/固件版本、反馈及迭代项目。产品线：{props.line}</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {notice.value && <p role="status">{notice.value}</p>}
          {props.view === 'new' && props.roles.includes('product') && (
            <article>
              <h3>发起新产品项目</h3>
              <p>需要完整设计流程的新产品，从此创建项目。</p>
              <ProjectCreate line={props.line} request={props.request} onCreated={props.onProject} />
            </article>
          )}
          {props.view === 'existing' && props.roles.includes('product') && (
            <article>
              <h3>直接创建已有产品档案</h3>
              <p>已有产品直接管理资料与版本，无需创建项目或补做历史设计流程。</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  run(async () => {
                    const result = await props.request('/products', {
                      product_line: props.line,
                      name: name.value,
                      model: model.value,
                      status: status.value,
                      owner: owner.value,
                      target_scenario: scenario.value,
                      target_market: market.value,
                    });
                    selected.value = result.product.id;
                    props.onArchived?.();
                    return result;
                  });
                }}
              >
                <label>
                  产品名称
                  <input
                    required
                    minLength={2}
                    value={name.value}
                    onInput={(e) => (name.value = e.target.value)}
                  />
                </label>
                <label>
                  型号
                  <input value={model.value} onInput={(e) => (model.value = e.target.value)} />
                </label>
                <label>
                  状态
                  <select value={status.value} onChange={(e) => (status.value = e.target.value)}>
                    <option value="on_sale">在售</option>
                    <option value="discontinued">停止销售</option>
                  </select>
                </label>
                <label>
                  负责人
                  <input required value={owner.value} onInput={(e) => (owner.value = e.target.value)} />
                </label>
                <label>
                  目标场景
                  <input value={scenario.value} onInput={(e) => (scenario.value = e.target.value)} />
                </label>
                <label>
                  目标市场
                  <input value={market.value} onInput={(e) => (market.value = e.target.value)} />
                </label>
                <button disabled={busy.value}>录入产品档案</button>
              </form>
            </article>
          )}
          {props.view !== 'new' && props.view !== 'existing' && (
            <article>
              <h3>产品目录</h3>
              {!products.value.length && <p>当前产品线没有获授权的产品档案。</p>}
              <div class="archive-cards">
                {products.value.map((product) => (
                  <button
                    disabled={deleteBusy.value}
                    key={product.id}
                    aria-pressed={selected.value === product.id}
                    onClick={() => {
                      selected.value = product.id;
                      versionId.value = '';
                      previousId.value = '';
                      load(product.id).catch((e) => (error.value = e.message));
                    }}
                  >
                    <strong>{product.name}</strong>
                    {product.model && <small>{product.model}</small>}
                    <span data-state={product.status}>{productStatus[product.status] || product.status}</span>
                  </button>
                ))}
              </div>
            </article>
          )}
          {p.value && props.view !== 'new' && props.view !== 'existing' && (
            <>
              <article>
                <h3>
                  {p.value.name}
                  {p.value.model && ' · ' + p.value.model}
                </h3>
                <p>
                  {p.value.line} · {p.value.owner} · {productStatus[p.value.status] || p.value.status}
                </p>
                <p>
                  {p.value.target_scenario || '目标场景待补充'} · 市场：{p.value.target_market || '待补充'}
                </p>
                <p>{p.value.origin === 'existing' ? '已有产品档案' : '新产品档案'}</p>
                {props.isAdmin && (
                  <button
                    type="button"
                    class="danger"
                    disabled={busy.value || deleteBusy.value}
                    onClick={() => void deleteArchive()}
                  >
                    {deleteBusy.value ? '正在删除…' : '删除产品档案'}
                  </button>
                )}
                {!p.value.model && props.roles.includes('product') && (
                  <details>
                    <summary>补录产品型号以进入公司知识库目录</summary>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        run(() =>
                          props.request('/products/' + p.value.id + '/model', {
                            model: model.value,
                            reason: modelReason.value,
                          }),
                        );
                      }}
                    >
                      <label>
                        产品型号
                        <input required value={model.value} onInput={(e) => (model.value = e.target.value)} />
                      </label>
                      <label>
                        补录依据
                        <input
                          required
                          minLength={2}
                          value={modelReason.value}
                          onInput={(e) => (modelReason.value = e.target.value)}
                        />
                      </label>
                      <button disabled={busy.value}>保存型号并关联已有资料</button>
                    </form>
                  </details>
                )}
              </article>
              {props.view === 'in_sale' && (
                <article>
                  <h3>正式版本与交付资料</h3>
                  {detail.value.versions
                    .filter((v) => ['formal', 'demo'].includes(v.kind))
                    .map((v) => (
                      <details key={v.id}>
                        <summary>
                          {v.kind === 'demo' && '模拟发布 · '}
                          {v.hardware_version || '—'} / {v.firmware_version || '—'} /{' '}
                          {v.structure_version || '结构待核对'} · {v.released_at}
                        </summary>
                        <p>
                          发布范围：{v.release_scope || '历史记录未注明'} · 市场：{v.target_market || '未注明'}
                        </p>
                        {v.final_files?.map((f) => (
                          <p key={f.id}>
                            <a href={f.url}>{f.name}</a> ·{' '}
                            {v.kind === 'demo' ? '模拟发布引用版本' : '正式发布锁定版本'}
                          </p>
                        ))}
                        {detail.value.files
                          .filter(
                            (f) => f.version_id === v.id && !v.final_files?.some((final) => final.id === f.id),
                          )
                          .map((f) => (
                            <p key={f.id}>
                              <a href={f.url}>{f.name}</a> · v{f.file_version}
                            </p>
                          ))}
                      </details>
                    ))}
                  {!detail.value.versions.some((v) => ['formal', 'demo'].includes(v.kind)) && (
                    <p>尚无正式发布版本。</p>
                  )}
                </article>
              )}
              {(props.view === 'archive' || props.view === 'versions') && (
                <>
                  <div class="grid">
                    <article>
                      <h3>硬件与固件版本</h3>
                      {detail.value.versions.map((v) => (
                        <p key={v.id}>
                          {v.kind === 'demo'
                            ? '模拟发布 · 非真实发布'
                            : v.kind === 'formal'
                              ? '正式发布'
                              : '历史登记 · 待核对'}{' '}
                          · 硬件 {v.hardware_version || '待补充'} / 固件 {v.firmware_version || '待补充'} ·{' '}
                          {v.released_at || '日期待补充'}
                          {v.previous_id && ' · 上一版 ' + v.previous_id.slice(0, 8)}
                        </p>
                      ))}
                      {props.roles.some((r) => ['product', 'engineering'].includes(r)) && (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            run(() =>
                              props.request('/products/' + p.value.id + '/versions/historical', {
                                hardware_version: hardware.value,
                                firmware_version: firmware.value,
                                released_at: releaseDate.value,
                                change_note: '已有产品资料登记，版本依据待核对',
                              }),
                            );
                          }}
                        >
                          <h4>登记已有版本</h4>
                          <label>
                            硬件版本
                            <input value={hardware.value} onInput={(e) => (hardware.value = e.target.value)} />
                          </label>
                          <label>
                            软件／固件版本
                            <input value={firmware.value} onInput={(e) => (firmware.value = e.target.value)} />
                          </label>
                          <label>
                            发布日期
                            <input
                              type="date"
                              value={releaseDate.value}
                              onInput={(e) => (releaseDate.value = e.target.value)}
                            />
                          </label>
                          <button disabled={busy.value || (!hardware.value && !firmware.value)}>登记版本</button>
                        </form>
                      )}
                    </article>
                    <article>
                      <h3>产品资料</h3>
                      <p>
                        文件原件保留。历史缺失资料可留空；CAD/STEP
                        只上传、下载与评审，不生成或对话改图。产品与部件的结构化资料请在公司知识库按型号管理。
                      </p>
                      {detail.value.files.map((f) => (
                        <div key={f.id} class="product-file">
                          <p>
                            <a href={f.url}>{f.name}</a>
                            {[
                              'application/pdf',
                              'image/png',
                              'image/jpeg',
                              'image/svg+xml',
                              'text/plain',
                              'text/markdown',
                            ].includes(f.mime) && (
                              <>
                                {' '}
                                ·{' '}
                                <a href={f.url + '?inline=true'} target="_blank" rel="noreferrer">
                                  预览
                                </a>
                              </>
                            )}{' '}
                            · {f.category} · 文件 v{f.file_version} ·{' '}
                            {f.version_id ? '关联发布版本' : '未发布资料'} · {f.status}
                          </p>
                          {detail.value.file_reviews
                            ?.filter((review) => review.file_id === f.id)
                            .map((review) => (
                              <p key={review.id}>
                                {review.created_at.slice(0, 10)} · {review.discipline} · {review.conclusion} ·{' '}
                                {review.reviewer}：{review.comment}
                              </p>
                            ))}
                          {props.roles.some((r) => ['product', 'engineering'].includes(r)) && (
                            <details>
                              <summary>评审该文件版本</summary>
                              <form
                                onSubmit={(e) => {
                                  e.preventDefault();
                                  const values = Object.fromEntries(new FormData(e.currentTarget));
                                  run(() =>
                                    props.request(
                                      '/products/' + p.value.id + '/files/' + f.id + '/reviews',
                                      values,
                                    ),
                                  );
                                }}
                              >
                                <label>
                                  评审专业
                                  <select
                                    name="discipline"
                                    onVnodeMounted={(vnode) =>
                                      (vnode.el.value = props.roles.includes('engineering') ? '研发' : '产品')
                                    }
                                  >
                                    <option value="产品">产品</option>
                                    <option value="研发">研发</option>
                                    <option value="结构">结构</option>
                                    <option value="测试">测试</option>
                                  </select>
                                </label>
                                <label>
                                  评审结论
                                  <select name="conclusion">
                                    <option value="通过">通过</option>
                                    <option value="退回">退回</option>
                                  </select>
                                </label>
                                <label>
                                  评审意见
                                  <textarea name="comment" required minLength={2} />
                                </label>
                                <button disabled={busy.value}>保存文件评审</button>
                              </form>
                            </details>
                          )}
                        </div>
                      ))}
                      {props.roles.some((r) => ['product', 'engineering', 'support', 'marketing'].includes(r)) && (
                        <>
                          <label>
                            资料分类
                            <input
                              value={en.value && category.value === '规格书' ? 'Specification' : category.value}
                              onInput={(e) => (category.value = e.target.value)}
                            />
                          </label>
                          <label>
                            关联发布版本
                            <select value={versionId.value} onChange={(e) => (versionId.value = e.target.value)}>
                              <option value="">未发布或历史待归档</option>
                              {detail.value.versions.map((v) => (
                                <option key={v.id} value={v.id}>
                                  {v.hardware_version || '—'} / {v.firmware_version || '—'} ·{' '}
                                  {v.released_at || '日期待补充'}
                                </option>
                              ))}
                            </select>
                          </label>
                          <label>
                            上传新文件版本时选择原件
                            <select value={previousId.value} onChange={(e) => (previousId.value = e.target.value)}>
                              <option value="">新资料</option>
                              {detail.value.files
                                .filter((f) => f.category === category.value)
                                .map((f) => (
                                  <option value={f.id} key={f.id}>
                                    {f.name} · v{f.file_version}
                                  </option>
                                ))}
                            </select>
                          </label>
                          <FilePicker
                            aria-label="上传产品资料"
                            disabled={busy.value}
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (!file) return;
                              const form = new FormData();
                              form.append('file', file);
                              form.append('category', category.value);
                              form.append('version_id', versionId.value);
                              form.append('previous_id', previousId.value);
                              run(() => props.request('/products/' + p.value.id + '/files', form));
                            }}
                          />
                        </>
                      )}
                    </article>
                  </div>
                </>
              )}
              {(props.view === 'archive' || props.view === 'in_sale') && (
                <article>
                  <h3>客户与售后反馈</h3>
                  {detail.value.feedbacks.map((f) => (
                    <blockquote key={f.id}>
                      {f.quote}
                      <small>
                        {' '}
                        · {f.source} · {f.status}
                      </small>
                    </blockquote>
                  ))}
                  {props.roles.some((r) => ['product', 'sales', 'marketing', 'support'].includes(r)) && (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        run(() =>
                          props.request('/products/' + p.value.id + '/feedback', {
                            quote: feedback.value,
                            source: source.value,
                            issue: issue.value,
                            version_id: versionId.value,
                          }),
                        );
                        feedback.value = '';
                      }}
                    >
                      <label>
                        反馈原话
                        <textarea
                          required
                          minLength={3}
                          value={feedback.value}
                          onInput={(e) => (feedback.value = e.target.value)}
                        />
                      </label>
                      <label>
                        来源
                        <input required value={source.value} onInput={(e) => (source.value = e.target.value)} />
                      </label>
                      <label>
                        问题或设计参考
                        <input value={issue.value} onInput={(e) => (issue.value = e.target.value)} />
                      </label>
                      <button disabled={busy.value}>保存反馈</button>
                    </form>
                  )}
                </article>
              )}
              {(props.view === 'archive' || props.view === 'iterations') && (
                <article>
                  <h3>开发与迭代项目</h3>
                  {detail.value.projects.map((project) => (
                    <p key={project.id}>
                      <button onClick={() => props.onProject(project.id)}>{project.name}</button> ·{' '}
                      {project.project_type}
                    </p>
                  ))}
                  {props.roles.includes('product') && (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        run(async () => {
                          const project = await props.request('/projects', {
                            product_line: props.line,
                            product_id: p.value.id,
                            project_type: 'iteration',
                            source_version_id: versionId.value,
                            source_work_item_ids: selectedImprovements.value,
                            name: iterationName.value,
                            direction: direction.value,
                            constraints: '',
                            target_market: p.value.target_market || '',
                            plan_start: start.value,
                            plan_end: end.value,
                          });
                          props.onProject(project.id);
                          return project;
                        });
                      }}
                    >
                      <h4>从该产品创建迭代项目</h4>
                      <label>
                        项目名称
                        <input
                          required
                          minLength={2}
                          value={iterationName.value}
                          onInput={(e) => (iterationName.value = e.target.value)}
                        />
                      </label>
                      <label>
                        迭代方向
                        <input
                          required
                          minLength={3}
                          value={direction.value}
                          onInput={(e) => (direction.value = e.target.value)}
                        />
                      </label>
                      <div class="grid">
                        <label>
                          计划开始
                          <input type="date" value={start.value} onInput={(e) => (start.value = e.target.value)} />
                        </label>
                        <label>
                          计划完成
                          <input type="date" value={end.value} onInput={(e) => (end.value = e.target.value)} />
                        </label>
                      </div>
                      <label>
                        基线版本
                        <select value={versionId.value} onChange={(e) => (versionId.value = e.target.value)}>
                          <option value="">未指定；历史资料待核对</option>
                          {detail.value.versions.map((v) => (
                            <option value={v.id} key={v.id}>
                              {v.hardware_version || '—'} / {v.firmware_version || '—'} ·{' '}
                              {v.released_at || '日期待补充'}
                            </option>
                          ))}
                        </select>
                      </label>
                      <fieldset>
                        <legend>纳入本次迭代的改进需求</legend>
                        {serviceItems.value
                          .filter((item) => item.kind === 'improvement_request')
                          .map((item) => (
                            <label class="check" key={item.id}>
                              <input
                                type="checkbox"
                                checked={selectedImprovements.value.includes(item.id)}
                                onInput={(e) =>
                                  (selectedImprovements.value = e.target.checked
                                    ? [...selectedImprovements.value, item.id]
                                    : selectedImprovements.value.filter((id) => id !== item.id))
                                }
                              />
                              {item.data.title} · {item.data.target_version || '目标版本待定'}
                            </label>
                          ))}
                      </fieldset>
                      <button disabled={busy.value}>创建迭代项目</button>
                    </form>
                  )}
                </article>
              )}
            </>
          )}
        </>
      );
    };
  },
});
export default ProductWorkspace;
