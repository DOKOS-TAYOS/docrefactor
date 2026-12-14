// Scoped organization and query controller; shared session/operation gate is injected.
export function createOrganizationUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getScanId, getScopeDigest, getLanguage}) {
  let organizationData=null,organizationEdit=null,organizationHistory=null,organizationEpoch=0,answerData=null;
  let reentry=null,reentryBody=null,reentryEpoch=0,answerEpoch=0;
  const ASK_HISTORY_LIMIT=5;
  let turns=[],selectedTurn=null;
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
    resetOrganizationEditor();$("ask-question").value="";$("ask-format").value="raw";resetConversation();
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
    organizationData=null;organizationHistory=null;resetOrganizationEditor();resetConversation();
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
    clearReentry();resetConversation();
    await analysis(async()=>{
      try{
        await api("/api/context/reentry/approve",body);
        const result=await api("/api/context?root="+body.root);
        if(stamp!==organizationEpoch||body.root!==Number($("root").value))return;
        if(result.root_index!==body.root||result.scope_digest!==body.expected_scope){
          clearOrganization();throw new Error("scope_changed");
        }
        organizationData=result;organizationHistory=null;resetConversation();
        resetOrganizationEditor();renderOrganization();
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
    clearReentry();resetConversation();
    const root=Number($("root").value),stamp=organizationEpoch;
    const data={root,key:$("context-key").value,category:$("context-category").value,statement:withdrawn?"":$("context-statement").value,
      provenance:$("context-provenance").value,expected_scope:organizationData.scope_digest,previous_id:organizationEdit?.id||null,withdrawn,confirmed:true};
    await analysis(async()=>{
      await api("/api/context/revise",data);
      const result=await api("/api/context?root="+root);
      if(stamp!==organizationEpoch||root!==Number($("root").value))return;
      organizationData=result;organizationHistory=null;resetConversation();resetOrganizationEditor();renderOrganization();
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
  function clearAnswer(){
    answerEpoch++;answerData=null;selectedTurn=null;renderAnswer();
  }
  function resetConversation(){
    turns=[];clearAnswer();
  }
  function renderHistory(){
    const history=$("ask-history");history.replaceChildren();
    if(!turns.length)history.append(make("p",t("askHistoryEmpty"),"sub"));
    for(const turn of turns.slice().reverse()){
      const button=make("button",turn.question,"secondary ask-history-turn");button.type="button";
      button.setAttribute("aria-pressed",String(turn===selectedTurn));
      button.disabled=getOperation()!==null||getJob()?.state==="active";
      button.addEventListener("click",()=>{
        if(getOperation()!==null||getJob()?.state==="active")return;
        answerEpoch++;selectedTurn=turn;answerData=turn.data;renderAnswer();
        const active=history.querySelector("[aria-pressed=true]");if(active)active.focus();
      });
      history.append(button);
    }
  }
  function structuredLabel(code){
    const labels={files:"files",directories:"folders",logical_bytes:"bytes",metric:"status",value:"structuredValue",
      entry_key:"contextKey",category:"contextCategory",statement:"contextStatement",provenance:"contextProvenance",
      relative_path:"name",kind:"kind",size_bytes:"size",folder:"askFolder",count:"askCount",bytes:"bytes",
      extension:"askExtension",pattern:"askPattern",suggested_category:"askSuggestedCategory",supporting_families:"askSupportingFamilies",reason:"askSuggestionReason"};
    const coverageLabels={permitted_files:"askCoveragePermitted",not_observed:"askCoverageNotObserved",completed_observations:"askCoverageCompleted",partial_observations:"askCoveragePartial",awaiting_review:"askCoverageAwaiting",reviewed_documents:"askCoverageReviewed"};
    const explanationLabels={item_id:"askEvidenceItem",evidence_id:"askEvidenceId",evidence_digest:"askEvidenceDigest",observation_status:"askEvidenceObservation",review_id:"askEvidenceReviewId",review_state:"askEvidenceReview",coverage_gaps:"askEvidenceGaps"};
    return t(labels[code]||coverageLabels[code]||explanationLabels[code]||code);
  }
  function validPresentation(data,format){
    if(data.presentation_version!==1||data.requested_format!==format||
       data.source_content_read!==false||data.source_writes!==false||data.egress_authorized!==false||
       data.effective_acl_evaluated!==false||data.placement_authorized!==false||data.effective_policy!==false||
       data.model_calls!==0)return false;
    if(["review_coverage","evidence_explanation"].includes(data.intent)&&(data.clearance_verified!==false||data.state_modified!==false||data.coverage!=="latest_historical_observations_only"||data.status!=="partial"))return false;
    if(data.intent==="file_category"&&(!/^[1-9][0-9]{0,18}$/.test(data.taxonomy_revision_id)||typeof data.taxonomy_revision_id!=="string"||typeof data.category!=="string"||!/^[a-z][a-z0-9_-]{0,31}$/.test(data.category)||data.taxonomy_inferred!==false||!Number.isSafeInteger(data.matched)||data.matched<0||data.matched>25000))return false;
    if(["classification_suggestions","reference_classification_suggestions"].includes(data.intent)&&(typeof data.taxonomy_revision_id!=="string"||!/^[1-9][0-9]{0,18}$/.test(data.taxonomy_revision_id)||data.suggestion_method!==(data.intent==="classification_suggestions"?"same_parent_lexical_families_v1":"outgoing_reference_families_v1")||data.suggestions_approved!==false||data.taxonomy_inferred!==false||!Number.isSafeInteger(data.matched)||data.matched<0||data.matched>25000))return false;
    if(data.presentation_status==="abstained")return data.presentation===null&&["unsupported_intent_format","presentation_limit"].includes(data.reason);
    if(data.presentation_status!=="renderable"||data.reason!==null||!data.presentation)return false;
    const p=data.presentation, text=value=>typeof value==="string"&&value.length<=8192,
      count=value=>Number.isSafeInteger(value)&&value>=0&&value<=25000;
    if(format==="table"){
      const columns={summary:["metric","value"],review_coverage:["metric","value"],evidence_explanation:["metric","value"],context:["entry_key","category","statement","provenance"],
        largest:["relative_path","kind","size_bytes"],search:["relative_path","kind","size_bytes"],file_extension:["relative_path","kind","size_bytes"],file_category:["relative_path","kind","size_bytes"],classification_suggestions:["relative_path","suggested_category","supporting_families","reason"],reference_classification_suggestions:["relative_path","suggested_category","supporting_families","reason"],
        folders:["folder","count","bytes"],extensions:["extension","count"],patterns:["pattern","count"]}[data.intent];
      return !!columns&&p.kind==="table"&&p.cell_encoding==="literal_text_or_null"&&
        Array.isArray(p.columns)&&p.columns.length===columns.length&&columns.every((key,i)=>p.columns[i]===key)&&
        Array.isArray(p.rows)&&p.rows.length<=(data.intent==="context"?100:20)&&p.rows.every(row=>
          Array.isArray(row)&&row.length===columns.length&&row.every(cell=>cell===null||text(cell)));
    }
    if(format==="chart")return ["summary","extensions","folders","patterns"].includes(data.intent)&&p.kind==="bar_chart"&&
      p.unit===(data.intent==="summary"?"entries":"files")&&p.overlapping===(data.intent==="patterns")&&p.exhaustive===false&&
      Array.isArray(p.points)&&p.points.length<=20&&p.points.every(point=>point&&text(point.label)&&count(point.value));
    if(format==="graph")return data.intent==="folders"&&p.kind==="graph"&&p.semantics==="top_level_file_grouping_only"&&
      p.dependency_graph===false&&p.placement_plan===false&&Array.isArray(p.nodes)&&p.nodes.length>=1&&p.nodes.length<=21&&
      p.nodes.every((node,i)=>node&&(i===0?node.id==="root"&&node.kind==="selected_source"&&node.label==="selected_source"&&node.count===null:
        node.id==="bucket_"+(i-1)&&node.kind==="top_level_bucket"&&text(node.label)&&count(node.count)))&&
      Array.isArray(p.edges)&&p.edges.length===p.nodes.length-1&&p.edges.every((edge,i)=>edge&&edge.source==="root"&&
        edge.target===p.nodes[i+1].id&&edge.kind==="observed_grouping");
    return format==="markdown"&&data.intent==="summary"&&p.kind==="markdown"&&p.template==="historical_summary_v1"&&
      p.language==="en"&&p.arbitrary_markup===false&&text(p.text);
  }
  function renderStructured(data){
    const out=$("ask-results"),p=data.presentation;
    out.append(make("p",t("contextScope")+": "+data.scope_digest+" · "+t("source")+" #"+(data.root_index+1)+" · "+data.scan_id,"path"));
    if(data.examined!==null)$("ask-metrics").append(metric("askExamined",data.examined),metric("askOmitted",data.omitted));
    if(["file_extension","file_category","classification_suggestions","reference_classification_suggestions"].includes(data.intent)&&Number.isSafeInteger(data.matched)&&data.matched>=0)$("ask-metrics").append(metric("askMatched",data.matched));
    if(data.presentation_status==="abstained"){
      out.append(make("p",t("structuredAbstained")+": "+t("structured_"+data.reason)));
      return;
    }
    if(p.kind==="table"){
      if(!p.rows.length){out.append(make("p",t("askNoResults")));return;}
      const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
      for(const column of p.columns){const th=make("th",structuredLabel(column));th.scope="col";header.append(th);}
      head.append(header);table.append(head,body);
      for(const row of p.rows){
        const tr=document.createElement("tr");
        row.forEach((value,i)=>{
          const key=p.columns[i];
          const label=value===null?"—":key==="metric"?structuredLabel(value):key==="pattern"?t("pattern_"+value):
            key==="category"?t("context_"+value):key==="kind"?t(value):key==="reason"&&["classification_suggestions","reference_classification_suggestions"].includes(data.intent)?t("suggestion_"+value):value;
          tr.append(make("td",label,"context-text"));
        });
        body.append(tr);
      }
      out.append(table);
    }else if(p.kind==="bar_chart"){
      if(!p.points.length){out.append(make("p",t("askNoResults")));return;}
      const chart=make("div","","structured-chart");
      const max=Math.max(1,...p.points.map(point=>point.value));
      for(const point of p.points){
        const row=make("div","","structured-bar");
        const label=data.intent==="patterns"?t("pattern_"+point.label):data.intent==="summary"?structuredLabel(point.label):point.label;
        const meter=document.createElement("meter");meter.min=0;meter.max=max;meter.value=point.value;
        meter.setAttribute("aria-label",label);meter.textContent=String(point.value);
        row.append(make("span",label,"context-text"),meter,make("strong",point.value.toLocaleString(getLanguage())));
        chart.append(row);
      }
      out.append(make("p",t("structuredChartScale")+": 0–"+max.toLocaleString(getLanguage())+" "+t(p.unit==="files"?"files":"structuredEntries"),"sub"),chart);
      if(p.overlapping)out.append(make("p",t("patternOverlap"),"sub"));
    }else if(p.kind==="graph"){
      const graph=make("ul","","structured-graph"),root=document.createElement("li"),children=document.createElement("ul");
      root.append(make("strong",t("structuredSelectedSource")));
      for(const node of p.nodes.slice(1))children.append(make("li",node.label+" · "+node.count.toLocaleString(getLanguage())+" "+t("files"),"context-text"));
      if(p.nodes.length>1)root.append(children);
      else root.append(make("p",t("askNoResults")));
      graph.append(root);out.append(graph,make("p",t("structuredGraphHint"),"sub"));
    }else{
      out.append(make("p",t("structuredMarkdownHint"),"sub"),make("pre",p.text,"structured-markdown"));
    }
    out.append(make("p",t(data.intent==="evidence_explanation"?"askEvidenceHint":data.intent==="review_coverage"?"askCoverageHint":data.context_only?"contextHint":"structuredCoverage"),"sub"));
  }
  function renderAnswer(){
    renderHistory();$("ask-welcome").hidden=Boolean(answerData);
    $("ask-displayed-question").textContent=selectedTurn?.question||"";
    $("ask-answer").hidden=!answerData;$("ask-status").textContent="";$("ask-metrics").replaceChildren();$("ask-results").replaceChildren();
    if(!answerData)return;
    const data=answerData;
    $("ask-status").textContent=t(data.context_only?"askContextOnly":"askHistorical")+" · "+t(data.status)+(data.row_limit_hit||data.results_truncated?" · "+t("askTruncated"):"");
    $("ask-metrics").append(metric("askModelCalls",data.model_calls));
    if(data.intent==="file_category")$("ask-status").append(" · "+t("askTaxonomyRevision")+": "+data.taxonomy_revision_id+" · "+t("askCategory")+": "+data.category);
    if(data.intent==="reference_classification_suggestions")$("ask-status").append(" · "+t("askTaxonomyRevision")+": "+data.taxonomy_revision_id+" · "+t("askReferenceSuggestionCaution"));
    if(data.intent==="classification_suggestions")$("ask-status").append(" · "+t("askTaxonomyRevision")+": "+data.taxonomy_revision_id+" · "+t("askSuggestionCaution"));
    if(data.presentation_version!==undefined){renderStructured(data);return;}
    if(data.context_only){
      $("ask-results").replaceChildren(...(data.entries.length?data.entries.map(e=>contextCard(e)):[make("p",t("contextEmpty"))]));return;
    }
    if(data.intent==="evidence_explanation"){
      const out=$("ask-results"),table=document.createElement("table"),body=document.createElement("tbody");
      out.append(make("p",t("contextScope")+": "+data.scope_digest+" · "+t("source")+" #"+(data.root_index+1)+" · "+data.scan_id,"path"));
      for(const key of EVIDENCE_FIELDS){
        const row=document.createElement("tr"),th=make("th",structuredLabel(key));th.scope="row";
        row.append(th,make("td",data.explanation[key]??"—","context-text"));body.append(row);
      }
      table.append(body);out.append(table,make("p",t("askEvidenceHint"),"sub"));return;
    }
    if(data.intent==="review_coverage"){
      const out=$("ask-results");
      $("ask-metrics").append(metric("askExamined",data.examined),metric("askOmitted",data.omitted));
      out.append(make("p",t("contextScope")+": "+data.scope_digest+" · "+t("source")+" #"+(data.root_index+1)+" · "+data.scan_id,"path"));
      const table=document.createElement("table"),body=document.createElement("tbody");
      for(const key of ["permitted_files","not_observed","completed_observations","partial_observations","awaiting_review","reviewed_documents"]){
        const row=document.createElement("tr"),th=make("th",structuredLabel(key));th.scope="row";
        row.append(th,make("td",String(data.review_counts[key])));body.append(row);
      }
      table.append(body);out.append(table,make("p",t("askCoverageHint"),"sub"));return;
    }
    $("ask-metrics").append(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_bytes.toLocaleString(getLanguage())),metric("askExamined",data.examined),metric("askOmitted",data.omitted));
    if(["file_extension","file_category","classification_suggestions","reference_classification_suggestions"].includes(data.intent))$("ask-metrics").append(metric("askMatched",data.matched));
    if(!data.items)return;
    if(!data.items.length){$("ask-results").append(make("p",t("askNoResults")));return;}
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    const headers={extensions:["askExtension","askCount"],folders:["askFolder","askCount","size"],patterns:["askPattern","askCount"],classification_suggestions:["name","askSuggestedCategory","askSupportingFamilies","askSuggestionReason"],reference_classification_suggestions:["name","askSuggestedCategory","askSupportingFamilies","askSuggestionReason"]};
    for(const key of headers[data.intent]||["name","kind","size"])header.append(make("th",t(key)));
    head.append(header);table.append(head,body);
    for(const item of data.items){
      const row=document.createElement("tr"),values=data.intent==="extensions"?[item.extension,item.count]:data.intent==="folders"?[item.folder,item.count,item.bytes]:data.intent==="patterns"?[t("pattern_"+item.pattern),item.count]:["classification_suggestions","reference_classification_suggestions"].includes(data.intent)?[item.relative_path,item.suggested_category??"—",item.supporting_families,t("suggestion_"+item.reason)]:[item.relative_path,t(item.kind),item.size??"—"];
      for(const value of values)row.append(make("td",String(value)));
      body.append(row);
    }
    $("ask-results").append(table);
    if(data.patterns_overlap)$("ask-results").append(make("p",t("patternOverlap"),"sub"));
  }
  function validRawCoverage(data){
    if(data.intent!=="review_coverage")return true;
    const keys=["permitted_files","not_observed","completed_observations","partial_observations","awaiting_review","reviewed_documents"];
    const c=data.review_counts, count=value=>Number.isSafeInteger(value)&&value>=0&&value<=10000;
    return data.status==="partial"&&data.coverage==="latest_historical_observations_only"&&
      data.model_calls===0&&data.source_content_read===false&&data.source_writes===false&&
      data.state_modified===false&&data.egress_authorized===false&&data.clearance_verified===false&&
      data.effective_acl_evaluated===false&&count(data.examined)&&count(data.omitted)&&
      c&&typeof c==="object"&&!Array.isArray(c)&&Object.keys(c).length===keys.length&&keys.every(key=>count(c[key]))&&
      c.permitted_files===data.examined-data.omitted&&
      c.permitted_files===c.not_observed+c.completed_observations+c.partial_observations&&
      c.awaiting_review+c.reviewed_documents===c.completed_observations+c.partial_observations;
  }
  const EVIDENCE_FIELDS=["relative_path","item_id","evidence_id","evidence_digest","observation_status","review_id","review_state","coverage_gaps"];
  function validExplanation(data,question,format){
    const prefix=["explain evidence: ","explicar evidencia: "].find(value=>question.slice(0,value.length).toLowerCase()===value);
    if(!prefix)return data.intent!=="evidence_explanation";
    if(data.intent!=="evidence_explanation"||data.status!=="partial"||data.coverage!=="latest_historical_observations_only"||
       data.examined!==1||data.omitted!==0||data.clearance_verified!==false||data.state_modified!==false||
       data.model_calls!==0||data.source_content_read!==false||data.source_writes!==false||
       data.egress_authorized!==false||data.effective_acl_evaluated!==false)return false;
    if(format!=="raw"&&format!=="table")return data.presentation_status==="abstained";
    let fields=data.explanation;
    if(format==="table"){
      const rows=data.presentation?.rows;
      if(!Array.isArray(rows)||rows.length!==EVIDENCE_FIELDS.length||!rows.every((row,i)=>Array.isArray(row)&&row[0]===EVIDENCE_FIELDS[i]))return false;
      fields=Object.fromEntries(rows);
    }
    if(!fields||typeof fields!=="object"||Object.keys(fields).length!==EVIDENCE_FIELDS.length||
       !EVIDENCE_FIELDS.every(key=>Object.hasOwn(fields,key))||fields.relative_path!==question.slice(prefix.length)||
       typeof fields.item_id!=="string"||!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(fields.item_id))return false;
    const id=value=>typeof value==="string"&&/^[1-9][0-9]{0,18}$/.test(value);
    if(fields.observation_status==="not_observed")return fields.evidence_id===null&&fields.evidence_digest===null&&
      fields.review_id===null&&fields.review_state==="not_observed"&&fields.coverage_gaps===null;
    const gaps=["ocr_images","annotations_forms","attachments","actions_links","hidden_layers_metadata","images_ocr","unselected_parts","relationships_unresolved","format_semantics_hidden_content"];
    const gapList=typeof fields.coverage_gaps==="string"?fields.coverage_gaps.split(", "):[];
    return ["completed","partial"].includes(fields.observation_status)&&id(fields.evidence_id)&&
      typeof fields.evidence_digest==="string"&&/^[0-9a-f]{64}$/.test(fields.evidence_digest)&&
      (fields.observation_status==="completed"?fields.coverage_gaps===null:fields.coverage_gaps==="unknown"||
        gapList.length>0&&gapList.length<=gaps.length&&new Set(gapList).size===gapList.length&&gapList.every(code=>gaps.includes(code)))&&
      (fields.review_state==="awaiting_review"?fields.review_id===null:["S2","S3","S4"].includes(fields.review_state)&&id(fields.review_id));
  }
  async function askInventory(){
    if(getOperation()!==null||getJob()?.state==="active"||!getScanId())return;
    const root=Number($("root").value),stamp=organizationEpoch,snapshot=getScanId(),scope=getScopeDigest(),question=$("ask-question").value,format=$("ask-format").value;
    clearAnswer();const queryStamp=answerEpoch;
    const body={root,scan_id:snapshot,question};
    if(format!=="raw")body.format=format;
    await analysis(async()=>{
      const result=await api("/api/ask",body);
      if(stamp!==organizationEpoch||queryStamp!==answerEpoch||snapshot!==getScanId()||scope!==getScopeDigest()||
        root!==Number($("root").value)||question!==$("ask-question").value||format!==$("ask-format").value)return;
      if(result.root_index!==root||result.scan_id!==snapshot||result.scope_digest!==scope||
        (format==="raw"?result.presentation_version!==undefined||!validRawCoverage(result):!validPresentation(result,format))||!validExplanation(result,question,format)){
        resetConversation();throw new Error("stale_or_invalid_query_result");
      }
      selectedTurn={question,data:result};turns.push(selectedTurn);
      if(turns.length>ASK_HISTORY_LIMIT)turns.shift();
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
  $("ask-reset").addEventListener("click",()=>{
    if(getOperation()!==null||getJob()?.state==="active")return;
    $("ask-question").value="";$("ask-format").value="raw";resetConversation();$("ask-question").focus();
  });
  $("ask-form").addEventListener("input",clearAnswer);
  $("ask-form").addEventListener("submit",event=>{event.preventDefault();run(askInventory);});
  document.querySelectorAll(".ask-example").forEach(button=>button.addEventListener("click",()=>{
    if(button.disabled||getOperation()!==null||getJob()?.state==="active"||!getScanId())return;
    $("ask-question").value=button.dataset.query;
    if(button.dataset.format==="table")$("ask-format").value="table";
    run(askInventory);
  }));
  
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
    $("ask-reset").disabled=busy||active;
    $("ask-history").querySelectorAll("button").forEach(button=>{button.disabled=busy||active;});
    document.querySelectorAll(".ask-example").forEach(button=>{button.disabled=busy||active||!lastReport;});
  }
  return {clearOrganization, renderOrganization, renderAnswer, updateControls};
}
