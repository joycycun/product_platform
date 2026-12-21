import ProjectPicker from './ProjectPicker.vue';
import PartChoices from './PartChoices.vue';
import TechnicalReviews from './TechnicalReviews.vue';
import { shallowRef, computed, watch, onUnmounted, onMounted, defineComponent, Fragment } from 'vue';
import FilePicker from './FilePicker.vue';
import { ValidationFeedback, readableError, reportValidation, validationOrigin } from './ValidationFeedback';
import { PrdFiles } from './Evidence';
import Accounts from './Accounts';
import CustomerFeedback from './CustomerFeedback';
import ProposalWorkspace from './ProposalWorkspace';
import ProjectDelete from './ProjectDelete';
import ProductWorkspace from './ProductWorkspace';
import LifecyclePanel from './LifecyclePanel';
import SoftwareDesign from './SoftwareDesign';
import ReleasePreparation from './ReleasePreparation';
import { TestRuns, PilotUploads } from './TestExecution';
import {
  ProjectWorkArea,
  ContractorWorkspace,
  ProductServiceArea,
  SalesSummary,
  MilestoneDecision,
  ReleasePanel,
  ValidationForm,
  WorkQueue,
  ProductBaselinePicker,
} from './LifecycleAreas';
import { menuForLine, visiblePages } from './navigation';
import { ProductTone, CompanyKnowledge, DesignFiles } from './Workflow';
import { RecordContent, StructuredEditor, recordTitle, readableDocument } from './BusinessUI';
import { getLanguage, setLanguage, setTranslationProject } from './i18n';
import SignalWave from './SignalWave.vue';
import {
  AudioLines,
  ArrowRight,
  Radio,
  PhoneCall,
  Info,
  Bell,
  BookOpen,
  ChevronDown,
  Menu,
  Plus,
  Search,
  Settings2,
} from 'lucide-vue-next';
import { JourneyCards, ModuleIntro, NavigationIcon } from './VisualWorkspace';
const jobStatusLabels = {
  queued: '排队中',
  running: '处理中',
  completed: '已完成',
  failed: '失败',
};
const workAreaKinds = {
  12: 'market_feedback',
  13: 'support_feedback',
  14: 'raw_requirement',
  15: 'engineering_task',
  16: 'technical_assessment',
  20: 'issue',
  25: 'delivery_material',
  41: 'test_handoff',
  44: 'test_conclusion',
  45: 'release_check',
  47: 'component_candidate',
  48: 'component_assessment',
};
const recordPages = {
  software_profile: 49,
  software_screen: 50,
  release_checklist: 22,
  release_material: 22,
  release_assignment: 22,
  competitor: 2,
  source: 2,
  baseline: 3,
  product_tone: 3,
  feedback: 4,
  need: 34,
  proposal: 6,
  prd: 7,
  upload: 8,
  knowledge: 9,
  product_catalog: 37,
  review: 8,
};
let activeProductLine = '';
async function api(path, body, method) {
  const origin = validationOrigin();
  const headers = {};
  if (!(body instanceof FormData)) headers['Content-Type'] = 'application/json';
  if (activeProductLine) headers['X-Product-Line'] = activeProductLine;
  const r = await fetch('/api' + path, {
    method: method || (body === undefined ? 'GET' : 'POST'),
    headers,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  const x = await r.json().catch(() => {
    if (r.ok) throw Error('服务器响应格式有误');
    return {
      detail: r.status === 413 ? '文件过大，请选择较小的文件' : '服务器暂时无法处理请求，请稍后重试',
    };
  });
  if (!r.ok) {
    if (body !== undefined || (method && method !== 'GET')) reportValidation(x.detail, origin);
    throw Error(readableError(x.detail));
  }
  return x;
}
function Editor(props) {
  return <StructuredEditor {...props} />;
}
const App = defineComponent({
  name: 'App',
  inheritAttrs: false,
  props: [],
  setup() {
    const user = shallowRef();
    const line = shallowRef('');
    const projects = shallowRef([]);
    const pid = shallowRef('');
    const ws = shallowRef();
    const tab = shallowRef(0);
    const status = shallowRef({});
    const mode = shallowRef('live');
    const error = shallowRef('');
    const busy = shallowRef(false);
    const query = shallowRef('');
    const draft = shallowRef('');
    const candidate = shallowRef();
    const diff = shallowRef('');
    const mobileNav = shallowRef(false);
    const globalSearch = shallowRef('');
    const language = shallowRef(getLanguage());
    const translationError = shallowRef(false);
    const languagePicker = computed(() => (
      <select
        class="language-select"
        aria-label="界面语言"
        value={language.value}
        onChange={(e) => {
          const next = e.target.value;
          translationError.value = false;
          language.value = next;
          setLanguage(next);
        }}
      >
        <option value="zh">中文</option>
        <option value="en">English</option>
      </select>
    ));
    const rows = computed(() => ws.value?.records || []);
    const all = (k) => rows.value.filter((r) => r.kind === k);
    const last = (k) => all(k).at(-1);
    const path = (p) => '/projects/' + pid.value + p;
    const baseId = shallowRef('');
    const analysis = computed(() => ws.value?.prd_analysis);
    const parsing = computed(() => ['queued', 'running'].includes(analysis.value?.status));
    function loadEditor(record) {
      if (!record || record.project_id !== pid.value) return;
      candidate.value = record;
      draft.value = record.data.content;
      baseId.value = last('prd')?.id || '';
      diff.value = '';
    }
    const reviewDoc = computed(() => ({
      content: draft.value,
      candidate_id: candidate.value?.id || '',
      base_id: baseId.value,
      mode: mode.value,
    }));
    const changed = computed(() => !last('prd') || draft.value.trim() !== last('prd').data.content.trim());
    const approvedVersion = computed(() => all('prd').findIndex((r) => r.id === analysis.value?.prd_id) + 1);
    async function parseApproved() {
      await act(async () => {
        await api(path('/prd/' + analysis.value.prd_id + '/parse'), { mode: mode.value });
      });
    }
    const needsJob = computed(() => ws.value?.jobs?.find((j) => j.kind === '需求提取与软硬件拆解'));
    const scopedRoles = computed(() =>
      pid.value ? ws.value?.business_roles || [] : user.value?.roles?.includes('product') ? user.value.roles : [],
    );
    const menuGroups = computed(() => menuForLine(line.value));
    const pageTitle = computed(() => ({
      10: '管理员设置',
      ...Object.fromEntries(menuGroups.value.flatMap((g) => g.pages.map((p) => [p.id, p.label]))),
    }));
    const navigation = computed(() =>
      menuGroups.value
        .map((group, index) => ({
          group,
          index,
          pages: visiblePages(group, [2, 3, 4, 5].includes(index) ? scopedRoles.value : user.value?.roles || []),
        }))
        .filter((item) => item.pages.length),
    );
    const activeGroup = computed(() =>
      navigation.value.find((item) => item.pages.some((page) => page.id === tab.value)),
    );
    const searchTargets = computed(() =>
      navigation.value
        .flatMap((item) =>
          item.pages.map((page) => ({
            id: page.id,
            label: page.label,
            group: item.group.label,
          })),
        )
        .filter(
          (item) =>
            item.label.includes(globalSearch.value.trim()) || item.group.includes(globalSearch.value.trim()),
        )
        .slice(0, 6),
    );
    const recordTargets = computed(() =>
      globalSearch.value.trim()
        ? rows.value
            .map((row) => ({
              row,
              label: String(
                row.data.title || row.data.name || row.data.model || row.data.filename || row.data.quote || '',
              ),
              page:
                row.data.kind === 'prototype_integration'
                  ? 41
                  : ['test_plan', 'test_case', 'test_result'].includes(row.data.kind)
                    ? 18
                    : row.data.kind === 'pilot'
                      ? 21
                      : row.data.kind === 'release_preparation'
                        ? 22
                        : row.kind === 'test_run' || row.kind === 'test_run_result'
                          ? 18
                          : row.kind === 'work_item'
                            ? Number(
                                Object.entries(workAreaKinds).find(([, kind]) => kind === row.data.kind)?.[0] || 0,
                              )
                            : recordPages[row.kind] || 0,
            }))
            .filter(
              (item) =>
                item.label.includes(globalSearch.value.trim()) &&
                navigation.value.some((group) => group.pages.some((page) => page.id === item.page)),
            )
            .slice(0, 5)
        : [],
    );
    const matchingProject = computed(() =>
      projects.value.find((project) => project.name.includes(globalSearch.value.trim())),
    );
    function openSearchResult() {
      if (!globalSearch.value.trim()) return;
      const exact = matchingProject.value?.name === globalSearch.value.trim() ? matchingProject.value : undefined;
      if (exact) {
        pid.value = exact.id;
        tab.value = 0;
      } else if (searchTargets.value[0]) tab.value = searchTargets.value[0].id;
      else if (recordTargets.value[0]) tab.value = recordTargets.value[0].page;
      else if (matchingProject.value) {
        pid.value = matchingProject.value.id;
        tab.value = 0;
      } else error.value = '未找到匹配的工作区、项目或记录';
      globalSearch.value = '';
      mobileNav.value = false;
    }
    const products = computed(() =>
      Array.from(
        all('competitor')
          .reduce((map, r) => {
            const data = r.data;
            let visible =
              data.provenance !== 'live_search' ||
              (line.value === 'PBX' && data.source_kind === 'official_software_product_page');
            if (!visible && data.source_kind === 'official_product_page') {
              try {
                const u = new URL(data.url);
                const official =
                  /^(?:[a-z0-9-]+\.)?(?:algosolutions\.com|axis\.com|zenitel\.com|toa\.eu|toa-products\.com|atlasied\.com|boschsecurity\.com|boseprofessional\.com|yamaha\.com)$/.test(
                    u.hostname,
                  );
                const path =
                  /^\/(?:product|products|ip-speakers|speaker)\/[a-z0-9-]+\/?$/.test(u.pathname) ||
                  (u.hostname.endsWith('atlasied.com') && /^\/[a-z0-9-]+\/?$/.test(u.pathname));
                visible = official && path;
              } catch {}
            }
            if (visible) {
              const key = data.url || r.id;
              if (!map.has(key) || r.id === last('baseline')?.data.competitor_id) map.set(key, r);
            }
            return map;
          }, new Map())
          .values(),
      ),
    );
    async function refresh(id = pid.value) {
      const scope = activeProductLine;
      const list = await api('/projects');
      if (scope !== activeProductLine) return;
      projects.value = list;
      status.value = await api('/status');
      if (id) {
        const workspace = await api('/projects/' + id);
        if (scope === activeProductLine && id === pid.value) ws.value = workspace;
      }
    }
    async function chooseLine(next) {
      try {
        await api('/auth/line', {
          product_line: next,
        });
        activeProductLine = next;
        line.value = next;
        pid.value = '';
        ws.value = undefined;
        projects.value = [];
        tab.value = 0;
        candidate.value = undefined;
        draft.value = '';
        await refresh('');
      } catch (e) {
        error.value = e.message;
      }
    }
    function initializeUser(x) {
      user.value = x;
      if (x.product_lines?.length === 1) chooseLine(x.product_lines[0]);
      else {
        activeProductLine = '';
        line.value = '';
        projects.value = [];
        pid.value = '';
        ws.value = undefined;
      }
    }
    async function act(fn) {
      error.value = '';
      busy.value = true;
      try {
        let x = await fn();
        if (x?.job_id) {
          for (;;) {
            await new Promise((r) => setTimeout(r, 800));
            const j = await api('/jobs/' + x.job_id);
            if (j.status === 'failed') throw Error(j.error);
            if (j.status === 'completed') {
              x = j.result;
              break;
            }
          }
        }
        await refresh();
        return x;
      } catch (e) {
        error.value = e.message;
      } finally {
        busy.value = false;
      }
    }
    const post = (p, b = {}) => act(() => api(path(p), b));
    const remove = (p) => act(() => api(path(p), undefined, 'DELETE'));
    const gen = (p) =>
      post(p, {
        mode: mode.value,
        query: query.value,
      });
    function form(fields, submit, defaults = {}) {
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit(Object.fromEntries(new FormData(e.currentTarget)));
          }}
        >
          {fields.map((f) => (
            <label key={f}>
              {{
                name: fields.includes('password') ? '用户名' : '名称',
                password: '密码',
                direction: '产品方向',
                constraints: '技术 / 成本 / 时间约束',
                brand: '品牌',
                model: '具体型号',
                url: '来源网址',
                summary: '资料摘要',
                quote: '客户原话',
                source: '来源 / 访谈时间',
                customer_key: '上游客户标识',
                scenario: '使用场景',
                reason: '选择理由',
                note: '修改说明',
              }[f] || f}
              <input
                type={f === 'password' ? 'password' : 'text'}
                name={f}
                defaultValue={defaults[f] || ''}
                required={!['url', 'constraints', 'customer_key', 'scenario', 'summary'].includes(f)}
              />
            </label>
          ))}
          <button disabled={busy.value}>{fields.includes('password') ? '登录' : '保存'}</button>
        </form>
      );
    }
    const badge = (r) => (
      <span class="badge">
        {{
          live_search: '官网搜索',
          live_fetch: '官网正文',
          live_extract: '官网正文',
          manual: '人工录入',
          demo: '演示数据',
          model: 'AI 草稿',
          project_template: '项目模板',
          authenticated_import: '资料接入',
        }[r.data.provenance] || '项目记录'}{' '}
        · {r.created_at.slice(0, 10)}
      </span>
    );
    const card = (r, children) => (
      <article key={r.id}>
        {badge(r)}
        <h3>{recordTitle(r)}</h3>
        {children || <RecordContent row={r} records={rows.value} />}
      </article>
    );
    const role = computed(() => ws.value?.role || 'viewer');
    const currentNeedRows = computed(() =>
      all('need').filter(
        (r) => !all('need').some((n) => n.data.supersedes === r.id) && r.data.tone_id === last('product_tone')?.id,
      ),
    );
    const confirmedNeedRows = computed(() => currentNeedRows.value.filter((r) => r.data.status === 'confirmed'));
    const allNeedsConfirmed = computed(
      () =>
        confirmedNeedRows.value.length > 0 &&
        currentNeedRows.value.every((r) => ['confirmed', 'deferred', 'rejected'].includes(r.data.status)) &&
        all('feedback').every((f) =>
          currentNeedRows.value.some((n) => (n.data.feedback_ids || []).includes(f.id)),
        ),
    );
    const feedbackRows = computed(() => all('feedback'));
    const processedFeedbackIds = computed(
      () => new Set(currentNeedRows.value.flatMap((r) => r.data.feedback_ids || [])),
    );
    const unprocessedFeedback = computed(() =>
      feedbackRows.value.filter((r) => !processedFeedbackIds.value.has(r.id)),
    );
    const latestSelection = computed(() => last('selection'));
    const selectedPlan = computed(() =>
      all('proposal').find((r) => r.id === latestSelection.value?.data.proposal_id),
    );
    const activeNeedIds = computed(() =>
      confirmedNeedRows.value
        .map((r) => r.id)
        .sort()
        .join(','),
    );
    const selectedNeedIds = computed(() =>
      (selectedPlan.value?.data.need_ids || selectedPlan.value?.data.features?.flatMap((f) => f.need_ids) || [])
        .slice()
        .sort()
        .join(','),
    );
    const selectedFeedbackIds = computed(() => selectedPlan.value?.data.feedback_ids);
    const selectedPlanStale = computed(
      () =>
        !!selectedPlan.value &&
        (selectedPlan.value.data.tone_id !== last('product_tone')?.id ||
          selectedNeedIds.value !== activeNeedIds.value ||
          !allNeedsConfirmed.value ||
          (selectedFeedbackIds.value
            ? selectedFeedbackIds.value.slice().sort().join(',') !==
              feedbackRows.value
                .map((r) => r.id)
                .sort()
                .join(',')
            : feedbackRows.value.some((r) => r.created_at > selectedPlan.value.created_at))),
    );
    const prdStale = computed(
      () => !!last('prd') && (selectedPlanStale.value || last('prd')?.data.proposal_id !== selectedPlan.value?.id),
    );
    const pipelineMessage = computed(() =>
      unprocessedFeedback.value.length
        ? '新增反馈需要进入需求与拆解'
        : currentNeedRows.value.some((r) => r.data.status === 'pending')
          ? '需求需要产品经理确认'
          : selectedPlanStale.value
            ? '已确认方案未覆盖最新需求或反馈，需要重生成并评审'
            : prdStale.value
              ? 'PRD 与后续设计资料需要按最新方案复核'
              : '',
    );
    onMounted(() => {
      api('/me')
        .then(initializeUser)
        .catch(() => {});
      watch(
        [() => user.value?.id],
        (_, __, onCleanup) => {
          if (!user.value) return;
          const timer = setInterval(
            () =>
              api('/status')
                .then((next) => {
                  status.value = next;
                })
                .catch(() => {}),
            15000,
          );
          onCleanup(() => clearInterval(timer));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => pid.value, () => projects.value, () => tab.value],
        () => {
          if (tab.value !== 1) setTranslationProject(pid.value || projects.value[0]?.id || '');
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      {
        const failed = () => (translationError.value = true);
        window.addEventListener('platform2-translation-error', failed);
        onUnmounted(() => window.removeEventListener('platform2-translation-error', failed));
      }
      {
        const shortcut = (event) => {
          if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
            event.preventDefault();
            document.getElementById('global-search')?.focus();
          }
          if (event.key === 'Escape') {
            globalSearch.value = '';
            mobileNav.value = false;
          }
        };
        window.addEventListener('keydown', shortcut);
        onUnmounted(() => window.removeEventListener('keydown', shortcut));
      }
      watch(
        [() => mobileNav.value],
        (_, __, onCleanup) => {
          document.body.style.overflow = mobileNav.value ? 'hidden' : '';
          onCleanup(() => {
            document.body.style.overflow = '';
          });
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => pid.value],
        () => {
          if (pid.value) {
            ws.value = undefined;
            draft.value = '';
            candidate.value = undefined;
            baseId.value = '';
            diff.value = '';
            refresh();
          }
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => pid.value, () => ws.value?.jobs],
        (_, __, onCleanup) => {
          if (
            !pid.value ||
            (!parsing.value && !ws.value?.jobs?.some((j) => ['queued', 'running'].includes(j.status)))
          )
            return;
          const timer = setInterval(() => refresh(pid.value).catch(() => {}), 1500);
          onCleanup(() => clearInterval(timer));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => pid.value, () => tab.value, () => ws.value?.records?.length],
        () => {
          if (
            ![34, 35].includes(tab.value) ||
            !pid.value ||
            !ws.value ||
            ws.value.role === 'viewer' ||
            !user.value?.roles?.includes('product')
          )
            return;
          const tone = rows.value.filter((r) => r.kind === 'product_tone').at(-1),
            base = rows.value.filter((r) => r.kind === 'baseline').at(-1);
          if (!tone || tone.data.baseline_id !== base?.id) return;
          api('/projects/' + pid.value + '/needs/ensure', {})
            .then(() => refresh(pid.value))
            .catch((e) => (error.value = e.message));
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
      watch(
        [() => ws.value?.records],
        () => {
          const newest = rows.value.filter((r) => ['prd', 'prd_candidate'].includes(r.kind)).at(-1);
          if (newest && !candidate.value && !draft.value) loadEditor(newest);
        },
        {
          immediate: true,
          flush: 'post',
        },
      );
    });
    return () => {
      if (!user.value)
        return (
          <div class="access-shell">
            <div class="access-card">
              <div class="access-art">
                <div class="brand">
                  <span class="brand-mark">
                    <AudioLines />
                  </span>
                  Zycoo
                </div>
                <h1>
                  让每个产品决策
                  <br />
                  都有据可循。
                </h1>
                <p>公司内部产品设计工作空间</p>
                <SignalWave />
              </div>
              <div class="login">
                <div class="login-language">{languagePicker.value}</div>
                <h2>登录工作台</h2>
                {form(
                  ['name', 'password'],
                  async (x) => {
                    error.value = '';
                    try {
                      await api('/auth/login', x);
                      initializeUser(await api('/me'));
                    } catch (e) {
                      error.value = e.message;
                    }
                  },
                  {
                    name: 'admin',
                  },
                )}
                {error.value && <p role="alert">{error.value}</p>}
              </div>
            </div>
          </div>
        );
      if (!line.value)
        return (
          <div class="access-shell">
            <div class="line-entry">
              <div class="brand">
                <span class="brand-mark">
                  <AudioLines />
                </span>
                Zycoo
              </div>
              <div class="login-language">{languagePicker.value}</div>
              <h1>选择产品线</h1>
              {user.value.product_lines?.length ? (
                <>
                  <p>选择本次工作所属产品线；切换后，项目、资料、文件与 AI 上下文均由服务端按该产品线校验。</p>
                  {user.value.product_lines.map((value) => (
                    <button class="line-choice" key={value} onClick={() => chooseLine(value)}>
                      {value === 'PA' ? <Radio /> : <PhoneCall />}
                      <span>进入 {value} 工作台</span>
                      <ArrowRight size={18} />
                    </button>
                  ))}
                </>
              ) : (
                <>
                  <p>当前账户没有获授权的产品线，请联系管理员配置。</p>
                  {user.value.account_role === 'admin' && (
                    <Accounts
                      request={api}
                      currentUserId={user.value.id}
                      onSessionRevoked={() => {
                        user.value = null;
                        line.value = '';
                        activeProductLine = '';
                      }}
                    />
                  )}
                </>
              )}
              <button
                class="secondary"
                onClick={async () => {
                  await api('/auth/logout', {});
                  activeProductLine = '';
                  user.value = null;
                }}
              >
                退出登录
              </button>
            </div>
          </div>
        );
      return (
        <div class="shell">
          {mobileNav.value && (
            <button class="mobile-shade" aria-label="关闭菜单" onClick={() => (mobileNav.value = false)} />
          )}
          <aside class={'app-sidebar' + (mobileNav.value ? ' open' : '')}>
            <div class="brand">
              <span class="brand-mark" aria-hidden="true">
                <AudioLines size={24} strokeWidth={2.2} />
              </span>
              <span class="brand-text">
                Zycoo<small>PRODUCT PLATFORM</small>
              </span>
            </div>
            <label class="workspace-label" for="project-switch">
              当前工作空间
            </label>
            <ProjectPicker projects={projects.value} selected={pid.value} onChoose={(id) => {
              pid.value = id;
              mobileNav.value = false;
            }} />
            <nav aria-label="主菜单">
              {navigation.value.map(({ group, index, pages }) => (
                <Fragment key={group.label}>
                  {index === 0 && <span class="nav-section">概览</span>}
                  {index === 2 && <span class="nav-section">产品全生命周期</span>}
                  {index === 7 && <span class="nav-section">知识资产</span>}
                  <button
                    class={activeGroup.value?.index === index ? 'active' : ''}
                    aria-current={activeGroup.value?.index === index ? 'page' : undefined}
                    onClick={() => {
                      tab.value = pages[0].id;
                      mobileNav.value = false;
                    }}
                  >
                    <NavigationIcon index={index} />
                    <span>{group.label}</span>
                  </button>
                </Fragment>
              ))}
            </nav>
            <footer>
              <div class="user-card">
                <span class="user-avatar">{user.value.name.slice(0, 2).toUpperCase()}</span>
                <span>
                  <strong>{user.value.name}</strong>
                  <small>{line.value} 产品线 · 工作空间</small>
                </span>
              </div>
              <button
                class="signout"
                onClick={async () => {
                  await api('/auth/logout', {});
                  activeProductLine = '';
                  user.value = null;
                  ws.value = undefined;
                  projects.value = [];
                  pid.value = '';
                  line.value = '';
                  tab.value = 0;
                }}
              >
                退出登录
              </button>
            </footer>
          </aside>
          <main>
            <header class="topbar">
              <button class="mobile-menu" aria-label="打开菜单" onClick={() => (mobileNav.value = true)}>
                <Menu size={21} />
              </button>
              <div class="breadcrumb">
                产品平台 /{' '}
                <strong>
                  {tab.value === 10 ? '管理员设置' : activeGroup.value?.group.label || pageTitle.value[tab.value]}
                </strong>
                {ws.value?.project.name && <span class="breadcrumb-project"> / {ws.value.project.name}</span>}
              </div>
              <div class="topbar-spacer" />
              <div class="global-search">
                <Search size={17} aria-hidden="true" />
                <input
                  id="global-search"
                  aria-label="搜索工作区、项目或记录"
                  placeholder="搜索工作区、项目和当前记录"
                  value={globalSearch.value}
                  onInput={(e) => (globalSearch.value = e.target.value)}
                  onKeydown={(e) => {
                    if (e.key === 'Enter') openSearchResult();
                  }}
                />
                <kbd>⌘ K</kbd>
                {globalSearch.value.trim() && (
                  <div class="global-search-results">
                    {searchTargets.value.map((item) => (
                      <button
                        key={item.id}
                        onClick={() => {
                          tab.value = item.id;
                          globalSearch.value = '';
                        }}
                      >
                        <span>{item.label}</span>
                        <small>{item.group}</small>
                      </button>
                    ))}
                    {matchingProject.value && (
                      <button
                        onClick={() => {
                          pid.value = matchingProject.value.id;
                          tab.value = 0;
                          globalSearch.value = '';
                        }}
                      >
                        <span>{matchingProject.value.name}</span>
                        <small>项目</small>
                      </button>
                    )}
                    {recordTargets.value.map((item) => (
                      <button
                        key={item.row.id}
                        onClick={() => {
                          tab.value = item.page;
                          globalSearch.value = '';
                        }}
                      >
                        <span>{item.label}</span>
                        <small>当前项目记录</small>
                      </button>
                    ))}
                    {!searchTargets.value.length && !matchingProject.value && !recordTargets.value.length && (
                      <p>没有找到匹配项</p>
                    )}
                  </div>
                )}
              </div>
              <span class="product-line-badge">{line.value} 产品线</span>
              <button class="top-icon" aria-label="查看待办" title="查看待办" onClick={() => (tab.value = 0)}>
                <Bell size={18} />
                {rows.value.some((r) => r.kind === 'work_item' && r.data.status === 'pending_review') && <i />}
              </button>
              <div class="header-controls">
                {user.value.product_lines?.length > 1 && (
                  <button
                    class="secondary switch-line"
                    title="切换产品线"
                    aria-label="切换产品线"
                    onClick={() => {
                      activeProductLine = '';
                      line.value = '';
                      pid.value = '';
                      ws.value = undefined;
                      projects.value = [];
                    }}
                  >
                    <span>切换产品线</span>
                    <b>
                      {line.value} <ChevronDown size={13} />
                    </b>
                  </button>
                )}
                {user.value.account_role === 'admin' && (
                  <button
                    class="settings-button"
                    aria-label="管理员设置"
                    title="管理员设置"
                    onClick={() => (tab.value = 10)}
                  >
                    <Settings2 size={16} />
                    <span>管理员设置</span>
                  </button>
                )}
                {languagePicker.value}
                <select aria-label="生成模式" value={mode.value} onChange={(e) => (mode.value = e.target.value)}>
                  <option value="live">真实搜索 / 模型</option>
                  <option value="demo">显式演示 / 模板</option>
                </select>
              </div>
              <span class="top-avatar" title={user.value.name}>
                {user.value.name.slice(0, 2).toUpperCase()}
              </span>
            </header>
            <div class="content">
              <div class="heading">
                <div>
                  <h1>
                    {tab.value === 10
                      ? '管理员设置'
                      : activeGroup.value?.group.label || pageTitle.value[tab.value]}
                  </h1>
                  {tab.value === 0 && (
                    <p class="heading-subtitle">从想法到发布，把每一步放在同一条产品时间线上。</p>
                  )}
                </div>
                {tab.value === 0 && (
                  <div class="heading-actions">
                    {navigation.value.some((item) => item.index === 7) && (
                      <button class="secondary" onClick={() => (tab.value = 9)}>
                        <BookOpen size={17} />
                        浏览知识库
                      </button>
                    )}
                    {user.value.roles?.includes('product') && (
                      <button onClick={() => (tab.value = 31)}>
                        <Plus size={17} />
                        新建产品
                      </button>
                    )}
                  </div>
                )}
              </div>
              {rows.value.some((r) => r.kind === 'demo_manifest') && (
                <div class="notice demo-note" role="status">
                  <Info size={16} />
                  当前为全流程模拟项目：客户、规格、审批、测试与发布均为合成演示数据。
                </div>
              )}
              {activeGroup.value && activeGroup.value.index >= 1 && (
                <ModuleIntro
                  index={activeGroup.value.index}
                  title={activeGroup.value.group.label}
                  line={line.value}
                  project={ws.value?.project?.name || ''}
                  pages={activeGroup.value.pages}
                  activeTab={tab.value}
                  onNavigate={(next) => {
                    tab.value = next;
                  }}
                />
              )}
              {pid.value && pipelineMessage.value && (
                <div class="pipeline-update" role="status">
                  <div>
                    <strong>项目流程需要更新</strong>
                    <p>
                      {pipelineMessage.value}。原方案、PRD
                      和设计文件版本继续保留作为历史记录；新版本需重新确认后进入后续阶段。
                    </p>
                  </div>
                  {navigation.value.some((group) =>
                    group.pages.some(
                      (page) =>
                        page.id ===
                        (unprocessedFeedback.value.length ||
                        currentNeedRows.value.some((r) => r.data.status === 'pending')
                          ? 34
                          : selectedPlanStale.value
                            ? 6
                            : 7),
                    ),
                  ) && (
                    <button
                      onClick={() =>
                        (tab.value =
                          unprocessedFeedback.value.length ||
                          currentNeedRows.value.some((r) => r.data.status === 'pending')
                            ? 34
                            : selectedPlanStale.value
                              ? 6
                              : 7)
                      }
                    >
                      前往处理
                    </button>
                  )}
                </div>
              )}
              {mode.value === 'live' && status.value.model === 'ready' && !status.value.model_data_allowed && (
                <div class="notice">
                  真实 AI 尚未获准读取项目资料；请配置 ALLOW_MODEL_PROJECT_DATA 后重启服务，或选择显式演示模式。
                </div>
              )}
              {language.value === 'en' && translationError.value && (
                <div class="notice" role="status">
                  Some project content could not be translated. The original text is still available.
                </div>
              )}
              {error.value && (
                <div class="error" role="alert">
                  {error.value}
                </div>
              )}
              {busy.value && (
                <div class="notice" role="status">
                  正在处理，请稍候；后台任务结果会在此显示。
                </div>
              )}
              {tab.value === 0 &&
                (scopedRoles.value.includes('contractor') &&
                !scopedRoles.value.some((r) => ['product', 'engineering'].includes(r)) ? (
                  pid.value ? (
                    <ContractorWorkspace
                      pid={pid.value}
                      rows={rows.value}
                      request={api}
                      refresh={() => refresh()}
                    />
                  ) : (
                    <p>请选择已分配的项目，查看结构任务。</p>
                  )
                ) : (
                  <>
                    <section class="hero">
                      <div class="hero-left">
                        <span class="hero-kicker">
                          <AudioLines size={16} />
                          {line.value} <span> / </span>
                          {ws.value?.project ? '当前工作项目' : '产品管理工作空间'}
                        </span>
                        <h2>{ws.value?.project?.name || '让产品从需求出发，向交付推进。'}</h2>
                        <p>{ws.value?.project?.direction || '从左侧选择项目，查看实际进度和资料。'}</p>
                        {ws.value?.project && (
                          <div class="hero-metrics">
                            <span>
                              当前需求 <b>{currentNeedRows.value.length}</b>
                            </span>
                            <span>
                              PRD <b>{all('prd').length}</b>
                            </span>
                            <span>
                              设计文件{' '}
                              <b>
                                {
                                  all('upload').filter((r) => !r.data.purpose || r.data.purpose === 'design')
                                    .length
                                }
                              </b>
                            </span>
                          </div>
                        )}
                        <div class="hero-actions">
                          {navigation.value.find((item) => item.index === 2) && (
                            <button
                              class="hero-primary"
                              onClick={() =>
                                (tab.value = navigation.value.find((item) => item.index === 2).pages[0].id)
                              }
                            >
                              查看设计流程 <ArrowRight size={15} />
                            </button>
                          )}
                          {navigation.value.find((item) => item.index === 1) && (
                            <button class="hero-secondary" onClick={() => (tab.value = 1)}>
                              查看产品中心
                            </button>
                          )}
                        </div>
                      </div>
                      <SignalWave />
                    </section>
                    <div class="section-top">
                      <div>
                        <h2>产品全生命周期</h2>
                        <span>以阶段组织工作，让每项资料都有归属</span>
                      </div>
                      {navigation.value.some((item) => item.index === 1) && (
                        <button onClick={() => (tab.value = 1)}>进入产品中心</button>
                      )}
                    </div>
                    <JourneyCards
                      groups={navigation.value.map((item) => ({
                        index: item.index,
                        label: item.group.label,
                        pages: item.pages,
                      }))}
                      onNavigate={(next) => {
                        tab.value = next;
                      }}
                    />
                    <div class="home-dashboard">
                      <div>
                        {ws.value?.project ? (
                          <>
                            <div class="section-top">
                              <div>
                                <h2>当前项目待办</h2>
                                <span>待办、审核和阻塞均来自项目记录</span>
                              </div>
                            </div>
                            <WorkQueue pid={pid.value} rows={rows.value} name={user.value.name} request={api} />
                          </>
                        ) : (
                          <article class="home-empty">
                            <h3>选择项目，查看待办与进度</h3>
                            <p>从左侧工作空间选择项目，或在产品中心创建新产品。</p>
                          </article>
                        )}
                      </div>
                      <article class="quick-panel">
                        <div class="quick-heading">
                          <h2>快捷访问</h2>
                          <span>常用工作区</span>
                        </div>
                        {navigation.value.some((item) => item.index === 1) && (
                          <button onClick={() => (tab.value = 1)}>
                            <NavigationIcon index={1} />
                            <span>
                              <strong>产品资料</strong>
                              <small>查看产品档案、项目与版本</small>
                            </span>
                          </button>
                        )}
                        {navigation.value.some((item) => item.index === 7) && (
                          <button onClick={() => (tab.value = 9)}>
                            <NavigationIcon index={7} />
                            <span>
                              <strong>公司知识库</strong>
                              <small>已有资料与可复用部件</small>
                            </span>
                          </button>
                        )}
                        {pid.value && (
                          <button
                            onClick={() =>
                              document.getElementById('lifecycle-panel')?.scrollIntoView({
                                behavior: 'smooth',
                              })
                            }
                          >
                            <NavigationIcon index={0} />
                            <span>
                              <strong>完整时间线</strong>
                              <small>查看阶段记录与评审决定</small>
                            </span>
                          </button>
                        )}
                      </article>
                    </div>
                    {ws.value?.project && (
                      <div id="lifecycle-panel">
                        <LifecyclePanel
                          pid={pid.value}
                          records={rows.value}
                          roles={scopedRoles.value}
                          request={api}
                          onNavigate={(next) => {
                            tab.value = next;
                          }}
                          availableTabs={navigation.value.flatMap((item) => item.pages.map((page) => page.id))}
                        />
                      </div>
                    )}
                    {!!ws.value?.jobs?.length && (
                      <article class="job-history">
                        <h3>任务记录</h3>
                        {ws.value.jobs.map((j) => (
                          <p key={j.id}>
                            {j.kind} · {jobStatusLabels[j.status] || j.status} {j.error}
                          </p>
                        ))}
                      </article>
                    )}
                    {ws.value?.project && role.value === 'owner' && (
                      <ProjectDelete
                        project={ws.value.project}
                        request={api}
                        onDeleted={async () => {
                          pid.value = '';
                          ws.value = undefined;
                          projects.value = await api('/projects');
                          tab.value = 0;
                          candidate.value = undefined;
                          draft.value = '';
                          diff.value = '';
                        }}
                      />
                    )}
                  </>
                ))}
              {[1, 29, 30, 31, 32, 36, 46].includes(tab.value) && (
                <ProductWorkspace
                  key={line.value}
                  isAdmin={user.value.account_role === 'admin'}
                  onDeleted={(ids) => {
                    if (ids.includes(pid.value)) {
                      pid.value = '';
                      ws.value = undefined;
                    }
                    void refresh('');
                  }}
                  line={line.value}
                  roles={user.value.roles || []}
                  request={api}
                  view={
                    tab.value === 31
                      ? 'new'
                      : tab.value === 32
                        ? 'existing'
                        : tab.value === 29 || tab.value === 36
                          ? 'iterations'
                          : tab.value === 30
                            ? 'versions'
                            : tab.value === 46
                              ? 'in_sale'
                              : 'archive'
                  }
                  onArchived={() => (tab.value = 1)}
                  onProject={(id) => {
                    pid.value = id;
                    tab.value = 0;
                    void refresh(id);
                  }}
                />
              )}
              {!pid.value &&
                ![0, 1, 9, 10, 26, 27, 28, 29, 30, 31, 32, 36, 37, 38, 39, 46].includes(tab.value) && (
                  <p>请先在工作台选择项目，或到产品中心发起新产品项目。</p>
                )}
              {pid.value && [49, 50].includes(tab.value) && (
                <SoftwareDesign
                  key={pid.value + '-' + tab.value}
                  pid={pid.value}
                  view={tab.value === 49 ? 'profile' : 'screens'}
                  roles={scopedRoles.value}
                  rows={rows.value}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value && tab.value === 2 && (
                <>
                  <article>
                    <h3>{line.value === 'PBX' ? '查找 PBX / UC 软件产品' : '查找具体产品型号'}</h3>
                    <p>
                      {line.value === 'PBX'
                        ? '检索官方 PBX、统一通信和客户端软件产品页，选择 Premier 分析软件能力与部署方式。'
                        : '仅展示具体音频产品页；历史普通网页结果已隐藏。选中产品即可标记 Premier 并分析官网正文。'}
                    </p>
                    <input
                      aria-label="搜索关键词"
                      value={query.value}
                      placeholder={ws.value?.project.direction}
                      onInput={(e) => (query.value = e.target.value)}
                    />
                    <button disabled={busy.value} onClick={() => gen('/search')}>
                      搜索竞品 · {mode.value === 'live' ? '真实服务' : '演示数据'}
                    </button>
                  </article>
                  <details>
                    <summary>手工补充竞品</summary>
                    {form(['brand', 'model', 'url', 'summary'], (v) =>
                      post('/competitors', {
                        ...v,
                        provenance: 'manual',
                      }),
                    )}
                  </details>
                  <div class="grid">
                    {products.value.map((r) =>
                      card(
                        r,
                        <>
                          <p>
                            {r.data.brand} / {r.data.model}
                          </p>
                          {r.data.source_kind === 'official_product_page' && (
                            <span class="badge">官方产品页 · 型号待核实</span>
                          )}
                          {last('baseline')?.data.competitor_id === r.id && (
                            <span class="badge">当前 Premier</span>
                          )}
                          <p>{r.data.summary}</p>
                          {/^https?:\/\//.test(r.data.url) && (
                            <a href={r.data.url} target="_blank" rel="noreferrer">
                              打开来源 ↗
                            </a>
                          )}
                          {scopedRoles.value.includes('product') && (
                            <button
                              disabled={busy.value}
                              onClick={async () => {
                                const result = await post('/competitors/' + r.id + '/premier', {
                                  mode: mode.value,
                                });
                                if (result) tab.value = 3;
                              }}
                            >
                              标记为 Premier 并分析产品页
                            </button>
                          )}
                          {r.data.url && (
                            <button onClick={() => post('/competitors/' + r.id + '/read')}>读取网页正文</button>
                          )}
                          <details>
                            <summary>手工录入原文 / 建立基准</summary>
                            <Editor
                              value={{
                                competitor_id: r.id,
                                text: '',
                                url: r.data.url,
                                locator: '手工提供原文',
                              }}
                              onSave={(v) => post('/sources', v)}
                            />
                            {form(['reason'], (v) =>
                              post('/baselines', {
                                competitor_id: r.id,
                                reason: v.reason,
                                facts: [],
                                unknowns: ['功能、内部结构和尺寸尚待核实'],
                              }),
                            )}
                          </details>
                        </>,
                      ),
                    )}
                  </div>
                  {all('source').map((r) =>
                    card(
                      r,
                      <>
                        <pre>{r.data.text}</pre>
                        <button onClick={() => gen('/sources/' + r.id + '/extract')}>提取待核实事实</button>
                      </>,
                    ),
                  )}
                </>
              )}
              {pid.value && tab.value === 3 && (
                <>
                  <p data-error-target="baseline">在竞品研究标记 Premier，或从公司产品选择设计基准。</p>
                  {!last('baseline') && <p>请先在竞品研究中选择具体产品，标记为 Premier 并分析产品页。</p>}
                  {last('baseline')?.data.source_type !== 'company_product' &&
                    last('baseline') &&
                    !all('product_tone_candidate').some((r) => r.data.baseline_id === last('baseline').id) && (
                      <button
                        disabled={busy.value}
                        onClick={() =>
                          post('/competitors/' + last('baseline').data.competitor_id + '/premier', {
                            mode: mode.value,
                          })
                        }
                      >
                        分析当前 Premier 产品页
                      </button>
                    )}
                  <ProductBaselinePicker
                    pid={pid.value}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                  />
                  <ProductTone
                    pid={pid.value}
                    rows={rows.value}
                    role={role.value}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                    generationMode={mode.value}
                    onConfirmed={() => (tab.value = 34)}
                  />
                  {last('baseline') && (
                    <details>
                      <summary>查看或调整 Premier 基准 · {last('baseline').data.competitor.model}</summary>
                      <p>
                        编辑后创建新的冻结快照，历史交付物保留原引用。已核实事实必须引用 source_id 与原文引句。
                      </p>
                      {last('baseline')?.data.source_type !== 'company_product' && (
                        <Editor
                          key={last('baseline').id}
                          value={Object.fromEntries(
                            ['competitor_id', 'reason', 'facts', 'unknowns'].map((k) => [
                              k,
                              last('baseline').data[k],
                            ]),
                          )}
                          onSave={(v) => post('/baselines', v)}
                        />
                      )}
                    </details>
                  )}
                  {all('facts').map((r) => card(r))}
                  {all('baseline').map((r) =>
                    card(
                      r,
                      <>
                        <RecordContent row={r} records={rows.value} />
                        {scopedRoles.value.includes('product') && (
                          <button
                            class="secondary danger"
                            disabled={busy.value}
                            onClick={() => remove('/baselines/' + r.id)}
                          >
                            移除该 Premier 基准
                          </button>
                        )}
                      </>,
                    ),
                  )}
                </>
              )}
              {pid.value && tab.value === 4 && (
                <CustomerFeedback
                  pid={pid.value}
                  rows={rows.value}
                  jobs={ws.value?.jobs}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value && tab.value === 35 && (
                <article>
                  <h3>{line.value === 'PBX' ? '软件功能、接口与平台复用' : '当前需求的软硬件拆解'}</h3>
                  {!currentNeedRows.value.length && <p>请先在需求确认与版本范围中生成并确认需求。</p>}
                  {currentNeedRows.value.map((r) => (
                    <details key={r.id}>
                      <summary>
                        {r.data.title} · {r.data.status === 'confirmed' ? '已确认' : '待确认'}
                      </summary>
                      <dl class="breakdown-list">
                        <div>
                          <dt>软件</dt>
                          <dd>{r.data.allocation?.software || '待拆解'}</dd>
                        </div>
                        <div>
                          <dt>{line.value === 'PBX' ? '平台复用与约束' : '硬件'}</dt>
                          <dd>{r.data.allocation?.hardware || '待拆解'}</dd>
                        </div>
                        <div>
                          <dt>{line.value === 'PBX' ? 'API / SIP 接口' : '软硬件接口'}</dt>
                          <dd>{r.data.allocation?.interface || '待拆解'}</dd>
                        </div>
                        <div>
                          <dt>联合验收</dt>
                          <dd>{r.data.allocation?.acceptance || '待拆解'}</dd>
                        </div>
                      </dl>
                    </details>
                  ))}
                </article>
              )}
              {pid.value && [34, 35].includes(tab.value) && (
                <>
                  <p>
                    确认产品基调后，AI
                    自动生成需求与软硬件拆解；没有客户反馈时标记为待客户验证。新增反馈会继续生成对应需求。
                  </p>
                  {['queued', 'running'].includes(needsJob.value?.status) && (
                    <p class="notice" role="status">
                      AI 正在生成需求与拆解，请稍候。
                    </p>
                  )}
                  {needsJob.value?.status === 'failed' && (
                    <p class="error" role="alert">
                      需求生成失败：{needsJob.value.error}
                    </p>
                  )}
                  <div class="toolbar">
                    {scopedRoles.value.includes('product') && (
                      <button disabled={busy.value} onClick={() => gen('/needs/generate')}>
                        重新提取需求与软硬件拆解
                      </button>
                    )}
                  </div>
                  {scopedRoles.value.includes('product') && (
                    <details class="new-need">
                      <summary>产品经理新增需求</summary>
                      <Editor
                        key={pid.value + '-new-need'}
                        value={{
                          title: '',
                          description: '',
                          scenario: '',
                          priority: '',
                          target_version: '',
                          acceptance_method: '',
                          decision_reason: '',
                          change_impact: '',
                          change_decision: '',
                          owner: '',
                          dependencies: '',
                          feedback_ids: [],
                          allocation: {
                            software: '',
                            hardware: '',
                            interface: '',
                            acceptance: '',
                          },
                        }}
                        onSave={(v) => post('/needs', v)}
                        label="新增需求"
                      />
                    </details>
                  )}
                  <h3>当前需求</h3>
                  {currentNeedRows.value.map((r, i) => (
                    <details class="need-card" key={r.id}>
                      <summary>
                        <span class="need-index">{i + 1}</span>
                        <span class="need-title">{r.data.title}</span>
                        <span class="badge">
                          {r.data.provenance === 'manual' ? '产品经理新增' : 'AI 生成'} ·{' '}
                          {r.data.status === 'confirmed'
                            ? '已确认'
                            : r.data.status === 'deferred'
                              ? '暂缓'
                              : r.data.status === 'rejected'
                                ? '不采用'
                                : '待确认'}
                        </span>
                      </summary>
                      <div class="need-body">
                        <RecordContent row={r} records={rows.value} />
                        <Editor
                          key={r.id}
                          value={Object.fromEntries(
                            [
                              'title',
                              'description',
                              'scenario',
                              'priority',
                              'target_version',
                              'acceptance_method',
                              'decision_reason',
                              'change_impact',
                              'change_decision',
                              'owner',
                              'dependencies',
                              'feedback_ids',
                              'allocation',
                              'status',
                            ].map((k) => [k, r.data[k]]),
                          )}
                          onSave={(v) => post('/needs/' + r.id, v)}
                          label="保存需求"
                        />
                        {scopedRoles.value.includes('product') && (
                          <button
                            class="secondary danger"
                            disabled={busy.value}
                            onClick={() => remove('/needs/' + r.id)}
                          >
                            删除此需求
                          </button>
                        )}
                      </div>
                    </details>
                  ))}
                  {allNeedsConfirmed.value && scopedRoles.value.includes('product') && (
                    <div class="toolbar">
                      <button onClick={() => (tab.value = 6)}>全部需求已确认，前往功能方案</button>
                    </div>
                  )}
                </>
              )}
              {pid.value && tab.value === 6 && (
                <ProposalWorkspace
                  pid={pid.value}
                  rows={rows.value}
                  mode={mode.value}
                  role={role.value}
                  roles={scopedRoles.value}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value && tab.value === 7 && (
                <>
                  <span data-error-fallback="prd" tabIndex={-1} />
                  {analysis.value && (
                    <article class="prd-analysis" role="status">
                      <h3>已批准 PRD v{approvedVersion.value}</h3>
                      <a href={'/api' + path('/prd/' + analysis.value.prd_id + '/docx')}>下载已批准版本</a>
                      {changed.value && draft.value.trim() && (
                        <p class="notice">编辑区有尚未批准的内容。以下解析状态仅对应上方已批准版本。</p>
                      )}
                      {parsing.value && <p>正在解析已批准的 PRD 并生成研发草案…</p>}
                      {analysis.value.status === 'completed' && (
                        <p>
                          解析完成，生成研发草案 <b>{analysis.value.count}</b> 条
                          {analysis.value.mode === 'demo' && <span class="badge">演示</span>}
                        </p>
                      )}
                      {analysis.value.status === 'failed' && (
                        <p class="error">PRD 已保存，解析失败。{analysis.value.error}</p>
                      )}
                      {!analysis.value.status && <p>该批准版本尚未启动自动解析。</p>}
                      {analysis.value.can_manage &&
                        !parsing.value &&
                        (analysis.value.status !== 'completed' ||
                          (analysis.value.mode === 'demo' && mode.value === 'live')) && (
                          <button disabled={busy.value} onClick={parseApproved}>
                            解析已批准的 PRD
                          </button>
                        )}
                      {analysis.value.status === 'completed' &&
                        analysis.value.can_manage &&
                        navigation.value.some((g) => g.pages.some((p) => p.id === 15)) && (
                          <button onClick={() => (tab.value = 15)}>查看研发草案</button>
                        )}
                      {!analysis.value.scope_approved && (
                        <p>
                          分配任务前还需确认需求范围。
                          {scopedRoles.value.includes('product') && (
                            <button class="secondary" onClick={() => (tab.value = 34)}>
                              前往确认范围
                            </button>
                          )}
                        </p>
                      )}
                    </article>
                  )}
                  {candidate.value && candidate.value.id !== last('prd')?.id && (
                    <>
                      <button
                        onClick={() =>
                          act(
                            async () =>
                              (diff.value = (await api(path('/prd/' + candidate.value.id + '/diff'))).diff),
                          )
                        }
                      >
                        显示候选与当前版本逐行差异
                      </button>
                      <pre>{diff.value}</pre>
                    </>
                  )}
                  <div class="prd-intake">
                    <PrdFiles pid={pid.value} rows={rows.value} request={api} />
                    <article hidden={!scopedRoles.value.includes('product')}>
                      <h3>添加 PRD 候选</h3>
                      {scopedRoles.value.includes('product') && (
                        <label class="upload">
                          导入 DOCX 为待合并候选
                          <FilePicker
                            maxMB={5}
                            disabled={busy.value}
                            accept=".docx"
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) {
                                const b = new FormData();
                                b.append('file', f);
                                act(() => api(path('/prd/import'), b)).then((r) => {
                                  if (r) {
                                    loadEditor(r);
                                  }
                                });
                              }
                            }}
                          />
                        </label>
                      )}
                    </article>
                  </div>
                  <div class="grid">
                    <article>
                      <h3>当前保存内容 · 比较依据</h3>
                      <pre>{readableDocument(last('prd')?.data.content || '尚无保存版本')}</pre>
                    </article>
                    <article>
                      <h3>可编辑候选 · 保存前对照左侧</h3>
                      <label>
                        编辑来源
                        <select
                          value={candidate.value?.id || ''}
                          onChange={(e) => loadEditor(rows.value.find((r) => r.id === e.target.value))}
                        >
                          {!candidate.value && <option value="">手动编写</option>}
                          {rows.value
                            .filter((r) => ['prd', 'prd_candidate'].includes(r.kind))
                            .slice()
                            .reverse()
                            .map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.kind === 'prd' ? '保存版本' : '候选稿'}{' '}
                                {r.kind === 'prd' ? 'v' + (all('prd').indexOf(r) + 1) : ''} ·{' '}
                                {r.created_at.slice(0, 16).replace('T', ' ')} · {r.data.content.length}
                              </option>
                            ))}
                        </select>
                      </label>
                      {changed.value && draft.value.trim() && (
                        <p class="notice">编辑区内容尚未保存，批准时将创建新版本。</p>
                      )}
                      <textarea
                        data-field="content"
                        aria-label="PRD 文档内容"
                        class="document"
                        value={draft.value}
                        onInput={(e) => (draft.value = e.target.value)}
                      />
                      {scopedRoles.value.includes('product') && (
                        <button
                          data-error-target="prd"
                          disabled={busy.value || !draft.value.trim()}
                          onClick={async () => {
                            const saved = await post('/prd', {
                              content: draft.value,
                              candidate_id: candidate.value?.id || '',
                              base_id: baseId.value,
                              note: '人工比较并保存',
                              status: 'draft',
                            });
                            if (saved) loadEditor(saved);
                          }}
                        >
                          保存新草稿版本
                        </button>
                      )}
                    </article>
                  </div>
                  {last('prd') && (
                    <article>
                      <h3>PRD 当前版本 · v{all('prd').length}</h3>
                      <p>
                        保存人：{last('prd').author} · {last('prd').created_at.slice(0, 16)}
                      </p>
                      <a href={'/api' + path('/prd/' + last('prd').id + '/docx')}>下载 DOCX</a>
                      <details>
                        <summary>历史版本 · {Math.max(0, all('prd').length - 1)}</summary>
                        {all('prd')
                          .slice(0, -1)
                          .reverse()
                          .map((r) => (
                            <div key={r.id}>
                              <p>
                                PRD v{all('prd').findIndex((v) => v.id === r.id) + 1} · {r.author} ·{' '}
                                {r.created_at.slice(0, 16)} · {r.data.note}
                              </p>
                              <a href={'/api' + path('/prd/' + r.id + '/docx')}>下载 DOCX</a>
                              <button
                                onClick={() => {
                                  loadEditor(r);
                                }}
                              >
                                载入此版本编辑 / 恢复
                              </button>
                            </div>
                          ))}
                      </details>
                    </article>
                  )}
                </>
              )}
              {pid.value && tab.value === 8 && (
                <DesignFiles
                  line={line.value}
                  key={pid.value}
                  pid={pid.value}
                  rows={rows.value}
                  role={role.value}
                  roles={scopedRoles.value}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value && tab.value === 11 && (
                <>
                  <SalesSummary
                    pid={pid.value}
                    matches={ws.value?.matches || []}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                  />
                  {all('match_decision').map((r) => card(r))}
                </>
              )}
              {pid.value && tab.value === 14 && (
                <article>
                  <h3>已有原始输入</h3>
                  {all('feedback').map((r) => (
                    <p key={r.id}>
                      {r.data.quote} · {r.data.source}
                    </p>
                  ))}
                  {ws.value?.matches?.map((m, i) => (
                    <p key={i}>
                      {m.customer_name || m.external_customer_id} · {(m.reasons || []).join('；')}
                    </p>
                  ))}
                </article>
              )}
              {pid.value && [18, 19, 43].includes(tab.value) && (
                <TestRuns
                  line={line.value}
                  pid={pid.value}
                  roles={scopedRoles.value}
                  mode={mode.value}
                  rows={rows.value}
                  request={api}
                  refresh={() => refresh()}
                  onIssues={() => (tab.value = 20)}
                />
              )}
              {pid.value && tab.value === 21 && (
                <PilotUploads
                  pid={pid.value}
                  roles={scopedRoles.value}
                  rows={rows.value}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value &&
                tab.value === 15 &&
                scopedRoles.value.includes('contractor') &&
                !scopedRoles.value.includes('engineering') &&
                !scopedRoles.value.includes('product') && (
                  <ContractorWorkspace pid={pid.value} rows={rows.value} request={api} refresh={() => refresh()} />
                )}
              {pid.value && tab.value === 48 && (
                <>
                  <PartChoices key={pid.value} pid={pid.value} request={api} mode={mode.value} />
                  <details>
                    <summary>手动候选部件与历史评估</summary>
                    <ProjectWorkArea pid={pid.value} kind="component_assessment" rows={rows.value}
                      roles={scopedRoles.value} userName={user.value.name} request={api}
                      refresh={() => refresh()} title="部件评估" line={line.value} />
                  </details>
                </>
              )}
              {pid.value &&
                ![16,48].includes(tab.value) && workAreaKinds[tab.value] &&
                !(
                  tab.value === 15 &&
                  scopedRoles.value.includes('contractor') &&
                  !scopedRoles.value.includes('engineering') &&
                  !scopedRoles.value.includes('product')
                ) && (
                  <ProjectWorkArea
                    key={pid.value + '-' + tab.value}
                    pid={pid.value}
                    kind={workAreaKinds[tab.value]}
                    analysis={analysis.value}
                    mode={mode.value}
                    title={pageTitle.value[tab.value]}
                    line={line.value}
                    rows={rows.value}
                    roles={scopedRoles.value}
                    userName={user.value.name}
                    request={api}
                    refresh={() => refresh()}
                  />
                )}
              {pid.value && tab.value === 16 && <TechnicalReviews refresh={() => refresh()} key={pid.value} pid={pid.value} request={api} />}
              {pid.value && tab.value === 41 && (
                <ProjectWorkArea
                  key={pid.value + '-handoff-review'}
                  pid={pid.value}
                  kind="test_handoff_review"
                  title="研发移交审核"
                  rows={rows.value}
                  roles={scopedRoles.value}
                  userName={user.value.name}
                  request={api}
                  refresh={() => refresh()}
                />
              )}
              {pid.value && tab.value === 34 && (
                <MilestoneDecision
                  pid={pid.value}
                  rows={rows.value}
                  roles={scopedRoles.value}
                  request={api}
                  refresh={() => refresh()}
                  stage="scope"
                  decision="scope_approval"
                  title="版本范围人工确认"
                />
              )}
              {pid.value && tab.value === 16 && (
                <MilestoneDecision
                  pid={pid.value}
                  rows={rows.value}
                  roles={scopedRoles.value}
                  request={api}
                  refresh={() => refresh()}
                  stage="solution_prd"
                  decision="technical_feasibility"
                  title="技术可行性决定"
                />
              )}
              {pid.value && tab.value === 7 && (
                <MilestoneDecision
                  pid={pid.value}
                  rows={rows.value}
                  roles={scopedRoles.value}
                  request={api}
                  refresh={() => refresh()}
                  stage="solution_prd"
                  key={pid.value + '-prd'}
                  prd={reviewDoc.value}
                  onApproved={loadEditor}
                  decision="prd_approval"
                  title="PRD 人工批准"
                />
              )}
              {pid.value && (tab.value === 19 || (line.value === 'PBX' && tab.value === 18)) && (
                <>
                  <ValidationForm
                    pid={pid.value}
                    rows={rows.value}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                  />
                  <MilestoneDecision
                    pid={pid.value}
                    rows={rows.value}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                    stage="testing"
                    decision="verification"
                    title="验证通过决定"
                  />
                </>
              )}
              {pid.value && tab.value === 22 && (
                <>
                  <ReleasePreparation
                    key={pid.value}
                    pid={pid.value}
                    roles={scopedRoles.value}
                    userId={user.value.id}
                    request={api}
                    refresh={() => refresh()}
                  />
                  <details>
                    <summary>原有发布准备记录</summary>
                    {rows.value
                      .filter((r) => r.kind === 'work_item' && r.data.kind === 'release_preparation')
                      .map((r) => (
                        <article key={r.id}>
                          <h3>{r.data.title}</h3>
                          <p>{r.data.detail}</p>
                          <p>
                            {r.data.owner} · {r.data.status}
                          </p>
                        </article>
                      ))}
                  </details>
                  {[
                    ['sales_ready', '销售资料就绪', 'sales'],
                    ['marketing_ready', '市场资料就绪', 'marketing'],
                    ['support_ready', '售后资料就绪', 'support'],
                  ]
                    .filter(([, , required]) => scopedRoles.value.includes(required))
                    .map(([decision, title]) => (
                      <MilestoneDecision
                        key={decision}
                        pid={pid.value}
                        rows={rows.value}
                        roles={scopedRoles.value}
                        request={api}
                        refresh={() => refresh()}
                        stage="release_readiness"
                        decision={decision}
                        title={title}
                      />
                    ))}
                </>
              )}
              {pid.value && tab.value === 23 && (
                <>
                  <ProjectWorkArea
                    key={pid.value + '-release-review'}
                    pid={pid.value}
                    kind="release_review"
                    title="发布评审"
                    rows={rows.value}
                    roles={scopedRoles.value}
                    userName={user.value.name}
                    request={api}
                    refresh={() => refresh()}
                  />
                  <MilestoneDecision
                    pid={pid.value}
                    rows={rows.value}
                    roles={scopedRoles.value}
                    request={api}
                    refresh={() => refresh()}
                    stage="release_readiness"
                    decision="release_approval"
                    title="产品发布批准"
                  />
                </>
              )}
              {pid.value && tab.value === 24 && (
                <ReleasePanel
                  availableTabs={navigation.value.flatMap(g=>g.pages.map(p=>p.id))}
                  onNavigate={id=>tab.value=id}
                  line={line.value}
                  pid={pid.value}
                  rows={rows.value}
                  roles={scopedRoles.value}
                  isOwner={role.value === 'owner'}
                  request={api}
                />
              )}
              {pid.value && tab.value === 25 && (
                <ProductWorkspace
                  key={line.value + '-release'}
                  line={line.value}
                  roles={user.value.roles || []}
                  request={api}
                  view="versions"
                  onProject={(id) => {
                    pid.value = id;
                    tab.value = 0;
                  }}
                />
              )}
              {[26, 27, 28].includes(tab.value) && (
                <ProductServiceArea
                  key={line.value + '-' + tab.value}
                  kind={
                    tab.value === 26
                      ? 'known_issue'
                      : tab.value === 27
                        ? 'support_feedback'
                        : 'improvement_request'
                  }
                  title={pageTitle.value[tab.value]}
                  roles={user.value.roles || []}
                  userName={user.value.name}
                  request={api}
                />
              )}
              {[9, 37, 38, 39].includes(tab.value) && (
                <CompanyKnowledge
                  key={pid.value + '-' + tab.value}
                  pid={pid.value}
                  rows={rows.value}
                  role={role.value}
                  roles={pid.value ? scopedRoles.value : user.value.roles || []}
                  request={api}
                  refresh={() => refresh()}
                  jobs={ws.value?.jobs}
                  generationMode={mode.value}
                  view={
                    tab.value === 37
                      ? 'components'
                      : tab.value === 38
                        ? 'sources'
                        : tab.value === 39
                          ? 'search'
                          : 'products'
                  }
                />
              )}
              {tab.value === 10 && user.value.account_role === 'admin' && (
                <Accounts
                  request={api}
                  currentUserId={user.value.id}
                  onSessionRevoked={() => {
                    user.value = null;
                    line.value = '';
                    activeProductLine = '';
                  }}
                />
              )}
              <div class="services">
                <span>搜索：{status.value.search}</span>
                <span>模型：{status.value.model}</span>
                <span>设计文件：人工上传 / 版本评审</span>
                <span class="mode-badge">
                  {mode.value === 'demo' ? '演示内容不作为真实事实' : '真实服务按配置启用'}
                </span>
              </div>
              <ValidationFeedback
                context={pid.value + ':' + tab.value}
                availableTabs={navigation.value.flatMap((g) => g.pages.map((p) => p.id))}
                onNavigate={(page) => {
                  error.value = '';
                  tab.value = page;
                }}
              />
            </div>
          </main>
        </div>
      );
    };
  },
});
export default App;
