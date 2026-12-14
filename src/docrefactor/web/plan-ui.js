// Simple affected-path comparison over the existing immutable draft service.
export function createPlanUI({$,t,make,metric,api,analysis,run,renderJob,getOperation,getJob,getScanId,getScopeDigest,setPair,renderPairs}){
  let loaded=null,taxonomy=null,display=null,proposal=null,accepted=null,excluded=new Set(),renames=new Map(),destinations=new Map(),epoch=0,dirty=false;
  let treeData=null,inspection=null,treeMode="list",selection=null;
  const outlineBranches={before:new Map(),after:new Map()},OUTLINE_LIMIT=400,OUTLINE_DEPTH=32;
  let folderPage=null,folderEpoch=0,folderBusy=false;
  let manualChoices=new Map(),filePage=null,fileEpoch=0,fileBusy=false,retirement=null,duplicate=null;
  const retirementInput=value=>value?{keep_item_id:value.keep_item_id,designation_id:value.designation_id,family_digest:value.family_digest}:null;
  const sameRetirement=(a,b)=>JSON.stringify(retirementInput(a))===JSON.stringify(retirementInput(b));
  function matchesDuplicate(value,keep){
    if(keep===undefined)return value===undefined;
    return value?.keep_item_id===keep&&typeof value.keep_path==="string"&&
      /^[0-9a-f]{64}$/.test(value.comparison_digest)&&value.evidence==="historical_selected_byte_equality"&&
      value.live_equality_verified===false&&value.archive_authorized===false&&value.eligible_for_removal===false&&
      Number.isSafeInteger(value.comparison_bytes)&&value.comparison_bytes>=0&&value.comparison_bytes<=64*1024*1024&&
      JSON.stringify(value.compared_item_ids)===JSON.stringify([keep,...[...manualChoices.keys()].sort()]);
  }
  const retained=()=>retirement||duplicate;
  const retainedLabel=()=>retirement?"planVersionRetirement":duplicate?.comparison_digest?"planDuplicateRetirement":"planDuplicatePending";
  function matchesRetainedPath(result){
    const value=result.version_retirement||result.duplicate_retirement;
    return !retained()?!value:value?.keep_path===retained().keep_path&&
      (!result.version_retirement||(value.lineage_verified===false&&value.content_verified===false&&value.archive_authorized===false));
  }
  const selectedFile=()=>filePage?.items.find(item=>item.item_id===$("manual-file").value);
  const parentOf=path=>path.split("/").slice(0,-1).join("/");
  const manualMode=()=>$("plan-mode").value==="manual";
  const manualValues=()=>[...manualChoices].map(([id,choice])=>id+"="+choice.target).sort();
  const storedManualValues=placement=>Object.entries(placement.manual_moves||{}).map(([id,path])=>id+"="+path).sort();
  const root=()=>Number($("root").value);
  const renameValues=()=>[...renames].map(([id,name])=>id+"="+name).sort();
  const storedRenames=placement=>new Map(Object.entries(placement.renames||{}));
  const destinationValues=()=>[...destinations].map(([id,folder])=>id+"="+folder).sort();
  const storedDestinations=placement=>new Map(Object.entries(placement.destinations||{}));
  const canRun=()=>getOperation()===null&&getJob()?.state!=="active"&&!!getScanId();
  function valid(stamp,selected,scan,scope){return stamp===epoch&&selected===root()&&scan===getScanId()&&scope===getScopeDigest();}
  const manual=()=>display?.placement?.planning_mode==="manual";
  const saved=()=>!dirty&&!proposal&&display?.plan_persisted===true&&loaded?.status==="current_blocked";
  function invalidate(clearDisplay=false){
    epoch++;proposal=null;accepted=null;dirty=true;treeData=null;inspection=null;selection=null;
    clearOutline();treeMode="list";$("plan-tree-term").value="";renderDetails();
    if(clearDisplay)display=null;
    $("plan-digest").textContent="";$("plan-save").disabled=true;renderNextAction();
  }
  function clear(){
    invalidate(true);loaded=null;taxonomy=null;excluded=new Set();renames=new Map();destinations=new Map();dirty=false;
    folderEpoch++;folderPage=null;folderBusy=false;
    $("target-category").replaceChildren();$("target-folder").replaceChildren();
    $("target-editor-message").textContent="";
    $("plan-targets").value="";
    $("plan-mode").value="taxonomy";manualChoices=new Map();retirement=null;duplicate=null;clearFilePicker();render();
  }
  function clearFilePicker(){
    fileEpoch++;filePage=null;fileBusy=false;
    $("manual-file-query").value="";$("manual-filename").value="";
    $("manual-file").replaceChildren();$("manual-file-message").textContent="";$("manual-keep-status").textContent="";
  }
  function setRetained(version,copy){
    retirement=version;duplicate=copy;
    manualChoices=new Map();excluded=new Set();
    invalidate(true);$("manual-keep-status").textContent="";render();renderJob();
  }
  async function chooseVersionKeep(){
    if($("manual-keep-version").disabled||!canRun())return;
    const file=selectedFile();
    if(!file)return;
    const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest(),request=fileEpoch;
    await analysis(async()=>{
      const family=await api("/api/versions?"+new URLSearchParams({root:String(selected),scan_id:scan,item_id:file.item_id}));
      if(!valid(stamp,selected,scan,scope)||request!==fileEpoch||!manualMode()||selectedFile()?.item_id!==file.item_id)return;
      const choice=family.designation;
      if(family.scope_digest!==scope||family.scan_id!==scan||family.root_index!==selected||
         family.item_id!==file.item_id||family.status!=="completed"||family.designation_available!==true||
         !Array.isArray(family.members)||family.members.length>32||
         choice?.selected_item_id!==file.item_id||!Number.isSafeInteger(choice.id)||choice.id<1||
         !/^[0-9a-f]{64}$/.test(family.family_digest)||
         choice.family_digest!==family.family_digest||
         !family.members.some(member=>member.item_id===file.item_id&&member.path===file.relative_path)){
        $("manual-keep-status").textContent=t("planVersionDesignationNeeded");return;
      }
      setRetained({keep_item_id:file.item_id,keep_path:file.relative_path,designation_id:choice.id,family_digest:family.family_digest},null);
    });
  }
  function chooseDuplicateKeep(){
    if($("manual-keep-duplicate").disabled||!canRun())return;
    const file=selectedFile();
    if(file)setRetained(null,{keep_item_id:file.item_id,keep_path:file.relative_path});
  }
  function renderManualPicker(){
    const select=$("manual-file"),previous=select.value;
    const placeholder=make("option",t("planManualChoose"));placeholder.value="";
    select.replaceChildren(placeholder,...(filePage?.items||[]).map(item=>{
      const option=make("option",item.relative_path);option.value=item.item_id;return option;
    }));
    if(filePage?.items.some(item=>item.item_id===previous))select.value=previous;
    const out=$("manual-moves");out.replaceChildren();
    const keep=retained();
    $("manual-keep-status").textContent=keep?t(retainedLabel())+": "+keep.keep_path:"";
    for(const [id,choice] of manualChoices){
      const row=make("div","","guided-pair");
      const edit=make("button",t("planManualEdit"),"secondary"),remove=make("button",t("workflowRemove"),"secondary");
      edit.type=remove.type="button";
      edit.disabled=remove.disabled=fileBusy||getOperation()!==null||getJob()?.state==="active";
      edit.setAttribute("aria-label",t("planManualEdit")+" "+choice.source);
      remove.setAttribute("aria-label",t("workflowRemove")+" "+choice.source);
      edit.addEventListener("click",()=>{
        if(edit.disabled)return;
        fileEpoch++;filePage={items:[{item_id:id,relative_path:choice.source}],next_after:null,term:""};
        $("manual-file-query").value="";renderManualPicker();select.value=id;
        $("manual-filename").value=choice.target.split("/").at(-1);
        const folder=choice.target.split("/").slice(0,-1).join("/");
        if(folderPage?.items.some(item=>item.kind==="directory"&&item.relative_path===folder))
          $("target-folder").value=folder;
        else $("target-folder").value="";
        renderJob();
      });
      remove.addEventListener("click",()=>{
        if(remove.disabled)return;
        manualChoices.delete(id);excluded.delete(id);invalidate(true);render();renderJob();
      });
      row.append(make("strong",choice.source,"pair-key"),make("span","→","pair-arrow"),
        make("span",choice.target,"pair-value"),edit,remove);
      if(excluded.has(id))row.append(make("span",t("planKept"),"sub"));
      out.append(row);
    }
    if(!manualChoices.size)out.append(make("p",t("workflowNoPairs"),"sub"));
  }
  async function searchFiles(cursor=""){
    if(!loaded||!manualMode()||fileBusy)return;
    const term=$("manual-file-query").value.trim();
    if(!term||cursor&&term!==filePage?.term)return;
    const request=++fileEpoch,stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    fileBusy=true;renderJob();
    try{
      const query=new URLSearchParams({root:String(selected),scan_id:scan,term,after:cursor,limit:"100"});
      const result=await api("/api/search?"+query);
      if(request!==fileEpoch||!valid(stamp,selected,scan,scope)||!manualMode())return;
      if(result.scan_id!==scan||result.root_index!==selected||!Array.isArray(result.items)||result.items.length>100||
         result.items.some(item=>typeof item.relative_path!=="string"||typeof item.item_id!=="string")||
         !(result.next_after===null||typeof result.next_after==="string"))
        throw new Error("invalid_plan_file_result");
      filePage={term,items:result.items.filter(item=>item.kind==="file"),next_after:result.next_after};
      $("manual-file").value="";$("manual-filename").value="";
      $("manual-file-message").textContent=filePage.items.length?"":t("planManualNoFiles");
      renderManualPicker();
    }finally{
      if(request===fileEpoch){fileBusy=false;renderJob();}
    }
  }
  function addManualChoice(){
    if($("manual-move-add").disabled)return;
    const file=filePage?.items.find(item=>item.item_id===$("manual-file").value);
    const folder=$("target-folder").value,name=$("manual-filename").value;
    if(!file||!folderPage?.items.some(item=>item.kind==="directory"&&item.relative_path===folder)||
       !name||/[\\/\r\n]/.test(name)||(!manualChoices.has(file.item_id)&&manualChoices.size>=128)){
      $("manual-file-message").textContent=t("workflowInvalidTarget");return;
    }
    const target=folder+"/"+name;
    const keep=retained();
    if(target===file.relative_path||(keep&&(file.item_id===keep.keep_item_id||parentOf(file.relative_path)!==parentOf(keep.keep_path)||folder===parentOf(keep.keep_path)))||
       (duplicate&&!manualChoices.has(file.item_id)&&manualChoices.size>=15)){$("manual-file-message").textContent=t("workflowInvalidTarget");return;}
    manualChoices.set(file.item_id,{source:file.relative_path,target});excluded.delete(file.item_id);
    invalidate(true);$("manual-file-message").textContent=t("workflowPreviewTarget");render();renderJob();
  }
  function renderDestinationPicker(){
    const category=$("target-category"),folder=$("target-folder");
    const previousCategory=category.value,previousFolder=folder.value;
    const categories=taxonomy?.status==="current_historical"?[...new Set(Object.values(taxonomy.revision?.rules||{}))].sort():[];
    const placeholder=(key)=>{const option=make("option",t(key));option.value="";return option;};
    category.replaceChildren(placeholder("workflowChooseCategory"),...categories.map(name=>{
      const option=make("option",name);option.value=name;return option;
    }));
    if(categories.includes(previousCategory))category.value=previousCategory;
    const directories=folderPage?.items.filter(item=>item.kind==="directory")||[];
    folder.replaceChildren(placeholder("workflowChooseFolder"),...directories.map(item=>{
      const option=make("option",item.relative_path.split("/").at(-1));option.value=item.relative_path;return option;
    }));
    if(directories.some(item=>item.relative_path===previousFolder))folder.value=previousFolder;
    $("target-folder-path").textContent=folderPage?.parent||".";
    $("plan-category-field").hidden=manualMode();$("target-add").hidden=manualMode();
    $("plan-taxonomy-advanced").hidden=manualMode();$("target-pairs").hidden=manualMode();
    $("plan-manual-picker").hidden=!manualMode();$("manual-move-add").hidden=!manualMode();
    $("manual-moves").hidden=!manualMode();
    if(manualMode()){
      $("target-pairs").replaceChildren();renderManualPicker();
    }else{
      $("manual-moves").replaceChildren();renderPairs("plan-targets","target-pairs");
    }
  }
  async function loadFolders(parent=".",cursor=""){
    if(!loaded||(!manualMode()&&taxonomy?.status!=="current_historical")||folderBusy)return;
    const request=++folderEpoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    folderBusy=true;renderJob();
    try{
      const query=new URLSearchParams({root:String(selected),scan_id:scan,parent,after:cursor,limit:"100"});
      const result=await api("/api/tree?"+query);
      if(request!==folderEpoch||selected!==root()||scan!==getScanId()||scope!==getScopeDigest())return;
      if(result.scan_id!==scan||Number(result.root_index)!==selected||!Array.isArray(result.items)||result.items.length>100)
        throw new Error("invalid_plan_folder_result");
      folderPage={parent,items:result.items,next_after:result.next_after};
      $("target-folder").value="";renderDestinationPicker();
    }finally{
      if(request===folderEpoch){folderBusy=false;renderJob();}
    }
  }
  function renderHandoff(){
    // A handoff is an observation of the last loaded/saved draft only.
    // Never infer native eligibility, generate commands or dispatch a worker.
    const visible=Boolean(saved()&&manual()&&display.root_index===root()&&
      display.scan_id===getScanId()&&display.scope_digest===getScopeDigest()&&
      typeof display.revision_digest==="string"&&/^[0-9a-f]{64}$/.test(display.revision_digest));
    $("plan-handoff").hidden=!visible;
    $("plan-handoff-digest").value=visible?display.revision_digest:"";
    $("plan-handoff-summary").textContent=visible?
      t(display.version_retirement?"planHandoffVersion":display.duplicate_retirement?"planHandoffDuplicate":"planHandoffManual")+
      " · "+t("planSelected")+": "+(display.placement.candidates.length-display.excluded_item_ids.length):"";
    $("plan-handoff-limit").hidden=!visible||
      (display.placement.candidates.length>=1&&display.placement.candidates.length<=2&&!display.excluded_item_ids.length&&root()===0);
  }
  function renderNextAction(){
    renderHandoff();
    $("plan-next-action").textContent=!loaded?"":t(dirty?"planNextPreview":proposal?"planNextReview":saved()?"planNextCompare":manualMode()?"planManualHint":taxonomy?.status==="current_historical"?"planNextAssign":"planNextClassify");
    $("plan-review-section").hidden=!display;
    $("plan-review-section").classList.toggle("stale-preview",dirty);
  }
  function render(){
    $("plan-panel").hidden=!loaded;
    renderNextAction();
    renderDestinationPicker();
    $("plan-status").textContent=loaded?t("plan_"+(proposal?"preview":dirty?"edited":loaded.status)):"";
    $("plan-binding").textContent=loaded?loaded.scope_digest+" · "+getScanId()+(loaded.id===null?"":" · #"+loaded.id):"";
    $("plan-categories").textContent=manualMode()?(retained()?t(retainedLabel())+": "+retained().keep_path:t("planManualModeInfo")):taxonomy?t("planCategories")+": "+[...new Set(Object.values(taxonomy.revision?.rules||{}))].sort().join(", "):"";
    $("plan-digest").textContent=proposal?.revision_digest||"";
    $("plan-summary").replaceChildren();$("plan-comparison").replaceChildren();renderDetails();
    if(!display)return;
    const candidates=display.placement.candidates;
    const selected=candidates.filter(item=>!excluded.has(item.item_id));
    $("plan-summary").append(metric("planSelected",selected.length),metric("planExcluded",candidates.length-selected.length),metric("planActionable",0));
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    for(const key of ["planKeep","planBefore","planAfter","planDestination","planRename","planBlockers"]){const th=make("th",t(key));th.scope="col";header.append(th);}
    head.append(header);table.append(head,body);
    for(const candidate of candidates){
      const tr=document.createElement("tr"),keep=document.createElement("input"),cell=document.createElement("td");
      keep.type="checkbox";keep.checked=excluded.has(candidate.item_id);
      keep.disabled=manual()||getOperation()!==null||getJob()?.state==="active";
      keep.setAttribute("aria-label",t("planKeep")+" "+candidate.source_path);
      keep.addEventListener("change",()=>{
        if(keep.checked)excluded.add(candidate.item_id);else excluded.delete(candidate.item_id);
        invalidate();render();renderJob();
      });
      cell.append(keep);
      const edit=document.createElement("input"),editCell=document.createElement("td");
      const originalName=candidate.source_path.split("/").at(-1);
      edit.type="text";edit.maxLength=120;edit.autocomplete="off";
      edit.value=manual()?candidate.target_path.split("/").at(-1):renames.get(candidate.item_id)||"";edit.placeholder=originalName;
      edit.setAttribute("aria-label",t("planRename")+" "+candidate.source_path);
      edit.disabled=manual()||getOperation()!==null||getJob()?.state==="active";
      edit.addEventListener("input",()=>{
        if(edit.value&&edit.value!==originalName)renames.set(candidate.item_id,edit.value);
        else renames.delete(candidate.item_id);
        invalidate();$("plan-status").textContent=t("plan_edited");renderJob();
      });
      editCell.append(edit);
      const folderEdit=document.createElement("input"),folderCell=document.createElement("td");
      const defaultFolder=manual()?candidate.target_path.split("/").slice(0,-1).join("/"):display.placement.targets[candidate.category];
      folderEdit.type="text";folderEdit.maxLength=512;folderEdit.autocomplete="off";
      folderEdit.value=manual()?defaultFolder:destinations.get(candidate.item_id)||"";folderEdit.placeholder=defaultFolder;
      folderEdit.setAttribute("aria-label",t("planDestination")+" "+candidate.source_path);
      folderEdit.disabled=manual()||getOperation()!==null||getJob()?.state==="active";
      folderEdit.addEventListener("input",()=>{
        if(folderEdit.value&&folderEdit.value!==defaultFolder)destinations.set(candidate.item_id,folderEdit.value);
        else destinations.delete(candidate.item_id);
        invalidate();$("plan-status").textContent=t("plan_edited");renderJob();
      });
      folderCell.append(folderEdit);
      const original=make("td",candidate.source_path,"context-text plan-path-cell");
      const target=make("td",keep.checked?candidate.source_path:candidate.target_path,"context-text plan-path-cell");
      const state=make("td","","plan-row-status");
      state.append(make("strong",t(keep.checked?"planKept":"planProposalOnly"),"plan-status-tag"));
      if(!keep.checked&&candidate.blockers.length){
        const reasons=make("ul","","plan-reason-list");
        for(const code of candidate.blockers)reasons.append(make("li",t("plan_"+code)));
        state.append(reasons);
      }
      tr.append(cell,original,target,folderCell,editCell,state);
      body.append(tr);
    }
    $("plan-comparison").append(table);
  }
  // A bounded presentation of the existing inspection, not a second preflight.
  // Partition operations, not edges: an edge may appear from both endpoints.
  const qualityKeys=["changed","unresolved","incomplete","limited_no_change"];
  function planQuality(result){
    const selected=display.placement.candidates.filter(item=>!display.excluded_item_ids.includes(item.item_id));
    const expected=new Map(selected.map(item=>[item.item_id,item]));
    if(expected.size!==selected.length||result.operations.length!==selected.length)
      throw new Error("invalid_plan_result");
    const counts=Object.fromEntries(qualityKeys.map(key=>[key,0]));
    for(const operation of result.operations){
      const candidate=expected.get(operation.item_id);
      if(!candidate||candidate.source_path!==operation.source_path||candidate.target_path!==operation.target_path)
        throw new Error("invalid_plan_result");
      expected.delete(operation.item_id);
      const impact=operation.dependency_impact;
      if(!impact||!["partial","limit","unavailable","not_evaluated"].includes(impact.status))
        throw new Error("invalid_plan_result");
      if(impact.status!=="partial"){counts.incomplete++;continue;}
      const keys=["incoming_edges","incoming_relation_changes","outgoing_resolved_edges","outgoing_relation_changes","outgoing_unresolved_edges"];
      if(!keys.every(key=>Number.isSafeInteger(impact[key])&&impact[key]>=0&&impact[key]<=128)||
         impact.incoming_relation_changes>impact.incoming_edges||
         impact.outgoing_relation_changes>impact.outgoing_resolved_edges||
         impact.outgoing_resolved_edges+impact.outgoing_unresolved_edges>128||
         typeof impact.outgoing_observed!=="boolean"||
         !["not_observed","reference_not_evaluated","reference_truncated","limited_reference_observed"].includes(impact.outgoing_coverage)||
         impact.outgoing_observed!==(impact.outgoing_coverage!=="not_observed"))
        throw new Error("invalid_plan_result");
      if(impact.incoming_relation_changes||impact.outgoing_relation_changes)counts.changed++;
      else if(impact.outgoing_unresolved_edges)counts.unresolved++;
      else if(impact.outgoing_coverage!=="limited_reference_observed")counts.incomplete++;
      else counts.limited_no_change++;
    }
    return counts;
  }
  function renderPlanQuality(result){
    const counts=planQuality(result),section=make("div","","group");
    section.id="plan-quality-summary";
    section.append(make("h3",t("planQualityTitle")),make("p",t("planQualityHint"),"sub"));
    const list=make("dl","");
    for(const key of qualityKeys){
      const label=make("dt",t("planQuality_"+key)),value=make("dd",String(counts[key]));
      value.dataset.quality=key;list.append(label,value);
    }
    section.append(list);return section;
  }
  function renderDetails(){
    $("plan-tree-panel").hidden=!treeData;
    $("plan-tree-parent").textContent=treeData?(treeData.term?t("search")+": "+treeData.term:treeData.parent):"";
    renderTrees();
    $("plan-inspection-panel").hidden=!inspection;
    $("plan-inspection-digest").textContent=inspection?.inspection_digest||"";
    const out=$("plan-inspection-results");out.replaceChildren();
    if(inspection){
      const conclusion=make("div","","plan-inspection-conclusion");
      conclusion.append(make("strong",t("planInspectBlockedTitle")),make("p",t("planInspectBlockedExplain"),"sub"));
      out.append(conclusion,make("p",t("planPreflightCaution"),"sub"));
      const readiness=make("div","","plan-readiness");
      readiness.append(make("h3",t("planRemainingChecks")));
      const historicalBytes=inspection.selected_logical_bytes===null?t("plan_check_unverified"):BigInt(inspection.selected_logical_bytes).toLocaleString(document.documentElement.lang);
      const summary=make("p",t("planSelected")+": "+inspection.selected_count+" · "+t("planHistoricalBytes")+": "+historicalBytes,"sub");
      readiness.append(summary);
      const checklist=make("ul","");
      for(const key of ["planGateIdentity","planGateRights","planGateDependencies","planGateStorage","planGateRecovery","planGateDryRun"])
        checklist.append(make("li",t(key)+": "+t("plan_check_unverified"),"context-text"));
      readiness.append(checklist);
      out.append(readiness,renderPlanQuality(inspection));
      const retirementImpact=inspection.retirement_impact;
      if(retirementImpact){
        const archive=make("div","","plan-readiness");
        archive.append(make("h3",t("planRetirementImpact")),
          make("p",t("planRetirementKept")+": "+retirementImpact.keep_path,"context-text"),
          make("p",t("planRetirementCaution"),"sub"),
          make("p",t("planRetirementObserved")+": "+retirementImpact.observed_candidates+"/"+retirementImpact.selected_candidates,"sub"));
        if(retirementImpact.counts){
          const counts=make("ul","");
          for(const [key,value] of Object.entries(retirementImpact.counts))
            counts.append(make("li",t("plan_archive_"+key)+": "+value,"context-text"));
          archive.append(counts);
        }else archive.append(make("p",t("planRetirementIncomplete"),"context-text"));
        out.append(archive);
      }
      const graph=inspection.historical_move_graph,layers=new Map();
      if(graph){
        graph.layers.forEach((items,index)=>items.forEach(item=>layers.set(item,index+1)));
        out.append(make("p",t("planMoveGraph")+": "+t("plan_graph_"+graph.status)+" · "+t("planGraphEdges")+": "+graph.edge_count+" · "+t("planGraphConflicts")+": "+graph.conflict_count+" · "+t("planGraphCycleItems")+": "+graph.cycle_count,"sub"));
      }
      const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
      for(const key of ["planBefore","planAfter","planSourceCheck","planTargetCheck","planProcessAccess","planDependencyImpact","planBlockers"]){const th=make("th",t(key));th.scope="col";header.append(th);}
      head.append(header);table.append(head,body);
      for(const item of inspection.operations){
        const tr=document.createElement("tr");
        for(const value of [item.source_path,item.target_path,t("plan_check_"+item.source_state),t("plan_check_"+item.target_state)])tr.append(make("td",value,"context-text"));
        if(layers.has(item.item_id))tr.lastElementChild.append(make("div",t("planGraphLayer")+": "+layers.get(item.item_id),"context-text"));
        if(item.portable_target_observation)tr.lastElementChild.append(make("div",t("planPortableTarget")+": "+t("plan_portable_"+item.portable_target_observation),"context-text"));
        const access=item.process_access||{status:"not_evaluated"},cell=document.createElement("td");
        cell.append(make("p",t("plan_access_"+access.status),"context-text"));
        if(access.status==="observed"){
          const fields=access.scheme==="windows_dacl"?
            [["planSourceRead",access.source_read],["planSourceDelete",access.source_delete],["planSourceDeleteChild",access.source_parent_delete_child],["planSourceTraverse",access.source_parent_traverse],["planTargetAddFile",access.target_parent_add_file],["planTargetTraverse",access.target_parent_traverse]]:
            [["planSourceRead",access.source_read],["planSourceParent",access.source_parent_write_search],["planTargetParent",access.target_parent_write_search]];
          for(const [key,value] of fields)
            cell.append(make("div",t(key)+": "+t("plan_access_"+value),"context-text"));
          if(access.sticky_parent_observed)cell.append(make("div",t("planStickyParent"),"context-text"));
        }
        const impact=item.dependency_impact||{status:"not_evaluated"},dep=document.createElement("td");
        dep.append(make("p",t("plan_dep_"+impact.status),"context-text"));
        if(impact.status==="partial"){
          for(const [key,value] of [["planIncomingEdges",impact.incoming_edges],["planIncomingChanges",impact.incoming_relation_changes],["planOutgoingEdges",impact.outgoing_resolved_edges],["planOutgoingChanges",impact.outgoing_relation_changes],["planUnresolvedEdges",impact.outgoing_unresolved_edges]])
            dep.append(make("div",t(key)+": "+value,"context-text"));
          if(impact.archival_edges){
            for(const [key,value] of Object.entries(impact.archival_edges))
              dep.append(make("div",t("plan_archive_"+key)+": "+value,"context-text"));
          }
          if(impact.outgoing_coverage)dep.append(make("div",t("planOutgoingCoverage")+": "+t("plan_coverage_"+impact.outgoing_coverage),"context-text"));
          else if(!impact.outgoing_observed)dep.append(make("div",t("planNoOutgoingObservation"),"context-text"));
        }
        const blocked=document.createElement("td"),reasons=document.createElement("ul");
        for(const code of item.blockers)reasons.append(make("li",t("plan_"+code),"context-text"));
        blocked.append(reasons);tr.append(cell,dep,blocked);body.append(tr);
      }
      out.append(table);
    }
  }
  function clearOutline(){
    for(const side of ["before","after"])outlineBranches[side].clear();
    $("plan-outline-status").textContent="";
  }
  function selectTreeItem(item){
    const candidate=display.placement.candidates.find(c=>c.item_id===item.item_id&&!excluded.has(c.item_id));
    selection={id:item.item_id,before:candidate?.source_path||item.relative_path,
      after:candidate?.target_path||item.relative_path,moved:item.moved,collision:item.collision};
    renderSelection();renderJob();
  }
  function outlineCount(side){
    return (treeData?.[side]?.length||0)+[...outlineBranches[side].values()].reduce((sum,page)=>sum+page.items.length,0);
  }
  function outlineFocus(side,path,more=false){
    const buttons=$("plan-tree-"+side).querySelectorAll(more?"button[data-more-path]":"button[data-path]");
    [...buttons].find(button=>(more?button.dataset.morePath:button.dataset.path)===path)?.focus();
  }
  function collapseOutline(side,path){
    const branches=outlineBranches[side];
    for(const key of branches.keys())if(key===path||key.startsWith(path+"/"))branches.delete(key);
    $("plan-outline-status").textContent="";
    renderTrees();renderJob();outlineFocus(side,path);
  }
  async function expandOutline(side,path,depth,more=false){
    if(!canRun()||!saved()||!treeData||treeMode!=="list")return;
    const branches=outlineBranches[side],previous=branches.get(path);
    if(!more&&previous){collapseOutline(side,path);return;}
    if(more&&(!previous||previous.next===null))return;
    const remaining=OUTLINE_LIMIT-outlineCount(side);
    if(remaining<=0||depth>=OUTLINE_DEPTH){
      $("plan-outline-status").textContent=t("planOutlineLimit");return;
    }
    const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest(),digest=display.revision_digest;
    const base=treeData,offset=more?previous.next:0;
    const query=new URLSearchParams({root:String(selected),revision_digest:digest,parent:path,offset:String(offset)});
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/tree?"+query);
        if(!valid(stamp,selected,scan,scope)||treeData!==base||treeMode!=="list")return;
        detailBinding(result,selected,scan,scope,digest);
        requireTreePage(result,path,offset,null);
        const items=result[side];
        if(items.length>remaining){
          $("plan-outline-status").textContent=t("planOutlineLimit");return;
        }
        branches.set(path,{items:[...(previous?.items||[]),...items],
          next:offset+items.length<result[side+"_count"]?result.next_offset:null});
        $("plan-outline-status").textContent="";
        renderTrees();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
    if(valid(stamp,selected,scan,scope)&&treeData===base&&treeMode==="list")outlineFocus(side,path,more&&branches.get(path)?.next!==null);
  }
  function renderOutline(side,items,depth,search=false){
    const list=make("ul","","plan-outline-list");
    for(const item of items){
      const node=make("li","","plan-outline-node"),row=make("div","","plan-tree-item");
      const label=search?item.relative_path:item.relative_path.split("/").at(-1);
      const button=make("button",label,"secondary plan-outline-row");
      button.type="button";button.title=item.relative_path;button.setAttribute("aria-label",label);
      button.dataset.kind=item.kind;button.dataset.itemId=item.item_id;button.dataset.path=item.relative_path;
      const branch=item.kind==="directory"&&!search?outlineBranches[side].get(item.relative_path):null;
      if(item.kind==="directory"&&search){
        // Search results are not a hierarchy; enter the observed directory.
        button.addEventListener("click",()=>run(()=>loadTree(item.relative_path)));
      }else if(item.kind==="directory"){
        button.setAttribute("aria-expanded",String(Boolean(branch)));
        button.addEventListener("click",()=>run(()=>expandOutline(side,item.relative_path,depth)));
      }else button.addEventListener("click",()=>selectTreeItem(item));
      row.append(button);
      if(item.moved)row.append(make("small",t("planMoved"),"plan-map-flag"));
      if(item.collision)row.append(make("small",t("planCollision"),"plan-map-flag collision"));
      node.append(row);
      if(branch){
        node.append(renderOutline(side,branch.items,depth+1));
        if(branch.next!==null){
          const next=make("button",t("more"),"secondary plan-outline-more");
          next.type="button";next.dataset.morePath=item.relative_path;
          next.addEventListener("click",()=>run(()=>expandOutline(side,item.relative_path,depth,true)));
          node.append(next);
        }
      }
      list.append(node);
    }
    if(!items.length){const empty=make("li",t("empty"),"plan-map-caption");list.append(empty);}
    return list;
  }
  function renderTrees(){
    $("plan-map-mode").setAttribute("aria-pressed",String(treeMode==="visual"));
    $("plan-list-mode").setAttribute("aria-pressed",String(treeMode==="list"));
    $("plan-tree-help").textContent=t(treeMode==="list"?"planOutlineHint":"planMapHint");
    for(const side of ["before","after"]){
      const out=$("plan-tree-"+side);out.replaceChildren();
      out.classList.toggle("plan-map-visual",treeMode==="visual");
      if(!treeData)continue;
      out.append(make("p",treeData[side].length+" / "+treeData[side+"_count"]+" "+t("planItems"),"plan-map-count"));
      const visual=treeMode==="visual";
      if(!visual){
        out.append(renderOutline(side,treeData[side],0,Boolean(treeData.term)));continue;
      }
      const list=make("div","","plan-map-level");
      if(!treeData.term)out.append(make("div",treeData.parent,"plan-map-origin"));
      if(treeData.term)out.append(make("p",t("mapSearchResults"),"plan-map-caption"));
      for(const item of treeData[side]){
        const row=make("div","","plan-map-node");
        const label=treeData.term?item.relative_path:item.relative_path.split("/").at(-1);
        const button=make("button",label,"plan-map-card");
        button.type="button";button.title=item.relative_path;button.setAttribute("aria-label",label);
        button.dataset.kind=item.kind;button.dataset.itemId=item.item_id;
        if(item.kind==="directory")button.addEventListener("click",()=>run(()=>loadTree(item.relative_path)));
        else button.addEventListener("click",()=>selectTreeItem(item));
        row.append(button);
        if(item.moved)row.append(make("small",t("planMoved"),"plan-map-flag"));
        if(item.collision)row.append(make("small",t("planCollision"),"plan-map-flag collision"));
        list.append(row);
      }
      if(!treeData[side].length)list.append(make("p",t("empty"),"plan-map-caption"));
      out.append(list);
    }
    renderSelection();
  }
  function renderSelection(){
    const detail=$("plan-selection-detail"),paths=$("plan-selection-paths");
    const selected=treeData&&selection;
    detail.hidden=!selected;$("plan-selection-empty").hidden=Boolean(selected);
    paths.replaceChildren();$("plan-selection-status").textContent="";
    for(const side of ["before","after"]){
      const out=$("plan-tree-"+side);
      for(const card of out.querySelectorAll("button[data-item-id]"))
        card.setAttribute("aria-current",String(Boolean(selected&&card.dataset.itemId===selection.id)));
      if(!selected)continue;
      const column=make("div","","plan-selection-column");
      column.append(make("strong",t(side==="before"?"planBefore":"planAfter")),
        make("p",selection[side],"path"),
        make("small",t([...out.querySelectorAll("button[data-item-id]")].some(button=>button.dataset.itemId===selection.id)?"planOnPage":"planOffPage"),"sub"));
      paths.append(column);
    }
    if(selected)$("plan-selection-status").textContent=[t(selection.moved?"planMoved":"planUnchanged"),selection.collision?t("planCollision"):null,t("planMapBlocked")].filter(Boolean).join(" · ");
  }
  function detailBinding(result,selected,scan,scope,digest){
    if(result.root_index!==selected||result.scope_digest!==scope||result.scan_id!==scan||
       result.revision_digest!==digest||result.execution_authorized!==false||
       result.plan_approved!==false||result.source_writes!==false||result.source_content_read!==false)
      throw new Error("invalid_plan_result");
  }
  function requireTreePage(result,parent,offset,term){
    if(result.status!=="historical_projection"||result.parent!==parent||result.offset!==offset||result.term!==term||
       !Array.isArray(result.before)||!Array.isArray(result.after)||result.before.length>100||result.after.length>100||
       (result.next_offset!==null&&(!Number.isSafeInteger(result.next_offset)||result.next_offset<=offset)))
      throw new Error("invalid_plan_result");
  }
  async function loadTree(parent=".",offset=0,term=null){
    if(!canRun()||!saved())return;
    const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest(),digest=display.revision_digest;
    const query=new URLSearchParams({root:String(selected),revision_digest:digest,parent,offset:String(offset)});
    if(term!==null)query.set("term",term);
    treeData=null;clearOutline();renderDetails();
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/tree?"+query);
        if(!valid(stamp,selected,scan,scope))return;
        detailBinding(result,selected,scan,scope,digest);
        requireTreePage(result,parent,offset,term);
        treeData=result;$("plan-tree-term").value=term||"";renderDetails();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
  }
  async function inspect(){
    if(!canRun()||!saved()||!window.confirm(t("planInspectConfirm")))return;
    const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest(),digest=display.revision_digest;
    inspection=null;renderDetails();
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/preflight",{root:selected,revision_digest:digest,confirmed:true});
        if(!valid(stamp,selected,scan,scope))return;
        detailBinding(result,selected,scan,scope,digest);
        if(result.status!=="blocked"||result.actionable_count!==0||result.dry_run_complete!==false||
           result.live_identity_verified!==false||result.effective_rights_verified!==false||
           result.complete_dependencies_verified!==false||result.storage_verified!==false||result.recovery_verified!==false||
           (result.selected_logical_bytes!==null&&(typeof result.selected_logical_bytes!=="string"||
             !/^(?:0|[1-9][0-9]*)$/.test(result.selected_logical_bytes)))||
           !Array.isArray(result.operations)||result.operations.length>128||result.selected_count!==result.operations.length||
           result.operations.some(item=>item.status!=="blocked"||!Array.isArray(item.blockers)||!item.blockers.length||
             item.blockers.length>32||item.blockers.some(code=>typeof code!=="string"||!/^[a-z_]{1,100}$/.test(code))))
          throw new Error("invalid_plan_result");
        planQuality(result);
        inspection=result;renderDetails();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
  }
  function requireBinding(data,selected,scan,scope){
    if(data.root_index!==selected||data.scope_digest!==scope||data.scan_id!==scan||
       data.execution_authorized!==false||data.plan_approved!==false||data.source_writes!==false||
       data.validation?.actionable_count!==0||data.validation?.dry_run_complete!==false||
       !Array.isArray(data.placement?.candidates)||data.placement.candidates.length>128||
       !Array.isArray(data.excluded_item_ids)||data.placement.candidates.some(item=>item.status!=="blocked")){
      clear();throw new Error("invalid_plan_result");
    }
    const placement=data.placement;
    if(placement.planning_mode==="manual"){
      const ids=placement.candidates.map(item=>item.item_id);
      if(data.taxonomy_revision_id!==null||placement.taxonomy_used!==false||
         placement.naming_assessed!==false||!placement.manual_moves||typeof placement.manual_moves!=="object"||
         Array.isArray(placement.manual_moves)||Object.keys(placement.manual_moves).length!==placement.candidates.length||
         new Set(ids).size!==ids.length||placement.candidates.some(item=>typeof item.item_id!=="string"||
           typeof item.source_path!=="string"||typeof item.target_path!=="string"||
           placement.manual_moves[item.item_id]!==item.target_path)){
        clear();throw new Error("invalid_plan_result");
      }
    }
  }
  async function load(){
    if(!canRun())return;
    clear();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    await analysis(async()=>{
      const tax=await api("/api/taxonomy/current?root="+selected);
      const current=await api("/api/plans/current?root="+selected);
      if(!valid(stamp,selected,scan,scope))return;
      if(tax.root_index!==selected||tax.scope_digest!==scope||tax.scan_id!==scan||
         current.root_index!==selected||current.scope_digest!==scope)throw new Error("scope_changed");
      loaded=current;taxonomy=tax;
      if(current.revision){
        requireBinding(current.revision,selected,scan,scope);
        display=current.revision;excluded=new Set(display.excluded_item_ids);renames=storedRenames(display.placement);destinations=storedDestinations(display.placement);
        $("plan-targets").value=Object.entries(display.placement.targets).map(([key,value])=>key+"="+value).join("\n");
        if(manual()){
          $("plan-mode").value="manual";
          retirement=display.version_retirement||null;duplicate=display.duplicate_retirement||null;
          manualChoices=new Map(display.placement.candidates.map(item=>[item.item_id,{source:item.source_path,target:item.target_path}]));
          if(duplicate&&!matchesDuplicate(duplicate,duplicate.keep_item_id)){clear();throw new Error("invalid_plan_result");}
        }
      }
      render();
      await loadFolders();
    });
  }
  async function preview(){
    if(!canRun()||!loaded||(!manualMode()&&taxonomy?.status!=="current_historical"))return;
    const isManual=manualMode();
    const targets=isManual?[]:$("plan-targets").value.split("\n").map(line=>line.trim()).filter(Boolean);
    if(isManual?!manualChoices.size:!targets.length){$("target-editor-message").textContent=t("workflowInvalidTarget");return;}
    if(duplicate&&!window.confirm(t("planDuplicateReadConfirm")))return;
    invalidate();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    const body={root:selected,expected_scope:scope,scan_id:scan,revision_id:isManual?null:taxonomy.revision.id,
      previous_id:loaded.id,targets,excluded_item_ids:[...excluded].sort(),renames:isManual?[]:renameValues(),
      destinations:isManual?[]:destinationValues()};
    if(isManual){
      body.manual_moves=manualValues();
      if(retirement)body.version_retirement=retirementInput(retirement);
      if(duplicate){body.duplicate_keep_item_id=duplicate.keep_item_id;body.confirm_duplicate_read=true;}
    }
    if(new TextEncoder().encode(JSON.stringify(body)).length>3800)throw new Error("plan_request_limit");
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/preview",body);
        if(!valid(stamp,selected,scan,scope))return;
        requireBinding(result,selected,scan,scope);
        if(!matchesRetainedPath(result)||!sameRetirement(result.version_retirement,body.version_retirement)||
           !matchesDuplicate(result.duplicate_retirement,body.duplicate_keep_item_id)||
           (result.placement.planning_mode==="manual")!==isManual||
           (isManual&&(JSON.stringify(storedManualValues(result.placement))!==JSON.stringify(body.manual_moves)||
             result.placement.candidates.some(item=>manualChoices.get(item.item_id)?.source!==item.source_path)))||
           result.taxonomy_revision_id!==body.revision_id||result.previous_id!==body.previous_id||
           result.plan_persisted!==false||!/^[0-9a-f]{64}$/.test(result.revision_digest)||
           !/^[0-9a-f]{64}$/.test(result.session_binding)||
           JSON.stringify(result.excluded_item_ids)!==JSON.stringify(body.excluded_item_ids)||
           JSON.stringify([...storedRenames(result.placement)].map(([id,name])=>id+"="+name).sort())!==JSON.stringify(body.renames)||
           JSON.stringify([...storedDestinations(result.placement)].map(([id,folder])=>id+"="+folder).sort())!==JSON.stringify(body.destinations)){
          clear();throw new Error("invalid_plan_result");
        }
        proposal=result;display=result;retirement=result.version_retirement||null;duplicate=result.duplicate_retirement||null;accepted=body;renames=storedRenames(result.placement);destinations=storedDestinations(result.placement);dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope)){invalidate(true);if(!isManual)excluded=new Set();renames=new Map();destinations=new Map();render();}throw error;}
    });
  }
  async function save(){
    if(!canRun()||!proposal||!accepted)return;
    if(!window.confirm(t("planConfirm")))return;
    if(duplicate&&!window.confirm(t("planDuplicateReadConfirm")))return;
    const body={...accepted,revision_digest:proposal.revision_digest,session_binding:proposal.session_binding,confirmed:true};
    invalidate();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/save",body);
        if(!valid(stamp,selected,scan,scope))return;
        requireBinding(result,selected,scan,scope);
        if(!matchesRetainedPath(result)||!sameRetirement(result.version_retirement,body.version_retirement)||
           !matchesDuplicate(result.duplicate_retirement,body.duplicate_keep_item_id)||
           (result.placement.planning_mode==="manual")!==(body.manual_moves!==undefined)||
           (body.manual_moves!==undefined&&JSON.stringify(storedManualValues(result.placement))!==JSON.stringify(body.manual_moves))||
           result.plan_persisted!==true||result.revision_digest!==body.revision_digest||
           !Number.isSafeInteger(result.id)||result.id<1)throw new Error("invalid_plan_result");
        loaded={...loaded,id:result.id,status:"current_blocked"};display=result;retirement=result.version_retirement||null;duplicate=result.duplicate_retirement||null;excluded=new Set(result.excluded_item_ids);renames=storedRenames(result.placement);destinations=storedDestinations(result.placement);dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
  }
  function updateControls(busy,active,hasReport){
    renderNextAction();
    $("plan-load").disabled=busy||active||!hasReport;
    $("plan-mode").disabled=busy||active||!loaded;
    $("plan-preview").disabled=busy||active||!loaded||(manualMode()?!manualChoices.size:taxonomy?.status!=="current_historical");
    $("plan-save").disabled=busy||active||!proposal;
    $("plan-targets").disabled=busy||active;
    const pickerLocked=busy||active||folderBusy||!loaded||(!manualMode()&&taxonomy?.status!=="current_historical");
    $("target-category").disabled=pickerLocked||manualMode();
    $("target-folder").disabled=pickerLocked||!folderPage;
    $("target-add").disabled=pickerLocked||manualMode()||!$("target-category").value||!$("target-folder").value;
    const fileLocked=busy||active||fileBusy||!loaded||!manualMode();
    for(const id of ["manual-file-query","manual-filename","manual-file"])$(id).disabled=fileLocked;
    $("manual-file-search").disabled=fileLocked||!$("manual-file-query").value.trim();
    $("manual-file-next").disabled=fileLocked||!filePage?.next_after||filePage.term!==$("manual-file-query").value.trim();
    const file=selectedFile(),keep=retained();
    $("manual-keep-version").disabled=$("manual-keep-duplicate").disabled=fileLocked||!file;
    $("manual-keep-clear").disabled=fileLocked||!keep;
    $("manual-move-add").disabled=pickerLocked||fileLocked||!file||!$("target-folder").value||!$("manual-filename").value||
      Boolean(keep&&(file.item_id===keep.keep_item_id||parentOf(file.relative_path)!==parentOf(keep.keep_path)||$("target-folder").value===parentOf(keep.keep_path)));
    for(const button of $("manual-moves").querySelectorAll("button"))button.disabled=fileLocked;
    $("target-folder-up").disabled=pickerLocked||!folderPage||folderPage.parent===".";
    $("target-folder-open").disabled=pickerLocked||!$("target-folder").value;
    $("target-folder-more").disabled=pickerLocked||!folderPage?.next_after;
    for(const button of $("target-pairs").querySelectorAll("button"))button.disabled=busy||active;
    $("plan-comparison").querySelectorAll("input").forEach(input=>{input.disabled=busy||active||manual();});
    for(const id of ["plan-tree-open","plan-inspect","plan-tree-search","plan-tree-term"])$(id).disabled=busy||active||!saved();
    $("plan-tree-up").disabled=busy||active||!treeData||(!treeData.term&&treeData.parent===".");
    $("plan-tree-prev").disabled=busy||active||!treeData||treeData.offset===0;
    $("plan-tree-next").disabled=busy||active||!treeData||treeData.next_offset===null;
    for(const side of ["before","after"])$("plan-tree-"+side).querySelectorAll("button").forEach(button=>{button.disabled=busy||active||!saved();});
    for(const id of ["plan-map-mode","plan-list-mode","plan-show-before","plan-show-after"])
      $(id).disabled=busy||active||!saved()||!treeData;
  }
  $("plan-load").addEventListener("click",()=>run(load));
  $("plan-mode").addEventListener("change",()=>{
    if($("plan-mode").disabled)return;
    manualChoices=new Map();retirement=null;duplicate=null;excluded=new Set();renames=new Map();destinations=new Map();
    $("plan-targets").value="";clearFilePicker();invalidate(true);render();renderJob();
    if(!folderPage)run(()=>loadFolders());
  });
  $("manual-file-query").addEventListener("input",()=>{
    fileEpoch++;filePage=null;fileBusy=false;$("manual-file").replaceChildren();
    $("manual-filename").value="";$("manual-file-message").textContent="";renderJob();
  });
  $("manual-file-search").addEventListener("click",()=>{if(!$("manual-file-search").disabled)run(()=>searchFiles());});
  $("manual-file-query").addEventListener("keydown",event=>{
    if(event.key==="Enter"){event.preventDefault();$("manual-file-search").click();}
  });
  $("manual-filename").addEventListener("keydown",event=>{
    if(event.key==="Enter"){event.preventDefault();$("manual-move-add").click();}
  });
  $("manual-file-next").addEventListener("click",()=>{if(!$("manual-file-next").disabled)run(()=>searchFiles(filePage.next_after));});
  $("manual-file").addEventListener("change",()=>{
    const item=filePage?.items.find(item=>item.item_id===$("manual-file").value);
    $("manual-filename").value=item?.relative_path.split("/").at(-1)||"";renderJob();
  });
  $("manual-filename").addEventListener("input",renderJob);
  $("manual-keep-version").addEventListener("click",()=>run(chooseVersionKeep));
  $("manual-keep-duplicate").addEventListener("click",chooseDuplicateKeep);
  $("manual-keep-clear").addEventListener("click",()=>{if(!$("manual-keep-clear").disabled)setRetained(null,null);});
  $("manual-move-add").addEventListener("click",addManualChoice);
  $("plan-targets").addEventListener("input",()=>{excluded=new Set();renames=new Map();destinations=new Map();invalidate(true);$("target-editor-message").textContent="";render();renderJob();});
  for(const id of ["target-category","target-folder"])$(id).addEventListener("change",renderJob);
  $("target-add").addEventListener("click",()=>{
    if($("target-add").disabled)return;
    if(!setPair("plan-targets",$("target-category").value,$("target-folder").value)){
      $("target-editor-message").textContent=t("workflowInvalidTarget");return;
    }
    $("target-editor-message").textContent=t("workflowPreviewTarget");
  });
  $("target-folder-open").addEventListener("click",()=>{
    if(!$("target-folder-open").disabled)run(()=>loadFolders($("target-folder").value));
  });
  $("target-folder-up").addEventListener("click",()=>{
    if(!$("target-folder-up").disabled)run(()=>loadFolders(folderPage.parent.split("/").slice(0,-1).join("/")||"."));
  });
  $("target-folder-more").addEventListener("click",()=>{
    if(!$("target-folder-more").disabled)run(()=>loadFolders(folderPage.parent,folderPage.next_after));
  });
  $("plan-form").addEventListener("submit",event=>{event.preventDefault();run(preview);});
  $("plan-save").addEventListener("click",()=>run(save));
  $("plan-tree-open").addEventListener("click",()=>run(()=>loadTree()));
  for(const [id,mode] of [["plan-map-mode","visual"],["plan-list-mode","list"]])
    $(id).addEventListener("click",()=>{treeMode=mode;renderTrees();renderJob();});
  for(const side of ["before","after"])
    $("plan-show-"+side).addEventListener("click",()=>{
      if(selection&&treeData)run(()=>loadTree(selection[side].split("/").slice(0,-1).join("/")||"."));
    });
  $("plan-inspect").addEventListener("click",()=>run(inspect));
  $("plan-tree-up").addEventListener("click",()=>{if(treeData)run(()=>loadTree(treeData.term?".":treeData.parent.split("/").slice(0,-1).join("/")||"."));});
  $("plan-tree-prev").addEventListener("click",()=>{if(treeData)run(()=>loadTree(treeData.parent,Math.max(0,treeData.offset-treeData.limit),treeData.term));});
  $("plan-tree-next").addEventListener("click",()=>{if(treeData&&treeData.next_offset!==null)run(()=>loadTree(treeData.parent,treeData.next_offset,treeData.term));});
  $("plan-tree-form").addEventListener("submit",event=>{event.preventDefault();const term=$("plan-tree-term").value.trim();run(()=>loadTree(".",0,term||null));});
  return {clear,render,updateControls};
}
