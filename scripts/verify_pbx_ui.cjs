const selectProject = require('./select_project.cjs');
// Run only against an isolated test instance with a PA/PBX test account.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8765';
 const post=async(p,data)=>{const r=await page.request.post(base+'/api'+p,{data});if(!r.ok())throw Error(await r.text());return r.json()};
 try{
 await page.goto(base);await page.locator('input[name=name]').fill('uitest');await page.locator('input[name=password]').fill('ui-test-password');await page.getByRole('button',{name:'登录',exact:true}).click();await page.getByRole('button',{name:'进入 PBX 工作台'}).click();
 const p=await post('/projects',{product_line:'PBX',name:'PBX 软件界面验收',direction:'Web、App、SIP'});const root='/projects/'+p.id;
 await page.reload();await page.getByRole('button',{name:'进入 PBX 工作台'}).click();await selectProject(page, p.id);await page.locator('nav button').filter({hasText:'产品设计'}).click();
 await page.getByRole('heading',{name:'PBX 软件范围与硬件复用'}).waitFor();
 for(const [label,value] of Object.entries({'用户角色与权限边界':'管理员与坐席','部署方式与运行环境':'现有 PBX 服务器','浏览器、操作系统与终端兼容性':'Chrome 和 Android','API / SIP 与第三方集成':'SIP 与 REST API','复用硬件平台及版本／硬件变更范围':'复用现有 PBX 平台 V1','升级、数据迁移与回滚策略':'备份配置，升级失败恢复旧版'}))await page.getByLabel(label,{exact:true}).fill(value);
 await page.getByRole('button',{name:'保存软件设计版本'}).click();await page.locator('summary').filter({hasText:'软件范围'}).waitFor();
 const saved=await (await page.request.get(base+'/api'+root+'/software-design')).json();if(saved.software_profile.data.hardware_strategy!=='reuse')throw Error('PBX did not default to hardware reuse');
 const comp=await post(root+'/competitors',{brand:'演示软件厂商',model:'PBX Demo'});const baseline=await post(root+'/baselines',{competitor_id:comp.id,reason:'软件能力参考'});
 const tone=await post(root+'/product-tones',{baseline_id:baseline.id,target_users:'企业坐席',core_value:'统一通信',positioning:'标准软件',design_principles:'清晰易用',differentiation:'快速部署',constraints:'复用现有硬件',out_of_scope:'不新增结构',rationale:'用户场景与公司能力',confirmed:true,generation_mode:'demo'});
 for(let i=0;i<100;i++){const job=await(await page.request.get(base+'/api/jobs/'+tone.next_job.job_id)).json();if(job.status==='completed')break;if(job.status==='failed')throw Error(job.error);await page.waitForTimeout(100)}
 await page.reload();await page.getByRole('button',{name:'进入 PBX 工作台'}).click();await selectProject(page, p.id);await page.locator('nav button').filter({hasText:'产品设计'}).click();await page.locator('.subnav').getByRole('button',{name:'界面与用户流程',exact:true}).click();
 for(const label of ['页面或功能名称','用户流程与操作路径','页面状态、空状态与异常处理','页面和操作权限','接口契约与前后端分工','验收标准'])await page.getByLabel(label,{exact:true}).fill('验收示例：'+label);
 await page.getByRole('group',{name:'关联需求',exact:true}).getByRole('checkbox').first().check();await page.getByRole('button',{name:'保存软件设计版本'}).click();await page.locator('summary').filter({hasText:'验收示例：页面或功能名称'}).waitFor();
 if(errors.length)throw Error(errors.join('\n'));
 await page.reload();await page.getByRole('button',{name:'进入 PA 工作台'}).click();await page.locator('nav button').filter({hasText:'产品设计'}).click();
 if(await page.locator('.subnav').getByRole('button',{name:'软件范围与硬件复用',exact:true}).count())throw Error('PBX-only page leaked into PA');
 await page.locator('.subnav').getByRole('button',{name:'软硬件拆解',exact:true}).waitFor();
 console.log('PBX UI passed: software scope, hardware reuse, interaction specs and PA navigation isolation.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
