import { Teleport, shallowRef, watch, onUnmounted, onMounted, defineComponent } from 'vue';
let nextErrorId = 0;
export const fieldLabels = {
  name: '名称',
  title: '标题',
  description: '需求说明',
  content: '文档内容',
  owner: '负责人',
  reason: '理由',
  note: '修改说明',
  source: '来源',
  model: '型号',
  direction: '产品方向',
  scope: '功能范围',
  excluded_scope: '已知问题和注意事项',
  software_version: '软件版本',
  hardware_version: '硬件版本',
  structure_version: '结构版本',
  target_version: '目标版本',
  software: '软件',
  hardware: '硬件',
  interface: '软硬件接口',
  acceptance: '联合验收',
  file: '文件',
  password: '密码',
  plan_start: '计划开始',
  plan_end: '计划完成',
  target_users: '目标用户与场景',
  core_value: '核心价值',
  positioning: '定位与价位',
  design_principles: '体验和外观原则',
  constraints: '约束',
  rationale: '依据',
};
const prerequisites = {
  selection: {
    message: '尚未确认最终功能方案，请先在功能方案页面确认后再生成或导入 PRD。',
    page: 6,
    target: 'selection',
    label: '前往确认最终方案',
  },
  proposal: {
    message: '请先生成完整功能方案。',
    page: 6,
    target: 'selection',
    label: '前往功能方案',
  },
  baseline: {
    message: '请先选择 Premier 设计基准。',
    page: 3,
    target: 'baseline',
    label: '前往选择设计基准',
  },
  product_tone: {
    message: '请先确认产品基调。',
    page: 3,
    target: 'product_tone',
    label: '前往确认产品基调',
  },
  prd: {
    message: '请先保存 PRD 版本。',
    page: 7,
    target: 'prd',
    label: '前往保存 PRD',
  },
};
export function readableError(detail) {
  if (Array.isArray(detail))
    return detail
      .map((x) => `${fieldLabels[String(x.loc?.at(-1))] || '输入内容'}：${validationText(x)}`)
      .join('；');
  if (detail?.message) return detail.message;
  if (typeof detail === 'string') {
    const key = detail.match(/^请先完成：\s*(\w+)/)?.[1];
    return key ? prerequisites[key]?.message || '请先完成前置步骤。' : detail;
  }
  return '操作失败，请检查输入后重试';
}
function validationText(issue) {
  return (
    {
      missing: '请填写此项',
      string_too_short: `请至少填写 ${issue.ctx?.min_length || 1} 个字符`,
      string_too_long: `请勿超过 ${issue.ctx?.max_length || ''} 个字符`,
      literal_error: '请选择有效选项',
      value_error: '请检查填写内容',
      int_parsing: '请填写整数',
      float_parsing: '请填写数字',
      string_pattern_mismatch: '填写格式不正确',
    }[issue.type] || '请检查填写内容'
  );
}
let lastInteraction;
for (const type of ['click', 'change', 'submit'])
  document.addEventListener(
    type,
    (event) => {
      const target = type === 'submit' ? event.submitter || document.activeElement : event.target;
      if (target instanceof Element)
        lastInteraction = {
          element: target.closest('button,input,textarea,select') || target,
          time: Date.now(),
        };
    },
    true,
  );
export function validationOrigin() {
  return lastInteraction && Date.now() - lastInteraction.time < 1000 && lastInteraction.element.isConnected
    ? lastInteraction.element
    : document.activeElement;
}
export function reportValidation(detail, origin) {
  window.dispatchEvent(
    new CustomEvent('platform2-input-error', {
      detail: {
        detail,
        origin,
      },
    }),
  );
}
function reveal(el) {
  for (let p = el.parentElement; p; p = p.parentElement) if (p instanceof HTMLDetailsElement) p.open = true;
  el.scrollIntoView({
    block: 'center',
    behavior: 'smooth',
  });
  if (!el.hasAttribute('tabindex') && !el.matches('input,textarea,select,button')) el.tabIndex = -1;
  el.focus({
    preventScroll: true,
  });
}
export const ValidationFeedback = defineComponent({
  name: 'ValidationFeedback',
  inheritAttrs: false,
  props: ['context', 'onNavigate', 'availableTabs'],
  setup(props) {
    const previous = shallowRef([]);
    const hints = shallowRef([]);
    const destination = shallowRef();
    const remove = (h) => {
      h.element.classList.remove('field-invalid');
      h.element.removeAttribute('aria-invalid');
      if (h.previousDescription) h.element.setAttribute('aria-describedby', h.previousDescription);
      else h.element.removeAttribute('aria-describedby');
      h.slot.remove();
    };
    onMounted(() => {
      watch(
        [() => props.context],
        () => {
          hints.value = [];
        },
        {
          immediate: true,
          flush: 'pre',
        },
      );
      {
        function place(element, message, action) {
          const slot = document.createElement('span');
          slot.className = 'field-error-message';
          slot.id = 'field-error-' + ++nextErrorId;
          element.after(slot);
          return {
            element,
            message,
            action,
            slot,
            previousDescription:
              previous.value.find((h) => h.element === element)?.previousDescription ??
              (element.classList.contains('field-invalid') ? null : element.getAttribute('aria-describedby')),
          };
        }
        const receive = (event) => {
          const { detail, origin } = event.detail;
          const scope = origin?.closest('form') || origin?.closest('article') || origin?.parentElement;
          const fields = scope ? Array.from(scope.querySelectorAll('input,textarea,select')) : [];
          const found = [];
          if (Array.isArray(detail))
            for (const issue of detail) {
              const path = (issue.loc || []).filter((v) => !['body', 'query', 'path'].includes(v)).join('.');
              const leaf = String(issue.loc?.at(-1) || '');
              const element =
                fields.find((el) => el.getAttribute('data-field') === path || el.getAttribute('name') === path) ||
                fields.find((el) => el.getAttribute('name') === leaf) ||
                fields.find((el) => fieldLabels[leaf] && el.getAttribute('aria-label') === fieldLabels[leaf]);
              if (element && !found.some((h) => h.element === element))
                found.push(place(element, validationText(issue)));
            }
          if (!found.length && typeof detail === 'string' && /填写|不能为空|请选择|格式|至少|超过/.test(detail)) {
            for (const element of fields) {
              const key = element.getAttribute('name') || element.getAttribute('data-field') || '';
              const label = fieldLabels[key] || element.getAttribute('aria-label');
              if (label && detail.includes(label)) found.push(place(element, detail));
            }
          }
          const legacy = typeof detail === 'string' ? detail.match(/^请先完成：\s*(\w+)/)?.[1] : undefined;
          const action = detail?.action || (legacy ? prerequisites[legacy] : undefined);
          if (!found.length && origin instanceof HTMLElement && origin.isConnected)
            found.push(place(origin, readableError(detail), action));
          hints.value = found;
          if (found.length) reveal(found[0].element);
        };
        const invalid = (event) => {
          if (!(
            event.target instanceof HTMLInputElement ||
            event.target instanceof HTMLTextAreaElement ||
            event.target instanceof HTMLSelectElement
          ))
            return;
          const input = event.target;
          event.preventDefault();
          const message = input.validity.valueMissing
            ? '请填写此项'
            : input.validity.tooShort
              ? `请至少填写 ${'minLength' in input ? input.minLength : 1} 个字符`
              : '请检查填写格式';
          if (!hints.value.some((h) => h.element === input)) hints.value = [...hints.value, place(input, message)];
          requestAnimationFrame(() => {
            if (input.isConnected)
              reveal(input.form?.querySelector('input:invalid,textarea:invalid,select:invalid') || input);
          });
        };
        window.addEventListener('platform2-input-error', receive);
        document.addEventListener('invalid', invalid, true);
        onUnmounted(() => {
          window.removeEventListener('platform2-input-error', receive);
          document.removeEventListener('invalid', invalid, true);
        });
      }
      watch(
        [() => hints.value],
        () => {
          for (const old of previous.value) if (!hints.value.includes(old)) remove(old);
          previous.value = hints.value;
          for (const hint of hints.value) {
            hint.element.classList.add('field-invalid');
            hint.element.setAttribute('aria-invalid', 'true');
            hint.element.setAttribute('aria-describedby', hint.slot.id);
          }
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      {
        const clear = (e) => (hints.value = hints.value.filter((h) => h.element !== e.target));
        document.addEventListener('input', clear, true);
        document.addEventListener('change', clear, true);
        onUnmounted(() => {
          document.removeEventListener('input', clear, true);
          document.removeEventListener('change', clear, true);
          previous.value.forEach(remove);
        });
      }
      watch(
        [() => destination.value, () => props.context],
        (_, __, onCleanup) => {
          if (!destination.value) return;
          const target = destination.value;
          const mark = () => {
            const node =
              document.querySelector(`[data-error-target="${target.target}"]`) ||
              document.querySelector(`[data-error-fallback="${target.target}"]`);
            if (!node) return false;
            reportValidation(
              {
                message: target.message,
              },
              node,
            );
            destination.value = undefined;
            return true;
          };
          if (mark()) return;
          const observer = new MutationObserver(() => mark());
          observer.observe(document.getElementById('root'), {
            childList: true,
            subtree: true,
          });
          onCleanup(() => observer.disconnect());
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
          {hints.value.map((h) => (
            <Teleport to={h.slot} key={h.slot.id}>
              {
                <>
                  <span role="alert">{h.message}</span>
                  {h.action &&
                    (props.availableTabs.includes(h.action.page) ? (
                      <button
                        type="button"
                        class="secondary"
                        onClick={() => {
                          destination.value = {
                            ...h.action,
                            message: h.message,
                          };
                          props.onNavigate(h.action.page);
                        }}
                      >
                        {h.action.label || '前往处理'}
                      </button>
                    ) : (
                      <span>请联系有权限的负责人完成此步骤。</span>
                    ))}
                </>
              }
            </Teleport>
          ))}
        </>
      );
    };
  },
});
