"use strict";
const $ = id => document.getElementById(id);
const words = {
  en:{preview:"Local audit preview",language:"Language",login:"Workspace access",tokenhelp:"Enter the access token set when starting the local server.",token:"Access token",enter:"Sign in",safe:"Read-only source · no cloud · no deletion",logout:"Sign out",overview:"Inventory overview",scan:"Run scan",duplicates:"Check sibling equality",explore:"Explore",source:"Source",up:"Up",search:"Search",clear:"Clear",name:"Name",kind:"Type",size:"Bytes",more:"Load more",equality:"Sibling equality evidence",warning:"Equality is not permission to remove anything. ACL and dependencies are not evaluated.",footer:"Development preview. Use only a trusted static copy, never production documents.",files:"Files",folders:"Directories",bytes:"Logical bytes",status:"Coverage",completed:"Complete metadata",partial:"Partial",noScan:"Run a scan to start.",busy:"Analysis running…",confirm:"Read file bytes locally from this trusted static copy? No deletion or cloud transfer is possible.",noGroups:"No equality groups reported.",directory:"Directory",file:"File",link:"Link",unsupported:"Unsupported",unknown:"Not evaluated",restrictions:"Scan restrictions",issues:"Coverage issues",empty:"No items in this view",duplicatePartial:"Partial equality coverage"},
  es:{preview:"Auditoría local preliminar",language:"Idioma",login:"Acceso al espacio",tokenhelp:"Introduce el token de acceso configurado al iniciar el servidor local.",token:"Token de acceso",enter:"Entrar",safe:"Origen de solo lectura · sin nube · sin borrado",logout:"Cerrar sesión",overview:"Resumen del inventario",scan:"Escanear",duplicates:"Comprobar igualdad entre hermanos",explore:"Explorar",source:"Origen",up:"Subir",search:"Buscar",clear:"Limpiar",name:"Nombre",kind:"Tipo",size:"Bytes",more:"Cargar más",equality:"Evidencia de igualdad entre hermanos",warning:"La igualdad no autoriza eliminar archivos. ACL y dependencias no evaluadas.",footer:"Versión preliminar. Utiliza solo una copia estática de confianza, nunca documentos de producción.",files:"Archivos",folders:"Directorios",bytes:"Bytes lógicos",status:"Cobertura",completed:"Metadatos completos",partial:"Parcial",noScan:"Ejecuta un escaneo para empezar.",busy:"Análisis en curso…",confirm:"¿Leer bytes localmente de esta copia estática de confianza? No es posible eliminar ni transferir a la nube.",noGroups:"No se han encontrado grupos de igualdad.",directory:"Directorio",file:"Archivo",link:"Enlace",unsupported:"No compatible",unknown:"No evaluado",restrictions:"Restricciones de escaneo",issues:"Incidencias de cobertura",empty:"No hay elementos en esta vista",duplicatePartial:"Cobertura de igualdad parcial"}
};
let lang = "en", csrf = "", parent = ".", term = "", after = null, scanId = null, lastReport = null;
let sessionEpoch = 0, viewEpoch = 0;
const t = key => words[lang][key] || key;
const msg = value => { $("message").textContent = value; };
const make = (tag, text, cls) => {const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node;};
function translate(){document.documentElement.lang=lang;document.querySelectorAll("[data-t]").forEach(node=>{node.textContent=t(node.dataset.t);});$("term").placeholder=t("search");$("term").setAttribute("aria-label",t("search"));if(lastReport)renderReport(lastReport);}
async function api(path, body) {
  const epoch=sessionEpoch;
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-CSRF-Token":csrf};options.body=JSON.stringify(body);}
  const response=await fetch(path,options);
  const data=await response.json();
  if(epoch!==sessionEpoch)throw new Error("session_changed");
  if(!response.ok){if(response.status===401 && path!=="/api/session"){showLogin();}throw new Error(data.error||data.detail||"request_failed");}
  return data;
}
function showLogin(){
  sessionEpoch++;viewEpoch++;csrf="";lastReport=null;scanId=null;parent=".";term="";after=null;
  $("workspace").hidden=true;$("login").hidden=false;$("token").value="";$("term").value="";
  for(const id of ["root","metrics","entries","duplicate-results"])$(id).replaceChildren();
  $("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
  $("duplicate-panel").hidden=true;$("more").hidden=true;msg("");
}
function showWorkspace(){ $("workspace").hidden=false;$("login").hidden=true;}
function metric(label,value){const node=make("div","","metric");node.append(make("span",t(label)),make("strong",String(value)));return node;}
function renderReport(data){lastReport=data;$("metrics").replaceChildren(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_file_bytes.toLocaleString(lang)),metric("status",t(data.status)));$("coverage").textContent="ACL: "+t("unknown")+" · "+t("unknown")+" (content)";$("issues").textContent=t("issues")+": "+(Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")||"0");}
async function refresh(){try{const data=await api("/api/report");renderReport(data);scanId=data.scan_id;await loadPage(true);}catch(error){lastReport=null;$("metrics").replaceChildren(make("p",t("noScan")));$("entries").replaceChildren();$("coverage").textContent="";$("issues").textContent="";msg(error.message);}}
async function setup(){const data=await api("/api/config");$("root").replaceChildren(...data.roots.map(r=>{const option=make("option",String(r.index+1)+": "+r.name);option.value=r.index;return option;}));showWorkspace();await refresh();}
function clearResults(){parent=".";term="";after=null;$("term").value="";$("duplicate-panel").hidden=true;}
async function loadPage(reset){
  const view=++viewEpoch;
  if(reset){after=null;$("entries").replaceChildren();}
  $("more").hidden=true;
  const params=new URLSearchParams({root:$("root").value,limit:"100",after:after||""});
  if(scanId)params.set("scan_id",scanId);
  if(term)params.set("term",term);else params.set("parent",parent);
  const data=await api((term?"/api/search":"/api/tree")+"?"+params.toString());
  if(view!==viewEpoch)return;
  scanId=data.scan_id;after=data.next_after;
  $("path").textContent=term?t("search")+": "+term:parent;
  $("up").disabled=Boolean(term)||parent===".";
  $("more").hidden=!after;
  for(const item of data.items){
    const tr=document.createElement("tr"), name=document.createElement("td");
    if(item.kind==="directory"){const button=make("button",item.relative_path);button.type="button";button.addEventListener("click",()=>{parent=item.relative_path;term="";$("term").value="";run(()=>loadPage(true));});name.append(button);}
    else name.textContent=item.relative_path;
    tr.append(name,make("td",t(item.kind)),make("td",item.size===null?"—":item.size.toLocaleString(lang)));$("entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=make("td",t("empty"));td.colSpan=3;tr.append(td);$("entries").append(tr);}
}
function renderDuplicates(data){$("duplicate-panel").hidden=false;const output=$("duplicate-results");output.replaceChildren();if(data.status==="partial")output.append(make("p",t("duplicatePartial")+": "+Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")));if(!data.groups.length)output.append(make("p",t("noGroups")));for(const group of data.groups){const box=make("div","","group");box.append(make("strong",group.parent+" · "+group.size+" "+t("size")));for(const item of group.items)box.append(make("p",item.path));output.append(box);}}
async function run(task){try{msg("");await task();}catch(error){msg(error.message);}}
async function analysis(task){$("scan").disabled=true;$("duplicates").disabled=true;msg(t("busy"));try{await task();msg("");}finally{$("scan").disabled=false;$("duplicates").disabled=false;}}
$("lang").addEventListener("change",()=>{lang=$("lang").value;translate();if(scanId&&!$("workspace").hidden)run(()=>loadPage(true));});
$("login-form").addEventListener("submit",event=>{event.preventDefault();run(async()=>{const token=$("token").value;$("token").value="";csrf=(await api("/api/session",{token})).csrf;await setup();});});
$("logout").addEventListener("click",()=>run(async()=>{await api("/api/logout",{});showLogin();}));
$("scan").addEventListener("click",()=>run(()=>analysis(async()=>{await api("/api/scan",{});clearResults();await refresh();})));
$("duplicates").addEventListener("click",()=>{if(window.confirm(t("confirm")))run(()=>analysis(async()=>renderDuplicates(await api("/api/duplicates",{confirmed:true}))));});
$("root").addEventListener("change",()=>{clearResults();run(()=>loadPage(true));});
$("up").addEventListener("click",()=>{parent=parent.includes("/")?parent.slice(0,parent.lastIndexOf("/")):".";run(()=>loadPage(true));});
$("search-form").addEventListener("submit",event=>{event.preventDefault();term=$("term").value.trim();run(()=>loadPage(true));});
$("clear").addEventListener("click",()=>{term="";$("term").value="";run(()=>loadPage(true));});
$("more").addEventListener("click",()=>run(()=>loadPage(false)));
translate();
(async()=>{try{csrf=(await api("/api/session")).csrf;await setup();}catch{showLogin();}})();
