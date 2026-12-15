import {translateKey,translateError} from "./translations.js";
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
let workspaceView="explore-title", mapMode="outline", mapEpoch=0, mapSelection=null;
const MAP_LIMIT=180, MAP_BATCH=10;
function loginControls(){const disabled=!loginReady||loginBusy;$("token").disabled=disabled;$("login-submit").disabled=disabled;}
let policyData=null, proposal=null, previewEpoch=0, compareEpoch=0, compareAfter=null, compareData=null;
let job = null, operation = null, driveRequested = false;
const t = key => translateKey(lang, key);
const controllerServices = {$, t, focusResult, closeResult, setPair, renderPairs, make: (...args)=>make(...args), metric, api, analysis, run, renderJob,
  getOperation:()=>operation, getJob:()=>job, getScanId:()=>scanId, getScopeDigest:()=>lastReport?.scope_digest, getLanguage:()=>lang};
const organizationUI = createOrganizationUI(controllerServices);
const evidenceUI = createEvidenceUI(controllerServices);
const versionsUI = createVersionsUI(controllerServices);
const diagnosticsUI = createDiagnosticsUI({...controllerServices,getParent:()=>parent,getTerm:()=>term});
const batchUI = createBatchUI({...controllerServices,openSaved:evidenceUI.openSaved});
const taxonomyUI = createTaxonomyUI(controllerServices);
const planUI = createPlanUI(controllerServices);
const {clearOrganization, renderOrganization, renderAnswer} = organizationUI;
const {supportedExtension,renderFormatCapabilities,clearPermissions,clearExtraction,clearSaved,clearDependencies,
  renderPermissions,renderExtraction,renderSaved,renderDependencies,extractItem,openSaved,openDependencies} = evidenceUI;
const {clearVersions,renderVersions,openVersions} = versionsUI;
function clearEvidence(){clearPermissions();clearExtraction();clearSaved();clearDependencies();clearVersions();clearOrganization();batchUI.clear();taxonomyUI.clear();planUI.clear();}
let messageErrorKey = null;
const msg = value => {
  const staleContext = value === "stale_context_revision";
  const translated = translateError(lang, value);
  messageErrorKey = staleContext ? "staleContextRevision" : translated !== value ? value : null;
  $("message").textContent = staleContext ? t(messageErrorKey) : translated;
};
const make = (tag, text, cls) => {const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node;};
function translated(tag,key){const node=make(tag,t(key));node.dataset.t=key;return node;}
// The existing canonical text editor remains the source of truth. Guided
// controls never bypass its input invalidation, preview or approval.
function setPair(id,key,value){
  const field=$(id),lines=field.value.split("\n").map(line=>line.trim()).filter(Boolean);
  if(!key||!value||/[=\r\n]/.test(key)||/[\r\n]/.test(value))return false;
  const next=lines.filter(line=>line.split("=")[0].trim()!==key);
  next.push(key+"="+value);
  const raw=next.join("\n");
  if(raw.length>field.maxLength)return false;
  field.value=raw;field.dispatchEvent(new Event("input",{bubbles:true}));return true;
}
function renderPairs(fieldId,outputId){
  const field=$(fieldId),out=$(outputId);out.replaceChildren();
  const lines=field.value.split("\n").map(line=>line.trim()).filter(Boolean);
  for(const [index,line] of lines.entries()){
    const item=make("div","","guided-pair"),remove=make("button","×","secondary pair-remove");
    remove.type="button";remove.disabled=field.disabled;
    remove.title=t("workflowRemove");remove.setAttribute("aria-label",t("workflowRemove")+" "+line);
    const equals=line.indexOf("=");
    item.append(make("strong",equals<0?line:line.slice(0,equals),"pair-key"));
    if(equals>=0)item.append(make("span","→","pair-arrow"),make("span",line.slice(equals+1),"pair-value"));
    remove.addEventListener("click",()=>{
      if(field.disabled)return;
      const current=field.value.split("\n").map(value=>value.trim()).filter(Boolean);
      if(current[index]!==line)return;
      field.value=current.filter((_,i)=>i!==index).join("\n");
      field.dispatchEvent(new Event("input",{bubbles:true}));
    });
    item.append(remove);out.append(item);
  }
  if(!lines.length)out.append(make("p",t("workflowNoPairs"),"sub"));
}
function updateActionHints(){
  for(const button of $("workspace-nav").querySelectorAll("button")){
    const label=button.querySelector("[data-t]");
    if(label){button.title=t(label.dataset.t);button.setAttribute("aria-label",button.title);}
  }
  for(const id of ["map-smaller","map-larger","map-reset","up","clear"]){
    const button=$(id);button.title=t(button.dataset.t);button.setAttribute("aria-label",button.title);
  }
}
function goTo(view,trigger){
  selectView(view);focusResult(view,trigger);
  // Only an explicit navigation enters the next read-only editor.
  const editor=view==="taxonomy-title"?["taxonomy-panel","taxonomy-load"]:
    view==="plan-title"?["plan-panel","plan-load"]:null;
  if(editor&&$(editor[0]).hidden&&!$(editor[1]).disabled)$(editor[1]).click();
}
// Preserve the existing controllers and DOM identities; navigation changes
// presentation only. The comprehensive layout remains available explicitly.
const sectionViews=new Map();
for(const button of $("workspace-nav").querySelectorAll("[data-jump]")){
  const section=$(button.dataset.jump).closest("section");
  sectionViews.set(section,button.dataset.jump);
}
sectionViews.set($("duplicate-panel"),"overview-title");
for(const id of ["permissions-panel","extraction-panel","saved-evidence-panel","dependencies-panel","versions-panel"])
  $(id==="dependencies-panel"?"explore-dependency-graph":"explore-results").append($(id));

function selectView(view){
  workspaceView=view;
  $("workspace").classList.toggle("all-sections",view==="all");
  $("workspace").classList.toggle("focused-explore",view==="explore-title");
  for(const [section,key] of sectionViews)
    section.classList.toggle("view-inactive",view!=="all"&&key!==view&&
      !(key==="overview-title"&&view==="explore-title"));
  for(const button of $("workspace-nav").querySelectorAll("[data-jump]"))
    button.setAttribute("aria-current",String(button.dataset.jump===view));
  $("all-sections").setAttribute("aria-pressed",String(view==="all"));
  const audit=view==="overview-title";
  $(audit?"audit-diagnostics-slot":"explore-diagnostics-slot").append($("explore-diagnostics"));
  $("explore-diagnostics").open=audit||view==="all";
  diagnosticsUI.render();
  for(const details of document.querySelectorAll(".advanced-editor,.technical-detail"))details.open=view==="all";
  setMapMode(mapMode);
}
function setMapMode(mode){
  mapMode=mode;
  $("map-mode").setAttribute("aria-pressed",String(mode==="visual"));
  $("outline-mode").setAttribute("aria-pressed",String(mode==="outline"));
  $("list-mode").setAttribute("aria-pressed",String(mode==="list"));
  $("map-panel").hidden=workspaceView==="all"||mode==="list";
  $("list-panel").classList.toggle("view-inactive",workspaceView!=="all"&&mode!=="list");
  $("map-selection").hidden=workspaceView==="all"||mode==="list";
  $("map-panel").classList.toggle("outline-mode",mode==="outline");
  $("map-view-title").dataset.t=mode==="outline"?"mapOutline":"mapVisual";
  $("map-view-title").textContent=t($("map-view-title").dataset.t);
  $("map-canvas").setAttribute("aria-label",$("map-view-title").textContent);
}
function focusResult(titleId,trigger){
  const heading=$(titleId);
  if(!heading||heading.closest("[hidden]"))return;
  if(trigger&&document.activeElement!==trigger&&document.activeElement!==document.body)return;
  if(heading.closest(".view-inactive")){
    const section=[...sectionViews.keys()].find(node=>node.contains(heading));
    if(section)selectView(sectionViews.get(section));
  }
  heading.focus();
}
function closeResult(clear){clear();focusResult("explore-title");}
function translate(){document.documentElement.lang=lang;if(messageErrorKey)$("message").textContent=messageErrorKey==="staleContextRevision"?t(messageErrorKey):translateError(lang,messageErrorKey);$("workspace-nav").setAttribute("aria-label",t("workspaceSections"));document.querySelectorAll("[data-t]").forEach(node=>{node.textContent=t(node.dataset.t);});$("term").placeholder=t("search");$("term").setAttribute("aria-label",t("search"));$("path").textContent=term?t("search")+": "+term:parent;for(const cell of $("entries").querySelectorAll("[data-size]"))cell.textContent=Number(cell.dataset.size).toLocaleString(lang);if(lastReport)renderReport(lastReport);renderJob();renderPolicies();renderProposal();renderComparisonSummary();renderPermissions();renderExtraction();renderSaved();renderDependencies();renderVersions();renderFormatCapabilities();renderOrganization();renderAnswer();diagnosticsUI.render();batchUI.render();taxonomyUI.render();planUI.render();const all=$("policy-root").querySelector("option[value=\"\"]");if(all)all.textContent=t("allRoots");$("map-canvas").setAttribute("aria-label",t(mapMode==="outline"?"mapOutline":"mapVisual"));updateMapCount();renderMapMeta();renderInspectorLayout();updateActionHints();renderTheme();renderTreeMetrics();for(const trigger of document.querySelectorAll(".help-trigger")){trigger.title=t(trigger.dataset.helpLabel);trigger.setAttribute("aria-label",trigger.title);} $("guide-open").title=t("guideTitle");$("list-mode").title=t("tableView");}
async function api(path, body) {
  const epoch=sessionEpoch, scope=scopeEpoch;
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-CSRF-Token":csrf};options.body=JSON.stringify(body);}
  if(body!==undefined&&(["/api/evidence/record","/api/evidence/review"].includes(path)||
     /^\/api\/extraction-batches\/[^/]+\/step$/.test(path)))batchUI.clearReviewQueue();
  const response=await fetch(path,options);
  const data=await response.json();
  if(epoch!==sessionEpoch)throw new Error("session_changed");
  if(scope!==scopeEpoch)throw new Error("scope_changed");
  if(!response.ok){if(response.status===401 && path!=="/api/session"){showLogin();}throw new Error(data.error||data.detail||"request_failed");}
  if(body!==undefined&&["/api/taxonomy/approve","/api/context/revise","/api/context/reentry/approve"].includes(path))planUI.clear();
  return data;
}
function showLogin(){
  resetInspectorLayout();resetMapZoom();
  clearMap();sessionEpoch++;scopeEpoch++;viewEpoch++;csrf="";lastReport=null;scanId=null;parent=".";term="";after=null;
  job=null;operation=null;driveRequested=false;diagnosticsUI.clear();renderJob();
  $("workspace").hidden=true;$("login").hidden=false;$("token").value="";$("term").value="";
  for(const id of ["root","policy-root","compare-root","compare-base","compare-target","metrics","entries","duplicate-results","policy-rules"])$(id).replaceChildren();
  evidenceUI.setCapabilities(null,null);batchUI.setReviewCapabilities(null);policyData=null;$("policy-revision").textContent="";$("policy-pattern").value="";clearProposal();clearComparison();clearEvidence();
  renderEfficiency(null);$("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
  $("duplicate-panel").hidden=true;$("more").hidden=true;setInventoryLoading(false);loginControls();msg("");
}
function showWorkspace(){mapMode="outline";selectView("explore-title");$("workspace").hidden=false;$("login").hidden=true;}
function metric(label,value){const node=make("div","","metric");node.append(make("span",t(label)),make("strong",String(value)));return node;}
function renderEfficiency(data){const node=$("metadata-efficiency");node.hidden=!data?.metadata_efficiency;node.textContent=data?.metadata_efficiency?t("efficiencyHint")+": "+Object.entries(data.metadata_efficiency).map(([k,v])=>t(k)+": "+v.toLocaleString(lang)).join(" · "):"";}
function renderInventoryProvenance(){$("inventory-provenance").hidden=!(lastReport&&job&&job.scan_id!==lastReport.scan_id);}
function renderReport(data){renderEfficiency(data);lastReport=data;renderInventoryProvenance();$("metrics").replaceChildren(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_file_bytes.toLocaleString(lang)),metric("status",t(data.status)));$("coverage").textContent="ACL: "+t("unknown")+" · "+t("unknown")+" ("+t("coverageContent")+")";$("issues").textContent=t("issues")+": "+(Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")||"0");}
async function refresh(){
  const epoch=sessionEpoch, scope=scopeEpoch;
  clearMap();diagnosticsUI.clear();batchUI.clear();taxonomyUI.clear();planUI.clear();
  try{
    const data=await api("/api/report");renderReport(data);scanId=data.scan_id;await loadPage(true);
  }catch(error){
    if(epoch!==sessionEpoch||scope!==scopeEpoch)return;
    lastReport=null;scanId=null;renderInventoryProvenance();viewEpoch++;$("more").hidden=true;clearEvidence();
    renderEfficiency(null);$("metrics").replaceChildren(translated("p","noScan"));$("entries").replaceChildren();
    $("coverage").textContent="";$("issues").textContent="";setInventoryLoading(false);msg(error.message==="no_scan_for_current_scope"?"":error.message);
  }
}
async function setup(){
  const epoch=sessionEpoch;
  operation="setup";renderJob();
  try{
    const data=await api("/api/config");
    evidenceUI.setCapabilities(data.extraction,data.sensitivity_review);
    batchUI.setReviewCapabilities(data.sensitivity_review);
    for(const id of ["root","policy-root","compare-root"]){$(""+id).replaceChildren(...data.roots.map(r=>{const option=make("option",String(r.index+1)+": "+r.name);option.value=r.index;return option;}));}
    const all=make("option",t("allRoots"));all.value="";$("policy-root").prepend(all);$("policy-root").value="";
    await refresh();
    await refreshPolicies();await refreshHistory();
    try{await refreshJobs();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
    if(epoch===sessionEpoch)showWorkspace();
  }finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearResults(){clearMap();diagnosticsUI.clear();parent=".";term="";after=null;$("term").value="";$("duplicate-panel").hidden=true;$("duplicate-results").replaceChildren();clearEvidence();}
function setInventoryLoading(loading){
  $("inventory-loading").hidden=!loading;
  $("entries").setAttribute("aria-busy",String(loading));
}
async function loadPage(reset){
  const view=++viewEpoch;
  if(reset){
    clearMap();diagnosticsUI.clear();after=null;$("entries").replaceChildren();
    $("path").textContent=term?t("search")+": "+term:parent;
  }
  $("more").hidden=true;setInventoryLoading(true);
  const params=new URLSearchParams({root:$("root").value,limit:"100",after:after||"",summaries:"true"});
  if(scanId)params.set("scan_id",scanId);
  if(term)params.set("term",term);else params.set("parent",parent);
  let data;
  try{
    data=await api((term?"/api/search":"/api/tree")+"?"+params.toString());
  }catch(error){
    if(view!==viewEpoch)return;
    throw error;
  }finally{
    if(view===viewEpoch)setInventoryLoading(false);
  }
  if(view!==viewEpoch)return;
  scanId=data.scan_id;after=data.next_after;
  $("path").textContent=term?t("search")+": "+term:parent;
  $("up").disabled=Boolean(term)||parent===".";
  $("more").hidden=!after;
  if(reset)renderMap(data);
  for(const item of data.items){
    const tr=document.createElement("tr"), name=document.createElement("td");
    if(item.kind==="directory"){const button=make("button",item.relative_path);button.type="button";button.addEventListener("click",()=>{parent=item.relative_path;term="";$("term").value="";run(()=>loadPage(true));});name.append(button);}
    else name.textContent=item.relative_path;
    const action=document.createElement("td");
    fillItemActions(action,item,data);
    const size=make("td",item.size===null?"—":item.size.toLocaleString(lang));if(item.size!==null)size.dataset.size=String(item.size);
    tr.append(name,translated("td",item.kind),size,action);$("entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=translated("td","empty");td.colSpan=4;tr.append(td);$("entries").append(tr);}
}
function fillItemActions(action,item,data){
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
}
function updateMapCount(){
  $("map-count").textContent=$("map-tree").childElementCount?
    $("map-tree").querySelectorAll(".doc-map-card").length+" / "+MAP_LIMIT+" · "+t("mapCards"):"";
}
function renderMapMeta(){
  if(!mapSelection)return;
  const item=mapSelection.item;
  $("map-selection-meta").textContent=t(item.kind)+" · "+metricDescription(item).title;
}
function clearMapSelection(){
  mapSelection=null;
  $("map-selection-empty").hidden=false;$("map-selection-detail").hidden=true;
  for(const id of ["map-selection-name","map-selection-path","map-selection-meta","map-selection-actions"])$(id).replaceChildren();
  for(const card of $("map-tree").querySelectorAll("[aria-current=true]"))card.setAttribute("aria-current","false");
}
function clearMap(){
  if(mapSelection){clearPermissions();clearExtraction();clearSaved();clearDependencies();clearVersions();}
  mapEpoch++;clearMapSelection();$("map-tree").replaceChildren();
  $("map-notice").replaceChildren();resetMapScroll();updateMapCount();
}
function selectMapItem(item,data,card){
  clearMapSelection();
  clearPermissions();clearExtraction();clearSaved();clearDependencies();clearVersions();
  mapSelection={item,data};card.setAttribute("aria-current","true");
  $("map-selection-empty").hidden=true;$("map-selection-detail").hidden=false;
  $("map-selection-name").textContent=item.relative_path.split("/").at(-1);
  $("map-selection-path").textContent=item.relative_path;renderMapMeta();
  const actions=$("map-selection-actions");
  if(item.kind==="directory"){
    const open=translated("button","mapOpenFolder");open.type="button";open.className="secondary";
    open.addEventListener("click",()=>{parent=item.relative_path;term="";$("term").value="";run(()=>loadPage(true));});
    actions.append(open);
  }
  fillItemActions(actions,item,data);renderJob();
}
// Each branch requests only a small page from the same authorized inventory.
// No full-inventory download, inferred links, raw content or new API.
function mapGroup(data,path,search,seed,continuation,color,root=false){
  const list=make("ul","",search?"doc-map-matches":"doc-map-children");
  const stamp=mapEpoch,binding={scan_id:data.scan_id,root_index:Number(data.root_index)};
  let buffer=seed.slice(),cursor=continuation,initial=seed.length===0&&continuation===undefined;
  let busy=false,shown=0;
  const more=make("li","","doc-map-more"),next=translated("button","more");
  next.type="button";more.append(next);
  const current=()=>stamp===mapEpoch&&list.isConnected&&scanId===binding.scan_id&&Number($("root").value)===binding.root_index;
  function notice(key){if(current())$("map-notice").replaceChildren(translated("span",key));}
  function present(){
    if(!current())return;
    more.remove();const count=Math.min(MAP_BATCH,buffer.length,Math.max(0,MAP_LIMIT-$("map-tree").querySelectorAll(".doc-map-card").length));
    for(const item of buffer.splice(0,count)){
      const branchColor=root?(shown++%6):color;
      list.append(mapCard(item,binding,search,branchColor));
    }
    if(buffer.length||cursor||initial)list.append(more);
    else if(!list.children.length){const empty=translated("li","empty");empty.className="doc-map-empty";list.append(empty);}
    if(buffer.length&&count===0)notice("mapLimit");
    updateMapCount();
  }
  async function advance(){
    if(busy||!current())return;
    if($("map-tree").querySelectorAll(".doc-map-card").length>=MAP_LIMIT){notice("mapLimit");return;}
    busy=true;next.disabled=true;
    try{
      if(!buffer.length&&(initial||cursor)){
        const params=new URLSearchParams({root:String(binding.root_index),scan_id:binding.scan_id,limit:String(MAP_BATCH),after:cursor||"",summaries:"true"});
        params.set(search?"term":"parent",search||path);
        const page=await api((search?"/api/search":"/api/tree")+"?"+params.toString());
        if(!current()||page.scan_id!==binding.scan_id||Number(page.root_index)!==binding.root_index)return;
        buffer=page.items;cursor=page.next_after;initial=false;
      }
      if(current()){ $("map-notice").replaceChildren();present(); }
    }catch(error){if(current())notice("mapUnavailable");}
    finally{busy=false;next.disabled=false;}
  }
  next.addEventListener("click",advance);
  return {list,start:()=>{if(initial){list.append(more);advance();}else present();}};
}
const mapMetrics=new WeakMap();
function sizeLabel(value){
  if(value===null||value===undefined)return t("unknown");
  const bytes=BigInt(value),units=["B","KiB","MiB","GiB","TiB","PiB","EiB"];
  let unit=0,divisor=1n;
  while(unit<units.length-1&&bytes>=divisor*1024n){unit++;divisor*=1024n;}
  const number=unit?Number(bytes*10n/divisor)/10:Number(bytes);
  return number.toLocaleString(lang,{maximumFractionDigits:1})+" "+units[unit];
}
function metricDescription(item){
  const summary=item.descendant_summary;
  if(item.kind==="directory"){
    if(!summary)return {text:t("treeUnknownTotals"),title:t("treeUnknownTotals")};
    const lower=summary.complete?"":"≥",bytesLower=summary.bytes_complete?"":"≥";
    const text=lower+summary.directories.toLocaleString(lang)+" "+t(summary.directories===1?"treeDir":"treeDirs")+" · "+
      lower+summary.files.toLocaleString(lang)+" "+t(summary.files===1?"treeFile":"treeFiles")+" · "+
      bytesLower+sizeLabel(summary.logical_bytes)+" · "+t("treeDepth")+" "+lower+summary.max_depth;
    return {text,title:text+" · "+bytesLower+BigInt(summary.logical_bytes).toLocaleString(lang)+" B · "+t(summary.complete&&summary.bytes_complete?"treeRecordedTotals":"treeBoundedTotals")};
  }
  if(item.kind==="file"){
    const value=item.logical_bytes??item.size;
    return {text:sizeLabel(value),title:value==null?t("unknown"):BigInt(value).toLocaleString(lang)+" B"};
  }
  return {text:t(item.kind),title:t(item.kind)};
}
function updateTreeMetric(button){
  const item=mapMetrics.get(button);if(!item)return;
  const details=metricDescription(item);
  button.querySelector(".tree-metric").textContent=details.text;
  button.title=item.relative_path+" · "+details.title;
}
function renderTreeMetrics(){
  for(const button of $("map-tree").querySelectorAll(".doc-map-card"))updateTreeMetric(button);
}
function mapCard(item,data,search,color){
  const node=make("li","","doc-map-node"),button=make("button","","doc-map-card branch-"+color);
  button.type="button";button.dataset.path=item.relative_path;button.dataset.kind=item.kind;
  button.setAttribute("aria-current","false");
  button.append(make("strong",search?item.relative_path:item.relative_path.split("/").at(-1)),translated("small",item.kind),make("small","","tree-metric"));
  mapMetrics.set(button,item);updateTreeMetric(button);
  node.append(button);
  let group=null;
  if(item.kind==="directory")button.setAttribute("aria-expanded","false");
  button.addEventListener("click",()=>{
    selectMapItem(item,data,button);
    if(item.kind!=="directory")return;
    if(group){group.list.remove();group=null;button.setAttribute("aria-expanded","false");updateMapCount();return;}
    group=mapGroup(data,item.relative_path,"",[],undefined,color);
    node.append(group.list);button.setAttribute("aria-expanded","true");group.start();
  });
  return node;
}
function renderMap(data){
  const tree=$("map-tree"),root=make("div","","doc-map-origin");
  root.append(make("strong",term?term:parent==="."?$("root").selectedOptions[0]?.textContent||".":parent),
    translated("small",term?"mapSearchResults":"mapFolder"));
  const group=mapGroup(data,parent,term,data.items,data.next_after,0,true);
  tree.replaceChildren(root,group.list);group.start();
}
function renderDuplicates(data){$("duplicate-panel").hidden=false;const output=$("duplicate-results");output.replaceChildren();if(data.status==="partial")output.append(make("p",t("duplicatePartial")+": "+Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")));if(!data.groups.length)output.append(make("p",t("noGroups")));for(const group of data.groups){const box=make("div","","group");box.append(make("strong",group.parent+" · "+group.size+" "+t("size")));for(const item of group.items)box.append(make("p",item.path));output.append(box);}}
async function run(task){
  const epoch=sessionEpoch;
  try{msg("");await task();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
}
function renderJob(){
  const active=job?.state==="active", busy=operation!==null;
  $("job-panel").hidden=!job;
  renderInventoryProvenance();
  $("job-panel").classList.toggle("job-active",active);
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
function renderTheme(){
  const dark=document.documentElement.dataset.theme==="dark",button=$("theme");
  button.setAttribute("aria-pressed",String(dark));button.title=t(dark?"themeToLight":"themeToDark");
  button.setAttribute("aria-label",button.title);
}
$("theme").addEventListener("click",()=>{
  document.documentElement.dataset.theme=document.documentElement.dataset.theme==="dark"?"light":"dark";
  renderTheme();
});
document.documentElement.dataset.theme="light";
const guide=$("operator-guide");
$("guide-open").addEventListener("click",()=>guide.showModal());
$("guide-close").addEventListener("click",()=>guide.close());
guide.addEventListener("close",()=>$("guide-open").focus());
for(const trigger of document.querySelectorAll(".help-trigger")){
  const wrapper=trigger.parentElement,content=$(trigger.getAttribute("aria-controls"));
  let pinned=false;
  const show=visible=>{content.hidden=!visible;trigger.setAttribute("aria-expanded",String(visible));};
  wrapper.addEventListener("pointerenter",event=>{if(event.pointerType==="mouse")show(true);});
  wrapper.addEventListener("pointerleave",()=>{if(!pinned)show(false);});
  trigger.addEventListener("focus",()=>show(true));
  trigger.addEventListener("blur",()=>{pinned=false;show(false);});
  trigger.addEventListener("click",()=>{pinned=!pinned;show(pinned);});
  trigger.addEventListener("keydown",event=>{if(event.key==="Escape"){pinned=false;show(false);event.stopPropagation();}});
}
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
for(const button of $("workspace-nav").querySelectorAll("[data-jump]"))button.addEventListener("click",()=>goTo(button.dataset.jump,button));
for(const button of document.querySelectorAll("[data-go]"))button.addEventListener("click",()=>goTo(button.dataset.go,button));
$("all-sections").addEventListener("click",()=>selectView("all"));
$("batch-explore").addEventListener("click",()=>{selectView("explore-title");clearMapSelection();setMapMode("list");focusResult("explore-title");});
$("map-mode").addEventListener("click",()=>setMapMode("visual"));
$("outline-mode").addEventListener("click",()=>setMapMode("outline"));
$("list-mode").addEventListener("click",()=>{clearMapSelection();setMapMode("list");});
let inspectorWidth=30,inspectorExpanded=false,resizePointer=null;
const divider=$("inspector-divider"),exploreLayout=$("explore-layout");
function renderInspectorLayout(){
  exploreLayout.dataset.inspectorWidth=String(inspectorWidth);
  divider.setAttribute("aria-valuenow",String(inspectorWidth));
  divider.setAttribute("aria-valuetext",inspectorWidth+"%");
  divider.setAttribute("aria-label",t("inspectorWidth"));divider.title=t("splitterHelp");
  divider.hidden=inspectorExpanded;
  exploreLayout.classList.toggle("map-expanded",inspectorExpanded);
  const expand=$("map-expand"),key=inspectorExpanded?"mapRestore":"mapExpand";
  expand.setAttribute("aria-pressed",String(inspectorExpanded));
  expand.title=t(key);expand.setAttribute("aria-label",expand.title);
  expand.querySelector("span").dataset.t=key;expand.querySelector("span").textContent=t(key);
}
function setInspectorWidth(value){
  inspectorWidth=Math.round(Math.max(22,Math.min(48,value)));renderInspectorLayout();
}
function resetInspectorLayout(){
  resizePointer=null;exploreLayout.classList.remove("resizing-inspector");
  inspectorExpanded=false;setInspectorWidth(30);
}
divider.addEventListener("pointerdown",event=>{
  if(event.button!==0||inspectorExpanded)return;
  resizePointer=event.pointerId;divider.setPointerCapture(event.pointerId);
  exploreLayout.classList.add("resizing-inspector");event.preventDefault();divider.focus();
});
divider.addEventListener("pointermove",event=>{
  if(resizePointer!==event.pointerId)return;
  const bounds=exploreLayout.getBoundingClientRect();
  if(bounds.width)setInspectorWidth((bounds.right-event.clientX)/bounds.width*100);
});
function endResize(event){
  if(resizePointer!==event.pointerId)return;
  resizePointer=null;exploreLayout.classList.remove("resizing-inspector");
  if(divider.hasPointerCapture(event.pointerId))divider.releasePointerCapture(event.pointerId);
}
for(const type of ["pointerup","pointercancel","lostpointercapture"])divider.addEventListener(type,endResize);
divider.addEventListener("dblclick",()=>setInspectorWidth(30));
divider.addEventListener("keydown",event=>{
  const values={ArrowLeft:inspectorWidth+2,ArrowRight:inspectorWidth-2,Home:22,End:48,Enter:30};
  if(Object.hasOwn(values,event.key)){event.preventDefault();setInspectorWidth(values[event.key]);}
});
$("map-expand").addEventListener("click",()=>{inspectorExpanded=!inspectorExpanded;renderInspectorLayout();});
const mapCanvas=$("map-canvas");
let mapPan=null;
function resetMapScroll(){mapCanvas.scrollLeft=0;mapCanvas.scrollTop=0;}
function setMapZoom(value,x=mapCanvas.clientWidth/2,y=mapCanvas.clientHeight/2){
  const next=Math.max(50,Math.min(150,Math.round(value/5)*5));
  const relativeX=(mapCanvas.scrollLeft+x)/Math.max(1,mapCanvas.scrollWidth);
  const relativeY=(mapCanvas.scrollTop+y)/Math.max(1,mapCanvas.scrollHeight);
  mapCanvas.dataset.zoom=String(next);
  $("map-zoom").value=String(next);$("map-zoom-value").textContent=next+"%";
  $("map-smaller").disabled=next===50;$("map-larger").disabled=next===150;
  mapCanvas.scrollLeft=relativeX*mapCanvas.scrollWidth-x;
  mapCanvas.scrollTop=relativeY*mapCanvas.scrollHeight-y;
}
function resetMapZoom(){setMapZoom(100);resetMapScroll();}
$("map-zoom").addEventListener("input",()=>setMapZoom(Number($("map-zoom").value)));
$("map-smaller").addEventListener("click",()=>setMapZoom(Number(mapCanvas.dataset.zoom)-5));
$("map-larger").addEventListener("click",()=>setMapZoom(Number(mapCanvas.dataset.zoom)+5));
$("map-reset").addEventListener("click",resetMapZoom);
mapCanvas.addEventListener("wheel",event=>{
  if(mapMode!=="visual"||!event.ctrlKey||!event.cancelable||!event.deltaY)return;
  event.preventDefault();
  const bounds=mapCanvas.getBoundingClientRect();
  setMapZoom(Number(mapCanvas.dataset.zoom)+(event.deltaY<0?5:-5),event.clientX-bounds.left,event.clientY-bounds.top);
},{passive:false});
mapCanvas.addEventListener("pointerdown",event=>{
  if(mapMode!=="visual"||event.pointerType!=="mouse"||event.button!==0||event.target.closest("button,input,select,a"))return;
  mapPan={id:event.pointerId,x:event.clientX,y:event.clientY,left:mapCanvas.scrollLeft,top:mapCanvas.scrollTop};
  mapCanvas.setPointerCapture(event.pointerId);mapCanvas.classList.add("map-panning");
});
mapCanvas.addEventListener("pointermove",event=>{
  if(mapPan?.id!==event.pointerId)return;
  mapCanvas.scrollLeft=mapPan.left+mapPan.x-event.clientX;
  mapCanvas.scrollTop=mapPan.top+mapPan.y-event.clientY;
});
function stopMapPan(event){
  if(mapPan?.id!==event.pointerId)return;
  mapPan=null;mapCanvas.classList.remove("map-panning");
  if(mapCanvas.hasPointerCapture(event.pointerId))mapCanvas.releasePointerCapture(event.pointerId);
}
for(const type of ["pointerup","pointercancel","lostpointercapture"])mapCanvas.addEventListener(type,stopMapPan);
$("root").addEventListener("change",()=>{clearResults();run(()=>loadPage(true));});
$("up").addEventListener("click",()=>{parent=parent.includes("/")?parent.slice(0,parent.lastIndexOf("/")):".";run(()=>loadPage(true));});
$("search-form").addEventListener("submit",event=>{event.preventDefault();term=$("term").value.trim();run(()=>loadPage(true));});
$("clear").addEventListener("click",()=>{term="";$("term").value="";run(()=>loadPage(true));});
$("more").addEventListener("click",()=>run(()=>loadPage(false)));
translate();
(async()=>{try{csrf=(await api("/api/session")).csrf;await setup();}catch{showLogin();}finally{loginReady=true;loginControls();}})();
