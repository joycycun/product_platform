<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { Sparkles, GitMerge } from 'lucide-vue-next';
import { fields, trackNames, taskApi, sectionList } from './engineeringTasks';
import TaskSource from './TaskSource.vue';

const props = defineProps({
  pid: String,
  request: Function,
  refresh: Function,
  mode: String,
  analysis: Object,
  rows: Array,
  tasks: Array,
});
const api = taskApi(props.request, props.pid);
const state = ref(),
  error = ref(''),
  notice = ref(''),
  busy = ref(false),
  selected = ref([]),
  editing = ref(''),
  form = ref({});
const drafts = computed(() => state.value?.drafts || []);
const index = computed(() => new Map([...props.tasks, ...drafts.value].map((r) => [r.id, r])));
const batches = computed(() => [...new Set(drafts.value.map((r) => r.batch))]);
const manual = ref({});
const comparisons = (row) =>
  [...new Set([...row.matches, manual.value[row.id]])].map((id) => index.value.get(id)).filter(Boolean);
function basisNames(data) {
  const plan = props.rows.find((r) => r.id === data.proposal_id);
  const ids = data.features?.flatMap((i) => plan?.data.features[i]?.need_ids || []) || data.need_ids || [];
  return (
    props.rows
      .filter((r) => ids.includes(r.id))
      .map((r) => r.data.title)
      .join('、') || '—'
  );
}
const assignedOverlap = (row) => comparisons(row).some((r) => r.kind === 'work_item');
const proposed = computed(() => drafts.value.filter((r) => r.batch === batches.value[0]));
const overlap = computed(() => proposed.value.filter((r) => comparisons(r).length).length);
const titles = (d) =>
  state.value.chapters[d.prd_id] || sectionList(props.rows.find((r) => r.id === d.prd_id)).map((x) => x.title);
function display(d, key) {
  if (key === 'track') return trackNames[d.track] || '—';
  if (key === 'sections') return d.sections?.map((i) => titles(d)[i]).join('、') || '待确认';
  return d[key] || '—';
}
function changes(row, old) {
  return Object.keys(fields).filter((key) => display(row.data, key) !== display(old.data, key));
}
function edit(row) {
  form.value = Object.fromEntries(Object.keys(fields).map((key) => [key, row.data[key]]));
  editing.value = row.id;
}
async function load() {
  state.value = await api.list();
  selected.value = [];
  editing.value = '';
}
async function run(fn) {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  notice.value = '';
  try {
    await fn();
    await load();
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => run(async () => {}));
const parsing = computed(() => ['running', 'queued'].includes(props.analysis?.status));
watch(parsing, async (active, previous) => {
  if (previous && !active && props.analysis?.status === 'completed') {
    try {
      state.value = await api.list();
    } catch (e) {
      error.value = e.message;
    }
  }
});
function generate() {
  run(async () => {
    await api.generate(props.mode);
    notice.value = '已生成新批次，已有任务和草案保持不变。';
  });
}
function change(action, ids, values = {}) {
  run(async () => {
    const revisions = Object.fromEntries(ids.map((id) => [id, index.value.get(id).revision]));
    await api.change({ action, revisions, ...values });
    if (action === 'assign') {
      notice.value = '已分配并创建正式任务，可在候选部件评估查看推荐';
      await props.refresh();
    }
    if (action === 'merge') notice.value = '已合并，请核对分类、标题和依赖关系。';
    if (action === 'edit') notice.value = '草案已保存';
  });
}
function assign(row, event) {
  const values = new FormData(event.currentTarget);
  change('assign', [row.id], {
    owner_id: values.get('owner_id'),
    target_version: values.get('target_version'),
    confirm_similar: values.has('confirm_similar'),
  });
}
</script>
<template>
  <article v-if="state?.can_manage || error" class="drafts">
    <div v-if="state?.can_manage" class="draft-top">
      <h3>研发任务草案</h3>
      <button type="button" :disabled="busy || !!editing || parsing" @click="generate">
        <Sparkles :size="16" />从功能方案和 PRD 生成任务
      </button>
    </div>
    <p role="status" v-if="parsing">正在解析已批准的 PRD 并生成研发草案…</p>
    <p v-if="analysis?.status === 'failed'" class="error">PRD 已保存，解析失败。{{ analysis.error }}</p>
    <p v-if="analysis && !analysis.scope_approved" class="notice">分配任务前还需确认需求范围。</p>
    <p>依据已确认功能方案和已批准 PRD，分配后才创建正式任务。规格缺少依据时标为待确认。</p>
    <p v-if="mode === 'demo'" class="notice">演示模式使用模板，切换到真实搜索 / 模型后使用 AI 分析。</p>
    <p v-if="busy" role="status">正在处理，请稍候…</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <div v-if="error" role="alert" class="error">
      {{ error }} <button class="secondary" @click="run(async () => {})">刷新草案</button>
    </div>
    <template v-if="drafts.length">
      <div class="draft-tools">
        <span>本批新增</span><b>{{ proposed.length - overlap }}</b> <span>需对比</span><b>{{ overlap }}</b>
        <span>全部待分配</span><b>{{ drafts.length }}</b>
        <button
          class="secondary"
          :disabled="busy || !!editing || selected.length < 2"
          @click="change('merge', selected)"
        >
          <GitMerge :size="16" />合并所选草案
        </button>
      </div>
      <small v-if="selected.length">以首选草案的标题和分类合并，保留各项来源及最高优先级。</small>
      <details v-for="batch in batches" :key="batch" class="draft-batch" :open="batch === batches[0]">
        <summary>
          <span>{{ batch === batches[0] ? '最新待分配批次' : '历史待分配批次' }}</span> ·
          {{ new Date(drafts.find((r) => r.batch === batch).data.generated_at).toLocaleString() }}
        </summary>
        <div v-for="row in drafts.filter((r) => r.batch === batch)" :key="row.id" class="draft-row">
          <input
            type="checkbox"
            v-model="selected"
            :value="row.id"
            :disabled="busy || !!editing"
            :aria-label="row.data.title"
          />
          <details>
            <summary>
              <span class="draft-track">{{ trackNames[row.data.track] }}</span> {{ row.data.priority }} ·
              <strong>{{ row.data.title }}</strong>
              <span class="badge" v-if="row.data.mode === 'demo'">演示</span>
              <span class="badge" v-if="row.data.edited">人工修订</span>
              <span v-if="comparisons(row).length" class="draft-match">需对比</span>
            </summary>
            <TaskSource :rows="rows" :pid="pid" :task="row.data" :compact="editing === row.id" />
            <label v-if="tasks.length"
              >与其他正式任务对比
              <select v-model="manual[row.id]">
                <option :value="undefined">自动匹配</option>
                <option v-for="t in tasks" :key="t.id" :value="t.id">
                  {{ t.data.title }} · {{ t.data.owner }}
                </option>
              </select>
            </label>
            <div v-for="old in comparisons(row)" :key="old.id" class="draft-diff">
              <strong>{{ old.kind === 'work_item' ? '已有任务' : '已有草案' }}</strong> · {{ old.data.title }}
              <span v-if="old.data.owner"> · {{ old.data.owner }}</span>
              <span v-if="old.data.status && old.data.status !== 'open'"> · <b>已进入执行流程</b></span>
              <p v-if="old.data.prd_id !== row.data.prd_id || old.data.proposal_id !== row.data.proposal_id">
                设计依据不同
              </p>
              <div v-if="basisNames(row.data) !== basisNames(old.data)" class="draft-change">
                <b>关联需求</b>
                <div>{{ basisNames(old.data) }}</div>
                <div>{{ basisNames(row.data) }}</div>
              </div>
              <div v-for="key in changes(row, old)" :key="key" class="draft-change">
                <b>{{ fields[key] }}</b>
                <div>
                  <small>已有</small>
                  <p>{{ display(old.data, key) }}</p>
                </div>
                <div>
                  <small>本次</small>
                  <p>{{ display(row.data, key) }}</p>
                </div>
              </div>
              <p
                v-if="
                  !changes(row, old).length &&
                  basisNames(row.data) === basisNames(old.data) &&
                  old.data.prd_id === row.data.prd_id &&
                  old.data.proposal_id === row.data.proposal_id
                "
              >
                任务内容一致，可忽略此草案。
              </p>
            </div>
            <form v-if="editing === row.id" @submit.prevent="change('edit', [row.id], { task: form })">
              <label>任务名称<input v-model.trim="form.title" required minlength="2" maxlength="200" /></label>
              <div class="grid">
                <label
                  >任务分类<select v-model="form.track">
                    <option v-for="(label, value) in trackNames" :key="value" :value="value">{{ label }}</option>
                  </select></label
                >
                <label
                  >优先级<select v-model="form.priority">
                    <option v-for="v in ['P0', 'P1', 'P2', 'P3']" :key="v" :value="v">{{ v }}</option>
                  </select></label
                >
              </div>
              <label
                v-for="key in ['detail', 'deliverables', 'acceptance', 'dependencies', 'specifications']"
                :key="key"
                >{{ fields[key] }}<textarea v-model.trim="form[key]" required />
              </label>
              <fieldset>
                <legend>PRD 章节</legend>
                <label v-for="(title, i) in titles(row.data)" :key="i" class="check"
                  ><input type="checkbox" v-model="form.sections" :value="i" />{{ title }}</label
                >
              </fieldset>
              <button :disabled="busy">保存草案</button>
              <button type="button" class="secondary" @click="editing = ''">取消</button>
            </form>
            <template v-else>
              <h4>工作内容</h4>
              <p class="draft-content">{{ row.data.detail }}</p>
              <button class="secondary" :disabled="busy || !!editing" @click="edit(row)">编辑草案</button>
              <button class="secondary" :disabled="busy || !!editing" @click="change('dismiss', [row.id])">
                忽略草案
              </button>
              <form class="draft-assign" @submit.prevent="assign(row, $event)">
                <label
                  >任务负责人<select required name="owner_id">
                    <option value="">选择项目研发成员</option>
                    <option v-for="person in state.members" :key="person.id" :value="person.id">
                      {{ person.name }}
                    </option>
                  </select></label
                >
                <label>目标版本<input name="target_version" maxlength="120" required /></label>
                <label v-if="assignedOverlap(row)" class="check"
                  ><input type="checkbox" name="confirm_similar" required />已核对差异，仍需另建任务</label
                >
                <button :disabled="busy || !!editing || !state.members.length">分配并创建任务</button>
              </form>
              <p v-if="!state.members.length" class="notice">请先为项目配置研发成员。</p>
            </template>
          </details>
        </div>
      </details>
    </template>
  </article>
</template>
<style scoped>
.draft-top,
.draft-tools,
.draft-assign,
.drafts button {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.drafts button {
  display: inline-flex;
}
.draft-top {
  justify-content: space-between;
}
.draft-top h3 {
  margin: 0;
}
.draft-tools {
  background: #eef3ff;
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 14px;
}
.draft-tools b {
  color: #264aca;
  font-size: 18px;
  margin-right: 12px;
}
.draft-tools button {
  margin-left: auto;
}
.draft-batch {
  padding: 10px;
  border: none;
  background: #f7f9fe;
}
.draft-batch details {
  background: white;
}
.draft-batch h4 {
  margin: 16px 0 7px;
  font-size: 13px;
  color: #607193;
}
.draft-row {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr);
  align-items: start;
  gap: 8px;
}
.draft-row > input {
  margin: 23px 0 0;
  width: 16px;
  height: 16px;
}
.draft-row > details {
  margin: 4px 0;
  padding: 13px;
}
.draft-track,
.draft-match {
  display: inline-block;
  padding: 3px 8px;
  background: #edf3ff;
  color: #2a51cb;
  border-radius: 6px;
  font-size: 12px;
  margin-right: 6px;
}
.draft-match {
  background: #fff2d9;
  color: #95550c;
}
.draft-diff {
  margin: 12px 0;
  padding: 14px;
  background: #f6f8fc;
  border-radius: 10px;
  font-size: 14px;
}
.draft-change {
  display: grid;
  grid-template-columns: 18% 1fr 1fr;
  gap: 14px;
  margin-top: 10px;
  border-top: 1px solid var(--line);
  padding-top: 9px;
}
.draft-change p,
.draft-content {
  white-space: pre-wrap;
  margin: 0;
}
.draft-assign {
  align-items: end;
  border-top: 1px solid var(--line);
  padding-top: 12px;
  margin-top: 12px;
}
.draft-assign label {
  margin: 0;
  flex: 1 1 170px;
}
.draft-assign select {
  display: block;
  width: 100%;
}
.draft-assign button {
  margin: 0;
}
.draft-row textarea {
  min-height: 72px;
}
@media (max-width: 640px) {
  .draft-change {
    grid-template-columns: 1fr;
  }
  .drafts {
    padding: 12px;
  }
  .draft-row {
    gap: 2px;
  }
}
</style>
