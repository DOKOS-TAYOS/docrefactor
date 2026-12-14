// Explicit selection, digest-bound approval and one confirmed checkpoint.
// No implicit processing; stale UI responses never repopulate another root.
const maxSelection=96; // Retain the HTTP 4096-byte body boundary.
const maxBatchBytes=32*1024**2; // The exact server preview remains authoritative.

// A convenience for the explicit displayed-candidate filter, not an approval.
// Refuse rather than silently clip the displayed rows or replace a selection.
export function displayedCandidates(queue,selectionSize){
  const items=queue?.items;
  if(selectionSize!==0||queue?.filter!=="extraction_candidate"||!Array.isArray(items)||
     !items.length||items.length>maxSelection||new Set(items.map(item=>item.item_id)).size!==items.length)return null;
  let bytes=0;
  for(const item of items){
    const readiness=item.extraction_readiness;
    if(!readiness||readiness.candidate!==true||readiness.previously_rejected!==false||
       !Number.isSafeInteger(readiness.approved_bytes)||readiness.approved_bytes<0)return null;
    bytes+=readiness.approved_bytes;
    if(bytes>maxBatchBytes)return null;
  }
  return items;
}

export function createBatchUI({$,t,make,api,analysis,run,renderJob,getScanId,getOperation,getJob,openSaved}) {
  let stamp=0,selection=new Map(),proposal=null,current=null,jobs=[],graph=null,readiness=null;
  let queue=null,queueEpoch=0;
  const root=()=>Number($("root").value);
  const context=()=>({stamp,root:root(),scan:getScanId()});
  const valid=c=>c.stamp===stamp&&c.root===root()&&c.scan===getScanId();
  const base="/api/extraction-batches";
  const path=id=>base+"/"+encodeURIComponent(id);
  function invalidateProposal(){proposal=null;}
  function clearReviewQueue(){
    queueEpoch++;queue=null;renderReviewQueue();
  }
  function clear(){
    stamp++;selection=new Map();proposal=null;current=null;jobs=[];graph=null;readiness=null;
    clearReviewQueue();$("review-queue-filter").value="all";
    $("review-queue-parent").value=".";
    $("review-queue-tag").value="";$("review-queue-tag-state").value="";render();
    updateControls(getOperation()!==null,getJob()?.state==="active");
  }
  function setReviewCapabilities(capabilities){
    for(const [id,values,anyKey] of [
      ["review-queue-tag",capabilities?.tag_codes||[],"reviewQueueAnyTag"],
      ["review-queue-tag-state",capabilities?.tag_states||[],"reviewQueueAnyTagState"]
    ]){
      const option=(value,key)=>{
        const node=make("option",t(key));node.value=value;node.dataset.t=key;return node;
      };
      $(id).replaceChildren(option("",anyKey),...values.map(value=>option(value,"tag_"+value)));
    }
    clearReviewQueue();
    updateControls(getOperation()!==null,getJob()?.state==="active");
  }
  function renderTagSummary(){
    const summary=queue?.tag_summary;
    $("review-tag-summary-panel").hidden=!summary;
    $("review-tag-summary-counts").textContent=summary?
      t("reviewTagReviewed")+": "+summary.reviewed_documents+" · "+
      t("reviewTagDocuments")+": "+summary.documents_with_positive_tags:"";
    $("review-tag-summary-items").replaceChildren(...Object.entries(summary?.counts||{}).map(([code,counts])=>{
      const row=document.createElement("tr"),name=make("th",t("tag_"+code));
      name.scope="row";row.dataset.tagCode=code;
      row.append(name,make("td",String(counts.suspected)),make("td",String(counts.present)));
      return row;
    }));
  }
  function refreshBulkControl(busy=Boolean(getOperation()),active=getJob()?.state==="active"){
    const button=$("review-queue-select-candidates");
    const candidates=displayedCandidates(queue,selection.size);
    button.disabled=busy||active||!getScanId()||!candidates||queue.scan_id!==getScanId()||queue.root_index!==root();
    button.textContent=t("reviewQueueSelectCandidates")+(queue?.filter==="extraction_candidate"?" ("+queue.items.length+")":"");
  }
  function renderCoverageSummary(){
    const summary=queue?.coverage_summary;
    $("review-coverage-panel").hidden=!summary;
    $("review-coverage-formats").replaceChildren(...Object.entries(summary?.by_format||{}).map(([format,counts])=>{
      const row=document.createElement("tr"),name=make("th",format==="other"?t("readyOther"):
        format==="text"?"TXT":format==="markdown"?"Markdown":format.toUpperCase());
      name.scope="row";row.dataset.format=format;
      row.append(name,make("td",String(counts.not_observed)),make("td",String(counts.completed)),
        make("td",String(counts.partial)));
      return row;
    }));
    $("review-coverage-gaps").replaceChildren(...Object.entries(summary?.recorded_gap_counts||{}).map(([gap,count])=>
      make("li",t(gap)+": "+count)));
    $("review-coverage-unknown").textContent=summary?
      t("reviewCoverageUnknown")+": "+summary.partial_without_gap_details:"";
  }
  function renderReviewQueue(){
    renderTagSummary();renderCoverageSummary();refreshBulkControl();
    $("review-queue-table").hidden=!queue;
    $("review-queue-summary").textContent=queue?
      t("reviewQueueFolder")+": "+queue.parent+" · "+
      (queue.tag?t("reviewQueueTag")+": "+t("tag_"+queue.tag)+" / "+
        t(queue.tag_state?"tag_"+queue.tag_state:"reviewQueueAnyTagState")+" · ":"")+
      t("graphExamined")+": "+queue.examined_files+" · "+
      t(queue.examined_all_observed_files?"graphAllObserved":"graphLimit")+" · "+
      Object.entries(queue.counts).map(([key,value])=>t("review_queue_"+key)+": "+value).join(" · ")+" · "+
      (queue.unobserved_extraction?
        t("reviewQueueReady")+": "+queue.unobserved_extraction.candidate+" · "+
        t("reviewQueueBlocked")+": "+queue.unobserved_extraction.blocked+" · "+
        t("reviewQueuePreviouslyRejected")+": "+queue.unobserved_extraction.previously_rejected+" · ":"")+
      t("reviewQueueShown")+": "+queue.items.length+"/"+queue.matched_in_examined+
      (queue.result_limit_reached?" · "+t("reviewQueueResultLimit"):""):"";
    $("review-queue-items").replaceChildren(...(queue?.items||[]).map(item=>{
      const row=document.createElement("tr");
      row.append(make("td",item.relative_path,"context-text"),
        make("td",t("review_queue_"+item.review_state)),
        make("td",item.observation_status?t(item.observation_status):t("reviewQueueUnknown")),
        make("td",Object.entries(item.tags).map(([key,value])=>t("tag_"+key)+": "+t("tag_"+value)).join(" · ")||t("noPositiveTags"),"context-text"));
      const action=make("td","");
      if(item.review_state==="not_observed"){
        const readiness=item.extraction_readiness;
        if(readiness?.candidate){
          if(readiness.previously_rejected)action.append(make("span",t("reviewQueuePriorRejectedHint"),"sub"));
          action.append(selectionButton(item,queue.scan_id,queue.root_index));
        }else{
          action.append(make("span",readiness?.reason?t("ready_"+readiness.reason):t("reviewQueueUnknown"),"sub"));
        }
      }else{
        const c=context(),epoch=queueEpoch,scan=queue.scan_id,index=queue.root_index;
        const button=make("button",t("savedEvidence"),"queue-evidence-action secondary");
        button.type="button";
        button.disabled=Boolean(getOperation()||getJob()?.state==="active")||!getScanId();
        button.addEventListener("click",()=>{
          if(getOperation()||getJob()?.state==="active"||!valid(c)||epoch!==queueEpoch||
             scan!==getScanId()||index!==root())return;
          run(()=>openSaved(item,scan,index,button));
        });
        action.append(button);
      }
      row.append(action);
      return row;
    }));
  }
  async function loadReviewQueue(){
    await analysis(async()=>{
      clearReviewQueue();
      const c=context(),epoch=queueEpoch,filter=$("review-queue-filter").value,
        parent=$("review-queue-parent").value,tag=$("review-queue-tag").value,
        tagState=$("review-queue-tag-state").value;
      const params=new URLSearchParams({root:String(c.root),scan_id:c.scan,parent,filter_by:filter});
      if(tag)params.set("tag",tag);
      if(tag&&tagState)params.set("tag_state",tagState);
      const result=await api("/api/review-queue?"+params);
      if(valid(c)&&epoch===queueEpoch&&filter===$("review-queue-filter").value&&
         parent===$("review-queue-parent").value&&result.parent===parent&&
         tag===$("review-queue-tag").value&&tagState===$("review-queue-tag-state").value&&
         (result.tag||"")===tag&&(result.tag_state||"")===tagState&&
         result.root_index===c.root&&result.scan_id===c.scan&&result.filter===filter){
        queue=result;renderReviewQueue();
      }
    });
  }
  function selectedBody(){return {scan_id:getScanId(),root:root(),items:[...selection.keys()]};}
  function selectionButton(item,scan,index){
    const button=make("button",t(selection.has(item.item_id)?"batchRemove":"batchAdd"),"batch-selection-action secondary");
    button.type="button";button.dataset.itemId=item.item_id;
    button.disabled=Boolean(getOperation()||getJob()?.state==="active")||
      (!selection.has(item.item_id)&&selection.size>=maxSelection);
    button.addEventListener("click",()=>{
      if(getOperation()||getJob()?.state==="active"||scan!==getScanId()||index!==root())return;
      const restoreFocus=button.closest("#review-queue-items")&&document.activeElement===button;
      if(selection.has(item.item_id))selection.delete(item.item_id);
      else if(selection.size<maxSelection)selection.set(item.item_id,item.relative_path);
      invalidateProposal();render();renderJob();
      if(restoreFocus){
        const replacement=[...$("review-queue-items").querySelectorAll(".batch-selection-action")]
          .find(node=>node.dataset.itemId===item.item_id);
        replacement?.focus();
      }
    });
    return button;
  }
  function render(){
    renderReviewQueue();
    $("batch-selection-count").textContent=t("batchSelected")+": "+selection.size+" / "+maxSelection;
    $("batch-selection").replaceChildren(...[...selection.values()].map(name=>make("li",name)));
    for(const button of document.querySelectorAll(".batch-selection-action"))
      button.textContent=t(selection.has(button.dataset.itemId)?"batchRemove":"batchAdd");
    $("batch-preview-result").textContent=proposal?
      t("batchApprovedBytes")+": "+proposal.approved_bytes+" · "+t("pending")+": "+
      proposal.items.filter(row=>row.status==="pending").length+" · "+t("batch_rejected")+": "+
      proposal.items.filter(row=>row.status==="rejected").length:"";
    $("batch-digest").textContent=proposal?.approval_digest||"";
    const list=$("batch-list"), previous=current?.batch_id||list.value;
    list.replaceChildren(...jobs.map(job=>{
      const option=make("option",job.batch_id.slice(0,8)+" · "+t(job.state)+" · "+t("pending")+": "+job.counts.pending);
      option.value=job.batch_id;return option;
    }));
    if(jobs.some(job=>job.batch_id===previous))list.value=previous;
    $("batch-progress").textContent=current?
      t(current.state)+" · "+Object.entries(current.counts).map(([key,value])=>t("batch_"+key)+": "+value).join(" · ")+
      (current.current_scan?"":" · "+t("batchStale")):"";
    const rows=current?.items||proposal?.items||[];
    $("batch-items").replaceChildren(...rows.map((item,index)=>{
      const row=document.createElement("tr");
      row.append(make("td",String((item.ordinal??index)+1)+" · "+item.item_id),
                 make("td",t("batch_"+item.status)),make("td",item.reason||""));
      return row;
    }));
    $("extraction-readiness-result").textContent=readiness?
      t("graphExamined")+": "+readiness.examined_files+" · "+
      t(readiness.examined_all_observed_files?"graphAllObserved":"graphLimit")+" · "+
      t("status")+": "+t(readiness.inventory_status)+" · "+
      t("readyCandidate")+": "+readiness.counts.candidate+" · "+
      t("readyBlocked")+": "+readiness.counts.blocked+" · "+
      t("graph_read_denied")+": "+readiness.counts.read_denied:"";
    $("extraction-readiness-table").hidden=!readiness;
    $("extraction-readiness-formats").replaceChildren(...Object.entries(readiness?.by_format||{}).map(([format,counts])=>{
      const row=document.createElement("tr"), name=make("th",format==="other"?t("readyOther"):
        format==="text"?"TXT":format==="markdown"?"Markdown":format.toUpperCase());
      name.scope="row";row.append(name,make("td",String(counts.candidate)),make("td",String(counts.blocked)));
      return row;
    }));
    $("extraction-readiness-blockers").textContent=readiness?
      Object.entries(readiness.blocked_by_reason).map(([reason,n])=>t("ready_"+reason)+": "+n).join(" · "):"";
    $("graph-coverage-result").textContent=graph?
      t("graphExamined")+": "+graph.examined_files+" · "+
      t(graph.examined_all_observed_files?"graphAllObserved":"graphLimit")+" · "+
      Object.entries(graph.counts).map(([key,value])=>t("graph_"+key)+": "+value).join(" · ")+" · "+
      t("graphEdges")+": "+Object.values(graph.edges_by_status).reduce((a,b)=>a+b,0):"";
  }
  function updateControls(busy,active){
    const blocked=busy||active||!getScanId();
    for(const button of document.querySelectorAll(".batch-selection-action"))
      button.disabled=blocked||(!selection.has(button.dataset.itemId)&&selection.size>=maxSelection);
    for(const button of $("review-queue-items").querySelectorAll(".queue-evidence-action"))
      button.disabled=blocked;
    $("batch-clear").disabled=busy||!selection.size;
    $("batch-preview").disabled=blocked||!selection.size;
    $("batch-start").disabled=blocked||!proposal||!proposal.items.some(item=>item.status==="pending");
    $("batch-list-load").disabled=busy||!getScanId();
    $("batch-list").disabled=busy||!jobs.length;
    $("batch-status-load").disabled=busy||!jobs.length;
    $("batch-step").disabled=blocked||!current?.resume_allowed;
    $("batch-cancel").disabled=busy||current?.state!=="active";
    $("graph-coverage-load").disabled=busy||!getScanId();
    $("extraction-readiness-load").disabled=blocked;
    refreshBulkControl(busy,active);
    $("review-queue-load").disabled=blocked;
    $("review-queue-filter").disabled=blocked;
    $("review-queue-parent").disabled=blocked;
    $("review-queue-tag").disabled=blocked||$("review-queue-tag").options.length<=1;
    $("review-queue-tag-state").disabled=blocked||!$("review-queue-tag").value||
      $("review-queue-tag-state").options.length<=1;
  }
  function upsert(job){
    const {items,...summary}=job;
    jobs=[summary,...jobs.filter(row=>row.batch_id!==job.batch_id)];current=job;
  }
  async function preview(){
    await analysis(async()=>{
      const c=context(),body=selectedBody();proposal=null;current=null;render();
      const result=await api(base+"/preview",body);
      if(valid(c)){proposal=result;render();}
    });
  }
  async function start(){
    if(!proposal||!window.confirm(t("batchApprovalConfirm")+"\n"+proposal.approval_digest))return;
    const accepted=proposal;
    await analysis(async()=>{
      const c=context(),body=selectedBody();proposal=null;render();
      const result=await api(base+"/start",{...body,approval_digest:accepted.approval_digest,confirmed:true});
      if(valid(c)){selection.clear();upsert(result);graph=null;clearReviewQueue();render();}
    });
  }
  async function list(){
    await analysis(async()=>{
      const c=context();jobs=[];current=null;proposal=null;render();
      const result=await api(base+"?root="+c.root);
      if(valid(c)){jobs=result.batches;render();}
    });
  }
  async function load(){
    await analysis(async()=>{
      const c=context(),id=$("batch-list").value;current=null;proposal=null;render();
      if(!id)return;
      const result=await api(path(id));
      if(valid(c)&&result.root_index===c.root){upsert(result);render();}
    });
  }
  async function advance(cancel){
    if(!current)return;
    const accepted=current;
    const pending=accepted.items.find(item=>item.status==="pending");
    if(!cancel&&(!accepted.resume_allowed||!pending))return;
    if(!window.confirm(t(cancel?"batchCancelConfirm":"batchStepConfirm")+
        "\n"+accepted.batch_id+(cancel?"":" / "+String(pending.ordinal+1))))return;
    await analysis(async()=>{
      const c=context();current=null;graph=null;render();
      const body=cancel?{confirmed:true}:{confirmed:true,expected_ordinal:pending.ordinal};
      const result=await api(path(accepted.batch_id)+(cancel?"/cancel":"/step"),body);
      if(valid(c)&&result.root_index===c.root){upsert(result);clearReviewQueue();render();}
    });
  }
  async function loadReadiness(){
    await analysis(async()=>{
      const c=context();readiness=null;render();
      const result=await api("/api/extraction-readiness?"+new URLSearchParams({root:String(c.root),scan_id:c.scan}));
      if(valid(c)&&result.root_index===c.root&&result.scan_id===c.scan){readiness=result;render();}
    });
  }
  async function coverage(){
    await analysis(async()=>{
      const c=context();graph=null;render();
      const result=await api("/api/graph-coverage?"+new URLSearchParams({root:String(c.root),scan_id:c.scan}));
      if(valid(c)){graph=result;render();}
    });
  }
  $("batch-clear").addEventListener("click",()=>{selection.clear();invalidateProposal();render();renderJob();});
  $("batch-preview").addEventListener("click",()=>run(preview));
  $("batch-start").addEventListener("click",()=>run(start));
  $("batch-list-load").addEventListener("click",()=>run(list));
  $("batch-list").addEventListener("change",()=>{current=null;proposal=null;renderJob();$("batch-progress").textContent="";$("batch-items").replaceChildren();});
  $("batch-status-load").addEventListener("click",()=>run(load));
  $("batch-step").addEventListener("click",()=>run(()=>advance(false)));
  $("batch-cancel").addEventListener("click",()=>run(()=>advance(true)));
  $("graph-coverage-load").addEventListener("click",()=>run(coverage));
  $("extraction-readiness-load").addEventListener("click",()=>run(loadReadiness));
  $("review-queue-filter").addEventListener("change",clearReviewQueue);
  $("review-queue-parent").addEventListener("input",clearReviewQueue);
  $("review-queue-tag").addEventListener("change",()=>{
    $("review-queue-tag-state").value="";clearReviewQueue();renderJob();
  });
  $("review-queue-tag-state").addEventListener("change",clearReviewQueue);
  $("review-queue-load").addEventListener("click",()=>run(loadReviewQueue));
  $("review-queue-select-candidates").addEventListener("click",()=>{
    const candidates=displayedCandidates(queue,selection.size);
    if(!candidates||getOperation()||getJob()?.state==="active"||!getScanId()||
       queue.scan_id!==getScanId()||queue.root_index!==root())return;
    for(const item of candidates)selection.set(item.item_id,item.relative_path);
    invalidateProposal();render();renderJob();
  });
  return {clear,render,updateControls,selectionButton,clearReviewQueue,setReviewCapabilities};
}
