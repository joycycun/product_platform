<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { Sparkles } from 'lucide-vue-next';
import { trackNames } from './engineeringTasks';
const props = defineProps({ pid: String, request: Function, mode: String });
const root = '/projects/' + props.pid + '/part-choices';
const state = ref(),
  error = ref(''),
  busy = ref(false),
  scope = ref('all'),
  forms = ref({}),
  notice = ref('');
const labels = { adopt: '采用', defer: '暂不采用', request: '需补充资料' };
const changes = { added: '新增', changed: '变化', invalid: '失效', same: '无变化' };
const tasks = computed(() => state.value?.tasks.filter((t) => scope.value === 'all' || t.mine) || []);
const working = (t) => ['queued', 'running'].includes(t.job?.status);
const latest = (r) => r.decisions.at(-1);
const params = (p) =>
  p.facts
    .filter((f) => f.kind !== 'component')
    .map((f) => f.name + ' ' + f.value)
    .join(' · ') || '待核实';
let timer,
  disposed = false;
async function load() {
  clearTimeout(timer);
  try {
    const data = await props.request(root);
    if (disposed) return;
    state.value = data;
    for (const t of data.tasks) for (const r of t.choices) forms.value[r.id] ??= { result: '', reason: '' };
    if (data.tasks.some(working)) timer = setTimeout(load, 3000);
  } catch (e) {
    error.value = e.message;
  }
}
onMounted(load);
onUnmounted(() => {
  disposed = true;
  clearTimeout(timer);
});
async function act(path, body, id) {
  if (busy.value) return;
  busy.value = true;
  error.value = notice.value = '';
  try {
    await props.request(root + path, body);
    if (id) {
      forms.value[id] = { result: '', reason: '' };
      notice.value = '评估结论已保存';
    }
    await load();
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <section class="parts">
    <article>
      <div class="flow-head">
        <h3><Sparkles :size="17" /> 候选部件智能推荐</h3>
        <div class="toolbar">
          <button v-if="state?.manager" class="secondary" @click="scope = scope === 'all' ? 'mine' : 'all'">
            {{ scope === 'all' ? '只看我的任务' : '全部任务' }}</button
          ><button class="secondary" @click="load">刷新</button>
        </div>
      </div>
      <p>按任务匹配已批准 PRD、功能方案与知识库资料。采用前请核对原件，补充资料后可重新分析。</p>
      <p v-if="state && !tasks.length">暂无分配给项目研发成员的任务。</p>
      <p v-else-if="state && !state.eligible" class="notice">
        暂无已核对并允许 AI 使用的部件资料。请在公司知识库核对部件型号、原文和授权。
      </p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
    </article>
    <article v-for="t in tasks" :key="t.task_id">
      <div class="flow-head">
        <div>
          <small>{{ trackNames[t.track] || t.track }} · {{ t.owner }}</small>
          <h3>{{ t.title }}</h3>
        </div>
        <button
          class="secondary"
          :disabled="working(t) || busy"
          @click="act('/analyze', { task_id: t.task_id, mode: mode })"
        >
          {{ working(t) ? '分析中…' : t.analysis ? '重新分析' : '分析候选部件' }}
        </button>
      </div>
      <p v-if="t.stale" class="error">任务或已批准 PRD 已更新，请重新分析。以下为历史推荐。</p>
      <p v-if="t.job?.status === 'failed'" class="error">{{ t.job.error }}</p>
      <p v-if="t.analysis">
        <a :href="'/api/projects/' + pid + '/prd/' + t.analysis.prd_id + '/docx'">分析依据 PRD</a> ·
        {{ new Date(t.analysis.analyzed_at).toLocaleString() }}
        <span v-if="t.analysis.mode === 'demo'" class="badge">演示</span>
      </p>
      <p v-if="t.analysis && !t.choices.length">没有匹配的可见部件。</p>
      <details v-for="r in t.choices" :key="r.id" class="choice">
        <summary>
          <strong>{{ r.part.model }} · {{ r.part.name }}</strong>
          <span class="badge">{{ changes[r.change] }}</span>
          <span v-if="r.part.pending" class="pending">资料未全部核对</span>
          <span v-if="r.change !== 'invalid'">{{
            latest(r)
              ? labels[latest(r).result]
              : r.part.method === 'ai'
                ? 'AI 推荐 · 待技术评估'
                : '本地匹配 · 待技术评估'
          }}</span>
        </summary>
        <p v-if="r.outdated" class="error">资料状态已变化，请重新分析。</p>
        <dl>
          <dt>来自产品</dt>
          <dd>{{ r.part.product }} · {{ r.part.product_model }}</dd>
          <dt>推荐用途</dt>
          <dd>{{ r.part.feature }}</dd>
          <dt>功能要求</dt>
          <dd>{{r.part.requirement}}</dd>
          <dt>匹配依据</dt>
          <dd>
            {{
              r.part.method === 'withdrawn'
                ? '原依据已撤回'
                : r.part.method === 'ai'
                  ? r.part.facts[r.part.proof].quote
                  : '任务或关联功能包含该部件名称或型号'
            }}
            <span v-if="r.part.facts[r.part.proof]?.page"> · p. {{ r.part.facts[r.part.proof].page }}</span>
          </dd>
          <dt>已知参数</dt>
          <dd>{{ params(r.part) }}</dd>
          <dt>缺失信息</dt>
          <dd>{{ r.part.missing.join('、') || '待核实' }}</dd>
          <dt>可能不匹配</dt>
          <dd>{{ r.part.risks.join('、') || '待核实' }}</dd>
          <dt>资料来源</dt>
          <dd>
            <a v-if="r.part.url" :href="r.part.url">{{ r.part.title }}</a
            ><span v-else>{{ r.part.title }} · 未附原件</span
            ><span v-if="r.part.version"> · v{{ r.part.version }}</span>
          </dd>
        </dl>
        <details v-if="r.previous">
          <summary>比较上次推荐</summary>
          <p>{{ r.previous.product }} · {{ r.previous.feature }} · v{{ r.previous.version }}</p>
          <p>{{ r.previous.requirement }}</p>
          <p>{{ params(r.previous) }}</p>
          <p>
            {{ r.previous.missing.join('、') || '待核实' }} / {{ r.previous.risks.join('、') || '待核实' }}
          </p>
        </details>
        <p v-for="d in r.decisions.slice().reverse()">
          <b>{{ labels[d.result] }}</b> · {{ d.reason }} · {{ d.author }} ·
          {{ new Date(d.created_at).toLocaleString() }}<span v-if="d.version"> · v{{ d.version }}</span>
        </p>
        <p
          v-if="latest(r) && latest(r).revision !== t.analysis.revision && r.change !== 'same'"
          class="notice"
        >
          以上结论来自先前分析，请核对变化。
        </p>
        <form
          v-if="t.mine && !t.stale && !r.outdated && r.change !== 'invalid'"
          @submit.prevent="
            act('/' + r.id + '/decision', { ...forms[r.id], revision: t.analysis.revision }, r.id)
          "
        >
          <label
            >评估结论<select required v-model="forms[r.id].result">
              <option value="">请选择</option>
              <option
                v-for="(label, key) in labels"
                :value="key"
                :disabled="key === 'adopt' && !r.part.facts.length"
              >
                {{ label }}
              </option>
            </select></label
          >
          <label>原因<textarea required maxlength="2000" v-model.trim="forms[r.id].reason" /></label
          ><button :disabled="busy || working(t)">提交部件评估</button>
        </form>
      </details>
    </article>
  </section>
</template>
<style scoped>
.parts h3 {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 6px 0;
}
.choice summary {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  cursor: pointer;
  padding: 10px;
}
.choice summary::before {
  content: '▸';
}
.choice[open] > summary::before {
  content: '▾';
}
.choice strong {
  margin-right: auto;
}
.pending {
  background: #fff1ce;
  color: #814100;
  font-weight: 700;
  padding: 5px 10px;
  border-radius: 6px;
}
dl {
  display: grid;
  grid-template-columns: minmax(80px, 14%) 1fr;
  gap: 12px;
  padding: 16px;
  background: #f6f8fc;
  border-radius: 12px;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
dt {
  color: #536582;
}
.choice form {
  padding: 16px;
  border-left: 3px solid #4164eb;
}
</style>
