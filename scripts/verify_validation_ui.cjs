const selectProject = require('./select_project.cjs');
// Isolated PA/PBX demo instance only.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8768';
 const nav=async(group,sub)=>{await page.locator('nav button').filter({hasText:group}).click();await page.locator('.subnav').getByRole('button',{name:sub,exact:true}).click()};
 try{
 await page.goto(base);await page.locator('input[name=name]').fill('uitest');await page.locator('input[name=password]').fill('ui-test-password');await page.getByRole('button',{name:'登录',exact:true}).click();await page.getByRole('button',{name:'进入 PA 工作台'}).click();await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
 const projects=await(await page.request.get(base+'/api/projects')).json();const pid=projects[0].id;await selectProject(page, pid);
 await nav('产品设计','PRD 文档');
 await page.route('**/api/projects/'+pid+'/prd/generate',route=>route.fulfill({status:422,contentType:'application/json',body:JSON.stringify({detail:{code:'missing_prerequisite',message:'尚未确认最终功能方案，请先在功能方案页面确认后再生成或导入 PRD。',action:{page:6,target:'selection',label:'前往确认最终方案'}}})}));
 await page.getByRole('button',{name:'从项目生成 PRD 候选',exact:true}).click();
 await page.locator('button.field-invalid').filter({hasText:'从项目生成 PRD 候选'}).waitFor();
 await page.getByRole('button',{name:'前往确认最终方案',exact:true}).click();await page.locator('[data-error-target=selection].field-invalid').waitFor();
 await nav('产品设计','需求确认与版本范围');await page.locator('.new-need > summary').click();
 const form=page.locator('.new-need form');await form.getByRole('button',{name:'新增需求',exact:true}).click();
 await form.locator('[data-field=title][aria-invalid=true]').waitFor();await form.locator('[data-field=description][aria-invalid=true]').waitFor();
 if(await page.locator('.need-card .field-invalid').count())throw Error('Another form was incorrectly highlighted');
 await form.locator('[data-field=title]').fill('修正后的需求标题');
 if(await form.locator('[data-field=title][aria-invalid=true]').count())throw Error('Corrected field remains red');
 const description=form.locator('[data-field=description]');const errorId=await description.getAttribute('aria-describedby');if(!errorId||!await page.locator('#'+errorId).count())throw Error('Remaining error lost its inline message');
 await nav('技术研发','软件／硬件／结构任务');
 await page.getByRole('button',{name:/新增研发任务/}).click();
 const task=page.locator('form').filter({has:page.locator('input[name=target_version]')});await task.getByRole('button',{name:/保存研发任务/}).click();
 await task.locator('input[name=title][aria-invalid=true]').waitFor();
 if(!await task.locator('.field-error-message').count())throw Error('Native required fields have no inline errors');
 if(errors.length)throw Error(errors.join('\n'));console.log('Validation UI passed: actionable prerequisite, destination highlight, exact server fields, correction cleanup and native required fields.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
