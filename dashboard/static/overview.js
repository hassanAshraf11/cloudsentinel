"use strict";
let inFlight=false, timer, previous, activityChart, ringChart, sparkCharts={};
const hues={critical:"#e688a1",high:"#f2a377",medium:"#e2c374",low:"#88bde3"};
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const fmt=d=>new Date(d).toLocaleTimeString("en-GB",{timeZone:"UTC",hour:"2-digit",minute:"2-digit"});
function ranks(id,values,empty) {
 const root=$(id);root.replaceChildren();const entries=Object.entries(values);
 if(!entries.length){root.append(el("p",empty,"empty"));return;}
 const max=Math.max(...entries.map(x=>x[1]));
 for(const [label,count] of entries){const r=el("div",undefined,"rank"),track=el("div",undefined,"track"),bar=el("i");bar.style.width=(100*count/max)+"%";track.append(bar);r.append(el("span",label),track,el("b",count));root.append(r);}
}
function charts(d) {
 const c=getComputedStyle(document.documentElement), soft=c.getPropertyValue("--soft"), grid=c.getPropertyValue("--line");
 Chart.defaults.font.family="Barlow, sans-serif";
 const start=Date.parse(d.start), span=Date.parse(d.end)-start;
 const labels=d.event_series.map((_,i)=>{const at=new Date(start+span*i/24);return d.hours>24?at.toISOString().slice(5,10)+" "+fmt(at):fmt(at);});
 $("activity").setAttribute("aria-label",labels.map((t,i)=>t+" UTC: "+d.event_series[i]+" events, "+d.alert_series[i]+" alerts").join("; "));
 if(activityChart)activityChart.destroy();if(ringChart)ringChart.destroy();
 activityChart=new Chart($("activity"),{type:"line",data:{labels,datasets:[
  {label:"Events",data:d.event_series,borderColor:"#6ed8c4",backgroundColor:"rgba(82,177,160,.13)",fill:true},
  {label:"Alerts",data:d.alert_series,borderColor:"#efb27e",borderDash:[5,3]}]},options:{
  responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:"index",intersect:false},
  elements:{point:{radius:0,hoverRadius:4},line:{borderWidth:2,tension:.15}},plugins:{legend:{display:false}},
  scales:{x:{ticks:{color:soft,maxTicksLimit:6,maxRotation:0},grid:{display:false}},y:{beginAtZero:true,ticks:{color:soft,precision:0,maxTicksLimit:5},grid:{color:grid}}}}});
 $("activity-empty").hidden=!!(d.events+d.alerts);$("activity-empty").textContent="No activity in this time range.";
 const keys=Object.keys(hues);
 ringChart=new Chart($("severity"),{type:"doughnut",data:{labels:d.alerts?keys:["No alerts"],datasets:[{data:d.alerts?keys.map(k=>d.severity[k]||0):[1],backgroundColor:d.alerts?Object.values(hues):[grid],borderWidth:0,spacing:d.alerts?2:0}]},options:{cutout:"80%",responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{display:false},tooltip:{enabled:!!d.alerts}}}});
 const key=$("severity-key");key.replaceChildren();for(const k of keys){const row=el("div"),dot=el("i",undefined,"dot");dot.style.color=hues[k];row.append(dot,el("span",k[0].toUpperCase()+k.slice(1)),el("b",d.severity[k]||0));key.append(row);}
}
function sparks(d){
 const sets={events:d.event_series,alerts:d.alert_series,
  high:d.event_series.map(()=>d.severity.high||0),
  active_rules:d.event_series.map(()=>d.active_rules||0)};
 for(const [key,data] of Object.entries(sets)){const canvas=$("spark-"+key);if(!canvas)continue;
  if(sparkCharts[key])sparkCharts[key].destroy();
  sparkCharts[key]=new Chart(canvas,{type:"line",data:{labels:data.map((_,i)=>i),datasets:[{data,borderColor:"rgba(78,225,193,.85)",backgroundColor:"rgba(78,225,193,.12)",fill:true,borderWidth:1.5,pointRadius:0,tension:.35}]},options:{responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{display:false},tooltip:{enabled:false}},scales:{x:{display:false},y:{display:false}}}});}
}
function render(d){
 sparks(d);
 for(const node of document.querySelectorAll("[data-value]")){const k=node.dataset.value;node.textContent=(k==="high"?(d.severity.high||0):d[k]).toLocaleString();}
 charts(d);ranks("by-rule",d.rules,"No rule matches in this range.");ranks("by-host",d.hosts,"No monitored hosts in this range.");
 ranks("by-user",d.usernames||{},"No account activity in this range.");ranks("by-source",d.sources||{},"No source addresses in this range.");
 const states=$("workflow");states.replaceChildren();for(const k of ["open","acknowledged","resolved"]){const a=el("a");a.href="/dashboard/alerts?status="+k;a.append(el("b",d.states[k]||0),document.createTextNode(k));states.append(a);}
 const body=$("recent");body.replaceChildren();for(const a of d.recent){const row=el("tr"),first=el("td"),link=el("a",a.title,"title-link");link.href="/dashboard/alerts/"+a.id;first.append(link,el("small",a.rule+" · #"+a.id));row.append(first);
 for(const [value,badge] of [[a.severity,true],[a.host||"—",false],[a.status,true],[a.created_at.slice(5,10)+" "+fmt(a.created_at),false]]){const cell=el("td");if(badge)cell.append(el("span",value,"badge-tag "+value));else cell.textContent=value;row.append(cell);}body.append(row);}
 $("recent-empty").hidden=d.recent.length>0;$("recent-empty").textContent="No alerts in this time range.";
 $("connections").textContent="Backend online · Database connected";$("last").textContent="Updated "+new Date(d.end).toISOString().slice(11,19)+" UTC";
}
function schedule(){clearTimeout(timer);const s=Number($("interval").value);if(s)timer=setTimeout(load,s*1000);}
async function load(){
 if(inFlight)return;inFlight=true;clearTimeout(timer);const h=$("hours").value;
 $("overview").setAttribute("aria-busy","true");$("refresh").disabled=true;
 try{const r=await fetch("/dashboard/data/overview?hours="+h,{cache:"no-store",signal:AbortSignal.timeout(12000)});
 if(r.status===401){location.assign("/dashboard/login");return;}if(!r.ok)throw Error();
 const d=await r.json();render(d);previous=d;notice("");
 }catch{notice("Overview refresh failed. "+(previous?"Showing the last successful "+previous.hours+"-hour view. ":"")+"Select Refresh to retry.");$("connections").textContent="Connectivity unverified";$("activity-empty").textContent=previous?"":"Activity unavailable";if(!previous)$("recent-empty").textContent="Alert queue unavailable.";}
 finally{inFlight=false;$("refresh").disabled=false;$("overview").setAttribute("aria-busy","false");if($("hours").value!==h)load();else schedule();}
}
$("refresh").addEventListener("click",load);$("hours").addEventListener("change",load);$("interval").addEventListener("change",schedule);
document.addEventListener("chart-theme",()=>{if(previous)charts(previous);});load();