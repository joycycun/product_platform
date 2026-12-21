<script setup>
import { computed, ref } from 'vue';
import { ExternalLink, X } from 'lucide-vue-next';
import { fields, sectionList } from './engineeringTasks';
const props = defineProps({ task: Object, rows: Array, pid: String, compact: Boolean });
const find = (kind) => props.rows.filter((r) => r.kind === kind);
const plan = computed(() => find('proposal').find((r) => r.id === props.task.proposal_id));
const prd = computed(() => find('prd').find((r) => r.id === props.task.prd_id));
const version = computed(
  () => prd.value?.data.version || find('prd').findIndex((r) => r.id === props.task.prd_id) + 1,
);
const features = computed(() => props.task.features.map((i) => plan.value?.data.features[i]).filter(Boolean));
const needs = computed(() => find('need').filter((n) => features.value.some((f) => f.need_ids.includes(n.id))));
const sections = computed(() => sectionList(prd.value));
const dialog = ref();
const source = ref('');
function open(type) {
  source.value = type;
  dialog.value.showModal();
}
</script>
<template>
  <div class="task-sources">
    <div class="source-links">
      <button v-if="plan" type="button" class="secondary" @click="open('plan')">
        <ExternalLink :size="14" />功能方案
      </button>
      <button v-if="prd" type="button" class="secondary" @click="open('prd')">
        <ExternalLink :size="14" />PRD v{{ version }}
      </button>
      <span v-if="!compact">{{ task.priority }}</span>
    </div>
    <dl>
      <dt>所属功能</dt>
      <dd>{{ features.map((f) => f.name).join('、') || '待确认' }}</dd>
      <dt>关联需求</dt>
      <dd>{{ needs.map((n) => n.data.title).join('、') || '待确认' }}</dd>
      <dt>PRD 章节</dt>
      <dd>
        {{
          task.sections
            .map((i) => sections[i]?.title)
            .filter(Boolean)
            .join('、') || '待确认'
        }}
      </dd>
      <template v-if="!compact">
        <template v-for="key in ['deliverables', 'acceptance', 'dependencies', 'specifications']" :key="key">
          <dt>{{ fields[key] }}</dt>
          <dd>{{ task[key] }}</dd>
        </template>
      </template>
    </dl>
    <dialog ref="dialog" class="source-dialog">
      <button type="button" class="secondary" aria-label="关闭" @click="dialog.close()"><X :size="16" /></button>
      <template v-if="source === 'plan' && plan">
        <h3>{{ plan.data.name }}</h3>
        <p v-for="(f, i) in features" :key="i">
          <strong>{{ f.name }}</strong> · {{ f.our_behavior }}
        </p>
        <div class="source-text">{{ plan.data.document }}</div>
      </template>
      <template v-if="source === 'prd' && prd">
        <h3>PRD v{{ version }}</h3>
        <a :href="'/api/projects/' + pid + '/prd/' + prd.id + '/docx'">下载 PRD 原文</a>
        <div v-for="index in task.sections" :key="index" class="source-text">{{ sections[index]?.text }}</div>
        <details>
          <summary>完整 PRD</summary>
          <div class="source-text">{{ prd.data.content }}</div>
        </details>
      </template>
    </dialog>
  </div>
</template>
<style>
.task-sources dl {
  display: grid;
  grid-template-columns: minmax(90px, 18%) 1fr;
  gap: 8px 14px;
  font-size: 14px;
}
.task-sources dt {
  color: var(--muted);
}
.task-sources dd,
.source-text {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.source-links {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.source-links button.secondary {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 30px;
  padding: 5px 10px;
  color: var(--accent);
}
.source-dialog {
  width: min(760px, 92vw);
  max-height: 80vh;
  border: 0;
  border-radius: 18px;
  padding: 24px;
  color: var(--ink);
}
.source-dialog::backdrop {
  background: #11214370;
}
.source-dialog > button {
  float: right;
}
.source-text {
  margin: 16px 0;
  font-size: 15px;
  line-height: 1.85;
}
</style>
