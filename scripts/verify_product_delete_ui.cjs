// Use an isolated test instance; never run against production.
const {chromium}=require('../frontend/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true});const page=await browser.newPage();
 const base=process.env.UI_TEST_URL||'http://127.0.0.1:8767';const errors=[];let previews=0,deletes=0;
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().includes('deletion-preview'))previews++;if(r.method()==='DELETE')deletes++});
 try{
 await page.goto(base);await page.locator('input[name=name]').fill('uitest');await page.locator('input[name=password]').fill('ui-test-password');await page.getByRole('button',{name:'登录',exact:true}).click();await page.getByRole('heading',{name:'工作台',exact:true}).waitFor();
 const create=async(name)=>{const r=await page.request.post(base+'/api/products',{data:{product_line:'PA',name,model:name,owner:'uitest',status:'on_sale'}});if(!r.ok())throw Error(await r.text());return (await r.json()).product.id};
 const target=await create('删除交互测试'),keep=await create('保留交互测试');
 await page.locator('nav button').filter({hasText:'产品中心'}).click();await page.locator('.subnav').getByRole('button',{name:'产品档案',exact:true}).click();
 await page.getByRole('button',{name:/删除交互测试/}).click();await page.getByRole('button',{name:'删除产品档案',exact:true}).waitFor();
 // A delayed response must show progress and prevent a second request.
 await page.route('**/api/products/'+target,async route=>{if(route.request().method()==='DELETE'){await new Promise(r=>setTimeout(r,500));}await route.continue()});
 await page.getByRole('button',{name:'删除产品档案',exact:true}).click();
 const progress=page.getByRole('button',{name:'正在删除…',exact:true});await progress.waitFor();if(!await progress.isDisabled())throw Error('Deletion button allows duplicates');
 await page.getByRole('status').filter({hasText:'产品档案已删除'}).waitFor();
 if(await page.getByRole('button',{name:/删除交互测试/}).count())throw Error('Deleted product still in directory');
 if((await page.request.get(base+'/api/products/'+target)).status()!==404)throw Error('Product not deleted');
 if(!(await page.request.get(base+'/api/products/'+keep)).ok())throw Error('Other product affected');
 if(previews||deletes!==1||errors.length)throw Error(JSON.stringify({previews,deletes,errors}));
 console.log('Direct deletion UI passed: no preview, no name entry, progress, one request, updated directory, other product preserved.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
