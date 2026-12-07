// Explicit read-only diagnostics; all data is cleared with view/session changes.
export function createDiagnosticsUI({$,t,make,api,analysis,run,getScanId,getJob,getParent,getTerm}) {
  let stamp=0,source=null,changeStatus=null,summary=null,issueRows=[],issueNext=null,issueContext=null,eventRows=[],eventNext=null,eventContext=null,eventInfo=null;
  function clear(){
    stamp++;source=null;changeStatus=null;summary=null;issueRows=[];issueNext=null;issueContext=null;
    $("issue-category").value="";
    eventRows=[];eventNext=null;eventContext=null;eventInfo=null;
    render();
  }
  function render(){
    $("audit-scope").textContent=getScanId()?t("source")+" "+(Number($("root").value)+1)+" · "+(getTerm()?".":getParent()):t("noScan");
    $("source-status-result").textContent=source?
      t("sourceIdentity")+": "+t(source.identity_status)+" · "+t("identityCaution"):"";
    $("change-status-result").textContent=changeStatus?
      t(changeStatus.recommended_action==="full_scan"?"fullScanRequired":"resumeOrCancel")+
      " · "+t("noTrustedJournal")+" · "+t(changeStatus.operator_hints_available?"hintsAvailable":"hintsUnavailable"):"";
    $("scoped-report-result").textContent=summary?
      t("source")+": "+String(summary.root_index+1)+" · "+summary.parent+" · "+
      t("files")+": "+String(summary.counts.file||0)+" · "+
      t("folders")+": "+String(summary.counts.directory||0)+" · "+
      t("bytes")+": "+String(summary.logical_file_bytes)+" · "+
      t("status")+": "+t(summary.inventory_status)+" · "+
      t("issues")+": "+Object.values(summary.issues).reduce((a,b)=>a+b,0):"";
    $("scoped-report-note").hidden=!summary;
    renderAudit();
    $("issue-location").textContent=issueContext?issueContext.parent:"";
    $("issue-results").replaceChildren(...issueRows.map(item=>{
      const row=document.createElement("tr");
      row.append(make("td",item.path_redacted?t("redactedPath"):item.relative_path),make("td",item.category));
      return row;
    }));
    $("issue-empty").hidden=!issueContext||issueRows.length!==0;
    $("issue-more").hidden=issueNext===null;
    $("job-event-results").replaceChildren(...eventRows.map(item=>{
      const row=document.createElement("tr");
      row.append(make("td",t("event_"+item.event)),make("td",String(item.checkpoint)),
        make("td",String(item.attempted)),make("td",String(item.pending)),make("td",String(item.elapsed_ms)),
        make("td",t(item.fallback?"yes":"no")));
      return row;
    }));
    $("job-event-coverage").textContent=eventInfo?t(eventInfo.history_complete?"eventFullWindow":"eventPartialWindow")+" · "+eventInfo.retained_events:"";
    $("job-event-more").hidden=eventNext===null;
  }
  function renderAudit(){
    const metrics=$("audit-scoped-metrics"),chart=$("audit-issue-chart");
    metrics.hidden=chart.hidden=!summary;
    metrics.replaceChildren();chart.replaceChildren();
    if(!summary)return;
    const entries=[["files",summary.counts.file||0],["folders",summary.counts.directory||0],
      ["bytes",summary.logical_file_bytes],["issues",Object.values(summary.issues).reduce((a,b)=>a+b,0)]];
    for(const [key,value] of entries){
      const card=make("div","","metric");
      card.append(make("span",t(key)),make("strong",String(value)));metrics.append(card);
    }
    const categories=Object.entries(summary.issues).filter(([,n])=>Number.isSafeInteger(n)&&n>0)
      .sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
    chart.append(make("h3",t("auditIssueTitle")),make("p",t("auditIssueHint"),"sub"));
    if(!categories.length){chart.append(make("p",t("noRecordedIssues"),"sub"));return;}
    const max=categories[0][1];
    for(const [category,count] of categories){
      const row=make("div","","audit-issue-row");
      const button=make("button",category+" · "+count,"secondary");
      button.type="button";button.dataset.auditCategory=category;
      button.setAttribute("aria-label",t("auditFilterCategory")+": "+category+" ("+count+")");
      button.setAttribute("aria-pressed",String($("issue-category").value.trim()===category));
      button.addEventListener("click",()=>{
        $("issue-category").value=category;
        issueRows=[];issueNext=null;issueContext=null;render();
        run(()=>loadIssues(true));
      });
      const bar=document.createElement("meter");
      bar.min=0;bar.max=max;bar.value=count;bar.setAttribute("aria-label",category+": "+count);
      row.append(button,bar);chart.append(row);
    }
  }
  function updateControls(busy){
    $("source-status-load").disabled=busy;
    $("change-status-load").disabled=busy;
    $("scoped-report-load").disabled=busy||!getScanId();
    $("issue-category").disabled=busy||!getScanId();
    $("issue-load").disabled=busy||!getScanId();
    $("issue-more").disabled=busy||issueNext===null;
    $("audit-issue-chart").querySelectorAll("button").forEach(button=>{button.disabled=busy||!getScanId();});
    $("job-events-load").disabled=busy||!getJob();
    $("job-event-more").disabled=busy||eventNext===null;
  }
  async function loadSource(){
    await analysis(async()=>{
      const current=stamp,index=Number($("root").value),scan=getScanId();
      const query=scan?"?scan_id="+encodeURIComponent(scan):"";
      const result=await api("/api/sources/status"+query);
      if(current!==stamp||scan!==getScanId()||index!==Number($("root").value))return;
      source=result.roots.find(item=>item.root_index===index)||null;render();
    });
  }
  async function loadChangeStatus(){
    await analysis(async()=>{
      const current=stamp;
      changeStatus=null;render();
      const result=await api("/api/changes/status");
      if(current!==stamp)return;
      changeStatus=result;render();
    });
  }
  async function loadSummary(){
    await analysis(async()=>{
      const current=stamp,scan=getScanId(),root=Number($("root").value);
      const parent=getTerm()?".":getParent();
      if(!scan)return;
      summary=null;render();
      const params=new URLSearchParams({scan_id:scan,root:String(root),parent});
      const result=await api("/api/scoped-report?"+params.toString());
      if(current!==stamp||scan!==getScanId()||root!==Number($("root").value))return;
      summary=result;render();
    });
  }
  async function loadIssues(reset){
    await analysis(async()=>{
      const current=stamp,scan=getScanId(),root=Number($("root").value);
      const parent=getTerm()?".":getParent();
      if(!scan)return;
      if(reset){issueRows=[];issueNext=null;issueContext=null;render();}
      const category=$("issue-category").value.trim();
      if(!reset&&(!issueContext||issueContext.scan!==scan||issueContext.root!==root||
          issueContext.parent!==parent||issueContext.category!==category))return;
      const params=new URLSearchParams({scan_id:scan,root:String(root),parent,after:String(issueNext||0),limit:"20"});
      if(category)params.set("category",category);
      const result=await api("/api/issues?"+params.toString());
      if(current!==stamp||scan!==getScanId()||root!==Number($("root").value)||
          category!==$("issue-category").value.trim())return;
      issueContext={scan,root,parent,category};issueRows.push(...result.items);issueNext=result.next_after;render();
    });
  }
  async function loadEvents(reset){
    await analysis(async()=>{
      const current=stamp,job=getJob();
      if(!job)return;
      if(reset){eventRows=[];eventNext=null;eventContext=null;eventInfo=null;render();}
      else if(eventContext!==job.scan_id)return;
      const result=await api("/api/jobs/"+encodeURIComponent(job.scan_id)+"/events?after="+String(eventNext||0)+"&limit=20");
      if(current!==stamp||job.scan_id!==getJob()?.scan_id)return;
      eventContext=job.scan_id;eventRows.push(...result.items);eventNext=result.next_after;eventInfo=result;render();
    });
  }
  $("source-status-load").addEventListener("click",()=>run(loadSource));
  $("change-status-load").addEventListener("click",()=>run(loadChangeStatus));
  $("scoped-report-load").addEventListener("click",()=>run(loadSummary));
  $("issue-category").addEventListener("input",()=>{
    issueRows=[];issueNext=null;issueContext=null;render();
  });
  $("issue-load").addEventListener("click",()=>run(()=>loadIssues(true)));
  $("issue-more").addEventListener("click",()=>run(()=>loadIssues(false)));
  $("job-events-load").addEventListener("click",()=>run(()=>loadEvents(true)));
  $("job-event-more").addEventListener("click",()=>run(()=>loadEvents(false)));
  return {clear,render,updateControls};
}
