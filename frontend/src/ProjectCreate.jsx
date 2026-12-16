import { shallowRef, computed, defineComponent } from 'vue';
const split = (value) =>
  Array.from(
    new Set(
      value
        .split(/[、,，;；]/)
        .map((x) => x.trim())
        .filter(Boolean),
    ),
  );
const ProjectCreate = defineComponent({
  name: 'ProjectCreate',
  inheritAttrs: false,
  props: ['request', 'onCreated', 'line'],
  setup(props) {
    const name = shallowRef('');
    const technical = shallowRef('');
    const components = shallowRef('');
    const constraints = shallowRef('');
    const scenario = shallowRef('');
    const market = shallowRef('');
    const start = shallowRef('');
    const end = shallowRef('');
    const model = shallowRef('');
    const owner = shallowRef('');
    const busy = shallowRef(false);
    const error = shallowRef('');
    const tech = computed(() => split(technical.value));
    const parts = computed(() => split(components.value));
    return () => {
      return (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            error.value = '';
            busy.value = true;
            try {
              const p = await props.request('/projects', {
                product_line: props.line,
                name: name.value,
                product_name: name.value,
                product_model: model.value,
                target_scenario: scenario.value,
                target_market: market.value,
                plan_start: start.value,
                plan_end: end.value,
                owner: owner.value,
                direction: [...tech.value, ...parts.value].join('、'),
                technical_keywords: tech.value,
                component_keywords: parts.value,
                constraints: constraints.value,
                project_type: 'new',
              });
              props.onCreated(p.id);
            } catch (e) {
              error.value = e.message;
            } finally {
              busy.value = false;
            }
          }}
        >
          <label>
            项目名称
            <input
              required
              minLength={2}
              name="name"
              value={name.value}
              onInput={(e) => (name.value = e.target.value)}
            />
          </label>
          <label>
            暂定型号
            <input name="product_model" value={model.value} onInput={(e) => (model.value = e.target.value)} />
          </label>
          <label>
            目标场景
            <input
              name="target_scenario"
              value={scenario.value}
              onInput={(e) => (scenario.value = e.target.value)}
            />
          </label>
          <label>
            目标市场
            <input name="target_market" value={market.value} onInput={(e) => (market.value = e.target.value)} />
          </label>
          <div class="grid">
            <label>
              计划开始
              <input
                type="date"
                name="plan_start"
                value={start.value}
                onInput={(e) => (start.value = e.target.value)}
              />
            </label>
            <label>
              计划完成
              <input type="date" name="plan_end" value={end.value} onInput={(e) => (end.value = e.target.value)} />
            </label>
          </div>
          <label>
            负责人
            <input name="owner" value={owner.value} onInput={(e) => (owner.value = e.target.value)} />
          </label>
          <label>
            主要技术方向关键词（用、分隔）
            <input
              required
              name="technical_keywords"
              value={technical.value}
              onInput={(e) => (technical.value = e.target.value)}
              placeholder={props.line === 'PBX' ? 'SIP通信、统一通信、Web管理' : 'SIP广播、网络音频、声学告警'}
            />
          </label>
          <label>
            {props.line === 'PBX' ? '软件模块／复用平台关键词（用、分隔）' : '产品涵盖部件关键词（用、分隔）'}
            <input
              required
              name="component_keywords"
              value={components.value}
              onInput={(e) => (components.value = e.target.value)}
              placeholder={props.line === 'PBX' ? '管理后台、移动App、现有PBX平台' : '扬声器、警示灯、主控板'}
            />
          </label>
          <p>
            识别的技术方向：{tech.value.join('、') || '待填写'}；产品部件：{parts.value.join('、') || '待填写'}
          </p>
          <label>
            技术 / 成本 / 时间约束
            <textarea
              name="constraints"
              value={constraints.value}
              onInput={(e) => (constraints.value = e.target.value)}
            />
          </label>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <button disabled={busy.value || !tech.value.length || !parts.value.length}>创建项目</button>
        </form>
      );
    };
  },
});
export default ProjectCreate;
