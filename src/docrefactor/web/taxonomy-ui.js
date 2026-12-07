// Explicit local taxonomy revision preview, approval and scoped history.
export function createTaxonomyUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getScanId, getLanguage, setPair, renderPairs}) {
  let current=null, proposal=null, acceptedBody=null, pageData=null, epoch=0, previewEpoch=0;
  let assessment=null, assessmentEpoch=0;
  const root=()=>Number($("root").value);
  const naming=()=>Array.from($("taxonomy-naming").querySelectorAll("input:checked"),item=>item.value);
  const rules=()=>$("taxonomy-rules").value.split("\n").map(line=>line.trim()).filter(Boolean);
  function resetEditor(revision=null){
    $("taxonomy-rules").value=Object.entries(revision?.rules||{}).map(([ext,category])=>ext+"="+category).join("\n");
    $("rule-extension").value="";$("rule-category").value="";$("rule-editor-message").textContent="";
    renderPairs("taxonomy-rules","rule-pairs");
    for(const input of $("taxonomy-naming").querySelectorAll("input"))input.checked=(revision?.naming_patterns||[]).includes(input.value);
  }
  function clearAssessment(){
    assessmentEpoch++;assessment=null;
    $("naming-assessment").hidden=true;
    $("naming-assessment-status").textContent="";
    $("naming-assessment-binding").textContent="";
    $("naming-assessment-metrics").replaceChildren();
    $("naming-assessment-rows").replaceChildren();
    $("naming-assessment-table").hidden=true;
    $("naming-assessment-coverage").textContent="";
  }
  function invalidate(){
    clearAssessment();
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
  function renderAssessment(){
    if(!assessment)return;
    const data=assessment, fmt=value=>value.toLocaleString(getLanguage());
    $("naming-assessment").hidden=false;
    $("naming-assessment-binding").textContent=t("contextScope")+": "+data.scope_digest+" · "+data.scan_id+
      (data.revision_id===null?"":" · #"+data.revision_id);
    $("naming-assessment-status").textContent=data.naming_assessed?t(data.status):
      t("namingAbstained")+": "+t("naming_reason_"+data.reason);
    if(!data.naming_assessed)return;
    $("naming-assessment-metrics").replaceChildren(
      metric("namingFilesAssessed",fmt(data.files_assessed)),
      metric("namingMatchingAll",fmt(data.matching_all)),
      metric("namingViolatingAny",fmt(data.violating_any)),
      metric("askExamined",fmt(data.examined)),metric("askOmitted",fmt(data.omitted)));
    $("naming-assessment-table").hidden=false;
    $("naming-assessment-rows").replaceChildren(...data.items.map(item=>{
      const row=document.createElement("tr");
      row.append(make("td",t("naming_"+item.pattern)),make("td",fmt(item.matching)),make("td",fmt(item.violating)));
      return row;
    }));
    $("naming-assessment-coverage").textContent=t("namingCoverage")+
      (data.row_limit_hit?" · "+t("askTruncated"):"")+
      (data.files_assessed===0?" · "+t("namingNoFiles"):"");
  }
  function render(){
    if(!current)return;
    renderPairs("taxonomy-rules","rule-pairs");
    $("taxonomy-panel").hidden=false;
    $("taxonomy-current").textContent=t("taxonomy_"+current.status)+(current.revision?" · #"+current.revision.id:"");
    $("taxonomy-scope").textContent=t("contextScope")+": "+current.scope_digest+" · "+current.scan_id;
    $("taxonomy-history").replaceChildren(...(pageData?.revisions||[]).map(card));
    $("taxonomy-history-more").hidden=!pageData?.next_after;
    renderAssessment();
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
  async function assess(){
    if(!current||getOperation()!==null||getJob()?.state==="active")return;
    clearAssessment();
    const stamp=epoch, resultStamp=assessmentEpoch, selected=root(), scan=getScanId();
    const scope=current.scope_digest, revision=current.revision?.id??null, status=current.status;
    const query=new URLSearchParams({root:selected,scan_id:scan});
    if(revision!==null)query.set("revision_id",String(revision));
    await analysis(async()=>{
      try{
        const result=await api("/api/taxonomy/naming-assessment?"+query);
        if(!valid(stamp,selected,scan)||resultStamp!==assessmentEpoch)return;
        requireCurrent(result,selected,scan);
        if(result.scope_digest!==scope||result.revision_id!==revision||result.revision_status!==status){
          clear();throw new Error("stale_naming_revision");
        }
        assessment=result;renderAssessment();
      }catch(error){
        if(valid(stamp,selected,scan)&&resultStamp===assessmentEpoch)clear();
        throw error;
      }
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
    for(const id of ["rule-extension","rule-category","rule-add"])$(id).disabled=locked;
    for(const button of $("rule-pairs").querySelectorAll("button"))button.disabled=locked;
    const sameRules=JSON.stringify(rules().sort())===JSON.stringify(Object.entries(current?.revision?.rules||{}).map(([ext,category])=>ext+"="+category).sort());
    const sameNaming=JSON.stringify(naming().sort())===JSON.stringify([...(current?.revision?.naming_patterns||[])].sort());
    $("taxonomy-to-plan").disabled=locked||current?.status!=="current_historical"||!sameRules||!sameNaming||Boolean(proposal);
    $("taxonomy-naming").disabled=locked;
    $("taxonomy-withdraw").disabled=locked||!current?.revision||current.revision.withdrawn;
    $("taxonomy-approve").disabled=locked||!proposal;
    $("taxonomy-history-load").disabled=locked;$("taxonomy-history-more").disabled=locked;
    $("naming-assessment-load").disabled=locked;
  }
  $("taxonomy-load").addEventListener("click",()=>run(load));
  $("taxonomy-form").addEventListener("input",event=>{
    invalidate();$("rule-editor-message").textContent="";
    if(event.target.id==="taxonomy-rules")renderPairs("taxonomy-rules","rule-pairs");
    renderJob();
  });
  $("rule-add").addEventListener("click",()=>{
    if($("rule-add").disabled)return;
    const raw=$("rule-extension").value.trim(),extension=raw.startsWith(".")?raw:"."+raw;
    const category=$("rule-category").value.trim();
    if(!raw||!/^\.[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(extension)||!category||/[=\r\n]/.test(category)||
       !setPair("taxonomy-rules",extension.toLowerCase(),category)){
      $("rule-editor-message").textContent=t("workflowInvalidRule");return;
    }
    $("rule-extension").value="";$("rule-category").value="";
    $("rule-editor-message").textContent=t("workflowPreviewRule");
  });
  $("taxonomy-form").addEventListener("submit",event=>{event.preventDefault();run(()=>preview(false));});
  $("taxonomy-withdraw").addEventListener("click",()=>run(()=>preview(true)));
  $("taxonomy-approve").addEventListener("click",()=>run(approve));
  $("taxonomy-history-load").addEventListener("click",()=>run(()=>history(false)));
  $("taxonomy-history-more").addEventListener("click",()=>run(()=>history(true)));
  $("naming-assessment-load").addEventListener("click",()=>run(assess));
  return {clear,render,updateControls};
}
