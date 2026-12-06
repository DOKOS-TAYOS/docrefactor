// Scoped organization and query controller; shared session/operation gate is injected.
export function createOrganizationUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getScanId, getLanguage}) {
  let organizationData=null,organizationEdit=null,organizationHistory=null,organizationEpoch=0,answerData=null;
  let reentry=null,reentryBody=null,reentryEpoch=0;
  function clearReentry(){
    reentryEpoch++;reentry=null;reentryBody=null;
    $("context-reentry-panel").hidden=true;
    $("context-reentry-summary").replaceChildren();
    $("context-reentry-digest").textContent="";
    $("context-reentry-approve").disabled=true;
  }
  function renderReentry(){
    if(!reentry)return;
    const data=reentry;
    $("context-reentry-panel").hidden=false;
    $("context-reentry-summary").replaceChildren(
      make("p",t("contextScope")+": "+data.scope_digest+" · "+t("source")+" #"+(data.root_index+1),"path"),
      make("strong",data.entry_key+" · "+t("context_"+data.category)),
      make("p",data.statement,"context-text"),
      make("p",t("contextProvenance")+": "+data.provenance,"context-text"));
    $("context-reentry-digest").textContent=data.approval_digest;
  }
  function resetOrganizationEditor(){
    clearReentry();
    organizationEdit=null;$("context-key").value="";$("context-key").readOnly=false;
    $("context-category").value="fact";$("context-category").disabled=false;
    $("context-statement").value="";$("context-provenance").value="";$("context-withdraw").hidden=true;
    $("interview-topic").value="";$("interview-prompt").textContent="";
  }
  function clearOrganization(){
    organizationEpoch++;organizationData=null;organizationHistory=null;answerData=null;
    $("context-panel").hidden=true;$("context-scope").textContent="";$("context-entries").replaceChildren();
    $("interview-topic").replaceChildren();$("interview-prompt").textContent="";
    $("context-history-key").value="";$("context-history-results").replaceChildren();$("context-history-more").hidden=true;
    resetOrganizationEditor();$("ask-question").value="";renderAnswer();
  }
  function contextCard(entry,editable=false){
    const node=make("div","","group");
    node.append(make("strong",entry.entry_key+" · "+t("context_"+entry.category)+(entry.withdrawn?" · "+t("contextWithdrawn"):"")),
      make("p",entry.statement,"context-text"),make("p",t("contextProvenance")+": "+entry.provenance+" · #"+entry.id+" · "+entry.recorded_at,"sub"));
    if(editable){
      const button=make("button",t("contextEdit"));button.type="button";button.className="secondary";
      button.addEventListener("click",()=>editOrganization(entry));node.append(button);
    }
    return node;
  }
  function editOrganization(entry){
    if(getOperation()!==null||getJob()?.state==="active")return;
    clearReentry();organizationEdit=entry;$("context-key").value=entry.entry_key;$("context-key").readOnly=true;
    $("context-category").value=entry.category;$("context-category").disabled=true;
    $("context-statement").value=entry.statement;$("context-provenance").value=entry.provenance;
    $("context-withdraw").hidden=entry.withdrawn;renderJob();
  }
  function renderOrganization(){
    if(!organizationData)return;
    $("context-panel").hidden=false;$("context-scope").textContent=t("contextScope")+": "+organizationData.scope_digest;
    renderInterview();
    $("context-entries").replaceChildren(...(organizationData.entries.length?organizationData.entries.map(e=>contextCard(e,true)):[make("p",t("contextEmpty"))]));
    $("context-history-results").replaceChildren(...(organizationHistory?.entries||[]).map(e=>contextCard(e,true)));
    $("context-history-more").hidden=!organizationHistory?.next_after;
    renderReentry();
  }
  function renderInterview(){
    const select=$("interview-topic"),previous=select.value,placeholder=make("option",t("interviewChoose"));placeholder.value="";
    select.replaceChildren(placeholder,...organizationData.interview_topics.map(topic=>{const option=make("option",t("topic_"+topic.key));option.value=topic.key;return option;}));
    select.value=organizationData.interview_topics.some(topic=>topic.key===previous)?previous:"";
    $("interview-prompt").textContent=select.value?t("prompt_"+select.value):"";
  }
  function chooseInterview(){
    if(getOperation()!==null||!organizationData)return;
    const topic=organizationData.interview_topics.find(item=>item.key===$("interview-topic").value);
    if(!topic){resetOrganizationEditor();renderJob();return;}
    const existing=organizationData.entries.find(item=>item.entry_key===topic.key);
    resetOrganizationEditor();
    if(existing)editOrganization(existing);
    else{$("context-key").value=topic.key;$("context-category").value=topic.category;}
    $("interview-topic").value=topic.key;$("interview-prompt").textContent=t("prompt_"+topic.key);
  }
  $("interview-topic").addEventListener("change",chooseInterview);
  async function loadOrganization(){
    if(getOperation()!==null||getJob()?.state==="active")return;
    const root=Number($("root").value),stamp=++organizationEpoch;
    organizationData=null;organizationHistory=null;resetOrganizationEditor();
    $("context-panel").hidden=true;$("context-entries").replaceChildren();$("context-history-results").replaceChildren();
    $("context-history-key").value="";$("context-scope").textContent="";
    await analysis(async()=>{
      const result=await api("/api/context?root="+root);
      if(stamp!==organizationEpoch||root!==Number($("root").value))return;
      if(result.root_index!==root){clearOrganization();throw new Error("scope_changed");}
      organizationData=result;renderOrganization();
    });
  }
  function reentryFields(){
    return {root:Number($("root").value),key:$("context-key").value,category:$("context-category").value,
      statement:$("context-statement").value,provenance:$("context-provenance").value,
      expected_scope:organizationData.scope_digest};
  }
  function sameReentry(body){
    if(!organizationData||organizationEdit)return false;
    const current=reentryFields();
    return Object.keys(body).every(key=>body[key]===current[key]);
  }
  async function previewReentry(){
    if(getOperation()!==null||getJob()?.state==="active"||!organizationData||organizationEdit)return;
    if(!$("context-form").reportValidity())return;
    clearReentry();
    const stamp=organizationEpoch,draftStamp=reentryEpoch,body=reentryFields();
    await analysis(async()=>{
      try{
        const data=await api("/api/context/reentry/preview",body);
        if(stamp!==organizationEpoch||draftStamp!==reentryEpoch||!sameReentry(body))return;
        if(data.root_index!==body.root||data.scope_digest!==body.expected_scope||data.entry_key!==body.key||
          data.category!==body.category||data.statement!==body.statement||data.provenance!==body.provenance||
          data.previous_id!==null||data.context_persisted!==false||data.prior_scope_read!==false||
          !/^[0-9a-f]{64}$/.test(data.approval_digest)||!/^[0-9a-f]{64}$/.test(data.session_binding)){
          clearOrganization();throw new Error("stale_context_reentry_preview");
        }
        reentry=data;reentryBody=body;renderReentry();
      }catch(error){
        if(stamp===organizationEpoch&&draftStamp===reentryEpoch){
          if(["stale_context_scope","stale_policy_revision"].includes(error.message))clearOrganization();
          else clearReentry();
        }
        throw error;
      }
    });
  }
  async function approveReentry(){
    if(getOperation()!==null||getJob()?.state==="active"||!reentry||!reentryBody)return;
    if(!sameReentry(reentryBody)){clearReentry();renderJob();return;}
    if(!window.confirm(t("contextReentryConfirm")))return;
    const stamp=organizationEpoch,body={...reentryBody,approval_digest:reentry.approval_digest,
      session_binding:reentry.session_binding,confirmed:true};
    clearReentry();
    await analysis(async()=>{
      try{
        await api("/api/context/reentry/approve",body);
        const result=await api("/api/context?root="+body.root);
        if(stamp!==organizationEpoch||body.root!==Number($("root").value))return;
        if(result.root_index!==body.root||result.scope_digest!==body.expected_scope){
          clearOrganization();throw new Error("scope_changed");
        }
        organizationData=result;organizationHistory=null;answerData=null;
        renderAnswer();resetOrganizationEditor();renderOrganization();
      }catch(error){
        if(stamp===organizationEpoch)clearOrganization();
        throw error;
      }
    });
  }
  async function saveOrganization(withdrawn=false){
    if(getOperation()!==null||getJob()?.state==="active"||!organizationData)return;
    if(withdrawn&&!organizationEdit)return;
    if(!$("context-provenance").value.trim()||(!withdrawn&&!$("context-statement").value.trim()))return;
    if(!window.confirm(t(withdrawn?"contextWithdrawConfirm":"contextConfirm")))return;
    clearReentry();
    const root=Number($("root").value),stamp=organizationEpoch;
    const data={root,key:$("context-key").value,category:$("context-category").value,statement:withdrawn?"":$("context-statement").value,
      provenance:$("context-provenance").value,expected_scope:organizationData.scope_digest,previous_id:organizationEdit?.id||null,withdrawn,confirmed:true};
    await analysis(async()=>{
      await api("/api/context/revise",data);
      const result=await api("/api/context?root="+root);
      if(stamp!==organizationEpoch||root!==Number($("root").value))return;
      organizationData=result;organizationHistory=null;answerData=null;renderAnswer();resetOrganizationEditor();renderOrganization();
    });
  }
  async function loadOrganizationHistory(next){
    if(getOperation()!==null||getJob()?.state==="active"||!organizationData)return;
    const root=Number($("root").value),stamp=organizationEpoch,key=$("context-history-key").value;
    const cursor=next&&organizationHistory?.key===key?organizationHistory.next_after:0;
    if(next&&!cursor)return;
    const params=new URLSearchParams({root:String(root),key,after:String(cursor),limit:"20"});
    await analysis(async()=>{
      const result=await api("/api/context/history?"+params);
      if(stamp!==organizationEpoch||root!==Number($("root").value)||key!==$("context-history-key").value)return;
      if(result.root_index!==root||result.scope_digest!==organizationData.scope_digest){
        clearOrganization();throw new Error("scope_changed");
      }
      organizationHistory={...result,key};renderOrganization();
    });
  }
  function renderAnswer(){
    $("ask-answer").hidden=!answerData;$("ask-status").textContent="";$("ask-metrics").replaceChildren();$("ask-results").replaceChildren();
    if(!answerData)return;
    const data=answerData;
    $("ask-status").textContent=t(data.context_only?"askContextOnly":"askHistorical")+" · "+t(data.status)+(data.row_limit_hit||data.results_truncated?" · "+t("askTruncated"):"");
    $("ask-metrics").append(metric("askModelCalls",data.model_calls));
    if(data.context_only){
      $("ask-results").replaceChildren(...(data.entries.length?data.entries.map(e=>contextCard(e)):[make("p",t("contextEmpty"))]));return;
    }
    $("ask-metrics").append(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_bytes.toLocaleString(getLanguage())),metric("askExamined",data.examined),metric("askOmitted",data.omitted));
    if(!data.items)return;
    if(!data.items.length){$("ask-results").append(make("p",t("askNoResults")));return;}
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    const headers={extensions:["askExtension","askCount"],folders:["askFolder","askCount","size"],patterns:["askPattern","askCount"]};
    for(const key of headers[data.intent]||["name","kind","size"])header.append(make("th",t(key)));
    head.append(header);table.append(head,body);
    for(const item of data.items){
      const row=document.createElement("tr"),values=data.intent==="extensions"?[item.extension,item.count]:data.intent==="folders"?[item.folder,item.count,item.bytes]:data.intent==="patterns"?[t("pattern_"+item.pattern),item.count]:[item.relative_path,t(item.kind),item.size??"—"];
      for(const value of values)row.append(make("td",String(value)));
      body.append(row);
    }
    $("ask-results").append(table);
    if(data.patterns_overlap)$("ask-results").append(make("p",t("patternOverlap"),"sub"));
  }
  async function askInventory(){
    if(getOperation()!==null||getJob()?.state==="active"||!getScanId())return;
    const root=Number($("root").value),stamp=organizationEpoch,snapshot=getScanId(),question=$("ask-question").value;
    answerData=null;renderAnswer();
    await analysis(async()=>{
      const result=await api("/api/ask",{root,scan_id:snapshot,question});
      if(stamp!==organizationEpoch||snapshot!==getScanId()||root!==Number($("root").value))return;
      answerData=result;renderAnswer();
    });
  }
  $("context-form").addEventListener("input",()=>{clearReentry();renderJob();});
  $("context-reentry-preview").addEventListener("click",()=>run(previewReentry));
  $("context-reentry-approve").addEventListener("click",()=>run(approveReentry));
  $("context-load").addEventListener("click",()=>run(loadOrganization));
  $("context-form").addEventListener("submit",event=>{event.preventDefault();run(()=>saveOrganization(false));});
  $("context-reset").addEventListener("click",()=>{if(getOperation()===null){resetOrganizationEditor();renderJob();}});
  $("context-withdraw").addEventListener("click",()=>run(()=>saveOrganization(true)));
  $("context-history-form").addEventListener("submit",event=>{event.preventDefault();run(()=>loadOrganizationHistory(false));});
  $("context-history-more").addEventListener("click",()=>run(()=>loadOrganizationHistory(true)));
  $("ask-form").addEventListener("submit",event=>{event.preventDefault();run(askInventory);});
  document.querySelectorAll(".ask-example").forEach(button=>button.addEventListener("click",()=>{$("ask-question").value=button.dataset.query;run(askInventory);}));
  
  function updateControls(busy, active, lastReport) {
    $("context-load").disabled=busy||active;
    $("context-save").disabled=busy||active||!organizationData;
    $("context-reentry-preview").disabled=busy||active||!organizationData||!!organizationEdit;
    $("context-reentry-approve").disabled=busy||active||!reentry;
    $("interview-topic").disabled=busy||active||!organizationData;
    $("context-withdraw").disabled=busy||active||!organizationEdit;
    $("context-history-load").disabled=busy||active||!organizationData;
    $("context-history-more").disabled=busy||active||!organizationHistory?.next_after;
    $("ask-submit").disabled=busy||active||!lastReport;
    document.querySelectorAll(".ask-example").forEach(button=>{button.disabled=busy||active||!lastReport;});
  }
  return {clearOrganization, renderOrganization, renderAnswer, updateControls};
}
