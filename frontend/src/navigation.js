export const menuGroups = [
  {
    label: '工作台',
    pages: [
      {
        id: 0,
        label: '项目工作台',
      },
    ],
  },
  {
    label: '产品中心',
    pages: [
      {
        id: 1,
        label: '产品档案',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 31,
        label: '新产品项目',
        roles: ['product'],
      },
      {
        id: 32,
        label: '已有产品录入',
        roles: ['product'],
      },
      {
        id: 29,
        label: '迭代项目',
        roles: ['product'],
      },
      {
        id: 30,
        label: '产品版本',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
    ],
  },
  {
    label: '产品设计',
    pages: [
      {
        id: 2,
        label: '竞品研究',
        roles: ['product', 'marketing'],
      },
      {
        id: 11,
        label: '销售商机摘要',
        roles: ['product', 'sales', 'marketing'],
      },
      {
        id: 4,
        label: '客户反馈',
        roles: ['product', 'sales', 'support'],
      },
      {
        id: 12,
        label: '市场反馈',
        roles: ['product', 'marketing'],
      },
      {
        id: 13,
        label: '售后反馈',
        roles: ['product', 'support'],
      },
      {
        id: 14,
        label: '原始需求池',
        roles: ['product', 'sales', 'marketing', 'support'],
      },
      {
        id: 3,
        label: 'Premier 与产品基调',
        roles: ['product', 'engineering'],
      },
      {
        id: 34,
        label: '需求确认与版本范围',
        roles: ['product', 'engineering'],
      },
      {
        id: 35,
        label: '软硬件拆解',
        roles: ['product', 'engineering'],
      },
      {
        id: 47,
        label: '拟用部件清单',
        roles: ['product', 'engineering'],
      },
      {
        id: 6,
        label: '功能方案',
        roles: ['product', 'engineering'],
      },
      {
        id: 7,
        label: 'PRD 文档',
        roles: ['product', 'engineering'],
      },
    ],
  },
  {
    label: '技术研发',
    pages: [
      {
        id: 15,
        label: '软件／硬件／结构任务',
        roles: ['engineering', 'product', 'contractor'],
      },
      {
        id: 16,
        label: '技术评估',
        roles: ['engineering', 'product'],
      },
      {
        id: 48,
        label: '候选部件评估',
        roles: ['engineering', 'product'],
      },
      {
        id: 8,
        label: '设计文件与评审',
        roles: ['product', 'engineering'],
      },
      {
        id: 41,
        label: '测试移交',
        roles: ['engineering', 'test'],
      },
    ],
  },
  {
    label: '测试',
    pages: [
      {
        id: 18,
        label: '测试任务与结果',
        roles: ['engineering', 'test'],
      },
      {
        id: 20,
        label: '问题处理',
        roles: ['product', 'engineering', 'support', 'test'],
      },
      {
        id: 21,
        label: '客户试点及反馈',
        roles: ['product', 'sales', 'support', 'test'],
      },
      {
        id: 44,
        label: '测试结论',
        roles: ['test'],
      },
    ],
  },
  {
    label: '发布准备',
    pages: [
      {
        id: 22,
        label: '发布计划与资料',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 45,
        label: '发布检查清单',
        roles: ['product', 'test', 'release'],
      },
      {
        id: 23,
        label: '发布评审',
        roles: ['product', 'engineering', 'test', 'release'],
      },
      {
        id: 24,
        label: '正式发布',
        roles: ['product', 'release'],
      },
      {
        id: 25,
        label: '发布版本及交付资料',
        roles: ['product', 'sales', 'marketing', 'support', 'release'],
      },
    ],
  },
  {
    label: '在售产品',
    pages: [
      {
        id: 46,
        label: '在售档案',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 26,
        label: '已知问题',
        roles: ['product', 'engineering', 'support'],
      },
      {
        id: 27,
        label: '售后反馈',
        roles: ['product', 'sales', 'support'],
      },
      {
        id: 28,
        label: '版本改进需求',
        roles: ['product', 'sales', 'marketing', 'support'],
      },
      {
        id: 36,
        label: '从已有产品发起迭代',
        roles: ['product'],
      },
    ],
  },
  {
    label: '公司知识库',
    pages: [
      {
        id: 9,
        label: '已有产品资料',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 37,
        label: '可复用部件',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 38,
        label: '文件来源与核对状态',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
      {
        id: 39,
        label: '授权资料检索',
        roles: ['product', 'sales', 'marketing', 'engineering', 'support', 'test', 'release'],
      },
    ],
  },
];
export const pageTitle = {
  10: '管理员设置',
  ...Object.fromEntries(menuGroups.flatMap((group) => group.pages.map((page) => [page.id, page.label]))),
};
export function visiblePages(group, roles) {
  return group.pages.filter((page) => !page.roles || page.roles.some((role) => roles.includes(role)));
}
export function menuForLine(line) {
  if (line !== 'PBX') return menuGroups;
  const labels = {
    2: 'PBX / UC 软件竞品研究',
    35: '软件功能与接口拆解',
    47: '复用平台与可选硬件',
    15: '软件开发与可选硬件任务',
    48: '复用平台与硬件变更评估',
    8: '软件设计文件与评审',
    18: '软件测试任务与结果',
    30: '软件与产品版本',
    49: '软件范围与硬件复用',
    50: '界面与用户流程',
  };
  return menuGroups.map((g, index) => ({
    ...g,
    pages: (index === 2
      ? [
          {
            id: 49,
            label: labels[49],
            roles: ['product', 'engineering', 'test', 'release'],
          },
          {
            id: 50,
            label: labels[50],
            roles: ['product', 'engineering'],
          },
          ...g.pages,
        ]
      : g.pages
    ).map((p) => ({
      ...p,
      label: labels[p.id] || p.label,
    })),
  }));
}
