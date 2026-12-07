// Separate setup session, no audit server API or shared browser state.
const $ = id => document.getElementById(id);
const words = {
  en:{title:"DocRefactor setup",signIn:"Setup sign in",token:"Setup token",selection:"New workspace",logout:"Sign out",hint:"Only launch-authorized folders can be selected. This is a new independent workspace, not a way to bypass existing policies. Use trusted prepared copies only.",roots:"Choose source folders in launch order",preview:"Preview selection",review:"Review exact selection",limitations:"Directory observations only. Effective permissions, local filesystem and read-only mounts are not verified. No inventory or documents are read.",confirm:"I authorize creating only this new configuration.",create:"Create workspace",complete:"Configuration created. Stop this setup process and explicitly launch the audit server with the new configuration and a separate audit token.",footer:"Restricted development preview. No source changes, cloud calls or policy migration.",depth:"Maximum depth",entries:"Maximum entries",completed:"Setup already completed. Stop this process."},
  es:{title:"Configuración de DocRefactor",signIn:"Acceder a la configuración",token:"Token de configuración",selection:"Nuevo espacio de trabajo",logout:"Cerrar sesión",hint:"Solo pueden seleccionarse carpetas autorizadas al iniciar el proceso. Es un nuevo espacio independiente, no una forma de eludir políticas existentes. Usa únicamente copias preparadas de confianza.",roots:"Selecciona orígenes en el orden de inicio",preview:"Previsualizar selección",review:"Revisar selección exacta",limitations:"Solo observaciones de directorios. No se verifican permisos efectivos, sistema de archivos local ni montaje de solo lectura. No se leen inventarios ni documentos.",confirm:"Autorizo crear únicamente esta nueva configuración.",create:"Crear espacio de trabajo",complete:"Configuración creada. Detén este proceso e inicia explícitamente el servidor de auditoría con la nueva configuración y otro token.",footer:"Vista previa de desarrollo restringida. Sin cambios en orígenes, llamadas a la nube ni migración de políticas.",depth:"Profundidad máxima",entries:"Elementos máximos",completed:"Configuración ya completada. Detén este proceso."}
};
Object.assign(words.en,{themeLabel:"Theme",themeLight:"Light",themeDark:"Dark"});
Object.assign(words.es,{themeLabel:"Tema",themeLight:"Claro",themeDark:"Oscuro"});
let lang="en", csrf="", epoch=0, busy=false, options=null, proposal=null, completed=false;
const t = key => words[lang][key];
function message(value){$("message").textContent=value;}
function element(tag,value){const node=document.createElement(tag);node.textContent=value;return node;}
function indices(){return [...$("root-list").querySelectorAll("input:checked")].map(node=>Number(node.value));}
function controls(){
  $("token").disabled=busy;$("login-submit").disabled=busy;
  $("candidates").disabled=busy||completed;
  $("preview").disabled=busy||completed||!indices().length;
  $("create").disabled=busy||completed||!proposal||!$("confirm").checked;
  $("logout").disabled=busy;
}
function clearProposal(){
  proposal=null;$("proposal").hidden=true;$("selected-roots").replaceChildren();
  $("digest").textContent="";$("confirm").checked=false;controls();
}
function renderLimits(){
  $("limits").textContent=options?t("depth")+": "+options.max_depth+" · "+t("entries")+": "+options.max_entries:"";
}
function reset(){
  epoch++;csrf="";busy=false;options=null;completed=false;clearProposal();
  $("workspace").hidden=true;$("login").hidden=false;$("token").value="";
  $("destination").textContent="";$("root-list").replaceChildren();renderLimits();
  $("done").hidden=true;$("config-path").textContent="";message("");
}
async function api(path,body){
  const stamp=epoch,opts={credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){opts.method="POST";opts.headers={"Content-Type":"application/json","X-CSRF-Token":csrf};opts.body=JSON.stringify(body);}
  const response=await fetch(path,opts),data=await response.json();
  if(stamp!==epoch)throw Error("session_changed");
  if(!response.ok){if(response.status===401&&path!=="/api/session")reset();throw Error(data.error||data.detail||"request_failed");}
  return data;
}
async function run(task){
  if(busy)return;
  const stamp=epoch;busy=true;controls();message("");
  try{await task();}catch(error){if(stamp===epoch)message(error.message);}
  finally{if(stamp===epoch){busy=false;controls();}}
}
async function load(){
  options=await api("/api/setup");completed=options.completed;
  $("destination").textContent=options.workspace;renderLimits();
  $("root-list").replaceChildren(...options.candidates.map(item=>{
    const label=element("label",""),box=element("input","");
    box.type="checkbox";box.value=String(item.index);
    box.addEventListener("change",clearProposal);
    label.append(box,document.createTextNode(" "+item.path));
    return label;
  }));
  $("workspace").hidden=false;$("login").hidden=true;
  $("done").hidden=!completed;
  $("config-path").textContent=options.config_path||"";
  if(completed)message(t("completed"));
  controls();
}
$("theme").addEventListener("change",()=>{document.documentElement.dataset.theme=$("theme").value==="dark"?"dark":"light";});
$("theme").value="light";
document.documentElement.dataset.theme="light";
$("lang").addEventListener("change",()=>{
  lang=$("lang").value;document.documentElement.lang=lang;
  document.querySelectorAll("[data-t]").forEach(node=>node.textContent=t(node.dataset.t));
  renderLimits();
});
$("login-form").addEventListener("submit",event=>{
  event.preventDefault();run(async()=>{csrf=(await api("/api/session",{token:$("token").value})).csrf;$("token").value="";await load();});
});
$("logout").addEventListener("click",()=>run(async()=>{await api("/api/logout",{});reset();}));
$("preview").addEventListener("click",()=>run(async()=>{
  clearProposal();const chosen=indices(),data=await api("/api/setup/preview",{indices:chosen});
  proposal={indices:chosen,digest:data.selection_digest};
  $("selected-roots").replaceChildren(...data.roots.map(item=>element("li",item.path)));
  $("digest").textContent=data.selection_digest;$("proposal").hidden=false;
}));
$("confirm").addEventListener("change",controls);
$("create").addEventListener("click",()=>run(async()=>{
  if(!proposal||!$("confirm").checked)return;
  const exact=proposal;clearProposal();
  const data=await api("/api/setup/create",{indices:exact.indices,selection_digest:exact.digest,confirmed:true});
  completed=true;$("done").hidden=false;
  $("config-path").textContent=data.config_path;
}));
reset();
run(async()=>{try{csrf=(await api("/api/session")).csrf;await load();}catch{reset();}});
