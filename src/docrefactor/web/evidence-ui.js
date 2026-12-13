// Explicit local inspection, saved evidence and dependency views.
export function evidenceParams(ctx){
  return new URLSearchParams({item_id:ctx.item.item_id,scan_id:ctx.snapshot,root:String(ctx.root)});
}
export function evidenceBody(ctx){
  return {confirmed:true,item_id:ctx.item.item_id,scan_id:ctx.snapshot,root:ctx.root};
}

export function createEvidenceUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getScanId, focusResult, closeResult}) {
  let permissionData=null, permissionEpoch=0, extractionData=null, extractionEpoch=0;
  let savedContext=null,savedData=null,savedEpoch=0,dependencyContext=null,dependencyData=null,dependencyEpoch=0;
  let formatCapabilities=null,reviewCapabilities=null,reviewEditing=false,reviewHistoryData=null;
  let dependencyMode="graph",selectedNeighbor=null;
  function supportedExtension(path){
    const name=path.split("/").pop(),dot=name.lastIndexOf(".");
    return dot>0&&Boolean(formatCapabilities?.available_extensions?.includes(name.slice(dot).toLowerCase()));
  }
  function renderFormatCapabilities(){
    $("format-capabilities").textContent=formatCapabilities?t("availableFormats")+": "+formatCapabilities.available_extensions.join(", ")+(formatCapabilities.pdf_status==="available"?"":" · "+t(formatCapabilities.pdf_status)):"";
  }
  function renderFormatDetails(id,data){
    const box=$(id);box.replaceChildren();box.hidden=!data?.format_details;
    if(!data?.format_details)return;
    box.append(make("strong",t(data.content_coverage)),make("p",t("partialFormatWarning"),"sub"));
    const grid=make("div","","metrics");
    for(const [key,value] of Object.entries(data.format_details))grid.append(metric(key,value===null?t("not_evaluated"):value));
    box.append(grid,make("p",t("coverageGaps")+": "+data.coverage_gaps.map(t).join(" · "),"sub"));
  }
  function clearPermissions(){
    permissionEpoch++;permissionData=null;$("permissions-panel").hidden=true;
    $("permissions-summary").textContent="";$("permissions-results").replaceChildren();$("permissions-more").hidden=true;
  }
  function clearExtraction(){
    extractionEpoch++;extractionData=null;$("extraction-panel").hidden=true;
    $("extraction-name").textContent="";$("extraction-metrics").replaceChildren();
    $("extraction-digest").textContent="";$("extraction-coverage").textContent="";$("extraction-references").replaceChildren();renderFormatDetails("extraction-format-details",null);
  }
  function renderPermissions(){
    if(!permissionData)return;
    $("permissions-panel").hidden=false;
    $("permissions-summary").textContent=t("evidencePage")+": "+permissionData.items.length+" · "+t(permissionData.status)+" · "+permissionData.observed_at;
    const nodes=permissionData.items.map(item=>{
      const node=make("div","","group"),obs=item.observation;
      node.append(make("strong",item.path+" · "+t(obs.status)));
      // Native representations and identifiers are data, never HTML.
      node.append(make("pre",JSON.stringify(obs,null,2),"native-evidence"));
      return node;
    });
    $("permissions-results").replaceChildren(...nodes);
    $("permissions-more").hidden=!permissionData.next_after;
  }
  async function inspectPermissions(next){
    if(getOperation()!==null||getJob()?.state==="active"||!getScanId()||!window.confirm(t("permissionsConfirm")))return;
    const cursor=next?permissionData?.next_after:"";
    if(next&&!cursor)return;
    const snapshot=next?permissionData.scan_id:getScanId(), root=Number($("root").value);
    clearPermissions();const epoch=permissionEpoch;
    await analysis(async()=>{
      const result=await api("/api/permissions",{confirmed:true,root,scan_id:snapshot,after:cursor||"",limit:20});
      if(epoch!==permissionEpoch||root!==Number($("root").value))return;
      permissionData=result;renderPermissions();if(!next)focusResult("permissions-title",$("permissions"));
    });
  }
  function renderExtraction(){
    if(!extractionData)return;
    const {item,data}=extractionData;
    $("extraction-panel").hidden=false;$("extraction-name").textContent=item.relative_path+" · "+data.adapter;
    $("extraction-metrics").replaceChildren(metric("bytes",data.bytes),metric("characters",data.characters),metric("lines",data.lines),
      ...Object.entries(data.signals).map(([key,value])=>metric(key,value)));
    $("extraction-digest").textContent="SHA-256: "+data.sha256;
    $("extraction-coverage").textContent=t("unclassified")+" · "+t("referenceCoverage")+": "+t(data.reference_coverage)+(data.references_truncated?" · "+t("truncated"):"");
    renderFormatDetails("extraction-format-details",data);
    const rows=data.references.map(ref=>{
      const row=document.createElement("tr");row.append(make("td",ref.line===0?t("documentRelationship"):String(ref.line)),make("td",t(ref.status)),make("td",ref.target_item_id||"—"));return row;
    });
    if(!rows.length){
      const key=data.reference_coverage==="not_evaluated"?"noReferenceCoverage":
        data.reference_coverage==="limited_office_external_relationships"?"noOfficeRelationships":
        data.reference_coverage==="limited_pdf_remote_links"?"noPdfRemoteLinks":"noReferences";
      const row=document.createElement("tr"),td=make("td",t(key));td.colSpan=3;row.append(td);rows.push(row);
    }
    $("extraction-references").replaceChildren(...rows);
  }
  async function extractItem(item,snapshot,root,trigger){
    if(getOperation()!==null||getJob()?.state==="active"||!window.confirm(t(/\.(txt|md|markdown)$/i.test(item.relative_path)?"extractConfirm":"documentConfirm")))return;
    clearExtraction();const epoch=extractionEpoch;
    await analysis(async()=>{
      const data=await api("/api/extract",{confirmed:true,item_id:item.item_id,root,scan_id:snapshot});
      if(epoch!==extractionEpoch||root!==Number($("root").value))return;
      extractionData={item,data,snapshot,root};renderExtraction();focusResult("extraction-title",trigger);
    });
  }
  $("permissions").addEventListener("click",()=>run(()=>inspectPermissions(false)));
  $("permissions-more").addEventListener("click",()=>run(()=>inspectPermissions(true)));
  $("permissions-close").addEventListener("click",()=>closeResult(clearPermissions));
  $("extraction-close").addEventListener("click",()=>closeResult(clearExtraction));
  $("extraction-evidence").addEventListener("click",()=>{
    if(extractionData&&!$("extraction-evidence").disabled){
      const {item,snapshot,root}=extractionData;
      run(()=>openSaved(item,snapshot,root,$("extraction-evidence")));
    }
  });
  function clearReviewHistory(){
    reviewHistoryData=null;$("review-history-panel").hidden=true;$("review-history-items").replaceChildren();$("review-history-more").hidden=true;
  }
  function resetReviewEditor(review){
    reviewEditing=false;$("review-label").value=review?.label||"S2";
    $("review-tags").replaceChildren();
    for(const code of reviewCapabilities?.tag_codes||[]){
      const label=document.createElement("label"),title=make("span",t("tag_"+code)),select=document.createElement("select");
      title.dataset.t="tag_"+code;select.id="review-tag-"+code;select.dataset.code=code;
      for(const state of ["unknown",...(reviewCapabilities?.tag_states||[])]){
        const option=make("option",t("tag_"+state));option.value=state;option.dataset.t="tag_"+state;select.append(option);
      }
      select.value=review?.tags?.[code]||"unknown";label.append(title,select);$("review-tags").append(label);
    }
  }
  function tagSummary(review){
    const tags=Object.entries(review?.tags||{});
    return tags.length?tags.map(([code,state])=>t("tag_"+code)+": "+t("tag_"+state)).join(" · "):t("noPositiveTags");
  }
  function clearSaved(){
    savedEpoch++;savedContext=null;savedData=null;$("saved-evidence-panel").hidden=true;
    $("saved-name").textContent="";$("saved-status").textContent="";$("saved-observation").hidden=true;
    $("saved-metrics").replaceChildren();$("saved-content-hash").textContent="";$("saved-digest").textContent="";renderFormatDetails("saved-format-details",null);
    $("saved-review").textContent="";$("review-tags-summary").textContent="";$("review-form").hidden=true;
    $("review-correct").hidden=true;$("review-history").hidden=true;$("review-cancel").hidden=true;
    reviewEditing=false;$("review-label").value="S2";$("review-tags").replaceChildren();clearReviewHistory();
  }
  function renderReviewHistory(){
    if(!reviewHistoryData)return;
    $("review-history-panel").hidden=false;
    const nodes=reviewHistoryData.items.map(review=>{
      const node=make("div","","group");
      node.append(make("strong",t("reviewRevision")+" "+review.review_id+" · "+t("label_"+review.label)),make("p",review.reviewed_at+" · "+tagSummary(review),"sub"));
      return node;
    });
    $("review-history-items").replaceChildren(...(nodes.length?nodes:[make("p",t("noReviewHistory"))]));
    $("review-history-more").hidden=!reviewHistoryData.next_after;
  }
  function renderSaved(){
    if(!savedContext||!savedData)return;
    $("saved-evidence-panel").hidden=false;$("saved-name").textContent=savedContext.item.relative_path;
    const obs=savedData.observation;
    $("saved-observation").hidden=!obs;
    $("saved-status").textContent=obs?t("observedAt")+": "+obs.observed_at:t("noEvidence");
    if(!obs)return;
    $("saved-metrics").replaceChildren(metric("bytes",obs.bytes),metric("characters",obs.characters),metric("lines",obs.lines),
      ...Object.entries(obs.signals).map(([key,value])=>metric(key,value)));
    renderFormatDetails("saved-format-details",obs);
    $("saved-content-hash").textContent="SHA-256: "+obs.sha256;
    $("saved-digest").textContent=t("evidenceDigest")+": "+savedData.evidence_digest;
    const review=savedData.review;
    $("saved-review").textContent=review?t("label_"+review.label)+" · "+t("reviewedAt")+": "+review.reviewed_at:t("notReviewed");
    $("review-tags-summary").textContent=review?tagSummary(review):"";
    $("review-form").hidden=Boolean(review)&&!reviewEditing;
    $("review-correct").hidden=!review||reviewEditing;
    $("review-history").hidden=!review;
    $("review-cancel").hidden=!reviewEditing;
    $("review-submit").textContent=t(reviewEditing?"saveCorrection":"reviewEvidence");
    renderReviewHistory();renderJob();
  }
  async function openSaved(item,snapshot,root,trigger){
    if(getOperation()!==null||getJob()?.state==="active")return;
    clearSaved();const stamp=savedEpoch;
    const ctx={item,snapshot,root};
    await analysis(async()=>{
      const result=await api("/api/evidence?"+evidenceParams(ctx));
      if(stamp!==savedEpoch||root!==Number($("root").value))return;
      savedContext=ctx;savedData=result;resetReviewEditor(result.review);renderSaved();focusResult("saved-title",trigger);
    });
  }
  async function recordSaved(){
    if(getOperation()!==null||getJob()?.state==="active"||!savedContext||!window.confirm(t("recordConfirm")))return;
    const ctx=savedContext,stamp=++savedEpoch;
    savedData=null;$("saved-observation").hidden=true;$("saved-status").textContent="";
    $("saved-metrics").replaceChildren();$("saved-content-hash").textContent="";$("saved-digest").textContent="";$("saved-review").textContent="";$("review-tags-summary").textContent="";
    renderFormatDetails("saved-format-details",null);resetReviewEditor(null);clearReviewHistory();clearDependencies();
    await analysis(async()=>{
      const result=await api("/api/evidence/record",evidenceBody(ctx));
      if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
      savedData=result;resetReviewEditor(result.review);renderSaved();
    });
  }
  async function reviewSaved(){
    if(getOperation()!==null||getJob()?.state==="active"||!savedContext||!savedData?.observation||(!reviewEditing&&savedData.review)||!window.confirm(t(reviewEditing?"correctionConfirm":"reviewConfirm")))return;
    const ctx=savedContext,stamp=savedEpoch,tags={};
    for(const select of document.querySelectorAll("#review-tags select")){
      if(select.value!=="unknown")tags[select.dataset.code]=select.value;
    }
    const body={...evidenceBody(ctx),evidence_digest:savedData.evidence_digest,label:$("review-label").value,tags};
    if(reviewEditing)body.previous_review_id=savedData.review.review_id;
    await analysis(async()=>{
      try{
        const result=await api("/api/evidence/review",body);
        if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
        savedData=result;resetReviewEditor(result.review);clearReviewHistory();renderSaved();
      }catch(error){
        if(stamp===savedEpoch&&["stale_evidence_digest","stale_evidence_scan","stale_previous_review",
          "evidence_already_reviewed","evidence_revision_changed","unknown_item_for_current_scope",
          "read_restricted","no_scan_for_current_scope","stale_policy_revision"].includes(error.message)){
          clearSaved();clearDependencies();
        }
        throw error;
      }
    });
  }
  function editReview(){
    if(getOperation()!==null||getJob()?.state==="active"||!savedData?.review)return;
    resetReviewEditor(savedData.review);reviewEditing=true;renderSaved();
  }
  function cancelReview(){
    if(getOperation()!==null)return;
    resetReviewEditor(savedData?.review);renderSaved();
  }
  async function loadReviewHistory(next){
    if(getOperation()!==null||getJob()?.state==="active"||!savedContext||!savedData?.review)return;
    const ctx=savedContext,stamp=savedEpoch,cursor=next?reviewHistoryData?.next_after:0;
    if(next&&!cursor)return;
    const params=evidenceParams(ctx);params.set("evidence_digest",savedData.evidence_digest);
    params.set("after",String(cursor));params.set("limit","20");
    clearReviewHistory();
    await analysis(async()=>{
      const result=await api("/api/evidence/reviews?"+params);
      if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
      reviewHistoryData=result;renderReviewHistory();
    });
  }
  function clearDependencies(){
    dependencyEpoch++;dependencyContext=null;dependencyData=null;selectedNeighbor=null;dependencyMode="graph";
    renderDependencyGraph();
    $("dependencies-panel").hidden=true;$("dependencies-name").textContent="";
    $("dependencies-entries").replaceChildren();$("dependencies-more").hidden=true;$("dependencies-direction").value="incoming";
  }
  function renderDependencyGraph(){
    const graph=$("dependency-graph"),unresolved=$("dependency-unresolved");
    graph.replaceChildren();unresolved.replaceChildren();unresolved.hidden=true;
    graph.setAttribute("aria-label",t("dependencyGraph"));
    $("dependency-graph-count").textContent="";
    $("dependency-neighbor-inspector").hidden=true;
    $("dependency-neighbor-path").textContent="";$("dependency-neighbor-lines").replaceChildren();
    $("dependency-graph-mode").setAttribute("aria-pressed",String(dependencyMode==="graph"));
    $("dependency-table-mode").setAttribute("aria-pressed",String(dependencyMode==="table"));
    $("dependency-graph-view").hidden=dependencyMode!=="graph";
    $("dependency-table-view").hidden=dependencyMode!=="table";
    if(!dependencyContext||!dependencyData)return;
    const incoming=dependencyData.direction==="incoming",neighbors=new Map(),unresolvedCounts=new Map();
    for(const ref of dependencyData.items){
      const id=incoming?ref.source_item_id:ref.target_item_id;
      const path=incoming?ref.source_path:ref.target_path;
      // Only server-resolved edges become connections. No synthetic targets.
      if(ref.status!=="observed_target"||!id){
        unresolvedCounts.set(ref.status,(unresolvedCounts.get(ref.status)||0)+1);continue;
      }
      if(!neighbors.has(id))neighbors.set(id,{path:path||null,refs:[]});
      neighbors.get(id).refs.push(ref);
    }
    $("dependency-graph-count").textContent=dependencyData.items.length+" "+t("dependencyPageEdges")+" · "+
      neighbors.size+" "+t("dependencyNeighbors")+(dependencyData.next_after?" · "+t("dependencyMorePages"):"");
    if(unresolvedCounts.size){
      unresolved.hidden=false;
      unresolved.append(make("strong",t("dependencyUnresolved")),
        make("p",[...unresolvedCounts].map(([status,count])=>t(status)+": "+count).join(" · ")));
    }
    const center=make("div","","dependency-center");
    center.append(make("small",t("dependencyFocus")),make("strong",dependencyContext.item.relative_path));
    const list=make("div","","dependency-neighbors");
    if(!neighbors.size)list.append(make("p",t("noEdges"),"dependency-empty"));
    for(const [id,neighbor] of neighbors){
      const relation=make("div","","dependency-relation");
      const button=make("button",neighbor.path||t("dependencyPathUnavailable")+" · "+id,"dependency-node");
      button.type="button";button.dataset.neighborId=id;button.title=neighbor.path||id;
      button.setAttribute("aria-pressed",String(selectedNeighbor===id));
      button.append(make("small",neighbor.refs.length+" "+t("dependencyPageEdges")));
      button.addEventListener("click",()=>{
        selectedNeighbor=id;
        for(const node of graph.querySelectorAll("button[data-neighbor-id]"))
          node.setAttribute("aria-pressed",String(node.dataset.neighborId===id));
        renderNeighbor(neighbor,id);
      });
      const arrow=make("span","→","dependency-arrow");arrow.setAttribute("aria-hidden","true");
      relation.append(...(incoming?[button,arrow]:[arrow,button]));list.append(relation);
    }
    graph.classList.toggle("dependency-incoming",incoming);
    graph.append(...(incoming?[list,center]:[center,list]));
    if(selectedNeighbor&&neighbors.has(selectedNeighbor))renderNeighbor(neighbors.get(selectedNeighbor),selectedNeighbor);
  }
  function renderNeighbor(neighbor,id){
    $("dependency-neighbor-inspector").hidden=false;
    $("dependency-neighbor-path").textContent=neighbor.path||t("dependencyPathUnavailable")+" · "+id;
    $("dependency-neighbor-lines").replaceChildren(...neighbor.refs.map(ref=>
      make("li",(ref.line===0?t("documentRelationship"):t("line")+" "+String(ref.line))+" · "+t(ref.status)+
        (ref.fragment_unverified?" · "+t("dependencyFragment"):""))));
  }
  function renderDependencies(){
    renderDependencyGraph();
    if(!dependencyContext||!dependencyData)return;
    $("dependencies-panel").hidden=false;$("dependencies-name").textContent=dependencyContext.item.relative_path;
    const rows=dependencyData.items.map(ref=>{
      const row=document.createElement("tr");row.append(make("td",ref.source_item_id),make("td",ref.line===0?t("documentRelationship"):String(ref.line)),make("td",t(ref.status)),make("td",ref.target_item_id||"—"));return row;
    });
    if(!rows.length){const row=document.createElement("tr"),td=make("td",t("noEdges"));td.colSpan=4;row.append(td);rows.push(row);}
    $("dependencies-entries").replaceChildren(...rows);$("dependencies-more").hidden=!dependencyData.next_after;
  }
  async function openDependencies(item,snapshot,root,trigger){
    if(getOperation()!==null||getJob()?.state==="active")return;
    clearDependencies();dependencyContext={item,snapshot,root};await loadDependencies(false,trigger);
  }
  async function loadDependencies(next,trigger){
    if(getOperation()!==null||!dependencyContext)return;
    const ctx=dependencyContext,stamp=++dependencyEpoch;
    const cursor=next?dependencyData?.next_after:0;
    if(next&&!cursor)return;
    dependencyData=null;selectedNeighbor=null;renderDependencyGraph();$("dependencies-entries").replaceChildren();$("dependencies-more").hidden=true;
    const direction=$("dependencies-direction").value;
    const params=evidenceParams(ctx);params.set("direction",direction);params.set("after",String(cursor));params.set("limit","50");params.set("include_paths","true");
    await analysis(async()=>{
      const result=await api("/api/dependencies?"+params);
      if(stamp!==dependencyEpoch||ctx.root!==Number($("root").value)||ctx.snapshot!==getScanId())return;
      if(result.scan_id!==ctx.snapshot||result.item_id!==ctx.item.item_id||result.direction!==direction||
         result.absence_proven!==false||result.egress_authorized!==false||result.eligible_for_removal!==false||
         !Array.isArray(result.items)||result.items.length>50)throw new Error("invalid_dependency_page");
      dependencyData=result;renderDependencies();if(trigger)focusResult("dependencies-title",trigger);
    });
  }
  $("saved-close").addEventListener("click",()=>closeResult(clearSaved));
  $("saved-record").addEventListener("click",()=>run(recordSaved));
  $("review-form").addEventListener("submit",event=>{event.preventDefault();run(reviewSaved);});
  $("review-correct").addEventListener("click",editReview);
  $("review-cancel").addEventListener("click",cancelReview);
  $("review-history").addEventListener("click",()=>run(()=>loadReviewHistory(false)));
  $("review-history-more").addEventListener("click",()=>run(()=>loadReviewHistory(true)));
  $("dependencies-close").addEventListener("click",()=>closeResult(clearDependencies));
  $("dependencies-direction").addEventListener("change",()=>run(()=>loadDependencies(false)));
  $("dependencies-more").addEventListener("click",()=>run(()=>loadDependencies(true)));
  for(const [id,mode] of [["dependency-graph-mode","graph"],["dependency-table-mode","table"]])
    $(id).addEventListener("click",()=>{dependencyMode=mode;renderDependencyGraph();});
  function updateControls(busy, active, lastReport) {
    $("permissions").disabled=busy||active||!lastReport;
    $("permissions-more").disabled=busy||active||!permissionData?.next_after;
    document.querySelectorAll(".extract-action").forEach(button=>{button.disabled=busy||active||!lastReport;});
    $("saved-record").disabled=busy||active||!savedContext;
    $("review-submit").disabled=busy||active||!savedData?.observation||(!reviewEditing&&Boolean(savedData?.review));
    $("review-correct").disabled=busy||active||!savedData?.review;
    $("review-history").disabled=busy||active||!savedData?.review;
    $("review-history-more").disabled=busy||active||!reviewHistoryData?.next_after;
    $("review-label").disabled=busy||active;
    document.querySelectorAll("#review-tags select").forEach(select=>{select.disabled=busy||active;});
    $("dependencies-direction").disabled=busy||active||!dependencyContext;
    $("dependencies-more").disabled=busy||active||!dependencyData?.next_after;
  }
  function setCapabilities(extraction, review) {
    formatCapabilities=extraction;reviewCapabilities=review;renderFormatCapabilities();
  }
  return {setCapabilities,supportedExtension,renderFormatCapabilities,clearPermissions,clearExtraction,
    clearSaved,clearDependencies,renderPermissions,renderExtraction,renderSaved,renderDependencies,
    extractItem,openSaved,openDependencies,updateControls};
}
