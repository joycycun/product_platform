import { computed, shallowRef, defineComponent, watch, onMounted } from 'vue';
import DocumentHighlights from './DocumentHighlights.vue';
import { interfaceLanguage } from './i18n';
import FilePicker from './FilePicker.vue';
import { ArrowLeft, BookOpen, FileText, Package, Plus, Search, UploadCloud } from 'lucide-vue-next';
const ReviewControl = defineComponent({
  name: 'ReviewControl',
  inheritAttrs: false,
  props: ['document', 'request', 'refresh'],
  setup(props) {
    const control = computed(() => props.document.control || {});
    const status = shallowRef(control.value.status || 'pending');
    const ai = shallowRef(!!control.value.ai_allowed);
    const owner = shallowRef(control.value.owner || '');
    const reason = shallowRef('');
    const allowed = shallowRef(control.value.allowed_roles || []);
    const error = shallowRef('');
    const busy = shallowRef(false);
    async function save(event) {
      event.preventDefault();
      busy.value = true;
      error.value = '';
      try {
        await props.request('/knowledge/' + props.document.id + '/controls', {
          status: status.value,
          ai_allowed: ai.value,
          owner: owner.value,
          reason: reason.value,
          allowed_roles: allowed.value,
        });
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    return () => {
      return (
        <div class="directory-control">
          <p>
            <b>资料版本核对：</b>
            {{
              pending: '待核对',
              verified: '已核对',
              expired: '已过期',
              disabled: '已停用',
            }[control.value.status] || '待核对'}{' '}
            · <b>允许 AI 使用：</b>
            {control.value.ai_allowed ? '是' : '否'}
          </p>
          {props.document.can_write && (
            <details>
              <summary>核对资料版本与 AI 权限</summary>
              <form onSubmit={save}>
                <div class="grid">
                  <label>
                    核对状态
                    <select
                      value={status.value}
                      onChange={(e) => {
                        status.value = e.target.value;
                        if (e.target.value !== 'verified') ai.value = false;
                      }}
                    >
                      <option value="pending">待核对</option>
                      <option value="verified">已核对</option>
                      <option value="expired">已过期</option>
                      <option value="disabled">停用</option>
                    </select>
                  </label>
                  <label>
                    资料责任人
                    <input required value={owner.value} onInput={(e) => (owner.value = e.target.value)} />
                  </label>
                </div>
                <label class="check">
                  <input
                    type="checkbox"
                    checked={ai.value}
                    disabled={status.value !== 'verified'}
                    onInput={(e) => (ai.value = e.target.checked)}
                  />
                  允许 AI 使用此资料版本
                </label>
                <fieldset>
                  <legend>允许使用的角色</legend>
                  {['product', 'engineering', 'sales', 'marketing', 'support', 'test', 'release'].map((role) => (
                    <label class="check" key={role}>
                      <input
                        type="checkbox"
                        checked={allowed.value.includes(role)}
                        onInput={(e) =>
                          (allowed.value = e.target.checked
                            ? [...allowed.value, role]
                            : allowed.value.filter((x) => x !== role))
                        }
                      />
                      {role}
                    </label>
                  ))}
                </fieldset>
                <label>
                  核对依据或停用原因
                  <textarea
                    required
                    minLength={2}
                    value={reason.value}
                    onInput={(e) => (reason.value = e.target.value)}
                  />
                </label>
                <button disabled={busy.value}>保存核对记录</button>
              </form>
            </details>
          )}
          {error.value && (
            <p role="alert" class="error">
              {error.value}
            </p>
          )}
        </div>
      );
    };
  },
});
function DocumentCard({ document, mid, pid, componentId, request, run, refresh }) {
  const facts = document.facts || [];
  const verified = facts.filter((f) => f.status === 'verified').length;
  const reviewedVersion = document.control?.status === 'verified';
  const pending = facts.filter(f => f.status === 'pending');
  const reviewed = facts.filter(f => f.status !== 'pending');
  const renderFact = (fact) => (
    <div class="directory-fact" key={fact.id}>
      <div>
        <span class="badge">
          {fact.kind === 'performance'
            ? '性能'
            : fact.kind === 'specification'
              ? '规格'
              : fact.kind === 'component'
                ? '部件'
                : '产品'}
        </span>
        <strong>
          {fact.name}：{fact.value}
        </strong>
        <span class="badge">
          {fact.status === 'verified' ? '已核对' : fact.status === 'rejected' ? '不采用' : '待核对'}
        </span>
      </div>
      <p>原文：“{fact.quote}”</p>
      <small>
        原文件：{document.filename || document.title} · 页码：{fact.page || '无固定页码'} · 资料版本：
        {document.version}
      </small>
      {document.can_write && (
        <div class="toolbar">
          <button
            class="secondary"
            onClick={() =>
              run(() =>
                request(`/company-directory/${mid}/facts/${fact.id}/review`, {
                  status: 'verified',
                }),
              )
            }
          >
            确认此项
          </button>
          <button
            class="secondary"
            onClick={() =>
              run(() =>
                request(`/company-directory/${mid}/facts/${fact.id}/review`, {
                  status: 'rejected',
                }),
              )
            }
          >
            不采用
          </button>
        </div>
      )}
    </div>
  );
  return (
    <article class="directory-document" data-document-id={document.id}>
      <div class="directory-document-head">
        <FileText size={19} />
        <div>
          <strong>{document.title}</strong>
          <small>
            资料版本 {document.version} · {document.filename || '历史资料'} · {document.created_at.slice(0, 10)}
          </small>
        </div>
        <span class="badge">
          {verified}/{facts.length} 项已核对
        </span>
      </div>
      <div class="toolbar">
        {document.download_url && <a href={document.download_url}>下载原件</a>}
        {document.download_url &&
          ['application/pdf', 'text/plain', 'application/json'].includes(document.mime) && (
            <a href={document.download_url + '?inline=true'} target="_blank" rel="noreferrer">
              预览
            </a>
          )}
        {document.can_write && document.download_url && (
          <button
            class="secondary"
            onClick={() => run(() => request(`/company-directory/${mid}/documents/${document.id}/extract`, {}))}
          >
            重新解析
          </button>
        )}
        {pid && controlReady(document) && (
          <button
            class="secondary"
            onClick={() =>
              run(() =>
                request(`/company-directory/${mid}/references`, {
                  project_id: pid,
                  document_id: document.id,
                  component_id: document.component_id || componentId || '',
                  conditions: '用于当前项目选型参考，需由工程再次核对',
                }),
              )
            }
          >
            引用到当前项目
          </button>
        )}
      </div>
      <ReviewControl
        key={document.id + '-' + document.control?.id}
        document={document}
        request={request}
        refresh={refresh}
      />
      {!!facts.length && (
        <div class="directory-facts">
          {!reviewedVersion && <h4>结构化提取 · 逐项核对</h4>}
          {reviewedVersion ? <>
            {verified > 0 && <DocumentHighlights mid={mid} document={document} request={request} />}
            {!!pending.length && <details><summary><span>待核对条目</span> ({pending.length})</summary>{pending.map(renderFact)}</details>}
            {!!reviewed.length && <details><summary><span>查看核对明细与原文</span> ({reviewed.length})</summary>{reviewed.map(renderFact)}</details>}
          </> : facts.map(renderFact)}
        </div>
      )}
      {!facts.length && <p class="notice">尚无结构化提取项。上传后模型会解析；历史文件可点击“重新解析”。</p>}
    </article>
  );
}
function controlReady(doc) {
  return doc.control?.status === 'verified' && (doc.facts || []).some((f) => f.status === 'verified');
}
const CompanyDirectory = defineComponent({
  name: 'CompanyDirectory',
  inheritAttrs: false,
  props: ['pid', 'roles', 'request', 'view', 'onProjectChange'],
  setup(props) {
    const models = shallowRef([]);
    const detail = shallowRef();
    const component = shallowRef();
    const query = shallowRef('');
    const busy = shallowRef(false);
    const error = shallowRef('');
    const scope = shallowRef('');
    const modelName = shallowRef('');
    const modelCode = shallowRef('');
    const modelSummary = shallowRef('');
    const partName = shallowRef('');
    const partModel = shallowRef('');
    const partInfo = shallowRef('');
    const uploadTarget = shallowRef('');
    const previousId = shallowRef('');
    const uploadFile = shallowRef();
    const canEdit = computed(() => props.roles.some((r) => ['product', 'engineering'].includes(r)));
    async function load() {
      const items = await props.request('/company-directory');
      models.value = items;
      if (detail.value) {
        const next = await props.request('/company-directory/' + detail.value.id);
        detail.value = next;
        if (component.value) {
          const current = await props.request(
            `/company-directory/${detail.value.id}/components/${component.value.id}`,
          );
          component.value = current;
        }
      }
    }
    async function run(fn) {
      busy.value = true;
      error.value = '';
      try {
        let result = await fn();
        const jobId =
          result?.next_job?.job_id || result?.job_id || result?.next_job?.product_job_id || result?.product_job_id;
        if (jobId) {
          const path = result?.next_job?.product_job_id || result?.product_job_id ? '/product-jobs/' : '/jobs/';
          let complete = false;
          for (let i = 0; i < 180; i++) {
            await new Promise((resolve) => setTimeout(resolve, 500));
            const job = await props.request(path + jobId);
            if (job.status === 'failed') throw new globalThis.Error(job.error);
            if (job.status === 'completed') {
              result = job.result;
              complete = true;
              break;
            }
          }
          if (!complete) throw new globalThis.Error('解析仍在后台运行，请稍后刷新查看结果');
        }
        await load();
        await props.onProjectChange?.();
        return result;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    async function openModel(id) {
      error.value = '';
      try {
        detail.value = await props.request('/company-directory/' + id);
        component.value = undefined;
        window.scrollTo({
          top: 0,
          behavior: 'smooth',
        });
      } catch (e) {
        error.value = e.message;
      }
    }
    async function openComponent(id) {
      if (!detail.value) return;
      error.value = '';
      try {
        component.value = await props.request(`/company-directory/${detail.value.id}/components/${id}`);
        window.scrollTo({
          top: 0,
          behavior: 'smooth',
        });
      } catch (e) {
        error.value = e.message;
      }
    }
    const scopePayload = computed(() =>
      scope.value.startsWith('product:')
        ? {
            product_id: scope.value.slice(8),
          }
        : {
            project_id: scope.value.slice(8),
          },
    );
    const availableScopes = computed(() => [
      ...(props.pid
        ? [
            {
              id: 'project:' + props.pid,
              label: '当前项目',
            },
          ]
        : []),
      ...(detail.value?.product_links || []).map((p) => ({
        id: 'product:' + p.id,
        label: '产品档案 · ' + p.name,
      })),
    ]);
    const documents = computed(() => detail.value?.documents || []);
    const selectedDocuments = computed(() =>
      component.value ? component.value.documents : documents.value.filter((d) => !d.component_id),
    );
    const formScope = computed(() => (
      <label>
        资料归属
        <select value={scope.value} onChange={(e) => (scope.value = e.target.value)}>
          {availableScopes.value.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
    ));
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
      watch(
        [() => props.pid, () => detail.value?.id],
        () => {
          if (props.pid) scope.value = 'project:' + props.pid;
          else if (detail.value?.product_links?.length)
            scope.value = 'product:' + detail.value.product_links[0].id;
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      return (
        <section class="company-directory">
          <div class="directory-top">
            <div>
              <span class="eyebrow">COMPANY KNOWLEDGE</span>
              <h2>{component.value ? '部件详情' : detail.value ? '产品详情' : '产品型号目录'}</h2>
              <p>一个型号一张卡片。部件、Datasheet、解析项与核对状态集中在型号下管理。</p>
            </div>
            {detail.value && (
              <button
                class="secondary"
                onClick={() => {
                  if (component.value) component.value = undefined;
                  else detail.value = undefined;
                }}
              >
                <ArrowLeft size={16} />
                {component.value ? '返回产品' : '返回目录'}
              </button>
            )}
          </div>
          {error.value && (
            <p role="alert" class="error">
              {error.value}
            </p>
          )}
          {!detail.value && (
            <>
              <div class="directory-toolbar">
                <label>
                  <Search size={17} />
                  <input
                    aria-label="搜索产品型号"
                    placeholder="搜索型号、产品或部件"
                    value={query.value}
                    onInput={(e) => (query.value = e.target.value)}
                  />
                </label>
                <span>
                  {
                    models.value.filter((m) =>
                      (m.name + ' ' + m.model + ' ' + m.summary).toLowerCase().includes(query.value.toLowerCase()),
                    ).length
                  }{' '}
                  个产品型号
                </span>
              </div>
              {props.pid && canEdit.value && (
                <details class="directory-create">
                  <summary>
                    <Plus size={17} />
                    登记产品型号
                  </summary>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      run(async () => {
                        const result = await props.request('/company-directory', {
                          project_id: props.pid,
                          name: modelName.value,
                          model: modelCode.value,
                          summary: modelSummary.value,
                        });
                        modelName.value = '';
                        modelCode.value = '';
                        modelSummary.value = '';
                        return result;
                      }).then((r) => {
                        if (r) openModel(r.id);
                      });
                    }}
                  >
                    <div class="grid">
                      <label>
                        产品名称
                        <input
                          required
                          minLength={2}
                          value={modelName.value}
                          onInput={(e) => (modelName.value = e.target.value)}
                        />
                      </label>
                      <label>
                        产品型号
                        <input
                          required
                          value={modelCode.value}
                          onInput={(e) => (modelCode.value = e.target.value)}
                        />
                      </label>
                    </div>
                    <label>
                      产品摘要
                      <textarea
                        value={modelSummary.value}
                        onInput={(e) => (modelSummary.value = e.target.value)}
                      />
                    </label>
                    <button disabled={busy.value}>保存产品型号</button>
                  </form>
                </details>
              )}
              <div class="directory-grid">
                {models.value
                  .filter((m) =>
                    (m.name + ' ' + m.model + ' ' + m.summary).toLowerCase().includes(query.value.toLowerCase()),
                  )
                  .map((m) => (
                    <button key={m.id} class="directory-model-card" onClick={() => openModel(m.id)}>
                      <span class="directory-model-icon">
                        <Package size={24} />
                      </span>
                      <span class="directory-model-main">
                        <small>{m.model || '型号待补充'}</small>
                        <strong>{m.name}</strong>
                        <span>{m.summary || '暂无摘要，可在产品详情补充资料与部件信息。'}</span>
                      </span>
                      <span class="directory-model-foot">
                        <span>{m.component_count} 个部件</span>
                        <span>{m.document_count} 份资料</span>
                        <span>{m.pending_count} 项待核对</span>
                      </span>
                    </button>
                  ))}
              </div>
              {!models.value.length && (
                <div class="directory-empty">
                  <BookOpen size={28} />
                  <h3>尚无产品型号</h3>
                  <p>先登记产品型号，再为产品或部件上传 Datasheet。</p>
                </div>
              )}
            </>
          )}
          {detail.value && !component.value && (
            <>
              <div class="directory-hero">
                <span class="badge">{detail.value.line} · 产品型号</span>
                <h2>
                  {detail.value.name} <small>{detail.value.model}</small>
                </h2>
                <p>{detail.value.summary || '暂无产品摘要。'}</p>
                <div class="directory-metrics">
                  <span>
                    <b>{detail.value.components.length}</b> 个部件
                  </span>
                  <span>
                    <b>{detail.value.documents.length}</b> 份资料
                  </span>
                  <span>
                    <b>{detail.value.verified_fact_count}</b> 项已核对
                  </span>
                </div>
              </div>
              <div class="directory-columns">
                <div>
                  <div class="section-top">
                    <h3>产品部件</h3>
                  </div>
                  {detail.value.components.map((part) => (
                    <div key={part.id} style={{display:'flex',alignItems:'center',gap:'8px'}}>
                    <button style={{minWidth:0}} class="directory-part-row" onClick={() => openComponent(part.id)}>
                      <span class="directory-model-icon">
                        <Package size={18} />
                      </span>
                      <span>
                        <strong>{part.name}</strong>
                        <small>
                          {part.model || '型号待补充'} ·{' '}
                          {part.info ||
                            detail.value.notes.find((n) => n.component_id === part.id)?.summary ||
                            '信息待补充'}
                        </small>
                      </span>
                      <span>查看详情 →</span>
                    </button>
                    {part.can_delete && (
                      <button class="danger" disabled={busy.value} style={{flexShrink:0}}
                        onClick={() => {
                          if (window.confirm((interfaceLanguage.value === 'en'
                            ? 'Remove this component and its documents from the directory? Historical references will be retained.'
                            : '从目录删除此部件及其关联资料？历史引用会保留。') + '\n' + part.name + ' ' + part.model))
                            run(() => props.request(`/company-directory/${detail.value.id}/components/${part.id}`, undefined, 'DELETE'));
                        }}>删除部件</button>
                    )}
                    </div>
                  ))}
                  {!detail.value.components.length && (
                    <p class="notice">尚未登记部件。可逐个填写型号和信息，并单独上传 Datasheet。</p>
                  )}
                  {canEdit.value && availableScopes.value.length > 0 && (
                    <details class="directory-create">
                      <summary>
                        <Plus size={16} />
                        新增或补充部件
                      </summary>
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          run(() =>
                            props.request(`/company-directory/${detail.value.id}/components`, {
                              ...scopePayload.value,
                              name: partName.value,
                              model: partModel.value,
                              info: partInfo.value,
                            }),
                          ).then((saved) => {
                            if (!saved) return;
                            partName.value = '';
                            partModel.value = '';
                            partInfo.value = '';
                          });
                        }}
                      >
                        {formScope.value}
                        <div class="grid">
                          <label>
                            部件名称
                            <input
                              required
                              minLength={2}
                              value={partName.value}
                              onInput={(e) => (partName.value = e.target.value)}
                            />
                          </label>
                          <label>
                            部件型号
                            <input value={partModel.value} onInput={(e) => (partModel.value = e.target.value)} />
                          </label>
                        </div>
                        <label>
                          部件信息
                          <textarea value={partInfo.value} onInput={(e) => (partInfo.value = e.target.value)} />
                        </label>
                        <button disabled={busy.value}>保存部件</button>
                      </form>
                    </details>
                  )}
                </div>
                <div>
                  <h3>产品资料</h3>
                  <p>产品 Datasheet 与其他来源版本集中在此，解析结果逐项保留页码和原文。</p>
                  {selectedDocuments.value.map((doc) => (
                    <DocumentCard
                      key={doc.id}
                      document={doc}
                      mid={detail.value.id}
                      pid={props.pid}
                      componentId=""
                      request={props.request}
                      run={run}
                      refresh={load}
                    />
                  ))}
                  {!selectedDocuments.value.length && <p class="notice">暂无产品级 Datasheet。</p>}
                </div>
              </div>
            </>
          )}
          {detail.value && component.value && (
            <>
              <div class="directory-hero">
                <span class="badge">{detail.value.model} / 部件</span>
                <h2>
                  {component.value.name} <small>{component.value.model || '型号待补充'}</small>
                </h2>
                <p>{component.value.notes?.[0]?.summary || component.value.info || '部件信息待补充。'}</p>
              </div>
              <h3>部件 Datasheet 与解析项</h3>
              {component.value.documents.map((doc) => (
                <DocumentCard
                  key={doc.id}
                  document={doc}
                  mid={detail.value.id}
                  pid={props.pid}
                  componentId={component.value.id}
                  request={props.request}
                  run={run}
                  refresh={load}
                />
              ))}
              {!component.value.documents.length && <p class="notice">此部件尚未上传 Datasheet。</p>}
            </>
          )}
          {detail.value && canEdit.value && availableScopes.value.length > 0 && (
            <details class="directory-upload" open={!selectedDocuments.value.length}>
              <summary>
                <UploadCloud size={18} />
                上传{component.value ? '部件' : '产品'} Datasheet
              </summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!uploadFile.value) return;
                  const body = new FormData();
                  body.append('file', uploadFile.value);
                  body.append('component_id', component.value?.id || '');
                  body.append('previous_id', previousId.value);
                  body.append(
                    scope.value.startsWith('product:') ? 'product_id' : 'project_id',
                    scope.value.slice(scope.value.indexOf(':') + 1),
                  );
                  run(() => props.request(`/company-directory/${detail.value.id}/documents`, body)).then(
                    (result) => {
                      if (!result) return;
                      uploadFile.value = undefined;
                      previousId.value = '';
                    },
                  );
                }}
              >
                {formScope.value}
                <label>
                  文件版本
                  <select
                    value={previousId.value}
                    onChange={(e) => {
                      previousId.value = e.target.value;
                      const source = selectedDocuments.value.find((d) => d.id === e.target.value);
                      if (source) scope.value = source.scope_type + ':' + source.scope_id;
                    }}
                  >
                    <option value="">新资料 · 版本 1</option>
                    {selectedDocuments.value
                      .filter((d) => d.can_write)
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.filename} · 版本 {d.version} 的新版本
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  选择 Datasheet
                  <FilePicker
                    manual
                    selected={uploadFile.value}
                    disabled={busy.value}
                    aria-label="选择 Datasheet"
                    accept=".pdf,.docx,.txt,.md,.json"
                    required
                    onChange={(e) => (uploadFile.value = e.target.files?.[0])}
                  />
                </label>
                <p>PDF 保留真实页码；DOCX 和文本没有固定页码，显示“无固定页码”。模型解析项先为待核对。</p>
                <button disabled={busy.value || !uploadFile.value}>上传并解析</button>
              </form>
            </details>
          )}
        </section>
      );
    };
  },
});
export default CompanyDirectory;
