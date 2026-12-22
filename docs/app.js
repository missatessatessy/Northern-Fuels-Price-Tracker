const DATA_URL = "data.json";
let trackerData = null;
const money = n => new Intl.NumberFormat("en-GB",{style:"currency",currency:"GBP"}).format(n);
const pencePerLitre = p => p.volume_litres > 0 ? p.price / p.volume_litres * 100 : null;
const pence = n => n == null ? "—" : n.toFixed(2) + "p/L";
const dateTime = s => s ? new Date(s).toLocaleString("en-GB",{dateStyle:"medium",timeStyle:"short"}) : "Not yet checked";
const shortDate = s => new Date(s).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"2-digit"});
const esc = s => String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function start(){try{const [response,competitorResponse]=await Promise.all([fetch(DATA_URL+"?v="+Date.now(),{cache:"no-store"}),fetch("competitors.json?v="+Date.now(),{cache:"no-store"})]);if(!response.ok)throw new Error("No price history file found");trackerData=await response.json();if(competitorResponse.ok)trackerData.competitors=await competitorResponse.json();render();}catch(e){document.getElementById("status-title").textContent="No data available";document.getElementById("last-checked").textContent="The tracker has not completed its first check.";document.getElementById("status-dot").classList.add("bad");document.getElementById("products").innerHTML='<div class="empty-state">The first automatic price check has not completed yet. Once configured, products will appear here.</div>';}}
function render(){const current=trackerData.current||{},allProducts=current.products||[],trackedVolumes=[250,500,900,1000],products=trackedVolumes.map(v=>allProducts.find(p=>Number(p.volume_litres)===v)).filter(Boolean),trackedIds=new Set(products.map(p=>p.id)),checked=current.checked_at,age=checked?Date.now()-new Date(checked).getTime():Infinity;renderRangeTracker();renderCompetitors();document.getElementById("status-title").textContent=age<36*3600000?"Monitoring active":"Last check may be overdue";document.getElementById("last-checked").textContent="Last successful check: "+dateTime(checked);document.getElementById("status-dot").classList.add(age<36*3600000?"ok":"bad");document.getElementById("product-count").textContent=products.length;document.getElementById("drop-count").textContent=products.filter(p=>p.change==="down").length;document.getElementById("low-count").textContent=products.filter(p=>p.is_record_low).length;const grid=document.getElementById("products");if(!products.length){grid.innerHTML='<div class="empty-state">No matching package sizes were found in the latest check.</div>';return;}grid.innerHTML=products.map(p=>{const flags=[];if(p.change==="down")flags.push('<span class="pill drop">↓ '+money(Math.abs(p.change_amount))+' lower</span>');if(p.is_record_low)flags.push('<span class="pill low">✦ New record low</span>');if(!flags.length)flags.push('<span class="pill neutral">No reduction</span>');const previous=p.previous_price!=null?'Previous: '+money(p.previous_price):"Baseline price";const unitPrice=pencePerLitre(p);return '<article class="product-card '+(p.change==="down"?"flag-drop":"")+'"><h3>'+esc(p.name)+'</h3><div class="price-line"><span class="price">'+money(p.price)+'</span><span class="unit">'+esc(p.unit||"")+'</span></div><div class="unit-price">'+pence(unitPrice)+'</div><div class="product-meta"><span>'+previous+'</span><span class="'+(p.change==="down"?"change-value":"")+'">'+flags.join(" ")+'</span></div><div class="product-meta"><span>Lowest recorded: <b>'+money(p.lowest_price??p.price)+'</b></span><button class="text-button" data-product="'+esc(p.id)+'">View history</button></div></article>';}).join("");const sel=document.getElementById("product-select"),selected=sel.value;sel.innerHTML='<option value="">Select a product</option>'+products.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+'</option>').join("");if(products.some(p=>p.id===selected))sel.value=selected;else if(products.length)sel.value=products[0].id;sel.onchange=drawChart;document.getElementById("chart-mode").onchange=drawChart;grid.querySelectorAll("button[data-product]").forEach(b=>b.addEventListener("click",()=>{sel.value=b.dataset.product;drawChart();document.querySelector(".history-section").scrollIntoView({behavior:"smooth"});}));renderChanges();drawChart();}
function renderChanges(){const trackedIds=new Set([250,500,900,1000].map(v=>"heating-oil-"+v+"l"));const changes=(trackerData.changes||[]).filter(c=>trackedIds.has(c.id)&&c.direction==="down").slice().reverse().slice(0,20),body=document.getElementById("changes-body");if(!changes.length){body.innerHTML='<tr><td colspan="5" class="muted">No price reductions recorded yet. Reductions will appear here automatically.</td></tr>';return;}body.innerHTML=changes.map(c=>'<tr><td>'+esc(c.name)+'</td><td>'+money(c.previous_price)+'</td><td>'+money(c.price)+'</td><td class="down">↓ '+money(c.previous_price-c.price)+'</td><td>'+dateTime(c.checked_at)+'</td></tr>').join("");}
function renderCompetitors(){
  const data=trackerData.competitors,body=document.getElementById("competitor-body"),notes=document.getElementById("competitor-notes");
  if(!data||!body)return;
  const suppliers=data.suppliers.filter(s=>s.name!=="Island Fuels");
  const island=data.suppliers.find(s=>s.name==="Island Fuels");
  body.innerHTML=data.comparison_quantities_litres.map(litres=>{
    const entries=suppliers.map(s=>({supplier:s,price:s.prices.find(p=>p.litres===litres)}));
    const available=entries.filter(e=>e.price);
    const cheapest=available.length?Math.min(...available.map(e=>e.price.total)):null;
    const cells=entries.map(e=>{
      if(!e.price)return '<td class="muted">—</td>';
      const total=e.price.total,rate=total/litres*100,isBest=Math.abs(total-cheapest)<0.005;
      return '<td class="'+(isBest?'competitor-best':'')+'"><strong>'+money(total)+'</strong><small>'+rate.toFixed(2)+'p/L'+(isBest?' · Lowest':'')+'</small></td>';
    }).join("");
    return '<tr><th scope="row">'+litres.toLocaleString("en-GB")+' L</th>'+cells+'<td class="muted">Pending</td></tr>';
  }).join("");
  notes.innerHTML='<p><strong>How to read this:</strong> all displayed totals include 5% VAT and delivery where quoted as included or free. The lowest available price for each order size is highlighted.</p>'+
    '<p><strong>Manx Petroleum:</strong> '+esc(suppliers[0].notes)+' Minimum delivery '+suppliers[0].minimum_delivery_litres+' L.</p>'+
    '<p><strong>Ellan Vannin Fuels:</strong> '+esc(suppliers[1].notes)+' Minimum delivery '+suppliers[1].minimum_delivery_litres+' L.</p>'+
    '<p><strong>Northern Fuels:</strong> '+esc(suppliers[2].notes)+'</p>'+
    '<p><strong>Island Fuels:</strong> '+esc(island.notes)+'</p>'+
    '<p class="competitor-caveat">Quotation dates differ, so this is a comparison of the information currently available rather than a simultaneous market snapshot. Prices may change; confirm the final delivered cost and terms before ordering.</p>';
}

function drawChart(){const id=document.getElementById("product-select").value,mode=document.getElementById("chart-mode").value,perLitre=mode==="litre",canvas=document.getElementById("price-chart"),empty=document.getElementById("chart-empty"),ctx=canvas.getContext("2d"),series=[];(trackerData.history||[]).forEach(s=>(s.products||[]).forEach(p=>{if(p.id===id){const value=perLitre?pencePerLitre(p):p.price;if(value!=null)series.push({date:s.checked_at,value});}}));const current=(trackerData.current?.products||[]).find(p=>p.id===id);if(current){const value=perLitre?pencePerLitre(current):current.price;if(value!=null&&(!series.length||series[series.length-1].value!==value))series.push({date:trackerData.current.checked_at,value});}const w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);if(!series.length){empty.style.display="grid";document.getElementById("range-label").textContent="—";document.getElementById("change-label").textContent="—";return;}empty.style.display="none";const vals=series.map(x=>x.value),min=Math.min(...vals),max=Math.max(...vals),pad={l:perLitre?54:48,r:16,t:18,b:32},lo=min===max?min*.98:min-(max-min)*.15,hi=min===max?max*1.02:max+(max-min)*.15,x=i=>pad.l+(series.length===1?.5:i/(series.length-1))*(w-pad.l-pad.r),y=v=>pad.t+(hi-v)/(hi-lo)*(h-pad.t-pad.b),format=v=>perLitre?pence(v):money(v);ctx.font="10px system-ui";ctx.fillStyle="#7e8e86";ctx.strokeStyle="#e8ede8";ctx.lineWidth=1;for(let i=0;i<4;i++){const v=lo+(hi-lo)*i/3,yy=y(v);ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.stroke();ctx.fillText(format(v),2,yy+3);}ctx.strokeStyle="#327455";ctx.lineWidth=2.5;ctx.beginPath();series.forEach((p,i)=>i?ctx.lineTo(x(i),y(p.value)):ctx.moveTo(x(i),y(p.value)));ctx.stroke();ctx.fillStyle="#327455";series.forEach((p,i)=>{ctx.beginPath();ctx.arc(x(i),y(p.value),3,0,Math.PI*2);ctx.fill();});ctx.fillStyle="#7e8e86";ctx.font="10px system-ui";ctx.fillText(shortDate(series[0].date),pad.l,h-7);if(series.length>1)ctx.fillText(shortDate(series[series.length-1].date),Math.max(pad.l,w-pad.r-75),h-7);document.getElementById("range-label").textContent=format(min)+" – "+format(max);const diff=series[series.length-1].value-series[0].value,pct=series[0].value?diff/series[0].value*100:0;document.getElementById("change-label").textContent=(diff>0?"+":"")+format(diff)+" ("+(pct>0?"+":"")+pct.toFixed(1)+"%)";}

function getPriceRange(snapshot){const products=(snapshot?.products||[]).filter(p=>Number(p.volume_litres)>0&&Number(p.price)>=0).map(p=>({rate:p.price/p.volume_litres*100,volume:Number(p.volume_litres)})).filter(p=>Number.isFinite(p.rate));if(!products.length)return null;return{min:products.reduce((a,b)=>b.rate<a.rate?b:a),max:products.reduce((a,b)=>b.rate>a.rate?b:a)};}
function renderRangeTracker(){const current=trackerData.current||{},range=getPriceRange(current);if(!range)return;document.getElementById("overall-min").textContent=pence(range.min.rate);document.getElementById("overall-min-volume").textContent="Best rate: "+range.min.volume.toLocaleString("en-GB")+" L package";document.getElementById("overall-max").textContent=pence(range.max.rate);document.getElementById("overall-max-volume").textContent="Highest rate: "+range.max.volume.toLocaleString("en-GB")+" L package";document.getElementById("overall-spread").textContent=pence(range.max.rate-range.min.rate);document.getElementById("range-updated").textContent="Updated "+dateTime(current.checked_at);drawRangeChart();}
function drawRangeChart(){
  const canvas=document.getElementById("range-chart");
  const empty=document.getElementById("range-chart-empty");
  const count=document.getElementById("range-history-count");
  const snapshots=[...(trackerData.history||[]),trackerData.current||{}]
    .filter((s,i,a)=>s.checked_at&&a.findIndex(x=>x.checked_at===s.checked_at)===i)
    .sort((a,b)=>new Date(a.checked_at)-new Date(b.checked_at));
  const points=snapshots.map(s=>({date:s.checked_at,range:getPriceRange(s)})).filter(p=>p.range);
  count.textContent=points.length+" recorded checks";
  const w=Math.max(320,Math.round(canvas.getBoundingClientRect().width));
  const h=Math.max(180,Math.round(canvas.getBoundingClientRect().height));
  const dpr=Math.max(1,window.devicePixelRatio||1);
  canvas.width=Math.round(w*dpr); canvas.height=Math.round(h*dpr);
  const ctx=canvas.getContext("2d");
  if(!ctx){empty.style.display="grid";empty.textContent="Your browser could not initialise the chart.";return;}
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  if(!points.length){
    empty.style.display="grid";
    empty.textContent="The range history will build as the tracker completes more checks.";
    return;
  }
  empty.style.display="none";
  const vals=points.flatMap(p=>[p.range.min.rate,p.range.max.rate]);
  const min=Math.min(...vals),max=Math.max(...vals),span=max-min||1;
  const lo=min-span*.14,hi=max+span*.14,pad={l:62,r:18,t:18,b:34};
  const x=i=>pad.l+(points.length===1?.5:i/(points.length-1))*(w-pad.l-pad.r);
  const y=v=>pad.t+(hi-v)/(hi-lo)*(h-pad.t-pad.b);
  ctx.font="10px system-ui";ctx.fillStyle="#7e8e86";ctx.strokeStyle="#e8ede8";ctx.lineWidth=1;
  for(let i=0;i<4;i++){
    const v=lo+(hi-lo)*i/3,yy=y(v);
    ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.stroke();
    ctx.fillText(pence(v),3,yy+3);
  }
  const drawLine=(key,color)=>{
    ctx.strokeStyle=color;ctx.lineWidth=2.5;ctx.beginPath();
    points.forEach((p,i)=>i?ctx.lineTo(x(i),y(p.range[key].rate)):ctx.moveTo(x(i),y(p.range[key].rate)));
    ctx.stroke();ctx.fillStyle=color;
    points.forEach((p,i)=>{ctx.beginPath();ctx.arc(x(i),y(p.range[key].rate),4,0,Math.PI*2);ctx.fill();});
  };
  drawLine("max","#b47b32");drawLine("min","#327455");
  ctx.fillStyle="#7e8e86";ctx.font="10px system-ui";
  ctx.fillText(shortDate(points[0].date),pad.l,h-7);
  if(points.length>1)ctx.fillText(shortDate(points[points.length-1].date),Math.max(pad.l,w-pad.r-75),h-7);
}

window.addEventListener("resize",()=>{if(trackerData){drawChart();drawRangeChart();}});start();
