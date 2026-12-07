// Capture four pages from an isolated synthetic instance seeded by seed_company_directory_demo.py.
const {chromium}=require('../frontend/node_modules/playwright');
const fs=require('fs');
const path=require('path');

(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.UI_TEST_BROWSER||undefined});
 const page=await browser.newPage({viewport:{width:1440,height:1500},deviceScaleFactor:1});
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8765';
 const out=path.resolve(__dirname,'../docs/screenshots/company-directory');
 fs.mkdirSync(out,{recursive:true});
 try{
  await page.goto(base);
  await page.locator('input[name=name]').fill(process.env.UI_TEST_USER||'knowledge-ui');
  await page.locator('input[name=password]').fill(process.env.UI_TEST_PASSWORD||'knowledge-ui-password');
  await page.getByRole('button',{name:'保存',exact:true}).click();
  await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
  const projects=await (await page.request.get(base+'/api/projects')).json();
  const project=projects.find(item=>item.name==='演示：公司知识库整理');
  if(!project)throw Error('Synthetic screenshot project is missing');
  await page.locator('#project-switch').selectOption(project.id);
  await page.locator('nav').getByRole('button',{name:'公司知识库'}).click();
  const card=page.locator('.directory-model-card').filter({hasText:'DEMO-A300'});
  await card.waitFor();
  await page.screenshot({path:path.join(out,'01-product-directory.png')});
  await card.click();
  await page.locator('.directory-hero h2').filter({hasText:'DEMO-A300'}).waitFor();
  await page.screenshot({path:path.join(out,'02-product-detail.png')});
  await page.locator('.directory-part-row').filter({hasText:'SP-8'}).click();
  await page.locator('.directory-hero h2').filter({hasText:'SP-8'}).waitFor();
  await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
  await page.waitForTimeout(250);
  await page.screenshot({path:path.join(out,'03-component-detail.png')});
  await page.locator('.directory-upload summary').click();
  await page.locator('.directory-upload input[type=file]').waitFor();
  await page.evaluate(()=>window.scrollTo({top:900,behavior:'instant'}));
  await page.waitForTimeout(150);
  await page.screenshot({path:path.join(out,'04-upload-and-extraction.png')});
  console.log('Captured directory, product detail, component detail, and upload/extraction flow in '+out);
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
