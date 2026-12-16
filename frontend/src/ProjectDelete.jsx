import { shallowRef, defineComponent } from 'vue';
const ProjectDelete = defineComponent({
  name: 'ProjectDelete',
  inheritAttrs: false,
  props: ['project', 'request', 'onDeleted'],
  setup(props) {
    const typed = shallowRef('');
    const busy = shallowRef(false);
    const error = shallowRef('');
    return () => {
      return (
        <details class="project-delete" key={props.project.id}>
          <summary>删除整个项目</summary>
          <p>
            这会永久删除该项目的需求、方案、PRD、评审、反馈、任务、上传文件及其他项目中指向它的资料引用。删除后无法恢复。
          </p>
          <label>
            输入项目名称以确认删除
            <input value={typed.value} onInput={(e) => (typed.value = e.target.value)} autoComplete="off" />
          </label>
          {error.value && (
            <p class="error" role="alert">
              {error.value}
            </p>
          )}
          <button
            class="danger"
            disabled={busy.value || typed.value !== props.project.name}
            onClick={async () => {
              busy.value = true;
              error.value = '';
              try {
                await props.request('/projects/' + props.project.id, undefined, 'DELETE');
                await props.onDeleted();
              } catch (e) {
                error.value = e.message;
              } finally {
                busy.value = false;
              }
            }}
          >
            永久删除项目
          </button>
        </details>
      );
    };
  },
});
export default ProjectDelete;
