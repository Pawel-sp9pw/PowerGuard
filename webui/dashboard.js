"use strict";
const $=id=>document.getElementById(id);
const defs=[
["input.voltage","Napięcie wejściowe","V",1,"Zasilanie sieciowe"],
["output.voltage","Napięcie wyjściowe","V",1,"Wyjście UPS"],
["ups.load","Obciążenie","%",0,"Procent obciążenia UPS"],
["battery.voltage","Napięcie akumulatora","V",1,"Odczyt urządzenia"],
["input.frequency","Częstotliwość","Hz",1,"Zasilanie wejściowe"],
["ups.temperature","Temperatura","°C",1,"Jeśli dostępny jest czujnik"],
["battery.charge","Naładowanie","%",0,"Tylko pomiar raportowany"],
["battery.runtime","Czas podtrzymania","min",1,"Szacunek raportowany przez UPS"]
];
const labels={online:"Zasilanie sieciowe",battery:"Praca na akumulatorze",unknown:"Stan nieznany"};
const sources={usb:"USB",nut:"NUT",simulator:"Symulator",remote:"Zdalny UPS",client:"Klient"};
let hours=24, historyData=null, historyBusy=false, historyAgain=false, statusBusy=false, status=null;
function value(values,key){
 const v=values||{}; let raw=v[key];
 if(raw==null&&key==="battery.voltage")raw=v["battery.voltage.reported"];
 if(raw==null&&key==="ups.temperature")raw=v["ups.temperature.reported"];
 if(raw==null||String(raw).trim()==="")return null;
 let n=Number(raw);if(!Number.isFinite(n))return null;
 if(key==="ups.temperature"&&n===0&&v["ups.temperature"]==null)return null;
 if(key==="battery.runtime")n/=60;
 return n;
}
function fmt(n,d=1){return n==null?"—":new Intl.NumberFormat("pl-PL",{minimumFractionDigits:d,maximumFractionDigits:d}).format(n)}
function date(ts){return ts?new Date(ts*1000).toLocaleString("pl-PL"):"—"}
function create(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function showMetrics(values){
 const root=$("metrics");root.replaceChildren();
 for(const [key,name,unit,digits,note] of defs){
  const n=value(values,key);const card=create("article","metric-card");card.append(create("div","metric-name",name));
  const num=create("div","metric-value",fmt(n,digits));if(n!==null)num.append(create("span",""," "+unit));card.append(num,create("div","metric-note",n===null?"Brak wiarygodnego odczytu":note));
  if(key==="ups.load"&&n!==null){const meter=create("div","meter"),fill=create("i");fill.style.width=Math.max(0,Math.min(100,n))+"%";meter.append(fill);card.append(meter)}
  root.append(card);
 }
}
function showStatus(s,offline=false){
 if(status&&status.state!==s.state&&["battery","unknown","online"].includes(s.state)){
   if("Notification" in window&&Notification.permission==="granted"&&s.source!=="simulator"){
     try{new Notification("PowerGuard",{body:labels[s.state]||labels.unknown})}catch(e){}
   }
 }
 status=s;const state=Object.hasOwn(labels,s.state)?s.state:"unknown";document.querySelector(".status-card").dataset.state=state;
 $("state").textContent=labels[state];$("symbol").textContent=state==="online"?"✓":state==="battery"?"⚡":"?";
 $("state-note").textContent=offline?"Nie można połączyć się z PowerGuard.":s.source==="simulator"?"Tryb symulacji — nie jest to pomiar sprzętu.":state==="online"?"UPS raportuje pracę z sieci.":state==="battery"?"UPS raportuje zanik zasilania sieciowego.":"Brak potwierdzonego stanu zasilania.";
 $("source").textContent=sources[s.source]||"—";$("last").textContent=date(s.timestamp);
 const warning=$("warning");warning.hidden=!(offline||s.error||state==="unknown"||s.source==="simulator");warning.textContent=offline?"Brak połączenia z serwerem. Wartości bieżące są niedostępne.":s.error?"Komunikacja z UPS: "+s.error:s.source==="simulator"?"Dane symulowane — nie są pomiarami UPS.":"Nie można potwierdzić stanu UPS.";
 const v=offline?{}:s.values||{};showMetrics(v);
 const details=$("details");details.replaceChildren();
 for(const [k,val] of [["Źródło",sources[s.source]],["USB VID:PID",v["usb.id"]],["Protokół",v["usb.protocol"]],["Flagi UPS",v["ups.status"]],["Bity MegaTec",v["megatec.status_bits"]],["Ostatni odczyt",date(s.timestamp)]]){
 details.append(create("dt","",k),create("dd","",val||"—"));
 }
 if(s.forwarding){details.append(create("dt","","Serwer centralny"),create("dd","",s.forwarding.ok?"Połączony":s.forwarding.error||"Brak kontaktu"))}
 $("raw").textContent=JSON.stringify(s,null,2);if(s.version)$("version").textContent="v"+s.version;
}
async function get(path){const r=await fetch(path,{cache:"no-store",signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error("HTTP "+r.status);return r.json()}
async function refreshStatus(){if(statusBusy)return;statusBusy=true;try{showStatus(await get("/api/v1/status"))}catch(e){showStatus({state:"unknown",timestamp:0},true)}finally{statusBusy=false}}
function svg(tag,attrs={},text){const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!=null)e.textContent=text;return e}
function draw(){
 const key=$("metric").value,def=defs.find(d=>d[0]===key), data=historyData?.metrics?.[key],chart=$("chart");chart.replaceChildren();
 for(const k of ["min","avg","max"])$(k).textContent=data?.count?fmt(data[k],def[3])+" "+def[2]:"—";
 $("count").textContent=data?.count?fmt(data.count,0):"0";
 if(!data?.points?.length){chart.textContent="Brak pomiarów tego parametru w wybranym okresie.";return}
 const W=900,H=245,L=65,R=20,T=14,B=35;
 let lo=data.min,hi=data.max;const pad=Math.max((hi-lo)*.12,def[3]===0?1:.2);lo-=pad;hi+=pad;
 const start=historyData.start,end=historyData.end;const x=t=>L+(t-start)/Math.max(1,end-start)*(W-L-R),y=n=>T+(hi-n)/(hi-lo)*(H-T-B);
 const s=svg("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":def[1]+" — "+fmt(data.min,def[3])+" do "+fmt(data.max,def[3])+" "+def[2]});
 for(let i=0;i<5;i++){const n=hi-(hi-lo)*i/4,Y=y(n);s.append(svg("line",{x1:L,x2:W-R,y1:Y,y2:Y,class:"gridline"}),svg("text",{x:L-8,y:Y+4,"text-anchor":"end"},fmt(n,def[3])))}
 for(let i=0;i<5;i++){let t=start+(end-start)*i/4,X=x(t);s.append(svg("text",{x:X,y:H-10,"text-anchor":i===0?"start":i===4?"end":"middle"},new Date(t*1000).toLocaleString("pl-PL",hours<=24?{hour:"2-digit",minute:"2-digit"}:{day:"2-digit",month:"2-digit"})))}
 let d="",last=null;for(const p of data.points){const X=x(p.t),Y=y(p.avg);if(last===null||p.t-last>historyData.bucket*1.5)d+=" M "+X+" "+Y;else d+=" L "+X+" "+Y;last=p.t;if(p.min!==p.max)s.append(svg("line",{x1:X,x2:X,y1:y(p.min),y2:y(p.max),stroke:"var(--accent)","stroke-opacity":.28}));}
 s.append(svg("path",{d,class:"trace"}));if(data.points.length===1){const p=data.points[0];s.append(svg("circle",{cx:x(p.t),cy:y(p.avg),r:3,class:"point"}))}chart.append(s);
 $("chart-note").textContent="Średnie w przedziałach "+historyData.bucket+" s; pionowe odcinki pokazują minimum i maksimum. Luki oznaczają brak danych.";
}
function showEvents(){
 const body=$("event-body");body.replaceChildren();
 for(const e of (historyData?.events||[])){
 const tr=create("tr");tr.append(create("td","",date(e.t)),create("td","event-"+e.state,labels[e.state]||labels.unknown),create("td","",sources[e.source]||"—"));body.append(tr)
 }
 $("events-note").textContent=body.children.length?(historyData.events_truncated?"Wyświetlono maksymalnie 200 ostatnich przejść.":"Zdarzenia wynikają z kolejnych próbek, a nie z osobnego rejestratora awarii."):"Brak wykrytych przejść stanów w tym okresie.";
}
async function refreshHistory(){
 if(historyBusy){historyAgain=true;return}historyBusy=true;const requested=hours;
 try{const data=await get("/api/v1/summary?hours="+requested);if(hours===requested){historyData=data;draw();showEvents()}}
 catch(e){if(hours===requested){historyData=null;draw();showEvents();$("chart-note").textContent="Nie udało się pobrać historii."}}
 finally{historyBusy=false;if(historyAgain){historyAgain=false;refreshHistory()}}
}
for(const [key,name] of defs){const o=create("option","",name);o.value=key;$("metric").append(o)}
$("metric").addEventListener("change",draw);
$("ranges").addEventListener("click",e=>{const b=e.target.closest("button[data-hours]");if(!b)return;hours=Number(b.dataset.hours);for(const btn of $("ranges").querySelectorAll("button"))btn.classList.toggle("selected",btn===b);historyData=null;$("chart-note").textContent="Pobieranie danych…";draw();showEvents();refreshHistory()});
$("export").addEventListener("click",()=>{window.location.href="/api/v1/export.csv?hours="+hours});
$("refresh").addEventListener("click",()=>{refreshStatus();refreshHistory()});
$("theme").addEventListener("click",()=>{const t=document.documentElement.dataset.theme==="dark"?"light":"dark";document.documentElement.dataset.theme=t;try{localStorage.setItem("pg-theme",t)}catch(e){}});
try{document.documentElement.dataset.theme=localStorage.getItem("pg-theme")||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light")}catch(e){}
for(const link of document.querySelectorAll(".nav"))link.addEventListener("click",()=>{for(const l of document.querySelectorAll(".nav"))l.classList.toggle("active",l===link)});
async function downloadPairingJSON(id){
 try{const r=await fetch("/downloads/pairing.json?id="+encodeURIComponent(id),{cache:"no-store"});if(!r.ok)throw Error("HTTP "+r.status);const data=await r.json();const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="pair-"+id+".json";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);$("client-message").textContent="Plik parowania gotowy. Otwórz konfigurator z menu Start."}catch(e){$("client-message").textContent="Błąd pobierania: "+e.message}
}
let pairingRequest=0;
async function fetchPairing(id,save=true){
 const request=++pairingRequest;
 const panel=$("script-fallback");
 panel.hidden=true;$("script-text").value="";
 $("client-message").textContent="Pobieranie konfiguratora…";
 try{
  const response=await fetch("/downloads/connect-client.ps1?id="+encodeURIComponent(id),{cache:"no-store",credentials:"same-origin",signal:AbortSignal.timeout(10000)});
  if(!response.ok)throw Error("HTTP "+response.status);
  const bytes=await response.arrayBuffer();
  const script=new TextDecoder("utf-8").decode(bytes);
  if(!script.startsWith("# PowerGuard client pairing."))throw Error("Serwer nie zwrócił konfiguratora");
  if(request!==pairingRequest)return;
  $("script-text").value=script;panel.hidden=false;
  $("script-filename").textContent="connect-"+id+".ps1";
  $("client-message").textContent="Konfigurator gotowy. Jeżeli przeglądarka blokuje pobieranie, skopiuj kod poniżej.";
  if(save){
   const url=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
   const link=document.createElement("a");link.href=url;link.download="connect-"+id+".ps1";document.body.append(link);link.click();link.remove();
   setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
 }catch(e){if(request===pairingRequest)$("client-message").textContent="Nie udało się pobrać konfiguratora: "+e.message+". Sprawdź HTTPS i zalogowanie do panelu."}
}
async function refreshDevices(){
 try{
  const result=await get("/api/v1/devices");
  $("devices").hidden=!result.central;
  $("clients-nav").hidden=!result.central;
  $("discharge-nav").hidden=!result.central;$("discharge").hidden=!result.central;
  if(result.central)refreshDischarge();
  $("plan-nav").hidden=!result.central;$("plan").hidden=!result.central;
  if(result.central){const select=$("policy-client"),old=select.value;const ids=result.devices.map(d=>d.id);if(JSON.stringify(ids)!==JSON.stringify(Array.from(select.options,o=>o.value))){select.replaceChildren();for(const id of ids){const o=create("option","",id);o.value=id;select.append(o)}if(ids.includes(old))select.value=old;}refreshPlan();}
  if(!result.central)return;
  const body=$("device-body");body.replaceChildren();
  for(const d of result.devices){
   const tr=create("tr");tr.append(create("td","",d.id+(d.reference?" (referencyjny)":"")),create("td","",d.role==="ups"?"UPS":"Klient"),create("td",d.connected?"event-online":"event-unknown",d.connected?"Online":"Brak kontaktu"),create("td","",d.role==="ups"?(labels[d.state]||labels.unknown):"Nie mierzono"),create("td","",date(d.last_seen)));const actions=create("td","client-actions");const download=create("a","","Konfigurator");download.href="/downloads/connect-client.ps1?id="+encodeURIComponent(d.id);download.download="";download.addEventListener("click",e=>{e.preventDefault();fetchPairing(d.id)});const rotate=create("button","","Nowy token"),remove=create("button","","Usuń");rotate.type=remove.type="button";rotate.addEventListener("click",()=>manageClient("rotate",d.id));remove.addEventListener("click",()=>manageClient("remove",d.id));const jsonLink=create("button","","Parowanie GUI");jsonLink.type="button";jsonLink.addEventListener("click",()=>downloadPairingJSON(d.id));actions.append(jsonLink,download,rotate,remove);tr.append(actions);body.append(tr)
  }
 }catch(e){if(!$("devices").hidden){$("device-body").replaceChildren();const tr=create("tr");const td=create("td","","Brak aktualnych danych o klientach");td.colSpan=6;tr.append(td);$("device-body").append(tr)}}
}
let managing=false;
async function manageClient(action,id,role){
 if(managing)return;
 if(action!=="add"&&!confirm((action==="remove"?"Usunąć klienta ":"Unieważnić dotychczasowy token klienta ")+id+"?"))return;
 managing=true;$("client-message").textContent="Zapisywanie…";
 try{
  const response=await fetch("/api/v1/manage",{method:"POST",headers:{"Content-Type":"application/json","X-PowerGuard-Admin":"1"},body:JSON.stringify({action,id,role})});
  if(!response.ok)throw Error("HTTP "+response.status);
  const result=await response.json();
  $("client-message").textContent=action==="remove"?"Klient usunięty. Historia pozostaje.":"Konfiguracja zapisana.";
  $("pairing-result").hidden=!result.token;$("new-token").value=result.token||"";
  if(result.token){$("pairing-link").href="/downloads/connect-client.ps1?id="+encodeURIComponent(result.id);$("pairing-link").dataset.id=result.id}
  if(action==="add")$("client-form").reset();
  await refreshDevices();
 }catch(e){$("client-message").textContent="Nie udało się zmienić konfiguracji: "+e.message}
 finally{managing=false}
}
$("pairing-link").addEventListener("click",e=>{e.preventDefault();fetchPairing($("pairing-link").dataset.id)});
$("copy-script").addEventListener("click",async()=>{const field=$("script-text");try{await navigator.clipboard.writeText(field.value);$("client-message").textContent="Kod skopiowany."}catch(e){field.focus();field.select();$("client-message").textContent="Naciśnij Ctrl+C, aby skopiować kod."}});
$("hide-script").addEventListener("click",()=>{pairingRequest++;$("script-text").value="";$("script-fallback").hidden=true});
$("client-form").addEventListener("submit",e=>{e.preventDefault();manageClient("add",$("client-id").value,$("client-role").value)});
$("copy-token").addEventListener("click",async()=>{try{await navigator.clipboard.writeText($("new-token").value)}catch(e){$("new-token").select();$("client-message").textContent="Skopiuj zaznaczony token ręcznie."}});
$("hide-token").addEventListener("click",()=>{$("new-token").value="";$("pairing-result").hidden=true});
get("/api/v1/devices").then(d=>{if(d.central)return get("/api/v1/certificate")}).then(c=>{if(c)$("cert-hash").textContent="SHA-256 certyfikatu (plik PEM): "+c.sha256}).catch(()=>{});
let planData=null;
const phases={idle:"Gotowy",waiting:"Odliczanie",due:"Termin wyłączenia (symulacja)",unconfigured:"Brak planu"};
async function adminPost(path,data){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-PowerGuard-Admin":"1"},body:JSON.stringify(data)});if(!r.ok)throw Error("HTTP "+r.status);return r.json()}
async function refreshPlan(){
 try{
  planData=await get("/api/v1/policies");
  $("incident-status").textContent=planData.incident?"Zanik zasilania od "+date(planData.incident)+" · "+planData.elapsed+" s · DRY-RUN":"Brak aktywnego incydentu · DRY-RUN";
  const body=$("policy-body");body.replaceChildren();
  for(const p of planData.clients){const tr=create("tr");for(const v of [p.id,p.configured?p.stage:"—",p.configured?p.delay+" s":"—",p.reserve?p.reserve+" s":"Nieznana",phases[p.phase]+(p.remaining===null?"":" · "+p.remaining+" s"),p.agent_phase?phases[p.agent_phase]:"Brak"])tr.append(create("td","",String(v)));body.append(tr)}
  $("policy-warnings").textContent=planData.warnings.join(" · ");
 }catch(e){$("incident-status").textContent="Brak aktualnego planu"}
}
$("policy-client").addEventListener("change",()=>{const p=planData?.clients.find(p=>p.id===$("policy-client").value);if(p){for(const k of ["delay","reserve","duration","stage"])$("policy-"+k).value=p[k]}});
$("policy-form").addEventListener("submit",async e=>{e.preventDefault();try{const data={id:$("policy-client").value};for(const k of ["delay","reserve","duration","stage"])data[k]=Number($("policy-"+k).value);await adminPost("/api/v1/policies",data);$("policy-message").textContent="Zapisano plan symulacji.";refreshPlan()}catch(e){$("policy-message").textContent="Błąd: sprawdź rezerwę i czasy. "+e.message}});
async function refreshBattery(){try{const data=await get("/api/v1/battery-tests");const body=$("battery-body");body.replaceChildren();for(const t of data.tests){const tr=create("tr");tr.append(create("td","",date(t.ts)),create("td","",({pass:"Zaliczony",fail:"Nieudany",aborted:"Przerwany",observation:"Obserwacja"})[t.result]),create("td","",t.note));body.append(tr)}}catch(e){}}
$("battery-form").addEventListener("submit",async e=>{e.preventDefault();try{await adminPost("/api/v1/battery-tests",{result:$("battery-result").value,note:$("battery-note").value});$("battery-note").value="";$("battery-message").textContent="Zapisano wynik.";refreshBattery()}catch(e){$("battery-message").textContent=e.message}});
get("/api/v1/devices").then(d=>{if(d.central)refreshBattery()}).catch(()=>{});
$("notify").addEventListener("click",async()=>{if(!("Notification" in window)){$("notification-status").textContent="Powiadomienia niedostępne w tej przeglądarce.";return}try{const p=await Notification.requestPermission();$("notification-status").textContent=p==="granted"?"Powiadomienia włączone przy otwartym panelu.":"Nie przyznano uprawnień."}catch(e){$("notification-status").textContent="Powiadomienia wymagają zaufanego HTTPS."}});
$("check-updates").addEventListener("click",async()=>{try{const releases=await get("/api/v1/releases");$("update-status").textContent=releases.tag?"Najnowsze wydanie: "+releases.tag+" · Zainstalowana: "+(status?.version||"—")+(status?.central?" · Aktualizuj LXC jako administrator wg instrukcji.":" · Pobierz MSI z wydania."):"Nie znaleziono wydania.";if(releases.tag)$("release-link").href="https://github.com/Pawel-sp9pw/PowerGuard/releases/tag/"+encodeURIComponent(releases.tag)}catch(e){$("update-status").textContent="Nie udało się sprawdzić wydań: "+e.message}});
let dischargeData=null, selectedRun=null, dischargeBusy=false;
const dischargeReasons={no_transition:"Brak przejścia na baterię",telemetry_lost:"Utrata telemetrii",time_limit:"Limit czasu",manual_return:"Powrót sieci",battery_low:"Alarm niskiej baterii",voltage_limit:"Próg napięcia",invalid_reading:"Nieprawidłowy odczyt",cancelled:"Przerwany"};
function dischargeGraph(run){
 const root=$("discharge-chart");root.replaceChildren();
 if(!run?.points?.length){root.textContent="Oczekiwanie na próbki pracy bateryjnej.";return}
 const W=900,H=220,L=60,R=20,T=16,B=35,pts=run.points;
 let lo=Math.min(...pts.map(p=>p.voltage)),hi=Math.max(...pts.map(p=>p.voltage));
 const pad=Math.max(.15,(hi-lo)*.12);lo-=pad;hi+=pad;
 const t0=run.start,end=Math.max(t0+15,pts[pts.length-1].ts);
 const x=t=>L+(t-t0)/(end-t0)*(W-L-R),y=v=>T+(hi-v)/(hi-lo)*(H-T-B);
 const s=svg("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":"Napięcie akumulatora podczas testu"});
 for(let i=0;i<5;i++){const v=hi-(hi-lo)*i/4,Y=y(v);s.append(svg("line",{x1:L,x2:W-R,y1:Y,y2:Y,class:"gridline"}),svg("text",{x:L-6,y:Y+4,"text-anchor":"end"},fmt(v,1)+" V"));const t=t0+(end-t0)*i/4;s.append(svg("text",{x:x(t),y:H-10,"text-anchor":"middle"},Math.round(t-t0)+" s"))}
 let path="",last=null;for(const p of pts){path+=(last===null||p.ts-last>15?" M ":" L ")+x(p.ts)+" "+y(p.voltage);last=p.ts;}
 s.append(svg("path",{d:path,class:"trace"}));if(pts.length===1)s.append(svg("circle",{cx:x(pts[0].ts),cy:y(pts[0].voltage),r:3,class:"point"}));root.append(s);
}
function displayDischarge(run){
 $("discharge-seconds").textContent=run?.measured_seconds!=null?run.measured_seconds+" s":"—";
 $("discharge-min").textContent=run?.min_voltage!=null?fmt(run.min_voltage,1)+" V":"—";
 $("discharge-load").textContent=run?.mean_load!=null?fmt(run.mean_load,1)+" %":"—";
 $("discharge-sag").textContent=run?.voltage_sag!=null?fmt(run.voltage_sag,1)+" V":"—";
 $("discharge-estimate").textContent=run?.relative_runtime_pct!=null?"Względny czas do tego samego progu: "+fmt(run.relative_runtime_pct,1)+"% bazowego testu #"+run.baseline_id+". Historyczny szacunek czasu do progu: "+run.estimated_to_endpoint_seconds+" s, tylko przy porównywalnym obciążeniu.":"Brak wystarczających porównywalnych prób do prognozy i oceny degradacji.";
 dischargeGraph(run)
}
async function refreshDischarge(){
 if(dischargeBusy)return;dischargeBusy=true;
 try{
  dischargeData=await get("/api/v1/discharge");
  const select=$("discharge-client"),ids=dischargeData.ups,old=select.value;
  if(JSON.stringify(ids)!==JSON.stringify(Array.from(select.options,o=>o.value))){select.replaceChildren();for(const id of ids){const o=create("option","",id);o.value=id;select.append(o)}if(ids.includes(old))select.value=old}
  const active=dischargeData.runs.find(r=>r.finish===null);
  const el=$("discharge-state");el.className=active?.phase==="restore"?"notice":"notice neutral";
  el.textContent=!active?"Brak aktywnego testu.":active.phase==="armed"?"Uzbrojono: przełącz UPS na baterię bezpiecznie, zachowując uziemienie. Oczekiwanie maks. 120 s.":active.phase==="restore"?"PRZYWRÓĆ ZASILANIE SIECIOWE TERAZ — "+(dischargeReasons[active.reason]||"przerwij test")+". Panel nie może przełączyć UPS.":"Praca na baterii — pozostało do limitu: "+Math.max(0,active.target-(dischargeData.now-active.start))+" s. Nadzoruj sprzęt.";
  $("discharge-cancel").hidden=!active;$("discharge-form").querySelector("button").disabled=!!active;
  displayDischarge(active||dischargeData.runs.find(r=>r.id===selectedRun)||dischargeData.runs[0]);
  const body=$("discharge-history");body.replaceChildren();
  for(const r of dischargeData.runs){const tr=create("tr");for(const v of [date(r.created)+" / "+r.node,r.finish===null?"W toku":(dischargeReasons[r.reason]||r.phase)+(r.invalid?" (nieważny)":""),r.measured_seconds===null?"—":r.measured_seconds+" s",r.mean_load===null?"—":fmt(r.mean_load,1)+"%",r.min_voltage===null?"—":fmt(r.min_voltage,1)+" V",r.relative_runtime_pct===null?"—":fmt(r.relative_runtime_pct,1)+"%"]){tr.append(create("td","",String(v)))}const td=create("td"),b=create("button","","Wykres");b.type="button";b.addEventListener("click",()=>{selectedRun=r.id;if(!active)displayDischarge(r)});td.append(b);tr.append(td);body.append(tr)}
 }catch(e){$("discharge-state").textContent="Brak aktualnych danych testu. Jeśli UPS pracuje na baterii, przywróć sieć."; $("discharge-state").className="notice"}
 finally{dischargeBusy=false}
}
$("discharge-form").addEventListener("submit",async e=>{e.preventDefault();const raw=$("discharge-cutoff").value;try{await adminPost("/api/v1/discharge",{action:"arm",id:$("discharge-client").value,target:Number($("discharge-target").value),cutoff:raw===""?null:Number(raw)});$("discharge-message").textContent="Pomiar uzbrojony."; $("discharge-confirm").checked=false;refreshDischarge()}catch(e){$("discharge-message").textContent="Nie można uzbroić: sprawdź stan sieci, aktualność pomiaru, obciążenie i próg. "+e.message}});
$("discharge-cancel").addEventListener("click",async()=>{const r=dischargeData?.runs.find(r=>r.finish===null);if(!r)return;try{await adminPost("/api/v1/discharge",{action:"cancel",run_id:r.id});refreshDischarge()}catch(e){$("discharge-message").textContent="Przywróć zasilanie ręcznie. "+e.message}});
showMetrics({});refreshStatus();refreshHistory();refreshDevices();setInterval(refreshStatus,5000);setInterval(refreshDevices,5000);setInterval(refreshHistory,30000);
