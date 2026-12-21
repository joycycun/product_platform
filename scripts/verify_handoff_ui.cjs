const selectProject = require('./select_project.cjs');
// Run only against an isolated test instance with a PA/PBX engineering account.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 page.setDefaultTimeout(6000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8766';
 const post=async(path,data)=>{const r=await page.request.post(base+'/api'+path,{data});if(!r.ok())throw Error(await r.text());return r.json()};
 try{
 await page.goto(base);await page.locator('input[name=name]').fill('uitest');await page.locator('input[name=password]').fill('ui-test-password');await page.getByRole('button',{name:'登录',exact:true}).click();
 for(const line of ['PA','PBX']){
  if(line==='PBX')await page.reload();
  await page.getByRole('button',{name:`进入 ${line} 工作台`}).click();await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
  const project=await post('/projects',{product_line:line,name:line+' 测试移交页面验收',direction:'软件、接口'});
  await page.reload();await page.getByRole('button',{name:`进入 ${line} 工作台`}).click();await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
  await selectProject(page, project.id);
  await page.locator('nav button').filter({hasText:'技术研发'}).click();
  if(await page.locator('.subnav button').filter({hasText:/样机与系统集成|软件构建与部署集成/}).count())throw Error('Retired integration tab remains');
  await page.locator('.subnav').getByRole('button',{name:'测试移交',exact:true}).click();
  await page.getByRole('button',{name:/新增测试移交/}).click();
  const form=page.locator('form').filter({has:page.locator('textarea[name=scope]')});
  await form.locator('input[name=title]').fill(line+' 交付测试');
  await form.locator('textarea[name=detail]').fill('页面验收交付范围及已知问题');
  await form.locator('input[name=software_version]').fill('UI-SW-1');
  if(line==='PA'){
    await form.locator('input[name=hardware_version]').fill('UI-HW-1');
    await form.locator('input[name=structure_version]').fill('UI-ST-1');
  }
  for(const key of ['device_id','batch'])if(await form.locator(`[name=${key}]`).evaluate(el=>el.required))throw Error(key+' must be optional');
  await form.locator('textarea[name=scope]').fill('接口和广播功能');
  await form.locator('textarea[name=excluded_scope]').fill('断网恢复需复测');
  const saved=page.waitForResponse(r=>r.url().endsWith('/work-items')&&r.request().method()==='POST');
  await form.getByRole('button',{name:'提交测试审核'}).click();
  const response=await saved;if(!response.ok())throw Error(await response.text());
  const row=await response.json();if(row.data.batch||row.data.device_id)throw Error('Optional fields were fabricated');
  const summary=page.locator('summary').filter({hasText:line+' 交付测试'});await summary.waitFor();await summary.click();
  const detail=summary.locator('..');await detail.getByText('断网恢复需复测',{exact:false}).waitFor();await detail.getByText('UI-SW-1',{exact:false}).waitFor();
  await detail.getByRole('button',{name:'更新此记录'}).click();
  await form.locator('input[name=software_version]').fill('UI-SW-2');
  const updated=page.waitForResponse(r=>r.url().endsWith('/work-items')&&r.request().method()==='POST');
  await form.getByRole('button',{name:'提交测试审核'}).click();
  if(!(await updated).ok())throw Error('Update failed');
  const records=await(await page.request.get(base+'/api/projects/'+project.id+'/work-items')).json();
  const handoffs=records.filter(r=>r.data.kind==='test_handoff');
  if(handoffs.length!==1||handoffs[0].data.previous_id!==row.id||handoffs[0].data.software_version!=='UI-SW-2')throw Error('Version history lost');
  if(line==='PA'){
    await page.getByRole('button',{name:'开始移交审核'}).click();
    const review=page.locator('.flow-edit').filter({has:page.locator('input[type=radio]')});
    await review.locator('[name=title]').fill('验收移交');
    await review.locator('[name=detail]').fill('补充软件版本说明');
    await review.locator('input[type=radio]').check();
    await review.getByRole('button',{name:'退回修改'}).click();
    await page.locator('summary').filter({hasText:'已退回'}).first().waitFor();
    await page.locator('.subnav').getByRole('button',{name:'技术评估',exact:true}).click();
    await page.getByRole('button',{name:/新增评估项/}).click();
    await page.getByLabel('评估主题').fill('网络兼容性');
    await page.locator('.flow form textarea').fill('验证网络兼容性');
    await page.locator('.flow form select').nth(1).selectOption({label:'uitest'});
    await page.getByRole('button',{name:'保存并分配'}).click();
    await page.locator('.flow summary').filter({hasText:'网络兼容性'}).click();
    await page.getByRole('button',{name:'填写评估'}).click();
    for(const field of await page.locator('.flow textarea').all())await field.fill('评估内容');
    await page.getByRole('button',{name:'提交评估'}).click();
    await page.locator('.flow summary').filter({hasText:'已提交'}).waitFor();
    await page.locator('nav button').filter({hasText:'测试'}).click();
    await page.locator('.subnav').getByText('问题处理',{exact:true}).click();
    await page.getByRole('button',{name:/新增问题/}).click();
    await page.locator('.flow-edit [name=title]').fill('测试发现问题');
    await page.locator('.flow-edit [name=detail]').fill('需要核实兼容性');
    await page.getByRole('button',{name:'保存问题'}).click();
    await page.locator('summary').filter({hasText:'测试发现问题'}).waitFor();
    await page.locator('nav button').filter({hasText:'发布准备'}).click();
    await page.locator('.subnav').getByText('发布评审',{exact:true}).click();
    await page.getByText('请先完成上方发布评审并通过。').waitFor();
    await page.locator('.subnav').getByText('正式发布',{exact:true}).click();
    await page.getByRole('button',{name:'前往发布评审'}).waitFor();
  }
  await page.locator('nav button').filter({hasText:'工作台'}).click();
  await page.getByRole('heading',{name:'产品生命周期'}).waitFor();
  if(await page.locator('.lifecycle summary').filter({hasText:/样机与系统集成|软件构建与部署集成/}).count())throw Error('Retired timeline node remains');
 }
 if(errors.length)throw Error(errors.join('\n'));
 console.log('PA/PBX handoff UI passed: retired tabs removed, optional physical identifiers, saved versions/issues, version history, lifecycle.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
