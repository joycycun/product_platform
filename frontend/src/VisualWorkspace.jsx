import {
  ArrowUpRight,
  BookOpen,
  Box,
  CheckCircle2,
  Code2,
  Headphones,
  LayoutGrid,
  PenLine,
  Rocket,
} from 'lucide-vue-next';
const icons = [LayoutGrid, Box, PenLine, Code2, CheckCircle2, Rocket, Headphones, BookOpen];
const descriptions = {
  1: {
    english: 'PRODUCT PORTFOLIO',
    summary: '统一查看产品档案、项目与版本，以及它们在生命周期中的位置。',
    hint: '从产品档案进入项目、历史资料与正式版本。',
    stage: '产品与项目',
  },
  2: {
    english: 'PRODUCT DESIGN',
    summary: '从竞品与客户需求出发，形成有依据的功能方案和 PRD。',
    hint: '先确认需求和基准，再推进功能方案与 PRD。',
    stage: '需求与方案',
  },
  3: {
    english: 'ENGINEERING',
    summary: '分配研发任务，跟踪评估、设计文件、评审和测试移交。',
    hint: '在测试移交记录交付版本、功能范围和已知问题。',
    stage: '研发与设计',
  },
  4: {
    english: 'QUALITY ASSURANCE',
    summary: '为单个产品规划测试流程，读取 Excel 结果并追踪未通过项。',
    hint: '设备信息与功能点形成测试任务；失败项自动进入问题处理。',
    stage: '测试与问题',
  },
  5: {
    english: 'RELEASE',
    summary: '产品设计完成后，与研发并行准备发布资料，再完成评审与正式发布。',
    hint: '按 Excel 分配资料、负责人和截止日期，上传后自动完成。',
    stage: '准备与发布',
  },
  6: {
    english: 'IN MARKET',
    summary: '收集在售反馈，管理问题和版本改进，发起下一轮迭代。',
    hint: '把真实使用反馈带回产品设计。',
    stage: '反馈与迭代',
  },
  7: {
    english: 'KNOWLEDGE BASE',
    summary: '沉淀已有产品资料与可复用部件，核对来源并控制 AI 使用。',
    hint: '引用准确的资料版本，让产品决策可追溯。',
    stage: '资料与部件',
  },
};
export function NavigationIcon({ index, size = 19 }) {
  const Icon = icons[index] || LayoutGrid;
  return <Icon size={size} strokeWidth={1.8} aria-hidden="true" />;
}
export function ModuleIntro({ index, title, line, project, pages, activeTab, onNavigate }) {
  const copy =
    line === 'PBX' && [2, 3, 4, 5].includes(index)
      ? {
          ...descriptions[index],
          ...{
            2: {
              summary: '规划软件范围、用户流程与界面，形成完整功能方案和 PRD。',
              hint: '默认复用硬件平台，明确 Web、App、服务端和接口范围。',
            },
            3: {
              summary: '跟踪前端、后端、App、接口和部署任务，评审软件设计文件。',
              hint: '在测试移交记录软件版本与已知问题；硬件变更按需记录。',
            },
            4: {
              summary: '验证软件功能、权限、接口、兼容性与升级回滚。',
              hint: '冻结软件版本与测试环境，导入 Excel 结果并追踪问题。',
            },
            5: {
              summary: '并行准备软件发布资料，锁定软件版本、升级与回滚依据。',
              hint: '复用硬件时无需填写新的硬件与结构版本。',
            },
          }[index],
        }
      : descriptions[index];
  if (!copy) return null;
  return (
    <div class="module-intro">
      <section class="module-flow-card" aria-label={title + '业务流程'}>
        <div class="module-summary">
          <p>{copy.summary}</p>
          <span>{pages.length} 个工作区</span>
        </div>
        <select
          class="compact-workspace"
          aria-label="选择工作区"
          value={activeTab}
          onChange={(e) => onNavigate(Number(e.target.value))}
        >
          {pages.map((page) => (
            <option key={page.id} value={page.id}>
              {page.label}
            </option>
          ))}
        </select>
        <div class="subnav" aria-label="二级菜单">
          {pages.map((page) => (
            <button
              key={page.id}
              class={activeTab === page.id ? 'active' : 'secondary'}
              onClick={() => onNavigate(page.id)}
              aria-current={activeTab === page.id ? 'page' : undefined}
            >
              {page.label}
            </button>
          ))}
        </div>
      </section>
      <div class="module-current">
        <h2>{pages.find((page) => page.id === activeTab)?.label || copy.stage}</h2>
        <span>{project || copy.hint}</span>
      </div>
    </div>
  );
}
export function JourneyCards({ groups, onNavigate }) {
  return (
    <div class="journey-cards">
      {groups
        .filter((group) => group.index >= 2)
        .map((group) => (
          <button
            key={group.label}
            class="journey-card"
            data-module={group.index}
            onClick={() => onNavigate(group.pages[0].id)}
          >
            <span class="journey-icon">
              <NavigationIcon index={group.index} />
            </span>
            <strong>{group.label}</strong>
            <small>{descriptions[group.index]?.stage}</small>
            <ArrowUpRight class="journey-arrow" size={16} aria-hidden="true" />
          </button>
        ))}
    </div>
  );
}
