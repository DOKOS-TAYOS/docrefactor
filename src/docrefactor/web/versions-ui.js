// Version evidence and explicit human designation; no independent session.
import {evidenceParams,evidenceBody} from "./evidence-ui.js";
export function createVersionsUI({$, t, make, metric, api, analysis, run, renderJob, getOperation, getJob, getLanguage, focusResult, closeResult}) {
  let versionContext=null,versionData=null,versionEpoch=0,versionComparison=null;
  function clearVersionComparison(){versionComparison=null;renderVersionComparison();}
  function renderVersionComparison(){
    $("version-comparison-result").hidden=!versionComparison;$("version-comparison-metrics").replaceChildren();$("version-comparison-hashes").replaceChildren();
    if(!versionComparison)return;
    const sim=versionComparison.lexical_similarity;
    const score=sim.status==="observed"&&sim.union>0?((sim.intersection/sim.union)*100).toLocaleString(getLanguage(),{maximumFractionDigits:1})+"%":t(sim.status);
    $("version-comparison-metrics").append(metric("byteEquality",t(versionComparison.byte_equality?"byteEqual":"byteDifferent")),metric("lexicalSimilarity",score),metric("bytesRead",versionComparison.bytes_read));
    for(const member of versionComparison.members){const path=versionData?.members.find(m=>m.item_id===member.item_id)?.path||member.item_id;$("version-comparison-hashes").append(make("p",path+" · SHA-256: "+member.sha256,"path"));}
  }
  function clearVersions(){
    clearVersionComparison();$("version-comparison-form").hidden=true;$("version-comparison-select").replaceChildren();
    versionEpoch++;versionContext=null;versionData=null;$("versions-panel").hidden=true;
    $("versions-name").textContent="";$("versions-status").textContent="";$("versions-entries").replaceChildren();
    $("versions-current").textContent="";$("versions-digest").textContent="";$("versions-form").hidden=true;
    $("versions-select").replaceChildren();
  }
  function renderVersions(){
    if(!versionContext||!versionData)return;
    $("versions-panel").hidden=false;$("versions-name").textContent=versionContext.item.relative_path;
    $("versions-status").textContent=t(versionData.status)+" · "+(versionData.candidate_found?t("familyMembers")+": "+versionData.members.length:t("noFamily"));
    const rows=versionData.members.map(member=>{
      const row=document.createElement("tr"),rev=member.metadata_revision;
      const date=new Date(rev.mtime_ns/1000000);
      row.append(make("td",member.path),make("td",String(rev.size)),make("td",Number.isNaN(date.getTime())?"—":date.toLocaleString(getLanguage())));return row;
    });
    $("versions-entries").replaceChildren(...rows);
    const selected=versionData.members.find(member=>member.item_id===versionData.designation?.selected_item_id);
    $("versions-current").textContent=selected?t("currentDesignation")+": "+selected.path:t("noDesignation");
    $("versions-digest").textContent=t("approvalDigest")+": "+versionData.approval_digest;
    $("versions-form").hidden=!versionData.designation_available;
    $("version-comparison-form").hidden=!versionData.designation_available;
    const other=$("version-comparison-select"),previousOther=other.value,placeholderOther=make("option",t("chooseMember"));placeholderOther.value="";
    other.replaceChildren(placeholderOther,...versionData.members.filter(m=>m.item_id!==versionContext.item.item_id).map(member=>{const option=make("option",member.path);option.value=member.item_id;return option;}));
    if(versionData.members.some(m=>m.item_id===previousOther&&m.item_id!==versionContext.item.item_id))other.value=previousOther;
    renderVersionComparison();
    const previous=$("versions-select").value,placeholder=make("option",t("chooseMember"));placeholder.value="";
    $("versions-select").replaceChildren(placeholder,...versionData.members.map(member=>{const option=make("option",member.path);option.value=member.item_id;return option;}));
    $("versions-select").value=versionData.members.some(member=>member.item_id===previous)?previous:"";
    renderJob();
  }
  async function openVersions(item,snapshot,root,trigger){
    if(getOperation()!==null||getJob()?.state==="active")return;
    clearVersions();const ctx={item,snapshot,root},stamp=versionEpoch;
    await analysis(async()=>{
      const result=await api("/api/versions?"+evidenceParams(ctx));
      if(stamp!==versionEpoch||root!==Number($("root").value))return;
      versionContext=ctx;versionData=result;renderVersions();focusResult("versions-title",trigger);
    });
  }
  async function designateVersion(){
    if(getOperation()!==null||getJob()?.state==="active"||!versionContext||!versionData?.designation_available||!$("versions-select").value||!window.confirm(t("versionConfirm")))return;
    const ctx=versionContext,stamp=versionEpoch;
    const body={...evidenceBody(ctx),selected_item_id:$("versions-select").value,approval_digest:versionData.approval_digest};
    await analysis(async()=>{
      const result=await api("/api/versions/designate",body);
      if(stamp!==versionEpoch||ctx.root!==Number($("root").value))return;
      versionData=result;$("versions-select").value="";renderVersions();
    });
  }
  async function compareVersionContent(){
    if(getOperation()!==null||getJob()?.state==="active"||!versionContext||!versionData?.designation_available||!$("version-comparison-select").value||!window.confirm(t("versionComparisonConfirm")))return;
    const ctx=versionContext,stamp=versionEpoch,other=$("version-comparison-select").value;
    clearVersionComparison();
    const body={...evidenceBody(ctx),other_item_id:other,family_digest:versionData.family_digest};
    await analysis(async()=>{
      const result=await api("/api/versions/compare",body);
      if(stamp!==versionEpoch||ctx.root!==Number($("root").value)||other!==$("version-comparison-select").value)return;
      versionComparison=result;renderVersionComparison();
    });
  }
  $("version-comparison-select").addEventListener("change",()=>{clearVersionComparison();renderJob();});
  $("version-comparison-form").addEventListener("submit",event=>{event.preventDefault();run(compareVersionContent);});
  $("versions-close").addEventListener("click",()=>closeResult(clearVersions));
  $("versions-select").addEventListener("change",renderJob);
  $("versions-form").addEventListener("submit",event=>{event.preventDefault();run(designateVersion);});
  function updateControls(busy, active) {
    $("version-comparison-select").disabled=busy||active||!versionData?.designation_available;
    $("version-comparison-submit").disabled=busy||active||!versionData?.designation_available||!$("version-comparison-select").value;
    $("versions-select").disabled=busy||active||!versionData?.designation_available;
    $("versions-designate").disabled=busy||active||!versionData?.designation_available||!$("versions-select").value;
  }
  return {clearVersions,renderVersions,openVersions,updateControls};
}
