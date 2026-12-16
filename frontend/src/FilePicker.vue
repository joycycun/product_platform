<script setup>
import { computed, ref, shallowRef, useId, watch } from 'vue';
import { UploadCloud, FileCheck2 } from 'lucide-vue-next';
import { interfaceLanguage } from './i18n';

defineOptions({ inheritAttrs: false });
const props = defineProps({
  maxMB: { type: Number, default: 20 },
  accept: String,
  selected: File,
  manual: Boolean,
});
const emit = defineEmits(['change']);
const defaultTypes =
  '.step,.stp,.iges,.igs,.stl,.dwg,.dxf,.sldprt,.sldasm,.fcstd,.3dm,.ipt,.iam,.prt,.asm,.pdf,.png,.jpg,.jpeg,.svg,.txt,.md,.json,.docx,.log,.csv,.xlsx,.bin,.hex,.zip';
const en = computed(() => interfaceLanguage.value === 'en');
const allowed = computed(() => props.accept ?? defaultTypes);
const formats = computed(() =>
  props.accept === undefined
    ? 'CAD, PDF, DOCX, XLSX, ZIP, …'
    : props.accept.replaceAll('.', '').toUpperCase().split(',').join(', '),
);
const input = ref(null);
const recent = shallowRef();
const file = computed(() => (props.manual ? props.selected : recent.value));
const errorId = useId();
const error = ref('');
const message = computed(() => {
  if (error.value === 'empty')
    return en.value ? 'The file is empty. Choose another file.' : '文件为空，请重新选择。';
  if (error.value === 'size')
    return en.value ? `Choose a file up to ${props.maxMB} MB.` : `请选择不超过 ${props.maxMB} MB 的文件。`;
  if (error.value === 'format')
    return (
      (en.value ? 'Unsupported format. Accepted formats: ' : '不支持此格式。可选格式：') +
      allowed.value.split(',').join(', ')
    );
  return '';
});
watch(
  () => props.selected,
  (selected) => {
    if (props.manual && !selected && input.value) input.value.value = '';
  },
);
function choose(event) {
  const element = event.currentTarget;
  const chosen = element.files?.[0];
  if (!chosen) return;
  const supported =
    !allowed.value ||
    allowed.value.split(',').some((ext) => chosen.name.toLowerCase().endsWith(ext.trim().toLowerCase()));
  error.value = !chosen.size ? 'empty' : chosen.size > props.maxMB * 1000000 ? 'size' : !supported ? 'format' : '';
  if (error.value) {
    element.value = '';
    recent.value = undefined;
    if (props.manual) emit('change', event);
    return;
  }
  if (!props.manual) recent.value = chosen;
  emit('change', event);
  if (!props.manual) element.value = '';
}
</script>

<template>
  <span class="file-picker">
    <span class="file-surface" data-no-translate>
      <FileCheck2 v-if="file" :size="21" /><UploadCloud v-else :size="21" />
      <span class="file-copy">
        <strong :title="file?.name">{{ file?.name || (en ? 'No file selected' : '尚未选择文件') }}</strong>
        <small
          >{{ file ? (file.size / 1000000).toFixed(2) + ' MB · ' : '' }}{{ formats && formats + ' · '
          }}{{ en ? 'Max ' : '最大 ' }}{{ maxMB }} MB</small
        >
      </span>
      <span class="file-action">{{
        file ? (en ? 'Change file' : '更换文件') : en ? 'Choose file' : '选择文件'
      }}</span>
    </span>
    <input
      v-bind="$attrs"
      ref="input"
      type="file"
      :accept="allowed || undefined"
      title=""
      :aria-invalid="error ? true : undefined"
      :aria-describedby="error ? errorId : undefined"
      @change="choose"
    />
    <span v-if="error" class="file-error" :id="errorId" role="alert" data-no-translate>{{ message }}</span>
  </span>
</template>
