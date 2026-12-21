import { shallowRef, computed, watch, onMounted, defineComponent } from 'vue';
import { interfaceLanguage } from './i18n';
import FilePicker from './FilePicker.vue';
import { RecordContent } from './BusinessUI';
import CompanyDirectory from './CompanyDirectory';
const decide = (role) => ['owner', 'product'].includes(role);
const engineer = (role) => ['owner', 'product', 'engineering'].includes(role);
function useAction(refresh) {
  const error = shallowRef('');
  const busy = shallowRef(false);
  const run = async (fn) => {
    error.value = '';
    busy.value = true;
    try {
      const result = await fn();
      await refresh();
      return result;
    } catch (e) {
      error.value = e.message;
    } finally {
      busy.value = false;
    }
  };
  return {
    run,
    busy,
    error,
  };
}
function ErrorLine({ message }) {
  return message ? (
    <p class="error" role="alert">
      {message}
    </p>
  ) : null;
}
const toneFields = [
  ['target_users', '目标用户与场景'],
  ['core_value', '核心价值'],
  ['positioning', '定位与价位'],
  ['design_principles', '体验和外观原则'],
  ['differentiation', '差异化重点'],
  ['constraints', '必须满足的约束'],
  ['out_of_scope', '明确不做的事项'],
  ['rationale', '选择与取舍依据'],
];
export const ProductTone = defineComponent({
  name: 'ProductTone',
  inheritAttrs: false,
  props: ['pid', 'rows', 'role', 'roles', 'request', 'refresh', 'generationMode', 'onConfirmed'],
  setup(props) {
    const baseline = computed(() => props.rows.filter((r) => r.kind === 'baseline').at(-1));
    const tones = computed(() => props.rows.filter((r) => r.kind === 'product_tone'));
    const current = computed(() => tones.value.at(-1));
    const candidate = computed(() =>
      props.rows
        .filter((r) => r.kind === 'product_tone_candidate' && r.data.baseline_id === baseline.value?.id)
        .at(-1),
    );
    const draft = shallowRef({});
    const confirm = shallowRef(false);
    const { run, busy, error } = useAction(props.refresh);
    const valid = computed(() => current.value?.data.baseline_id === baseline.value?.id && !!baseline.value);
    const canDecide = computed(() => (props.roles ? props.roles.includes('product') : decide(props.role)));
    onMounted(() => {
      watch(
        [() => props.pid, () => current.value?.id, () => baseline.value?.id, () => candidate.value?.id],
        () => {
          draft.value =
            current.value && current.value.data.baseline_id === baseline.value?.id
              ? current.value.data
              : candidate.value?.data || {};
          confirm.value = false;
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
          <span class="badge">产品经理决策</span>
          <h3 data-error-fallback="product_tone">确认产品基调</h3>
          <p>结合公司知识、竞品和客户反馈确认方向。功能及软硬件拆解将引用这一版本；最终方案仍由产品经理决定。</p>
          <p>{valid.value ? '当前基调已确认' : '尚未确认当前 premier 对应的产品基调'}</p>
          <ErrorLine message={error.value} />
          {candidate.value && (
            <details open>
              <summary>Premier 官网分析草稿 · 请核对来源</summary>
              <p>{candidate.value.data.premier_summary}</p>
              {candidate.value.data.url && (
                <a href={candidate.value.data.url} target="_blank" rel="noreferrer">
                  打开 Premier 产品页 ↗
                </a>
              )}
              {candidate.value.data.source_id && <p>网页正文已存入项目资料。</p>}
              {(candidate.value.data.facts || []).map((f, i) => (
                <p key={i}>
                  {f.text}
                  <br />
                  <small>原文引句：{f.quote}</small>
                </p>
              ))}
              <p>待核实：{(candidate.value.data.unknowns || []).join('；')}</p>
            </details>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(() =>
                props.request(`/projects/${props.pid}/product-tones`, {
                  ...Object.fromEntries(toneFields.map(([key]) => [key, draft.value[key] || ''])),
                  baseline_id: baseline.value?.id,
                  confirmed: confirm.value,
                  generation_mode: props.generationMode || 'live',
                }),
              ).then((result) => {
                if (result) props.onConfirmed?.();
              });
            }}
          >
            <div class="grid">
              {toneFields.map(([key, label]) => (
                <label key={key}>
                  {label}
                  <textarea
                    aria-label={label}
                    required
                    minLength={2}
                    value={draft.value[key] || ''}
                    onInput={(e) =>
                      (draft.value = {
                        ...draft.value,
                        [key]: e.target.value,
                      })
                    }
                  />
                </label>
              ))}
            </div>
            <label class="check">
              <input type="checkbox" checked={confirm.value} onInput={(e) => (confirm.value = e.target.checked)} />
              我已核对依据，确认此版产品基调
            </label>
            <button
              data-error-target="product_tone"
              disabled={busy.value || !canDecide.value || !baseline.value || !confirm.value}
            >
              确认并保存基调版本
            </button>
          </form>
          {!!tones.value.length && (
            <section class="tone-history">
              <h4>已确认的基调版本</h4>
              {tones.value
                .slice()
                .reverse()
                .map((tone, i) => (
                  <details key={tone.id}>
                    <summary>
                      {tone.id === current.value?.id ? '当前版本' : '历史版本'} ·{' '}
                      {tone.data.core_value || '未填写核心价值'} · {tone.created_at.slice(0, 16).replace('T', ' ')}
                    </summary>
                    <p>
                      {tone.author} · {tone.created_at}
                    </p>
                    <RecordContent row={tone} records={props.rows} />
                    {tone.data.impacted_ids?.length > 0 && (
                      <p>需要重新评审的历史对象：{tone.data.impacted_ids.length} 项</p>
                    )}
                    {canDecide.value && (
                      <button
                        type="button"
                        class="secondary danger"
                        disabled={busy.value}
                        onClick={() =>
                          run(() =>
                            props.request(`/projects/${props.pid}/product-tones/${tone.id}`, undefined, 'DELETE'),
                          )
                        }
                      >
                        删除该基调版本
                      </button>
                    )}
                  </details>
                ))}
            </section>
          )}
        </article>
      );
    };
  },
});
export function CompanyKnowledge(props) {
  return props.view === 'search' ? (
    <CompanyKnowledgeSearch {...props} />
  ) : (
    <CompanyDirectory
      pid={props.pid}
      roles={props.roles || []}
      request={props.request}
      view={props.view === 'components' ? 'components' : props.view === 'sources' ? 'sources' : 'products'}
      onProjectChange={props.refresh}
    />
  );
}
const CompanyKnowledgeSearch = defineComponent({
  name: 'CompanyKnowledgeSearch',
  inheritAttrs: false,
  props: ['pid', 'request', 'refresh', 'generationMode'],
  setup(props) {
    const q = shallowRef('');
    const question = shallowRef('');
    const answer = shallowRef();
    const results = shallowRef([]);
    const { run, busy, error } = useAction(props.refresh);
    const load = async () =>
      (results.value = await props.request('/company-directory-search?q=' + encodeURIComponent(q.value)));
    onMounted(() => {
      watch(
        [() => props.pid],
        () => {
          load().catch(() => {});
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
          <p>按已核对的产品型号、部件和资料版本检索；未核对的提取项不会出现在结果中。</p>
          <ErrorLine message={error.value} />
          <div class="toolbar">
            <input
              aria-label="公司知识搜索"
              placeholder="搜索产品型号、部件、规格或原文"
              value={q.value}
              onInput={(e) => (q.value = e.target.value)}
            />
            <button onClick={() => run(load)}>搜索公司产品库</button>
          </div>
          <div class="directory-search-results">
            {results.value.map((source) => (
              <article key={source.document_id}>
                <h3>
                  {source.product_name} · {source.product_model}
                </h3>
                <p>
                  {source.document_title} · 版本 {source.document_version}
                  {source.download_url && (
                    <>
                      {' '}
                      · <a href={source.download_url}>下载资料</a>
                    </>
                  )}
                </p>
                {source.facts.map((fact) => (
                  <p key={fact.id}>
                    <b>
                      {fact.component_name && fact.component_name + ' · '}
                      {fact.name}：
                    </b>
                    {fact.value}
                    <br />
                    <small>
                      原文：“{fact.quote}” · {source.filename} ·{' '}
                      {fact.page ? '第 ' + fact.page + ' 页' : '无固定页码'}
                    </small>
                  </p>
                ))}
              </article>
            ))}
            {!results.value.length && <p class="notice">当前查询没有已核对且有权限查看的资料。</p>}
          </div>
          {props.pid && (
            <article>
              <h3>在授权资料中向 AI 提问</h3>
              <p>AI 仅使用已核对、允许 AI 使用且当前角色有权访问的资料。</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  run(
                    async () =>
                      (answer.value = await props.request(`/projects/${props.pid}/assistant`, {
                        tool: 'question',
                        query: question.value,
                        mode: props.generationMode || 'live',
                      })),
                  );
                }}
              >
                <label>
                  问题
                  <input required value={question.value} onInput={(e) => (question.value = e.target.value)} />
                </label>
                <button disabled={busy.value}>检索并回答</button>
              </form>
              {answer.value && (
                <>
                  <p>{answer.value.answer}</p>
                  <h4>回答依据与资料版本</h4>
                  {answer.value.sources?.map((source) => (
                    <p key={source.id}>
                      {source.title} · 版本 {source.source_version || '待核对'} ·{' '}
                      {source.source_system || '项目资料'}
                    </p>
                  ))}
                </>
              )}
            </article>
          )}
        </>
      );
    };
  },
});
const emptyFile = {
  previous_id: '',
  note: '首次上传',
  need_ids: [],
  proposal_id: '',
  hardware_feature_indexes: [],
  prd_id: '',
  preview_of_id: '',
};
export const DesignFiles = defineComponent({
  name: 'DesignFiles',
  inheritAttrs: false,
  props: ['pid', 'rows', 'role', 'roles', 'request', 'refresh', 'line'],
  setup(props) {
    const en = computed(() => interfaceLanguage.value === 'en');
    const uploads = computed(() =>
      props.rows.filter((r) => r.kind === 'upload' && (!r.data.purpose || r.data.purpose === 'design')),
    );
    const plans = computed(() => props.rows.filter((r) => r.kind === 'proposal'));
    const allNeeds = computed(() => props.rows.filter((r) => r.kind === 'need'));
    const prds = computed(() => props.rows.filter((r) => r.kind === 'prd'));
    const supersededNeeds = computed(() => new Set(allNeeds.value.map((r) => r.data.supersedes).filter(Boolean)));
    const needs = computed(() => allNeeds.value.filter((r) => !supersededNeeds.value.has(r.id)));
    const files = computed(
      () =>
        new Map(props.rows.filter((r) => r.kind === 'upload_file').map((r) => [r.data.upload_id, r.data.file])),
    );
    const latest = computed(() => new Map(uploads.value.map((r) => [r.data.asset_id || r.id, r])));
    const meta = shallowRef({
      ...emptyFile,
    });
    const file = shallowRef();
    const preview = shallowRef();
    const { run, busy, error } = useAction(props.refresh);
    const canDesign = computed(() =>
      props.roles ? props.roles.some((r) => ['product', 'engineering'].includes(r)) : engineer(props.role),
    );
    const plan = computed(() => plans.value.find((r) => r.id === meta.value.proposal_id));
    const current = computed(() =>
      props.rows.find((r) => r.kind === 'selection' && r.data.proposal_id === meta.value.proposal_id),
    );
    function selectParent(id) {
      const p = uploads.value.find((r) => r.id === id);
      meta.value = p
        ? {
            ...emptyFile,
            ...Object.fromEntries(Object.keys(emptyFile).map((k) => [k, p.data[k] ?? emptyFile[k]])),
            previous_id: id,
            note: '',
          }
        : {
            ...emptyFile,
          };
    }
    return () => {
      return (
        <>
          <p>
            {props.line === 'PBX'
              ? '上传界面原型、页面设计稿、接口和部署说明，按需求、方案和 PRD 关联版本并评审；需要硬件变更时也可上传专业设计文件。'
              : 'CAD、STEP、结构图由设计人员在专业工具中完成。平台负责上传、下载、可用格式预览、版本和评审；修改后上传新版本。'}
          </p>
          <ErrorLine message={error.value} />
          {canDesign.value && (
            <article>
              <h3>上传设计文件</h3>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!file.value) return;
                  const b = new FormData();
                  b.append('file', file.value);
                  b.append(
                    'metadata',
                    JSON.stringify({
                      ...meta.value,
                      purpose: 'design',
                    }),
                  );
                  run(async () => {
                    await props.request(`/projects/${props.pid}/files`, b);
                    meta.value = {
                      ...emptyFile,
                    };
                    file.value = undefined;
                  });
                }}
              >
                <label>
                  版本归属
                  <select
                    aria-label="版本归属"
                    value={meta.value.previous_id}
                    onChange={(e) => selectParent(e.target.value)}
                  >
                    <option value="">创建新文件</option>
                    {Array.from(latest.value.values()).map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.data.name} · v{r.data.version || 1} 的新版本
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  设计原件或预览附件
                  <FilePicker
                    manual
                    selected={file.value}
                    disabled={busy.value}
                    aria-label="设计文件"
                    required
                    onChange={(e) => (file.value = e.target.files?.[0])}
                  />
                </label>
                <label>
                  变更说明
                  <input
                    required
                    minLength={2}
                    value={en.value && meta.value.note === '首次上传' ? 'Initial upload' : meta.value.note}
                    onInput={(e) =>
                      (meta.value = {
                        ...meta.value,
                        note: e.target.value,
                      })
                    }
                  />
                </label>
                <div class="grid">
                  <label>
                    关联功能方案
                    <select
                      aria-label="关联功能方案"
                      value={meta.value.proposal_id}
                      onChange={(e) =>
                        (meta.value = {
                          ...meta.value,
                          proposal_id: e.target.value,
                          hardware_feature_indexes: [],
                          need_ids: [],
                          prd_id: '',
                        })
                      }
                    >
                      <option value="">暂不关联</option>
                      {plans.value.filter((r) => r.id === props.rows.filter((v) => v.kind === 'selection').at(-1)?.data.proposal_id).map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.data.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    关联 PRD 版本
                    <select
                      aria-label="关联 PRD 版本"
                      value={meta.value.prd_id}
                      onChange={(e) =>
                        (meta.value = {
                          ...meta.value,
                          prd_id: e.target.value,
                        })
                      }
                    >
                      <option value="">暂不关联</option>
                      {prds.value
                        .filter((r) => !meta.value.proposal_id || r.data.proposal_id === meta.value.proposal_id)
                        .map((r, i) => (
                          <option key={r.id} value={r.id}>
                            PRD 版本 {prds.value.indexOf(r) + 1} · {r.created_at.slice(0, 10)}
                          </option>
                        ))}
                    </select>
                  </label>
                </div>
                {plan.value && (
                  <fieldset>
                    <legend>
                      {props.line === 'PBX' ? '关联软件功能与需求' : '关联硬件功能（方案内功能及其硬件拆解）'}
                    </legend>
                    {plan.value.data.features.map((f, i) => (
                      <label class="check" key={i}>
                        <input
                          type="checkbox"
                          checked={meta.value.hardware_feature_indexes.includes(i)}
                          onInput={(e) => {
                            const indexes = e.target.checked
                              ? [...meta.value.hardware_feature_indexes, i]
                              : meta.value.hardware_feature_indexes.filter((n) => n !== i);
                            meta.value = {
                              ...meta.value,
                              hardware_feature_indexes: indexes,
                              need_ids: Array.from(
                                new Set(indexes.flatMap((j) => plan.value.data.features[j].need_ids)),
                              ),
                            };
                          }}
                        />
                        {f.name}
                      </label>
                    ))}
                    <small>{current.value ? '已被产品选择的方案' : '该方案尚未被选为最终方案'}</small>
                  </fieldset>
                )}
                <fieldset>
                  <legend>关联项目需求</legend>
                  {needs.value.map((r) => (
                    <label class="check" key={r.id}>
                      <input
                        type="checkbox"
                        checked={meta.value.need_ids.includes(r.id)}
                        onInput={(e) =>
                          (meta.value = {
                            ...meta.value,
                            need_ids: e.target.checked
                              ? [...meta.value.need_ids, r.id]
                              : meta.value.need_ids.filter((id) => id !== r.id),
                          })
                        }
                      />
                      {r.data.title}
                    </label>
                  ))}
                </fieldset>
                <label>
                  这是哪个原件版本的预览附件？
                  <select
                    aria-label="这是哪个原件版本的预览附件？"
                    value={meta.value.preview_of_id}
                    onChange={(e) =>
                      (meta.value = {
                        ...meta.value,
                        preview_of_id: e.target.value,
                      })
                    }
                  >
                    <option value="">本文件为原件</option>
                    {uploads.value.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.data.name} · v{r.data.version || 1}
                      </option>
                    ))}
                  </select>
                </label>
                <button disabled={busy.value || !file.value}>上传并保存新版本</button>
              </form>
            </article>
          )}
          {preview.value && (
            <article>
              <button onClick={() => (preview.value = undefined)}>关闭预览</button>
              <h3>{preview.value.name}</h3>
              {/\.(png|jpe?g|svg)$/i.test(preview.value.name) ? (
                <img class="drawing" src={preview.value.url + '?inline=true'} alt={preview.value.name} />
              ) : (
                <iframe
                  class="file-preview"
                  sandbox=""
                  title={preview.value.name}
                  src={preview.value.url + '?inline=true'}
                />
              )}
            </article>
          )}
          {Array.from(latest.value.entries()).map(([asset, r]) => (
            <article key={asset}>
              <h3>{r.data.name}</h3>
              <p>
                最新版本 v{r.data.version || 1} · {r.author} · {r.created_at}
              </p>
              {uploads.value
                .filter((v) => (v.data.asset_id || v.id) === asset)
                .slice()
                .reverse()
                .map((v) => {
                  const f = files.value.get(v.id),
                    reviews = props.rows.filter((x) => x.kind === 'review' && x.data.target_id === v.id);
                  return (
                    <details key={v.id} open={v.id === r.id}>
                      <summary>
                        v{v.data.version || 1} · {v.data.note || '历史上传'} ·{' '}
                        {reviews.at(-1)?.data.conclusion || '待评审'}
                      </summary>
                      <p>
                        {v.author} · {v.created_at}
                      </p>
                      {f && (
                        <>
                          <a href={f.url}>下载原件</a>
                          {v.data.preview_status === 'available' ? (
                            <button onClick={() => (preview.value = f)}>预览</button>
                          ) : (
                            <span>暂不支持在线预览，请下载到专业工具查看</span>
                          )}
                        </>
                      )}
                      <p>
                        方案：{plans.value.find((x) => x.id === v.data.proposal_id)?.data.name || '未关联'}
                        ；硬件功能：
                        {(v.data.hardware_feature_indexes || [])
                          .map(
                            (i) =>
                              plans.value.find((x) => x.id === v.data.proposal_id)?.data.features[i]?.name ||
                              '待核实',
                          )
                          .join('、') || '未关联'}
                      </p>
                      <p>
                        需求：
                        {(v.data.need_ids || [])
                          .map((id) => allNeeds.value.find((x) => x.id === id)?.data.title || '历史需求')
                          .join('、') || '未关联'}
                        ；PRD：{prds.value.find((x) => x.id === v.data.prd_id) ? '已关联版本' : '未关联'}
                      </p>
                      {v.data.preview_of_id && (
                        <p>
                          预览原件版本：
                          {uploads.value.find((x) => x.id === v.data.preview_of_id)?.data.name || '历史原件'}
                        </p>
                      )}
                      {reviews.map((x) => (
                        <p key={x.id}>
                          {x.author} · {x.data.discipline} · {x.data.conclusion}：{x.data.comment}
                        </p>
                      ))}
                      {canDesign.value && (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            const form = e.currentTarget;
                            run(async () => {
                              await props.request(`/projects/${props.pid}/reviews`, {
                                ...Object.fromEntries(new FormData(form)),
                                target_id: v.id,
                              });
                              form.reset();
                            });
                          }}
                        >
                          <label>
                            评审专业
                            <input
                              name="discipline"
                              required
                              defaultValue={en.value ? 'Hardware / Mechanical' : '硬件 / 结构'}
                            />
                          </label>
                          <label>
                            评审结论
                            <select aria-label="评审结论" name="conclusion">
                              <option value="待评估">待评估</option>
                              <option value="通过">通过</option>
                              <option value="否决">否决</option>
                            </select>
                          </label>
                          <label>
                            评审意见
                            <textarea name="comment" required minLength={2} />
                          </label>
                          <button disabled={busy.value}>提交该版本评审</button>
                        </form>
                      )}
                    </details>
                  );
                })}
            </article>
          ))}
          {props.rows.filter((r) => r.kind === 'cad_files').length > 0 && (
            <details>
              <summary>历史 CAD 文件归档（保留下载）</summary>
              {props.rows
                .filter((r) => r.kind === 'cad_files')
                .flatMap((r) => r.data.files)
                .map((f) => (
                  <p key={f.id}>
                    <a href={f.url}>{f.name}</a>
                  </p>
                ))}
            </details>
          )}
        </>
      );
    };
  },
});
