// Explicit local taxonomy revision preview, approval and scoped history.
export function createTaxonomyUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getScanId, getLanguage}) {
  let current=null, proposal=null, acceptedBody=null, pageData=null, epoch=0, previewEpoch=0;
  const root=()=>Number($("root").value);
  const naming=()=>Array.from($("taxonomy-naming").querySelectorAll("input:checked"),item=>item.value);
  const rules=()=>$("taxonomy-rules").value.split("\n").map(line=>line.trim()).filter(Boolean);
  function resetEditor(revision=null){
    $("taxonomy-rules").value=Object.entries(revision?.rules||{}).map(([ext,category])=>ext+"="+category).join("\n");
    for(const input of $("taxonomy-naming").querySelectorAll("input"))input.checked=(revision?.naming_patterns||[]).includes(input.value);
  }
  function invalidate(){
    previewEpoch++;proposal=null;acceptedBody=null;
    $("taxonomy-proposal").hidden=true;$("taxonomy-summary").textContent="";
    $("taxonomy-counts").replaceChildren();$("taxonomy-groups").replaceChildren();$("taxonomy-digest").textContent="";
    $("taxonomy-approve").disabled=true;
  }
  function clear(){
    epoch++;current=null;pageData=null;invalidate();resetEditor();
    $("taxonomy-panel").hidden=true;$("taxonomy-current").textContent="";$("taxonomy-scope").textContent="";
    $("taxonomy-history").replaceChildren();$("taxonomy-history-more").hidden=true;
  }
  function valid(stamp, selected, scan){return stamp===epoch&&selected===root()&&scan===getScanId();}
  function card(revision){
    const node=make("div","","group");
    node.append(make("strong","#"+revision.id+" · "+revision.recorded_at+(revision.withdrawn?" · "+t("taxonomy_withdrawn"):"")),
      make("p",Object.entries(revision.rules).map(([ext,category])=>ext+"="+category).join(" · ")),
      make("p",revision.naming_patterns.map(value=>t("naming_"+value)).join(" · "),"sub"),
      make("p",revision.scan_id,"path"));
    return node;
  }
  function render(){
    if(!current)return;
    $("taxonomy-panel").hidden=false;
    $("taxonomy-current").textContent=t("taxonomy_"+current.status)+(current.revision?" · #"+current.revision.id:"");
    $("taxonomy-scope").textContent=t("contextScope")+": "+current.scope_digest+" · "+current.scan_id;
    $("taxonomy-history").replaceChildren(...(pageData?.revisions||[]).map(card));
    $("taxonomy-history-more").hidden=!pageData?.next_after;
    if(!proposal)return;
    $("taxonomy-proposal").hidden=false;
    $("taxonomy-summary").textContent=proposal.withdrawn?t("taxonomyWithdrawal"):t("askHistorical")+" · "+t(proposal.report.status);
    const report=proposal.report;
    $("taxonomy-counts").replaceChildren(...(report?[metric("askExamined",report.examined),metric("askOmitted",report.omitted),metric("files",report.counts.file||0)]:[]));
    const groups=$("taxonomy-groups");groups.replaceChildren();
    groups.append(make("p",Object.entries(proposal.rules).map(([ext,category])=>ext+"="+category).join(" · ")));
    groups.append(make("p",proposal.naming_patterns.map(value=>t("naming_"+value)).join(" · "),"sub"));
    if(report){
      for(const row of report.items)groups.append(make("p",row.category+" · "+row.count.toLocaleString(getLanguage())+" · "+row.bytes.toLocaleString(getLanguage())+" B"));
      groups.append(make("p",t("taxonomyCategory")+": unclassified · "+report.unclassified.count+" · "+report.unclassified.bytes+" B"));
    }
    $("taxonomy-digest").textContent=proposal.approval_digest;
  }
  function requireCurrent(result,selected,scan){
    if(result.root_index!==selected||result.scan_id!==scan){clear();throw new Error("stale_taxonomy_scan");}
  }
  async function load(){
    if(getOperation()!==null||getJob()?.state==="active"||!getScanId())return;
    clear();const stamp=epoch,selected=root(),scan=getScanId();
    await analysis(async()=>{
      const result=await api("/api/taxonomy/current?root="+selected);
      if(!valid(stamp,selected,scan))return;
      requireCurrent(result,selected,scan);
      current=result;resetEditor(result.revision?.withdrawn?null:result.revision);render();
    });
  }
  async function preview(withdrawn=false){
    if(!current||getOperation()!==null||getJob()?.state==="active")return;
    invalidate();const stamp=epoch,previewStamp=previewEpoch,selected=root(),scan=getScanId();
    const body={root:selected,rules:withdrawn?[]:rules(),naming:withdrawn?[]:naming(),withdrawn};
    await analysis(async()=>{
      try{
        const result=await api("/api/taxonomy/preview",body);
        if(!valid(stamp,selected,scan)||previewStamp!==previewEpoch)return;
        requireCurrent(result,selected,scan);
        if(result.scope_digest!==current.scope_digest){clear();throw new Error("scope_changed");}
        acceptedBody=body;proposal=result;render();
      }catch(error){invalidate();throw error;}
    });
  }
  async function approve(){
    if(!proposal||!acceptedBody||getOperation()!==null||getJob()?.state==="active")return;
    if(!window.confirm(t("taxonomyConfirm")))return;
    const stamp=epoch,selected=root(),scan=getScanId();
    const body={...acceptedBody,approval_digest:proposal.approval_digest,session_binding:proposal.session_binding,confirmed:true};
    invalidate();
    await analysis(async()=>{
      try{
        await api("/api/taxonomy/approve",body);
        const result=await api("/api/taxonomy/current?root="+selected);
        if(!valid(stamp,selected,scan))return;
        requireCurrent(result,selected,scan);
        current=result;pageData=null;resetEditor(result.revision?.withdrawn?null:result.revision);render();
      }catch(error){if(valid(stamp,selected,scan))clear();throw error;}
    });
  }
  async function history(next=false){
    if(!current||getOperation()!==null||getJob()?.state==="active")return;
    const stamp=epoch,selected=root(),scan=getScanId(),cursor=next?pageData?.next_after:0;
    if(next&&!cursor)return;
    await analysis(async()=>{
      const result=await api("/api/taxonomy/history?"+new URLSearchParams({root:selected,after:cursor,limit:20}));
      if(!valid(stamp,selected,scan))return;
      if(result.scope_digest!==current.scope_digest||result.root_index!==selected){clear();throw new Error("scope_changed");}
      pageData=result;render();
    });
  }
  function updateControls(busy,active,hasReport){
    const locked=busy||active||!current;
    $("taxonomy-load").disabled=busy||active||!hasReport;
    $("taxonomy-preview").disabled=locked;$("taxonomy-rules").disabled=locked;
    $("taxonomy-naming").disabled=locked;
    $("taxonomy-withdraw").disabled=locked||!current?.revision||current.revision.withdrawn;
    $("taxonomy-approve").disabled=locked||!proposal;
    $("taxonomy-history-load").disabled=locked;$("taxonomy-history-more").disabled=locked;
  }
  $("taxonomy-load").addEventListener("click",()=>run(load));
  $("taxonomy-form").addEventListener("input",()=>{invalidate();renderJob();});
  $("taxonomy-form").addEventListener("submit",event=>{event.preventDefault();run(()=>preview(false));});
  $("taxonomy-withdraw").addEventListener("click",()=>run(()=>preview(true)));
  $("taxonomy-approve").addEventListener("click",()=>run(approve));
  $("taxonomy-history-load").addEventListener("click",()=>run(()=>history(false)));
  $("taxonomy-history-more").addEventListener("click",()=>run(()=>history(true)));
  return {clear,render,updateControls};
}
