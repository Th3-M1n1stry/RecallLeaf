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
   const ctx=await browser.newContext({viewport:{width:1366,height:900},acceptDownloads:true,colorScheme:'light'});
   const page=await ctx.newPage();page.setDefaultTimeout(15000);
   const errors=[],outside=[],csp=[];
   page.on('pageerror',e=>errors.push(e.name));
   page.on('console',m=>{if(/content security policy|refused to/i.test(m.text()))csp.push(m.type())});
   page.on('request',req=>{if(!req.url().startsWith(base+'/'))outside.push(req.url().split(':')[0])});
   const btn=name=>page.getByRole('button',{name,exact:true});
   const waitIdle=()=>page.waitForFunction(()=>!document.getElementById('refresh').disabled);
   const nav=async name=>{await waitIdle();await btn(name).first().click()};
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
   for(const [name,key] of [['此刻','home'],['人生档案','archive'],['Agent 手记','notes'],['记忆桥','bridge'],['隐私控制台','privacy']]){
     await nav(name);
     for(const width of [320,390,430,768,1366,1680]){
       await page.setViewportSize({width,height:900});
       assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),key+' overflow '+width);
       if(screenshotDir&&[390,1366].includes(width))await page.screenshot({path:join(screenshotDir,key+'-light-'+width+'.png'),fullPage:false});
     }
   }
   await page.emulateMedia({colorScheme:'dark'});await nav('此刻');
   for(const width of [320,390,1366]){
     await page.setViewportSize({width,height:900});
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'dark '+width);
     if(screenshotDir&&width===390)await page.screenshot({path:join(screenshotDir,'home-dark-390.png')});
   }
   // RecallLeaf 0.2.0 brand mark and SQLite-persisted theme switcher (zero browser storage).
   assert.equal(await page.locator('#brandLogoMount svg').count(),1);
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),'light');
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),'dark');
   await page.locator('#themeCycle').click();
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),undefined);
   assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   await page.emulateMedia({colorScheme:'light'});await page.setViewportSize({width:1366,height:900});
   const original='仅本机合成原文 <img src="https://invalid.example/pixel">，不能由 Agent 自动读出。';
   await page.locator('#newTitle').fill('纸飞机实验');
   await page.locator('#newBody').fill(original);
   await page.locator('#newTags').fill('练习，生活');
   await btn('记下来').click();await waitIdle();
   await nav('人生档案');
   await page.getByRole('heading',{name:'纸飞机实验',exact:true}).waitFor();
   assert(await page.locator('#recordList').getByText(original,{exact:true}).isVisible());
   assert.equal(await page.locator('#recordList img').count(),0);
   let state=await snapshot(),record=state.records[0];
   assert.deepEqual(record.tags,['练习','生活']);
   await btn('编辑').first().click();await page.locator('#editTitle').fill('纸飞机试验修订');
   await btn('保存修改').click();await waitIdle();
   state=await snapshot();record=state.records[0];assert.equal(record.version,2);
   await nav('记忆桥');
   await page.locator('#agentName').fill('示例甲');await btn('创建独立令牌').click();await waitIdle();
   const tokenA=await page.locator('#oneTimeToken').textContent();assert(tokenA.length>20);
   await nav('人生档案');assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   await nav('记忆桥');await page.locator('#agentName').fill('示例乙');await btn('创建独立令牌').click();await waitIdle();
   const tokenB=await page.locator('#oneTimeToken').textContent();assert(tokenB.length>20);
   await btn('我已保存').click();assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   state=await snapshot();
   assert(!JSON.stringify(state).includes(tokenA)&&!JSON.stringify(state).includes(tokenB));
   const a=state.agents.find(x=>x.name==='示例甲'),b=state.agents.find(x=>x.name==='示例乙');
   assert.equal(b.can_import,false);
   await agentImport(tokenB,403);assert.equal((await snapshot()).records.length,1);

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
   await nav('隐私控制台');
   await btn('撤回摘要').click();await confirm('确认撤回');
   assert.equal((await agent(tokenA)).results.length,0);

   // A stale editor must not write over a newer record version.
   await nav('人生档案');await btn('编辑').first().click();
   await owner('/owner/records/update','POST',{id:record.id,version:record.version,title:'外部合成修订',body:'另一个窗口已经保存。',tags:[]});
   await page.locator('#editTitle').fill('不要覆盖新版本');
   await btn('保存修改').click();await waitIdle();
   assert.equal((await snapshot()).records[0].title,'外部合成修订');
   assert(await page.locator('#editFeedback').isVisible());
   await btn('取消').click();

   // Original mode is default even for valid JSON-shaped bytes; no parsing before explicit confirm.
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
   const fileCard=page.locator('#recordList article').filter({hasText:'original.dat'}).first();
   const downloadEvent=page.waitForEvent('download');
   await fileCard.getByRole('button',{name:'下载原件',exact:true}).click();
   const downloaded=await downloadEvent;
   assert.equal(downloaded.suggestedFilename(),'original.dat');
   assert.deepEqual(readFileSync(await downloaded.path()),raw);await waitIdle();

   // Strict text mode and version-1 records import; explicit preview must not trigger writes.
   await page.locator('#importMode').selectOption('text');
   const md='# 标题\n\n**保留原样**';
   await page.locator('#importFile').setInputFiles({name:'sample.md',mimeType:'text/plain',buffer:Buffer.from(md)});
   await btn('预览并导入').click();assert.equal(importCalls,1);
   await confirm('确认导入');assert.equal(importCalls,2);
   state=await snapshot();assert.equal(state.records.find(r=>r.attachment?.filename==='sample.md').body,md);
   await page.locator('#importMode').selectOption('records');
   const json={schema_version:1,records:[{title:'导入条目一',body:'合成',provenance:{source_name:'虚构任务',source_type:'export',external_id:'test-1'}},{title:'导入条目二',body:'合成二',tags:['练习']}]};
   await page.locator('#importFile').setInputFiles({name:'bundle.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(json))});
   await btn('预览并导入').click();assert.equal(importCalls,2);
   await page.getByText('将新建 2 条独立记录：',{exact:false}).waitFor();
   await confirm('确认导入');assert.equal(importCalls,3);
   state=await snapshot();assert.equal(state.records.length,5);
   assert.equal(state.records.find(r=>r.title==='导入条目一').provenance.external_id,'test-1');
   assert(await page.getByText('来源：虚构任务 · 标准导出 · 来源编号 test-1',{exact:true}).isVisible());

   // Agent write permission is explicit, independent of read grants, and revocable.
   await nav('记忆桥');
   const bCard=page.locator('#agentList article').filter({hasText:'示例乙'});
   await bCard.getByText('新增导入：关闭（默认）',{exact:true}).waitFor();
   await bCard.getByRole('button',{name:'开启新增导入',exact:true}).click();
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,false);
   await confirm('确认开启导入');
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,true);
   if(screenshotDir){
     await bCard.scrollIntoViewIfNeeded();
     await page.screenshot({path:join(screenshotDir,'agent-import-permission-1366.png')});
     await page.setViewportSize({width:390,height:900});
     await bCard.scrollIntoViewIfNeeded();
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Agent permission mobile overflow');
     await page.screenshot({path:join(screenshotDir,'agent-import-permission-390.png')});
     await page.setViewportSize({width:1366,height:900});
   }
   assert.equal((await agentImport(tokenB,200)).imported,1);
   await btn('刷新').click();await waitIdle();
   await nav('人生档案');
   await page.getByRole('heading',{name:'助手新增合成记录',exact:true}).waitFor();
   await page.getByText('导入助手：示例乙 · ID '+b.id,{exact:true}).waitFor();
   assert.equal((await snapshot()).records.find(r=>r.title==='助手新增合成记录').imported_by_agent_id,b.id);
   assert.equal((await snapshot()).records.length,6);
   assert.equal((await agent(tokenB)).results.length,0);
   await nav('记忆桥');
   await bCard.getByText('新增导入：已独立允许',{exact:true}).waitFor();
   await bCard.getByRole('button',{name:'关闭新增导入',exact:true}).click();
   await confirm('确认关闭导入');
   assert.equal((await snapshot()).agents.find(x=>x.id===b.id).can_import,false);
   await agentImport(tokenB,403);
   assert.equal((await snapshot()).records.length,6);
   // Owner may author a manual grant for an opaque attachment; no original bytes are accessible.
   await nav('记忆桥');await page.locator('#grantAgent').selectOption(a.id);
   await page.locator('#grantRecord').selectOption(attached.id);
   await page.locator('#excerpt').fill('我保存了一份合成原件。');
   await btn('预览并授权').click();await confirm('确认授权');
   assert.equal((await agent(tokenA)).results[0].excerpt,'我保存了一份合成原件。');
   const forbidden=await ctx.request.get(base+'/owner/attachment/'+attached.id,{headers:{Authorization:'Bearer '+tokenA}});
   assert.equal(forbidden.status(),403);
   await nav('记忆桥');
   await page.locator('#agentList article').filter({hasText:'示例甲'}).getByRole('button',{name:'撤销助手'}).click();
   await confirm('确认撤销');
   await agent(tokenA,'/v1/memory/search?q=',403);
   assert.equal(await page.locator('#agentList article').filter({hasText:'示例甲'}).getByRole('button',{name:'开启新增导入',exact:true}).count(),0);

   // Deletion removes owner attachment and corresponding entry.
   await nav('人生档案');
   await page.locator('#recordList article').filter({hasText:'original.dat'}).first().getByRole('button',{name:'删除',exact:true}).click();
   await confirm('确认删除');
   const missing=await ctx.request.get(base+'/owner/attachment/'+attached.id,{headers:{'X-Owner-Token':token}});
   assert.equal(missing.status(),404);
   assert(!JSON.stringify(await snapshot()).includes(tokenA));
   await btn('锁定').click();assert(await page.locator('#locked').isVisible());assert(await page.locator('#workspace').isHidden());
   assert.equal(await page.locator('#oneTimeToken').textContent(),'');
   assert(!await page.locator('body').textContent().then(s=>s.includes(original)));
   await page.reload();assert(await page.locator('#locked').isVisible());
   assert.deepEqual(await page.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
   assert.deepEqual(outside,[]);assert.deepEqual(errors,[]);assert.deepEqual(csp,[]);
   console.log('PASS blank owner UI; 24 responsive light checks + 3 dark; create/edit/delete, stale version fence, isolated agent grants/revoke; default-denied independent Agent import, owner-only visibility and revoked write denial; three explicit import modes, provenance, byte-identical attachment download, attachment deletion, no private token persistence, no CSP/page errors or external requests');
 }finally{
   if(browser)await browser.close();
   server.stdin.end('\n');
   await new Promise(resolve=>{const timer=setTimeout(()=>{server.kill();resolve()},5000);server.once('exit',()=>{clearTimeout(timer);resolve()})});
 }
})().catch(e=>{console.error(e.message.slice(0,350),e.stack?.split('\n').find(x=>x.includes('browser-check.cjs:')));process.exitCode=1});
