import {translateKey} from "./translations.js";
import {createOrganizationUI} from "./organization-ui.js";
import {createEvidenceUI} from "./evidence-ui.js";
import {createVersionsUI} from "./versions-ui.js";
import {createDiagnosticsUI} from "./diagnostics-ui.js";
import {createBatchUI} from "./batch-ui.js";
import {createTaxonomyUI} from "./taxonomy-ui.js";
import {createPlanUI} from "./plan-ui.js";
const $ = id => document.getElementById(id);
let lang = "en", csrf = "", parent = ".", term = "", after = null, scanId = null, lastReport = null;
let sessionEpoch = 0, viewEpoch = 0, scopeEpoch = 0;
let loginReady=false, loginBusy=false;
function loginControls(){const disabled=!loginReady||loginBusy;$("token").disabled=disabled;$("login-submit").disabled=disabled;}
let policyData=null, proposal=null, previewEpoch=0, compareEpoch=0, compareAfter=null, compareData=null;
let job = null, operation = null, driveRequested = false;
const t = key => translateKey(lang, key);
const controllerServices = {$, t, focusResult, closeResult, make: (...args)=>make(...args), metric, api, analysis, run, renderJob,
  getOperation:()=>operation, getJob:()=>job, getScanId:()=>scanId, getScopeDigest:()=>lastReport?.scope_digest, getLanguage:()=>lang};
const organizationUI = createOrganizationUI(controllerServices);
const evidenceUI = createEvidenceUI(controllerServices);
const versionsUI = createVersionsUI(controllerServices);
const diagnosticsUI = createDiagnosticsUI({...controllerServices,getParent:()=>parent,getTerm:()=>term});
const batchUI = createBatchUI(controllerServices);
const taxonomyUI = createTaxonomyUI(controllerServices);
const planUI = createPlanUI(controllerServices);
const {clearOrganization, renderOrganization, renderAnswer} = organizationUI;
const {supportedExtension,renderFormatCapabilities,clearPermissions,clearExtraction,clearSaved,clearDependencies,
  renderPermissions,renderExtraction,renderSaved,renderDependencies,extractItem,openSaved,openDependencies} = evidenceUI;
const {clearVersions,renderVersions,openVersions} = versionsUI;
function clearEvidence(){clearPermissions();clearExtraction();clearSaved();clearDependencies();clearVersions();clearOrganization();batchUI.clear();taxonomyUI.clear();planUI.clear();}
const msg = value => { $("message").textContent = value; };
const make = (tag, text, cls) => {const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node;};
function translated(tag,key){const node=make(tag,t(key));node.dataset.t=key;return node;}
function focusResult(titleId,trigger){
  const heading=$(titleId);
  if(!heading||heading.closest("[hidden]"))return;
  if(trigger&&document.activeElement!==trigger&&document.activeElement!==document.body)return;
  heading.focus();
}
function closeResult(clear){clear();focusResult("explore-title");}
function translate(){document.documentElement.lang=lang;$("workspace-nav").setAttribute("aria-label",t("workspaceSections"));document.querySelectorAll("[data-t]").forEach(node=>{node.textContent=t(node.dataset.t);});$("term").placeholder=t("search");$("term").setAttribute("aria-label",t("search"));$("path").textContent=term?t("search")+": "+term:parent;for(const cell of $("entries").querySelectorAll("[data-size]"))cell.textContent=Number(cell.dataset.size).toLocaleString(lang);if(lastReport)renderReport(lastReport);renderJob();renderPolicies();renderProposal();renderComparisonSummary();renderPermissions();renderExtraction();renderSaved();renderDependencies();renderVersions();renderFormatCapabilities();renderOrganization();renderAnswer();diagnosticsUI.render();batchUI.render();taxonomyUI.render();planUI.render();const all=$("policy-root").querySelector("option[value=\"\"]");if(all)all.textContent=t("allRoots");}
async function api(path, body) {
  const epoch=sessionEpoch, scope=scopeEpoch;
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-CSRF-Token":csrf};options.body=JSON.stringify(body);}
  const response=await fetch(path,options);
  const data=await response.json();
  if(epoch!==sessionEpoch)throw new Error("session_changed");
  if(scope!==scopeEpoch)throw new Error("scope_changed");
  if(!response.ok){if(response.status===401 && path!=="/api/session"){showLogin();}throw new Error(data.error||data.detail||"request_failed");}
  if(body!==undefined&&["/api/taxonomy/approve","/api/context/revise","/api/context/reentry/approve"].includes(path))planUI.clear();
  return data;
}
function showLogin(){
  sessionEpoch++;scopeEpoch++;viewEpoch++;csrf="";lastReport=null;scanId=null;parent=".";term="";after=null;
  job=null;operation=null;driveRequested=false;diagnosticsUI.clear();renderJob();
  $("workspace").hidden=true;$("login").hidden=false;$("token").value="";$("term").value="";
  for(const id of ["root","policy-root","compare-root","compare-base","compare-target","metrics","entries","duplicate-results","policy-rules"])$(id).replaceChildren();
  evidenceUI.setCapabilities(null,null);policyData=null;$("policy-revision").textContent="";$("policy-pattern").value="";clearProposal();clearComparison();clearEvidence();
  renderEfficiency(null);$("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
  $("duplicate-panel").hidden=true;$("more").hidden=true;loginControls();msg("");
}
function showWorkspace(){ $("workspace").hidden=false;$("login").hidden=true;}
function metric(label,value){const node=make("div","","metric");node.append(make("span",t(label)),make("strong",String(value)));return node;}
function renderEfficiency(data){const node=$("metadata-efficiency");node.hidden=!data?.metadata_efficiency;node.textContent=data?.metadata_efficiency?t("efficiencyHint")+": "+Object.entries(data.metadata_efficiency).map(([k,v])=>t(k)+": "+v.toLocaleString(lang)).join(" · "):"";}
function renderReport(data){renderEfficiency(data);lastReport=data;$("metrics").replaceChildren(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_file_bytes.toLocaleString(lang)),metric("status",t(data.status)));$("coverage").textContent="ACL: "+t("unknown")+" · "+t("unknown")+" (content)";$("issues").textContent=t("issues")+": "+(Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")||"0");}
async function refresh(){
  const epoch=sessionEpoch, scope=scopeEpoch;
  diagnosticsUI.clear();batchUI.clear();taxonomyUI.clear();planUI.clear();
  try{
    const data=await api("/api/report");renderReport(data);scanId=data.scan_id;await loadPage(true);
  }catch(error){
    if(epoch!==sessionEpoch||scope!==scopeEpoch)return;
    lastReport=null;scanId=null;viewEpoch++;$("more").hidden=true;clearEvidence();
    renderEfficiency(null);$("metrics").replaceChildren(make("p",t("noScan")));$("entries").replaceChildren();
    $("coverage").textContent="";$("issues").textContent="";msg(error.message);
  }
}
async function setup(){
  const epoch=sessionEpoch;
  operation="setup";renderJob();
  try{
    const data=await api("/api/config");
    evidenceUI.setCapabilities(data.extraction,data.sensitivity_review);
    for(const id of ["root","policy-root","compare-root"]){$(""+id).replaceChildren(...data.roots.map(r=>{const option=make("option",String(r.index+1)+": "+r.name);option.value=r.index;return option;}));}
    const all=make("option",t("allRoots"));all.value="";$("policy-root").prepend(all);$("policy-root").value="";
    await refresh();
    await refreshPolicies();await refreshHistory();
    try{await refreshJobs();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
    if(epoch===sessionEpoch)showWorkspace();
  }finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearResults(){diagnosticsUI.clear();parent=".";term="";after=null;$("term").value="";$("duplicate-panel").hidden=true;$("duplicate-results").replaceChildren();clearEvidence();}
async function loadPage(reset){
  const view=++viewEpoch;
  if(reset){diagnosticsUI.clear();after=null;$("entries").replaceChildren();}
  $("more").hidden=true;
  const params=new URLSearchParams({root:$("root").value,limit:"100",after:after||""});
  if(scanId)params.set("scan_id",scanId);
  if(term)params.set("term",term);else params.set("parent",parent);
  const data=await api((term?"/api/search":"/api/tree")+"?"+params.toString());
  if(view!==viewEpoch)return;
  scanId=data.scan_id;after=data.next_after;
  $("path").textContent=term?t("search")+": "+term:parent;
  $("up").disabled=Boolean(term)||parent===".";
  $("more").hidden=!after;
  for(const item of data.items){
    const tr=document.createElement("tr"), name=document.createElement("td");
    if(item.kind==="directory"){const button=make("button",item.relative_path);button.type="button";button.addEventListener("click",()=>{parent=item.relative_path;term="";$("term").value="";run(()=>loadPage(true));});name.append(button);}
    else name.textContent=item.relative_path;
    const action=document.createElement("td");
    if(item.kind==="file"&&supportedExtension(item.relative_path)){
      const button=translated("button",/\.(txt|md|markdown)$/i.test(item.relative_path)?"analyzeText":"analyzeDocument");button.type="button";button.className="extract-action";
      button.disabled=operation!==null||job?.state==="active";
      button.addEventListener("click",()=>run(()=>extractItem(item,data.scan_id,Number(data.root_index),button)));
      action.append(button);
      const saved=translated("button","savedEvidence");saved.type="button";saved.className="extract-action secondary";
      saved.disabled=operation!==null||job?.state==="active";
      saved.addEventListener("click",()=>run(()=>openSaved(item,data.scan_id,Number(data.root_index),saved)));
      action.append(saved,batchUI.selectionButton(item,data.scan_id,Number(data.root_index)));
    }
    if(item.kind==="file"||item.kind==="directory"){
      const deps=translated("button","dependenciesAction");deps.type="button";deps.className="extract-action secondary";
      deps.disabled=operation!==null||job?.state==="active";
      deps.addEventListener("click",()=>run(()=>openDependencies(item,data.scan_id,Number(data.root_index),deps)));
      action.append(deps);
    }
    if(item.kind==="file"){
      const versions=translated("button","versionsAction");versions.type="button";versions.className="extract-action secondary";
      versions.disabled=operation!==null||job?.state==="active";
      versions.addEventListener("click",()=>run(()=>openVersions(item,data.scan_id,Number(data.root_index),versions)));
      action.append(versions);
    }
    const size=make("td",item.size===null?"—":item.size.toLocaleString(lang));if(item.size!==null)size.dataset.size=String(item.size);
    tr.append(name,translated("td",item.kind),size,action);$("entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=translated("td","empty");td.colSpan=4;tr.append(td);$("entries").append(tr);}
}
function renderDuplicates(data){$("duplicate-panel").hidden=false;const output=$("duplicate-results");output.replaceChildren();if(data.status==="partial")output.append(make("p",t("duplicatePartial")+": "+Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")));if(!data.groups.length)output.append(make("p",t("noGroups")));for(const group of data.groups){const box=make("div","","group");box.append(make("strong",group.parent+" · "+group.size+" "+t("size")));for(const item of group.items)box.append(make("p",item.path));output.append(box);}}
async function run(task){
  const epoch=sessionEpoch;
  try{msg("");await task();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
}
function renderJob(){
  const active=job?.state==="active", busy=operation!==null;
  $("job-panel").hidden=!job;
  $("scan").disabled=busy||active;
  diagnosticsUI.updateControls(busy);
  batchUI.updateControls(busy,active);
  taxonomyUI.updateControls(busy,active,Boolean(lastReport));
  planUI.updateControls(busy,active,Boolean(lastReport));
  organizationUI.updateControls(busy,active,lastReport);
  evidenceUI.updateControls(busy,active,lastReport);
  versionsUI.updateControls(busy,active);
  $("duplicates").disabled=busy||active||!lastReport;
  $("policy-preview").disabled=busy||active||!lastReport;
  $("policy-approve").disabled=busy||active||!proposal;
  $("compare").disabled=busy||$("compare-base").options.length<2;
  $("pause").hidden=operation!=="scan";
  $("pause").disabled=!driveRequested;
  $("resume").hidden=!active||busy;
  $("cancel").hidden=!active||busy;
  $("job-progress").textContent=job?[
    t(active&&operation==="scan"&&driveRequested?"running":job.state),
    t("discovered")+": "+job.discovered.toLocaleString(lang),
    t("attempted")+": "+job.attempted.toLocaleString(lang),
    t("pending")+": "+job.pending.toLocaleString(lang),
    t("checkpoints")+": "+job.checkpoints.toLocaleString(lang)
  ].join(" · "):"";
}
async function refreshJobs(){
  const data=await api("/api/jobs");
  job=data.jobs.find(item=>item.state==="active")||data.jobs[0]||null;
  renderJob();
}
async function driveScan(create){
  if(operation!==null)return;
  const epoch=sessionEpoch;
  diagnosticsUI.clear();batchUI.clear();taxonomyUI.clear();planUI.clear();clearOrganization();operation="scan";driveRequested=true;renderJob();
  try{
    if(create){
      job=await api("/api/jobs/start",{});
      renderJob();
    }
    while(epoch===sessionEpoch&&driveRequested&&job?.state==="active"){
      job=await api("/api/jobs/"+encodeURIComponent(job.scan_id)+"/step",{batch_size:100});
      renderJob();
    }
    if(epoch===sessionEpoch&&job?.state==="finished"){
      clearResults();clearProposal();clearComparison();await refresh();await refreshHistory();
    }
  }catch(error){
    if(epoch===sessionEpoch){
      try{await refreshJobs();}catch{}
      throw error;
    }
  }finally{
    if(epoch===sessionEpoch){operation=null;driveRequested=false;renderJob();}
  }
}
async function cancelScan(){
  if(operation!==null||job?.state!=="active"||!window.confirm(t("cancelConfirm")))return;
  const epoch=sessionEpoch;
  diagnosticsUI.clear();operation="cancel";renderJob();
  try{
    job=await api("/api/jobs/"+encodeURIComponent(job.scan_id)+"/cancel",{});
  }finally{
    if(epoch===sessionEpoch){operation=null;renderJob();}
  }
}
async function analysis(task){
  if(operation!==null)return;
  const epoch=sessionEpoch;operation="analysis";renderJob();msg(t("busy"));
  try{await task();if(epoch===sessionEpoch)msg("");}
  finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearProposal(){
  previewEpoch++;proposal=null;
  $("policy-impact").hidden=true;$("policy-counts").textContent="";
  $("policy-examples").replaceChildren();$("policy-digest").textContent="";
  $("policy-approve").disabled=true;
}
function renderPolicies(){
  if(!policyData)return;
  $("policy-revision").textContent=t("managedRevision")+": "+policyData.managed_revision;
  const rows=[];
  const rootName=index=>index===null||index===undefined?t("allRoots"):
    ($("policy-root").querySelector('option[value="'+String(index)+'"]')?.textContent||String(index+1));
  for(const rule of policyData.legacy_scan_rules){
    const tr=document.createElement("tr");tr.append(make("td",t("legacy")),make("td",t("allRoots")),make("td",t("rule_"+rule.kind)),make("td",rule.pattern));rows.push(tr);
  }
  for(const rule of policyData.deny_rules){
    const tr=document.createElement("tr");tr.append(make("td",t("op_"+rule.operation)),make("td",rootName(rule.root_index)),make("td",t("rule_"+rule.kind)),make("td",rule.pattern));rows.push(tr);
  }
  if(!rows.length){const tr=document.createElement("tr"),td=make("td",t("noRules"));td.colSpan=4;tr.append(td);rows.push(tr);}
  $("policy-rules").replaceChildren(...rows);
}
async function refreshPolicies(){policyData=await api("/api/policies");renderPolicies();}
function renderProposal(){
  if(!proposal)return;
  $("policy-impact").hidden=false;
  $("policy-counts").textContent=[
    t(proposal.status),t("examined")+": "+proposal.examined,
    t("files")+": "+proposal.counts.files,t("folders")+": "+proposal.counts.directories,
    t("other")+": "+proposal.counts.other
  ].join(" · ");
  $("policy-examples").replaceChildren(...proposal.examples.map(item=>make("li",String(item.root_index+1)+": "+item.path)));
  $("policy-digest").textContent=proposal.approval_digest;
}
async function previewPolicy(){
  if(operation!==null||job?.state==="active")return;
  clearProposal();const stamp=previewEpoch;
  const body={operation:$("policy-operation").value,kind:$("policy-kind").value,pattern:$("policy-pattern").value};
  if($("policy-root").value!=="")body.root_index=Number($("policy-root").value);
  const result=await api("/api/policies/preview",body);
  if(stamp!==previewEpoch)return;
  proposal=result;renderProposal();renderJob();
}
async function approvePolicy(){
  if(operation!==null||!proposal||job?.state==="active"||!window.confirm(t("approvalConfirm")))return;
  const accepted=proposal, epoch=sessionEpoch;
  operation="policy";renderJob();
  try{
    await api("/api/policies/approve",{...accepted.rule,approval_digest:accepted.approval_digest,confirmed:true});
    scopeEpoch++;viewEpoch++;lastReport=null;scanId=null;job=null;
    clearResults();clearProposal();clearComparison();
    $("metrics").replaceChildren();renderEfficiency(null);$("entries").replaceChildren();
    $("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
    $("more").hidden=true;$("policy-pattern").value="";
    $("compare-base").replaceChildren();$("compare-target").replaceChildren();
    await refreshPolicies();await refreshJobs();await refresh();await refreshHistory();
    msg(t("approvedRescan"));
  }catch(error){
    if(epoch===sessionEpoch&&["stale_policy_preview","stale_policy_revision","no_scan_for_current_scope","policy_already_present"].includes(error.message)){
      // The visible inventory may belong to a superseded scope or scan.
      // Clear it, rather than allowing another approval of stale evidence.
      showLogin();msg(t("stalePolicyReload"));
      return;
    }
    throw error;
  }finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearComparison(){
  compareEpoch++;compareAfter=null;compareData=null;
  $("compare-results").hidden=true;$("compare-counts").replaceChildren();$("compare-entries").replaceChildren();$("compare-more").hidden=true;
}
async function refreshHistory(){
  clearComparison();
  const base=$("compare-base"),target=$("compare-target");
  base.replaceChildren();target.replaceChildren();
  if(!lastReport){renderJob();return;}
  const data=await api("/api/history");
  for(const scan of data.scans.filter(item=>item.status==="completed")){
    for(const select of [base,target]){
      const option=make("option",scan.started_at+" · "+scan.scan_id.slice(0,8));
      option.value=scan.scan_id;select.append(option);
    }
  }
  if(base.options.length>1)base.selectedIndex=1;
  renderJob();
}
function renderComparisonSummary(){
  if(!compareData)return;
  $("compare-counts").replaceChildren(...["added","missing","metadata_changed"].map(key=>metric(key,compareData.counts[key])));
}
async function loadComparison(reset){
  if(reset)clearComparison();
  const stamp=++compareEpoch;
  const params=new URLSearchParams({base_id:$("compare-base").value,target_id:$("compare-target").value,root:$("compare-root").value,limit:"100",after:compareAfter||""});
  $("compare-more").hidden=true;
  const data=await api("/api/compare?"+params.toString());
  if(stamp!==compareEpoch)return;
  compareData=data;compareAfter=data.next_after;
  $("compare-results").hidden=false;renderComparisonSummary();
  for(const item of data.items){
    const tr=document.createElement("tr");
    tr.append(make("td",item.relative_path),make("td",t(item.change)),make("td",item.old_size===null?"—":String(item.old_size)),make("td",item.new_size===null?"—":String(item.new_size)));
    $("compare-entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=make("td",t("noComparison"));td.colSpan=4;tr.append(td);$("compare-entries").append(tr);}
  $("compare-more").hidden=!compareAfter;
}
$("policy-form").addEventListener("submit",event=>{event.preventDefault();run(previewPolicy);});
$("policy-form").addEventListener("input",clearProposal);
$("policy-approve").addEventListener("click",()=>run(approvePolicy));
$("compare-form").addEventListener("submit",event=>{event.preventDefault();run(()=>loadComparison(true));});
$("compare-form").addEventListener("change",clearComparison);
$("compare-more").addEventListener("click",()=>run(()=>loadComparison(false)));
$("lang").addEventListener("change",()=>{lang=$("lang").value;translate();});
$("login-form").addEventListener("submit",event=>{
  event.preventDefault();
  if(!loginReady||loginBusy)return;
  loginBusy=true;loginControls();
  run(async()=>{
    try{const token=$("token").value;$("token").value="";csrf=(await api("/api/session",{token})).csrf;await setup();}
    finally{loginBusy=false;loginControls();}
  });
});
$("logout").addEventListener("click",()=>run(async()=>{await api("/api/logout",{});showLogin();}));
$("scan").addEventListener("click",()=>run(()=>driveScan(true)));
$("resume").addEventListener("click",()=>run(()=>driveScan(false)));
$("pause").addEventListener("click",()=>{driveRequested=false;renderJob();});
$("cancel").addEventListener("click",()=>run(cancelScan));
$("duplicates").addEventListener("click",()=>{if(window.confirm(t("confirm")))run(()=>analysis(async()=>{renderDuplicates(await api("/api/duplicates",{confirmed:true}));focusResult("duplicate-title",$("duplicates"));}));});
for(const button of $("workspace-nav").querySelectorAll("[data-jump]"))button.addEventListener("click",()=>focusResult(button.dataset.jump,button));
$("root").addEventListener("change",()=>{clearResults();run(()=>loadPage(true));});
$("up").addEventListener("click",()=>{parent=parent.includes("/")?parent.slice(0,parent.lastIndexOf("/")):".";run(()=>loadPage(true));});
$("search-form").addEventListener("submit",event=>{event.preventDefault();term=$("term").value.trim();run(()=>loadPage(true));});
$("clear").addEventListener("click",()=>{term="";$("term").value="";run(()=>loadPage(true));});
$("more").addEventListener("click",()=>run(()=>loadPage(false)));
translate();
(async()=>{try{csrf=(await api("/api/session")).csrf;await setup();}catch{showLogin();}finally{loginReady=true;loginControls();}})();
