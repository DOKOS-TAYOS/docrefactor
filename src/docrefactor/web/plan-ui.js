// Simple affected-path comparison over the existing immutable draft service.
export function createPlanUI({$,t,make,metric,api,analysis,run,renderJob,getOperation,getJob,getScanId,getScopeDigest}){
  let loaded=null,taxonomy=null,display=null,proposal=null,accepted=null,excluded=new Set(),epoch=0,dirty=false;
  const root=()=>Number($("root").value);
  const canRun=()=>getOperation()===null&&getJob()?.state!=="active"&&!!getScanId();
  function valid(stamp,selected,scan,scope){return stamp===epoch&&selected===root()&&scan===getScanId()&&scope===getScopeDigest();}
  function invalidate(clearDisplay=false){
    epoch++;proposal=null;accepted=null;dirty=true;
    if(clearDisplay)display=null;
    $("plan-digest").textContent="";$("plan-save").disabled=true;
  }
  function clear(){
    invalidate(true);loaded=null;taxonomy=null;excluded=new Set();dirty=false;
    $("plan-targets").value="";render();
  }
  function render(){
    $("plan-panel").hidden=!loaded;
    $("plan-status").textContent=loaded?t("plan_"+(proposal?"preview":dirty?"edited":loaded.status)):"";
    $("plan-binding").textContent=loaded?loaded.scope_digest+" · "+getScanId()+(loaded.id===null?"":" · #"+loaded.id):"";
    $("plan-categories").textContent=taxonomy?t("planCategories")+": "+[...new Set(Object.values(taxonomy.revision?.rules||{}))].sort().join(", "):"";
    $("plan-digest").textContent=proposal?.revision_digest||"";
    $("plan-summary").replaceChildren();$("plan-comparison").replaceChildren();
    if(!display)return;
    const candidates=display.placement.candidates;
    const selected=candidates.filter(item=>!excluded.has(item.item_id));
    $("plan-summary").append(metric("planSelected",selected.length),metric("planExcluded",candidates.length-selected.length),metric("planActionable",0));
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    for(const key of ["planKeep","planBefore","planAfter","planBlockers"]){const th=make("th",t(key));th.scope="col";header.append(th);}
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
      tr.append(cell,make("td",candidate.source_path,"context-text"),
        make("td",keep.checked?candidate.source_path:candidate.target_path,"context-text"),
        make("td",keep.checked?t("planKept"):candidate.blockers.map(code=>t("plan_"+code)).join(" · "),"context-text"));
      body.append(tr);
    }
    $("plan-comparison").append(table);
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
        display=current.revision;excluded=new Set(display.excluded_item_ids);
        $("plan-targets").value=Object.entries(display.placement.targets).map(([key,value])=>key+"="+value).join("\n");
      }
      render();
    });
  }
  async function preview(){
    if(!canRun()||!loaded||taxonomy?.status!=="current_historical")return;
    if(!$("plan-form").reportValidity())return;
    const targets=$("plan-targets").value.split("\n").map(line=>line.trim()).filter(Boolean);
    invalidate();const stamp=epoch,selected=root(),scan=getScanId(),scope=getScopeDigest();
    const body={root:selected,expected_scope:scope,scan_id:scan,revision_id:taxonomy.revision.id,
      previous_id:loaded.id,targets,excluded_item_ids:[...excluded].sort()};
    if(new TextEncoder().encode(JSON.stringify(body)).length>3800)throw new Error("plan_request_limit");
    await analysis(async()=>{
      try{
        const result=await api("/api/plans/preview",body);
        if(!valid(stamp,selected,scan,scope))return;
        requireBinding(result,selected,scan,scope);
        if(result.taxonomy_revision_id!==body.revision_id||result.previous_id!==body.previous_id||
           result.plan_persisted!==false||!/^[0-9a-f]{64}$/.test(result.revision_digest)||
           !/^[0-9a-f]{64}$/.test(result.session_binding)||
           JSON.stringify(result.excluded_item_ids)!==JSON.stringify(body.excluded_item_ids)){
          clear();throw new Error("invalid_plan_result");
        }
        proposal=result;display=result;accepted=body;dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope)){invalidate(true);excluded=new Set();render();}throw error;}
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
        loaded={...loaded,id:result.id,status:"current_blocked"};display=result;excluded=new Set(result.excluded_item_ids);dirty=false;render();
      }catch(error){if(valid(stamp,selected,scan,scope))clear();throw error;}
    });
  }
  function updateControls(busy,active,hasReport){
    $("plan-load").disabled=busy||active||!hasReport;
    $("plan-preview").disabled=busy||active||!loaded||taxonomy?.status!=="current_historical";
    $("plan-save").disabled=busy||active||!proposal;
    $("plan-targets").disabled=busy||active;
    $("plan-comparison").querySelectorAll("input").forEach(input=>{input.disabled=busy||active;});
  }
  $("plan-load").addEventListener("click",()=>run(load));
  $("plan-targets").addEventListener("input",()=>{excluded=new Set();invalidate(true);render();renderJob();});
  $("plan-form").addEventListener("submit",event=>{event.preventDefault();run(preview);});
  $("plan-save").addEventListener("click",()=>run(save));
  return {clear,render,updateControls};
}
