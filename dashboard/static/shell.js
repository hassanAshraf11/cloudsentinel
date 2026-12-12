"use strict";
const $ = id => document.getElementById(id);
function toast(message, success=false) {
  const root=$("toast"); if(!root)return;
  const node=document.createElement("div");
  node.className="toast"+(success?"":" error"); node.textContent=message; root.append(node);
  setTimeout(()=>node.remove(),4200);
}
function notice(message, success=false) {
  const el=$("notice");
  if(el){el.textContent=message;el.className=message ? "notice"+(success?" success":"") : "";el.hidden=!message;}
  if(message)toast(message,success);
}
async function action(url, data={}) {
  const result=await fetch(url,{method:"POST",headers:{"X-CS-Action":"dashboard","Content-Type":"application/json"},body:JSON.stringify(data)});
  if(!result.ok){const body=await result.json();throw new Error(body.error?.message || "Request failed. Try again.");}
  return result.json();
}
function setTheme(mode){document.documentElement.dataset.bsTheme=mode;document.dispatchEvent(new Event("chart-theme"));}
try{setTheme(localStorage.getItem("cs-theme")==="light"?"light":"dark");}catch{}
$("theme")?.addEventListener("click",()=>{const mode=document.documentElement.dataset.bsTheme==="dark"?"light":"dark";setTheme(mode);try{localStorage.setItem("cs-theme",mode);}catch{}});
$("menu")?.addEventListener("click",()=>{$("menu").setAttribute("aria-expanded",String(document.body.classList.toggle("nav-open")));});
document.addEventListener("keydown",e=>{if(e.key==="Escape" && document.body.classList.contains("nav-open")){$("menu").click();$("menu").focus();}});
function clock(){if($("utc"))$("utc").textContent=new Date().toISOString().slice(11,19)+" UTC";}
clock();if($("utc"))setInterval(clock,1000);
if(document.body.dataset.page!=="overview") $("refresh")?.addEventListener("click",()=>location.reload());
$("auth-form")?.addEventListener("submit",async e=>{
  e.preventDefault();const form=e.currentTarget, button=form.querySelector("button");button.disabled=true;
  try{await action(form.dataset.endpoint,{username:form.elements.username.value,password:form.elements.password.value});form.reset();
    location.assign("/dashboard");
  }catch(err){notice(err.message);}finally{button.disabled=false;}
});
$("logout")?.addEventListener("click",async()=>{try{await action("/dashboard/session/logout");location.assign("/dashboard/login");}catch(err){notice(err.message);}});
$("transition")?.addEventListener("click",async e=>{
  const button=e.currentTarget;if(!confirm("Change this alert to "+button.dataset.next+"?"))return;
  button.disabled=true;try{await action("/dashboard/alerts/"+button.dataset.id+"/status",{status:button.dataset.next,...($("resolution-notes")?.value ? {resolution_notes:$("resolution-notes").value} : {})});
  sessionStorage.setItem("cs-flash","Alert status updated to "+button.dataset.next+".");location.assign(location.pathname);}catch(err){notice(err.message);button.disabled=false;}
});
if(document.body.dataset.page==="investigation"){
 const message=sessionStorage.getItem("cs-flash");if(message){notice(message,true);sessionStorage.removeItem("cs-flash");}
}
if(["events","alerts"].includes(document.body.dataset.page)){
 const view="cs-view-"+document.body.dataset.page, auto="cs-auto-"+document.body.dataset.page;
 $("save-view")?.addEventListener("click",()=>{try{localStorage.setItem(view,location.search);notice("Filters saved in this browser.",true);}catch{notice("This browser cannot save view settings.");}});
 $("load-view")?.addEventListener("click",()=>{try{const saved=localStorage.getItem(view);if(saved===null){notice("No saved view for this page.");return;}location.search=saved;}catch{notice("This browser cannot load view settings.");}});
 const button=$("auto-refresh");
 const label=on=>{if(button)button.textContent=on?"Auto: 30 s":"Auto: off";if(button)button.classList.toggle("active",on);};
 let on=false,timer;
 try{on=sessionStorage.getItem(auto)==="1";}catch{}
 label(on);
 if(on)timer=setTimeout(()=>location.reload(),30000);
 button?.addEventListener("click",()=>{on=!on;label(on);try{sessionStorage.setItem(auto,on?"1":"0");}catch{}
  clearTimeout(timer);if(on)timer=setTimeout(()=>location.reload(),30000);});
}
/* Command palette — Ctrl+K or the search button in the top bar */
(function(){
 const palette=$("palette"), input=$("palette-input"), list=$("palette-list");
 if(!palette||!list)return;
 const commands=[...document.querySelectorAll("#rail nav a")].map(a=>({label:a.textContent.trim(),href:a.getAttribute("href"),hint:"Navigate"}));
 commands.push({label:"Export events CSV",href:"/dashboard/events/export.csv",hint:"Download"},
               {label:"Export alerts CSV",href:"/dashboard/alerts/export.csv",hint:"Download"},
               {label:"Refresh this page",href:"#refresh",hint:"Action"},
               {label:"Toggle color theme",href:"#theme",hint:"Action"});
 function render(filter=""){
  const q=filter.toLowerCase().trim();list.replaceChildren();
  for(const cmd of commands){
   if(q && !cmd.label.toLowerCase().includes(q) && !cmd.hint.toLowerCase().includes(q))continue;
   const a=document.createElement("a");a.href=cmd.href==="#refresh"||cmd.href==="#theme"?"#":cmd.href;
   a.append(document.createTextNode(cmd.label));const small=document.createElement("small");small.textContent=cmd.hint;a.append(small);
   a.addEventListener("click",e=>{
    e.preventDefault();close();
    if(cmd.href==="#refresh"){const b=$("refresh");if(b)b.click();else location.reload();}
    else if(cmd.href==="#theme"){$("theme")?.click();}
    else location.assign(cmd.href);
   });
   list.append(a);
  }
  if(!list.childNodes.length){const p=document.createElement("p");p.className="empty";p.textContent="No commands match.";list.append(p);}
 }
 function open(){palette.classList.add("open");render();input.value="";input.focus();}
 function close(){palette.classList.remove("open");}
 $("palette-open")?.addEventListener("click",open);
 palette.addEventListener("click",e=>{if(e.target===palette)close();});
 input.addEventListener("input",()=>render(input.value));
 document.addEventListener("keydown",e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();palette.classList.contains("open")?close():open();}
  else if(e.key==="Escape"&&palette.classList.contains("open"))close();
  else if(e.key==="Enter"&&palette.classList.contains("open")){const first=list.querySelector("a");if(first)first.click();}
 });
 render();
})();
for (const form of document.querySelectorAll(".account-form")) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    const data = Object.fromEntries(new FormData(form));
    data.action = form.dataset.action;
    if (form.dataset.id) data.id = Number(form.dataset.id);
    if (form.dataset.code) data.code = form.dataset.code;
    if ("active" in data) data.active = data.active === "true";
    button.disabled = true;
    try {
      if ("config" in data) data.config = JSON.parse(data.config);
      if (data.action === "assign") {
        await action("/dashboard/alerts/" + data.id + "/status", {
          assignee_id: data.assignee_id ? Number(data.assignee_id) : null
        });
      } else {
        await action("/dashboard/accounts", data);
      }
      form.reset();
      location.assign(data.action === "password" ? "/dashboard" : location.pathname);
    } catch (error) {
      notice(error instanceof SyntaxError ? "Enter a valid JSON configuration." : error.message);
    } finally {
      button.disabled = false;
    }
  });
}
