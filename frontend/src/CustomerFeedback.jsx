import { shallowRef, computed, defineComponent } from 'vue';
import { interfaceLanguage } from './i18n';
import FilePicker from './FilePicker.vue';
import { RecordContent } from './BusinessUI';
const CustomerFeedback = defineComponent({
  name: 'CustomerFeedback',
  inheritAttrs: false,
  props: ['pid', 'rows', 'jobs', 'request', 'refresh'],
  setup(props) {
    const product = shallowRef('');
    const source = shallowRef('客户访谈');
    const quote = shallowRef('');
    const scenario = shallowRef('');
    const reference = shallowRef('');
    const sourceId = shallowRef('');
    const busy = shallowRef(false);
    const error = shallowRef('');
    const en = computed(() => interfaceLanguage.value === 'en');
    const files = computed(
      () =>
        new Map(
          props.rows.filter((r) => r.kind === 'feedback_file').map((r) => [r.data.source_record_id, r.data.file]),
        ),
    );
    async function run(action) {
      busy.value = true;
      error.value = '';
      try {
        await action();
        await props.refresh();
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    const extraction = computed(() => props.jobs?.find((j) => j.kind === '解析客户反馈文件'));
    return () => {
      return (
        <>
          <p>上传客户对已有产品的反馈，摘录可核对的原话，并注明对应产品、场景及对新产品的设计参考。</p>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          {['queued', 'running'].includes(extraction.value?.status) && (
            <p class="notice" role="status">
              正在从文件提取客户反馈，请稍候。
            </p>
          )}
          {extraction.value?.status === 'failed' && (
            <p class="error" role="alert">
              客户反馈解析失败：{extraction.value.error}
            </p>
          )}
          <article>
            <h3>上传客户反馈文件</h3>
            <p>支持文本、DOCX 和文字版 PDF。上传后保留原件与可阅读正文；从文件摘录的客户原话必须与正文一致。</p>
            <label>
              已有产品名称
              <input value={product.value} onInput={(e) => (product.value = e.target.value)} />
            </label>
            <FilePicker
              aria-label="上传客户反馈文件"
              accept=".txt,.md,.json,.docx,.pdf"
              disabled={busy.value}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                const data = new FormData();
                data.append('file', file);
                data.append('product_name', product.value);
                run(() => props.request(`/projects/${props.pid}/feedback/files`, data));
              }}
            />
          </article>
          {props.rows
            .filter((r) => r.kind === 'feedback_source')
            .map((r) => (
              <details key={r.id}>
                <summary>
                  {r.data.name} · {r.data.product_name || '未关联产品'}
                </summary>
                {files.value.get(r.id) && <a href={files.value.get(r.id).url}>下载原件</a>}
                <p class="source-text">{r.data.text}</p>
                <button
                  disabled={busy.value}
                  onClick={() => {
                    sourceId.value = r.id;
                    product.value = r.data.product_name || '';
                    source.value = r.data.name;
                    quote.value = '';
                  }}
                >
                  摘录此文件
                </button>
                <button
                  disabled={busy.value}
                  class="secondary"
                  onClick={() =>
                    run(() => props.request(`/projects/${props.pid}/feedback/files/${r.id}/extract`, {}))
                  }
                >
                  重新提取反馈
                </button>
              </details>
            ))}
          <article>
            <h3>录入客户反馈</h3>
            {sourceId.value && (
              <p>
                当前摘录文件：{props.rows.find((r) => r.id === sourceId.value)?.data.name}{' '}
                <button class="secondary" onClick={() => (sourceId.value = '')}>
                  取消文件关联
                </button>
              </p>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                run(async () => {
                  await props.request(`/projects/${props.pid}/feedback`, {
                    quote: quote.value,
                    source: source.value,
                    product_name: product.value,
                    scenario: scenario.value,
                    design_reference: reference.value,
                    source_record_id: sourceId.value,
                    provenance: 'manual',
                  });
                  quote.value = '';
                  reference.value = '';
                });
              }}
            >
              <label>
                已有产品名称
                <input value={product.value} onInput={(e) => (product.value = e.target.value)} />
              </label>
              <label>
                客户原话
                <textarea
                  required
                  minLength={3}
                  value={quote.value}
                  onInput={(e) => (quote.value = e.target.value)}
                />
              </label>
              <label>
                来源 / 访谈时间
                <input
                  required
                  value={en.value && source.value === '客户访谈' ? 'Customer interview' : source.value}
                  onInput={(e) => (source.value = e.target.value)}
                />
              </label>
              <label>
                使用场景
                <input value={scenario.value} onInput={(e) => (scenario.value = e.target.value)} />
              </label>
              <label>
                新产品设计参考
                <textarea
                  value={reference.value}
                  onInput={(e) => (reference.value = e.target.value)}
                  placeholder="相同技术方向或部件结构的参考点；请与客户原话区分"
                />
              </label>
              <button disabled={busy.value}>保存反馈</button>
            </form>
          </article>
          {props.rows
            .filter((r) => r.kind === 'feedback')
            .slice()
            .reverse()
            .map((r) => (
              <article key={r.id}>
                <h3>
                  {r.data.product_name || '客户反馈'}{' '}
                  <small>{r.data.provenance === 'model' ? 'AI 摘录 · 待核对' : '人工录入'}</small>
                </h3>
                <RecordContent row={r} records={props.rows} />
              </article>
            ))}
        </>
      );
    };
  },
});
export default CustomerFeedback;
