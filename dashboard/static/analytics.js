"use strict";
let busy=false, lastData, trendChart, ringChart, ruleChart;
const hues={critical:"#e688a1",high:"#f2a377",medium:"#e2c374",low:"#88bde3"};
const palette=["#6ed8c4","#efb27e","#bca8e8","#8ebde7","#e688a1","#e2c374"];
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const fmt=d=>new Date(d).toLocaleTimeString("en-GB",{timeZone:"UTC",hour:"2-digit",minute:"2-digit"});
function ranks(id,values,empty){const root=$(id);root.replaceChildren();const entries=Object.entries(values||{});
 if(!entries.length){root.append(el("p",empty,"empty"));return;}
 const max=Math.max(...entries.map(x=>x[1]));
 for(const [label,count] of entries){const r=el("div",undefined,"rank"),track=el("div",undefined,"track"),bar=el("i");bar.style.width=(100*count/max)+"%";track.append(bar);r.append(el("span",label),track,el("b",count));root.append(r);}}
function charts(d){
 const css=getComputedStyle(document.documentElement),soft=css.getPropertyValue("--soft"),grid=css.getPropertyValue("--line");
 Chart.defaults.font.family="Barlow, sans-serif";
 const start=Date.parse(d.start),span=Date.parse(d.end)-start;
 const labels=d.event_series.map((_,i)=>{const at=new Date(start+span*i/24);return d.hours>24?at.toISOString().slice(5,10)+" "+fmt(at):fmt(at);});
 for(const chart of [trendChart,ringChart,ruleChart])if(chart)chart.destroy();
 trendChart=new Chart($("timeline"),{type:"line",data:{labels,datasets:[
  {label:"Events",data:d.event_series,borderColor:"#6ed8c4",backgroundColor:"rgba(82,177,160,.13)",fill:true},
  {label:"Alerts",data:d.alert_series,borderColor:"#efb27e",borderDash:[5,3]}]},options:{
  responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:"index",intersect:false},
  elements:{point:{radius:0,hoverRadius:4},line:{borderWidth:2,tension:.15}},plugins:{legend:{display:false}},
  scales:{x:{ticks:{color:soft,maxTicksLimit:6,maxRotation:0},grid:{display:false}},y:{beginAtZero:true,ticks:{color:soft,precision:0,maxTicksLimit:5},grid:{color:grid}}}}});
 $("timeline-empty").hidden=!!(d.events+d.alerts);$("timeline-empty").textContent="No activity in this time range.";
 const keys=Object.keys(hues);
 ringChart=new Chart($("severity"),{type:"doughnut",data:{labels:d.alerts?keys:["No alerts"],datasets:[{data:d.alerts?keys.map(k=>d.severity[k]||0):[1],backgroundColor:d.alerts?Object.values(hues):[grid],borderWidth:0,spacing:d.alerts?2:0}]},options:{cutout:"80%",responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{display:false},tooltip:{enabled:!!d.alerts}}}});
 const key=$("severity-key");key.replaceChildren();for(const k of keys){const row=el("div"),dot=el("i",undefined,"dot");dot.style.color=hues[k];row.append(dot,el("span",k[0].toUpperCase()+k.slice(1)),el("b",d.severity[k]||0));key.append(row);}
 const codes=Object.keys(d.rule_series||{});
 ruleChart=new Chart($("rules-chart"),{type:"line",data:{labels,datasets:codes.map((code,i)=>({
  label:code,data:d.rule_series[code],borderColor:palette[i%palette.length],backgroundColor:"transparent",
  borderWidth:2,tension:.2,pointRadius:0}))},options:{responsive:true,maintainAspectRatio:false,animation:false,
  interaction:{mode:"index",intersect:false},plugins:{legend:{position:"bottom",labels:{color:soft,boxWidth:10,usePointStyle:true}}},
  scales:{x:{ticks:{color:soft,maxTicksLimit:6},grid:{display:false}},y:{beginAtZero:true,ticks:{color:soft,precision:0},grid:{color:grid}}}}});
 $("rules-empty").hidden=codes.length>0;
}
function render(d){
 for(const node of document.querySelectorAll("[data-value]")){const k=node.dataset.value;
  node.textContent=(k==="rules"?d.active_rules||0:d[k]||0).toLocaleString();}
 charts(d);ranks("by-type",d.types,"No event types in this range.");ranks("by-user",d.usernames,"No account activity.");
 ranks("by-source",d.sources,"No source addresses.");ranks("by-host",d.hosts,"No monitored hosts.");
 const states=$("states");states.replaceChildren();for(const [k,v] of Object.entries(d.states||{})){
  const a=el("a");a.href="/dashboard/alerts?status="+k;a.append(el("b",v),document.createTextNode(k));states.append(a);}
 if(!states.childNodes.length)states.append(el("span","No alerts in this range.","muted"));
 $("last").textContent="Updated "+new Date(d.end).toISOString().slice(11,19)+" UTC";
}
async function load(){
 if(busy)return;busy=true;clearTimeout(window.csAnalyticsTimer);$("refresh").disabled=true;
 try{const r=await fetch("/dashboard/data/analytics?hours="+$("hours").value,{cache:"no-store",signal:AbortSignal.timeout(12000)});
  if(r.status===401){location.assign("/dashboard/login");return;}if(!r.ok)throw Error();
  const d=await r.json();render(d);lastData=d;notice("");
 }catch{notice("Analytics refresh failed."+(lastData?" Showing the last successful view.":""));}
 finally{busy=false;$("refresh").disabled=false;$("analytics").setAttribute("aria-busy","false");window.csAnalyticsTimer=setTimeout(load,60000);}
}
$("refresh").addEventListener("click",load);$("hours").addEventListener("change",load);
document.addEventListener("chart-theme",()=>{if(lastData)charts(lastData);});load();
