const selectProject = require('./select_project.cjs');
// Isolated seeded instance only; creates synthetic decisions and tasks.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8768';
 const nav=async(group,sub)=>{await page.locator('nav button').filter({hasText:group}).click();await page.locator('.subnav').getByRole('button',{name:sub,exact:true}).click()};
 try{
 await page.goto(base);await page.locator('input[name=name]').fill('uitest');await page.locator('input[name=password]').fill('ui-test-password');await page.getByRole('button',{name:'登录',exact:true}).click();await page.getByRole('button',{name:'进入 PA 工作台'}).click();await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
 const projects=await(await page.request.get(base+'/api/projects')).json();const pid=projects[0].id;await selectProject(page, pid);
 await nav('产品设计','需求确认与版本范围');
 const decision=page.locator('article').filter({has:page.getByRole('heading',{name:'版本范围人工确认',exact:true})});
 if(await decision.getByText('重新审核').count())await decision.getByText('重新审核').click();
 const group=decision.getByRole('group',{name:'本次决策依据',exact:true});await group.waitFor();
 if(await group.getByRole('checkbox').count())throw Error('Design evidence still has repetitive checkboxes');
 await group.locator('summary').filter({hasText:'已确认需求 4 项'}).waitFor();
 if(await group.locator('details').first().getAttribute('open')!==null)throw Error('Evidence is not collapsed by default');
 await decision.getByLabel('决定负责人',{exact:true}).fill('uitest');await decision.getByLabel('结论与依据',{exact:true}).fill('检查当前需求与设计基准');
 const saved=page.waitForResponse(r=>r.url().endsWith('/stages')&&r.request().method()==='POST');await decision.getByRole('button',{name:'确认需求范围'}).click();if(!(await saved).ok())throw Error('Automatic decision evidence not saved');
 await nav('技术研发','软件／硬件／结构任务');
 await page.getByRole('button',{name:/新增研发任务/}).click();
 await page.getByText(/自动关联已批准 PRD v1/).waitFor();
 if(await page.getByRole('group',{name:'关联已有依据',exact:true}).count())throw Error('Legacy reference list remains');
 const form=page.locator('form').filter({has:page.locator('input[name=target_version]')});
 await form.locator('input[name=title]').fill('界面自动关联测试');await form.locator('textarea[name=detail]').fill('核对项目 PRD 基线自动绑定');await form.locator('input[name=target_version]').fill('UI-2');
 const task=page.waitForResponse(r=>r.url().endsWith('/work-items')&&r.request().method()==='POST');await form.getByRole('button',{name:/保存研发任务/}).click();const response=await task;if(!response.ok())throw Error(await response.text());const row=await response.json();if(!row.data.prd_id||row.data.need_ids.length)throw Error('Automatic PRD / optional needs failed');
 await nav('产品设计','PRD 文档');await page.getByRole('heading',{name:'PRD 上传文件与版本',exact:true}).waitFor();await page.getByRole('heading',{name:'PRD 当前版本 · v1',exact:true}).waitFor();
 if(errors.length)throw Error(errors.join('\n'));
 console.log('Evidence UI passed: collapsed automatic design basis, decision save, task PRD binding without repeated selection, separate PRD versions.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
