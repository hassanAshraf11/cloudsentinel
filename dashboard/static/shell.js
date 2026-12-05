"use strict";
const $ = id => document.getElementById(id);
function notice(message, success=false) {
  const el=$("notice");
  el.textContent=message;
  el.className=message ? "notice"+(success?" success":"") : "";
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
