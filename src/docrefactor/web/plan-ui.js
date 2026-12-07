// Simple affected-path comparison over the existing immutable draft service.
export function createPlanUI({$,t,make,metric,api,analysis,run,renderJob,getOperation,getJob,getScanId,getScopeDigest,setPair,renderPairs}){
  let loaded=null,taxonomy=null,display=null,proposal=null,accepted=null,excluded=new Set(),renames=new Map(),epoch=0,dirty=false;
  let treeData=null,inspection=null,treeMode="visual",selection=null;
  let folderPage=null,folderEpoch=0,folderBusy=false;
  const root=()=>Number($("root").value);
  const renameValues=()=>[...renames].map(([id,name])=>id+"="+name).sort();
  const storedRenames=placement=>new Map(Object.entries(placement.renames||{}));
  const canRun=()=>getOperation()===null&&getJob()?.state!=="active"&&!!getScanId();
  function valid(stamp,selected,scan,scope){return stamp===epoch&&selected===root()&&scan===getScanId()&&scope===getScopeDigest();}
  const saved=()=>!dirty&&!proposal&&display?.plan_persisted===true&&loaded?.status==="current_blocked";
  function invalidate(clearDisplay=false){
    epoch++;proposal=null;accepted=null;dirty=true;treeData=null;inspection=null;selection=null;
    $("plan-tree-term").value="";renderDetails();
    if(clearDisplay)display=null;
    $("plan-digest").textContent="";$("plan-save").disabled=true;
  }
  function clear(){
    invalidate(true);loaded=null;taxonomy=null;excluded=new Set();renames=new Map();dirty=false;
    folderEpoch++;folderPage=null;folderBusy=false;
    $("target-category").replaceChildren();$("target-folder").replaceChildren();
    $("target-editor-message").textContent="";
    $("plan-targets").value="";render();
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
    renderPairs("plan-targets","target-pairs");
  }
  async function loadFolders(parent=".",cursor=""){
    if(!loaded||taxonomy?.status!=="current_historical"||folderBusy)return;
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
  function render(){
    $("plan-panel").hidden=!loaded;
    renderDestinationPicker();
    $("plan-status").textContent=loaded?t("plan_"+(proposal?"preview":dirty?"edited":loaded.status)):"";
    $("plan-binding").textContent=loaded?loaded.scope_digest+" · "+getScanId()+(loaded.id===null?"":" · #"+loaded.id):"";
    $("plan-categories").textContent=taxonomy?t("planCategories")+": "+[...new Set(Object.values(taxonomy.revision?.rules||{}))].sort().join(", "):"";
    $("plan-digest").textContent=proposal?.revision_digest||"";
    $("plan-summary").replaceChildren();$("plan-comparison").replaceChildren();renderDetails();
    if(!display)return;
    const candidates=display.placement.candidates;
    const selected=candidates.filter(item=>!excluded.has(item.item_id));
    $("plan-summary").append(metric("planSelected",selected.length),metric("planExcluded",candidates.length-selected.length),metric("planActionable",0));
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    for(const key of ["planKeep","planBefore","planAfter","planRename","planBlockers"]){const th=make("th",t(key));th.scope="col";header.append(th);}
    head.append(header);table.append(head,body);
    for(const candidate of candidates){
      const tr=document.createElement("tr"),keep=document.createElement("input"),cell=document.createElement("td");
      keep.type="checkbox";keep.checked=excluded.has(candidate.item_id);
      keep.disabled=getOperation()!==null||getJob()?.state==="active";
      keep.setAttribute("aria-label",t("planKeep")+" "+candidate.source_path);
      keep.addEventListener("change",()=>{
        if(keep.checked)excluded.add(candidate.item_id);else excluded.delete(candidate.item_id);
        invalidate();render();renderJob();
      });
      cell.append(keep);
      const edit=document.createElement("input"),editCell=document.createElement("td");
      const originalName=candidate.source_path.split("/").at(-1);
      edit.type="text";edit.maxLength=120;edit.autocomplete="off";
      edit.value=renames.get(candidate.item_id)||"";edit.placeholder=originalName;
      edit.setAttribute("aria-label",t("planRename")+" "+candidate.source_path);
      edit.disabled=getOperation()!==null||getJob()?.state==="active";
      edit.addEventListener("input",()=>{
        if(edit.value&&edit.value!==originalName)renames.set(candidate.item_id,edit.value);
        else renames.delete(candidate.item_id);
        invalidate();$("plan-status").textContent=t("plan_edited");renderJob();
      });
      editCell.append(edit);
      tr.append(cell,make("td",candidate.source_path,"context-text"),
        make("td",keep.checked?candidate.source_path:candidate.target_path,"context-text"),
        editCell,make("td",keep.checked?t("planKept"):candidate.blockers.map(code=>t("plan_"+code)).join(" · "),"context-text"));
      body.append(tr);
    }
    $("plan-comparison").append(table);
  }
  function renderDetails(){
    $("plan-tree-panel").hidden=!treeData;
    $("plan-tree-parent").textContent=treeData?(treeData.term?t("search")+": "+treeData.term:treeData.parent):"";
    renderTrees();
    $("plan-inspection-panel").hidden=!inspection;
    $("plan-inspection-digest").textContent=inspection?.inspection_digest||"";
    const out=$("plan-inspection-results");out.replaceChildren();
    if(inspection){
      out.append(make("p",t("planPreflightCaution"),"sub"));
      const readiness=make("div","","plan-readiness");
      readiness.append(make("h3",t("planRemainingChecks")));
      const historicalBytes=inspection.selected_logical_bytes===null?t("plan_check_unverified"):BigInt(inspection.selected_logical_bytes).toLocaleString(document.documentElement.lang);
      const summary=make("p",t("planSelected")+": "+inspection.selected_count+" · "+t("planHistoricalBytes")+": "+historicalBytes,"sub");
      readiness.append(summary);
      const checklist=make("ul","");
      for(const key of ["planGateIdentity","planGateRights","planGateDependencies","planGateStorage","planGateRecovery","planGateDryRun"])
        checklist.append(make("li",t(key)+": "+t("plan_check_unverified"),"context-text"));
      readiness.append(checklist);
      out.append(readiness);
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
  function renderTrees(){
    $("plan-map-mode").setAttribute("aria-pressed",String(treeMode==="visual"));
    $("plan-list-mode").setAttribute("aria-pressed",String(treeMode==="list"));
    for(const side of ["before","after"]){
      const out=$("plan-tree-"+side);out.replaceChildren();
      out.classList.toggle("plan-map-visual",treeMode==="visual");
      if(!treeData)continue;
      out.append(make("p",treeData[side].length+" / "+treeData[side+"_count"]+" "+t("planItems"),"plan-map-count"));
      const visual=treeMode==="visual",list=make("div","",visual?"plan-map-level":"plan-map-list");
      if(visual&&!treeData.term)out.append(make("div",treeData.parent,"plan-map-origin"));
      if(visual&&treeData.term)out.append(make("p",t("mapSearchResults"),"plan-map-caption"));
      for(const item of treeData[side]){
        const row=make("div","",visual?"plan-map-node":"plan-tree-item");
        const label=treeData.term?item.relative_path:item.relative_path.split("/").at(-1);
        const button=make("button",label,visual?"plan-map-card":"secondary");
        button.type="button";button.title=item.relative_path;button.setAttribute("aria-label",label);
        button.dataset.kind=item.kind;button.dataset.itemId=item.item_id;
        if(item.kind==="directory")button.addEventListener("click",()=>run(()=>loadTree(item.relative_path)));
        else button.addEventListener("click",()=>{
          const candidate=display.placement.candidates.find(c=>c.item_id===item.item_id&&!excluded.has(c.item_id));
          selection={id:item.item_id,before:candidate?.source_path||item.relative_path,
            after:candidate?.target_path||item.relative_path,moved:item.moved,collision:item.collision};
          renderSelection();renderJob();
        });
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
        make("small",t(treeData[side].some(item=>item.item_id===selection.id)?"planOnPage":"planOffPage"),"sub"));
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
  async function loadTree(parent=".",offset=0,term=null){
    if(!canRun()||!saved())return;
    const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest(),digest=display.revision_digest;
    const query=new URLSearchParams({root:String(selected),revision_digest:digest,parent,offset:String(offset)});
    if(term!==null)query.set("term",term);
    treeData=null;renderDetails();
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/tree?"+query);
        if(!valid(stamp,selected,scan,scope))return;
        detailBinding(result,selected,scan,scope,digest);
        if(result.status!=="historical_projection"||result.parent!==parent||result.offset!==offset||result.term!==term||
           !Array.isArray(result.before)||!Array.isArray(result.after)||result.before.length>100||result.after.length>100)
          throw new Error("invalid_plan_result");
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
        display=current.revision;excluded=new Set(display.excluded_item_ids);renames=storedRenames(display.placement);
        $("plan-targets").value=Object.entries(display.placement.targets).map(([key,value])=>key+"="+value).join("\n");
      }
      render();
      await loadFolders();
    });
  }
  async function preview(){
    if(!canRun()||!loaded||taxonomy?.status!=="current_historical")return;
    const targets=$("plan-targets").value.split("\n").map(line=>line.trim()).filter(Boolean);
    if(!targets.length){$("target-editor-message").textContent=t("workflowInvalidTarget");return;}
    invalidate();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    const body={root:selected,expected_scope:scope,scan_id:scan,revision_id:taxonomy.revision.id,
      previous_id:loaded.id,targets,excluded_item_ids:[...excluded].sort(),renames:renameValues()};
    if(new TextEncoder().encode(JSON.stringify(body)).length>3800)throw new Error("plan_request_limit");
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/preview",body);
        if(!valid(stamp,selected,scan,scope))return;
        requireBinding(result,selected,scan,scope);
        if(result.taxonomy_revision_id!==body.revision_id||result.previous_id!==body.previous_id||
           result.plan_persisted!==false||!/^[0-9a-f]{64}$/.test(result.revision_digest)||
           !/^[0-9a-f]{64}$/.test(result.session_binding)||
           JSON.stringify(result.excluded_item_ids)!==JSON.stringify(body.excluded_item_ids)||
           JSON.stringify([...storedRenames(result.placement)].map(([id,name])=>id+"="+name).sort())!==JSON.stringify(body.renames)){
          clear();throw new Error("invalid_plan_result");
        }
        proposal=result;display=result;accepted=body;renames=storedRenames(result.placement);dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope)){invalidate(true);excluded=new Set();renames=new Map();render();}throw error;}
    });
  }
  async function save(){
    if(!canRun()||!proposal||!accepted)return;
    if(!window.confirm(t("planConfirm")))return;
    const body={...accepted,revision_digest:proposal.revision_digest,session_binding:proposal.session_binding,confirmed:true};
    invalidate();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/save",body);
        if(!valid(stamp,selected,scan,scope))return;
        requireBinding(result,selected,scan,scope);
        if(result.plan_persisted!==true||result.revision_digest!==body.revision_digest||
           !Number.isSafeInteger(result.id)||result.id<1)throw new Error("invalid_plan_result");
        loaded={...loaded,id:result.id,status:"current_blocked"};display=result;excluded=new Set(result.excluded_item_ids);renames=storedRenames(result.placement);dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
  }
  function updateControls(busy,active,hasReport){
    $("plan-load").disabled=busy||active||!hasReport;
    $("plan-preview").disabled=busy||active||!loaded||taxonomy?.status!=="current_historical";
    $("plan-save").disabled=busy||active||!proposal;
    $("plan-targets").disabled=busy||active;
    const pickerLocked=busy||active||folderBusy||!loaded||taxonomy?.status!=="current_historical";
    $("target-category").disabled=pickerLocked;
    $("target-folder").disabled=pickerLocked||!folderPage;
    $("target-add").disabled=pickerLocked||!$("target-category").value||!$("target-folder").value;
    $("target-folder-up").disabled=pickerLocked||!folderPage||folderPage.parent===".";
    $("target-folder-open").disabled=pickerLocked||!$("target-folder").value;
    $("target-folder-more").disabled=pickerLocked||!folderPage?.next_after;
    for(const button of $("target-pairs").querySelectorAll("button"))button.disabled=busy||active;
    $("plan-comparison").querySelectorAll("input").forEach(input=>{input.disabled=busy||active;});
    for(const id of ["plan-tree-open","plan-inspect","plan-tree-search","plan-tree-term"])$(id).disabled=busy||active||!saved();
    $("plan-tree-up").disabled=busy||active||!treeData||(!treeData.term&&treeData.parent===".");
    $("plan-tree-prev").disabled=busy||active||!treeData||treeData.offset===0;
    $("plan-tree-next").disabled=busy||active||!treeData||treeData.next_offset===null;
    for(const side of ["before","after"])$("plan-tree-"+side).querySelectorAll("button").forEach(button=>{button.disabled=busy||active||!saved();});
    for(const id of ["plan-map-mode","plan-list-mode","plan-show-before","plan-show-after"])
      $(id).disabled=busy||active||!saved()||!treeData;
  }
  $("plan-load").addEventListener("click",()=>run(load));
  $("plan-targets").addEventListener("input",()=>{excluded=new Set();renames=new Map();invalidate(true);$("target-editor-message").textContent="";render();renderJob();});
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
