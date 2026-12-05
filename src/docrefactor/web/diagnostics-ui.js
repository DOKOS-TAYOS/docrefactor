// Explicit read-only diagnostics; all data is cleared with view/session changes.
export function createDiagnosticsUI({$,t,make,api,analysis,run,getScanId,getJob,getParent,getTerm}) {
  let stamp=0,source=null,issueRows=[],issueNext=null,issueContext=null,eventRows=[],eventNext=null,eventContext=null,eventInfo=null;
  function clear(){
    stamp++;source=null;issueRows=[];issueNext=null;issueContext=null;
    eventRows=[];eventNext=null;eventContext=null;eventInfo=null;
    render();
  }
  function render(){
    $("source-status-result").textContent=source?
      t("sourceIdentity")+": "+t(source.identity_status)+" · "+t("identityCaution"):"";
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
  function updateControls(busy){
    $("source-status-load").disabled=busy;
    $("issue-load").disabled=busy||!getScanId();
    $("issue-more").disabled=busy||issueNext===null;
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
  async function loadIssues(reset){
    await analysis(async()=>{
      const current=stamp,scan=getScanId(),root=Number($("root").value);
      const parent=getTerm()?".":getParent();
      if(!scan)return;
      if(reset){issueRows=[];issueNext=null;issueContext=null;render();}
      else if(!issueContext||issueContext.scan!==scan||issueContext.root!==root||issueContext.parent!==parent)return;
      const params=new URLSearchParams({scan_id:scan,root:String(root),parent,after:String(issueNext||0),limit:"20"});
      const result=await api("/api/issues?"+params.toString());
      if(current!==stamp||scan!==getScanId()||root!==Number($("root").value))return;
      issueContext={scan,root,parent};issueRows.push(...result.items);issueNext=result.next_after;render();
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
  $("issue-load").addEventListener("click",()=>run(()=>loadIssues(true)));
  $("issue-more").addEventListener("click",()=>run(()=>loadIssues(false)));
  $("job-events-load").addEventListener("click",()=>run(()=>loadEvents(true)));
  $("job-event-more").addEventListener("click",()=>run(()=>loadEvents(false)));
  return {clear,render,updateControls};
}
