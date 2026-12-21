<script setup>
import { ref, watch } from 'vue';
import { interfaceLanguage } from './i18n';

const props = defineProps(['document', 'mid', 'request']);
const points = ref([]);
const state = ref('');
const retry = ref(0);
watch(
  [() => props.document.id, () => props.document.can_summarize, interfaceLanguage, retry,
    () => props.document.facts.filter(f => f.status === 'verified').map(f => f.id).join(',')],
  async (_, previous, onCleanup) => {
    let active = true;
    onCleanup(() => { active = false; });
    points.value = [];
    state.value = '';
    if (!props.document.can_summarize) return;
    state.value = 'loading';
    try {
      const result = await props.request(
        `/company-directory/${props.mid}/documents/${props.document.id}/highlights?language=${interfaceLanguage.value}`, {});
      if (active) { points.value = result.points; state.value = 'ready'; }
    } catch {
      if (active) state.value = 'failed';
    }
  }, { immediate: true }
);
</script>

<template>
  <section class="performance-highlights">
    <h4>{{ points.length ? 'AI 性能摘要' : '已核对要点' }}</h4>
    <ul v-if="points.length">
      <li v-for="point in points" :key="point.text">{{ point.text }}</li>
    </ul>
    <ul v-else data-no-translate>
      <li v-for="fact in document.facts.filter(f => f.status === 'verified').slice(0, 6)" :key="fact.id">
        {{ fact.name }} · {{ fact.value }}
      </li>
    </ul>
    <small v-if="state === 'loading'" role="status">正在整理性能摘要…</small>
    <div v-if="state === 'failed'" role="status">
      <small>AI 摘要暂不可用，当前显示已核对的原始要点。</small>
      <button class="secondary" @click="retry++">重试摘要</button>
    </div>
  </section>
</template>

<style scoped>
.performance-highlights { margin: 1rem 0; padding: 1rem 1.2rem; background: var(--surface-soft, #f5f8fb); border-radius: 10px; }
.performance-highlights h4 { margin: 0 0 .5rem; }
.performance-highlights ul { margin: 0; padding-inline-start: 1.25rem; }
.performance-highlights li { padding: .2rem 0; line-height: 1.6; }
.performance-highlights button { margin-inline-start: .6rem; }
</style>
