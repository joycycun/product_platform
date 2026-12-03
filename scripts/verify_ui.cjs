// Run against an isolated test instance; creates synthetic projects and files.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.UI_TEST_BROWSER||undefined});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/api/projects/*/translate',async route=>{
   const texts=route.request().postDataJSON().texts;
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({translations:Object.fromEntries(texts.map((text,i)=>[text,'Translated project content '+i]))})});
 });
 await page.route('**/api/products/*/translate',async route=>{
   const texts=route.request().postDataJSON().texts;
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({translations:Object.fromEntries(texts.map((text,i)=>[text,'Translated product content '+i]))})});
 });
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8765';
 const post=async(path,data)=>{const r=await page.request.post(base+'/api'+path,{data});if(!r.ok())throw Error(await r.text());return r.json()};
 const job=async(result)=>{for(let i=0;i<300;i++){const r=await (await page.request.get(base+'/api/jobs/'+result.job_id)).json();if(r.status==='completed')return r.result;if(r.status==='failed')throw Error(r.error);await page.waitForTimeout(100)}throw Error('Job timeout')};
 const routes={
   '概览':['工作台'],'公司产品知识库':['公司知识库'],'竞品研究':['产品设计','竞品研究'],
   '需求与拆解':['产品设计','需求确认与版本范围'],'功能方案':['产品设计','功能方案'],
   'PRD 文档':['产品设计','PRD 文档'],'设计文件与评审':['技术研发','设计文件与评审'],
   'Premier 与产品基调':['产品设计','Premier 与产品基调'],'产品档案':['产品中心','产品档案'],
   '新产品项目':['产品中心','新产品项目'],'已有产品录入':['产品中心','已有产品录入'],
   '测试计划':['测试','测试计划'],'发布准备':['发布准备','发布计划与资料'],
   '已知问题':['在售产品','已知问题'],
   'Design files and reviews':['Engineering development','Design files and reviews'],
   'Product archives':['Product center','Product archives']
 };
 const nav=async(name)=>{const route=routes[name];if(!route)throw Error('Unknown UI route '+name);await page.locator('nav button').filter({hasText:route[0]}).click();if(route[1])await page.locator('.subnav').getByRole('button',{name:route[1],exact:true}).click()};
 try{
 await page.goto(base);
 await page.locator('input[name=name]').fill(process.env.UI_TEST_USER||'uitest');
 await page.locator('input[name=password]').fill(process.env.UI_TEST_PASSWORD||'ui-test-password');
 await page.getByRole('button',{name:'保存',exact:true}).click();
 await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
 await page.getByLabel('界面语言').selectOption('en');
 await nav('Product archives');
 const archiveChinese=()=>page.locator('main').evaluate(el=>{const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT),found=[];let node;while((node=walker.nextNode())){if(node.parentElement?.closest('script,style,textarea,details:not([open])'))continue;if(/[\u3400-\u9fff]/.test(node.nodeValue||''))found.push(node.nodeValue.trim())}return found});
 let emptyArchiveChinese=[];for(let attempt=0;attempt<40;attempt++){emptyArchiveChinese=await archiveChinese();if(!emptyArchiveChinese.length)break;await page.waitForTimeout(250)}
 if(emptyArchiveChinese.length)throw Error('Empty English archive still has Chinese: '+emptyArchiveChinese.join(' | '));
 await page.getByLabel('Interface language').selectOption('zh');
 await nav('概览');
 const mainNames=(await page.locator('nav button').allTextContents()).map(text=>text.replace(/^\d+/,''));
 if(mainNames.join('|')!=='工作台|产品中心|产品设计|技术研发|测试|发布准备|在售产品|公司知识库')throw Error('Main menu order is incorrect: '+mainNames.join('|'));
 if(await page.locator('nav').getByText('账户配置').count())throw Error('Admin settings remains in the main menu');
 await page.setViewportSize({width:390,height:844});
 if(await page.locator('nav').evaluate(el=>el.scrollWidth>el.clientWidth+1))throw Error('Mobile menu still scrolls horizontally');
 await page.setViewportSize({width:1440,height:1000});
 await page.getByLabel('生成模式').selectOption('demo');
 await nav('新产品项目');
 await page.getByLabel('项目名称',{exact:true}).fill('浏览器验收项目');
 await page.getByLabel('主要技术方向关键词（用、分隔）').fill('学校广播、网络音频');
 await page.getByLabel('产品涵盖部件关键词（用、分隔）').fill('扬声器、警示灯');
 await page.getByRole('button',{name:'创建项目',exact:true}).click();
 await page.waitForFunction(()=>document.querySelector('aside select')?.value);
 const pid=await page.locator('aside select').inputValue(),root='/projects/'+pid;
 await nav('测试计划');
 await page.getByLabel('标题',{exact:true}).fill('浏览器测试计划');
 await page.getByLabel('内容与处理依据').fill('验证走廊广播音量和警示灯');
 await page.getByRole('button',{name:'保存业务记录'}).click();
 await page.getByText('浏览器测试计划').waitFor();
 const phaseItems=await (await page.request.get(base+'/api'+root+'/work-items')).json();
 if(!phaseItems.some(item=>item.data.kind==='test_plan'&&item.data.title==='浏览器测试计划'))throw Error('Test plan was not saved');
 await nav('概览');
 await page.getByText('浏览器测试计划').waitFor();
 const testingStage=page.locator('.lifecycle-grid>details').filter({hasText:'测试与试点'}).first();
 await testingStage.locator('summary').first().click();
 await testingStage.getByRole('button',{name:'进入对应工作区'}).click();
 await page.locator('.subnav').getByRole('button',{name:'测试结果'}).waitFor();
 await nav('公司产品知识库');
 for(const [name,value] of [['资料标题','公司已有警示模块'],['来源对象编号','ui-module'],['资料原文','已验证基础广播控制能力，尺寸与电气参数仍需核实。']])await page.getByLabel(name,{exact:true}).fill(value);
 await page.getByRole('button',{name:'存入公司产品库',exact:true}).click();
 await page.getByRole('heading',{name:'公司已有警示模块',exact:true}).last().waitFor();
 await page.locator('.subnav').getByRole('button',{name:'可复用部件'}).click();
 await page.getByRole('heading',{name:'现有产品目录'}).waitFor();
 await page.locator('.subnav').getByRole('button',{name:'文件来源与核对状态'}).click();
 await page.getByRole('heading',{name:'来源与核对状态'}).waitFor();
 await page.locator('.subnav').getByRole('button',{name:'授权资料检索'}).click();
 await page.getByLabel('公司知识搜索').waitFor();
 const comp=await post(root+'/competitors',{brand:'演示品牌',model:'演示型号'});
 await page.reload();await page.locator('aside select').selectOption(pid);await nav('竞品研究');
 await page.getByLabel('生成模式').selectOption('demo');
 await page.getByRole('button',{name:'标记为 Premier 并分析产品页',exact:true}).click();
 await page.getByText('Premier 官网分析草稿 · 请核对来源').waitFor();
 if(await page.locator('pre').count())throw Error('Premier page still renders raw JSON');
 for(const label of ['目标用户与场景','核心价值','定位与价位','体验和外观原则','差异化重点','必须满足的约束','明确不做的事项','选择与取舍依据'])await page.getByLabel(label,{exact:true}).fill('验收示例：'+label);
 await page.getByLabel('我已核对依据，确认此版产品基调').check();
 await page.getByRole('button',{name:'确认并保存基调版本',exact:true}).click();
 await page.locator('.subnav').getByRole('button',{name:'需求确认与版本范围'}).waitFor();
 let autoNeedsJob;
 for(let i=0;i<30;i++){const state=await (await page.request.get(base+'/api'+root)).json();autoNeedsJob=state.jobs.find(j=>j.kind==='需求提取与软硬件拆解');if(autoNeedsJob)break;await page.waitForTimeout(100)}
 if(!autoNeedsJob)throw Error('Tone confirmation did not schedule needs');
 const initialNeeds=await job({job_id:autoNeedsJob.id});
 if(!initialNeeds.length||initialNeeds.some(n=>n.data.feedback_ids.length))throw Error('No-feedback needs were not generated from confirmed tone');
 await nav('需求与拆解');
 await page.locator('.need-card').first().waitFor();
 if(await page.locator('.need-card').first().evaluate(el=>el.open))throw Error('Needs should start collapsed');
 await page.locator('.need-card summary').first().click();
 await page.locator('.need-card').first().getByLabel('软件',{exact:true}).waitFor();
 if(await page.locator('textarea.json').count())throw Error('Needs still use raw JSON editor');
 await page.locator('.new-need summary').click();
 const manual=page.locator('.new-need');
 for(const [label,value] of [['标题','产品经理补充需求'],['需求说明','人工确认的现场验收场景'],['软件','配置告警规则'],['硬件','核对扬声器功率'],['软硬件接口','定义状态上报'],['联合验收','验证警示灯和广播']])await manual.getByLabel(label,{exact:true}).fill(value);
 await manual.getByRole('button',{name:'新增需求',exact:true}).click();
 const added=page.locator('.need-card').filter({hasText:'产品经理补充需求'});await added.waitFor();
 await added.locator('summary').click();await added.getByRole('button',{name:'删除此需求'}).click();await added.waitFor({state:'detached'});
 const feedback=await post(root+'/feedback',{quote:'演示客户希望灯光警示','source':'浏览器验收资料'});
 const need=(await job(feedback.next_job))[0];
 const confirmed=await post(root+'/needs/'+need.id,Object.fromEntries(['title','description','feedback_ids','allocation'].map(k=>[k,need.data[k]])));
 await post(root+'/needs/'+confirmed.id,{...Object.fromEntries(['title','description','feedback_ids','allocation'].map(k=>[k,confirmed.data[k]])),status:'confirmed',priority:'high',target_version:'V1',acceptance_method:'现场验证'});
 for(const item of initialNeeds)await post(root+'/needs/'+item.id,{...Object.fromEntries(['title','description','feedback_ids','allocation'].map(k=>[k,item.data[k]])),status:'confirmed',priority:'high',target_version:'V1',acceptance_method:'现场验证'});
 await page.reload();await page.locator('aside select').selectOption(pid);await page.getByLabel('生成模式').selectOption('demo');await nav('需求与拆解');
 await page.getByRole('button',{name:'全部需求已确认，前往功能方案'}).click();
 await page.locator('.subnav').getByRole('button',{name:'功能方案'}).waitFor();
 await page.getByRole('button',{name:'一键生成功能方案'}).click();
 let proposalJob;
 for(let i=0;i<30;i++){const state=await (await page.request.get(base+'/api'+root)).json();proposalJob=state.jobs.find(j=>j.kind==='生成候选功能方案');if(proposalJob)break;await page.waitForTimeout(100)}
 if(!proposalJob)throw Error('Proposal action did not schedule a job');
 const plan=(await job({job_id:proposalJob.id}))[0];
 await page.locator('.proposal-card').first().waitFor();
 if(await page.locator('.proposal-card').first().evaluate(el=>el.open))throw Error('Proposals should start collapsed');
 await post(root+'/reviews',{target_id:plan.id,discipline:'产品',conclusion:'通过',comment:'浏览器合成资料验收'});
 const selected=await post(root+'/proposals/'+plan.id+'/select',{});
 const candidate=await job(selected.next_job);
 await page.reload();await page.locator('aside select').selectOption(pid);
 await nav('PRD 文档');
 await page.locator('textarea.document').waitFor();
 await page.waitForFunction(()=>document.querySelector('textarea.document')?.value.includes('PRD'));
 const prd=await post(root+'/prd',{candidate_id:candidate.id,content:candidate.data.content,note:'浏览器验收保存'});
 await page.reload();await page.locator('aside select').selectOption(pid);await nav('设计文件与评审');
 await page.getByLabel('关联功能方案',{exact:true}).selectOption(plan.id);
 await page.getByRole('group',{name:'关联硬件功能（方案内功能及其硬件拆解）',exact:true}).getByRole('checkbox').first().check();
 await page.getByLabel('关联 PRD 版本',{exact:true}).selectOption(prd.id);
 await page.getByLabel('设计文件',{exact:true}).setInputFiles({name:'design-note.txt',mimeType:'text/plain',buffer:Buffer.from('测试人员提供的设计说明，无 CAD 生成')});
 await page.getByRole('button',{name:'上传并保存新版本',exact:true}).click();
 await page.getByRole('heading',{name:'design-note.txt',exact:true}).waitFor();
 await page.getByLabel('评审意见',{exact:true}).fill('第一版审核通过');await page.getByLabel('评审结论',{exact:true}).selectOption('通过');
 await page.getByRole('button',{name:'提交该版本评审',exact:true}).click();await page.getByText(/第一版审核通过/).waitFor();
 let ws=await (await page.request.get(base+'/api'+root)).json();const first=ws.records.filter(r=>r.kind==='upload').at(-1);
 await page.getByLabel('版本归属',{exact:true}).selectOption(first.id);
 await page.getByLabel('变更说明',{exact:true}).fill('专业工具修改后上传第二版');
 await page.getByLabel('设计文件',{exact:true}).setInputFiles({name:'design-note.txt',mimeType:'text/plain',buffer:Buffer.from('第二版说明')});
 await page.getByRole('button',{name:'上传并保存新版本',exact:true}).click();
 await page.getByText(/最新版本 v2/).waitFor();
 const versions=await (await page.request.get(base+'/api'+root+'/files/'+first.id+'/versions')).json();
 if(versions.length!==2||versions[1].reviews.length!==0)throw Error('Version review isolation failed');
 await page.getByRole('button',{name:'预览',exact:true}).last().click();await page.getByRole('button',{name:'关闭预览'}).waitFor();
 await nav('发布准备');
 await page.getByLabel('标题',{exact:true}).fill('交付资料准备');
 await page.getByLabel('内容与处理依据').fill('核对安装说明及销售版本资料');
 await page.getByRole('button',{name:'保存业务记录'}).click();
 await page.locator('summary').filter({hasText:'交付资料准备'}).first().waitFor();
 if(!(await (await page.request.get(base+'/api'+root+'/work-items')).json()).some(item=>item.data.kind==='release_preparation'))throw Error('Release preparation was not saved');
 await nav('设计文件与评审');
 if(await page.locator('nav').getByText('项目智能体').count())throw Error('Standalone agent navigation still exists');
 await page.getByLabel('界面语言').selectOption('en');
 await page.locator('.subnav').getByRole('button',{name:'Design files and reviews'}).waitFor();
 await page.getByRole('button',{name:'Upload and save new version',exact:true}).waitFor();
 await page.locator('main header').getByText(/Translated project content/).waitFor();
 for(let i=0;i<await page.locator('nav button').count();i++){
   await page.locator('nav button').nth(i).click();
   const remaining=()=>{const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),found=[];let node;while((node=walker.nextNode())){const el=node.parentElement;if(!el||el.closest('textarea,script,style,code,[data-no-translate]'))continue;let hidden=false;for(let parent=el;parent;parent=parent.parentElement){if(parent.tagName==='DETAILS'&&!parent.open&&!parent.querySelector(':scope > summary')?.contains(el)){hidden=true;break}}if(hidden)continue;if((el.getClientRects().length||el.tagName==='OPTION')&&/[\u3400-\u9fff]/.test(node.nodeValue||''))found.push(node.nodeValue?.trim())}return found};
   let bad=[];for(let attempt=0;attempt<40;attempt++){bad=await page.evaluate(remaining);if(!bad.length)break;await page.waitForTimeout(250)}
   if(bad.length)throw Error('English interface still has Chinese text on menu '+i+': '+bad.join(' | '));
   const untranslated=(await page.locator('button:visible,h1:visible,legend:visible').allTextContents()).filter(x=>/[\u3400-\u9fff]/.test(x));
   if(untranslated.length)throw Error('English interface still has Chinese controls on menu '+i+': '+untranslated.join(' | '));
 }
 await nav('Design files and reviews');
 await page.getByLabel('Interface language').selectOption('zh');
 await page.locator('.subnav').getByRole('button',{name:'设计文件与评审'}).waitFor();
 await nav('Premier 与产品基调');
 await page.locator('.tone-history details summary').first().click();
 await page.getByRole('button',{name:'删除该基调版本'}).click();
 await page.getByText('尚未确认当前 premier 对应的产品基调').waitFor();
 await page.getByRole('button',{name:'移除该 Premier 基准'}).click();
 await page.getByText('请先在竞品研究中选择具体产品，标记为 Premier 并分析产品页。').waitFor();
 await nav('概览');
 await page.locator('.project-delete summary').click();
 await page.getByLabel('输入项目名称以确认删除').fill('浏览器验收项目');
 await page.getByRole('button',{name:'永久删除项目'}).click();
 await page.waitForFunction(pid=>!Array.from(document.querySelectorAll('aside select option')).some(option=>option.value===pid),pid);
 const gone=await page.request.get(base+'/api'+root);
 if(gone.status()!==404)throw Error('Deleted project is still accessible');
 await nav('已有产品录入');
 await page.getByLabel('产品名称',{exact:true}).fill('浏览器归档产品');
 await page.getByLabel('型号',{exact:true}).fill('A100');
 await page.getByLabel('负责人',{exact:true}).last().fill('验收组');
 await page.getByRole('button',{name:'录入产品档案'}).click();
 await page.getByRole('heading',{name:/浏览器归档产品/}).waitFor();
 await page.getByLabel('硬件版本',{exact:true}).fill('HW1');
 await page.getByLabel('软件／固件版本',{exact:true}).fill('FW1');
 await page.getByRole('button',{name:'登记版本'}).click();
 await page.getByText('历史登记 · 待核对').waitFor();
 const archived=(await (await page.request.get(base+'/api/products')).json())[0];
 const archiveDetail=await (await page.request.get(base+'/api/products/'+archived.id)).json();
 await page.locator('label').filter({hasText:'关联发布版本'}).locator('select').selectOption(archiveDetail.versions[0].id);
 await page.getByLabel('上传产品资料').setInputFiles({name:'spec.txt',mimeType:'text/plain',buffer:Buffer.from('A100 speaker specification')});
 await page.getByRole('link',{name:'spec.txt'}).waitFor();
 await page.locator('.product-file summary').filter({hasText:'评审该文件版本'}).click();
 await page.getByLabel('评审意见').fill('文件原文已核对');
 await page.getByRole('button',{name:'保存文件评审'}).click();
 await page.getByText('文件原文已核对').waitFor();
 const original=(await (await page.request.get(base+'/api/products/'+archived.id)).json()).files[0];
 await page.locator('label').filter({hasText:'上传新文件版本时选择原件'}).locator('select').selectOption(original.id);
 await page.getByLabel('上传产品资料').setInputFiles({name:'spec-v2.txt',mimeType:'text/plain',buffer:Buffer.from('A100 updated speaker specification')});
 await page.getByRole('link',{name:'spec-v2.txt'}).waitFor();
 const updated=(await (await page.request.get(base+'/api/products/'+archived.id)).json()).files;
 if(updated.length!==2||updated[1].previous_id!==original.id||updated[1].file_version!==2)throw Error('Product archive file version chain failed');
 await nav('已知问题');
 await page.getByLabel('标题',{exact:true}).fill('浏览器发现的已知问题');
 await page.getByLabel('内容与处理依据').fill('现场反馈需安排复现');
 await page.getByRole('button',{name:'保存业务记录'}).click();
 await page.getByText('浏览器发现的已知问题').waitFor();
 const serviceItems=await (await page.request.get(base+'/api/products/'+archived.id+'/work-items')).json();
 if(!serviceItems.some(item=>item.data.kind==='known_issue'))throw Error('Known issue was not saved in product archive');
 await post('/admin/accounts',{name:'ui-sales',password:'ui-sales-password',role:'sales',roles:['sales'],product_lines:['PA'],project_ids:[],product_ids:[archived.id]});
 const salesPage=await browser.newPage();await salesPage.goto(base);
 await salesPage.locator('input[name=name]').fill('ui-sales');await salesPage.locator('input[name=password]').fill('ui-sales-password');
 await salesPage.getByRole('button',{name:'保存',exact:true}).click();
 await salesPage.locator('nav button').first().waitFor();
 const salesNav=(await salesPage.locator('nav button').allTextContents()).join('|');
 if(/技术研发|管理员设置/.test(salesNav)||await salesPage.getByRole('button',{name:'管理员设置'}).count())throw Error('Sales account sees unauthorized menu: '+salesNav);
 await salesPage.close();
 if(errors.length)throw Error(errors.join('\n'));
 console.log('Browser flow passed: eight menu groups, phase records, project workflow, bilingual UI, deletion, existing product archive, versioned files and in-service records.');
 }catch(e){console.error('Browser errors:',errors);console.error((await page.locator('body').innerText()).slice(-3500));throw e}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
