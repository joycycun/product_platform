<script setup>
import { ref, computed, onMounted, nextTick } from 'vue';
const props = defineProps(['pid', 'request', 'refresh']);
const state = ref({ items: [], owners: [], tasks: [] }),
  view = ref('pending'),
  edit = ref(null),
  error = ref(''),
  busy = ref(false),
  notice = ref(''),
  panel = ref();
const fields = {
  feasibility: '可行性',
  recommendation: '实现建议',
  risks: '风险',
  dependencies: '依赖条件',
  questions: '待确认问题',
  conclusion: '评估结论',
};
const tracks = { software: '软件', hardware: '硬件', structure: '结构', general: '通用' };
const tabs = computed(() => ({
  pending: '我的待评估',
  submitted: '已提交',
  ...(state.value.manager ? { all: '全部评估' } : {}),
}));
const mine = computed(
  () => edit.value?.owner_id === state.value.user_id && edit.value?.previous_id && !edit.value?.manage,
);
const rows = (v) =>
  state.value.items.filter(
    (r) =>
      v === 'all' || (r.data.owner_id === state.value.user_id && !!r.data.submitted === (v === 'submitted')),
  );
const status = (d) => (d.submitted ? '已提交' : d.owner_id ? '待评估' : '未分配');
const path = '/projects/' + props.pid + '/technical-reviews';
async function load() {
  try {
    state.value = await props.request(path);
  } catch (e) {
    error.value = e.message;
  }
}
onMounted(async () => {
  await load();
  if (state.value.manager && !rows('pending').length) view.value = 'all';
});
async function open(r, manage) {
  error.value = notice.value = '';
  const d = r?.data || {};
  edit.value = {
    manage,
    automatic: d.automatic,
    previous_id: r?.id || '',
    title: d.title || '',
    detail: d.detail || '',
    track: d.track || 'software',
    owner_id: d.owner_id || '',
    task_id: d.task_id || '',
    ...Object.fromEntries(Object.keys(fields).map((k) => [k, d[k] || ''])),
  };
  await nextTick();
  panel.value.scrollIntoView({ block: 'center' });
  panel.value.querySelector('input:not(:disabled),textarea:not(:disabled),select:not(:disabled)')?.focus();
}
async function save(submitted) {
  if (busy.value) return;
  const { manage, automatic, ...body } = edit.value;
  if (submitted) {
    for (const k in fields)
      if (!body[k].trim()) {
        error.value = '请填写' + fields[k];
        panel.value.elements[k].focus();
        return;
      }
  }
  busy.value = true;
  error.value = '';
  try {
    await props.request(path, { ...body, submitted });
    edit.value = null;
    view.value = manage ? 'all' : submitted ? 'submitted' : 'pending';
    notice.value = manage
      ? body.owner_id
        ? '已分配给负责人'
        : '已保存，等待分配'
      : submitted
        ? '评估已提交'
        : '草稿已保存';
    await load();
    await props.refresh();
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <article class="flow">
    <header>
      <div>
        <h3>任务技术评估</h3>
        <p>研发任务分配后自动列入。补充问题可独立评估，也可关联已有任务。</p>
      </div>
      <button v-if="state.manager" :disabled="!!edit" @click="open(null, true)">＋ 新增评估项</button>
    </header>
    <div class="toolbar">
      <button
        v-for="(label, k) in tabs"
        :key="k"
        :aria-pressed="view === k"
        :class="{ secondary: view !== k }"
        @click="view = k"
      >
        {{ label }} · {{ rows(k).length }}
      </button>
    </div>
    <p v-if="view === 'all'">
      未分配 {{ rows('all').filter((r) => !r.data.owner_id).length }} · 待评估
      {{ rows('all').filter((r) => r.data.owner_id && !r.data.submitted).length }} · 已完成
      {{ rows('all').filter((r) => r.data.submitted).length }}
    </p>
    <p v-if="notice" role="status" class="notice">{{ notice }}</p>
    <form v-if="edit" ref="panel" @submit.prevent="save(!edit.manage)">
      <h3>{{ edit.manage ? (edit.previous_id ? '调整分配' : '新增评估项') : '填写技术评估' }}</h3>
      <template v-if="edit.manage">
        <label
          >评估主题<input v-model.trim="edit.title" :disabled="edit.automatic" required minlength="2"
        /></label>
        <label
          >说明<textarea v-model.trim="edit.detail" :disabled="edit.automatic" required minlength="2" />
        </label>
        <div class="grid">
          <label
            >所属方向<select v-model="edit.track" :disabled="edit.automatic">
              <option v-for="k in ['software', 'hardware', 'structure']" :value="k">{{ tracks[k] }}</option>
            </select></label
          >
          <label
            >负责人<select v-model="edit.owner_id">
              <option value="">稍后分配</option>
              <option v-for="u in state.owners" :value="u.id">{{ u.name }}</option>
            </select></label
          >
        </div>
        <label v-if="!edit.automatic"
          >关联任务（可选）<select v-model="edit.task_id">
            <option value="">独立评估项</option>
            <option v-for="t in state.tasks" :value="t.id">{{ t.data.title }}</option>
          </select></label
        >
        <p v-if="!state.owners.length">项目暂无研发成员，请管理员先配置项目研发权限。</p>
      </template>
      <template v-if="mine"
        ><b>{{ edit.title }}</b>
        <p>{{ edit.detail }}</p>
        <div class="grid">
          <label v-for="(label, k) in fields"
            >{{ label
            }}<textarea v-model="edit[k]" :name="k" :aria-invalid="!!error && !edit[k].trim()" required />
          </label></div
      ></template>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="toolbar">
        <button :disabled="busy">
          {{ edit.manage ? (edit.owner_id ? '保存并分配' : '保存为未分配') : '提交评估' }}
        </button>
        <button v-if="mine" type="button" class="secondary" :disabled="busy" @click="save(false)">
          保存草稿
        </button>
        <button
          type="button"
          class="secondary"
          :disabled="busy"
          @click="
            edit = null;
            error = '';
          "
        >
          取消
        </button>
      </div>
    </form>
    <p v-else-if="error" class="error">{{ error }}</p>
    <p v-if="!rows(view).length">当前列表暂无评估项。</p>
    <details v-for="r in rows(view)" :key="r.id">
      <summary>
        <span class="badge">{{ status(r.data) }}</span> {{ r.data.title }} · {{ tracks[r.data.track] }} ·
        {{ state.owners.find((u) => u.id === r.data.owner_id)?.name || '未分配' }}
      </summary>
      <p>{{ r.data.automatic ? '研发任务' : '补充评估' }} · {{ r.data.detail }}</p>
      <p v-if="r.data.task_id && !r.data.automatic">
        关联任务 · {{ state.tasks.find((t) => t.id === r.data.task_id)?.data.title || '已关联' }}
      </p>
      <a v-if="r.data.prd_id" :href="'/api/projects/' + pid + '/prd/' + r.data.prd_id + '/docx'"
        >下载引用的 PRD</a
      >
      <template v-if="r.data.submitted"
        ><p v-for="(label, k) in fields">
          <b>{{ label }}</b
          >　{{ r.data[k] }}
        </p>
        <small>{{ r.author }} · {{ new Date(r.created_at).toLocaleString() }}</small></template
      >
      <div v-else class="toolbar">
        <button v-if="r.data.owner_id === state.user_id" :disabled="!!edit" @click="open(r, false)">
          填写评估</button
        ><button v-if="state.manager" class="secondary" :disabled="!!edit" @click="open(r, true)">
          调整分配
        </button>
      </div>
    </details>
  </article>
</template>
<style>
.flow header,
.flow-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.flow form,
.flow-edit {
  background: #f7f9fe;
  border: 1px solid #d8e1fa;
  padding: 20px;
  border-radius: 14px;
  margin: 14px 0;
  scroll-margin-top: 100px;
}
.flow summary,
.flow-list summary {
  padding: 10px 0;
  cursor: pointer;
}
.flow h3,
.flow-head h3 {
  margin: 0;
}
.flow .toolbar {
  margin: 14px 0;
}
.flow textarea[aria-invalid='true'] {
  border-color: #bd342d;
}
</style>
