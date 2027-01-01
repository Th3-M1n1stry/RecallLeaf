// Actual local service + empty disposable DB + Edge. Synthetic fixtures only.
// Optional: NODE_PATH pointing to a locally installed Playwright.
// Run from any folder: node public_memory/ui/browser-check.cjs [synthetic screenshot directory]
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {mkdirSync,readFileSync}=require('node:fs');
const {resolve,join}=require('node:path');
const {chromium}=require('playwright');
const root=resolve(__dirname,'../..');
const screenshotDir=process.argv[2];
const code=`
import json, pathlib, tempfile, threading, sys
from public_memory.server import MemoryHTTPServer
with tempfile.TemporaryDirectory(prefix="recallleaf-public-browser-") as tmp:
    server=MemoryHTTPServer(pathlib.Path(tmp)/"test.sqlite3")
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print(json.dumps({"url":server.base_url,"token":server.owner_token}),flush=True)
    sys.stdin.readline()
    server.shutdown()
    server.server_close()
`;
function startServer(){
 const server=spawn(process.env.PUBLIC_MEMORY_TEST_PYTHON||'python',['-u','-c',code],
    {cwd:root,stdio:['pipe','pipe','pipe'],windowsHide:true});
 const ready=new Promise((resolve,reject)=>{
   let text='';const timer=setTimeout(()=>reject(Error('isolated service start timeout')),15000);
   server.once('error',e=>{clearTimeout(timer);reject(e)});
   server.stdout.on('data',chunk=>{
     text+=chunk.toString();const end=text.indexOf('\n');
     if(end>=0){clearTimeout(timer);try{resolve(JSON.parse(text.slice(0,end)))}catch{reject(Error('isolated service startup failed'))}}
   });
   server.once('exit',()=>{clearTimeout(timer);reject(Error('isolated service exited before ready'))});
 });
 return {server,ready};
}
(async()=>{
 const {server,ready}=startServer();
 let browser;
 try{
   const {url:base,token}=await ready;
   browser=await chromium.launch({channel:'msedge',headless:true});
   const ctx=await browser.newContext({viewport:{width:1366,height:768},acceptDownloads:true,colorScheme:'light'});
   const page=await ctx.newPage();page.setDefaultTimeout(15000);
   await page.addInitScript(()=>{
     window.__rlCspViolations=[];
     window.addEventListener('securitypolicyviolation',e=>{
       window.__rlCspViolations.push((e.violatedDirective||'unknown')+':'+(e.blockedURI||'inline'));
     });
   });
   const errors=[],outside=[],csp=[];
   page.on('pageerror',e=>errors.push(e.name));
   page.on('console',m=>{if(/content security policy|refused to/i.test(m.text()))csp.push(m.type()+':'+m.text().slice(0,160))});
   page.on('request',req=>{const u=req.url();if(!u.startsWith(base+'/')&&!u.startsWith('blob:'))outside.push(u.split(':')[0])});
   const btn=name=>page.getByRole('button',{name,exact:true});
   const waitIdle=()=>page.waitForFunction(()=>!document.getElementById('refresh').disabled);
   const nav=async name=>{await waitIdle();await page.locator('.primary-nav').getByRole('button',{name,exact:true}).click()};
   const owner=async(path,method='GET',data,expect=200)=>{
     const result=await ctx.request.fetch(base+path,{method,headers:{'X-Owner-Token':token},...(data===undefined?{}:{data})});
     assert.equal(result.status(),expect,path);
     return result.json();
   };
   const snapshot=()=>owner('/owner/state');
   const agent=async(apiKey,path='/v1/memory/search?q=',expect=200)=>{
     const response=await ctx.request.get(base+path,{headers:{Authorization:'Bearer '+apiKey}});
     assert.equal(response.status(),expect);return response.json();
   };
   const confirm=async name=>{await page.getByRole('dialog').getByRole('button',{name,exact:true}).click();await waitIdle()};
   const agentPayload={filename:'agent-import.json',data_b64:Buffer.from(JSON.stringify({schema_version:1,records:[{title:'助手新增合成记录',body:'模拟助手整理的独立内容'}]})).toString('base64'),mode:'records'};
   const agentImport=async(apiKey,expect)=>{
     const response=await ctx.request.post(base+'/v1/memory/import',{headers:{Authorization:'Bearer '+apiKey},data:agentPayload});
     assert.equal(response.status(),expect,'Agent import status');return response.json();
   };
   if(screenshotDir)mkdirSync(screenshotDir,{recursive:true});
   await page.goto(base+'/#'+encodeURIComponent(token));
   assert.match(await page.title(), /RecallLeaf/);
   await waitIdle();
   assert.equal(new URL(page.url()).hash,'');
   assert.equal((await snapshot()).records.length,0);
   assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   assert.equal((await ctx.cookies()).length,0);

   // 0.6.1 1366x768 first-fold ergonomics check: composer & real-action rail above the fold, import drawer collapsed by default
   await page.setViewportSize({width:1366,height:768});
   const composerTop=await page.locator('#createRecord').evaluate(el=>el.getBoundingClientRect().top);
   assert(composerTop<360,'Home composer should appear in first fold on 1366x768, got top='+composerTop);
   await nav('档案');
   assert.equal(await page.locator('#importDrawer').isHidden(),true,'Import drawer must be collapsed by default');

   // 30 responsive light checks (5 task-oriented destinations x 6 widths)
   for(const [name,key] of [['此刻','home'],['回忆','memories'],['档案','archive'],['记忆馆','bridge'],['设置','settings']]){
     await nav(name);
     for(const width of [320,390,430,768,1366,1680]){
       await page.setViewportSize({width,height:768});
       assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),key+' overflow '+width);
       if(screenshotDir&&[390,1366].includes(width))await page.screenshot({path:join(screenshotDir,key+'-light-'+width+'.png'),fullPage:false});
     }
   }
   await page.emulateMedia({colorScheme:'dark'});await nav('此刻');
   for(const width of [320,390,1366]){
     await page.setViewportSize({width,height:768});
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'dark '+width);
     if(screenshotDir&&[390,1366].includes(width))await page.screenshot({path:join(screenshotDir,'home-dark-'+width+'.png')});
   }
   // RecallLeaf brand mark & SQLite-persisted theme switcher (zero browser storage)
   assert.equal(await page.locator('#brandLogoMount svg').count(),1);
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),'light');
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),'dark');
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),undefined);
   assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   await page.emulateMedia({colorScheme:'light'});await page.setViewportSize({width:1366,height:900});

   // Create & read inside File Library master-detail reader
   const original='仅本机合成原文 <img src="https://invalid.example/pixel">，不能由 Agent 自动读出。';
   await page.locator('#newTitle').fill('纸飞机实验');
   await page.locator('#newBody').fill(original);
   await page.locator('#newTags').fill('练习，生活');
   await btn('记下来').click();await waitIdle();
   await nav('档案');
   await page.locator('#readerTitle').filter({hasText:'纸飞机实验'}).waitFor();
   assert(await page.locator('#readerBodyText').getByText(original,{exact:true}).isVisible());
   assert.equal(await page.locator('#libraryReader img').count(),0);
   let state=await snapshot(),record=state.records[0];
   assert.deepEqual(record.tags,['练习','生活']);
   await page.locator('#readerActionsRow').getByRole('button',{name:'编辑',exact:true}).click();
   await page.locator('#editTitle').fill('纸飞机试验修订');
   await btn('保存修改').click();await waitIdle();
   state=await snapshot();record=state.records[0];assert.equal(record.version,2);

   // Memory Hall: Agents + Grants + Notes subtabs
   await nav('记忆馆');
   await page.locator('#agentName').fill('示例甲');await btn('创建独立令牌').click();await waitIdle();
   const tokenA=await page.locator('#oneTimeToken').textContent();assert(tokenA.length>20);
   await nav('档案');assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   await nav('记忆馆');await page.locator('#agentName').fill('示例乙');await btn('创建独立令牌').click();await waitIdle();
   const tokenB=await page.locator('#oneTimeToken').textContent();assert(tokenB.length>20);
   await btn('我已保存').click();assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   state=await snapshot();
   assert(!JSON.stringify(state).includes(tokenA)&&!JSON.stringify(state).includes(tokenB));
   const a=state.agents.find(x=>x.name==='示例甲'),b=state.agents.find(x=>x.name==='示例乙');
   assert.equal(b.can_import,false);
   await agentImport(tokenB,403);assert.equal((await snapshot()).records.length,1);

   // Switch to Grants sub-tab in Memory Hall
   await page.locator('#bridgeTabGrants').click();
   await page.locator('#grantAgent').selectOption(a.id);await page.locator('#grantRecord').selectOption(record.id);
   assert.equal(await page.locator('#excerpt').inputValue(),'');
   await page.locator('#excerpt').fill('我今天尝试了折纸。');
   await btn('预览并授权').click();
   assert.equal((await snapshot()).grants.length,0);
   await confirm('确认授权');
   const readable=await agent(tokenA);
   assert.equal(readable.results.length,1);
   assert.equal(readable.results[0].excerpt,'我今天尝试了折纸。');
   assert(!JSON.stringify(readable).includes('纸飞机')&&!JSON.stringify(readable).includes('<img'));
   assert.equal((await agent(tokenB)).results.length,0);

   // Settings -> Privacy & Authorization
   await nav('设置');
   await page.locator('[data-settings-tab="privacy"]').click();
   await btn('撤回摘要').click();await confirm('确认撤回');
   assert.equal((await agent(tokenA)).results.length,0);

   // Stale editor fence
   await nav('档案');await page.locator('#readerActionsRow').getByRole('button',{name:'编辑',exact:true}).click();
   await owner('/owner/records/update','POST',{id:record.id,version:record.version,title:'外部合成修订',body:'另一个窗口已经保存。',tags:[]});
   await page.locator('#editTitle').fill('不要覆盖新版本');
   await btn('保存修改').click();await waitIdle();
   assert.equal((await snapshot()).records[0].title,'外部合成修订');
   assert(await page.locator('#editFeedback').isVisible());
   await btn('取消').click();

   // Expand collapsible import drawer & test 3 explicit modes + inline preview vs download-only
   await page.locator('#toggleImportDrawer').click();
   const raw=Buffer.from('{"schema_version":1,"records":[{"title":"不应被自动提取","body":"合成"}]}');
   let importCalls=0;page.on('request',req=>{if(req.url()===base+'/owner/import')importCalls++});
   await page.locator('#importFile').setInputFiles({name:'original.dat',mimeType:'application/octet-stream',buffer:raw});
   assert.equal(await page.locator('#importMode').inputValue(),'original');
   assert.equal(importCalls,0);
   await btn('预览并导入').click();
   assert.equal(importCalls,0);
   await page.getByText('只保留字节，不提取正文；新建 1 条本机档案。',{exact:false}).waitFor();
   await confirm('确认导入');assert.equal(importCalls,1);
   state=await snapshot();
   const attached=state.records.find(r=>r.attachment?.filename==='original.dat');
   assert(attached&&attached.attachment.size===raw.length&&!attached.body.includes('不应被自动提取'));
   const origCard=page.locator('#recordList article').filter({hasText:'original.dat'}).first();
   await origCard.locator('.file-row-file').filter({hasText:'original.dat'}).waitFor();
   await origCard.click();
   const downloadEvent=page.waitForEvent('download');
   await page.locator('#readerAttachmentDownloadBtn').click();
   const downloaded=await downloadEvent;
   assert.equal(downloaded.suggestedFilename(),'original.dat');
   assert.deepEqual(readFileSync(await downloaded.path()),raw);await waitIdle();

   // Strict text mode & inline UTF-8 preview + version-1 records import
   await page.locator('#importMode').selectOption('text');
   const md='# 标题\n\n**保留原样**';
   await page.locator('#importFile').setInputFiles({name:'sample.md',mimeType:'text/plain',buffer:Buffer.from(md)});
   await btn('预览并导入').click();assert.equal(importCalls,1);
   await confirm('确认导入');assert.equal(importCalls,2);
   state=await snapshot();assert.equal(state.records.find(r=>r.attachment?.filename==='sample.md').body,md);
   const sampleCard=page.locator('#recordList article').filter({hasText:'sample.md'}).first();
   await sampleCard.locator('.file-row-file').filter({hasText:'sample.md'}).waitFor();
   await sampleCard.click();
   await page.locator('#readerAttachmentPre').filter({hasText:'保留原样'}).waitFor();

   await page.locator('#importMode').selectOption('records');
   const json={schema_version:1,records:[{title:'导入条目一',body:'合成',provenance:{source_name:'虚构任务',source_type:'export',external_id:'test-1'}},{title:'导入条目二',body:'合成二',tags:['练习']}]};
   await page.locator('#importFile').setInputFiles({name:'bundle.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(json))});
   await btn('预览并导入').click();assert.equal(importCalls,2);
   await page.getByText('将新建 2 条独立记录：',{exact:false}).waitFor();
   await confirm('确认导入');assert.equal(importCalls,3);
   state=await snapshot();assert.equal(state.records.length,5);
   assert.equal(state.records.find(r=>r.title==='导入条目一').provenance.external_id,'test-1');
   await page.locator('#recordList article').filter({hasText:'导入条目一'}).first().click();
   await page.locator('[data-reader-layer="derived"]').click();
   assert(await page.locator('#readerDerivedContent').getByText('来源：虚构任务 · 标准导出 · 来源编号 test-1',{exact:true}).isVisible());

   // Agent write permission toggle & owner-only visibility
   await nav('记忆馆');
   await page.locator('#bridgeTabAgents').click();
   const bCard=page.locator('#agentList article').filter({hasText:'示例乙'});
   await bCard.getByText('新增导入：关闭（默认）',{exact:true}).waitFor();
   await bCard.getByRole('button',{name:'开启新增导入',exact:true}).click();
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,false);
   await confirm('确认开启导入');
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,true);
   assert.equal((await agentImport(tokenB,200)).imported,1);
   await btn('刷新').click();await waitIdle();
   await nav('档案');
   await page.locator('#recordList article').filter({hasText:'助手新增合成记录'}).first().click();
   await page.locator('[data-reader-layer="derived"]').click();
   await page.locator('#readerDerivedContent').getByText('导入助手：示例乙 · ID '+b.id,{exact:true}).waitFor();
   assert.equal((await snapshot()).records.length,6);
   assert.equal((await agent(tokenB)).results.length,0);
   await nav('记忆馆');
   await bCard.getByText('新增导入：已独立允许',{exact:true}).waitFor();
   await bCard.getByRole('button',{name:'关闭新增导入',exact:true}).click();
   await confirm('确认关闭导入');
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,false);
   await agentImport(tokenB,403);

   // Manual grant for opaque attachment + revoke agent + delete attachment
   await page.locator('#bridgeTabGrants').click();
   await page.locator('#grantAgent').selectOption(a.id);
   await page.locator('#grantRecord').selectOption(attached.id);
   await page.locator('#excerpt').fill('我保存了一份合成原件。');
   await btn('预览并授权').click();await confirm('确认授权');
   assert.equal((await agent(tokenA)).results[0].excerpt,'我保存了一份合成原件。');
   const forbidden=await ctx.request.get(base+'/owner/attachment/'+attached.id,{headers:{Authorization:'Bearer '+tokenA}});
   assert.equal(forbidden.status(),403);
   await page.locator('#bridgeTabAgents').click();
   await page.locator('#agentList article').filter({hasText:'示例甲'}).getByRole('button',{name:'撤销助手'}).click();
   await confirm('确认撤销');
   await agent(tokenA,'/v1/memory/search?q=',403);

   await nav('档案');
   await page.locator('#recordList article').filter({hasText:'original.dat'}).first().click();
   await page.locator('#readerActionsRow').getByRole('button',{name:'删除',exact:true}).click();
   await confirm('确认删除');
   const missing=await ctx.request.get(base+'/owner/attachment/'+attached.id,{headers:{'X-Owner-Token':token}});
   assert.equal(missing.status(),404);
   assert(!JSON.stringify(await snapshot()).includes(tokenA));

   // Capture populated showcase screenshots if requested
   if(screenshotDir){
     await page.setViewportSize({width:1366,height:768});
     await nav('档案');await page.screenshot({path:join(screenshotDir,'archive-populated-1366.png')});
     await nav('回忆');await page.screenshot({path:join(screenshotDir,'memories-populated-1366.png')});
     await nav('此刻');await page.screenshot({path:join(screenshotDir,'home-populated-1366.png')});
     await nav('设置');await page.locator('[data-settings-tab="appearance"]').click();
     await page.screenshot({path:join(screenshotDir,'settings-appearance-1366.png')});
     await page.locator('[data-settings-tab="privacy"]').click();
     await page.screenshot({path:join(screenshotDir,'settings-privacy-1366.png')});
   }

   // 0.6.1 Custom user backdrop upload + strict CSP zero-violation verification
   const tinyPng=Buffer.from(
     '89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789cc3f8cfc000000301010018dd8db00000000049454e44ae426082',
     'hex'
   );
   await nav('设置');
   await page.locator('[data-settings-tab="appearance"]').click();
   await page.locator('#backdropFileInput').setInputFiles({name:'cedar-sky.png',mimeType:'image/png',buffer:tinyPng});
   await page.locator('#backdropUploadBtn').click();await waitIdle();
   await page.locator('#backdropStatusText').filter({hasText:'cedar-sky.png'}).waitFor();
   await nav('此刻');
   await page.waitForFunction(()=>{
     const img=document.getElementById('heroCustomImg');
     return Boolean(img&&!img.hidden&&img.complete&&img.naturalWidth>0);
   });
   assert(await page.locator('#heroBanner').evaluate(el=>el.classList.contains('has-custom-backdrop')));
   if(screenshotDir){
     await page.setViewportSize({width:1366,height:768});
     await page.screenshot({path:join(screenshotDir,'home-custom-backdrop-1366.png')});
   }
   await nav('设置');
   await page.locator('[data-settings-tab="appearance"]').click();
   await page.locator('#backdropClearBtn').click();await waitIdle();
   await page.locator('#backdropStatusText').filter({hasText:'当前使用内置场景'}).waitFor();

   await btn('锁定').click();assert(await page.locator('#locked').isVisible());assert(await page.locator('#workspace').isHidden());
   assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   assert(!await page.locator('body').textContent().then(s=>s.includes(original)));
   await page.reload();assert(await page.locator('#locked').isVisible());
   assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   const domCsp=await page.evaluate(()=>Array.isArray(window.__rlCspViolations)?window.__rlCspViolations:[]);
   assert.deepEqual(outside,[]);assert.deepEqual(errors,[]);assert.deepEqual(csp,[]);assert.deepEqual(domCsp,[]);
   console.log('PASS 0.6.1 Edge suite (0 CSP violations + custom backdrop + archive filename): 30 light + 3 dark viewports; 1366 first-fold composer & collapsed import drawer; master-detail File Library + inline UTF-8 preview + 4 layers; 3-subtab Memory Hall; 7-purpose Settings; isolated grants/imports/revokes; zero storage/CSP/external leaks');
 }finally{
   if(browser)await browser.close();
   server.stdin.end('\n');
   await new Promise(resolve=>{const timer=setTimeout(()=>{server.kill();resolve()},5000);server.once('exit',()=>{clearTimeout(timer);resolve()})});
 }
})().catch(e=>{console.error(e.message||e);process.exit(1)});
