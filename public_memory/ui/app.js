/* RecallLeaf 0.6.1 Desktop & Web UI logic: zero third-party scripts, cross-origin URLs,
 * browser token/theme storage, or user-controlled HTML injection.
 */
'use strict';
(() => {
 const $ = id => document.getElementById(id);
 const DEFAULT_FOOTER = '续页（RecallLeaf）· 本地优先的个人数字档案与跨 AI 长期记忆层';
 const HERO_SCENES = ['forest_desk','cedar_mist','pine_night','paper_minimal'];
 const emptyState = () => ({
   records:[],agents:[],grants:[],notes:[],note_grants:[],scoped_tokens:[],audit:[],snapshots:[],
   source_conflicts:[],privacy_rules:[],privacy_overrides:[],permission_presets:[],
   privacy_overview:null,library_summary:null,system_health:null,threads:[],batch_privacy_ops:[],
   web_sync:{enabled:false,export_dir:null,last_export_at:null,last_export_count:0},
   ui_preferences:{theme:'system',onboarding_dismissed:false,close_behavior:'tray',reader_font_size:'normal',reading_bookmarks:[],hero_scene:'forest_desk',custom_backdrop:null},
   kill_switch:{paused:false,updated_at:null},runtime:null,desktop:null
 });
 let token = null, secretToken = null, state = emptyState(), verified = false, busy = false;
 let view = 'home', bridgeTab = 'agents', memoriesTab = 'timeline', settingsTab = 'appearance';
 let editing = null, chosen = null, chosenNote = null, sessionEpoch = 0, confirmResolve = null;
 let timelineMode = false, threadsViewMode = false, lastRedactedPreview = null, lastNoteRedactedPreview = null;
 let onboardingDismissed = false, previewAgent = null, connectAgent = null, activeBatchFilter = null;
 let currentTheme = 'system', currentHeroScene = 'forest_desk', backdropObjectUrl = null, backdropLoadedSha = null;
 let attributionTarget = null, evidenceRecord = null;
 let lastCreatedAgentId = null, continueReadingTarget = null, restoreGuideCommand = '', currentRestoreSnapId = null;
 let threadPagerState = {threadKey:null,sourceFilter:null,offset:0,limit:20,query:''};
 let threadReaderContext = null, readerFontSize = 'normal';
 let recordPageLimit = 40, searchDebounceTimer = null;
 let selectedRecordId = null, readerLayer = 'original', libraryCategoryFilter = null;
 let attachmentPreviewCache = new Map(), recordRevisionsCache = new Map();
 let homeActionState = {snapshot:'idle',webSync:'idle',health:'idle',lastError:''};
 let batchFilteredRecords = [], batchSelectedIds = new Set();
 let handoffPreview = null;
 let stagedDropFiles = [], snapshotVerifyStatus = new Map(), osDropCheckingEpoch = null, osDropNames = [];
 const urlDesktopHint = new URLSearchParams(location.search).get('desktop') === '1';

 const byId = (items,id) => items.find(x => String(x.id) === String(id));
 const text = value => typeof value === 'string' ? value : value == null ? '' : String(value);
 const tagsOf = record => Array.isArray(record?.tags) ? record.tags.filter(x=>typeof x==='string') : [];
 const parseTags = input => [...new Set(text(input).split(/[,，、;；\n]+/).map(x=>x.trim()).filter(Boolean))];
 const label = (record) => text(record?.title).trim()||'无标题记录';
 const agentName = id => byId(state.agents,id)?.name || '已不存在的助手';
 const kindLabel = k => ({fact:'本人事实',reflection:'随想感悟',preference:'长期偏好',dialogue:'对话摘录',decision:'重要决定',original:'原件档案',agent_inferred:'助手推断'})[k]||'本人事实';
 const reliabilityLabel = r => ({original:'本人原件',supplement:'补充整理',derived:'归纳/推断',unverified:'待核实归属'})[r]||text(r);
 const zoneLabel = z => ({local_stdio:'本机直连',cloud_llm:'本机桥接云端模型',cloud_remote:'独立云端网关'})[z]||'本机直连';
 const slotLabel = s => ({preferences:'简报·偏好',recent:'简报·近期',active:'简报·进行中'})[s]||'仅按需检索';
 const channelLabel = c => ({local_read:'本机读取',web_sync:'静态 Web 同步',mcp_share:'本机 MCP',cloud_analysis:'云端分析'})[c]||text(c);
 const overrideLabel = m => ({sensitive_exclude:'敏感保护',explicit_deny:'单条显式拒绝',explicit_allow:'单条显式放行'})[m]||text(m);
 const noteTypeLabel = t => ({unsaid:'想说但没说的话',reflection:'独立反思',suggestion:'建议',open_question:'待探索问题',handoff:'交接备忘'})[t]||t;
 const noteStatusLabel = s => ({active:'生效中',archived:'已归档',retracted:'已撤回'})[s]||s;
 const riskLabel = r => ({high:'高风险敏感/注入特征',medium:'中等敏感风险',low:'低风险'})[r]||'';
 const continuityStateLabel = s => ({complete:'连续完整',gap_before:'前段存在缺口',partial:'部分节选',missing_media:'含缺失附件/媒体'})[s]||text(s);
 const snapshotReasonLabel = r => ({'pre-upgrade':'升级前自动快照','pre-rollback':'回退前保护快照',manual:'手动快照'})[r]||text(r);
 const batchOpTypeLabel = t => ({batch_grant:'批量授权摘要',batch_revoke:'批量撤回授权',batch_set_override:'批量设置保护/例外',batch_clear_override:'批量清除保护/例外',grant:'批量授权摘要',revoke:'批量撤回授权',set_override:'批量设置保护/例外',clear_override:'批量清除保护/例外'})[t]||text(t)||'批量操作';
 function friendlyError(error){
   if(!error)return '操作未能完成，请刷新页面后重试。';
   if(error.name==='AbortError')return '等待本机响应超时。请先点右上角「刷新」核对操作是否已完成，再决定是否重试。';
   const raw=text(error.message||error).trim();
   if(!raw)return '操作未能完成，请刷新页面后重试。';
   const low=raw.toLowerCase();
   if(low.includes('failed to fetch')||low.includes('networkerror')||low.includes('load failed'))
     return '暂时连不上本机续页服务。请确认续页仍在运行（桌面托盘或终端窗口）；如果已关闭，重新启动后再试。';
   const exact={
     'invalid request':'填写的内容或选项格式不符合要求，请核对日期（如 2026-11-12）、可信度或必填项后再试。',
     'access denied':'管理会话已失效或当前无权执行此操作。桌面端可点击托盘图标重新打开；终端模式输入 o 回车即可。',
     'not found':'找不到对应的记录、助手或授权（可能已被删除或撤销），请点右上角「刷新」同步最新状态。',
     'rate limit exceeded':'操作或请求过于频繁，请稍等片刻后再试。',
     'source conflict':'检测到同来源重复或内容冲突，为防止覆盖既有档案已中止本次导入，请先核对已有记录。',
     'import conflict':'检测到同来源重复或内容冲突，为防止覆盖既有档案已中止本次导入。',
     'idempotency key conflict':'检测到相同的重复提交标记但正文内容不同，已拒绝覆盖写入。',
     'web_sync_disabled':'本机静态 Web 同步当前处于关闭状态，请先点击「开启静态 Web 同步」后再执行导出。',
     'kill_switch_paused':'当前已开启「全局紧急熔断」，已暂停静态 Web 同步与外部访问；如需导出请先恢复访问。',
     'local service error':'本机服务处理时遇到意外情况，你的档案数据未受损。请刷新页面重试，或查看启动提示。'
   };
   return exact[low]||raw;
 }
 const stamp = value => {
   if(value==null||value==='')return '';
   const raw=typeof value==='number'&&value<1e12?value*1000:value;
   const date=new Date(raw);
   return Number.isFinite(date.getTime())?date.toLocaleString('zh-CN',{dateStyle:'medium',timeStyle:'short'}):text(value).slice(0,80);
 };
 const todayIso = () => {
   const d=new Date();
   return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
 };
 const monthKey = record => {
   const src=text(record.occurred_at||record.created_at||record.updated_at);
   if(src.length>=7)return src.slice(0,7);
   if(src.length>=4)return src.slice(0,4);
   return '未注明时间';
 };
 const actionNames = {
   'record.create':'创建记录','record.update':'更新记录','record.delete':'删除记录','record.list':'核对本机记录',
   'record.import':'导入本机记录','record.import.agent':'助手导入记录','record.review':'核对记录状态','record.review.batch':'批量核对记录','record.export':'导出标准 JSON',
   'record.attribution':'确认记录归属','evidence.verify':'核验原件出处','evidence.pin':'锚定原件版本',
   'import.batch_delete':'撤销导入批次','agent.create':'创建助手','agent.revoke':'撤销助手','agent.list':'核对助手清单',
   'agent.policy':'更新助手策略','agent.import.allow':'开启助手新增导入','agent.import.revoke':'关闭助手新增导入','agent.import':'助手新增导入','record.import.conflict':'待核对导入同源冲突（仅机主可见）',
   'agent.notes.allow':'开启助手自主手记','agent.notes.revoke':'关闭助手自主手记',
   'agent.mcp':'本机 MCP 接入','agent.rate_limited':'触发速率限制','gateway.rate_limited':'远程网关限流','gateway.zone_block':'云端网关拦截本机令牌',
   'gateway.auth':'云端网关鉴权','gateway.boundary':'云端网关边界检查','gateway.access':'云端网关访问拦截',
   'grant.allow':'授予摘要','grant.create':'授予摘要','grant.revoke':'撤回摘要','grant.invalidate':'旧版摘要失效','grant.list':'核对授权清单','grant.handoff':'跨助手交接摘要授权',
   'privacy.rule.create':'新建长期隐私规则','privacy.rule.update':'更新长期隐私规则','privacy.rule.delete':'删除长期隐私规则',
   'privacy.override.set':'设置单条隐私例外','privacy.override.clear':'清除单条隐私例外',
   'privacy.batch.apply':'执行批量隐私操作','privacy.batch.undo':'撤销批量隐私操作',
   'privacy.preset.create':'新建权限预设','privacy.preset.delete':'删除权限预设',
   'web_sync.config':'更新本机 Web 同步设置','web_sync.export':'执行本机静态 Web 导出','web_sync.purge':'清空本机 Web 导出目录',
   'agent.brief':'拉取启动记忆简报','agent.read':'读取授权摘要','agent.search':'检索授权摘要',
   'agent.note.write':'撰写 Agent 手记','agent.note.edit':'修订 Agent 手记','agent.note.list':'列举 Agent 手记','agent.note.read':'读取 Agent 手记',
   'note.list':'核对手记清单','note.delete':'删除 Agent 手记','note.status':'更新手记状态',
   'note_grant.allow':'授权手记跨助手交接','note_grant.revoke':'撤回手记交接','note_grant.invalidate':'旧版手记交接失效',
   'scoped_token.create':'签发短时会话令牌','scoped_token.revoke':'吊销短时会话令牌',
   'attachment.save':'保存本机原件','attachment.get':'下载原件',
   'snapshot.pre_upgrade':'升级前自动快照','snapshot.create':'创建本机快照','snapshot.verify':'校验本机快照',
   'snapshot.restore_cmd':'生成离线回退命令','snapshot.restore':'离线恢复本机快照',
   'owner.session.redeem':'兑换单次启动会话票据',
   'kill_switch.enable':'开启全局熔断','kill_switch.disable':'关闭全局熔断','audit.purge':'清理审计日志'
 };
 const outcomeNames = {
   invalid_request:'无效请求',not_found:'不存在',denied:'拒绝',paused:'熔断拦截',
   zone_denied:'信任域不符',channel_denied:'通道未允许',rate_limited:'触发限流',idempotent_replay:'幂等重放',
   idempotency_conflict:'幂等键内容冲突',batch_retracted:'已撤销批次拒绝重放',failed:'失败',
   scope_denied:'超出子作用域',mismatch:'校验不一致',partial:'部分完成/仅字节核验',
   within_batch_conflict:'同批载荷内部重复或冲突',
   duplicate_external_id:'同源原始编号重复',conflict_external_id:'同源原始编号内容冲突',
   duplicate_thread_sequence:'同源连续序号重复',conflict_thread_sequence:'同源连续序号内容冲突',
   invalid_host:'非法 Host',invalid_origin:'非法 Origin',missing_bearer:'缺少 Bearer 令牌',
   invalid_token_format:'令牌格式无效',invalid_jwt:'JWT 校验失败',invalid_or_revoked:'令牌无效或已撤销',
   owner_token_forbidden:'拒绝使用机主令牌'
 };

 function element(tag,content='',cls=''){
   const item=document.createElement(tag);
   if(cls)item.className=cls;
   if(content!=='')item.textContent=text(content);
   return item;
 }
 function append(parent,...items){for(const item of items)parent.append(item);return parent;}
 function button(title,click,cls='quiet'){
   const node=element('button',title,cls);
   node.type='button';node.dataset.operation='true';node.addEventListener('click',click);
   return node;
 }
 function clearNode(node){node.replaceChildren()}
 function applyTheme(themeName){
   const valid=['system','light','dark'].includes(themeName)?themeName:'system';
   currentTheme=valid;
   if(valid==='system')document.documentElement.removeAttribute('data-theme');
   else document.documentElement.dataset.theme=valid;
   const meta={system:{label:'跟随系统',icon:'monitor'},light:{label:'暖纸日间',icon:'sun'},dark:{label:'松墨夜间',icon:'moon'}}[valid];
   $('themeLabel').textContent=meta.label;
   if($('settingsThemeSelect'))$('settingsThemeSelect').value=valid;
   const iconHost=$('themeIcon');
   if(window.RecallLeafBrand?.createIcon)iconHost.replaceChildren(window.RecallLeafBrand.createIcon(meta.icon,15));
   else iconHost.textContent='';
 }
 async function cycleTheme(){
   const order=['system','light','dark'];
   const next=order[(order.indexOf(currentTheme)+1)%order.length];
   applyTheme(next);
   if(verified&&token&&!busy){
     try{await api('/owner/ui/preferences',{theme:next})}catch{}
   }
 }
 function revokeBackdropObjectUrl(){
   if(backdropObjectUrl){try{URL.revokeObjectURL(backdropObjectUrl)}catch{}backdropObjectUrl=null}
   backdropLoadedSha=null;
   if($('heroCustomImg')){$('heroCustomImg').hidden=true;$('heroCustomImg').removeAttribute('src')}
 }
 async function applyHeroAppearance(sceneKey,customMeta){
   const valid=HERO_SCENES.includes(sceneKey)?sceneKey:'forest_desk';
   currentHeroScene=valid;
   const hero=$('heroBanner');
   if(hero){
     for(const s of HERO_SCENES)hero.classList.remove('scene-'+s);
     hero.classList.add('scene-'+valid);
   }
   window.RecallLeafBrand?.mountHeroScene?.(valid);
   document.querySelectorAll('[data-hero-scene]').forEach(btn=>{
     btn.classList.toggle('active',btn.dataset.heroScene===valid&&!customMeta?.present);
   });
   const hasCustom=!!(customMeta&&customMeta.present&&verified&&token);
   if($('backdropStatusText')){
     $('backdropStatusText').textContent=hasCustom?('自定义插画：'+neutralName(customMeta.filename||'backdrop')+'（'+Math.max(1,Math.round(Number(customMeta.size||0)/1024))+' KB）'):'当前使用内置场景';
     $('backdropStatusText').className='tag'+(hasCustom?' ok':' inactive');
   }
   if($('backdropClearBtn'))$('backdropClearBtn').hidden=!hasCustom;
   if(!hasCustom){
     revokeBackdropObjectUrl();
     if(hero)hero.classList.remove('has-custom-backdrop');
     if($('heroArtworkMount'))$('heroArtworkMount').hidden=false;
     return;
   }
   if(backdropLoadedSha&&backdropLoadedSha===customMeta.sha256&&backdropObjectUrl){
     if(hero)hero.classList.add('has-custom-backdrop');
     if($('heroArtworkMount'))$('heroArtworkMount').hidden=true;
     if($('heroCustomImg')){$('heroCustomImg').src=backdropObjectUrl;$('heroCustomImg').hidden=false}
     return;
   }
   const epoch=sessionEpoch;
   try{
     const resp=await fetch('/owner/ui/backdrop',{headers:{'X-Owner-Token':token},cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer'});
     if(epoch!==sessionEpoch||!resp.ok)return;
     const blob=await resp.blob();
     if(epoch!==sessionEpoch)return;
     revokeBackdropObjectUrl();
     backdropObjectUrl=URL.createObjectURL(blob);
     backdropLoadedSha=customMeta.sha256||'loaded';
     if(hero)hero.classList.add('has-custom-backdrop');
     if($('heroArtworkMount'))$('heroArtworkMount').hidden=true;
     if($('heroCustomImg')){$('heroCustomImg').src=backdropObjectUrl;$('heroCustomImg').hidden=false}
   }catch{}
 }
 async function setHeroScene(nextScene){
   const valid=HERO_SCENES.includes(nextScene)?nextScene:'forest_desk';
   currentHeroScene=valid;
   if(verified&&token&&!busy){
     await mutate('/owner/ui/preferences',{hero_scene:valid},'已切换首页氛围场景并保存到本机档案库。');
   }else{
     applyHeroAppearance(valid,null);
   }
 }
 async function cycleHeroScene(){
   const next=HERO_SCENES[(HERO_SCENES.indexOf(currentHeroScene)+1)%HERO_SCENES.length];
   await setHeroScene(next);
 }
 async function uploadCustomBackdrop(){
   const input=$('backdropFileInput');
   const file=input?.files?.[0];
   if(!file){showNotice('请先选择一张本机 PNG / JPEG / WebP 图片。',true);return}
   if(file.size>2*1024*1024){showNotice('自定义背景图需不超过 2 MiB，请压缩后再试。',true);return}
   const buf=await file.arrayBuffer();
   const b64=asBase64(buf);
   await mutate('/owner/ui/backdrop',{filename:file.name,media_type:file.type||'image/png',data_b64:b64},'自定义宽幅背景已保存到本机档案库。',()=>{if(input)input.value=''});
 }
 async function clearCustomBackdrop(){
   await mutate('/owner/ui/backdrop/clear',{},'已恢复内置森林纸页氛围场景。',()=>revokeBackdropObjectUrl());
 }
 async function copyText(content,okMessage){
   try{await navigator.clipboard.writeText(content);showNotice(okMessage)}
   catch{showNotice('浏览器未允许自动复制，请手动选中后复制。',true)}
 }
 function showNotice(message='',error=false){
   const field=$('notice');
   let safe=text(message).slice(0,500);
   for(const item of [token,secretToken])if(item)safe=safe.split(item).join('[已隐藏]');
   field.textContent=safe;field.hidden=!safe;field.classList.toggle('error',error);
   if($('editDialog').open){$('editFeedback').textContent=error?safe:'';$('editFeedback').hidden=!error||!safe;}
 }
 function hideSecret(){
   secretToken=null;lastCreatedAgentId=null;$('oneTimeToken').textContent='';$('tokenPanel').hidden=true;
   if($('openWizardAfterCreate'))$('openWizardAfterCreate').hidden=true;
 }
 function showSecret(value,heading='新 Agent 令牌 · 仅这一次展示',agentId=null){
   hideSecret();
   if(typeof value!=='string'||!value)throw Error('服务器未返回新令牌。请核对列表。');
   if(view!=='bridge')return;
   secretToken=value;lastCreatedAgentId=agentId;$('tokenPanelTitle').textContent=heading;
   $('oneTimeToken').textContent=value;$('tokenPanel').hidden=false;
   if($('openWizardAfterCreate'))$('openWizardAfterCreate').hidden=!agentId;
   $('oneTimeToken').focus();
 }
 function clearScan(){
   lastRedactedPreview=null;
   $('scanBox').hidden=true;
   $('scanBox').classList.remove('risk-high','risk-medium');
   $('applyRedacted').hidden=true;
 }
 function clearNoteScan(){
   lastNoteRedactedPreview=null;
   $('noteScanBox').hidden=true;
   $('noteScanBox').classList.remove('risk-high','risk-medium');
   $('applyNoteRedacted').hidden=true;
 }
 function clearGrantRef(){
   $('grantRecordRef').hidden=true;
   $('grantRefTitle').textContent='本机原文对照（仅本机参考，不会自动发送）';
   $('grantRefMeta').textContent='';
   $('grantRefBody').textContent='';
 }
 function updateGrantReference(){
   const row=chosen&&byId(state.records,chosen.id);
   if(!row){clearGrantRef();return}
   $('grantRefTitle').textContent='本机原文对照 · '+label(row);
   const metaParts=[row.occurred_at?'发生于 '+text(row.occurred_at):'',kindLabel(row.record_kind),'版本 '+text(row.version),
     row.source_folder?'文件夹 '+text(row.source_folder):'',
     tagsOf(row).length?'标签：'+tagsOf(row).join('、'):''].filter(Boolean);
   $('grantRefMeta').textContent=metaParts.join(' · ');
   const bodyText=text(row.body);
   $('grantRefBody').textContent=bodyText.trim()?bodyText:'（此记录为原件保存，未提取正文；你可以手写一句说明作为摘要。）';
   $('copyRecordToExcerpt').hidden=!bodyText.trim();
   $('grantRecordRef').hidden=false;
 }
 function closeBriefPreview(){
   previewAgent=null;clearNode($('briefPreviewBody'));clearNode($('previewSearchResults'));
   $('briefPreviewMeta').textContent='';$('previewSearchInput').value='';
   if($('briefPreviewDialog').open)$('briefPreviewDialog').close();
 }
 function closeConnectDialog(){
   connectAgent=null;$('connectMeta').textContent='';$('connectHint').textContent='';$('connectSnippet').textContent='';
   if($('connectDialog').open)$('connectDialog').close();
 }
 function closeRestoreGuideDialog(){
   restoreGuideCommand='';currentRestoreSnapId=null;$('restoreGuideMeta').textContent='';$('restoreGuideCmd').textContent='';
   if($('launchDesktopRestoreBtn'))$('launchDesktopRestoreBtn').hidden=true;
   if($('restoreGuideSteps'))clearNode($('restoreGuideSteps'));
   if($('restoreGuideDialog')?.open)$('restoreGuideDialog').close();
 }
 function closeThreadDialog(){
   threadReaderContext=null;
   if($('threadLocalSearch'))$('threadLocalSearch').value='';
   if($('threadMatchStat'))$('threadMatchStat').textContent='';
   if($('threadToc')){clearNode($('threadToc'));$('threadToc').hidden=true}
   clearNode($('threadBody'));clearNode($('threadPagerTop'));$('threadPagerTop').hidden=true;$('threadMeta').textContent='';
   if($('threadDialog').open)$('threadDialog').close();
 }
 function closeEvidenceDialog(){
   evidenceRecord=null;clearNode($('evidenceBody'));$('evidenceMeta').textContent='';$('pinEvidenceBtn').hidden=true;
   if($('evidenceDialog').open)$('evidenceDialog').close();
 }
 function closeRecordRevisionsDialog(){
   clearNode($('recordRevisionsBody'));$('recordRevisionsMeta').textContent='';
   if($('recordRevisionsDialog').open)$('recordRevisionsDialog').close();
 }
 function closeAttributionDialog(){
   attributionTarget=null;$('attributionForm').reset();$('attributionMeta').textContent='';
   if($('attributionDialog').open)$('attributionDialog').close();
 }
 function dismissDialogs(){
   if(confirmResolve){const resolve=confirmResolve;confirmResolve=null;resolve(false)}
   closeBriefPreview();closeConnectDialog();closeRestoreGuideDialog();closeThreadDialog();closeEvidenceDialog();
   closeRecordRevisionsDialog();closeAttributionDialog();
   clearNode($('revisionsBody'));
   for(const id of ['confirmDialog','editDialog','revisionsDialog'])if($(id).open)$(id).close();
   $('confirmText').textContent='';$('confirmHeading').textContent='请确认';$('confirmSubmit').textContent='确认';
   editing=null;$('editRecord').reset();
 }
 function lock(){
   const wasDesktop=!!state.desktop?.active||urlDesktopHint;
   sessionEpoch++;token=null;verified=false;busy=false;state=emptyState();chosen=null;chosenNote=null;
   onboardingDismissed=false;activeBatchFilter=null;threadsViewMode=false;continueReadingTarget=null;batchFilteredRecords=[];batchSelectedIds.clear();
   recordPageLimit=40;if(searchDebounceTimer){clearTimeout(searchDebounceTimer);searchDebounceTimer=null}
   stagedDropFiles=[];snapshotVerifyStatus.clear();osDropCheckingEpoch=null;osDropNames=[];
   selectedRecordId=null;libraryCategoryFilter=null;readerLayer='original';
   attachmentPreviewCache.clear();recordRevisionsCache.clear();revokeBackdropObjectUrl();
   homeActionState={snapshot:'idle',webSync:'idle',health:'idle',lastError:''};
   hideSecret();clearScan();clearNoteScan();clearGrantRef();dismissDialogs();
   for(const id of ['createRecord','createAgent','createGrant','importForm','createNoteGrant','createScopedToken','createPrivacyRuleForm'])$(id).reset();
   if($('snapshotNoteInput'))$('snapshotNoteInput').value='';
   if($('batchPreviewBox')){$('batchPreviewBox').hidden=true;clearNode($('batchPreviewBox'))}
   clearHandoffPreview()
   if($('osDroppedBanner'))$('osDroppedBanner').hidden=true;
   if($('desktopBadge'))$('desktopBadge').hidden=true;
   if($('desktopOpenWeb'))$('desktopOpenWeb').hidden=true;
   if($('desktopExitBtn'))$('desktopExitBtn').hidden=true;
   if($('lockedDesktopHint'))$('lockedDesktopHint').hidden=!wasDesktop;
   importInfo();renderStagedFiles();
   $('search').value='';$('noteSearch').value='';$('grantAgentFilter').value='all';
   $('privacySummary').textContent='';
   $('footerMeta').textContent=DEFAULT_FOOTER;
   render();
   $('workspace').hidden=true;$('pauseBanner').hidden=true;$('locked').hidden=false;
   $('sessionState').textContent='管理会话已锁定';$('sessionState').classList.remove('online');
   $('refresh').disabled=true;$('lock').disabled=true;showNotice('');
 }
 async function redeemLaunchTicket(ticketValue){
   const epoch=++sessionEpoch;
   $('locked').hidden=true;$('workspace').hidden=false;
   $('lock').disabled=false;$('sessionState').textContent='正在兑换单次启动会话票据';
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
   try{
     const response=await fetch('/owner/session/redeem',{
       method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({ticket:ticketValue}),
       cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',
       signal:controller.signal
     });
     if(epoch!==sessionEpoch)return;
     let result=null;
     try{result=await response.json()}catch{}
     if(!response.ok||!result||typeof result.owner_token!=='string'||!result.owner_token||result.owner_token.length>1024||/\s/.test(result.owner_token)){
       lock();
       showNotice('单次启动票据已过期或已使用。请在托盘菜单点「打开主窗口」，或在终端输入 o 回车重新打开。',true);
       return;
     }
     token=result.owner_token;
     $('sessionState').textContent='正在核对本机权限';
     reload();
   }catch{
     if(epoch===sessionEpoch){
       lock();
       showNotice('未能兑换本机启动票据，请确认续页本机服务正在运行后重新打开窗口。',true);
     }
   }finally{clearTimeout(timer)}
 }
 function activate(){
   const hash=location.hash.slice(1);
   if(location.hash)history.replaceState(null,'',location.pathname+location.search);
   let value='';
   try{value=decodeURIComponent(hash)}catch{}
   if(value.startsWith('ticket=')){
     const ticketValue=value.slice(7);
     if(!ticketValue||ticketValue.length>512||/\s/.test(ticketValue)){lock();return}
     redeemLaunchTicket(ticketValue);
     return;
   }
   if(value.startsWith('token='))value=value.slice(6);
   if(value.startsWith('owner='))value=value.slice(6);
   if(!value||value.length>1024||/\s/.test(value)){lock();return}
   token=value;sessionEpoch++;
   $('locked').hidden=true;$('workspace').hidden=false;
   $('lock').disabled=false;$('sessionState').textContent='正在核对本机权限';
   reload();
 }
 function neutralName(value){
   const v=text(value).replace(/\\/g,'/').split('/').filter(Boolean).at(-1)||'未命名';
   return v.replace(/[\u0000-\u001f\u007f]/g,'').slice(0,512);
 }
 function importInfo(){
   const mode=$('importMode').value,file=$('importFile').files[0];
   $('schemaInfo').hidden=mode!=='records';
   $('importHint').textContent=({
     original:'任意文件类型均可，仅保留原件字节，不提取正文。',
     text:'仅当你明确选择此方式时，读取 UTF-8 文字，不解读 Markdown 或识别其他格式；同时保留原件。',
     records:'只读取你准备好的版本 1 JSON 结构化记录。不会自动转换未知导出格式。'
   })[mode]||'请选择一种明确方式。';
   $('fileInfo').textContent=file?neutralName(file.name)+' · '+file.size.toLocaleString('zh-CN')+' 字节 · 尚未读取':'尚未选择文件。';
   $('importSubmit').disabled=busy||!verified||!token||!file;
 }
 function renderStagedFiles(){
   const box=$('stagedFilesBox'),list=$('stagedFilesList'),heading=$('stagedFilesHeading');
   if(!box||!list)return;
   clearNode(list);
   if($('importStagedBatch'))$('importStagedBatch').disabled=busy||!verified||!token||!stagedDropFiles.length;
   if(!stagedDropFiles.length){box.hidden=true;return}
   box.hidden=false;
   heading.textContent='待批量导入队列（'+stagedDropFiles.length+' 份）· 将统一按当前导入方式「'+({original:'原件保存',text:'UTF-8 纯文本',records:'标准 JSON v1'}[$('importMode').value]||$('importMode').value)+'」逐份确认导入';
   stagedDropFiles.forEach((f,idx)=>{
     const li=element('li');
     li.append(element('span',neutralName(f.name)+' · '+f.size.toLocaleString('zh-CN')+' 字节'));
     const rm=element('button','移除','quiet mini-btn');
     rm.type='button';
     rm.addEventListener('click',()=>{stagedDropFiles.splice(idx,1);renderStagedFiles()});
     li.append(rm);
     list.append(li);
   });
 }
 function handleDroppedFiles(fileList){
   const incoming=[...(fileList||[])].filter(Boolean);
   if(!incoming.length)return;
   if(incoming.length===1){
     stagedDropFiles=[];renderStagedFiles();
     try{
       const dt=new DataTransfer();dt.items.add(incoming[0]);
       $('importFile').files=dt.files;importInfo();
       showNotice('已选择拖放文件「'+neutralName(incoming[0].name)+'」。请确认导入方式后点「预览并导入」。');
       return;
     }catch{}
   }
   const capped=incoming.slice(0,20);
   $('importFile').value='';importInfo();
   stagedDropFiles=capped;
   renderStagedFiles();
   showNotice('已将 '+capped.length+' 份拖放文件加入待导入队列（当前导入方式：'+({original:'原件保存',text:'UTF-8 纯文本',records:'标准 JSON v1'}[$('importMode').value]||$('importMode').value)+'）。核对无误后点击「预览并导入队列」。'+(incoming.length>capped.length?' 本次仅载入前 20 份，其余请另选。':''));
 }
 async function previewAndImportStagedFiles(){
   if(!verified||busy||!token||!stagedDropFiles.length)return;
   const mode=$('importMode').value;
   const files=stagedDropFiles.slice();
   const bad=files.find(f=>f.size<1||f.size>8*1024*1024||f.name.length>160);
   if(bad){showNotice('队列中的文件「'+neutralName(bad.name)+'」为空、超过 8 MiB 或文件名超 160 字符，请先移除后再试。',true);return}
   const modeName=({original:'原件保存（仅保留字节，不解析正文）',text:'UTF-8 纯文本（原样保存文字并保留原件）',records:'标准 JSON（版本 1）'})[mode]||mode;
   const summary='即将按「'+modeName+'」逐份导入 '+files.length+' 份文件：\n'+files.map((f,i)=>(i+1)+'. '+neutralName(f.name)+'（'+f.size.toLocaleString('zh-CN')+' 字节）').join('\n')+'\n\n全部记录默认仅留在你的本机，不会自动开放给任何 AI 助手。';
   if(!await confirmAction('确认批量导入拖放文件',summary,'确认批量导入'))return;
   const epoch=sessionEpoch;
   setBusy(true);showNotice('');
   let okCount=0,totalRecords=0,failedNames=[],failedFiles=[];
   try{
     for(const file of files){
       if(epoch!==sessionEpoch)return;
       try{
         const bytes=await file.arrayBuffer();
         const result=await api('/owner/import',{filename:file.name,data_b64:asBase64(bytes),mode});
         okCount++;totalRecords+=Array.isArray(result?.records)?result.records.length:1;
       }catch(err){failedFiles.push(file);failedNames.push(neutralName(file.name)+'（'+friendlyError(err)+'）')}
     }
     if(epoch!==sessionEpoch)return;
     stagedDropFiles=failedFiles;renderStagedFiles();
     try{await load()}catch{}
     if(failedNames.length){
       showNotice('已完成 '+okCount+'/'+files.length+' 份导入（新建 '+totalRecords+' 条）；未通过：'+failedNames.join('；'),true);
     }else{
       showNotice('已成功导入全部 '+okCount+' 份文件，共新建 '+totalRecords+' 条本机记录（默认保持私密）。');
     }
   }finally{if(epoch===sessionEpoch)setBusy(false)}
 }
 function buildAgentOrganizePrompt(){
   return [
     '请帮我把下面提供的原始资料（聊天记录 / 笔记 / 备忘）整理为「续页 RecallLeaf 标准 JSON（版本 1）」，以便我审核后导入我的本地个人记忆库。',
     '',
     '请严格遵守以下原则：',
     '1. 原件、本人事实与 AI 推断必须分离：本人亲历或明确写下的事实设 kind="fact"，随想感悟设 kind="reflection"，你总结或推测的内容设 kind="agent_inferred" 并在正文标明。',
     '2. 不确定的日期、发言人或背景不要编造：保留 occurred_at 为明确日期（YYYY-MM-DD 或 YYYY-MM，不确定则省略）；若无法确认作者，请把 source_reliability 设为 "unverified"。',
     '3. 连续长对话请统一填写 provenance.source_name、source_type、continuity.thread_key 与递增的 sequence_no；若中间有缺页，标明 continuity_state="gap_before" 并写 gap_note。',
     '4. 只输出符合下方 schema_version: 1 的纯 JSON（1–100 条），不要附带多余解释：',
     $('importSchemaSample')?$('importSchemaSample').textContent:''
   ].join('\n');
 }
 function validImportRecord(row){
   if(!row||typeof row!=='object'||Array.isArray(row)||Object.keys(row).some(k=>!['title','body','tags','provenance','occurred_at','kind','continuity','evidence','source_folder','participants','source_reliability'].includes(k))
      ||typeof row.title!=='string'||!row.title.trim()||row.title.length>512||typeof row.body!=='string'||row.body.length>1048576)return false;
   if('tags' in row&&(!Array.isArray(row.tags)||row.tags.length>32||row.tags.some(t=>typeof t!=='string'||!t.trim()||t.length>64)))return false;
   if('occurred_at' in row&&row.occurred_at!=null&&(typeof row.occurred_at!=='string'||!/^(?:19|20)\d{2}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$/.test(row.occurred_at)))return false;
   if('kind' in row&&row.kind!=null&&!['fact','reflection','agent_inferred','preference','dialogue','decision','original'].includes(row.kind))return false;
   const p=row.provenance;
   if(p!=null&&(!p||typeof p!=='object'||Array.isArray(p)||Object.keys(p).some(k=>!['source_name','source_type','external_id','source_channel','source_actor_alias','source_conversation_ref'].includes(k))
      ||typeof p.source_name!=='string'||!p.source_name.trim()||!['md','txt','chat','export','other'].includes(p.source_type)
      ||['external_id','source_channel','source_actor_alias','source_conversation_ref'].some(k=>k in p&&p[k]!=null&&typeof p[k]!=='string')))return false;
   const c=row.continuity;
   if(c!=null&&(!c||typeof c!=='object'||Array.isArray(c)||Object.keys(c).some(k=>!['thread_key','sequence_no','continuity_state','gap_note'].includes(k))
      ||('thread_key' in c&&c.thread_key!=null&&(typeof c.thread_key!=='string'||c.thread_key.length>128))
      ||('sequence_no' in c&&c.sequence_no!=null&&(!Number.isInteger(c.sequence_no)||c.sequence_no<0||c.sequence_no>100000000))
      ||('continuity_state' in c&&c.continuity_state!=null&&!['complete','gap_before','partial','missing_media'].includes(c.continuity_state))
      ||('gap_note' in c&&c.gap_note!=null&&(typeof c.gap_note!=='string'||c.gap_note.length>256))))return false;
   const ev=row.evidence;
   if(ev!=null&&(!ev||typeof ev!=='object'||Array.isArray(ev)||Object.keys(ev).some(k=>!['original_record_id','original_sha256','original_record_version','locator','source_quote'].includes(k))
      ||('original_record_id' in ev&&ev.original_record_id!=null&&(typeof ev.original_record_id!=='string'||ev.original_record_id.length>64))
      ||('original_sha256' in ev&&ev.original_sha256!=null&&(typeof ev.original_sha256!=='string'||!/^[0-9a-fA-F]{64}$/.test(ev.original_sha256)))
      ||('locator' in ev&&ev.locator!=null&&(typeof ev.locator!=='string'||ev.locator.length>160))
      ||('source_quote' in ev&&ev.source_quote!=null&&(typeof ev.source_quote!=='string'||ev.source_quote.length>1024))))return false;
   return true;
 }
 function asBase64(buffer){
   const bytes=new Uint8Array(buffer),parts=[];
   for(let offset=0;offset<bytes.length;offset+=32768)parts.push(String.fromCharCode(...bytes.subarray(offset,offset+32768)));
   return btoa(parts.join(''));
 }
 async function previewImport(){
   if(!verified||busy||!token)return;
   const file=$('importFile').files[0],mode=$('importMode').value;
   if(!file)return;
   if(file.size<1||file.size>8*1024*1024||file.name.length>160){showNotice('请选择非空且不超过 8 MiB 的文件（文件名最多 160 字符）。',true);return}
   const epoch=sessionEpoch;
   let bytes,description;
   setBusy(true);showNotice('');
   try{
     bytes=await file.arrayBuffer();
     if(epoch!==sessionEpoch||file!==$('importFile').files[0]||mode!==$('importMode').value)return;
     const heading='文件：'+neutralName(file.name)+'\n大小：'+file.size.toLocaleString('zh-CN')+' 字节\n方式：';
     if(mode==='original'){
       description=heading+'原件保存。\n只保留字节，不提取正文；新建 1 条本机档案。不发送给 Agent。';
     }else{
       let content;
       try{content=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}catch{throw Error('此文件不是有效 UTF-8；请选择原件保存，或先转换为 UTF-8。')}
       if(mode==='text'){
         if(!content.trim()||content.includes('\u0000')||[...content].length>1048576)throw Error('文字不能为空或含 NUL，且最多 1,048,576 字符。');
         description=heading+'读取 UTF-8 纯文本。\n正文 '+[...content].length.toLocaleString('zh-CN')+' 字符；新建 1 条本机档案并保留原件。文字按原样保存，不解析格式。';
       }else if(mode==='records'){
         let parsed;
         try{parsed=JSON.parse(content)}catch{throw Error('无法读取所选的标准 JSON。')}
         if(!parsed||typeof parsed!=='object'||Array.isArray(parsed)||Object.keys(parsed).sort().join(',')!=='records,schema_version'||parsed.schema_version!==1||!Array.isArray(parsed.records)
             ||parsed.records.length<1||parsed.records.length>100||!parsed.records.every(validImportRecord))throw Error('选择的 JSON 不符合版本 1 规范（1–100 条 title/body 记录）。');
         const listed=parsed.records.map((row,index)=>(index+1)+'. '+row.title+' · 正文 '+[...row.body].length+' 字符'+
                 (row.occurred_at?' · '+row.occurred_at:'')+
                 (row.tags?.length?' · '+row.tags.length+' 个标签':'')+
                 (row.provenance?' · 来源 '+neutralName(row.provenance.source_name):''));
         description=heading+'标准 JSON（版本 1）。\n将新建 '+parsed.records.length+' 条独立记录：\n'+listed.join('\n')+'\n不会自动授予任何助手访问。';
       }else throw Error('请明确选择导入方式。');
     }
   }catch(error){showNotice(error.message,true);return}
   finally{if(epoch===sessionEpoch)setBusy(false)}
   if(epoch!==sessionEpoch||!bytes||!description)return;
   const accepted=await confirmAction('确认本机导入',description,'确认导入');
   if(!accepted||epoch!==sessionEpoch||file!==$('importFile').files[0]||mode!==$('importMode').value)return;
   const payload={filename:file.name,data_b64:asBase64(bytes),mode};
   bytes=null;
   await mutate('/owner/import',payload,result=>'已导入 '+(Array.isArray(result?.records)?result.records.length:0)+' 条记录，默认保持私密。',()=>{
     $('importForm').reset();importInfo();
   });
 }
 async function exportArchive(){
   if(!verified||busy||!token)return;
   const epoch=sessionEpoch,owner=token;
   setBusy(true);showNotice('');
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
   try{
     const response=await fetch('/owner/export?download=1',{headers:{'X-Owner-Token':owner},cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:controller.signal});
     if(response.status===401||response.status===403){lock();return}
     if(!response.ok)throw Error('无法导出本机档案。');
     const raw=await response.arrayBuffer();
     if(epoch!==sessionEpoch||!token)return;
     const url=URL.createObjectURL(new Blob([raw],{type:'application/json; charset=utf-8'}));
     const link=element('a');link.download='recallleaf-export-v1.json';link.href=url;document.body.append(link);link.click();link.remove();
     setTimeout(()=>URL.revokeObjectURL(url),4000);
     showNotice('已导出标准版本 1 JSON（不含管理令牌、Agent 凭据或授权清单）。');
   }catch(error){if(epoch===sessionEpoch)showNotice(error.message,true)}
   finally{clearTimeout(timer);if(epoch===sessionEpoch)setBusy(false)}
 }
 async function downloadAttachment(id){
   if(!verified||busy||!token)return;
   const r=byId(state.records,id);
   if(!r?.attachment)return;
   const attachment=r.attachment,epoch=sessionEpoch,owner=token;
   setBusy(true);showNotice('');
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
   try{
     const response=await fetch('/owner/attachment/'+encodeURIComponent(id),{headers:{'X-Owner-Token':owner},cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:controller.signal});
     if(response.status===401||response.status===403){lock();return}
     if(!response.ok)throw Error('原件已不存在或不可用。');
     const raw=await response.arrayBuffer();
     if(epoch!==sessionEpoch||!token)return;
     if(raw.byteLength!==attachment.size||raw.byteLength>8*1024*1024)throw Error('原件长度核对失败。');
     const digest=[...new Uint8Array(await crypto.subtle.digest('SHA-256',raw))].map(x=>x.toString(16).padStart(2,'0')).join('');
     if(epoch!==sessionEpoch||!token)return;
     if(digest!==attachment.sha256)throw Error('原件完整性核对失败。');
     const url=URL.createObjectURL(new Blob([raw],{type:'application/octet-stream'}));
     const link=element('a');link.download=neutralName(attachment.filename);link.href=url;document.body.append(link);link.click();link.remove();
     setTimeout(()=>URL.revokeObjectURL(url),4000);
     showNotice('原件字节已核对，已交给浏览器下载。');
   }catch(error){if(epoch===sessionEpoch)showNotice(error.message,true)}
   finally{clearTimeout(timer);if(epoch===sessionEpoch)setBusy(false)}
 }
 function selectBridgeTab(tab){
   const valid=['agents','grants','notes'].includes(tab)?tab:'agents';
   bridgeTab=valid;
   if($('bridgeAgentsPane'))$('bridgeAgentsPane').hidden=valid!=='agents';
   if($('bridgeGrantsPane'))$('bridgeGrantsPane').hidden=valid!=='grants';
   if($('bridgeNotesPane'))$('bridgeNotesPane').hidden=valid!=='notes';
   document.querySelectorAll('[data-bridge-tab]').forEach(btn=>{
     btn.setAttribute('aria-selected',btn.dataset.bridgeTab===valid?'true':'false');
   });
 }
 function selectMemoriesTab(tab){
   const valid=['timeline','threads','bookmarks'].includes(tab)?tab:'timeline';
   memoriesTab=valid;
   if($('memoriesTimelinePanel'))$('memoriesTimelinePanel').hidden=valid!=='timeline';
   if($('memoriesThreadsPanel'))$('memoriesThreadsPanel').hidden=valid!=='threads';
   if($('memoriesBookmarksPanel'))$('memoriesBookmarksPanel').hidden=valid!=='bookmarks';
   document.querySelectorAll('[data-memories-tab]').forEach(btn=>{
     btn.setAttribute('aria-selected',btn.dataset.memoriesTab===valid?'true':'false');
   });
 }
 function selectSettingsTab(tab){
   const valid=['appearance','recording','handoff','privacy','device','storage','advanced'].includes(tab)?tab:'appearance';
   settingsTab=valid;
   document.querySelectorAll('[data-settings-panel]').forEach(panel=>{
     panel.hidden=panel.dataset.settingsPanel!==valid;
   });
   document.querySelectorAll('[data-settings-tab]').forEach(btn=>{
     btn.setAttribute('aria-selected',btn.dataset.settingsTab===valid?'true':'false');
   });
 }
 function setImportDrawerOpen(open){
   const drawer=$('importDrawer'),toggle=$('toggleImportDrawer');
   if(!drawer)return;
   drawer.hidden=!open;
   if(toggle){
     toggle.setAttribute('aria-expanded',open?'true':'false');
     toggle.textContent=open?'收起导入':'导入文件';
   }
 }
 function selectView(next,opts={}){
   if(!token)return;
   let target=next;
   if(target==='notes'){target='bridge';opts={...opts,bridgeTab:'notes'}}
   else if(target==='privacy'){target='settings';opts={...opts,settingsTab:'privacy'}}
   if(!['home','memories','archive','bridge','settings'].includes(target))return;
   if(busy&&target!==view){showNotice('本机操作正在进行，请完成后再切换。');return}
   if(view==='bridge'&&target!=='bridge')hideSecret();
   view=target;
   document.querySelectorAll('.view').forEach(node=>node.hidden=node.id!==view);
   document.querySelectorAll('.primary-nav button').forEach(node=>{
     if(node.dataset.view===view)node.setAttribute('aria-current','page');
     else node.removeAttribute('aria-current');
   });
   if(view==='bridge'&&opts.bridgeTab)selectBridgeTab(opts.bridgeTab);
   if(view==='memories'&&opts.memoriesTab)selectMemoriesTab(opts.memoriesTab);
   if(view==='settings'&&opts.settingsTab)selectSettingsTab(opts.settingsTab);
   if(view==='archive'&&opts.openImport)setImportDrawerOpen(true);
   window.scrollTo({top:0});
 }
 async function api(path,data){
   if(!token)throw Error('管理会话未开启。');
   const owner=token, epoch=sessionEpoch;
   const headers={'X-Owner-Token':owner};
   if(data!==undefined)headers['Content-Type']='application/json';
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
   try{
     const response=await fetch(path,{method:data===undefined?'GET':'POST',headers,
       body:data===undefined?undefined:JSON.stringify(data),cache:'no-store',credentials:'omit',
       redirect:'error',referrerPolicy:'no-referrer',signal:controller.signal});
     if(epoch!==sessionEpoch)throw Error('管理会话已关闭。');
     if(response.status===401||response.status===403){lock();throw Error('管理令牌已失效，请重新开启本机管理会话。')}
     let result;
     try{result=await response.json()}catch{throw Error('本机服务返回未知格式。')}
     if(epoch!==sessionEpoch)throw Error('管理会话已关闭。');
     if(!response.ok)throw Error(typeof result?.error==='string'?result.error:'请求未完成（'+response.status+'）。');
     return result;
   }finally{clearTimeout(timer)}
 }
 function setBusy(value){
   busy=value;
   const disabled=busy||!verified||!token;
   document.querySelectorAll('button[data-operation], form button[type=submit]').forEach(node=>node.disabled=disabled);
   $('grantSubmit').disabled=disabled||!chosen||!$('grantAgent').value;
   $('noteGrantSubmit').disabled=disabled||!chosenNote||!$('noteGrantReader').value;
   $('scopedTokenSubmit').disabled=disabled||!$('scopedAgent').value;
   $('importSubmit').disabled=disabled||!$('importFile').files.length;
   if($('importStagedBatch'))$('importStagedBatch').disabled=disabled||!stagedDropFiles.length;
   const canHandoff=!disabled&&!!$('handoffSourceAgent')?.value&&!!$('handoffTargetAgent')?.value&&$('handoffSourceAgent').value!==$('handoffTargetAgent').value;
   const wantNotes=!!$('handoffIncludeNotes')?.checked;
   if($('handoffPreviewBtn'))$('handoffPreviewBtn').disabled=!canHandoff;
   if($('handoffApplyBtn'))$('handoffApplyBtn').disabled=!canHandoff||!handoffPreview||!handoffPreview.preview_id||!handoffPreview.totalCount||handoffPreview.src!==$('handoffSourceAgent').value||handoffPreview.dst!==$('handoffTargetAgent').value||handoffPreview.includeNotes!==wantNotes;
   if($('openPrivacySightline'))$('openPrivacySightline').disabled=disabled||!$('privacySightlineAgent')?.value;
   $('batchUndoBtn').disabled=disabled||!(state.batch_privacy_ops||[]).some(op=>!(op.undone||op.undone_at));
   if($('runWebSyncBtn'))$('runWebSyncBtn').disabled=disabled||!state.web_sync?.enabled||!!state.kill_switch?.paused;
   $('refresh').disabled=busy||!token;
   $('lock').disabled=!token;
 }
 function applyReaderFontSize(size){
   const val=size==='large'?'large':'normal';
   readerFontSize=val;
   document.body.classList.toggle('reader-font-large',val==='large');
   if($('threadDialog'))$('threadDialog').classList.toggle('reader-large',val==='large');
   if($('threadFontToggle'))$('threadFontToggle').textContent=val==='large'?'标准字号':'大字号';
   if($('readerFontQuickBtn'))$('readerFontQuickBtn').textContent=val==='large'?'标准字号':'大字号阅读';
   if($('readerFontSelect'))$('readerFontSelect').value=val;
 }
 function renderDesktopControls(){
   const desk=state.desktop;
   const isDesktop=!!desk?.active;
   if($('desktopBadge')){
     $('desktopBadge').hidden=!isDesktop;
     if(isDesktop)$('desktopBadge').textContent=desk.tray_active?'桌面端 · 托盘在线':'桌面端';
   }
   if($('desktopOpenWeb'))$('desktopOpenWeb').hidden=!isDesktop;
   if($('desktopExitBtn'))$('desktopExitBtn').hidden=!isDesktop;
   if($('desktopSettingsActions'))$('desktopSettingsActions').hidden=!isDesktop;
   if($('lockedDesktopHint'))$('lockedDesktopHint').hidden=!(isDesktop||urlDesktopHint);
   const cb=state.ui_preferences?.close_behavior==='exit'?'exit':'tray';
   if($('closeBehaviorSelect'))$('closeBehaviorSelect').value=cb;
   applyReaderFontSize(state.ui_preferences?.reader_font_size||'normal');
   const rt=state.runtime||{};
   if($('desktopRuntimeInfo')){
     const parts=[
       isDesktop?'当前运行模式：桌面独立窗口（'+(desk.window_backend||'desktop')+(desk.tray_active?' · 系统托盘已开启':'')+'）':'当前运行模式：轻量网页模式（与桌面端共用同一本机档案库）',
       rt.data_dir?'数据目录：'+text(rt.data_dir):(rt.db_label?'数据文件：'+text(rt.db_label):'')
     ].filter(Boolean);
     $('desktopRuntimeInfo').textContent=parts.join(' · ');
   }
 }
 async function consumeOsDroppedFiles(checkFresh=false){
   if(!urlDesktopHint||!verified||!token||!state.desktop?.active||osDropCheckingEpoch===sessionEpoch)return;
   if(checkFresh&&(!urlDesktopHint||busy||document.hidden||document.querySelector('dialog[open]')))return;
   const epoch=sessionEpoch;osDropCheckingEpoch=epoch;
   try{
     const status=checkFresh?await api('/owner/desktop/info'):state.desktop;
     if(epoch!==sessionEpoch||!status?.active||!Number(status?.staged_imports||0))return;
     const res=await api('/owner/desktop/action',{action:'consume_staged_imports'});
     if(epoch!==sessionEpoch)return;
     const files=Array.isArray(res?.files)?res.files:[];
     if(files.length&&$('osDroppedBanner')&&$('osDroppedText')){
       osDropNames.push(...files.map(f=>neutralName(typeof f==='string'?f:(f?.filename||f?.path||''))).filter(Boolean));
       $('osDroppedText').textContent='已接收到拖放到启动图标的 '+osDropNames.length+' 份文件：'+osDropNames.join('、')+'。为防止未经预览自动读取本机磁盘，请直接将它们拖入下方虚线框或点选后预览导入。';
       $('osDroppedBanner').hidden=false;
       setImportDrawerOpen(true);
       // A newly arrived desktop file must not change views or overwrite an in-progress edit.
       if(view!=='archive'&&!document.querySelector('dialog[open]'))showNotice('有新拖放文件等待机主确认，请到「档案」查看。');
     }
   }catch{}
   finally{if(osDropCheckingEpoch===epoch)osDropCheckingEpoch=null}
 }
 async function runDesktopAction(action,extra={}){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/desktop/action',{action,...extra});
     if(action==='open_data_folder'){
       showNotice(res?.opened?'已打开本机档案文件夹：'+text(res.data_dir||''):'当前环境未能自动拉起文件管理器；本机档案路径：'+text(res?.data_dir||''));
     }else if(action==='open_web'){
       showNotice('已在默认浏览器中打开轻量网页版（与当前桌面窗口共享同一档案库）。');
     }else if(action==='quit'){
       lock();
       showNotice('已发出安全退出指令，本机服务正在停止，可以关闭当前窗口。');
     }else if(action==='launch_restore'){
       lock();
       showNotice('已安全停止本机服务并移交给独立离线恢复向导；恢复完成后请重新启动续页。');
     }
     return res;
   }catch(error){showNotice(friendlyError(error),true)}
   finally{if(token)setBusy(false)}
 }
 async function load(){
   const data=await api('/owner/state');
   if(!data||!['records','agents','grants','audit'].every(key=>Array.isArray(data[key])))throw Error('本机服务返回无效的状态结构。');
   state={...emptyState(),...data};verified=true;clearHandoffPreview();
   if(state.ui_preferences?.theme)applyTheme(state.ui_preferences.theme);
   if(typeof state.ui_preferences?.onboarding_dismissed==='boolean')onboardingDismissed=state.ui_preferences.onboarding_dismissed;
   applyHeroAppearance(state.ui_preferences?.hero_scene||'forest_desk',state.ui_preferences?.custom_backdrop||null);
   attachmentPreviewCache.clear();
   recordRevisionsCache.clear();
   if(!batchFilteredRecords.length&&state.records.length)batchFilteredRecords=state.records.slice();
   else{
     const validIds=new Set(state.records.map(r=>r.id));
     batchFilteredRecords=batchFilteredRecords.map(r=>byId(state.records,r.id)).filter(Boolean);
     for(const id of [...batchSelectedIds])if(!validIds.has(id))batchSelectedIds.delete(id);
   }
   $('sessionState').textContent='本地会话已连接';$('sessionState').classList.add('online');
   render();
   consumeOsDroppedFiles();
 }
 function unknown(){
   state=emptyState();verified=false;chosen=null;chosenNote=null;clearGrantRef();render();
   $('sessionState').classList.remove('online');
   if(token)$('sessionState').textContent='状态待核对';
 }
 async function reload(){
   if(busy||!token)return;
   setBusy(true);showNotice('');
   try{await load()}catch(error){
     if(token){unknown();showNotice('未能核对本机状态，你当前的输入已保留，刷新后再试：'+friendlyError(error),true)}
     else showNotice(friendlyError(error),true);
   }finally{setBusy(false)}
 }
 async function mutate(path,data,success,onSaved){
   if(busy||!token||!verified)return false;
   const epoch=sessionEpoch;
   setBusy(true);showNotice('');
   let saved=false;
   try{
     const result=await api(path,data);
     if(epoch!==sessionEpoch)return false;
     saved=true;onSaved?.(result);const finalMessage=typeof success==='function'?success(result):success;showNotice(finalMessage);
     try{await load()}catch(error){
       if(token){unknown();showNotice(finalMessage+' 状态刷新失败，请手动核对。',true)}
       else showNotice(friendlyError(error),true);
     }
     return true;
   }catch(error){
     if(epoch!==sessionEpoch&&!token)return false;
     showNotice(friendlyError(error),true);
     if(!saved&&token){
       try{await load()}catch{unknown()}
     }
     return saved;
   }finally{setBusy(false)}
 }
 function empty(node,title,message){node.append(append(element('div','','empty'),element('strong',title),element('span',message)))}
 function parseSearchTerms(q){
   return [...new Set(text(q).trim().toLocaleLowerCase().split(/\s+/).filter(Boolean))].slice(0,8);
 }
 function appendHighlightedText(parent,value,terms){
   const raw=text(value);
   if(!terms||!terms.length){parent.append(document.createTextNode(raw));return}
   const low=raw.toLocaleLowerCase();
   const sorted=terms.slice().sort((a,b)=>b.length-a.length);
   let pos=0;
   while(pos<raw.length){
     let bestIdx=-1,bestLen=0;
     for(const term of sorted){
       const idx=low.indexOf(term,pos);
       if(idx!==-1&&(bestIdx===-1||idx<bestIdx||(idx===bestIdx&&term.length>bestLen))){bestIdx=idx;bestLen=term.length}
     }
     if(bestIdx===-1){parent.append(document.createTextNode(raw.slice(pos)));break}
     if(bestIdx>pos)parent.append(document.createTextNode(raw.slice(pos,bestIdx)));
     const mark=document.createElement('mark');mark.className='hl';mark.textContent=raw.slice(bestIdx,bestIdx+bestLen);
     parent.append(mark);
     pos=bestIdx+bestLen;
   }
 }
 function itemNode(title,terms=null){
   const box=element('article','','item'),head=element('div','','section-title');
   const h3=document.createElement('h3');
   appendHighlightedText(h3,title,terms);
   append(head,h3);box.append(head);
   return {box,head};
 }
 function addBody(box,value,summary=false,terms=null){
   const body=text(value);
   const hasTerms=Array.isArray(terms)&&terms.length>0;
   if(summary&&body.length>220){
     const p=element('p','','body');appendHighlightedText(p,body.slice(0,220)+'…',terms);box.append(p);return;
   }
   if(body.length>900){
     if(hasTerms){
       const low=body.toLocaleLowerCase();
       let hit=-1;
       for(const t of terms){const idx=low.indexOf(t);if(idx!==-1&&(hit===-1||idx<hit))hit=idx}
       if(hit>=0){
         const start=Math.max(0,hit-70),end=Math.min(body.length,hit+180);
         const snippet=(start>0?'…':'')+body.slice(start,end)+(end<body.length?'…':'');
         const sp=element('p','','body');appendHighlightedText(sp,snippet,terms);box.append(sp);
       }
     }
     const details=element('details');
     const p=element('p','','body');appendHighlightedText(p,body,terms);
     append(details,element('summary','展开完整内容 · '+body.length+' 字符'),p);
     box.append(details);
   }else{
     const p=element('p','','body');appendHighlightedText(p,body,terms);box.append(p);
   }
 }
 function addTags(box,tags){
   if(!tags.length)return;
   const list=element('ul','','chips');
   for(const value of tags)list.append(element('li',value));
   box.append(list);
 }
 function recordOverridesMap(){
   const map=new Map();
   for(const ov of (state.privacy_overrides||[])){
     if(!map.has(ov.record_id))map.set(ov.record_id,[]);
     map.get(ov.record_id).push(ov);
   }
   return map;
 }
 function renderOnboarding(){
   const card=$('onboardingCard');
   const hasDemo=verified&&state.records.some(r=>tagsOf(r).includes('演示样本'));
   if($('archiveDemoBar'))$('archiveDemoBar').hidden=!hasDemo;
   const showBtn=$('homeShowOnboardingBtn');
   if(!verified){card.hidden=true;if(showBtn)showBtn.hidden=true;return}
   const hasRecord=state.records.length>0;
   const hasAgent=state.agents.some(a=>!a.revoked);
   const hasGrant=state.grants.some(g=>g.active!==false);
   if(onboardingDismissed||(hasRecord&&hasAgent&&hasGrant)){
     card.hidden=true;
     if(showBtn)showBtn.hidden=false;
     return;
   }
   if(showBtn)showBtn.hidden=true;
   card.hidden=false;
   $('stepRecord').classList.toggle('done',hasRecord);
   $('stepRecordBadge').textContent=hasRecord?'✓':'1';
   $('stepAgent').classList.toggle('done',hasAgent);
   $('stepAgentBadge').textContent=hasAgent?'✓':'2';
   $('stepGrant').classList.toggle('done',hasGrant);
   $('stepGrantBadge').textContent=hasGrant?'✓':'3';
   $('demoBanner').hidden=hasDemo;
   if($('demoLoadedBar'))$('demoLoadedBar').hidden=!hasDemo;
 }
 function renderFooter(){
   const rt=state.runtime;
   if(verified&&rt&&rt.version){
     const parts=['续页（RecallLeaf）v'+text(rt.version)];
     if(rt.port)parts.push('本机端口 '+text(rt.port));
     if(rt.db_label)parts.push('数据文件 '+text(rt.db_label));
     parts.push('仅本机保管 · Apache-2.0');
     $('footerMeta').textContent=parts.join(' · ');
   }else{
     $('footerMeta').textContent=DEFAULT_FOOTER;
   }
 }
 function startGrantForRecord(record){
   if(!verified||busy)return;
   selectView('bridge',{bridgeTab:'grants'});
   $('grantRecord').value=String(record.id);
   chosen={id:record.id,version:record.version};
   $('grantRecordInfo').textContent='已锁定记录的当前版本 '+text(chosen.version)+'，摘要不会自动包含原文。';
   updateGrantReference();
   setBusy(busy);
   $('grantCreateSection').scrollIntoView({behavior:'smooth',block:'start'});
   if(!$('grantAgent').value&&state.agents.some(a=>!a.revoked))$('grantAgent').focus();
   else $('excerpt').focus();
 }
 function copyNoteToRecordDraft(note){
   if(!verified||busy)return;
   selectView('home');
   $('newTitle').value=text(note.title).slice(0,512);
   $('newBody').value=text(note.body);
   $('newKind').value='agent_inferred';
   $('newTags').value=tagsOf(note).join('，');
   $('newTitle').focus();
   showNotice('已将 Agent 手记载入「随手记」草稿（性质标记为助手整理或推断），你可以删改后再点「记下来」保存。');
 }
 function recordNode(record,recent=false,ovMap=null,terms=null){
   const {box,head}=itemNode(label(record),terms);
   const badges=element('div','','tag-group');
   badges.append(element('span',record.attachment?('原件 · '+neutralName(record.attachment.filename)):'仅本机原文','tag'));
   if(record.record_kind&&record.record_kind!=='fact')badges.append(element('span',kindLabel(record.record_kind),'tag warn'));
   if(record.review_status==='pending_review')badges.append(element('span','待核对','tag bad'));
   if(record.needs_attribution_prompt||record.source_reliability==='unverified')badges.append(element('span','待确认归属','tag warn'));
   const ovs=ovMap?ovMap.get(record.id)||[]:[];
   const sensitiveOv=ovs.find(o=>o.override_mode==='sensitive_exclude'||o.override_mode==='explicit_deny');
   if(sensitiveOv)badges.append(element('span',overrideLabel(sensitiveOv.override_mode),'tag bad'));
   const cont=record.continuity;
   if(cont&&cont.thread_key){
     badges.append(element('span',cont.sequence_no!=null?'连续 #'+text(cont.sequence_no):'连续分组','tag'));
     if(cont.continuity_state&&cont.continuity_state!=='complete')badges.append(element('span',continuityStateLabel(cont.continuity_state),'tag warn'));
   }
   head.append(badges);
   const metaParts=[
     record.occurred_at?'发生于 '+text(record.occurred_at):'',
     stamp(record.updated_at),
     record.version!=null?'版本 '+text(record.version):'',
     record.source_folder?'文件夹 '+text(record.source_folder):'',
     Array.isArray(record.participants)&&record.participants.length?'参与人 '+record.participants.join('、'):'',
     record.source_reliability&&record.source_reliability!=='original'?'可信度 '+reliabilityLabel(record.source_reliability):''
   ].filter(Boolean);
   box.append(element('p',metaParts.join(' · '),'meta'));
   const prov=record.provenance;
   if(prov&&!recent){
     const name=neutralName(prov.source_name);
     const type=({md:'Markdown',txt:'纯文本',chat:'对话',export:'标准导出',other:'原件或其他'})[prov.source_type]||'其他';
     const id=text(prov.external_id);
     const shown=id&&id.length<=120&&!/[\\/:]/.test(id)?' · 来源编号 '+id:'';
     const extras=[];
     if(prov.source_channel)extras.push('渠道 '+text(prov.source_channel));
     if(prov.source_actor_alias)extras.push('角色 '+text(prov.source_actor_alias));
     if(prov.source_conversation_ref)extras.push('会话 '+text(prov.source_conversation_ref));
     const extraStr=extras.length?' · '+extras.join(' · '):'';
     box.append(element('p','来源：'+name+' · '+type+shown+extraStr,'source-label'));
   }
   if(cont&&cont.thread_key&&!recent){
     const cParts=['连续分组：'+text(cont.thread_key)];
     if(cont.sequence_no!=null)cParts.push('序号 #'+text(cont.sequence_no));
     if(cont.continuity_state&&cont.continuity_state!=='complete')cParts.push(continuityStateLabel(cont.continuity_state));
     if(cont.gap_note)cParts.push('说明：'+text(cont.gap_note));
     box.append(element('p',cParts.join(' · '),'source-label'));
   }
   if(record.evidence&&!recent){
     const ev=record.evidence;
     const eParts=['可核验出处'];
     if(ev.locator)eParts.push('定位 '+text(ev.locator));
     if(ev.original_sha256)eParts.push('原件哈希 '+text(ev.original_sha256).slice(0,12)+'…');
     else if(ev.original_record_id)eParts.push('绑定原件记录');
     if(ev.original_record_version)eParts.push('锚定版本 v'+text(ev.original_record_version));
     if(ev.source_quote)eParts.push('含原文引句');
     box.append(element('p',eParts.join(' · '),'source-label'));
   }
   if(record.imported_by_agent_id&&!recent){
     box.append(element('p','导入助手：'+agentName(record.imported_by_agent_id)+' · ID '+text(record.imported_by_agent_id),'source-label'));
   }
   addBody(box,record.body,recent,terms);addTags(box,tagsOf(record));
   if(record.attachment&&!recent){
     const attachment=record.attachment,card=element('section','','attachment');
     const attBtns=element('div','','inline-actions');
     append(attBtns,button('核验原件',()=>openEvidenceVerify(record)),button('下载原件',()=>downloadAttachment(record.id)));
     append(card,append(element('div','','section-title'),element('strong','本机原件 · '+neutralName(attachment.filename)),attBtns));
     append(card,element('p',text(attachment.size)+' 字节 · '+text(attachment.media_type)+' · 仅下载，不内联预览执行','meta'),
          element('p','SHA-256 '+text(attachment.sha256),'meta'));
     box.append(card);
   }else if(record.attachment)box.append(element('p','已保存本机原件，详情可下载。','meta'));
   if(!recent){
     const controls=element('div','','actions');
     if(record.review_status==='pending_review')controls.append(button('确认采纳',()=>confirmRecordReview(record.id)));
     if(record.needs_attribution_prompt||record.source_reliability==='unverified')controls.append(button('确认归属',()=>openAttributionDialog(record)));
     if(cont&&cont.thread_key)controls.append(button('连读本组',()=>openThreadDialog(cont.thread_key,record.provenance||null,0)));
     if(record.evidence&&!record.attachment)controls.append(button('核验原件',()=>openEvidenceVerify(record)));
     if(Number(record.version)>1)controls.append(button('修订历史',()=>openRecordRevisions(record)));
     if(sensitiveOv){
       controls.append(button('解除敏感保护',()=>clearOverride(sensitiveOv.id)));
     }else{
       controls.append(button('设为敏感保护',()=>markRecordSensitive(record)));
     }
     if(record.imported_by_agent_id&&record.import_batch_id)controls.append(button('撤销整批导入',()=>removeImportBatch(record.import_batch_id),'danger'));
     append(controls,button('去授权摘要',()=>startGrantForRecord(record)),button('编辑',()=>openEdit(record)),button('删除',()=>removeRecord(record.id),'danger'));
     box.append(controls);
   }
   return box;
 }
 function renderPendingQueue(){
   const card=$('pendingQueueCard'),list=$('pendingBatchList');
   clearNode(list);
   const pendingRows=verified?state.records.filter(r=>r.review_status==='pending_review'):[];
   if(!pendingRows.length){activeBatchFilter=null;card.hidden=true;return}
   card.hidden=false;
   const groups=new Map();
   for(const r of pendingRows){
     const key=r.import_batch_id||'__unbatched__';
     if(!groups.has(key))groups.set(key,{batchId:r.import_batch_id||null,rows:[],agentId:r.imported_by_agent_id||null,sourceName:r.provenance?.source_name||''});
     groups.get(key).rows.push(r);
   }
   if(activeBatchFilter&&!groups.has(activeBatchFilter))activeBatchFilter=null;
   $('pendingQueueHeading').textContent='待核对导入队列（'+pendingRows.length+' 条）';
   $('pendingQueueMeta').textContent=activeBatchFilter
     ?'当前仅显示所选待核对批次。点击「显示全部批次」恢复完整视图。'
     :'助手导入的记录默认处于待核对状态且不对任何 Agent 开放；你可以按批一键采纳、筛选复核或整批撤销。';
   $('clearBatchFilter').hidden=!activeBatchFilter;
   const conflictsByRec=new Map();
   for(const c of (state.source_conflicts||[])){
     const ids=Array.isArray(c.pending_record_ids)&&c.pending_record_ids.length?c.pending_record_ids:(Array.isArray(c.record_ids)?c.record_ids:[]);
     for(const rid of ids)conflictsByRec.set(rid,(conflictsByRec.get(rid)||0)+1);
   }
   for(const g of groups.values()){
     const row=element('div','','pending-batch-row');
     const info=element('div');
     const title=(g.agentId?'助手 '+agentName(g.agentId):'本机/待核对批次')+(g.sourceName?' · '+neutralName(g.sourceName):'');
     info.append(element('strong',title+'（'+g.rows.length+' 条）'));
     const conflictHits=g.rows.reduce((acc,r)=>acc+(conflictsByRec.get(r.id)||0),0);
     const metaText=(g.batchId?'批次 ID：'+text(g.batchId).slice(0,16):'非批次记录')+(conflictHits?' · ⚠ 含 '+conflictHits+' 处与既有档案同源重复/冲突（仅机主可见，请复核后再采纳）':'');
     info.append(element('p',metaText,'meta'));
     const btns=element('div','','inline-actions');
     if(g.batchId){
       btns.append(button(activeBatchFilter===g.batchId?'取消仅看本批':'只看本批',()=>{
         activeBatchFilter=activeBatchFilter===g.batchId?null:g.batchId;
         if(activeBatchFilter)$('archiveFilter').value='pending_review';
         renderRecords();setBusy(busy);
       }));
       btns.append(button('一键确认本批',()=>confirmBatchReview(g.batchId,g.rows)));
       btns.append(button('撤销整批',()=>removeImportBatch(g.batchId),'danger'));
     }else{
       btns.append(button('确认这批记录',()=>confirmRecordIdsReview(g.rows)));
     }
     append(row,info,btns);
     list.append(row);
   }
 }
 async function savePinnedBookmarks(nextList,msg){
   if(!verified||busy||!token)return;
   await mutate('/owner/ui/preferences',{reading_bookmarks:nextList.slice(0,12)},msg);
 }
 function renderBookmarksBar(){
   const bar=$('bookmarksBar'),list=$('bookmarksList');
   if(!bar||!list)return;
   clearNode(list);
   const raw=verified&&Array.isArray(state.ui_preferences?.reading_bookmarks)?state.ui_preferences.reading_bookmarks:[];
   if(!raw.length){bar.hidden=true;return}
   bar.hidden=false;
   for(const bm of raw){
     const wrap=element('span','','preset-chip bookmark-chip');
     const openBtn=element('button',text(bm.label||bm.thread_key),'bm-open');
     openBtn.type='button';
     openBtn.addEventListener('click',()=>openThreadDialog(bm.thread_key,bm.source_filter||null,0,'',true));
     const rm=element('button','×','bm-remove');rm.type='button';rm.title='移出书签栏';
     rm.addEventListener('click',()=>{
       const next=raw.filter(x=>x.thread_key!==bm.thread_key);
       savePinnedBookmarks(next,'已从长档案书签栏移除。');
     });
     wrap.append(openBtn,rm);
     list.append(wrap);
   }
 }
 function renderContinueReading(){
   const strip=$('continueReadingStrip');
   if(!strip)return;
   const threads=verified&&Array.isArray(state.threads)?state.threads:[];
   if(!threads.length){continueReadingTarget=null;strip.hidden=true;return}
   const bookmarked=threads.filter(t=>t.bookmark?.last_record_id).sort((a,b)=>text(b.bookmark?.updated_at).localeCompare(text(a.bookmark?.updated_at)));
   const picked=bookmarked[0]||threads[0];
   continueReadingTarget={
     threadKey:picked.thread_key,
     hasBookmark:!!picked.bookmark?.last_record_id,
     sourceFilter:{source_name:picked.source_name||'',source_type:picked.source_type||'',source_channel:picked.source_channel||'',source_conversation_ref:picked.source_conversation_ref||''}
   };
   const displayTitle=text(picked.first_title||picked.thread_key);
   if(picked.bookmark?.last_record_id){
     const bmRec=byId(state.records,picked.bookmark.last_record_id);
     $('continueReadingTitle').textContent='继续上次阅读 · '+displayTitle;
     $('continueReadingText').textContent='上次读到：'+(bmRec?label(bmRec):'书签记录')+'（共 '+text(picked.record_count)+' 段 · 书签存于 '+stamp(picked.bookmark.updated_at)+'）';
   }else{
     $('continueReadingTitle').textContent='按顺序连读长对话 · '+displayTitle;
     $('continueReadingText').textContent='共 '+text(picked.record_count)+' 段记录'+(picked.source_name?' · 来自 '+neutralName(picked.source_name):'')+(picked.gap_count?' · 含 '+text(picked.gap_count)+' 处缺口提示':'')+'，阅读时可随时点「书签标记到此处」。';
   }
   strip.hidden=false;
 }
 function renderThreadsDirectory(){
   const box=$('threadList');clearNode(box);
   if(!threadsViewMode){box.hidden=true;return}
   box.hidden=false;
   const threads=Array.isArray(state.threads)?state.threads:[];
   if(!threads.length){
     empty(box,'暂无连续会话分组','导入或记录带连续分组标记的长对话后，这里会自动按会话归档并记住你的阅读书签。');
     return;
   }
   for(const t of threads){
     const heading=text(t.first_title||t.thread_key);
     const {box:card,head}=itemNode(heading);
     card.classList.add('thread-card');
     const badges=element('div','','tag-group');
     badges.append(element('span','共 '+text(t.record_count)+' 段','tag'));
     if(t.bookmark?.last_record_id)badges.append(element('span','已存书签','tag ok'));
     if(Number(t.gap_count)>0)badges.append(element('span','缺口 '+text(t.gap_count)+' 处','tag warn'));
     if(t.has_attachments)badges.append(element('span','含原件','tag inactive'));
     head.append(badges);
     const firstDate=text(t.first_at||t.first_occurred_at).slice(0,10);
     const lastDate=text(t.last_at||t.last_occurred_at).slice(0,10);
     const meta=[
       t.source_name?'来源 '+neutralName(t.source_name):'',
       t.source_type?t.source_type:'',
       firstDate&&lastDate&&firstDate!==lastDate?(firstDate+' ~ '+lastDate):(lastDate||firstDate),
       Array.isArray(t.participants)&&t.participants.length?'参与人 '+t.participants.join('、'):''
     ].filter(Boolean);
     card.append(element('p',meta.join(' · '),'meta'));
     const subParts=['分组键：'+text(t.thread_key)];
     if(t.bookmark?.last_record_id){
       const bmRec=byId(state.records,t.bookmark.last_record_id);
       subParts.push('上次书签：'+(bmRec?label(bmRec):t.bookmark.last_record_id));
     }
     card.append(element('p',subParts.join(' · '),'source-label'));
     const srcFilter={source_name:t.source_name||'',source_type:t.source_type||'',source_channel:t.source_channel||'',source_conversation_ref:t.source_conversation_ref||''};
     const hasBm=!!t.bookmark?.last_record_id;
     card.append(append(element('div','','actions'),button(hasBm?'从书签继续连读':'继续连读',()=>openThreadDialog(t.thread_key,srcFilter,0,'',hasBm),'primary')));
     box.append(card);
   }
 }
 function openRecordInReader(recordId,layer='original',enterMobile=true){
   selectedRecordId=recordId;
   readerLayer=layer||'original';
   if(view!=='archive')selectView('archive');
   threadsViewMode=false;
   if($('toggleThreadsView'))$('toggleThreadsView').textContent='连续会话';
   if($('librarySplit')){
     $('librarySplit').hidden=false;
     if(enterMobile&&window.innerWidth<=960)$('librarySplit').classList.add('mobile-reading');
   }
   renderRecords();
   setBusy(busy);
 }
 function setReaderLayer(nextLayer){
   const valid=['original','derived','history','privacy'].includes(nextLayer)?nextLayer:'original';
   readerLayer=valid;
   document.querySelectorAll('[data-reader-layer]').forEach(btn=>{
     btn.setAttribute('aria-selected',btn.dataset.readerLayer===valid?'true':'false');
   });
   if($('readerLayerOriginal'))$('readerLayerOriginal').hidden=valid!=='original';
   if($('readerLayerDerived'))$('readerLayerDerived').hidden=valid!=='derived';
   if($('readerLayerHistory'))$('readerLayerHistory').hidden=valid!=='history';
   if($('readerLayerPrivacy'))$('readerLayerPrivacy').hidden=valid!=='privacy';
   const rec=selectedRecordId?byId(state.records,selectedRecordId):null;
   if(rec&&valid==='history')loadReaderHistory(rec);
 }
 async function loadReaderAttachmentPreview(record){
   const box=$('readerAttachmentBox'),pre=$('readerAttachmentPre'),metaEl=$('readerAttachmentMeta'),titleEl=$('readerAttachmentTitle');
   if(!box||!record?.attachment){if(box)box.hidden=true;return}
   const att=record.attachment;
   box.hidden=false;
   if(titleEl)titleEl.textContent='本机原件 · '+neutralName(att.filename);
   if($('readerAttachmentDownloadBtn'))$('readerAttachmentDownloadBtn').onclick=()=>downloadAttachment(record.id);
   if($('readerAttachmentVerifyBtn'))$('readerAttachmentVerifyBtn').onclick=()=>openEvidenceVerify(record);
   const cacheKey=record.id+':'+text(att.sha256);
   const renderPreviewData=data=>{
     const baseMeta=text(att.size)+' 字节 · '+text(att.media_type)+' · SHA-256 '+text(att.sha256).slice(0,12)+'…';
     if(data&&data.inline_readable){
       if(metaEl)metaEl.textContent=baseMeta+' · 本机安全纯文本预览（'+(data.encoding||'utf-8')+(data.truncated?'，已截断前 128 KiB':'，完整显示')+'）';
       if(pre){pre.textContent=text(data.text);pre.hidden=false}
     }else{
       const why=data?.reason==='too_large'?'文件超过 128 KiB 内联预览上限，请点击「下载原件」在本机查看。':'二进制原件仅保留字节存证，支持安全下载，不自动解析执行。';
       if(metaEl)metaEl.textContent=baseMeta+' · '+why;
       if(pre){pre.textContent='';pre.hidden=true}
     }
   };
   if(attachmentPreviewCache.has(cacheKey)){renderPreviewData(attachmentPreviewCache.get(cacheKey));return}
   if(metaEl)metaEl.textContent=text(att.size)+' 字节 · 正在读取本机安全预览……';
   if(pre){pre.textContent='';pre.hidden=true}
   const epoch=sessionEpoch, targetId=record.id;
   try{
     const data=await api('/owner/attachment/'+encodeURIComponent(record.id)+'/preview');
     if(epoch!==sessionEpoch)return;
     attachmentPreviewCache.set(cacheKey,data);
     if(selectedRecordId===targetId)renderPreviewData(data);
   }catch{
     if(epoch===sessionEpoch&&selectedRecordId===targetId)renderPreviewData({inline_readable:false,reason:'binary_download_only'});
   }
 }
 async function loadReaderHistory(record){
   const host=$('readerHistoryContent');
   if(!host||!record)return;
   clearNode(host);
   const cacheKey=record.id+':v'+text(record.version);
   const draw=revs=>{
     clearNode(host);
     if(!revs.length){
       empty(host,'当前为第 1 版','编辑记录时，续页会自动将旧版本完整留存在修订历史中（非破坏性更新）。');
       return;
     }
     for(let i=0;i<revs.length;i++){
       const rev=revs[i], prev=revs[i+1]||null;
       const card=element('article','','item');
       const head=element('div','','section-title');
       head.append(element('strong','版本 v'+text(rev.version)+' · '+text(rev.title||'无标题')),element('span',stamp(rev.created_at),'meta'));
       card.append(head);
       if(rev.change_summary)card.append(element('p','修订说明：'+text(rev.change_summary),'meta'));
       card.append(element('p',text(rev.body).slice(0,260)+(text(rev.body).length>260?'…':''),'body'));
       if(prev){
         const diff=buildLineDiff(text(prev.body),text(rev.body));
         if(diff.length){
           const box=element('div','','diff-box');
           for(const d of diff.slice(0,24)){
             box.append(element('div',(d.type==='add'?'+ ':'- ')+d.text,'diff-line '+(d.type==='add'?'diff-add':'diff-del')));
           }
           card.append(box);
         }
       }
       host.append(card);
     }
   };
   if(recordRevisionsCache.has(cacheKey)){draw(recordRevisionsCache.get(cacheKey));return}
   host.append(element('p','正在读取本机修订历史……','fine'));
   const epoch=sessionEpoch, targetId=record.id;
   try{
     const res=await api('/owner/records/revisions?record_id='+encodeURIComponent(record.id));
     if(epoch!==sessionEpoch)return;
     const revs=Array.isArray(res?.revisions)?res.revisions:[];
     recordRevisionsCache.set(cacheKey,revs);
     if(selectedRecordId===targetId&&readerLayer==='history')draw(revs);
   }catch(e){
     if(epoch===sessionEpoch&&selectedRecordId===targetId){clearNode(host);host.append(element('p',friendlyError(e),'fine'))}
   }
 }
 function renderLibraryReader(record,ovMap,searchTerms){
   const emptyEl=$('readerEmpty'),contentEl=$('readerContent');
   if(!emptyEl||!contentEl)return;
   if(!record){emptyEl.hidden=false;contentEl.hidden=true;return}
   emptyEl.hidden=true;contentEl.hidden=false;
   $('readerTitle').textContent=label(record);
   const subParts=[
     record.occurred_at?'发生于 '+text(record.occurred_at):'',
     '更新于 '+stamp(record.updated_at),
     '版本 v'+text(record.version??1),
     record.source_folder?'文件夹 '+text(record.source_folder):'',
     Array.isArray(record.participants)&&record.participants.length?'参与人 '+record.participants.join('、'):''
   ].filter(Boolean);
   $('readerSubtitle').textContent=subParts.join(' · ');

   const tagsRow=$('readerTagsRow');clearNode(tagsRow);
   tagsRow.append(element('span','仅本机原文','tag'));
   tagsRow.append(element('span',kindLabel(record.record_kind),'tag'+(record.record_kind&&record.record_kind!=='fact'?' warn':'')));
   if(record.source_reliability)tagsRow.append(element('span',reliabilityLabel(record.source_reliability),'tag inactive'));
   if(record.review_status==='pending_review')tagsRow.append(element('span','待核对','tag bad'));
   if(record.needs_attribution_prompt||record.source_reliability==='unverified')tagsRow.append(element('span','待确认归属','tag warn'));
   const ovs=ovMap?ovMap.get(record.id)||[]:[];
   const sensitiveOv=ovs.find(o=>o.override_mode==='sensitive_exclude'||o.override_mode==='explicit_deny');
   if(sensitiveOv)tagsRow.append(element('span',overrideLabel(sensitiveOv.override_mode),'tag bad'));
   for(const tg of tagsOf(record))tagsRow.append(element('span','#'+tg,'tag inactive'));

   const acts=$('readerActionsRow');clearNode(acts);
   if(record.continuity?.thread_key)acts.append(button('连读本组',()=>openThreadDialog(record.continuity.thread_key,record.provenance||null,0),'quiet mini-btn'));
   acts.append(button('去授权摘要',()=>startGrantForRecord(record),'quiet mini-btn'));
   acts.append(button('编辑',()=>openEdit(record),'quiet mini-btn'));
   acts.append(button('删除',()=>removeRecord(record.id),'danger mini-btn'));

   // Layer 1: Original & Body
   const bodyEl=$('readerBodyText');clearNode(bodyEl);
   if(text(record.body).trim())appendHighlightedText(bodyEl,text(record.body),searchTerms||[]);
   else bodyEl.append(element('span','（此条目为纯原件存证，无额外正文文字。）','fine'));
   loadReaderAttachmentPreview(record);

   // Layer 2: AI Derived & Grants
   const derivedEl=$('readerDerivedContent');clearNode(derivedEl);
   const provCard=element('section','','item');
   provCard.append(element('strong','记录来源与分层标注'));
   const provLines=[
     '记录性质：'+kindLabel(record.record_kind)+'（与本人事实、原件存证清晰区分）',
     '来源可信度：'+reliabilityLabel(record.source_reliability||'original')
   ];
   if(record.provenance){
     const p=record.provenance;
     const name=neutralName(p.source_name);
     const type=({md:'Markdown',txt:'纯文本',chat:'对话',export:'标准导出',other:'原件或其他'})[p.source_type]||'其他';
     const id=text(p.external_id);
     const shown=id&&id.length<=120&&!/[\/:]/.test(id)?' · 来源编号 '+id:'';
     const extras=[];
     if(p.source_channel)extras.push('渠道 '+text(p.source_channel));
     if(p.source_actor_alias)extras.push('角色 '+text(p.source_actor_alias));
     if(p.source_conversation_ref)extras.push('会话 '+text(p.source_conversation_ref));
     provLines.push('来源：'+name+' · '+type+shown+(extras.length?' · '+extras.join(' · '):''));
   }
   if(record.imported_by_agent_id)provLines.push('导入助手：'+agentName(record.imported_by_agent_id)+' · ID '+text(record.imported_by_agent_id));
   if(record.continuity?.thread_key)provLines.push('连续会话：'+text(record.continuity.thread_key)+(record.continuity.sequence_no!=null?' #'+text(record.continuity.sequence_no):'')+' · '+continuityStateLabel(record.continuity.continuity_state||'complete'));
   if(record.evidence?.source_quote)provLines.push('绑定引句：'+text(record.evidence.source_quote));
   for(const ln of provLines)provCard.append(element('p',ln,'meta'));
   derivedEl.append(provCard);

   const recGrants=state.grants.filter(g=>String(g.record_id)===String(record.id));
   const gCard=element('section','','item');
   gCard.append(element('strong','已为该记录签发的 AI 摘要（'+recGrants.filter(g=>g.active!==false).length+' 条生效）'));
   if(!recGrants.length){
     gCard.append(element('p','目前没有任何 AI 助手能读到此记录。需要分享摘要时可点击右上角「去授权摘要」。','fine'));
   }else{
     for(const g of recGrants){
       const row=element('div','','permission-note');
       const info=element('div');
       info.append(element('strong',agentName(g.agent_id)+' · '+(g.active===false?'已失效/撤回':slotLabel(g.brief_slot))));
       info.append(element('p',text(g.excerpt),'meta'));
       row.append(info);
       if(g.active!==false)row.append(button('撤回摘要',()=>revokeGrant(g.id),'danger mini-btn'));
       gCard.append(row);
     }
   }
   derivedEl.append(gCard);

   // Layer 4: Review & Privacy Controls
   const privEl=$('readerPrivacyContent');clearNode(privEl);
   const pCard=element('section','','item');
   pCard.append(element('strong','核对状态与隐私边界控制'));
   const pBtns=element('div','','actions actions-start');
   if(record.review_status==='pending_review')pBtns.append(button('确认采纳',()=>confirmRecordReview(record.id),'primary'));
   if(record.needs_attribution_prompt||record.source_reliability==='unverified')pBtns.append(button('确认归属',()=>openAttributionDialog(record),'quiet'));
   if(record.evidence||record.attachment)pBtns.append(button('核验原件',()=>openEvidenceVerify(record),'quiet'));
   if(sensitiveOv)pBtns.append(button('解除敏感保护',()=>clearOverride(sensitiveOv.id),'quiet'));
   else pBtns.append(button('设为敏感保护',()=>markRecordSensitive(record),'quiet'));
   if(record.imported_by_agent_id&&record.import_batch_id)pBtns.append(button('撤销整批导入',()=>removeImportBatch(record.import_batch_id),'danger'));
   pBtns.append(button('修订历史弹窗',()=>openRecordRevisions(record),'quiet'));
   pCard.append(element('p',sensitiveOv?'当前受「'+overrideLabel(sensitiveOv.override_mode)+'」保护：所有批量授权与长期规则均自动跳过。':'当前遵循默认规则（仅本机私密，未授权不外发）。','fine'));
   pCard.append(pBtns);
   privEl.append(pCard);

   // Collapsible technical metadata drawer
   const techGrid=$('readerTechMetaGrid');
   if(techGrid){
     clearNode(techGrid);
     const pairs=[
       ['记录 ID',text(record.id)],
       ['当前版本','v'+text(record.version??1)],
       ['核对状态',record.review_status==='pending_review'?'待核对':'已确认'],
       ['来源渠道',text(record.provenance?.source_channel||'本机手写')],
       ['来源编号',text(record.provenance?.external_id||'无')],
       ['连续分组',text(record.continuity?.thread_key||'无')],
       ['原件 SHA-256',text(record.attachment?.sha256||record.evidence?.original_sha256||'无')]
     ];
     for(const [k,v] of pairs){
       const cell=element('div');
       cell.append(element('div',k,'hint'),element('code',v));
       techGrid.append(cell);
     }
   }
   setReaderLayer(readerLayer);
 }
 function renderLibrarySummary(){
   const bar=$('librarySummaryBar'),srcDrawer=$('sourceBreakdownDrawer'),srcGrid=$('sourceBreakdownGrid');
   if(!bar)return;
   clearNode(bar);
   if(!verified){if(srcDrawer)srcDrawer.hidden=true;return}
   const summary=state.library_summary;
   const cats=Array.isArray(summary?.categories)&&summary.categories.length?summary.categories:[
     {key:'handwritten',label:'本机手写与随想',count:state.records.filter(r=>!r.attachment&&!r.imported_by_agent_id).length,unit:'条'},
     {key:'attachments',label:'原件与附件档案',count:state.records.filter(r=>!!r.attachment).length,unit:'份文件'},
     {key:'threads',label:'连续长会话',count:(state.threads||[]).length,unit:'段会话'},
     {key:'agent_imports',label:'助手导入与整理',count:state.records.filter(r=>!!r.imported_by_agent_id).length,unit:'条',pending:state.records.filter(r=>r.review_status==='pending_review').length},
     {key:'notes',label:'跨助手手记',count:(state.notes||[]).filter(n=>n.status==='active').length,unit:'篇'}
   ];
   for(const cat of cats){
     const card=element('button','','lib-cat-card'+(libraryCategoryFilter===cat.key?' active':''));
     card.type='button';
     const num=element('div','','lib-cat-num');
     num.append(document.createTextNode(String(cat.count??0)),element('small',text(cat.unit||'条')));
     const meta=element('div','','lib-cat-meta');
     if(cat.key==='attachments'&&(cat.readable!=null||cat.download_only!=null)){
       meta.append(element('span','可直读 '+text(cat.readable||0)+' · 仅下载 '+text(cat.download_only||0)));
     }else if(cat.key==='threads'&&Number(cat.gaps||0)>0){
       meta.append(element('span','含缺口 '+text(cat.gaps)+' 处','warn-txt'));
     }else if(cat.key==='agent_imports'&&Number(cat.pending||0)>0){
       meta.append(element('span','待核对 '+text(cat.pending)+' 条','warn-txt'));
     }else if(cat.key==='handwritten'&&Number(cat.unknown_author||0)>0){
       meta.append(element('span','待确认归属 '+text(cat.unknown_author)+' 条','warn-txt'));
     }else if(cat.key==='notes'){
       meta.append(element('span','已交接 '+text(cat.handed_off||0)+' 条'));
     }else{
       meta.append(element('span','独立口径计数'));
     }
     card.append(element('span',text(cat.label),'lib-cat-label'),num,meta);
     card.addEventListener('click',()=>{
       if(cat.key==='notes'){selectView('bridge',{bridgeTab:'notes'});return}
       if(cat.key==='threads'){
         libraryCategoryFilter=null;threadsViewMode=true;
         if($('toggleThreadsView'))$('toggleThreadsView').textContent='返回记录列表';
         renderRecords();setBusy(busy);return;
       }
       threadsViewMode=false;
       if($('toggleThreadsView'))$('toggleThreadsView').textContent='连续会话';
       libraryCategoryFilter=libraryCategoryFilter===cat.key?null:cat.key;
       recordPageLimit=40;
       renderRecords();setBusy(busy);
     });
     bar.append(card);
   }
   const sources=Array.isArray(summary?.by_source)?summary.by_source:[];
   if(srcDrawer&&srcGrid){
     clearNode(srcGrid);
     srcDrawer.hidden=!sources.length;
     if($('sourceBreakdownSummary'))$('sourceBreakdownSummary').textContent='按来源渠道查看分布（共 '+sources.length+' 个来源，仅展示同口径记录数）';
     for(const s of sources){
       const parts=[text(s.source_name),'·',text(s.record_count)+' 条'];
       if(Number(s.attachment_count)>0)parts.push('('+text(s.attachment_count)+' 份原件)');
       if(Number(s.pending_count)>0)parts.push('待核对 '+text(s.pending_count));
       srcGrid.append(element('span',parts.join(' '),'source-pill-stat'));
     }
   }
 }
 async function runHomeQuickSnapshot(){
   if(!verified||busy||!token)return;
   homeActionState.snapshot='running';renderHomeActions();
   const ok=await mutate('/owner/snapshots/create',{note:'首页一键保护快照'},res=>'已创建本机保护快照 '+text(res?.id||'')+'。');
   homeActionState.snapshot=ok?'done':'failed';
   renderHomeActions();
 }
 async function runHomeQuickWebSync(){
   if(!verified||busy||!token)return;
   homeActionState.webSync='running';renderHomeActions();
   const ok=await mutate('/owner/web-sync/export',{},res=>'已导出 '+text(res?.exported_count||0)+' 条允许通道记录到本机目录。');
   homeActionState.webSync=ok?'done':'failed';
   renderHomeActions();
 }
 async function refreshSystemHealth(announce=false){
   if(!verified||!token)return;
   homeActionState.health='running';renderHomeActions();
   try{
     const h=await api('/owner/system/health');
     state.system_health=h;
     homeActionState.health=h?.ok?'done':'failed';
     renderHomeActions();renderSettingsHealth();
     if(announce)showNotice(h?.ok?'本机数据库与服务健康体检通过（SQLite quick_check: ok）。':'本机健康检测发现异常，请前往「设置 → 设备与本地运行」查看。',!h?.ok);
   }catch(e){
     homeActionState.health='failed';homeActionState.lastError=friendlyError(e);
     renderHomeActions();renderSettingsHealth();
     if(announce)showNotice(friendlyError(e),true);
   }
 }
 function buildActionStatusRow(title,pillText,pillCls,detail,buttons){
   const row=element('div','','action-status-row');
   const info=element('div','','action-status-info');
   const head=element('div','','action-status-head');
   head.append(element('strong',title),element('span',pillText,'status-pill '+pillCls));
   info.append(head,element('p',detail,'meta'));
   const btns=element('div','','action-status-btns');
   for(const b of buttons)btns.append(b);
   row.append(info,btns);
   return row;
 }
 function renderHomeActions(){
   const box=$('homeActionBar');
   if(!box)return;
   clearNode(box);
   if(!verified){box.append(element('p','连接本机服务后将显示实时状态与可执行动作。','fine'));return}
   const activeAgents=state.agents.filter(a=>!a.revoked);
   const activeGrants=state.grants.filter(g=>g.active!==false);
   const pending=state.records.filter(r=>r.review_status==='pending_review').length;
   const unknownAuth=state.records.filter(r=>r.needs_attribution_prompt||r.source_reliability==='unverified').length;
   const paused=!!state.kill_switch?.paused;
   const snaps=Array.isArray(state.snapshots)?state.snapshots:[];
   const ws=state.web_sync||{};

   // 1. AI Memory Bridge
   const bridgePill=paused?['已熔断暂停','failed']:activeAgents.length?['已连接 · '+activeAgents.length+' 位助手','done']:['未连接','unconnected'];
   const bridgeDetail=paused?'全部外部 AI 读取与导入已暂停；可在隐私设置恢复。':activeAgents.length?('当前已开放 '+activeGrants.length+' 条摘要授权，可随时检查助手视角。'):'尚未创建 AI 助手；创建后按向导粘贴配置即可连接。';
   box.append(buildActionStatusRow('AI 记忆桥接入',bridgePill[0],bridgePill[1],bridgeDetail,[
     button(paused?'去解除熔断':activeAgents.length?'管理助手':'连接助手',()=>paused?selectView('settings',{settingsTab:'privacy'}):selectView('bridge',{bridgeTab:'agents'}),'quiet mini-btn')
   ]));

   // 2. Pending review & attribution
   const todoCount=pending+unknownAuth;
   const orgPill=todoCount?['待整理 · '+todoCount+' 项','running']:['已完成','done'];
   const orgDetail=todoCount?('待核对助手导入 '+pending+' 条 · 待确认归属 '+unknownAuth+' 条。'):'目前没有待核对导入或未确认归属记录。';
   box.append(buildActionStatusRow('导入核对与归属整理',orgPill[0],orgPill[1],orgDetail,[
     button(todoCount?'立即核对':'浏览档案',()=>{
       if(pending)$('archiveFilter').value='pending_review';
       else if(unknownAuth)$('archiveFilter').value='unknown_author';
       else $('archiveFilter').value='all';
       selectView('archive');renderRecords();setBusy(busy);
     },'quiet mini-btn')
   ]));

   // 3. Local Snapshot Backup
   const snapSt=homeActionState.snapshot;
   const snapPill=snapSt==='running'?['进行中','running']:snapSt==='failed'?['失败','failed']:snaps.length?['已完成 · '+snaps.length+' 份','done']:['未备份','unconnected'];
   const snapDetail=snapSt==='failed'?'上次备份未能完成，可重试。':snaps.length?('最近快照：'+stamp(snaps[0].created_at)):'建议在整理或升级前保存一份本机保护快照。';
   box.append(buildActionStatusRow('本机快照备份',snapPill[0],snapPill[1],snapDetail,[
     button(snapSt==='failed'?'重试':'立即备份',runHomeQuickSnapshot,'quiet mini-btn')
   ]));

   // 4. Local Static Web Sync (honest: never pretend unconfigured sync is active)
   const wsSt=homeActionState.webSync;
   const wsPill=paused&&ws.enabled?['熔断暂停','failed']:wsSt==='running'?['进行中','running']:wsSt==='failed'?['失败','failed']:ws.enabled?(ws.last_export_at?['已完成 · '+(ws.last_export_count||0)+' 条','done']:['已开启 · 待导出','running']):['未开启','unconnected'];
   const wsDetail=!ws.enabled?'默认关闭；如需导出允许通道记录到本机目录，请前往设置开启。':paused?'全局熔断期间暂停导出。':ws.last_export_at?('上次导出：'+stamp(ws.last_export_at)):'已开启本机导出通道，可立即执行一次同步。';
   box.append(buildActionStatusRow('本机静态同步',wsPill[0],wsPill[1],wsDetail,[
     ws.enabled&&!paused?button(wsSt==='failed'?'重试':'立即导出',runHomeQuickWebSync,'quiet mini-btn'):button('前往设置',()=>selectView('settings',{settingsTab:'storage'}),'quiet mini-btn')
   ]));

   if($('homeHealthSummary')){
     const health=state.system_health;
     const okText=health?('本机 SQLite 校验：'+(health.db_integrity==='ok'?'正常':'需检查')+' · 架构 v'+text(health.schema_version||8)):'点击「检测」实时校验本机 SQLite 与各通道真实状态。';
     $('homeHealthSummary').textContent=okText;
   }
 }
 function renderMemoriesView(){
   const tList=$('memoriesTimelineList'),thList=$('memoriesThreadList'),bmList=$('memoriesBookmarksList');
   if(!tList||!thList||!bmList)return;
   clearNode(tList);clearNode(thList);clearNode(bmList);
   if($('memoriesContinueStrip')){
     if(continueReadingTarget&&$('continueReadingStrip')&&!$('continueReadingStrip').hidden){
       $('memoriesContinueStrip').hidden=false;
       if($('memoriesContinueTitle'))$('memoriesContinueTitle').textContent=$('continueReadingTitle').textContent;
       if($('memoriesContinueText'))$('memoriesContinueText').textContent=$('continueReadingText').textContent;
     }else $('memoriesContinueStrip').hidden=true;
   }
   if(!verified){
     empty(tList,'状态待核对','请刷新本机状态后浏览回忆。');
     return;
   }
   const ovMap=recordOverridesMap();
   const sorted=state.records.slice().sort((a,b)=>text(b.occurred_at||b.created_at).localeCompare(text(a.occurred_at||a.created_at)));
   if(!sorted.length){
     empty(tList,'还没有可以回望的回忆','回到「此刻」写下第一笔记忆，或一键载入虚构「青杉手账」示例档案体验。');
   }else{
     let lastGroup=null;
     for(const r of sorted.slice(0,80)){
       const g=monthKey(r);
       if(g!==lastGroup){tList.append(element('h3',g,'timeline-group'));lastGroup=g}
       const card=recordNode(r,true,ovMap);
       const bar=element('div','','actions');
       if(r.continuity?.thread_key)bar.append(button('连读本组',()=>openThreadDialog(r.continuity.thread_key,r.provenance||null,0),'quiet mini-btn'));
       bar.append(button('在档案中打开阅读',()=>openRecordInReader(r.id,'original',true),'quiet mini-btn'));
       card.append(bar);
       tList.append(card);
     }
   }
   const threads=Array.isArray(state.threads)?state.threads:[];
   if(!threads.length){
     empty(thList,'暂无连续长会话','导入带连续分组（thread_key）的长对话后，这里会按会话整理并记录你的阅读进度。');
   }else{
     for(const t of threads){
       const {box:card,head}=itemNode(text(t.first_title||t.thread_key));
       card.classList.add('thread-card');
       const badges=element('div','','tag-group');
       badges.append(element('span','共 '+text(t.record_count)+' 段','tag'));
       if(t.bookmark?.last_record_id)badges.append(element('span','已存书签','tag ok'));
       if(Number(t.gap_count)>0)badges.append(element('span','缺口 '+text(t.gap_count)+' 处','tag warn'));
       head.append(badges);
       card.append(element('p',(t.source_name?'来源 '+neutralName(t.source_name)+' · ':'')+'分组键 '+text(t.thread_key),'meta'));
       const srcFilter={source_name:t.source_name||'',source_type:t.source_type||'',source_channel:t.source_channel||'',source_conversation_ref:t.source_conversation_ref||''};
       const hasBm=!!t.bookmark?.last_record_id;
       card.append(append(element('div','','actions'),button(hasBm?'从书签继续连读':'开始连读',()=>openThreadDialog(t.thread_key,srcFilter,0,'',hasBm),'primary')));
       thList.append(card);
     }
   }
   const bms=Array.isArray(state.ui_preferences?.reading_bookmarks)?state.ui_preferences.reading_bookmarks:[];
   if(!bms.length){
     empty(bmList,'还没有固定书签','打开任意连续长会话，点击右上角「固定到书签栏」，即可随时回到此处续读。');
   }else{
     for(const bm of bms){
       const {box:card}=itemNode(text(bm.label||bm.thread_key));
       card.append(element('p','会话键：'+text(bm.thread_key),'meta'));
       card.append(append(element('div','','actions'),
         button('打开续读',()=>openThreadDialog(bm.thread_key,bm.source_filter||null,0,'',true),'primary mini-btn'),
         button('移出书签',()=>savePinnedBookmarks(bms.filter(x=>x.thread_key!==bm.thread_key),'已移出固定书签。'),'quiet mini-btn')
       ));
       bmList.append(card);
     }
   }
 }
 function renderSettingsHealth(){
   const grid=$('settingsHealthGrid'),diag=$('settingsDiagSummary'),handoffSum=$('settingsHandoffSummary');
   const rt=state.runtime||{};
   const activeAgents=state.agents.filter(a=>!a.revoked).length;
   const activeGrants=state.grants.filter(g=>g.active!==false).length;
   if(handoffSum){
     handoffSum.textContent='当前有效助手 '+activeAgents+' 位 · 有效摘要授权 '+activeGrants+' 条 · 生效手记 '+state.notes.filter(n=>n.status==='active').length+' 篇。';
   }
   if(diag){
     diag.textContent='版本 v'+text(rt.version||'0.6.1')+' · 数据架构 v'+text(state.system_health?.schema_version||8)+' · 记录 '+state.records.length+' 条 · 快照 '+state.snapshots.length+' 份 · '+(state.desktop?.active?'桌面独立窗口模式':'轻量网页模式');
   }
   if(!grid)return;
   clearNode(grid);
   if(!verified)return;
   const h=state.system_health;
   const tiles=[
     ['SQLite 档案库完整性',h?(h.db_integrity==='ok'?'正常':'异常'):'待检测',h?(h.db_integrity==='ok'?'done':'failed'):'unconnected',h?('架构 v'+text(h.schema_version)+' · 记录 '+text(h.record_count)+' 条'):'点击「重新检测」校验 SQLite 文件。'],
     ['AI 记忆桥状态',state.kill_switch?.paused?'熔断暂停':activeAgents?'已就绪':'未连接',state.kill_switch?.paused?'failed':activeAgents?'done':'unconnected','有效助手 '+activeAgents+' 位 · 有效授权 '+activeGrants+' 条。'],
     ['本机静态同步',state.web_sync?.enabled?'已开启':'未开启',state.web_sync?.enabled?'done':'unconnected',state.web_sync?.last_export_at?'最近导出 '+stamp(state.web_sync.last_export_at):'默认关闭，绝不自动上传第三方云端。'],
     ['本机保护快照',state.snapshots.length?'已备份 '+state.snapshots.length+' 份':'尚未备份',state.snapshots.length?'done':'unconnected',state.snapshots.length?'最近备份 '+stamp(state.snapshots[0].created_at):'可在「存储与备份」随时一键创建保护快照。']
   ];
   for(const [title,pill,cls,desc] of tiles){
     const tile=element('div','','health-tile');
     const head=element('strong');
     head.append(document.createTextNode(title),element('span',pill,'status-pill '+cls));
     tile.append(head,element('p',desc,'meta'));
     grid.append(tile);
   }
 }
 function libraryRowNode(record,ovMap,terms){
   const card=element('article','','file-row'+(String(record.id)===String(selectedRecordId)?' selected':''));
   card.tabIndex=0;
   const head=element('div','','file-row-head');
   const titleEl=element('h3','','file-row-title');
   appendHighlightedText(titleEl,label(record),terms||[]);
   head.append(titleEl,element('span',text(record.occurred_at||stamp(record.updated_at).slice(0,11)),'file-row-date'));
   card.append(head);
   const snippetText=text(record.body).replace(/\s+/g,' ').trim();
   if(record.attachment){
     const attName=neutralName(record.attachment.filename);
     const attSize=Number(record.attachment.size);
     const attSizeStr=Number.isFinite(attSize)&&attSize>=1024?(Math.max(1,Math.round(attSize/1024))+' KB'):(text(record.attachment.size)+' B');
     const attLine=element('p','','file-row-file');
     attLine.title='原件附件：'+attName+'（'+attSizeStr+'）';
     appendHighlightedText(attLine,'原件：'+attName+' · '+attSizeStr,terms||[]);
     card.append(attLine);
   }
   if(snippetText)card.append(element('p',snippetText.slice(0,120),'file-row-snippet'));
   const foot=element('div','','file-row-foot');
   const badges=element('div','','tag-group');
   if(record.attachment)badges.append(element('span','原件','tag'));
   else if(record.record_kind&&record.record_kind!=='fact')badges.append(element('span',kindLabel(record.record_kind),'tag warn'));
   else badges.append(element('span','本机原文','tag'));
   if(record.review_status==='pending_review')badges.append(element('span','待核对','tag bad'));
   if(record.needs_attribution_prompt||record.source_reliability==='unverified')badges.append(element('span','待确认归属','tag warn'));
   const ovs=ovMap?ovMap.get(record.id)||[]:[];
   if(ovs.some(o=>o.override_mode==='sensitive_exclude'||o.override_mode==='explicit_deny'))badges.append(element('span','已保护','tag bad'));
   if(record.continuity?.thread_key)badges.append(element('span','会话 #'+text(record.continuity.sequence_no??''),'tag inactive'));
   foot.append(badges);
   if(record.source_folder)foot.append(element('span',text(record.source_folder),'hint'));
   card.append(foot);
   const pick=()=>{
     selectedRecordId=record.id;
     if($('librarySplit')&&window.innerWidth<=960)$('librarySplit').classList.add('mobile-reading');
     renderRecords();setBusy(busy);
   };
   card.addEventListener('click',pick);
   card.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();pick()}});
   return card;
 }
 function renderRecords(){
   const list=$('recordList'),recent=$('recent'),folderSel=$('archiveFolderFilter');
   clearNode(list);clearNode(recent);
   renderLibrarySummary();
   renderPendingQueue();
   renderContinueReading();
   renderBookmarksBar();
   renderThreadsDirectory();
   if(!verified){
     empty(list,'状态待核对','请刷新本机状态后浏览记录。');
     empty(recent,'状态待核对','尚未确认当前记录。');
     if($('archiveResultCount'))$('archiveResultCount').textContent='';
     renderLibraryReader(null,null,[]);
     return;
   }
   const priorFolder=folderSel.value||'all';
   clearNode(folderSel);
   const allF=element('option','全部文件夹');allF.value='all';folderSel.append(allF);
   const folders=[...new Set(state.records.map(r=>text(r.source_folder).trim()).filter(Boolean))].sort();
   for(const f of folders){const opt=element('option',f);opt.value=f;folderSel.append(opt)}
   folderSel.value=folders.includes(priorFolder)?priorFolder:'all';

   if($('librarySplit'))$('librarySplit').hidden=threadsViewMode;
   list.hidden=threadsViewMode;
   const ovMap=recordOverridesMap();
   const sortMode=$('archiveSort')?.value||'updated_desc';
   const rows=state.records.slice().sort((a,b)=>{
     if(timelineMode||sortMode==='occurred_desc')return text(b.occurred_at||b.created_at).localeCompare(text(a.occurred_at||a.created_at));
     if(sortMode==='occurred_asc')return text(a.occurred_at||a.created_at).localeCompare(text(b.occurred_at||b.created_at));
     return text(b.updated_at).localeCompare(text(a.updated_at));
   });
   const searchTerms=parseSearchTerms($('search').value);
   const filter=$('archiveFilter').value;
   const folderFilter=folderSel.value;
   document.querySelectorAll('[data-archive-chip]').forEach(chip=>{
     chip.classList.toggle('active',chip.dataset.archiveChip===filter);
   });
   const matches=rows.filter(r=>{
     if(activeBatchFilter&&r.import_batch_id!==activeBatchFilter)return false;
     if(libraryCategoryFilter==='handwritten'&&(r.attachment||r.imported_by_agent_id))return false;
     if(libraryCategoryFilter==='attachments'&&!r.attachment)return false;
     if(libraryCategoryFilter==='agent_imports'&&!r.imported_by_agent_id)return false;
     if(folderFilter!=='all'&&text(r.source_folder).trim()!==folderFilter)return false;
     if(filter==='attachments'&&!r.attachment)return false;
     if(filter==='pending_review'&&r.review_status!=='pending_review')return false;
     if(filter==='unknown_author'&&!r.needs_attribution_prompt&&r.source_reliability!=='unverified')return false;
     if(filter==='protected'){
       const ovs=ovMap.get(r.id)||[];
       if(!ovs.some(o=>o.override_mode==='sensitive_exclude'||o.override_mode==='explicit_deny'))return false;
     }
     if(['fact','reflection','preference','dialogue','decision','agent_inferred'].includes(filter)&&r.record_kind!==filter)return false;
     if(!searchTerms.length)return true;
     const haystack=[r.title,r.body,r.occurred_at,r.source_folder,r.continuity?.thread_key,r.attachment?.filename,...(r.participants||[]),...tagsOf(r)].map(text).join('\n').toLocaleLowerCase();
     return searchTerms.every(term=>haystack.includes(term));
   });
   const hasAnyFilter=!!(searchTerms.length||filter!=='all'||folderFilter!=='all'||activeBatchFilter||libraryCategoryFilter);
   const visibleSlice=matches.slice(0,recordPageLimit);
   if($('archiveResultCount')){
     const countLabel=hasAnyFilter?('找到 '+matches.length+' / '+rows.length+' 条'):('共 '+rows.length+' 条记录');
     $('archiveResultCount').textContent=matches.length>visibleSlice.length?(countLabel+'（当前展开 '+visibleSlice.length+' 条）'):countLabel;
   }
   if($('clearArchiveSearch'))$('clearArchiveSearch').hidden=!hasAnyFilter;
   if(!matches.length){
     selectedRecordId=null;
     empty(list,hasAnyFilter?'没有找到相符记录':'档案还是空的',hasAnyFilter?'试试点「清空筛选」或换个关键词。':'回到「此刻」写下第一条记忆，点上方「导入文件」，或一键载入虚构示例档案。');
     renderLibraryReader(null,ovMap,searchTerms);
   }else{
     if(!selectedRecordId||!matches.some(r=>String(r.id)===String(selectedRecordId))){
       selectedRecordId=matches[0].id;
     }
     if(timelineMode){
       let lastGroup=null;
       for(const r of visibleSlice){
         const g=monthKey(r);
         if(g!==lastGroup){list.append(element('h3',g,'timeline-group'));lastGroup=g}
         list.append(libraryRowNode(r,ovMap,searchTerms));
       }
     }else visibleSlice.forEach(r=>list.append(libraryRowNode(r,ovMap,searchTerms)));
     const activeRec=matches.find(r=>String(r.id)===String(selectedRecordId))||matches[0];
     renderLibraryReader(activeRec,ovMap,searchTerms);
   }
   if(matches.length>visibleSlice.length){
     const remaining=matches.length-visibleSlice.length;
     const moreBar=element('div','','actions');
     moreBar.append(button('显示更多（还有 '+remaining+' 条）',()=>{recordPageLimit+=40;renderRecords();setBusy(busy)},'quiet'));
     if(remaining<=200){
       moreBar.append(button('全部展开（共 '+matches.length+' 条）',()=>{recordPageLimit=matches.length;renderRecords();setBusy(busy)},'quiet'));
     }
     list.append(moreBar);
   }
   if(!rows.length)empty(recent,'从第一条开始','你写下的随手记会出现在这里。');
   else rows.slice(0,3).forEach(r=>{
     const card=recordNode(r,true,ovMap);
     const act=element('div','','actions');
     act.append(button('在档案中打开',()=>openRecordInReader(r.id,'original',true),'quiet mini-btn'));
     card.append(act);
     recent.append(card);
   });
   const pending=state.records.filter(r=>r.review_status==='pending_review').length;
   $('pendingSummary').hidden=!pending;
   if(pending)$('pendingSummary').textContent='有 '+pending+' 条助手导入记录待你核对，可在「档案」顶部队列一键批量采纳或整批撤销。';
   const unknownAuth=state.records.filter(r=>r.needs_attribution_prompt||r.source_reliability==='unverified').length;
   $('unknownAuthorHint').hidden=!unknownAuth;
   if(unknownAuth)$('unknownAuthorHint').textContent='有 '+unknownAuth+' 条记录尚未确认发言人或来源可信度，可在「档案」中一键确认归属。';
 }
 function renderNotes(){
   const list=$('noteList'),grantList=$('noteGrantList'),authorSelect=$('noteFilterAuthor');
   clearNode(list);clearNode(grantList);
   if(!verified){empty(list,'状态待核对','请刷新后查看 Agent 手记。');empty(grantList,'状态待核对','请刷新后查看跨助手交接授权。');return}
   const priorAuthor=authorSelect.value||'all';
   clearNode(authorSelect);
   const allOpt=element('option','全部作者');allOpt.value='all';authorSelect.append(allOpt);
   const seenAuthors=new Map();
   for(const n of state.notes)seenAuthors.set(n.author_agent_id,n.author_label||agentName(n.author_agent_id));
   for(const [aid,aname] of seenAuthors){const opt=element('option',aname);opt.value=aid;authorSelect.append(opt)}
   authorSelect.value=seenAuthors.has(priorAuthor)?priorAuthor:'all';

   const typeFilter=$('noteFilterType').value,authorFilter=authorSelect.value,q=$('noteSearch').value.trim().toLocaleLowerCase();
   const notes=state.notes.filter(n=>{
     if(typeFilter!=='all'&&n.note_type!==typeFilter)return false;
     if(authorFilter!=='all'&&n.author_agent_id!==authorFilter)return false;
     return !q||[n.title,n.body,n.author_label,...tagsOf(n)].map(text).join('\n').toLocaleLowerCase().includes(q);
   });
   if(!notes.length){
     empty(list,q||typeFilter!=='all'||authorFilter!=='all'?'没有符合筛选条件的手记':'还没有 Agent 手记',
           '在「记忆桥」为某个 Agent 开启「自主手记权限」后，该助手写下的思考、未说出口的话与交接备忘会出现在这里。');
   }else{
     for(const n of notes){
       const {box,head}=itemNode(n.title||'无标题手记');
       const badges=element('div','','tag-group');
       badges.append(element('span',noteTypeLabel(n.note_type),'tag'));
       badges.append(element('span',noteStatusLabel(n.status),n.status==='active'?'tag':'tag inactive'));
       if(n.risk_level==='high')badges.append(element('span',riskLabel(n.risk_level),'tag bad'));
       else if(n.risk_level==='medium')badges.append(element('span',riskLabel(n.risk_level),'tag warn'));
       head.append(badges);
       const metaParts=['作者：'+(n.author_label||agentName(n.author_agent_id)),'版本 v'+text(n.version),stamp(n.updated_at)].filter(Boolean);
       box.append(element('p',metaParts.join(' · '),'meta'));
       if(Array.isArray(n.risk_rules)&&n.risk_rules.length){
         box.append(element('p','本地风险标记：'+n.risk_rules.join('，'),'source-label'));
       }
       addBody(box,n.body);addTags(box,tagsOf(n));
       const controls=element('div','','actions');
       controls.append(button('查看修订历史',()=>openNoteRevisions(n)));
       if(n.status==='active'){
         controls.append(button('选为交接手记',()=>selectNoteForHandoff(n)));
         controls.append(button('转存为我的记录草稿',()=>copyNoteToRecordDraft(n)));
         controls.append(button('归档手记',()=>toggleNoteStatus(n,'archived')));
       }else if(n.status==='archived'){
         controls.append(button('转存为我的记录草稿',()=>copyNoteToRecordDraft(n)));
         controls.append(button('恢复生效',()=>toggleNoteStatus(n,'active')));
       }
       controls.append(button('删除手记',()=>removeNote(n.id),'danger'));
       box.append(controls);
       list.append(box);
     }
   }
   const activeNoteGrants=state.note_grants.filter(g=>g.active!==false);
   if(!activeNoteGrants.length){
     empty(grantList,'还没有跨 Agent 手记交接','所有手记默认仅作者 Agent 本身与机主可见。');
   }else{
     for(const ng of activeNoteGrants){
       const note=byId(state.notes,ng.note_id);
       const {box,head}=itemNode(note?note.title:(ng.note_title||'关联手记 #'+ng.note_id));
       const badges=element('div','','tag-group');
       badges.append(element('span',ng.include_in_brief?'已入启动简报':'按需交接','tag'));
       badges.append(element('span','锁定 v'+text(ng.note_version),'tag'));
       if(ng.expires_at)badges.append(element('span','到期 '+stamp(ng.expires_at),'tag warn'));
       head.append(badges);
       const meta=['接收助手：'+agentName(ng.reader_agent_id),note?'原作者：'+(note.author_label||agentName(note.author_agent_id)):(ng.author_label?'原作者：'+ng.author_label:''),ng.share_author_label?'附带作者名':'隐藏作者名'].filter(Boolean);
       box.append(element('p',meta.join(' · '),'meta'));
       addBody(box,ng.excerpt);
       box.append(append(element('div','','actions'),button('撤回交接授权',()=>revokeNoteGrant(ng.id),'danger')));
       grantList.append(box);
     }
   }
 }
 function renderAgents(){
   const list=$('agentList');clearNode(list);
   if(!verified){empty(list,'状态待核对','请刷新本机权限。');return}
   if(!state.agents.length){empty(list,'还没有连接助手','创建独立 Agent 后，你仍需逐条选择可分享的摘要，或通过隐私控制台批量授权。');return}
   for(const a of state.agents){
     const {box,head}=itemNode(a.name);
     const badges=element('div','','tag-group');
     badges.append(element('span',zoneLabel(a.trust_zone),a.trust_zone==='cloud_remote'?'tag warn':'tag'));
     badges.append(element('span',a.revoked?'已撤销':'令牌有效',a.revoked?'tag inactive':'tag'));
     if(Array.isArray(a.allowed_channels)){
       for(const ch of a.allowed_channels)badges.append(element('span',channelLabel(ch),'tag inactive'));
     }
     head.append(badges);
     const activeGrants=state.grants.filter(g=>g.agent_id===a.id&&g.active!==false);
     const briefCount=activeGrants.filter(g=>g.brief_slot).length;
     const metaParts=[
       '当前开放 '+activeGrants.length+' 条摘要（简报 '+briefCount+' 条）',
       '限流 '+(a.max_requests_per_min||60)+'/分钟',
       a.model_name?'模型：'+a.model_name:'',
       a.device_name?'设备：'+a.device_name:'',
       a.purpose?'用途：'+a.purpose:''
     ].filter(Boolean);
     box.append(element('p',metaParts.join(' · '),'meta'));

     const permission=element('section','','permission-note'),permissionText=element('div');
     append(permissionText,element('strong','新增导入：'+(a.revoked?'不可用（助手已撤销）':a.can_import?'已独立允许':'关闭（默认）')),
            element('p','仅允许经 Agent 提交待核对的本机记录或原件，不会开放读取原文或自动授权摘要。','fine'));
     permission.append(permissionText);
     if(!a.revoked)permission.append(button(a.can_import?'关闭新增导入':'开启新增导入',()=>changeImportPermission(a.id,!a.can_import),a.can_import?'danger':'quiet'));
     box.append(permission);

     if(!a.revoked&&a.trust_zone==='cloud_remote'&&a.can_import){
       const remotePerm=element('section','','permission-note'),rt=element('div');
       append(rt,element('strong','远程网关导入：'+(a.allow_remote_import?'已允许':'关闭（默认）')),
              element('p','仅当需要远程云端 Agent 经独立网关写入待核对记录时才临时开启。','fine'));
       remotePerm.append(rt,button(a.allow_remote_import?'关闭远程导入':'开启远程导入',()=>changeRemotePolicy(a.id,'allow_remote_import',!a.allow_remote_import),a.allow_remote_import?'danger':'quiet'));
       box.append(remotePerm);
     }

     const notesPerm=element('section','','permission-note'),nt=element('div');
     append(nt,element('strong','自主手记写入：'+(a.revoked?'不可用（助手已撤销）':a.can_write_notes?'已独立允许':'关闭（默认）')),
            element('p','允许该助手自主撰写与修订自己的手记（想说但没说的话、反思、建议、交接备忘），默认不对其他助手公开。','fine'));
     notesPerm.append(nt);
     if(!a.revoked)notesPerm.append(button(a.can_write_notes?'关闭自主手记':'开启自主手记',()=>changeNotesPermission(a.id,!a.can_write_notes),a.can_write_notes?'danger':'quiet'));
     box.append(notesPerm);

     if(!a.revoked&&a.trust_zone==='cloud_remote'&&a.can_write_notes){
       const rnp=element('section','','permission-note'),rnt=element('div');
       append(rnt,element('strong','远程网关手记写入：'+(a.allow_remote_notes?'已允许':'关闭（默认）')),
              element('p','允许该云端助手经独立网关撰写或修订手记（受本地风险规则检查）。','fine'));
       rnp.append(rnt,button(a.allow_remote_notes?'关闭远程手记':'开启远程手记',()=>changeRemotePolicy(a.id,'allow_remote_notes',!a.allow_remote_notes),a.allow_remote_notes?'danger':'quiet'));
       box.append(rnp);
     }

     if(!a.revoked){
       box.append(append(element('div','','actions'),
         button('连接配置',()=>openConnectDialog(a)),
         button('检查视角与试搜',()=>openBriefPreview(a)),
         button('撤销助手',()=>revokeAgent(a.id),'danger')));
     }
     list.append(box);
   }
 }
 function renderScopedTokens(){
   const list=$('scopedTokenList');clearNode(list);
   if(!verified)return;
   const active=state.scoped_tokens.filter(t=>!t.revoked);
   if(!active.length){list.append(element('p','当前没有有效的短时会话令牌。','fine'));return}
   for(const t of active){
     const row=element('article','','item audit-row');
     const info=element('div');
     info.append(element('strong',(t.label||'未命名会话')+' · '+agentName(t.agent_id)));
     info.append(element('p','作用域：'+(Array.isArray(t.scopes)?t.scopes.join(', '):'')+' · 到期 '+stamp(t.expires_at),'meta'));
     append(row,info,button('吊销会话令牌',()=>revokeScopedToken(t.id),'danger'));
     list.append(row);
   }
 }
 function optionList(node,items,labeler,prior,allowBlankLabel=null){
   clearNode(node);
   const choose=element('option',allowBlankLabel||(items.length?'请选择':'暂无可选项'));
   choose.value='';
   if(!allowBlankLabel)choose.disabled=true;
   node.append(choose);
   for(const item of items){const option=element('option',labeler(item));option.value=String(item.id);node.append(option)}
   node.value=items.some(item=>String(item.id)===prior)?prior:'';
   if(!allowBlankLabel)node.disabled=!items.length;
   else node.disabled=false;
 }
 function refreshNoteReaderOptions(){
   const noteReader=$('noteGrantReader');
   const priorReader=noteReader.value;
   const activeAgents=verified?state.agents.filter(a=>!a.revoked):[];
   const excludeAuthor=chosenNote?.author_agent_id||null;
   const candidates=excludeAuthor?activeAgents.filter(a=>String(a.id)!==String(excludeAuthor)):activeAgents;
   optionList(noteReader,candidates,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorReader);
 }
 function renderOptions(){
   const agent=$('grantAgent'),record=$('grantRecord'),scoped=$('scopedAgent');
   const noteSelect=$('noteGrantNote'),presetSel=$('agentPreset'),batchAgentSel=$('batchTargetAgent'),ruleAgentSel=$('ruleAgent');
   const hSrc=$('handoffSourceAgent'),hDst=$('handoffTargetAgent'),sightSel=$('privacySightlineAgent');
   const activeAgents=verified?state.agents.filter(a=>!a.revoked):[];
   const activeNotes=verified?state.notes.filter(n=>n.status==='active'):[];
   const presets=verified?(state.permission_presets||[]):[];
   const priorAgent=agent.value, priorRecord=record.value, priorScoped=scoped.value, priorNote=noteSelect.value;
   const priorPreset=presetSel.value, priorBatchAgent=batchAgentSel.value, priorRuleAgent=ruleAgentSel.value;
   const priorHSrc=hSrc?hSrc.value:'', priorHDst=hDst?hDst.value:'', priorSight=sightSel?sightSel.value:'';

   const current=chosen&&byId(state.records,chosen.id);
   const keep=!!current&&current.version===chosen.version&&String(current.id)===priorRecord;
   const stale=!!chosen&&!keep;
   optionList(agent,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorAgent);
   optionList(scoped,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorScoped);
   if(hSrc)optionList(hSrc,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorHSrc);
   if(hDst)optionList(hDst,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorHDst);
   if(sightSel){
     optionList(sightSel,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorSight);
     if($('privacySightlineRow'))$('privacySightlineRow').hidden=!verified||!activeAgents.length;
   }
   optionList(batchAgentSel,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorBatchAgent,'不指定助手（仅用于批量保护标记或全部撤回）');
   optionList(ruleAgentSel,activeAgents,a=>a.name+'（'+zoneLabel(a.trust_zone)+'）',priorRuleAgent,'全部助手（全局规则）');
   optionList(presetSel,presets,p=>p.name+'（'+(p.channels||[]).map(channelLabel).join(' / ')+'）',priorPreset,'不套用预设（按上方接入方式默认配置）');
   optionList(record,verified?state.records:[],r=>label(r),keep?priorRecord:'');
   if(!keep)chosen=null;
   $('grantRecordInfo').textContent=stale?'关联记录已变更，请重新选择并复核摘要。':chosen?'已锁定记录的当前版本 '+text(chosen.version)+'，摘要不会自动包含原文。':'请先选择关联记录。';
   updateGrantReference();

   const currentNote=chosenNote&&byId(activeNotes,chosenNote.id);
   const keepNote=!!currentNote&&currentNote.version===chosenNote.version&&String(currentNote.id)===priorNote;
   const staleNote=!!chosenNote&&!keepNote;
   optionList(noteSelect,activeNotes,n=>'['+noteTypeLabel(n.note_type)+'] '+n.title+'（'+(n.author_label||agentName(n.author_agent_id))+' · v'+n.version+'）',keepNote?priorNote:'');
   if(!keepNote)chosenNote=null;
   refreshNoteReaderOptions();
   $('noteGrantInfo').textContent=staleNote?'关联手记已被修订，请重新选择并复核交接文字。':chosenNote?'已锁定手记版本 v'+text(chosenNote.version)+'，修改或归档手记将自动使此交接失效。':'请先选择关联手记与目标接收 Agent。';
 }
 function applyScenarioPresetToBridge(preset){
   if(!verified||busy||!preset)return;
   selectView('bridge',{bridgeTab:'agents'});
   const adv=document.querySelector('#createAgent details.advanced-box');
   if(adv)adv.open=true;
   if(preset.trust_zone)$('agentZone').value=preset.trust_zone;
   if($('agentPreset'))$('agentPreset').value=preset.id;
   if(!$('agentName').value)$('agentName').value=preset.name+'助手';
   $('agentName').focus();
   showNotice('已为你选中「'+preset.name+'」预设方案；确认名称后点击「创建独立令牌」即可。');
 }
 function renderPrivacyScenarios(){
   const grid=$('privacyScenarioGrid');
   if(!grid)return;
   clearNode(grid);
   if(!verified)return;
   const presets=(Array.isArray(state.permission_presets)?state.permission_presets:[]).filter(p=>p.builtin);
   const badgeMap={
     'preset-daily-brief':{tag:'日常推荐',cls:'tag ok'},
     'preset-archive-organizer':{tag:'整理导入',cls:'tag'},
     'preset-cloud-cautious':{tag:'云端谨慎',cls:'tag warn'},
     'preset-strict-private':{tag:'最高私密',cls:'tag bad'}
   };
   for(const p of presets){
     const card=element('article','','scenario-card');
     const head=element('div','','section-title');
     const bm=badgeMap[p.id]||{tag:'内置方案',cls:'tag'};
     head.append(element('strong',p.name),element('span',bm.tag,bm.cls));
     card.append(head);
     card.append(element('p',p.description||'','fine'));
     const chText=(p.channels||[]).length?(p.channels||[]).map(channelLabel).join('、'):'仅本机不对外开放';
     const permBits=['开放通道：'+chText];
     if(p.can_import)permBits.push('允许提交待核对导入');
     if(p.can_write_notes)permBits.push('允许写自主手记');
     card.append(element('p',permBits.join(' · '),'meta'));
     card.append(append(element('div','','actions'),button('用此方案创建助手',()=>applyScenarioPresetToBridge(p),'quiet')));
     grid.append(card);
   }
 }
 function renderPrivacyOverview(){
   const grid=$('privacyChannelGrid'),recentEl=$('privacyRecentAccess'),postureEl=$('privacyPostureBanner');
   clearNode(grid);
   renderPrivacyScenarios();
   if(!verified||!state.privacy_overview){
     recentEl.textContent='';
     if(postureEl){clearNode(postureEl);postureEl.className='posture-banner'}
     return;
   }
   const ov=state.privacy_overview;
   const sm=ov.summary||{};
   const chList=Array.isArray(ov.channels)?ov.channels:[];
   const byCh={};
   for(const c of chList)byCh[c.channel]=c;
   const wsEnabled=!!(sm.web_sync_enabled??state.web_sync?.enabled);
   const paused=!!(sm.kill_switch_paused??state.kill_switch?.paused);
   const localCh=byCh.local_read||{record_count:0,agent_count:0};
   const wsCh=byCh.web_sync||{record_count:sm.web_sync_record_count||0,agent_count:0};
   const mcpCh=byCh.mcp_share||{record_count:0,agent_count:0};
   const cloudCh=byCh.cloud_analysis||{record_count:0,agent_count:0};

   if(postureEl){
     clearNode(postureEl);
     const activeGrants=Number(sm.active_grants||0);
     const totalRecs=Number(sm.total_records??state.records.length);
     const activeAgents=Number(sm.active_agents||0);
     if(paused){
       postureEl.className='posture-banner paused';
       postureEl.append(element('strong','当前隐私状态：全局紧急熔断已开启'),element('span','所有 AI 助手与静态 Web 导出均已暂停，你的本机档案完全留在本地。'));
     }else if(activeGrants===0&&!wsEnabled){
       postureEl.className='posture-banner safe';
       postureEl.append(element('strong','当前隐私状态：100% 本机私密'),element('span','你共有 '+totalRecs+' 条本机记录，目前没有向任何 AI 助手或外部目录开放任何一条。'));
     }else if(Number(cloudCh.record_count||0)>0){
       postureEl.className='posture-banner warn';
       postureEl.append(element('strong','当前隐私状态：含云端通道授权（请留意脱敏）'),element('span','共向 '+activeAgents+' 位助手开放了 '+activeGrants+' 条摘要（其中云端通道涉及 '+text(cloudCh.record_count)+' 条）；发出给云端的历史副本无法自动召回。'));
     }else{
       postureEl.className='posture-banner safe';
       postureEl.append(element('strong','当前隐私状态：本机可控共享'),element('span','仅向本机 '+activeAgents+' 位助手开放了 '+activeGrants+' 条已选摘要，未开放的本机原文均完全隔离。'));
     }
   }

   const tiles=[
     {key:'local_read',name:'本机读取',val:text(localCh.record_count||0)+' 条已授权',note:'覆盖 '+text(localCh.agent_count||0)+' 位本机助手（你本人始终可读全部 '+text(sm.total_records??state.records.length)+' 条）',off:Number(localCh.agent_count||0)===0},
     {key:'web_sync',name:'静态 Web 同步',val:wsEnabled?(text(wsCh.record_count||0)+' 条可导出'):'默认关闭',note:wsEnabled?'仅导出本机目录，零云端上传':'尚未开启本机导出',off:!wsEnabled},
     {key:'mcp_share',name:'本机 MCP 共享',val:text(mcpCh.record_count||0)+' 条已授权',note:'覆盖 '+text(mcpCh.agent_count||0)+' 位助手的简报与按需检索',off:Number(mcpCh.record_count||0)===0},
     {key:'cloud_analysis',name:'云端模型分析',val:text(cloudCh.record_count||0)+' 条已授权',note:Number(cloudCh.agent_count||0)?('覆盖 '+text(cloudCh.agent_count)+' 位云端助手，发送前请脱敏'):'未对云端助手开放',off:Number(cloudCh.record_count||0)===0}
   ];
   for(const t of tiles){
     const tile=element('div','','channel-tile'+(t.off?' off':''));
     tile.append(element('strong',t.name),element('div',text(t.val),'ch-num'),element('p',t.note,'meta'));
     grid.append(tile);
   }
   const agents=Array.isArray(ov.agents)?ov.agents:[];
   const readCount=agents.reduce((acc,a)=>acc+Number(a.historical_reads||0)+Number(a.historical_briefs||0),0);
   const denyCount=agents.reduce((acc,a)=>acc+Number(a.historical_denials||0),0);
   const protectedCount=Number(sm.protected_records||0);
   const ruleCount=Number(sm.active_rules||0);
   const parts=['敏感/拒绝保护 '+protectedCount+' 条','生效长期规则 '+ruleCount+' 条','历史助手读取/简报 '+readCount+' 次','拦截拒绝 '+denyCount+' 次'];
   const recentTitles=[];
   for(const a of agents){
     for(const rr of (a.recent_records||[])){
       const t=text(rr.title||rr.record_id);
       if(t&&!recentTitles.includes(t))recentTitles.push(t);
     }
   }
   if(recentTitles.length)parts.push('近期被读取：'+recentTitles.slice(0,3).join('、'));
   recentEl.textContent=parts.join(' · ');
 }
 function renderBatchCenter(){
   const list=$('batchRecordList'),opsList=$('batchOpsList');
   clearNode(list);clearNode(opsList);
   if(!verified){$('batchSelectionCount').textContent='已选 0 / 0 条';return}
   const ovMap=recordOverridesMap();
   $('batchSelectionCount').textContent='已选 '+batchSelectedIds.size+' / '+batchFilteredRecords.length+' 条';
   if(!batchFilteredRecords.length){
     empty(list,'当前筛选条件下没有记录','调整上方条件后点击「按条件筛选记录」，或点击「重置筛选」查看全部记录。');
   }else{
     for(const r of batchFilteredRecords.slice(0,60)){
       const checked=batchSelectedIds.has(r.id);
       const row=element('label','','batch-pick-row'+(checked?' selected':''));
       const cb=element('input');cb.type='checkbox';cb.checked=checked;
       cb.addEventListener('change',()=>{
         if(cb.checked)batchSelectedIds.add(r.id);else batchSelectedIds.delete(r.id);
         row.classList.toggle('selected',cb.checked);
         $('batchSelectionCount').textContent='已选 '+batchSelectedIds.size+' / '+batchFilteredRecords.length+' 条';
       });
       const info=element('div','','batch-pick-body');
       const top=element('div','','section-title');
       top.append(element('strong',label(r)));
       const badges=element('div','','tag-group');
       if(r.source_folder)badges.append(element('span',r.source_folder,'tag inactive'));
       const ovs=ovMap.get(r.id)||[];
       for(const o of ovs)badges.append(element('span',overrideLabel(o.override_mode),o.override_mode==='explicit_allow'?'tag ok':'tag bad'));
       top.append(badges);
       const meta=[kindLabel(r.record_kind),r.occurred_at?text(r.occurred_at).slice(0,10):'',tagsOf(r).join('、')].filter(Boolean);
       info.append(top,element('p',meta.join(' · '),'meta'));
       row.append(cb,info);
       list.append(row);
     }
     if(batchFilteredRecords.length>60){
       list.append(element('p','为保持界面流畅，仅展示前 60 条（全选仍覆盖全部 '+batchFilteredRecords.length+' 条匹配记录）。','fine'));
     }
   }
   const ops=Array.isArray(state.batch_privacy_ops)?state.batch_privacy_ops:[];
   if(!ops.length){
     opsList.append(element('p','尚无批量隐私操作记录。','fine'));
   }else{
     for(const op of ops){
       const row=element('article','','item audit-row');
       const info=element('div');
       const isUndone=!!(op.undone||op.undone_at);
       const opLabel=batchOpTypeLabel(op.operation_type||op.action);
       const title=opLabel+(op.summary?' · '+text(op.summary):'')+(isUndone?'（已撤销）':'');
       info.append(element('strong',title));
       const chList=Array.isArray(op.channels)&&op.channels.length?'通道 '+op.channels.map(channelLabel).join('、'):'';
       const skipTxt=Number(op.skipped_protected_count)>0?'保护跳过 '+text(op.skipped_protected_count)+' 条':'';
       const meta=['影响 '+text(op.affected_count||0)+' 条',skipTxt,chList,stamp(op.created_at)].filter(Boolean);
       info.append(element('p',meta.join(' · '),'meta'));
       row.append(info);
       if(!isUndone)row.append(button('撤销此批',()=>undoBatchOp(op.id)));
       opsList.append(row);
     }
   }
 }
 function renderRulesAndPresets(){
   const ruleList=$('privacyRuleList'),ovList=$('privacyOverrideList'),presetList=$('permissionPresetList');
   clearNode(ruleList);clearNode(ovList);clearNode(presetList);
   if(!verified)return;
   const rules=Array.isArray(state.privacy_rules)?state.privacy_rules:[];
   if(!rules.length){
     empty(ruleList,'还没有长期隐私规则','上方可按文件夹、标签或记录性质创建面向未来自动生效的长期规则。');
   }else{
     for(const rule of rules){
       const {box,head}=itemNode(rule.name);
       const badges=element('div','','tag-group');
       const effLabel=rule.effect==='deny'?'拒绝规则':rule.effect==='sensitive_exclude'?'敏感保护规则':'允许规则';
       badges.append(element('span',effLabel,rule.effect==='allow'?'tag ok':'tag bad'));
       badges.append(element('span',rule.enabled?'生效中':'已暂停',rule.enabled?'tag':'tag inactive'));
       if(rule.auto_apply_future)badges.append(element('span','未来自动生效','tag'));
       head.append(badges);
       const crit=rule.criteria||{};
       const cParts=[];
       const folders=Array.isArray(crit.folders)&&crit.folders.length?crit.folders:(crit.folder?[crit.folder]:[]);
       if(folders.length)cParts.push('文件夹='+folders.join('/'));
       if(Array.isArray(crit.tags)&&crit.tags.length)cParts.push('标签='+crit.tags.join('/'));
       const kinds=Array.isArray(crit.record_kinds)&&crit.record_kinds.length?crit.record_kinds:(crit.record_kind?[crit.record_kind]:[]);
       if(kinds.length)cParts.push('性质='+kinds.map(kindLabel).join('/'));
       if(Array.isArray(crit.participants)&&crit.participants.length)cParts.push('参与人='+crit.participants.join('/'));
       if(Array.isArray(crit.source_reliabilities)&&crit.source_reliabilities.length)cParts.push('可信度='+crit.source_reliabilities.map(reliabilityLabel).join('/'));
       if(crit.date_from||crit.date_to)cParts.push('日期='+(crit.date_from||'不限')+'~'+(crit.date_to||'不限'));
       const meta=[
         rule.agent_id?'助手：'+agentName(rule.agent_id):'全部助手',
         '通道：'+(rule.channels||[]).map(channelLabel).join('、'),
         cParts.length?'条件：'+cParts.join(' · '):'条件：全部匹配记录'
       ];
       box.append(element('p',meta.join(' ｜ '),'meta'));
       box.append(append(element('div','','actions'),
         button(rule.enabled?'暂停规则':'启用规则',()=>togglePrivacyRule(rule)),
         button('删除规则',()=>deletePrivacyRule(rule.id),'danger')));
       ruleList.append(box);
     }
   }
   const ovs=Array.isArray(state.privacy_overrides)?state.privacy_overrides:[];
   if(!ovs.length){
     ovList.append(element('p','当前没有单条隐私例外或敏感保护记录。','fine'));
   }else{
     for(const ov of ovs){
       const rec=byId(state.records,ov.record_id);
       const row=element('article','','item audit-row');
       const info=element('div');
       info.append(element('strong',label(rec)+' · '+overrideLabel(ov.override_mode)));
       info.append(element('p',(ov.agent_id?'仅针对 '+agentName(ov.agent_id):'针对全部助手')+(ov.reason?' · '+text(ov.reason):''),'meta'));
       append(row,info,button('清除例外',()=>clearOverride(ov.id),'danger'));
       ovList.append(row);
     }
   }
   const presets=Array.isArray(state.permission_presets)?state.permission_presets:[];
   for(const p of presets){
     const isBuiltIn=!!(p.builtin??p.built_in);
     const row=element('article','','item audit-row');
     const info=element('div');
     info.append(element('strong',p.name+(isBuiltIn?'（内置）':'')));
     info.append(element('p',(p.description||'')+' · 通道：'+((p.channels||[]).length?(p.channels||[]).map(channelLabel).join('、'):'仅本机')+' · 作用域：'+((p.scopes||[]).length?(p.scopes||[]).join(', '):'无外部作用域'),'meta'));
     row.append(info);
     if(!isBuiltIn)row.append(button('删除预设',()=>deletePreset(p.id),'danger'));
     presetList.append(row);
   }
 }
 function renderWebSync(){
   const cfg=state.web_sync||{enabled:false};
   const paused=!!state.kill_switch?.paused;
   const card=$('webSyncCard');
   card.classList.toggle('enabled',!!cfg.enabled);
   $('webSyncStatus').textContent=cfg.enabled
     ?'当前状态：已开启（仅导出明确授权「静态 Web 同步」通道的记录到本机目录，零外部云端上传）。'
     :'当前状态：关闭（默认）。开启后仅导出明确允许「静态 Web 同步」通道的记录到本机目录，绝不连接任何第三方云服务。';
   $('toggleWebSyncBtn').textContent=cfg.enabled?'关闭静态 Web 同步':'开启静态 Web 同步';
   $('toggleWebSyncBtn').className=cfg.enabled?'danger':'quiet';
   if(cfg.export_dir&&!$('webSyncDirInput').value)$('webSyncDirInput').value=cfg.export_dir;
   const detailParts=[];
   if(cfg.export_dir)detailParts.push('导出目录：'+cfg.export_dir);
   else detailParts.push('未填路径时默认导出到档案库旁的 web_sync_export 目录');
   if(cfg.last_export_at)detailParts.push('上次导出：'+stamp(cfg.last_export_at)+'（'+text(cfg.last_export_count||0)+' 条）');
   if(paused)detailParts.push('全局熔断中，已暂停导出');
   $('webSyncDetail').textContent=detailParts.join(' · ');
 }
 function renderGrants(){
   const list=$('grantList'),filterSel=$('grantAgentFilter');
   clearNode(list);
   if(!verified){empty(list,'状态待核对','请刷新后查看当前授权。');$('privacySummary').textContent='';return}
   const activeGrants=state.grants.filter(g=>g.active!==false);
   const priorFilter=filterSel.value||'all';
   clearNode(filterSel);
   const allOpt=element('option','全部助手');allOpt.value='all';filterSel.append(allOpt);
   const seen=new Map();
   for(const g of activeGrants)seen.set(String(g.agent_id),agentName(g.agent_id));
   for(const [aid,aname] of seen){const opt=element('option',aname);opt.value=aid;filterSel.append(opt)}
   filterSel.value=seen.has(priorFilter)?priorFilter:'all';

   const briefTotal=activeGrants.filter(g=>g.brief_slot).length;
   const activeNoteGrants=state.note_grants.filter(ng=>ng.active!==false).length;
   $('privacySummary').textContent='当前本机共 '+state.records.length+' 条原文记录；其中 '+activeGrants.length+' 条摘要对 '+seen.size+' 位助手开放（含 '+briefTotal+' 条进入启动简报），另有 '+activeNoteGrants+' 条跨助手手记交接。其余原文全部留在本地。';

   const grants=activeGrants.filter(g=>filterSel.value==='all'||String(g.agent_id)===filterSel.value);
   if(!grants.length){
     empty(list,filterSel.value==='all'?'没有开放的摘要':'该助手当前没有开放摘要','所有原始记录仍在本机，Agent 不会因此自动收到内容。');
     return;
   }
   for(const g of grants){
     const r=byId(state.records,g.record_id);
     const {box,head}=itemNode(label(r));
     const badges=element('div','','tag-group');
     badges.append(element('span','活动授权','tag'));
     badges.append(element('span',slotLabel(g.brief_slot),g.brief_slot?'tag':'tag inactive'));
     if(Array.isArray(g.channels)&&g.channels.length)badges.append(element('span',g.channels.map(channelLabel).join('/'),'tag inactive'));
     if(g.expires_at)badges.append(element('span','到期 '+stamp(g.expires_at),'tag warn'));
     head.append(badges);
     const meta=['接收助手：'+agentName(g.agent_id),g.citation_label?'出处标签：'+g.citation_label:'',g.share_time_bucket?'附带年月时间桶':''].filter(Boolean);
     box.append(element('p',meta.join(' · '),'meta'));
     addBody(box,g.excerpt);
     box.append(append(element('div','','actions'),button('撤回摘要',()=>revokeGrant(g.id),'danger')));
     list.append(box);
   }
 }
 function renderKillSwitch(){
   const paused=!!state.kill_switch?.paused;
   $('pauseBanner').hidden=!verified||!paused;
   $('killSwitchCard').classList.toggle('paused',paused);
   $('killSwitchStatus').textContent=paused
     ?'当前状态：已熔断（所有 Agent 简报、读取、检索、导入与手记操作均已暂停'+(state.kill_switch.updated_at?' · '+stamp(state.kill_switch.updated_at):'')+'）。'
     :'当前状态：正常（按每条显式摘要与手记交接授权放行）。';
   $('toggleKillSwitch').textContent=paused?'恢复已授权外部访问':'紧急暂停全部外部访问';
   $('toggleKillSwitch').className=paused?'primary':'danger';
 }
 function renderSnapshots(){
   const list=$('snapshotList');clearNode(list);
   if(!verified){empty(list,'状态待核对','尚未核对本机快照。');return}
   const snaps=Array.isArray(state.snapshots)?state.snapshots:[];
   const rt=state.runtime||{};
   const aidTag=rt.archive_id?' · 档案 ID '+text(rt.archive_id).slice(0,12)+'…':'';
   $('snapshotSummary').textContent='当前数据库架构 v'+text(rt.schema_version||8)+aidTag+' · 已保存 '+snaps.length+' 份本机快照（升级前自动留存；恢复须先停止续页窗口，且绝不会复活已撤销的令牌或授权）。';
   if(!snaps.length){
     empty(list,'还没有本机快照','大批量导入或升级前，点上方「立即创建快照」即可随时保存完整备份；软件升级架构前也会自动留存保护快照。');
     return;
   }
   for(const s of snaps){
     const row=element('article','','item audit-row');
     const info=element('div');
     const head=element('div','','tag-group');
     head.append(element('strong',s.id));
     head.append(element('span',snapshotReasonLabel(s.reason),s.reason==='pre-upgrade'?'tag warn':'tag'));
     if(s.exists===false)head.append(element('span','文件缺失','tag bad'));
     const vStatus=snapshotVerifyStatus.get(s.id);
     if(vStatus){
       head.append(element('span',vStatus.ok?'已通过校验':'校验异常',vStatus.ok?'tag ok':'tag bad'));
     }
     info.append(head);
     const counts=s.counts||{};
     const sizeKb=Math.max(1,Math.round((Number(s.size_bytes)||0)/1024));
     const meta=[
       stamp(s.created_at),
       '架构 v'+text(s.schema_version),
       sizeKb+' KB',
       '记录 '+text(counts.records||0)+' / 助手 '+text(counts.agents||0)+' / 授权 '+text(counts.grants||0)+' / 手记 '+text(counts.notes||0),
       s.sha256?'SHA-256 '+text(s.sha256).slice(0,12)+'…':''
     ].filter(Boolean);
     info.append(element('p',meta.join(' · '),'meta'));
     if(s.note)info.append(element('p','备注：'+text(s.note),'meta'));
     const btns=element('div','','inline-actions');
     btns.append(button('校验完整性',()=>verifyOneSnapshot(s.id)));
     btns.append(button('三步恢复向导',()=>openRestoreGuideDialog(s.id)));
     btns.append(button('复制回退命令',()=>copySnapshotRestoreCommand(s.id)));
     append(row,info,btns);
     list.append(row);
   }
 }
 function renderAudit(){
   const list=$('auditList');clearNode(list);
   if(!verified){empty(list,'状态待核对','尚未确认审计记录。');return}
   const filter=$('auditOutcomeFilter').value;
   const entries=state.audit.filter(e=>filter==='all'||(e.outcome&&e.outcome!=='ok'));
   if(!entries.length){empty(list,'尚无符合条件的审计操作','后续授权、简报、手记、规则、批量操作与熔断记录会出现在这里。');return}
   for(const entry of entries){
     const row=element('article','','item audit-row'),action=actionNames[entry.action]||text(entry.action);
     const detail=element('div');
     detail.append(element('strong',action||'操作'));
     const a=entry.agent_id==null?'':agentName(entry.agent_id);
     if(a)detail.append(element('p','助手：'+a,'meta'));
     if(entry.record_id!=null){const r=byId(state.records,entry.record_id);
       if(r)detail.append(element('p','记录：'+label(r),'meta'));
       else detail.append(element('p','对象 ID：'+text(entry.record_id),'meta'));
     }
     if(entry.outcome&&entry.outcome!=='ok')detail.append(element('p','结果：'+(outcomeNames[entry.outcome]||text(entry.outcome)),'meta'));
     append(row,detail,element('p',stamp(entry.at??entry.created_at??entry.ts??entry.timestamp??entry.time),'meta'));
     list.append(row);
   }
 }
 function render(){
   $('recordCount').textContent=String(state.records.length);
   $('agentCount').textContent=String(state.agents.filter(a=>!a.revoked).length);
   $('grantCount').textContent=String(state.grants.filter(g=>g.active!==false).length);
   $('noteCount').textContent=String(state.notes.filter(n=>n.status==='active').length);
   renderDesktopControls();renderOnboarding();renderFooter();renderKillSwitch();renderHomeActions();renderRecords();renderMemoriesView();renderNotes();renderAgents();renderScopedTokens();
   renderOptions();renderPrivacyOverview();renderBatchCenter();renderRulesAndPresets();renderGrants();renderWebSync();renderSnapshots();renderAudit();renderSettingsHealth();
   setBusy(busy);
 }
 function confirmAction(title,description,action){
   if(busy||!verified||!token||confirmResolve)return Promise.resolve(false);
   $('confirmHeading').textContent=title;$('confirmText').textContent=description;$('confirmSubmit').textContent=action;
   $('confirmDialog').showModal();$('confirmCancel').focus();
   return new Promise(resolve=>confirmResolve=resolve);
 }
 function resolveConfirm(result){
   const resolve=confirmResolve;confirmResolve=null;
   if($('confirmDialog').open)$('confirmDialog').close();
   $('confirmText').textContent='';$('confirmHeading').textContent='请确认';$('confirmSubmit').textContent='确认';
   resolve?.(result);
 }
 function openEdit(record){
   if(!verified||busy)return;
   editing={id:record.id,version:record.version};$('editFeedback').hidden=true;$('editFeedback').textContent='';
   $('editTitle').value=record.title||'';$('editBody').value=record.body||'';$('editTags').value=tagsOf(record).join('，');
   $('editOccurred').value=record.occurred_at||'';$('editKind').value=record.record_kind||'fact';
   $('editFolder').value=record.source_folder||'';
   $('editParticipants').value=Array.isArray(record.participants)?record.participants.join('，'):'';
   $('editReliability').value=record.source_reliability||'original';
   $('editChangeSummary').value='';
   $('editDialog').showModal();$('editTitle').focus();
 }
 function closeEdit(){
   editing=null;$('editRecord').reset();$('editFeedback').hidden=true;$('editFeedback').textContent='';if($('editDialog').open)$('editDialog').close();
 }
 function openAttributionDialog(record){
   if(!verified||busy)return;
   attributionTarget=record;
   $('attributionHeading').textContent='确认记录归属 · '+label(record);
   $('attributionMeta').textContent='当前来源可信度：'+reliabilityLabel(record.source_reliability||'unverified')+'。确认后将保留完整审计记录。';
   $('attrAlias').value=record.provenance?.source_actor_alias||'';
   $('attrParticipants').value=Array.isArray(record.participants)?record.participants.join('，'):'';
   $('attrReliability').value=record.source_reliability==='unverified'?'original':(record.source_reliability||'original');
   $('attributionDialog').showModal();$('attrAlias').focus();
 }
 function tomlStr(value){return JSON.stringify(text(value))}
 function buildConnectSnippet(platform,agent,mode){
   const origin=location.origin;
   const isCloudRemote=agent?.trust_zone==='cloud_remote';
   const rt=state.runtime||{};
   const py=rt.python_executable||'python';
   const srcRoot=rt.source_root||'';
   const mcpScript=rt.mcp_entry_script||'';
   const useSource=mode==='source'&&!!(srcRoot||mcpScript);
   const cmd=useSource?py:'python';
   const absArgs=useSource&&mcpScript?[mcpScript]:['-m','public_memory.mcp'];
   const srcPathNote=useSource?'已自动填入当前本机源码入口（不含明文令牌；请勿直接对外分享含本机目录的配置）。':'需先在对应 Python 环境执行 pip install -e . 后，方可从任意目录运行 -m public_memory.mcp。';

   if(platform==='codex'){
     const lines=[
       '[mcp_servers.recallleaf_memory]',
       'command = '+tomlStr(cmd),
       'args = ["-m", "public_memory.mcp"]',
     ];
     if(useSource&&srcRoot)lines.push('cwd = '+tomlStr(srcRoot));
     else if(useSource&&mcpScript)lines[2]='args = ['+tomlStr(mcpScript)+']';
     lines.push('env_vars = ["RECALLLEAF_API_URL", "RECALLLEAF_AGENT_TOKEN"]');
     return {
       hint:'写入 ~/.codex/config.toml，并在启动 Codex 前于终端设置 RECALLLEAF_API_URL 与 RECALLLEAF_AGENT_TOKEN（不含明文令牌；可在下方切换「连通自检命令」用 --probe 实测连通）。'+srcPathNote,
       code:lines.join('\n')
     };
   }
   if(platform==='antigravity'){
     if(isCloudRemote){
       return {
         hint:'Google Antigravity 远程云端网关配置（使用 serverUrl，令牌建议替换为下方「进阶」中签发的短时窄作用域令牌，不含明文令牌）。',
         code:JSON.stringify({mcpServers:{recallleaf:{serverUrl:'https://YOUR-GATEWAY-HOST/mcp',headers:{Authorization:'Bearer ${RECALLLEAF_SCOPED_OR_AGENT_TOKEN}'}}}},null,2)
       };
     }
     return {
       hint:'写入 Antigravity 的 mcp_config.json；采用'+((useSource&&mcpScript)?'绝对入口 public_memory/mcp.py（不依赖工作目录与 pip install）':'模块入口 -m public_memory.mcp')+'，令牌仅引用环境变量。'+srcPathNote,
       code:JSON.stringify({mcpServers:{recallleaf:{command:cmd,args:absArgs,env:{RECALLLEAF_API_URL:origin,RECALLLEAF_AGENT_TOKEN:'${RECALLLEAF_AGENT_TOKEN}'}}}},null,2)
     };
   }
   if(platform==='dsh'){
     return {
       hint:'DeepSeek Harness（Cordis）外部记忆 MCP 示例：由 Agent 按需调用 memory_brief / memory_search。'+srcPathNote,
       code:JSON.stringify({mcpServers:{recallleaf:{command:cmd,args:absArgs,env:{RECALLLEAF_API_URL:origin,RECALLLEAF_AGENT_TOKEN:'${RECALLLEAF_AGENT_TOKEN}'}}}},null,2)
     };
   }
   if(platform==='workbuddy'){
     const wbEntry={type:'stdio',command:cmd,args:absArgs,env:{RECALLLEAF_API_URL:origin,RECALLLEAF_AGENT_TOKEN:'${RECALLLEAF_AGENT_TOKEN}'}};
     if(useSource&&!mcpScript&&srcRoot)wbEntry.cwd=srcRoot;
     return {
       hint:'WorkBuddy 本地 stdio MCP 配置：'+((useSource&&mcpScript)?'直接使用绝对入口 public_memory/mcp.py（仅依赖 Python 标准库，不依赖 cwd 或 pip install）':'使用模块入口 -m public_memory.mcp（需先 pip install -e .）')+'，不含明文令牌；令牌请经本机环境变量或 WorkBuddy 本地用户凭据字段注入。',
       code:JSON.stringify({mcpServers:{recallleaf_memory:wbEntry}},null,2)
     };
   }
   if(platform==='env'){
     const installHint=srcRoot?'\n\n# 可选：若希望在任意目录直接使用 python -m public_memory.mcp（免填 cwd / 绝对脚本路径）\n'+py+' -m pip install -e '+tomlStr(srcRoot):'';
     const checkTarget=mcpScript?(py+' '+tomlStr(mcpScript)):(py+' -m public_memory.mcp');
     const probeHint='\n\n# 静态检查（仅校验本机回环地址与令牌格式，不发起网络请求）\n'+checkTarget+' --check\n\n# 实时连通探测（实际连往本机服务校验令牌与熔断状态，不打印明文令牌）\n'+checkTarget+' --probe';
     return {
       hint:'先在终端设置环境变量，再用 --probe 实测本机连通性与令牌有效状态，最后启动对应客户端（兼容 RECALLLEAF_* 与 MNEMOSYNE_* 前缀）。切勿将真实令牌写入仓库或可同步配置。',
       code:'# Windows PowerShell\n$env:RECALLLEAF_API_URL = "'+origin+'"\n$env:RECALLLEAF_AGENT_TOKEN = "<粘贴创建助手时的一次性令牌>"\n\n# macOS / Linux\nexport RECALLLEAF_API_URL="'+origin+'"\nexport RECALLLEAF_AGENT_TOKEN="<粘贴创建助手时的一次性令牌>"'+installHint+probeHint
     };
   }
   return {
     hint:'通用标准 stdio MCP 配置（不含明文令牌，完整宿主示例见仓库 adapters/ 目录）。'+srcPathNote,
     code:JSON.stringify({mcpServers:{recallleaf:{command:cmd,args:absArgs,env:{RECALLLEAF_API_URL:origin,RECALLLEAF_AGENT_TOKEN:'${RECALLLEAF_AGENT_TOKEN}'}}}},null,2)
   };
 }
 function updateConnectSnippet(){
   if(!connectAgent)return;
   const built=buildConnectSnippet($('connectPlatform').value,connectAgent,$('connectMode').value);
   $('connectHint').textContent=built.hint;
   $('connectSnippet').textContent=built.code;
 }
 function openConnectDialog(agent){
   if(!verified||busy)return;
   connectAgent=agent;
   const rt=state.runtime||{};
   const isSource=rt.install_mode==='source';
   $('connectHeading').textContent='连接配置向导 · '+agent.name;
   $('connectMeta').textContent='当前本机服务：'+location.origin+' · 运行方式：'+(isSource?'源码直接运行（已检测本机入口）':'已安装包模式')+' · 信任域：'+zoneLabel(agent.trust_zone)+' · 模板不含明文令牌';
   $('connectMode').value=isSource?'source':'installed';
   $('connectPlatform').value=agent.trust_zone==='cloud_remote'?'antigravity':'codex';
   updateConnectSnippet();
   $('connectDialog').showModal();
 }
 function renderPreviewSearch(data){
   const box=$('previewSearchResults');clearNode(box);
   const hits=data?.results||[];
   if(!hits.length){
     empty(box,'未命中该助手可见摘要','未授权记录、其他助手的摘要或已撤回/过期条目不会被此助手搜到。');
     return;
   }
   for(const it of hits){
     const card=element('article','','item');
     const meta=[slotLabel(it.brief_slot),it.citation?'出处：'+it.citation:'',it.time_bucket?'时间桶：'+it.time_bucket:'',it.kind?'性质：'+kindLabel(it.kind):''].filter(Boolean);
     card.append(element('p',meta.join(' · '),'meta'));
     addBody(card,it.excerpt);
     box.append(card);
   }
 }
 async function runPreviewSearchQuery(){
   if(!verified||busy||!token||!previewAgent)return;
   const q=$('previewSearchInput').value.trim();
   setBusy(true);showNotice('');
   try{
     const data=await api('/owner/search-preview?agent_id='+encodeURIComponent(previewAgent.id)+'&q='+encodeURIComponent(q)+'&limit=20');
     renderPreviewSearch(data);
   }catch(error){showNotice(error.message,true)}
   finally{setBusy(false)}
 }
 async function openBriefPreview(agent){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const [data,searchData]=await Promise.all([
       api('/owner/brief-preview?agent_id='+encodeURIComponent(agent.id)+'&max_chars=2400'),
       api('/owner/search-preview?agent_id='+encodeURIComponent(agent.id)+'&q=&limit=20')
     ]);
     previewAgent=agent;
     $('briefPreviewHeading').textContent='检查助手视角 · '+agent.name;
     const budget=data.budget||{};
     $('briefPreviewMeta').textContent='启动简报预算：'+text(budget.used_chars)+' / '+text(budget.max_chars)+(budget.truncated?'（已按预算截断）':'（未截断）')+' · 可检索摘要共 '+((searchData.results||[]).length)+' 条 · 信任域：'+zoneLabel(agent.trust_zone);
     const body=$('briefPreviewBody');clearNode(body);
     const sections=[['preferences','长期偏好与习惯'],['recent','近期重要动态'],['active','进行中事项']];
     let total=0;
     for(const [key,title] of sections){
       const items=data.sections?.[key]||[];
       total+=items.length;
       const card=element('article','','item');
       card.append(element('h3',title+'（'+items.length+' 条）'));
       if(!items.length)card.append(element('p','暂无条目。','meta'));
       else for(const it of items)card.append(element('p','• '+text(it.excerpt)+(it.citation?' ['+it.citation+']':''),'body'));
       body.append(card);
     }
     const hnotes=data.handoff_notes||[];
     total+=hnotes.length;
     const hcard=element('article','','item');
     hcard.append(element('h3','跨 Agent 交接手记（'+hnotes.length+' 条）'));
     if(!hnotes.length)hcard.append(element('p','暂无写入简报的交接手记。','meta'));
     else for(const n of hnotes)hcard.append(element('p','• ['+noteTypeLabel(n.note_type)+'] '+(n.author_agent?n.author_agent+'：':'')+text(n.excerpt),'body'));
     body.append(hcard);
     if(!total)body.append(element('p','当前该助手启动简报为空；它仅能通过按需检索访问下方列出的已授权摘要。','fine'));
     $('previewSearchInput').value='';
     renderPreviewSearch(searchData);
     $('briefPreviewDialog').showModal();
   }catch(error){showNotice(error.message,true)}
   finally{setBusy(false)}
 }
 function buildLineDiff(prevText,nextText){
   const a=text(prevText).split(/\r?\n/), b=text(nextText).split(/\r?\n/);
   const out=[];
   let i=0, j=0;
   while(i<a.length||j<b.length){
     if(i<a.length&&j<b.length&&a[i]===b[j]){i++;j++;continue}
     const nextAInB=i<a.length?b.indexOf(a[i],j):-1;
     const nextBInA=j<b.length?a.indexOf(b[j],i):-1;
     if(nextAInB!==-1&&(nextBInA===-1||nextAInB-j<=nextBInA-i)){
       while(j<nextAInB){out.push({kind:'add',line:b[j]});j++}
     }else if(nextBInA!==-1){
       while(i<nextBInA){out.push({kind:'del',line:a[i]});i++}
     }else{
       if(i<a.length){out.push({kind:'del',line:a[i]});i++}
       if(j<b.length){out.push({kind:'add',line:b[j]});j++}
     }
   }
   return out;
 }
 async function openRecordRevisions(record){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const data=await api('/owner/records/revisions?record_id='+encodeURIComponent(record.id));
     $('recordRevisionsHeading').textContent='记录修订历史 · '+label(record);
     const revs=data.revisions||[];
     const histCount=revs.filter(r=>!r.is_current).length;
     $('recordRevisionsMeta').textContent='当前版本 v'+text(data.current_version||record.version)+' · 已保存 '+histCount+' 个历史快照（非破坏性更新，历史版本永不丢失）。';
     const body=$('recordRevisionsBody');clearNode(body);
     if(!histCount){
       empty(body,'暂无历史快照','首次编辑保存后，修订前的内容会自动归档到这里。');
     }else{
       const chain=revs.slice().sort((x,y)=>(Number(x.version)||0)-(Number(y.version)||0));
       for(let idx=chain.length-1;idx>=0;idx--){
         const rev=chain[idx],prev=idx>0?chain[idx-1]:null;
         const isCurr=!!rev.is_current;
         const summary=rev.edit_reason||rev.change_summary||(isCurr?'当前生效版本':'');
         const card=element('article','','item');
         card.append(element('h3','v'+text(rev.version)+(isCurr?'（当前生效）':'')+' · '+text(rev.title)));
         card.append(element('p',stamp(rev.edited_at)+(summary?' · 说明：'+text(summary):''),'meta'));
         if(prev){
           const diffs=buildLineDiff(prev.body,rev.body);
           const diffWrap=element('div','','diff-box');
           diffWrap.append(element('strong','相对 v'+text(prev.version)+' 的正文变化'));
           if(!diffs.length)diffWrap.append(element('p','正文无逐行变化。','meta'));
           else for(const d of diffs.slice(0,40))diffWrap.append(element('div',(d.kind==='add'?'+ ':'- ')+d.line,'diff-line '+(d.kind==='add'?'diff-add':'diff-del')));
           card.append(diffWrap);
         }
         addBody(card,rev.body);
         body.append(card);
       }
     }
     $('recordRevisionsDialog').showModal();
   }catch(error){showNotice(error.message,true)}
   finally{setBusy(false)}
 }
 async function openNoteRevisions(note){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const data=await api('/owner/notes/revisions?note_id='+encodeURIComponent(note.id));
     $('revisionsHeading').textContent='手记修订历史 · '+note.title;
     const body=$('revisionsBody');clearNode(body);
     const revs=data.revisions||[];
     if(!revs.length)empty(body,'无历史修订','当前仅有一版。');
     else{
       const ordered=revs.slice().sort((x,y)=>(Number(x.version)||0)-(Number(y.version)||0));
       const prevByVer=new Map();
       for(let k=1;k<ordered.length;k++)prevByVer.set(ordered[k].version,ordered[k-1]);
       for(const rev of revs){
         const card=element('article','','item');
         card.append(element('h3','v'+text(rev.version)+' · '+noteTypeLabel(rev.note_type)+' · '+noteStatusLabel(rev.status)));
         card.append(element('p',stamp(rev.edited_at)+' · 标题：'+text(rev.title),'meta'));
         const prev=prevByVer.get(rev.version);
         if(prev){
           const diffs=buildLineDiff(prev.body,rev.body);
           const diffWrap=element('div','','diff-box');
           const changes=[];
           if(prev.title!==rev.title)changes.push('标题变更：'+text(prev.title)+' → '+text(rev.title));
           if(prev.note_type!==rev.note_type)changes.push('类型变更：'+noteTypeLabel(prev.note_type)+' → '+noteTypeLabel(rev.note_type));
           if(prev.status!==rev.status)changes.push('状态变更：'+noteStatusLabel(prev.status)+' → '+noteStatusLabel(rev.status));
           diffWrap.append(element('strong','相对 v'+text(prev.version)+' 的变更'+(changes.length?'（'+changes.join('；')+'）':'')));
           if(!diffs.length&&!changes.length){
             diffWrap.append(element('p','正文无逐行变化。','meta'));
           }else{
             for(const d of diffs.slice(0,40)){
               diffWrap.append(element('div',(d.kind==='add'?'+ ':'- ')+d.line,'diff-line '+(d.kind==='add'?'diff-add':'diff-del')));
             }
             if(diffs.length>40)diffWrap.append(element('p','……其余 '+(diffs.length-40)+' 处行差异已折叠','meta'));
           }
           card.append(diffWrap);
         }
         addBody(card,rev.body);
         body.append(card);
       }
     }
     $('revisionsDialog').showModal();
   }catch(error){showNotice(error.message,true)}
   finally{setBusy(false)}
 }
 function sourceDescriptorLabel(src,showUnset=false){
   if(!src)return '未注明来源';
   const parts=[src.source_name?neutralName(src.source_name):'未注明来源'];
   if(src.source_type)parts.push(src.source_type);
   if(src.source_channel)parts.push('渠道 '+text(src.source_channel));
   else if(showUnset)parts.push('未标渠道');
   if(src.source_conversation_ref)parts.push('会话 '+text(src.source_conversation_ref));
   else if(showUnset)parts.push('未标会话引用');
   return parts.join(' · ');
 }
 async function saveThreadBookmark(threadKey,recordId,activeSource){
   if(!verified||busy||!token)return;
   const src=activeSource||{};
   await mutate('/owner/threads/bookmark',{
     thread_key:threadKey,last_record_id:recordId,
     source_name:src.source_name||'',source_type:src.source_type||'',
     source_channel:src.source_channel||'',source_conversation_ref:src.source_conversation_ref||''
   },'已保存连续阅读书签，下次打开将提示上次读到的位置。');
 }
 function isThreadPinned(threadKey){
   const list=Array.isArray(state.ui_preferences?.reading_bookmarks)?state.ui_preferences.reading_bookmarks:[];
   return list.some(b=>b.thread_key===threadKey);
 }
 function updateThreadPinButton(){
   const btn=$('threadPinBookmark');
   if(!btn||!threadReaderContext)return;
   const pinned=isThreadPinned(threadReaderContext.threadKey);
   btn.textContent=pinned?'已固定在书签栏（取消）':'固定到书签栏';
 }
 async function toggleThreadPinBookmark(){
   if(!threadReaderContext||!verified||busy||!token)return;
   const key=threadReaderContext.threadKey;
   const cur=Array.isArray(state.ui_preferences?.reading_bookmarks)?state.ui_preferences.reading_bookmarks.slice():[];
   const exists=cur.some(b=>b.thread_key===key);
   const next=exists
     ?cur.filter(b=>b.thread_key!==key)
     :[{thread_key:key,label:threadReaderContext.displayTitle||key,source_filter:threadReaderContext.activeSource||threadReaderContext.sourceFilter||null},...cur].slice(0,12);
   await savePinnedBookmarks(next,exists?'已取消固定此长档案书签。':'已将此长档案固定到「人生档案」顶部书签栏。');
   updateThreadPinButton();
 }
 function renderThreadReaderBody(){
   if(!threadReaderContext)return;
   const {threadKey,sourceFilter,data,serverQuery}=threadReaderContext;
   const records=data.records||[], gaps=data.gaps||[], conflicts=data.conflicts||[], allSources=data.all_sources||[];
   const body=$('threadBody'),toc=$('threadToc'),stat=$('threadMatchStat');
   clearNode(body);
   if(toc){clearNode(toc);toc.hidden=true}
   const showUnset=allSources.length>1;
   if(allSources.length>1){
     const bar=element('div','','inline-actions');
     bar.append(element('span','同分组存在多个来源，仅按单来源独立浏览：','meta'));
     for(const src of allSources){
       const active=data.active_source&&data.active_source.source_name===src.source_name&&data.active_source.source_type===src.source_type&&(data.active_source.source_channel||'')===(src.source_channel||'')&&(data.active_source.source_conversation_ref||'')===(src.source_conversation_ref||'');
       bar.append(button(sourceDescriptorLabel(src,showUnset)+'（'+text(src.record_count)+'）',()=>openThreadDialog(threadKey,src,0,serverQuery||'',false),active?'primary':'quiet'));
     }
     body.append(bar);
   }
   if(data.cross_source_conflict){
     if(stat)stat.textContent='';
     body.append(element('div','⚠ 跨来源隔离保护：同一 thread_key 命中多个独立来源，系统不会把不同平台/会话的记录混拼为一条时间序列。请点击上方具体来源分别回望。','gap-card'));
     return;
   }
   const inputVal=$('threadLocalSearch')?.value||'';
   const localTerms=parseSearchTerms(inputVal);
   const sameAsServer=!!serverQuery&&inputVal.trim().toLocaleLowerCase()===serverQuery.trim().toLocaleLowerCase();
   const visibleRecords=(localTerms.length&&!sameAsServer)?records.filter(r=>{
     const hay=[r.title,r.body,r.occurred_at,r.provenance?.source_actor_alias].map(text).join('\n').toLocaleLowerCase();
     return localTerms.every(t=>hay.includes(t));
   }):records;
   const highlightTerms=localTerms.length?localTerms:parseSearchTerms(serverQuery||'');
   if(stat){
     if(serverQuery){
       const matchedTotal=Number(data.matched_count??records.length);
       stat.textContent=sameAsServer
         ?('全会话命中 '+matchedTotal+' 段（本页 '+visibleRecords.length+' 段）')
         :('全会话命中 '+matchedTotal+' 段 · 本页再筛出 '+visibleRecords.length+' 段');
     }else{
       stat.textContent=localTerms.length?('本页命中 '+visibleRecords.length+' / '+records.length+' 段（按回车搜全会话）'):('本页共 '+records.length+' 段');
     }
   }
   if(data.bookmark?.last_record_id){
     const bm=byId(state.records,data.bookmark.last_record_id);
     body.append(element('div','上次阅读书签：'+(bm?label(bm):data.bookmark.last_record_id)+'（保存于 '+stamp(data.bookmark.updated_at)+'）','bookmark-banner'));
   }
   for(const c of conflicts)body.append(element('div','⚠ 同源冲突：'+text(c.note||c.kind),'gap-card'));
   const gapsBefore=new Map();
   for(const g of gaps){
     if(!gapsBefore.has(g.before_record_id))gapsBefore.set(g.before_record_id,[]);
     gapsBefore.get(g.before_record_id).push(g);
   }
   if(!visibleRecords.length){
     empty(body,(localTerms.length||serverQuery)?'没有匹配段落':'该分组下暂无记录',serverQuery?'点击「清除全会话搜索」返回完整连续会话。':localTerms.length?'按回车可搜索整条长会话，或清空筛选词查看本页全部段落。':'可能已被删除、更改分组键或与所选来源不匹配。');
     return;
   }
   const useToc=toc&&visibleRecords.length>=2;
   if(useToc){toc.hidden=false;toc.append(element('strong','本页目录（'+visibleRecords.length+'）'))}
   visibleRecords.forEach((r,idx)=>{
     const gs=gapsBefore.get(r.id)||[];
     for(const g of gs){
       const labelText=g.kind==='sequence_gap'
         ?'⚠ 连续性缺口：缺失序号 #'+text(g.expected_from)+(g.expected_to>g.expected_from?'–#'+text(g.expected_to):'')+(g.note?'（'+text(g.note)+'）':'')
         :'⚠ '+continuityStateLabel(g.kind)+(g.note?'：'+text(g.note):'');
       body.append(element('div',labelText,'gap-card'));
     }
     const card=element('article','','item');
     const anchorId='thread-seg-'+idx;
     card.id=anchorId;
     const seqTag=r.continuity?.sequence_no!=null?'#'+text(r.continuity.sequence_no)+' · ':'';
     const isBookmarked=data.bookmark?.last_record_id===r.id;
     if(isBookmarked)card.classList.add('bookmarked');
     const h3=document.createElement('h3');
     appendHighlightedText(h3,seqTag+label(r)+(isBookmarked?' [上次读到这里]':''),highlightTerms);
     card.append(h3);
     const metaParts=[r.occurred_at?'发生于 '+text(r.occurred_at):'',kindLabel(r.record_kind),r.provenance?.source_actor_alias?'角色 '+text(r.provenance.source_actor_alias):''].filter(Boolean);
     card.append(element('p',metaParts.join(' · '),'meta'));
     addBody(card,r.body,false,highlightTerms);
     const rowBtns=element('div','','actions');
     rowBtns.append(button('书签标记到此处',()=>saveThreadBookmark(threadKey,r.id,data.active_source||sourceFilter)));
     if(r.evidence||r.attachment)rowBtns.append(button('核验原件',()=>{closeThreadDialog();openEvidenceVerify(r)}));
     rowBtns.append(button('去授权摘要',()=>{closeThreadDialog();startGrantForRecord(r)}));
     card.append(rowBtns);
     body.append(card);
     if(useToc){
       const jump=element('button',(seqTag||((idx+1)+'. '))+label(r),isBookmarked?'is-bm':'');
       jump.type='button';
       jump.title=seqTag+label(r);
       jump.addEventListener('click',()=>{card.scrollIntoView({behavior:'smooth',block:'start'})});
       toc.append(jump);
     }
   });
 }
 async function openThreadDialog(threadKey,sourceFilter=null,offset=0,serverQuery='',jumpToBookmark=false){
   if(!verified||busy||!token||!threadKey)return;
   setBusy(true);showNotice('');
   try{
     const limit=20;
     const cleanQ=text(serverQuery).trim();
     const params=['thread_key='+encodeURIComponent(threadKey),'offset='+encodeURIComponent(String(offset)),'limit='+encodeURIComponent(String(limit))];
     if(cleanQ)params.push('q='+encodeURIComponent(cleanQ));
     if(jumpToBookmark&&!cleanQ)params.push('jump_to_bookmark=1');
     if(sourceFilter&&typeof sourceFilter==='object'){
       params.push('source_name='+encodeURIComponent(sourceFilter.source_name||''));
       params.push('source_type='+encodeURIComponent(sourceFilter.source_type||''));
       params.push('source_channel='+encodeURIComponent(sourceFilter.source_channel||''));
       params.push('source_conversation_ref='+encodeURIComponent(sourceFilter.source_conversation_ref||''));
     }
     const data=await api('/owner/thread?'+params.join('&'));
     const records=data.records||[], gaps=data.gaps||[], conflicts=data.conflicts||[];
     const effectiveOffset=Number(data.offset??offset);
     const totalInSource=Number(data.total_in_source??data.total_records??records.length);
     const pagedTotal=Number(data.matched_count??totalInSource);
     threadPagerState={threadKey,sourceFilter:data.active_source||sourceFilter,offset:effectiveOffset,limit,query:cleanQ};
     const displayTitle=(records[0]?.title||text(data.thread_key||threadKey)).slice(0,40);
     threadReaderContext={threadKey:data.thread_key||threadKey,sourceFilter,activeSource:data.active_source||sourceFilter,data,displayTitle,serverQuery:cleanQ};
     $('threadHeading').textContent='连续会话回望 · '+text(data.thread_key||threadKey);
     if($('threadLocalSearch'))$('threadLocalSearch').value=cleanQ;
     if($('threadClearSearchBtn'))$('threadClearSearchBtn').hidden=!cleanQ;
     applyReaderFontSize(readerFontSize);
     updateThreadPinButton();
     const pager=$('threadPagerTop');
     clearNode(pager);pager.hidden=true;
     if(data.cross_source_conflict){
       $('threadMeta').textContent='检测到跨来源同名分组（共 '+(data.sources||[]).length+' 个来源，合计 '+text(data.total_records||0)+' 条记录），已拒绝合并串档；请选择上方单一来源查看。';
     }else{
       const srcNote=data.active_source?' · 当前来源：'+sourceDescriptorLabel(data.active_source):'';
       const conflictNote=conflicts.length?' · ⚠ '+conflicts.length+' 处同源冲突':'';
       const rangeTxt=records.length?('第 '+(effectiveOffset+1)+'–'+(effectiveOffset+records.length)+' 段'):'0 段';
       const countPrefix=cleanQ
         ?('全会话搜索「'+cleanQ+'」命中 '+pagedTotal+' / '+totalInSource+' 条（当前显示'+rangeTxt+'）')
         :('共 '+totalInSource+' 条记录（当前显示'+rangeTxt+'）');
       $('threadMeta').textContent=countPrefix+srcNote+(gaps.length?' · 检测到 '+gaps.length+' 处连续性缺口或节选标记':' · 连续序列完整')+conflictNote+'（仅本机机主可见，不自动开放给 Agent）';
       if(pagedTotal>limit){
         pager.hidden=false;
         pager.append(element('span','长会话分页：第 '+(Math.floor(effectiveOffset/limit)+1)+' / '+Math.ceil(pagedTotal/limit)+' 页','meta'));
         const pBtns=element('div','','inline-actions');
         const prevB=button('上一页',()=>openThreadDialog(threadKey,data.active_source||sourceFilter,Math.max(0,effectiveOffset-limit),cleanQ,false));
         prevB.disabled=effectiveOffset<=0;
         const nextB=button('下一页',()=>openThreadDialog(threadKey,data.active_source||sourceFilter,effectiveOffset+limit,cleanQ,false));
         nextB.disabled=effectiveOffset+limit>=pagedTotal;
         pBtns.append(prevB,nextB);pager.append(pBtns);
       }
     }
     renderThreadReaderBody();
     if(!$('threadDialog').open)$('threadDialog').showModal();
     if(jumpToBookmark){
       const bmCard=$('threadBody')?.querySelector('.item.bookmarked');
       if(bmCard)bmCard.scrollIntoView({behavior:'smooth',block:'start'});
     }
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function openEvidenceVerify(record){
   if(!verified||busy||!token||!record)return;
   setBusy(true);showNotice('');
   try{
     evidenceRecord=record;
     const res=await api('/owner/evidence/verify',{record_id:record.id});
     $('evidenceHeading').textContent='原件与出处核验 · '+label(record);
     const statusMap={
       verified:'完全核验一致（原件字节、版本锚定、引句与定位均已验证通过）',
       verified_unpinned_version:'当前原件字节、引句与定位均通过，但尚未锚定原件版本哈希（建议点击下方一键锚定）',
       bytes_only_verified:'仅原件字节 SHA-256 一致（引句或定位无法自动核验，未标注为完全核验）',
       original_missing:'未找到对应本机原件附件',
       hash_mismatch:'警告：原件 SHA-256 与最初锚定版本不一致（原件已被替换或修改）',
       quote_mismatch:'原件 SHA-256 一致，但原文引句未在 UTF-8 原件中精确命中',
       locator_mismatch:'警告：原件 SHA-256 一致，但出处定位越界或与引句所在区间不符',
       no_evidence:'该记录尚未绑定原件附件或出处证据字段'
     };
     const axisMap={
       verified:'通过',
       pinned_match:'已锚定且一致',
       own_attachment:'本记录自有原件（天然绑定）',
       unpinned_legacy:'未锚定历史版本（仅按原件 ID 关联）',
       unpinned:'未锚定历史版本',
       pinned_mismatch:'版本漂移（原件内容已与锚定哈希不一致）',
       version_drift:'版本漂移（原件已变更）',
       pinned_missing:'已锚定但原件文件缺失',
       unpinned_missing:'未锚定且原件文件缺失',
       not_applicable:'不适用',
       not_provided:'未登记',
       not_checked:'未检查',
       missing:'缺失',
       hash_mismatch:'哈希不一致',
       mismatch:'不匹配',
       unverifiable_binary:'非 UTF-8 二进制原件，无法核验引句/文本定位',
       unverifiable_format:'自定义/未识别定位格式，仅做登记未自动验证'
     };
     const resolvedMap={
       own_attachment:'本记录自有附件',
       original_record_id:'同库原件记录 ID 绑定',
       sha256_portable:'跨库可迁移 SHA-256 精确匹配'
     };
     $('evidenceMeta').textContent=statusMap[res.status]||text(res.status);
     const body=$('evidenceBody');clearNode(body);
     const addRow=(k,v,isCode=false)=>{
       if(v==null||v==='')return;
       const p=element('p');
       p.append(element('strong',k+'：'));
       p.append(isCode?element('code',text(v)):document.createTextNode(text(v)));
       body.append(p);
     };
     addRow('综合结论',res.status);
     addRow('三轴核验','字节：'+(axisMap[res.bytes_status]||text(res.bytes_status))+' ｜ 引句：'+(axisMap[res.quote_status]||text(res.quote_status))+' ｜ 定位：'+(axisMap[res.locator_status]||text(res.locator_status)));
     if(res.version_binding_status||res.current_bytes_status){
       addRow('版本锚定（第 4 轴）','当前原件字节：'+(axisMap[res.current_bytes_status]||text(res.current_bytes_status||'—'))+' ｜ 版本锚定：'+(axisMap[res.version_binding_status]||text(res.version_binding_status||'—')));
     }
     if(res.resolved_by)addRow('原件解析方式',resolvedMap[res.resolved_by]||text(res.resolved_by));
     addRow('原件文件',res.original_filename?neutralName(res.original_filename)+'（'+text(res.original_size)+' 字节）':'未找到');
     addRow('原件记录 ID',res.original_record_id,true);
     if(res.original_record_version_expected!=null||res.original_record_version_current!=null){
       addRow('原件版本对照','锚定版本 v'+text(res.original_record_version_expected??'未锚定')+' ／ 当前原件 v'+text(res.original_record_version_current??'—'));
     }
     addRow('预期 SHA-256',res.sha256_expected,true);
     addRow('实算 SHA-256',res.sha256_computed,true);
     if(res.locator)addRow('出处定位',res.locator+(res.locator_detail?'（'+text(res.locator_detail)+'）':''));
     if(res.source_quote){
       addRow('引句核对',axisMap[res.quote_status]||text(res.quote_status));
       addRow('登记引句',res.source_quote);
     }
     const isUnpinned=res.version_binding_status==='unpinned_legacy'||res.version_binding_status==='unpinned';
     $('pinEvidenceBtn').hidden=!(isUnpinned&&res.original_record_id);
     $('evidenceDialog').showModal();
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function pinCurrentEvidence(){
   if(!evidenceRecord||busy||!verified)return;
   const target=evidenceRecord;
   const ok=await mutate('/owner/evidence/pin',{record_id:target.id},'已将当前原件 SHA-256 与版本号锚定到此记录。');
   if(ok){
     closeEvidenceDialog();
     const refreshed=byId(state.records,target.id);
     if(refreshed)openEvidenceVerify(refreshed);
   }
 }
 function selectNoteForHandoff(note){
   selectView('bridge',{bridgeTab:'notes'});
   $('noteGrantNote').value=note.id;
   chosenNote={id:note.id,version:note.version,author_agent_id:note.author_agent_id};
   refreshNoteReaderOptions();
   $('noteGrantInfo').textContent='已锁定手记版本 v'+text(note.version)+'，修改或归档手记将自动使此交接失效。';
   $('createNoteGrant').scrollIntoView({behavior:'smooth',block:'start'});
   $('noteGrantExcerpt').focus();
   setBusy(busy);
 }
 async function toggleNoteStatus(note,nextStatus){
   if(!verified||busy)return;
   const archiving=nextStatus==='archived';
   const msg=archiving
     ?'归档「'+note.title+'」后，该手记不再参与活跃列表，其现有的跨 Agent 交接授权也将自动失效；你随时可以恢复生效。'
     :'恢复「'+note.title+'」为生效中状态，恢复后不会自动重建旧的跨 Agent 交接授权。';
   if(await confirmAction(archiving?'归档这条手记？':'恢复手记为生效中？',msg,archiving?'确认归档':'确认恢复')){
     await mutate('/owner/notes/status',{id:note.id,status:nextStatus},archiving?'手记已归档，旧版交接授权已自动失效。':'手记已恢复生效。');
   }
 }
 async function confirmRecordReview(id){
   await mutate('/owner/records/review',{id,status:'confirmed'},'记录已确认为已核对状态。');
 }
 function formatBatchReviewResult(res,prefix){
   const updated=res?.updated||0;
   const parts=[prefix+' '+updated+' 条记录（仍默认私密）'];
   if(res?.already_matching)parts.push('原本已一致 '+res.already_matching+' 条');
   if(Array.isArray(res?.stale_ids)&&res.stale_ids.length)parts.push('已变更跳过 '+res.stale_ids.length+' 条（请复核最新内容）');
   if(Array.isArray(res?.unreviewed_ids)&&res.unreviewed_ids.length)parts.push('新增未复核保留 '+res.unreviewed_ids.length+' 条（未自动纳入）');
   if(Array.isArray(res?.missing_ids)&&res.missing_ids.length)parts.push('已不存在 '+res.missing_ids.length+' 条');
   return parts.join('；')+'。';
 }
 async function confirmBatchReview(batchId,rows){
   const items=Array.isArray(rows)?rows:[];
   if(!items.length)return;
   const ids=items.map(r=>r.id);
   const expected_versions={};
   for(const r of items)expected_versions[r.id]=r.version;
   if(await confirmAction('一键确认采纳整批导入？','仅将当前看到的 '+ids.length+' 条待核对记录标记为已核对（携带精确记录 ID 与版本号校验，后续新增或已变更记录不会被自动纳入）。不会自动向任何 Agent 开放摘要授权。','确认采纳本批')){
     await mutate('/owner/records/review-batch',{record_ids:ids,status:'confirmed',expected_versions},res=>formatBatchReviewResult(res,'已批量确认采纳'),()=>{
       if(activeBatchFilter===batchId)activeBatchFilter=null;
     });
   }
 }
 async function confirmRecordIdsReview(rows){
   const items=Array.isArray(rows)?rows:[];
   if(!items.length)return;
   const ids=items.map(r=>r.id);
   const expected_versions={};
   for(const r of items)expected_versions[r.id]=r.version;
   if(await confirmAction('批量确认这组待核对记录？','仅将当前选定的 '+ids.length+' 条记录标记为已核对（携带精确记录 ID 与版本号校验）。不会自动开放摘要授权。','确认采纳')){
     await mutate('/owner/records/review-batch',{record_ids:ids,status:'confirmed',expected_versions},res=>formatBatchReviewResult(res,'已批量确认采纳'));
   }
 }
 async function confirmAllPendingReview(){
   const pendingRows=state.records.filter(r=>r.review_status==='pending_review');
   if(!pendingRows.length)return;
   const ids=pendingRows.map(r=>r.id);
   const expected_versions={};
   for(const r of pendingRows)expected_versions[r.id]=r.version;
   if(await confirmAction('确认采纳当前待核对记录？','仅将此时页面已列出的 '+ids.length+' 条待核对记录标记为已核对（携带精确记录 ID 与版本号校验；确认期间新到达的待核对记录不会被自动纳入）。不会自动授予任何 Agent 访问权限。','确认采纳这 '+ids.length+' 条')){
     await mutate('/owner/records/review-batch',{record_ids:ids,status:'confirmed',expected_versions},res=>formatBatchReviewResult(res,'已批量确认采纳'),()=>{
       activeBatchFilter=null;
     });
   }
 }
 async function copySnapshotRestoreCommand(snapId){
   if(!verified||busy||!token||!snapId)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/snapshots/restore-command?id='+encodeURIComponent(snapId));
     await copyText(res.command,'已复制指向当前实际数据文件与档案 ID 的离线回退命令。'+(res.warning||''));
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function openRestoreGuideDialog(snapId){
   if(!verified||busy||!token||!snapId)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/snapshots/restore-command?id='+encodeURIComponent(snapId));
     currentRestoreSnapId=snapId;
     restoreGuideCommand=text(res.command);
     $('restoreGuideHeading').textContent='三步安全恢复快照 · '+text(snapId);
     $('restoreGuideMeta').textContent='目标档案库：'+text(res.data_path||'当前本机数据库')+' · 档案 ID '+text(res.archive_id||'').slice(0,12)+'…';
     const stepsEl=$('restoreGuideSteps');clearNode(stepsEl);
     const stepItems=Array.isArray(res.steps)&&res.steps.length?res.steps:[
       '先在运行续页的终端窗口输入 q 回车（或按 Ctrl+C），确保所有续页服务窗口已关闭。',
       '打开系统终端（PowerShell / 终端），粘贴并运行下方恢复命令。',
       '看到恢复成功提示后，重新双击 Start-RecallLeaf.cmd 或运行续页即可继续使用。'
     ];
     const stepTitles=['① 先关闭续页窗口','② 选择并执行恢复','③ 重新启动续页'];
     stepItems.forEach((desc,idx)=>{
       const li=element('li');
       li.append(element('strong',stepTitles[idx]||('第 '+(idx+1)+' 步')),element('span',desc));
       stepsEl.append(li);
     });
     $('restoreGuideCmd').textContent=restoreGuideCommand;
     if($('launchDesktopRestoreBtn')){
       $('launchDesktopRestoreBtn').hidden=!(state.desktop?.active&&state.desktop?.restore_wizard_available);
     }
     $('restoreGuideDialog').showModal();
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function clearDemoArchive(){
   if(!verified||busy||!token)return;
   if(await confirmAction('清空「青杉手账」虚构演示样本？','只会删除带有「演示样本」标签的虚构体验记录，绝不会影响你亲自写下或导入的任何真实记录。','确认清空样本')){
     await mutate('/owner/demo/clear',{},res=>res?.cleared?('已安全清空 '+text(res.cleared)+' 条虚构演示样本，你的个人记录完好保留。'):'当前没有需要清空的演示样本。');
   }
 }
 async function createManualSnapshot(){
   const note=$('snapshotNoteInput').value.trim();
   await mutate('/owner/snapshots/create',{note},res=>'已创建本机快照 '+(res?.id||'')+'（SHA-256 已校验）。',()=>{
     $('snapshotNoteInput').value='';
   });
 }
 async function verifyOneSnapshot(snapId){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/snapshots/verify',{id:snapId});
     snapshotVerifyStatus.set(snapId,{ok:!!res.ok,schema_version:res.schema_version,error:res.error||null});
     if(res.ok){
       showNotice('快照 '+snapId+' 校验通过：SHA-256 与 SQLite integrity_check 一致（架构 v'+text(res.schema_version)+'）。');
     }else{
       showNotice('快照 '+snapId+' 校验异常：'+text(res.error||'完整性不通过'),true);
     }
     try{await load()}catch{}
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 function clearHandoffPreview(){
   handoffPreview=null;
   const box=$('handoffPreviewBox');if(box){clearNode(box);box.hidden=true}
 }
 async function previewAgentHandoff(){
   const src=$('handoffSourceAgent')?.value,dst=$('handoffTargetAgent')?.value;
   const includeNotes=!!$('handoffIncludeNotes')?.checked;
   if(!verified||busy||!token||!src||!dst||src===dst){
     showNotice('请先选择两位不同的助手（旧助手与目标新助手）。',true);return;
   }
   clearHandoffPreview();setBusy(true);showNotice('');
   try{
     const res=await api('/owner/agents/handoff-grants',{source_agent_id:src,target_agent_id:dst,include_notes:includeNotes,dry_run:true});
     if(src!==$('handoffSourceAgent').value||dst!==$('handoffTargetAgent').value||includeNotes!==!!$('handoffIncludeNotes')?.checked)return;
     const grantCount=Number(res.created_count||0);
     const noteCount=Number(res.notes_created_count||0);
     const totalCount=grantCount+noteCount;
     handoffPreview={src,dst,includeNotes,preview_id:res.preview_id,count:grantCount,noteCount,totalCount};
     const box=$('handoffPreviewBox');
     if(box){
       clearNode(box);box.hidden=false;
       const summaryParts=['拟新增摘要 '+text(grantCount)+' 条（跳过 '+text(res.skipped_count||0)+' 条）'];
       if(includeNotes)summaryParts.push('拟新增交接手记 '+text(noteCount)+' 条（跳过 '+text(res.notes_skipped_count||0)+' 条）');
       box.append(element('strong','可交接范围预览：'+summaryParts.join('；')));
       const items=Array.isArray(res.items)?res.items:[];
       if(items.length){
         const ul=element('ul');
         for(const it of items){
           const li=element('li');
           const st=it.status==='would_create'?'可交接':'跳过（'+text(it.reason||'不适用')+'）';
           li.append(element('strong',text(it.title||it.record_id)+' · '+st));
           if(it.status==='would_create'){
             li.append(element('p',text(it.excerpt),'body'));
             li.append(element('p','有效期：'+(it.expires_at?stamp(it.expires_at):'原授权无自动过期时间')+(it.brief_slot?' · 启动简报：'+slotLabel(it.brief_slot):' · 按需检索摘要'),'fine'));
           }
           ul.append(li);
         }
         box.append(ul);
       }else{
         box.append(element('p','源助手当前没有可交接的有效摘要授权。','fine'));
       }
       const noteItems=Array.isArray(res.note_items)?res.note_items:[];
       if(includeNotes){
         box.append(element('strong','跨 Agent 交接手记预览：'));
         if(noteItems.length){
           const nul=element('ul');
           for(const ni of noteItems){
             const li=element('li');
             const st=ni.status==='would_create'?'可交接':'跳过（'+text(ni.reason||'不适用')+'）';
             li.append(element('strong','['+noteTypeLabel(ni.note_type)+'] '+text(ni.title||ni.note_id)+'（v'+text(ni.note_version)+'） · '+st));
             if(ni.status==='would_create'){
               li.append(element('p',text(ni.excerpt),'body'));
               li.append(element('p',(ni.include_in_brief?'写入目标启动简报':'按需交接')+(ni.expires_at?' · 到期 '+stamp(ni.expires_at):' · 按手记版本锁定'),'fine'));
             }
             nul.append(li);
           }
           box.append(nul);
         }else{
           box.append(element('p','源助手当前没有可交接的有效手记或「交接备忘」。','fine'));
         }
       }
     }
     showNotice('已完成交接预览：可为新助手新增 '+text(grantCount)+' 条摘要'+(includeNotes?('、'+text(noteCount)+' 条交接手记'):'')+'（绝不复制旧令牌）。');
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function applyAgentHandoff(){
   const src=$('handoffSourceAgent')?.value,dst=$('handoffTargetAgent')?.value,preview=handoffPreview;
   const includeNotes=!!$('handoffIncludeNotes')?.checked;
   if(!verified||busy||!token||!src||!dst||src===dst||!preview||!preview.preview_id||!preview.totalCount||preview.src!==src||preview.dst!==dst||preview.includeNotes!==includeNotes){
     showNotice('请先预览实际可交接的范围，并核对摘要与手记清单。',true);return;
   }
   const srcName=agentName(src),dstName=agentName(dst);
   const dstAgent=byId(state.agents,dst);
   const cloudWarn=dstAgent&&dstAgent.trust_zone!=='local_stdio'?'\n⚠ 目标助手属于「'+zoneLabel(dstAgent.trust_zone)+'」，发送后的内容可能进入云端上下文。':'';
   const scopeSummary=preview.count+' 条摘要授权'+(preview.includeNotes?('与 '+preview.noteCount+' 条交接手记'):'');
   if(!await confirmAction('确认换 AI 交接范围？','即将把刚才预览的 '+scopeSummary+' 从「'+srcName+'」交接到「'+dstName+'」。\n• 绝不复制旧令牌，严格遵守单条敏感保护、显式拒绝与目标助手通道的长期隐私规则。\n• 原助手授权保持不变，如需停用旧助手请单独撤回。'+cloudWarn,'确认交接'))return;
   if(preview!==handoffPreview)return;
   clearHandoffPreview();
   await mutate('/owner/agents/handoff-grants',{source_agent_id:src,target_agent_id:dst,include_notes:preview.includeNotes,dry_run:false,preview_id:preview.preview_id},res=>'已完成换 AI 交接：为「'+dstName+'」新增 '+text(res?.created_count||0)+' 条摘要授权'+(preview.includeNotes?('、'+text(res?.notes_created_count||0)+' 条交接手记'):'')+'（跳过摘要 '+text(res?.skipped_count||0)+' 条）。');
 }
 function applyGrantPreset(preset){
   const presets={
     ondemand:{slot:'',prio:'0',ttl:'',label:'仅按需检索（不入简报，不自动过期）'},
     pref_long:{slot:'preferences',prio:'80',ttl:'',label:'启动简报·长期偏好（优先级 80，不自动过期）'},
     recent_7d:{slot:'recent',prio:'60',ttl:'168',label:'启动简报·近期动态（优先级 60，7 天后失效）'},
     active_7d:{slot:'active',prio:'70',ttl:'168',label:'启动简报·进行中事项（优先级 70，7 天后失效）'},
     temp_24h:{slot:'',prio:'0',ttl:'24',label:'仅按需检索（24 小时后自动失效）'}
   };
   const cfg=presets[preset];
   if(!cfg)return;
   $('grantBriefSlot').value=cfg.slot;
   $('grantBriefPriority').value=cfg.prio;
   $('grantTtl').value=cfg.ttl;
   showNotice('已套用授权预设：'+cfg.label+'（未改动摘要框内容）。');
 }
 async function markRecordSensitive(record){
   await mutate('/owner/privacy/overrides',{record_id:record.id,override_mode:'sensitive_exclude',reason:'机主手动设为敏感保护'},'已将「'+label(record)+'」设为敏感保护（任何批量授权或长期规则都会自动跳过它）。');
 }
 async function clearOverride(id){
   await mutate('/owner/privacy/overrides/clear',{id},'已解除该条记录的隐私例外标记。');
 }
 async function togglePrivacyRule(rule){
   await mutate('/owner/privacy/rules/update',{id:rule.id,enabled:!rule.enabled},rule.enabled?'已暂停该长期隐私规则。':'已重新启用该长期隐私规则。');
 }
 async function deletePrivacyRule(id){
   if(await confirmAction('删除长期隐私规则？','删除后不再对未来新增记录自动生效；已创建的既有摘要授权不会自动删除，可在下方逐条或批量撤回。','确认删除规则')){
     await mutate('/owner/privacy/rules/delete',{id},'长期隐私规则已删除。');
   }
 }
 async function deletePreset(id){
   if(await confirmAction('删除自定义权限预设？','仅删除模板，不影响已创建的助手。','确认删除预设')){
     await mutate('/owner/privacy/presets/delete',{id},'权限预设已删除。');
   }
 }
 function gatherBatchCriteria(){
   const criteria={};
   const q=$('batchFilterQuery').value.trim();if(q)criteria.query=q;
   const folder=$('batchFilterFolder').value.trim();if(folder)criteria.folders=[folder];
   const tags=parseTags($('batchFilterTags').value);if(tags.length)criteria.tags=tags;
   const parts=parseTags($('batchFilterParticipants').value);if(parts.length)criteria.participants=parts;
   const kind=$('batchFilterKind').value;if(kind)criteria.record_kinds=[kind];
   const rel=$('batchFilterReliability').value;if(rel)criteria.source_reliabilities=[rel];
   const df=$('batchDateFrom').value.trim();if(df)criteria.date_from=df;
   const dt=$('batchDateTo').value.trim();if(dt)criteria.date_to=dt;
   return criteria;
 }
 function gatherBatchPayload(){
   const action=$('batchAction').value;
   const agent_id=$('batchTargetAgent').value||null;
   const channels=[...document.querySelectorAll('input[name="batchChannel"]:checked')].map(el=>el.value);
   const record_ids=[...batchSelectedIds];
   const payload={
     action,agent_id,record_ids:record_ids.length?record_ids:null,
     criteria:record_ids.length?null:gatherBatchCriteria(),
     channels:channels.length?channels:['local_read','mcp_share'],
     brief_slot:$('batchBriefSlot').value,
     override_mode:$('batchOverrideMode').value,
     reason:$('batchReason').value.trim(),
     purpose:$('batchReason').value.trim()
   };
   return payload;
 }
 async function runBatchFilter(){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/privacy/filter',{criteria:gatherBatchCriteria(),limit:500});
     batchFilteredRecords=Array.isArray(res.records)?res.records:[];
     const valid=new Set(batchFilteredRecords.map(r=>r.id));
     for(const id of [...batchSelectedIds])if(!valid.has(id))batchSelectedIds.delete(id);
     renderBatchCenter();
     showNotice('筛选完成，共匹配 '+batchFilteredRecords.length+' 条记录。可使用「全选当前结果」或逐条勾选。');
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function runBatchPreview(){
   if(!verified||busy||!token)return;
   const payload=gatherBatchPayload();
   if(payload.action==='grant'&&!payload.agent_id){showNotice('批量授予摘要访问前，请先选择目标 AI 助手。',true);return}
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/privacy/batch/preview',payload);
     const box=$('batchPreviewBox');clearNode(box);box.hidden=false;
     const blocked=Number(res.skipped_protected_count||0);
     const cloudWarn=Array.isArray(res.channels)&&res.channels.includes('cloud_analysis');
     box.classList.toggle('warn',blocked>0||cloudWarn);
     box.append(element('strong','影响预览：共匹配 '+text(res.matched_count||0)+' 条，预计实际生效 '+text(res.affected_count||0)+' 条'+(blocked?'，自动跳过受敏感/拒绝保护 '+blocked+' 条':'')));
     const lines=[];
     if(res.channels&&res.channels.length)lines.push('适用通道：'+res.channels.map(channelLabel).join('、'));
     if(res.agent_name)lines.push('目标助手：'+res.agent_name);
     if(cloudWarn)lines.push('⚠ 含云端分析通道，发出后的历史副本无法自动召回。');
     box.append(element('p',lines.join(' ｜ '),'meta'));
     const samples=Array.isArray(res.representative_samples)?res.representative_samples:[];
     if(samples.length){
       box.append(element('p','涉及记录示例：'+samples.slice(0,5).map(s=>text(s.title)).join('、'),'fine'));
     }
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function runBatchApply(){
   if(!verified||busy||!token)return;
   const payload=gatherBatchPayload();
   if(payload.action==='grant'&&!payload.agent_id){showNotice('批量授予摘要访问前，请先选择目标 AI 助手。',true);return}
   const scopeDesc=payload.record_ids?'已勾选的 '+payload.record_ids.length+' 条记录':'当前筛选条件命中的全部记录';
   const ok=await confirmAction('确认执行批量隐私变更？','操作类型：'+batchOpTypeLabel(payload.action)+'\n作用范围：'+scopeDesc+'\n通道：'+payload.channels.map(channelLabel).join('、')+'\n受「敏感保护」或「显式拒绝」保护的记录会自动跳过。执行后可随时点击「撤销上次批量操作」回退。','确认执行');
   if(!ok)return;
   await mutate('/owner/privacy/batch/apply',payload,res=>'批量操作已完成：实际影响 '+text(res?.mutated_count??res?.affected_count??0)+' 条'+(res?.skipped_protected_count?'（保护跳过 '+text(res.skipped_protected_count)+' 条）':'')+'。可随时撤销。',()=>{
     $('batchPreviewBox').hidden=true;clearNode($('batchPreviewBox'));
   });
 }
 async function undoBatchOp(opId=null){
   if(!verified||busy||!token)return;
   if(await confirmAction('撤销批量隐私操作？','将恢复该批操作之前各条记录的授权与例外状态。','确认撤销')){
     await mutate('/owner/privacy/batch/undo',opId?{op_id:opId}:{},res=>'已撤销批量操作（恢复授权 '+text(res?.restored_grants||0)+' 项、例外 '+text(res?.restored_overrides||0)+' 项）。');
   }
 }
 async function toggleWebSync(){
   const next=!state.web_sync?.enabled;
   const dirVal=$('webSyncDirInput').value.trim()||null;
   const msg=next
     ?'开启后，续页仅会将你明确授予「静态 Web 同步」通道的记录导出到本机指定目录（留空则默认档案库旁的 web_sync_export 目录），绝不上传任何云端服务器。'
     :'关闭后，本机静态 Web 同步将停止，你可以随时点击「清空导出目录」删除旧的静态文件。';
   if(await confirmAction(next?'开启本机静态 Web 同步？':'关闭本机静态 Web 同步？',msg,next?'确认开启':'确认关闭')){
     await mutate('/owner/web-sync/config',{enabled:next,export_dir:dirVal},next?'已开启本机静态 Web 同步通道。':'已关闭本机静态 Web 同步通道。');
   }
 }
 async function previewWebSync(){
   if(!verified||busy||!token)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/web-sync/preview');
     showNotice('静态 Web 同步预览：当前允许导出 '+text(res.eligible_count||0)+' 条记录（通道状态：'+(res.enabled?'已开启':'关闭')+'）。');
   }catch(error){showNotice(friendlyError(error),true)}
   finally{setBusy(false)}
 }
 async function runWebSyncExport(){
   if(!state.web_sync?.enabled){showNotice('本机静态 Web 同步当前处于关闭状态，请先点击「开启静态 Web 同步」后再执行导出。',true);return}
   if(state.kill_switch?.paused){showNotice('当前处于全局紧急熔断状态，已暂停静态 Web 同步导出。',true);return}
   const dirVal=$('webSyncDirInput').value.trim()||null;
   await mutate('/owner/web-sync/export',{export_dir:dirVal},res=>'已完成本机静态导出：写入 '+text(res?.record_count??res?.exported_count??0)+' 条记录至 '+text(res?.export_dir||'本机目录')+'。');
 }
 async function purgeWebSync(){
   const dirVal=$('webSyncDirInput').value.trim()||null;
   if(await confirmAction('清空本机 Web 导出目录？','仅删除已导出的静态 JSON 副本，不影响本机 SQLite 原始档案。','确认清空')){
     await mutate('/owner/web-sync/purge',{export_dir:dirVal},'已清空本机静态 Web 导出目录。');
   }
 }
 async function removeImportBatch(batchId){
   if(await confirmAction('撤销整批助手导入？','将删除该批次导入的所有本机记录并失效关联授权。','确认撤销批次')){
     await mutate('/owner/imports/delete-batch',{batch_id:batchId},res=>'已撤销该批次共 '+(res?.deleted||0)+' 条记录。',()=>{
       if(activeBatchFilter===batchId)activeBatchFilter=null;
     });
   }
 }
 async function removeRecord(id){
   const current=byId(state.records,id);
   if(!current)return;
   if(await confirmAction('删除这条记录？','「'+label(current)+'」将从本机记录中删除。相关授权的后续状态由服务端重新核对。','确认删除')){
     await mutate('/owner/records/delete',{id:current.id},'记录已删除。');
   }
 }
 async function removeNote(id){
   const current=byId(state.notes,id);
   if(!current)return;
   if(await confirmAction('删除这条 Agent 手记？','「'+current.title+'」及其修订历史与交接授权将被删除。','确认删除手记')){
     await mutate('/owner/notes/delete',{id:current.id},'Agent 手记已删除。');
   }
 }
 async function changeImportPermission(id,allowed){
   const current=byId(state.agents,id);
   if(!current||current.revoked||!!current.can_import===allowed)return;
   const explanation=allowed?'启用后，「'+current.name+'」可以通过 Agent API 新增待核对的本机记录或原件，不能因此读取、修改、删除记录或开放摘要。你可以随时关闭。':
             '停止「'+current.name+'」以后新增导入。之前已导入的本机记录及原件不会因此删除。该助手的读取摘要权限单独管理。';
   if(await confirmAction(allowed?'开启独立新增导入？':'关闭独立新增导入？',explanation,allowed?'确认开启导入':'确认关闭导入')){
     await mutate('/owner/agents/import-permission',{id:current.id,allowed},allowed?'已独立允许此助手新增导入。':'此助手新增导入许可已关闭。');
   }
 }
 async function changeNotesPermission(id,allowed){
   const current=byId(state.agents,id);
   if(!current||current.revoked||!!current.can_write_notes===allowed)return;
   const explanation=allowed?'启用后，「'+current.name+'」可自主撰写与修订自己的手记（想说但没说的话、反思、建议、交接备忘）。手记与本人事实隔离，默认不向其他助手公开。':
             '关闭后，「'+current.name+'」不能再新建或修订手记；已有手记仍保留在「Agent 手记」中供你审阅。';
   if(await confirmAction(allowed?'开启自主手记权限？':'关闭自主手记权限？',explanation,allowed?'确认开启手记':'确认关闭手记')){
     await mutate('/owner/agents/notes-permission',{id:current.id,allowed},allowed?'已开启该助手自主手记权限。':'已关闭该助手自主手记权限。');
   }
 }
 async function changeRemotePolicy(id,field,allowed){
   const current=byId(state.agents,id);
   if(!current||current.revoked)return;
   const isNote=field==='allow_remote_notes';
   const title=isNote?(allowed?'开启远程网关手记写入？':'关闭远程网关手记写入？'):(allowed?'开启远程网关导入？':'关闭远程网关导入？');
   const desc=isNote
     ?(allowed?'允许「'+current.name+'」经独立云端网关撰写或修订手记。每条手记会自动执行本地风险扫描。':'关闭后，该云端助手无法再经远程网关写入手记。')
     :(allowed?'允许「'+current.name+'」通过独立云端网关提交待核对导入记录。建议任务完成后立即关闭。':'关闭后，该助手仅无法通过远程网关写入，已有记录保留。');
   if(await confirmAction(title,desc,allowed?'确认开启':'确认关闭')){
     await mutate('/owner/agents/policy',{id:current.id,[field]:allowed},allowed?'已更新远程网关策略。':'已关闭该远程写入权限。');
   }
 }
 async function revokeAgent(id){
   const current=byId(state.agents,id);
   if(!current)return;
   if(await confirmAction('撤销助手？','「'+current.name+'」的主令牌及全部短时会话令牌将失效，未来访问会被拒绝。已经复制到其他位置的内容无法自动召回。','确认撤销')){
     hideSecret();await mutate('/owner/agents/revoke',{id:current.id},'助手已撤销。');
   }
 }
 async function revokeScopedToken(id){
   if(await confirmAction('吊销短时会话令牌？','吊销后，使用该短期令牌的后续请求将立即失效。','确认吊销')){
     await mutate('/owner/agents/scoped-token/revoke',{id},'短时会话令牌已吊销。');
   }
 }
 async function revokeGrant(id){
   const current=byId(state.grants,id);
   if(!current)return;
   if(await confirmAction('撤回这条授权？','仅撤回「'+agentName(current.agent_id)+'」对此摘要的访问。原始本机记录保留。已经复制到其他位置的内容无法自动召回。','确认撤回')){
     await mutate('/owner/grants/revoke',{id:current.id},'摘要授权已撤回。');
   }
 }
 async function revokeNoteGrant(id){
   const current=byId(state.note_grants,id);
   if(!current)return;
   if(await confirmAction('撤回手记交接授权？','仅撤回「'+agentName(current.reader_agent_id)+'」对此手记的访问，原手记仍保留。','确认撤回交接')){
     await mutate('/owner/note-grants/revoke',{id:current.id},'手记交接授权已撤回。');
   }
 }
 async function runScanInto(sourceId,boxId,headingId,detailId,disclaimerId,applyId,setPreview){
   const content=$(sourceId).value;
   if(!content.trim()){showNotice('请先填写拟授权文字再预检。',true);return}
   if(busy||!verified||!token)return;
   setBusy(true);showNotice('');
   try{
     const res=await api('/owner/privacy/scan',{text:content});
     $(boxId).hidden=false;
     $(boxId).classList.toggle('risk-high',res.risk_level==='high');
     $(boxId).classList.toggle('risk-medium',res.risk_level==='medium');
     const levelText=({low:'未命中已知敏感模式',medium:'发现中等风险项',high:'发现高风险敏感项或疑似提示注入'})[res.risk_level]||res.risk_level;
     $(headingId).textContent='出站风险预检 · '+levelText;
     $(detailId).textContent=res.findings.length
       ?res.findings.map(f=>f.label+'（'+f.count+' 处）').join('；')
       :'未检出手机号、邮箱、证件号、本机路径、疑似密钥或常见指令注入特征。';
     $(disclaimerId).textContent=res.disclaimer;
     setPreview(res.changed?res.redacted_preview:null);
     $(applyId).hidden=!res.changed;
   }catch(error){showNotice(error.message,true)}
   finally{setBusy(false)}
 }

 window.RecallLeafBrand?.mountMarks();
 applyTheme('system');

 for(const node of document.querySelectorAll('[data-view]'))node.addEventListener('click',event=>{
   event.preventDefault();
   selectView(node.dataset.view,{
     bridgeTab:node.dataset.bridgeTarget||undefined,
     settingsTab:node.dataset.settingsTarget||undefined,
     memoriesTab:node.dataset.memoriesTarget||undefined
   });
 });
 for(const node of document.querySelectorAll('[data-grant-preset]'))node.addEventListener('click',()=>{
   applyGrantPreset(node.dataset.grantPreset);
 });
 $('themeCycle').addEventListener('click',cycleTheme);
 $('loadDemoBtn').addEventListener('click',async()=>{
   await mutate('/owner/demo/load',{},res=>res?.already_loaded?'虚构示例档案已载入过，无需重复导入。':'已载入 '+text(res?.loaded||0)+' 条虚构「青杉手账」示例档案，快去「人生档案」与「隐私控制台」体验吧！');
 });
 if($('clearDemoBtn'))$('clearDemoBtn').addEventListener('click',clearDemoArchive);
 if($('clearDemoArchiveBtn'))$('clearDemoArchiveBtn').addEventListener('click',clearDemoArchive);
 if($('continueReadingBtn'))$('continueReadingBtn').addEventListener('click',()=>{
   if(continueReadingTarget)openThreadDialog(continueReadingTarget.threadKey,continueReadingTarget.sourceFilter,0,'',!!continueReadingTarget.hasBookmark);
 });
 for(const chip of document.querySelectorAll('[data-archive-chip]'))chip.addEventListener('click',()=>{
   threadsViewMode=false;$('toggleThreadsView').textContent='连续会话目录';
   $('archiveFilter').value=chip.dataset.archiveChip;
   recordPageLimit=40;
   renderRecords();setBusy(busy);
 });
 if($('clearArchiveSearch'))$('clearArchiveSearch').addEventListener('click',()=>{
   $('search').value='';$('archiveFilter').value='all';$('archiveFolderFilter').value='all';activeBatchFilter=null;libraryCategoryFilter=null;
   recordPageLimit=40;
   renderRecords();setBusy(busy);
 });
 $('confirmAllPending').addEventListener('click',confirmAllPendingReview);
 $('clearBatchFilter').addEventListener('click',()=>{activeBatchFilter=null;recordPageLimit=40;renderRecords();setBusy(busy)});
 $('createSnapshotBtn').addEventListener('click',createManualSnapshot);
 $('dismissOnboarding').addEventListener('click',async()=>{
   onboardingDismissed=true;renderOnboarding();
   if(verified&&token&&!busy){try{await api('/owner/ui/preferences',{onboarding_dismissed:true})}catch{}}
 });
 $('goStepRecord').addEventListener('click',()=>{selectView('home');$('newTitle').focus()});
 $('goStepAgent').addEventListener('click',()=>{selectView('bridge',{bridgeTab:'agents'});$('agentName').focus()});
 $('goStepGrant').addEventListener('click',()=>{selectView('bridge',{bridgeTab:'grants'});$('grantCreateSection').scrollIntoView({behavior:'smooth',block:'start'});$('grantAgent').focus()});
 $('fillToday').addEventListener('click',()=>{$('newOccurred').value=todayIso();$('newOccurred').focus()});
 $('copyImportSchema').addEventListener('click',()=>copyText($('importSchemaSample').textContent,'标准 JSON 示例已复制，可直接发给你的 Agent 按此格式整理。'));
 $('refresh').addEventListener('click',reload);$('lock').addEventListener('click',lock);
 $('search').addEventListener('input',()=>{
   if(searchDebounceTimer)clearTimeout(searchDebounceTimer);
   searchDebounceTimer=setTimeout(()=>{searchDebounceTimer=null;recordPageLimit=40;renderRecords();setBusy(busy)},120);
 });
 $('archiveFilter').addEventListener('change',()=>{recordPageLimit=40;renderRecords();setBusy(busy)});
 $('archiveFolderFilter').addEventListener('change',()=>{recordPageLimit=40;renderRecords();setBusy(busy)});
 $('noteSearch').addEventListener('input',()=>{renderNotes();setBusy(busy)});
 $('noteFilterType').addEventListener('change',()=>{renderNotes();setBusy(busy)});
 $('noteFilterAuthor').addEventListener('change',()=>{renderNotes();setBusy(busy)});
 $('grantAgentFilter').addEventListener('change',()=>{renderGrants();setBusy(busy)});
 $('toggleTimeline').addEventListener('click',()=>{
   threadsViewMode=false;$('toggleThreadsView').textContent='连续会话目录';
   timelineMode=!timelineMode;
   $('toggleTimeline').textContent=timelineMode?'返回列表视图':'时间线回望';
   renderRecords();setBusy(busy);
 });
 $('toggleThreadsView').addEventListener('click',()=>{
   threadsViewMode=!threadsViewMode;
   $('toggleThreadsView').textContent=threadsViewMode?'返回记录列表':'连续会话目录';
   renderRecords();setBusy(busy);
 });
 $('exportRecords').addEventListener('click',exportArchive);
 $('auditOutcomeFilter').addEventListener('change',renderAudit);
 $('purgeAudit').addEventListener('click',async()=>{
   if(await confirmAction('清理本机审计日志？','将清空此前审计记录并留下一条清理标记，不影响档案或授权。','确认清理')){
     await mutate('/owner/audit/purge',{keep_latest:0},res=>'已清理 '+(res?.removed||0)+' 条审计记录。');
   }
 });
 $('toggleKillSwitch').addEventListener('click',async()=>{
   const next=!state.kill_switch?.paused;
   const msg=next
     ?'开启后，所有本机与远程 Agent 的简报、检索、读取、导入与手记请求立即被拒绝。此前已发给云端模型的文本无法召回。'
     :'关闭熔断后，现有未过期、未撤回的摘要与手记交接授权将恢复可用。';
   if(await confirmAction(next?'开启全局紧急熔断？':'恢复外部访问？',msg,next?'确认立即熔断':'确认恢复')){
     await mutate('/owner/kill-switch',{paused:next},next?'已开启全局紧急熔断。':'已恢复按授权范围访问。');
   }
 });
 $('batchFilterBtn').addEventListener('click',runBatchFilter);
 $('batchFilterReset').addEventListener('click',()=>{
   for(const id of ['batchFilterQuery','batchFilterFolder','batchFilterTags','batchFilterParticipants','batchDateFrom','batchDateTo'])$(id).value='';
   $('batchFilterKind').value='';$('batchFilterReliability').value='';
   batchFilteredRecords=state.records.slice();batchSelectedIds.clear();
   renderBatchCenter();showNotice('已重置批量筛选条件。');
 });
 $('batchSelectAll').addEventListener('click',()=>{
   batchSelectedIds=new Set(batchFilteredRecords.map(r=>r.id));renderBatchCenter();
 });
 $('batchSelectInvert').addEventListener('click',()=>{
   const next=new Set();
   for(const r of batchFilteredRecords)if(!batchSelectedIds.has(r.id))next.add(r.id);
   batchSelectedIds=next;renderBatchCenter();
 });
 $('batchSelectClear').addEventListener('click',()=>{batchSelectedIds.clear();renderBatchCenter()});
 $('batchPreviewBtn').addEventListener('click',runBatchPreview);
 $('batchApplyBtn').addEventListener('click',runBatchApply);
 $('batchUndoBtn').addEventListener('click',()=>undoBatchOp(null));
 $('createPrivacyRuleForm').addEventListener('submit',async event=>{
   event.preventDefault();
   const name=$('ruleName').value.trim();
   if(!name){showNotice('请填写规则名称。',true);return}
   const criteria={};
   const folder=$('ruleFolder').value.trim();if(folder)criteria.folders=[folder];
   const tags=parseTags($('ruleTags').value);if(tags.length)criteria.tags=tags;
   const kind=$('ruleKind').value;if(kind)criteria.record_kinds=[kind];
   const channels=[...document.querySelectorAll('input[name="ruleChannel"]:checked')].map(el=>el.value);
   if(!channels.length){showNotice('请至少勾选一条适用通道。',true);return}
   const payload={
     name,effect:$('ruleEffect').value,agent_id:$('ruleAgent').value||null,
     criteria,channels,
     auto_apply_future:$('ruleAutoFuture').checked,
     retroactive:$('ruleRetroactive').checked
   };
   await mutate('/owner/privacy/rules',payload,'长期隐私规则已保存。',()=>$('createPrivacyRuleForm').reset());
 });
 $('toggleWebSyncBtn').addEventListener('click',toggleWebSync);
 $('previewWebSyncBtn').addEventListener('click',previewWebSync);
 $('runWebSyncBtn').addEventListener('click',runWebSyncExport);
 $('purgeWebSyncBtn').addEventListener('click',purgeWebSync);
 $('importFile').addEventListener('change',()=>{const files=Array.from($('importFile').files||[]);if(files.length>1)handleDroppedFiles(files);else{stagedDropFiles=[];renderStagedFiles();importInfo()}});$('importMode').addEventListener('change',importInfo);
 $('importForm').addEventListener('submit',event=>{event.preventDefault();previewImport()});
 importInfo();
 $('createRecord').addEventListener('submit',async event=>{
   event.preventDefault();const title=$('newTitle').value.trim(),body=$('newBody').value;
   const occurred_at=$('newOccurred').value.trim()||null,record_kind=$('newKind').value;
   const source_folder=$('newFolder').value.trim();
   const participants=parseTags($('newParticipants').value);
   const source_reliability=$('newReliability').value||'original';
   if(!title||!body.trim()){showNotice('请填写标题与记忆内容。',true);return}
   await mutate('/owner/records',{title,body,tags:parseTags($('newTags').value),occurred_at,record_kind,source_folder,participants,source_reliability},'这段记忆已保存到本机。',()=>$('createRecord').reset());
 });
 $('editRecord').addEventListener('submit',async event=>{
   event.preventDefault();if(!editing)return;
   const title=$('editTitle').value.trim(),body=$('editBody').value;
   const occurred_at=$('editOccurred').value.trim()||null,record_kind=$('editKind').value;
   const source_folder=$('editFolder').value.trim();
   const participants=parseTags($('editParticipants').value);
   const source_reliability=$('editReliability').value||'original';
   const change_summary=$('editChangeSummary').value.trim();
   if(!title){showNotice('请填写标题。',true);return}
   await mutate('/owner/records/update',{...editing,title,body,tags:parseTags($('editTags').value),occurred_at,record_kind,source_folder,participants,source_reliability,change_summary},'记录已更新（旧版本已保留在修订历史中）。',closeEdit);
 });
 $('attributionForm').addEventListener('submit',async event=>{
   event.preventDefault();if(!attributionTarget)return;
   const payload={
     id:attributionTarget.id,
     source_actor_alias:$('attrAlias').value.trim()||null,
     participants:parseTags($('attrParticipants').value),
     source_reliability:$('attrReliability').value||'original'
   };
   await mutate('/owner/records/confirm-attribution',payload,'已确认记录归属与来源可信度。',closeAttributionDialog);
 });
 $('cancelEdit').addEventListener('click',closeEdit);
 $('cancelAttribution').addEventListener('click',closeAttributionDialog);
 $('attributionDialog').addEventListener('cancel',event=>{event.preventDefault();closeAttributionDialog()});
 $('closeRecordRevisions').addEventListener('click',closeRecordRevisionsDialog);
 $('recordRevisionsDialog').addEventListener('cancel',event=>{event.preventDefault();closeRecordRevisionsDialog()});
 $('closeBriefPreview').addEventListener('click',closeBriefPreview);
 $('briefPreviewDialog').addEventListener('cancel',event=>{event.preventDefault();closeBriefPreview()});
 $('previewSearchForm').addEventListener('submit',event=>{event.preventDefault();runPreviewSearchQuery()});
 $('connectPlatform').addEventListener('change',updateConnectSnippet);
 $('connectMode').addEventListener('change',updateConnectSnippet);
 $('copyConnectSnippet').addEventListener('click',()=>copyText($('connectSnippet').textContent,'连接配置片段已复制（不含明文令牌）。'));
 if($('connectTestPreview'))$('connectTestPreview').addEventListener('click',()=>{
   const ag=connectAgent;closeConnectDialog();if(ag)openBriefPreview(ag);
 });
 $('closeConnect').addEventListener('click',closeConnectDialog);
 $('connectDialog').addEventListener('cancel',event=>{event.preventDefault();closeConnectDialog()});
 if($('copyRestoreGuideCmd'))$('copyRestoreGuideCmd').addEventListener('click',()=>copyText(restoreGuideCommand,'离线恢复命令已复制，请先关闭续页窗口后再在终端粘贴运行。'));
 if($('closeRestoreGuide'))$('closeRestoreGuide').addEventListener('click',closeRestoreGuideDialog);
 if($('restoreGuideDialog'))$('restoreGuideDialog').addEventListener('cancel',event=>{event.preventDefault();closeRestoreGuideDialog()});
 $('closeRevisions').addEventListener('click',()=>{clearNode($('revisionsBody'));$('revisionsDialog').close()});
 $('closeThread').addEventListener('click',closeThreadDialog);
 $('threadDialog').addEventListener('cancel',event=>{event.preventDefault();closeThreadDialog()});
 $('pinEvidenceBtn').addEventListener('click',pinCurrentEvidence);
 $('closeEvidence').addEventListener('click',closeEvidenceDialog);
 $('evidenceDialog').addEventListener('cancel',event=>{event.preventDefault();closeEvidenceDialog()});
 $('editDialog').addEventListener('cancel',event=>{event.preventDefault();if(!busy)closeEdit()});
 $('confirmCancel').addEventListener('click',()=>resolveConfirm(false));$('confirmSubmit').addEventListener('click',()=>resolveConfirm(true));
 $('confirmDialog').addEventListener('cancel',event=>{event.preventDefault();resolveConfirm(false)});
 $('createAgent').addEventListener('submit',async event=>{
   event.preventDefault();
   const name=$('agentName').value.trim();
   const trust_zone=$('agentZone').value,purpose=$('agentPurpose').value.trim();
   const model_name=$('agentModel').value.trim(),device_name=$('agentDevice').value.trim();
   const preset_id=$('agentPreset').value||null;
   const max_requests_per_min=parseInt($('agentRpm').value,10)||60;
   if(!name){showNotice('请输入助手名称。',true);return}
   if(secretToken){showNotice('先保存并关闭上一个新令牌，再创建下一个。',true);return}
   await mutate('/owner/agents',{name,trust_zone,purpose,model_name,device_name,preset_id,max_requests_per_min},'助手已创建，令牌仅显示一次。请先复制，再打开连接配置向导。',result=>{$('createAgent').reset();showSecret(result?.token,'新 Agent 主令牌 · 仅这一次展示',result?.id||null)});
 });
 if($('openWizardAfterCreate'))$('openWizardAfterCreate').addEventListener('click',()=>{
   const ag=lastCreatedAgentId?byId(state.agents,lastCreatedAgentId):null;
   if(ag)openConnectDialog(ag);
   else showNotice('请先等待列表刷新，或点击下方对应助手卡片中的「连接配置」。');
 });
 $('createScopedToken').addEventListener('submit',async event=>{
   event.preventDefault();
   const agent_id=$('scopedAgent').value;
   const ttl_minutes=parseInt($('scopedTtl').value,10)||120;
   const labelVal=$('scopedLabel').value.trim();
   const scopes=[...document.querySelectorAll('input[name="scopeOpt"]:checked')].map(el=>el.value);
   if(!agent_id||!scopes.length){showNotice('请选择 Agent 并至少勾选一项作用域。',true);return}
   if(secretToken){showNotice('先保存并关闭上方正在展示的一次性令牌。',true);return}
   await mutate('/owner/agents/scoped-token',{agent_id,ttl_minutes,scopes,label:labelVal},'短时会话令牌已签发，仅显示一次。',result=>{
     $('scopedLabel').value='';
     showSecret(result?.token,'短时会话令牌（'+scopes.join(', ')+'）· 仅这一次展示');
   });
 });
 $('scopedAgent').addEventListener('change',()=>setBusy(busy));
 $('hideToken').addEventListener('click',hideSecret);
 $('copyToken').addEventListener('click',async()=>{
   if(!secretToken||!token)return;
   await copyText(secretToken,'令牌已复制，请保存到你控制的连接设置。');
 });
 $('copyTokenPs').addEventListener('click',async()=>{
   if(!secretToken||!token)return;
   await copyText('$env:RECALLLEAF_API_URL = "'+location.origin+'"\n$env:RECALLLEAF_AGENT_TOKEN = "'+secretToken+'"','PowerShell 环境变量命令已复制（含本次一次性令牌）。');
 });
 $('copyTokenSh').addEventListener('click',async()=>{
   if(!secretToken||!token)return;
   await copyText('export RECALLLEAF_API_URL="'+location.origin+'"\nexport RECALLLEAF_AGENT_TOKEN="'+secretToken+'"','macOS/Linux export 命令已复制（含本次一次性令牌）。');
 });
 $('copyRecordToExcerpt').addEventListener('click',()=>{
   const row=chosen&&byId(state.records,chosen.id);
   if(!row||!text(row.body).trim())return;
   $('excerpt').value=text(row.body);
   clearScan();
   $('excerpt').focus();
   showNotice('已将本机原文复制到摘要草稿，请删改敏感细节后再预览授权。');
 });
 $('scanExcerpt').addEventListener('click',()=>runScanInto('excerpt','scanBox','scanHeading','scanDetail','scanDisclaimer','applyRedacted',v=>{lastRedactedPreview=v}));
 $('applyRedacted').addEventListener('click',()=>{
   if(lastRedactedPreview!=null){$('excerpt').value=lastRedactedPreview;showNotice('已填入规则脱敏预览，请再次逐字复核后再授权。')}
 });
 $('excerpt').addEventListener('input',clearScan);
 $('scanNoteExcerpt').addEventListener('click',()=>runScanInto('noteGrantExcerpt','noteScanBox','noteScanHeading','noteScanDetail','noteScanDisclaimer','applyNoteRedacted',v=>{lastNoteRedactedPreview=v}));
 $('applyNoteRedacted').addEventListener('click',()=>{
   if(lastNoteRedactedPreview!=null){$('noteGrantExcerpt').value=lastNoteRedactedPreview;showNotice('已填入规则脱敏预览，请再次逐字复核后再授权交接。')}
 });
 $('noteGrantExcerpt').addEventListener('input',clearNoteScan);
 $('fillNoteBody').addEventListener('click',()=>{
   if(!chosenNote){showNotice('请先选择一条关联手记。',true);return}
   const n=byId(state.notes,chosenNote.id);
   if(n){$('noteGrantExcerpt').value=n.body;clearNoteScan();showNotice('已填入当前手记正文，建议审阅并做隐私预检后再授权交接。')}
 });
 $('grantAgent').addEventListener('change',()=>setBusy(busy));
 $('grantRecord').addEventListener('change',()=>{
   const row=byId(state.records,$('grantRecord').value);
   chosen=row?{id:row.id,version:row.version}:null;
   $('grantRecordInfo').textContent=chosen?'已锁定记录的当前版本 '+text(chosen.version)+'，摘要不会自动包含原文。':'请先选择关联记录。';
   updateGrantReference();
   setBusy(busy);
 });
 $('noteGrantReader').addEventListener('change',()=>setBusy(busy));
 $('noteGrantNote').addEventListener('change',()=>{
   const row=byId(state.notes,$('noteGrantNote').value);
   chosenNote=row?{id:row.id,version:row.version,author_agent_id:row.author_agent_id}:null;
   refreshNoteReaderOptions();
   $('noteGrantInfo').textContent=chosenNote?'已锁定手记版本 v'+text(chosenNote.version)+'，修改或归档手记将自动使此交接失效。':'请先选择关联手记与目标接收 Agent。';
   setBusy(busy);
 });
 $('createGrant').addEventListener('submit',async event=>{
   event.preventDefault();
   const agent=byId(state.agents,$('grantAgent').value),record=chosen&&byId(state.records,chosen.id),excerpt=$('excerpt').value;
   if(!agent||agent.revoked||!record||chosen.version!==record.version||!excerpt.trim()){
     showNotice('请重新核对助手、关联记录版本与摘要。',true);return;
   }
   const ttlHours=parseInt($('grantTtl').value,10);
   const expires_at=Number.isFinite(ttlHours)&&ttlHours>0?new Date(Date.now()+ttlHours*3600*1000).toISOString():null;
   const citation_label=$('grantCitation').value.trim()||null;
   const share_time_bucket=$('grantShareBucket').checked;
   const brief_slot=$('grantBriefSlot').value;
   const brief_priority=parseInt($('grantBriefPriority').value,10)||0;
   const data={agent_id:agent.id,record_id:record.id,version:chosen.version,excerpt,expires_at,citation_label,share_time_bucket,brief_slot,brief_priority};
   const cloudWarn=agent.trust_zone!=='local_stdio'?'\n⚠ 该助手属于「'+zoneLabel(agent.trust_zone)+'」，发送后的摘要可能进入云端模型上下文，撤回无法召回历史副本。':'';
   const slotNote=brief_slot?'\n简报槽位：'+slotLabel(brief_slot)+'（优先级 '+brief_priority+'）':'\n简报槽位：仅按需检索';
   const ttlNote='\n有效期：'+(expires_at?ttlHours+' 小时（到期 '+stamp(expires_at)+'）':'不自动过期（仅手动撤回或编辑失效）');
   const citeNote='\n出处标签：'+(citation_label||'不附带');
   const bucketNote='\n年月时间桶与记录性质：'+(share_time_bucket?'附带':'不附带');
   if(await confirmAction('确认给这个助手的摘要','接收助手：'+agent.name+'（'+zoneLabel(agent.trust_zone)+'）\n关联记录：'+label(record)+'（版本 '+text(chosen.version)+'）'+slotNote+ttlNote+citeNote+bucketNote+cloudWarn+'\n\n以下是会开放的全部文字：\n'+excerpt,'确认授权')){
     await mutate('/owner/grants',data,'摘要已单独授权。',()=>{$('excerpt').value='';$('grantCitation').value='';$('grantShareBucket').checked=false;$('grantTtl').value='';$('grantBriefSlot').value='';$('grantBriefPriority').value='0';clearScan();clearGrantRef();chosen=null;$('grantRecord').value='';});
   }
 });
 $('createNoteGrant').addEventListener('submit',async event=>{
   event.preventDefault();
   const reader=byId(state.agents,$('noteGrantReader').value),note=chosenNote&&byId(state.notes,chosenNote.id),excerpt=$('noteGrantExcerpt').value;
   if(!reader||reader.revoked||!note||chosenNote.version!==note.version||!excerpt.trim()){
     showNotice('请重新核对接收助手、手记版本与交接文字。',true);return;
   }
   const ttlHours=parseInt($('noteGrantTtl').value,10);
   const expires_at=Number.isFinite(ttlHours)&&ttlHours>0?new Date(Date.now()+ttlHours*3600*1000).toISOString():null;
   const include_in_brief=$('noteGrantInBrief').checked;
   const share_author_label=$('noteGrantShareAuthor').checked;
   const data={reader_agent_id:reader.id,note_id:note.id,note_version:chosenNote.version,excerpt,expires_at,include_in_brief,share_author_label};
   const cloudWarn=reader.trust_zone!=='local_stdio'?'\n⚠ 接收助手属于「'+zoneLabel(reader.trust_zone)+'」，发送后的内容无法自动召回。':'';
   const ttlNote='\n有效期：'+(expires_at?ttlHours+' 小时（到期 '+stamp(expires_at)+'）':'不自动过期（仅手动撤回或修订/归档失效）');
   const authorVisNote='\n作者可见性：'+(share_author_label?'向接收助手标明原作者名称':'向接收助手隐藏原作者名称');
   if(await confirmAction('确认跨 Agent 手记交接','接收助手：'+reader.name+'（'+zoneLabel(reader.trust_zone)+'）\n关联手记：'+note.title+'（v'+text(chosenNote.version)+' · 原作者 '+(note.author_label||agentName(note.author_agent_id))+'）\n写入启动简报：'+(include_in_brief?'是':'否')+ttlNote+authorVisNote+cloudWarn+'\n\n以下是交接的全部文字：\n'+excerpt,'确认授权交接')){
     await mutate('/owner/note-grants',data,'手记交接已授权。',()=>{$('noteGrantExcerpt').value='';$('noteGrantTtl').value='';$('noteGrantInBrief').checked=false;$('noteGrantShareAuthor').checked=true;clearNoteScan();chosenNote=null;$('noteGrantNote').value='';});
   }
 });
 if($('importMode'))$('importMode').addEventListener('change',()=>{renderStagedFiles();setBusy(busy)});
 const dropzone=$('importDropzone');
 if(dropzone){
   const stopEv=ev=>{ev.preventDefault();ev.stopPropagation()};
   ['dragenter','dragover'].forEach(evt=>dropzone.addEventListener(evt,ev=>{stopEv(ev);dropzone.classList.add('drag-over')}));
   ['dragleave','dragend'].forEach(evt=>dropzone.addEventListener(evt,ev=>{stopEv(ev);dropzone.classList.remove('drag-over')}));
   dropzone.addEventListener('drop',ev=>{
     stopEv(ev);dropzone.classList.remove('drag-over');
     if(ev.dataTransfer?.files?.length)handleDroppedFiles(ev.dataTransfer.files);
   });
   dropzone.addEventListener('click',()=>{if($('importFile'))$('importFile').click()});
   dropzone.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();if($('importFile'))$('importFile').click()}});
 }
 window.addEventListener('dragover',ev=>{
   if(ev.dataTransfer?.types&&[...ev.dataTransfer.types].includes('Files')){
     ev.preventDefault();
     if(view==='archive'&&$('importDrawer')&&$('importDrawer').hidden){
       setImportDrawerOpen(true);
       $('importDrawer').classList.add('drag-highlight');
     }
   }
 });
 window.addEventListener('drop',ev=>{
   if(ev.dataTransfer?.types&&[...ev.dataTransfer.types].includes('Files')){
     ev.preventDefault();
     if($('importDrawer'))$('importDrawer').classList.remove('drag-highlight');
   }
 });
 if($('copyAgentOrganizePrompt'))$('copyAgentOrganizePrompt').addEventListener('click',()=>copyText(buildAgentOrganizePrompt(),'通用 AI 整理指令已复制。发给你自己的 AI 助手整理成标准 JSON（版本 1）后，再拖回这里预览导入。'));
 if($('dismissOsDropped'))$('dismissOsDropped').addEventListener('click',()=>{osDropNames=[];if($('osDroppedBanner'))$('osDroppedBanner').hidden=true});
 if(urlDesktopHint){window.addEventListener('focus',()=>consumeOsDroppedFiles(true));setInterval(()=>consumeOsDroppedFiles(true),4000)}
 if($('clearStagedFiles'))$('clearStagedFiles').addEventListener('click',()=>{stagedDropFiles=[];renderStagedFiles();setBusy(busy)});
 if($('importStagedBatch'))$('importStagedBatch').addEventListener('click',previewAndImportStagedFiles);
 if($('archiveSort'))$('archiveSort').addEventListener('change',()=>{recordPageLimit=40;renderRecords();setBusy(busy)});
 if($('threadLocalSearch'))$('threadLocalSearch').addEventListener('input',renderThreadReaderBody);
 if($('threadToolbar'))$('threadToolbar').addEventListener('submit',ev=>{
   ev.preventDefault();
   if(!threadPagerState.threadKey)return;
   const q=($('threadLocalSearch')?.value||'').trim();
   openThreadDialog(threadPagerState.threadKey,threadPagerState.sourceFilter,0,q,false);
 });
 if($('threadClearSearchBtn'))$('threadClearSearchBtn').addEventListener('click',()=>{
   if(!threadPagerState.threadKey)return;
   if($('threadLocalSearch'))$('threadLocalSearch').value='';
   openThreadDialog(threadPagerState.threadKey,threadPagerState.sourceFilter,0,'',false);
 });
 if($('threadPinBookmark'))$('threadPinBookmark').addEventListener('click',toggleThreadPinBookmark);
 if($('threadFontToggle'))$('threadFontToggle').addEventListener('click',async()=>{
   const next=readerFontSize==='large'?'normal':'large';
   applyReaderFontSize(next);
   if(verified&&token&&!busy){
     try{
       await api('/owner/ui/preferences',{reader_font_size:next});
       if(state.ui_preferences)state.ui_preferences.reader_font_size=next;
     }catch(e){showNotice(friendlyError(e),true)}
   }
 });
 if($('readerFontSelect'))$('readerFontSelect').addEventListener('change',async()=>{
   const next=$('readerFontSelect').value==='large'?'large':'normal';
   applyReaderFontSize(next);
   if(verified&&token&&!busy){
     try{
       await api('/owner/ui/preferences',{reader_font_size:next});
       if(state.ui_preferences)state.ui_preferences.reader_font_size=next;
       showNotice(next==='large'?'已切换为大字号舒缓阅读并保存到本机档案库。':'已切换为标准阅读字号并保存到本机档案库。');
     }catch(e){showNotice(friendlyError(e),true)}
   }
 });
 if($('closeBehaviorSelect'))$('closeBehaviorSelect').addEventListener('change',async()=>{
   const next=$('closeBehaviorSelect').value==='exit'?'exit':'tray';
   if(verified&&token&&!busy){
     await mutate('/owner/ui/preferences',{close_behavior:next},next==='tray'?'已设为关闭桌面窗口时最小化到系统托盘（记忆桥保持在线）。':'已设为关闭桌面窗口时直接安全退出本机服务。');
   }
 });
 if($('openDataFolderBtn'))$('openDataFolderBtn').addEventListener('click',()=>runDesktopAction('open_data_folder'));
 for(const id of ['desktopOpenWeb','settingsOpenWebBtn']){
   if($(id))$(id).addEventListener('click',()=>runDesktopAction('open_web'));
 }
 for(const id of ['desktopExitBtn','settingsExitDesktopBtn']){
   if($(id))$(id).addEventListener('click',async()=>{
     if(await confirmAction('安全退出续页桌面端？','将立即安全停止本机 RecallLeaf 服务（包含系统托盘与本地记忆桥）。所有已保存的档案数据完好无损。','确认安全退出')){
       await runDesktopAction('quit');
     }
   });
 }
 if($('launchDesktopRestoreBtn'))$('launchDesktopRestoreBtn').addEventListener('click',async()=>{
   if(await confirmAction('安全停机并启动独立图形恢复向导？','续页将先停止当前本机服务以释放数据库独占锁，再启动独立的离线恢复向导。\n• 恢复前自动保存当前状态保护快照。\n• 绝不会复活任何已撤销的 AI 助手或旧授权。','停机并打开恢复向导')){
     const targetSnap=currentRestoreSnapId||'';
     closeRestoreGuideDialog();
     await runDesktopAction('launch_restore',{snapshot_id:targetSnap});
   }
 });
 for(const id of ['handoffSourceAgent','handoffTargetAgent','handoffIncludeNotes']){
   if($(id))$(id).addEventListener('change',()=>{
     clearHandoffPreview();
     setBusy(busy);
   });
 }
 if($('handoffPreviewBtn'))$('handoffPreviewBtn').addEventListener('click',previewAgentHandoff);
 if($('handoffApplyBtn'))$('handoffApplyBtn').addEventListener('click',applyAgentHandoff);
 if($('privacySightlineAgent'))$('privacySightlineAgent').addEventListener('change',()=>setBusy(busy));
 if($('openPrivacySightline'))$('openPrivacySightline').addEventListener('click',()=>{
   const ag=byId(state.agents,$('privacySightlineAgent')?.value);
   if(ag)openBriefPreview(ag);
 });
 document.addEventListener('keydown',ev=>{
   if(ev.key!=='/'||ev.ctrlKey||ev.metaKey||ev.altKey)return;
   const tag=(ev.target?.tagName||'').toLowerCase();
   if(tag==='input'||tag==='textarea'||tag==='select'||ev.target?.isContentEditable)return;
   if(!verified||!token)return;
   ev.preventDefault();
   selectView('archive');
   if($('search')){$('search').focus();$('search').select()}
 });
 // RecallLeaf 0.6.1 navigation, hero appearance, reader layers, and settings bindings
 for(const btn of document.querySelectorAll('[data-bridge-tab]'))btn.addEventListener('click',()=>selectBridgeTab(btn.dataset.bridgeTab));
 for(const btn of document.querySelectorAll('[data-memories-tab]'))btn.addEventListener('click',()=>selectMemoriesTab(btn.dataset.memoriesTab));
 for(const btn of document.querySelectorAll('[data-settings-tab]'))btn.addEventListener('click',()=>selectSettingsTab(btn.dataset.settingsTab));
 for(const btn of document.querySelectorAll('[data-reader-layer]'))btn.addEventListener('click',()=>setReaderLayer(btn.dataset.readerLayer));
 for(const btn of document.querySelectorAll('[data-hero-scene]'))btn.addEventListener('click',()=>setHeroScene(btn.dataset.heroScene));
 if($('heroQuickSceneBtn'))$('heroQuickSceneBtn').addEventListener('click',cycleHeroScene);
 if($('backdropUploadBtn'))$('backdropUploadBtn').addEventListener('click',uploadCustomBackdrop);
 if($('backdropClearBtn'))$('backdropClearBtn').addEventListener('click',clearCustomBackdrop);
 if($('settingsThemeSelect'))$('settingsThemeSelect').addEventListener('change',async()=>{
   const next=$('settingsThemeSelect').value;
   applyTheme(next);
   if(verified&&token&&!busy){try{await api('/owner/ui/preferences',{theme:next})}catch{}}
 });
 if($('homeQuickImportBtn'))$('homeQuickImportBtn').addEventListener('click',()=>selectView('archive',{openImport:true}));
 if($('toggleImportDrawer'))$('toggleImportDrawer').addEventListener('click',()=>setImportDrawerOpen($('importDrawer')?.hidden));
 if($('closeImportDrawer'))$('closeImportDrawer').addEventListener('click',()=>setImportDrawerOpen(false));
 if($('readerMobileBack'))$('readerMobileBack').addEventListener('click',()=>{if($('librarySplit'))$('librarySplit').classList.remove('mobile-reading')});
 if($('readerFontQuickBtn'))$('readerFontQuickBtn').addEventListener('click',async()=>{
   const next=readerFontSize==='large'?'normal':'large';
   applyReaderFontSize(next);
   if(verified&&token&&!busy){
     try{await api('/owner/ui/preferences',{reader_font_size:next});if(state.ui_preferences)state.ui_preferences.reader_font_size=next}catch{}
   }
 });
 if($('memoriesContinueBtn'))$('memoriesContinueBtn').addEventListener('click',()=>{
   if(continueReadingTarget)openThreadDialog(continueReadingTarget.threadKey,continueReadingTarget.sourceFilter,0,'',!!continueReadingTarget.hasBookmark);
 });
 if($('homeHealthRefreshBtn'))$('homeHealthRefreshBtn').addEventListener('click',()=>refreshSystemHealth(true));
 if($('settingsHealthRefresh'))$('settingsHealthRefresh').addEventListener('click',()=>refreshSystemHealth(true));
 for(const id of ['homeShowOnboardingBtn','settingsShowOnboardingBtn']){
   if($(id))$(id).addEventListener('click',async()=>{
     onboardingDismissed=false;renderOnboarding();selectView('home');
     if(verified&&token&&!busy){try{await api('/owner/ui/preferences',{onboarding_dismissed:false})}catch{}}
   });
 }
 if($('settingsLoadDemoBtn'))$('settingsLoadDemoBtn').addEventListener('click',async()=>{
   await mutate('/owner/demo/load',{},res=>res?.already_loaded?'虚构示例档案已载入过，无需重复导入。':'已载入 '+text(res?.loaded||0)+' 条虚构「青杉手账」示例档案。');
 });
 if($('settingsClearDemoBtn'))$('settingsClearDemoBtn').addEventListener('click',clearDemoArchive);
 if($('settingsCopyOrganizePrompt'))$('settingsCopyOrganizePrompt').addEventListener('click',()=>copyText(buildAgentOrganizePrompt(),'通用 AI 整理指令已复制。'));
 selectBridgeTab('agents');
 selectMemoriesTab('timeline');
 selectSettingsTab('appearance');
 setImportDrawerOpen(false);
 window.addEventListener('pagehide',()=>{if(token)lock()});
 window.addEventListener('pageshow',event=>{if(event.persisted)lock()});
 activate();
})();
