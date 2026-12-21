(() => {
'use strict';
const D = /*model*/null, series = D.series, end = series.length-1;
const $ = id=>document.getElementById(id), $$ = sel=>Array.from(document.querySelectorAll(sel));
const specs = [...D.inputs.growth,...D.inputs.inflation], byId = Object.fromEntries(specs.map(x=>[x.id,x]));
const mNames='January February March April May June July August September October November December'.split(' ');
const dateOf=(m,shift=0)=>{const [y,n]=m.split('-').map(Number);return new Date(Date.UTC(y,n-1+shift,1))};
const month=(m,full=false,shift=0)=>dateOf(m,shift).toLocaleString('en-US',{month:full?'long':'short',year:'numeric',timeZone:'UTC'});
const date=s=>s?new Date(s+'T00:00:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}):'Unknown';
const ord=v=>{let n=Math.round(v); return n+([11,12,13].includes(n%100)?'th':({1:'st',2:'nd',3:'rd'}[n%10]||'th'))};
const fmt=(n,d=1,s=true)=>n==null?'—':(n<0?'−':n>0&&s?'+':'')+Math.abs(n).toFixed(d);
const pct=(n,d=1,s=true)=>n==null?'—':fmt(n,d,s)+'%';
const label=z=>D.zones[z].name;
const zones=['20','21','22','10','11','12','00','01','02'];
const growth=['weak','typical','strong'],pressure=['low','moderate','high'];
const axis=(z)=>growth[z[1]]+' growth and '+pressure[z[0]]+' inflation pressure';
const q=new URLSearchParams(location.search);
let index=series.findIndex(x=>x.m===q.get('month'));
if(index<0) index=end;
let span=10, hi=end, lo=0, timer, horizon=12, sample='all', chosen=series[index].z;
function active(id,n){$$(`#${id} button`).forEach(b=>b.setAttribute('aria-pressed',+b.value===n))}
function setSpan(){
  const count=span?span*12:end+1;
  hi=Math.min(end,Math.max(count-1,index+Math.round(count/2)));
  lo=hi-count+1;
  $('scrub').min=lo;$('scrub').max=hi;
  active('spans',span);
}
function picker(open){
  $('dateBox').hidden=!open;$('dateButton').setAttribute('aria-expanded',open);
  if(open){
    const [year,m]=series[index].m.split('-');
    $('pickYear').value=year;$('pickMonth').value=m;limitPicker();$('pickMonth').focus();
  }
}
function limitPicker(){
  const last=$('pickYear').value===D.latest_month.slice(0,4)?+D.latest_month.slice(5):12;
  Array.from($('pickMonth').options).forEach(option=>option.disabled=+option.value>last);
  if(+$('pickMonth').value>last) $('pickMonth').selectedIndex=last-1;
}
function pause(){
  clearInterval(timer);timer=null;$('play').classList.remove('playing');
  $('play').setAttribute('aria-label','Play monthly history');$('play').title='Play monthly history';
}
function move(i,playing=false){
  if(!playing) pause();
  index=Math.min(end,Math.max(0,i));chosen=series[index].z;
  if(index<lo||index>hi)setSpan();
  {
    const url=new URL(location.href);
    if(index===end)url.searchParams.delete('month');else url.searchParams.set('month',series[index].m);
    if(url.protocol.startsWith('http')&&url.href!==location.href)history.replaceState(null,'',url);
  }
  render();
}
function wire(){
  const nav=document.querySelector('.th-nav');
  if(nav){
    const button=document.createElement('button');button.className='clock-toggle';
    button.textContent='Menu ☰';button.setAttribute('aria-expanded','false');
    button.onclick=()=>button.setAttribute('aria-expanded',button.getAttribute('aria-expanded')!=='true');
    nav.before(button);
  }
  $('pickMonth').innerHTML=mNames.map((m,i)=>`<option value="${String(i+1).padStart(2,'0')}">${m}</option>`).join('');
  $('pickYear').innerHTML=[...new Set(series.map(s=>s.m.slice(0,4)))].reverse().map(y=>`<option>${y}</option>`).join('');
  $('dateButton').onclick=()=>{pause();picker($('dateBox').hidden)};
  $('pickYear').onchange=limitPicker;
  $('jump').onclick=()=>{move(series.findIndex(x=>x.m===$('pickYear').value+'-'+$('pickMonth').value));picker(false);$('dateButton').focus()};
  document.addEventListener('click',e=>{if(!e.target.closest('.picker'))picker(false)});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){pause();if(!$('dateBox').hidden){picker(false);$('dateButton').focus()}}});
  $('before').onclick=()=>move(index-1);$('after').onclick=()=>move(index+1);
  $('latest').onclick=()=>{index=end;setSpan();move(end)};
  $('scrub').oninput=e=>{move(+e.target.value);$('tip').hidden=true};
  $('scrub').onpointermove=e=>{
    if(e.buttons||e.pointerType!=='mouse')return;
    const rect=e.target.getBoundingClientRect(),offset=Math.min(rect.width,Math.max(0,e.clientX-rect.left));
    const i=lo+Math.round((hi-lo)*offset/rect.width),p=series[i];
    $('tip').hidden=false;$('tip').style.left=Math.max(97,Math.min(rect.width-97,offset))+'px';
    $('tip').innerHTML=`<strong>${month(p.m)} · ${label(p.z)}</strong>Growth ${ord(p.x)}<br>Pressure ${ord(p.y)}${p.rec?'<br>U.S. recession':''}`;
  };
  $('scrub').onpointerleave=()=>{$('tip').hidden=true};
  $('play').onclick=()=>{
    if(timer){move(index);return}
    if(index===hi)move(lo);
    $('play').classList.add('playing');$('play').setAttribute('aria-label','Pause history');$('play').title='Pause history';
    timer=setInterval(()=>move(index+1,index+1<hi),540);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&timer) move(index)});
  $$('#spans button').forEach(b=>b.onclick=()=>{pause();span=+b.value;setSpan();timeline()});
  $$('#horizons button').forEach(b=>b.onclick=()=>{horizon=+b.value;markets()});
  $('sample').onchange=e=>{sample=e.target.value;markets()};
  $('comparison').innerHTML=zones.map(z=>`<option value="${z}">${label(z)}</option>`).join('');
  $('comparison').onchange=e=>{chosen=e.target.value;markets()};
  $('match').onclick=()=>{chosen=series[index].z;markets();$('comparison').focus()};
  $('zones').innerHTML=zones.map(z=>`<button class="band${z[0]}" value="${z}" aria-label="${label(z)}, ${axis(z)}. Show market history."><span>${label(z)}</span></button>`).join('');
  $$('#zones button').forEach(b=>b.onclick=()=>{
    pause();chosen=b.value;markets();$('markets').focus({preventScroll:true});
    $('markets').scrollIntoView({block:'start'});
  });
  $('export').onclick=historyCSV;$('exportResults').onclick=resultsCSV;
  let lastWidth=-1;
  new ResizeObserver(()=>{if(lastWidth!==$('zones').clientWidth){lastWidth=$('zones').clientWidth;draw();timeline()}}).observe($('zones'));
}
function draw(){
  const W=$('matrix').clientWidth,H=$('matrix').clientHeight,first=Math.max(index-12,0),path=series.slice(first,index+1);
  const xy=p=>[.01*W*p.x,H*(1-.01*p.y)];
  const last=path.at(-1),[cx,cy]=xy(last);
  let lines='',dots='';
  path.forEach((point,n)=>{
    const [x,y]=xy(point),opacity=.21+.74*(n/path.length);
    if(n){
      const [a,b]=xy(path[n-1]);
      lines+=`<path d="M${a} ${b}L${x} ${y}" stroke="var(--ink)" stroke-width="2" opacity="${opacity}"/>`;
    }
    if(n!==path.length-1)dots+=`<circle cx="${x}" cy="${y}" r="${n?3.2:4}" fill="${n?'var(--ink)':'var(--paper)'}" stroke="${n?'var(--paper)':'var(--ink)'}" stroke-width="1.25" opacity="${opacity}"/>`;
  });
  $('path').innerHTML=lines+dots+`<g transform="translate(${cx} ${cy})"><circle r="15" fill="var(--red)" opacity=".15"/><circle r="9" fill="var(--red)" stroke="var(--paper)" stroke-width="3"/></g>`;
  $('trailLabel').textContent=first===index?'First month':(index-first)+'-month path';
  $$('#zones button').forEach((b,j)=>{
    if(b.value===last.z)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
    // Find an uncrowded corner for the label, giving the current point priority.
    const dx=W/3,dy=H/3,x0=j%3*dx,y0=Math.floor(j/3)*dy;
    const t=b.firstElementChild;
    let best=Infinity,corner=0;
    for(let k=0;k<4;k++){
      const left=x0+(k%2?dx-t.offsetWidth-10:10),top=y0+(k>1?dy-t.offsetHeight-10:10);
      let cost=k*.08;
      for(let n=0;n<path.length;n++){
        const [x,y]=xy(path[n]),pad=n===path.length-1?19:8;
        if(x>left-pad&&x<left+t.offsetWidth+pad&&y>top-pad&&y<top+t.offsetHeight+pad)cost+=n===path.length-1?100:1;
      }
      if(cost<best){best=cost;corner=k}
    }
    b.style.justifyContent=corner%2?'end':'start';b.style.alignItems=corner>1?'end':'start';
  });
}
function timeline(){
  const W=$('scrollChart').clientWidth,H=$('scrollChart').clientHeight-26,parts=series.slice(lo,hi+1);
  const x=i=>9+(W-18)*(i-lo)/(hi-lo),y=v=>H-3-(H-6)*v/100;
  let svg='',step=(W-18)/(hi-lo);
  parts.forEach((p,i)=>{if(p.rec)svg+=`<rect x="${x(lo+i)-step/2}" width="${step+.3}" height="${H}" fill="var(--line)" opacity=".72"/>`});
  for(const v of [0,100/3,200/3,100])svg+=`<path d="M0 ${y(v)}H${W}" stroke="var(--line)" ${v>0&&v<100?'stroke-dasharray="3 4"':''}/>`;
  const years=(hi-lo+1)/12;
  const interval=[1,2,5,10,15,20].find(n=>years*54/n<W)||25;
  for(let i=lo;i<=hi;i++){
    const [year,m]=series[i].m.split('-').map(Number);
    if(m!==1||year%interval) continue;
    svg+=`<path d="M${x(i)} ${H}v4" stroke="var(--axis)"/><text x="${Math.min(W-16,Math.max(16,x(i)))}" y="${H+20}" fill="var(--mut)" font-size="11" font-family="var(--mono)" text-anchor="middle">${year}</text>`;
  }
  $('trackDate').textContent=month(series[index].m);
  for(const [key,color] of [['x','blue'],['y','red']]){
    const d=parts.map((p,j)=>[x(lo+j).toFixed(1),y(p[key]).toFixed(1)].join(' ')).join('L');
    svg+=`<path d="M${d}" fill="none" stroke="var(--${color})" stroke-linejoin="round" stroke-width="${span?2:1.35}"/>`;
  }
  svg+=`<path d="M${x(index)} 0V${H+1}" stroke="var(--ink)" stroke-width="1.4"/>`;
  for(const [key,color] of [['x','blue'],['y','red']])svg+=`<circle cx="${x(index)}" cy="${y(series[index][key])}" r="4.8" stroke="var(--paper)" stroke-width="1.6" fill="var(--${color})"/>`;
  $('history').innerHTML=svg;
  $('scrub').value=index;$('scrub').setAttribute('aria-valuetext',month(series[index].m,true)+' · '+axis(series[index].z));
  $('windowText').textContent=month(series[lo].m)+' – '+month(series[hi].m);
}
function ruler(name,v,color){
  const suffix=ord(v).slice(-2);
  return `<div class="measure" style="--accent:var(--${color})"><div class="between"><span>${name}</span><span class="number">${Math.round(v)}<sup>${suffix}</sup></span></div><div class="scale"><i style="width:${v}%"></i><b style="left:${v}%"></b></div></div>`;
}
function reading(){
  const p=series[index],last=series[index-1],name=label(p.z),changes=D.switches[index],n=p.r.filter(v=>v!=null).length;
  let start=index;
  while(start&&series[start-1].z===p.z)start--;
  $('spell').textContent=(index===end?'Latest reading':'Past reading')+'  /  '+(start===index?'Month 1':'Month '+(index-start+1))+' in zone';
  $('zoneName').textContent=name;

  const g=['weak',Math.abs(p.x-50)<6?'near its historical midpoint':'in the middle third','strong'][p.z[1]];
  let statement='Growth was '+g+'. Inflation pressure was '+pressure[p.z[0]]+'.';
  if(last){
    const dx=p.x-last.x,dy=p.y-last.y,isG=Math.abs(dx)>Math.abs(dy),delta=isG?dx:dy;
    const v=isG?'x':'y';
    const context=isG?'Inflation pressure was '+pressure[p.z[0]]+'.':'Growth was '+g+'.';
    if(Math.abs(delta)>=1)statement=context+' '+(isG?'Growth':'Inflation pressure')+(delta<0?' fell from the ':' rose from the ')+ord(last[v])+' to the '+ord(p[v])+' percentile.';
  }
  $('observation').textContent=statement;
  $('rulers').innerHTML=ruler('Growth',p.x,'blue')+ruler('Inflation pressure',p.y,'red');
  $('coverage').textContent=`${n} of 14 inputs ↓`;
  const list=new Intl.ListFormat('en',{type:'disjunction'}).format(changes.slice(0,2).map(([id])=>byId[id].label.toLowerCase()));
  $('sensitivity').innerHTML=changes.length?`<b>Sensitive to inputs.</b> ${changes.length<=2?'Leaving out '+list+' changes the zone.':'The zone changes in '+changes.length+' of '+n+' single-input tests.'} <a href="#test">See why ↓</a>`:
    `<b>Stable across inputs.</b> The zone holds when each indicator is removed in turn. <a href="#test">See tests ↓</a>`;
  $('dateButton').textContent=month(p.m,true);$('before').disabled=!index;$('after').disabled=$('latest').disabled=index===end;
  $('announce').textContent=month(p.m,true)+'. '+name+'. '+statement;
}
function markets(){
  active('horizons',horizon);$('comparison').value=chosen;
  $('match').hidden=chosen===series[index].z;
  const table=D.outcomes[sample][horizon],one=table[chosen],row=table['row'+chosen[0]],base=table.all;
  const groups=[one,row,base],names=[label(chosen),'Same row','All months'];
  const start=sample==='all'?'1973':sample;
  const low=Math.min(0,...groups.map(g=>g.p10)),high=Math.max(0,...groups.map(g=>g.p90));
  const pos=n=>18+64*(n-low)/Math.max(high-low,.01);
  $('marketIntro').textContent=`The median ${horizon}-month return after ${axis(chosen)} was ${pct(one.median)}, compared with ${pct(base.median)} across all months. Since ${start}, ${one.n} matching months came from ${one.spells} separate ${one.spells===1?'stretch':'stretches'}.`+(one.spells<10?' A few episodes can dominate this sample.':'');
  $('returnTitle').textContent=horizon+'-month U.S. stock returns';
  $('ranges').innerHTML=groups.map((g,i)=>`<div class="rangeRow" style="color:var(--${['red','blue','ink'][i]})"><span>${names[i]}</span>
    <div class="whisker" style="--zero:${pos(0)}%">${g.n?`<div class="spread" style="left:${pos(g.p10)}%;width:${pos(g.p90)-pos(g.p10)}%"><span>${pct(g.p10)}</span><span>${pct(g.p90)}</span></div><b style="left:${pos(g.median)}%"></b>`:'No results'}</div></div>`).join('');
  $('stats').innerHTML=`<div class="headStat" role="row"><span role="columnheader"></span>${names.map(n=>`<span role="columnheader">${n}</span>`).join('')}</div>`+
    [['Median return','median'],['Mean return','mean'],['Positive return','positive'],['Beat T-bills','beatCash'],['10%+ decline','drawdown'],['Months','n']].map(([title,k],j)=>
      `<div class="stat" role="row"><span role="rowheader">${title}</span>${groups.map(g=>`<span role="cell">${k==='n'?g.n:pct(g[k],1,j<2)}</span>`).join('')}</div>`).join('');
  const max=Math.max(1,...Object.values(one.next));
  $('moves').innerHTML=zones.map(z=>{
    const count=one.next[z], intensity=Math.round(count/max*34+3);
    return `<div style="background:color-mix(in srgb,var(--blue) ${intensity}%,var(--paper))" title="${count} of ${one.nextN} months"><b>${one.nextN?pct(100*count/one.nextN,0,false):'—'}</b><span>${label(z)}</span></div>`;
  }).join('');
  $('movement').textContent=`The clock was in the same zone ${horizon} months later in ${one.next[chosen]} of ${one.nextN} cases. Each square shows the share ending in that zone.`;
  $('marketNote').textContent=`“Same row” includes all three growth zones with ${pressure[chosen[0]]} inflation pressure. Returns through ${month(D.returns_through,true)}. We allow one month for publication before measuring returns. A 10% decline is measured from a peak using month-end values. Windows overlap, and historical results do not predict future returns.`;
}
const definitions={
  annual:['%','Change from a year earlier.'], homes:['%','Change in the three-month average from a year earlier.'],
  rate:[' pp','Change over 12 months, in percentage points.'],survey:['','Three-month average of the diffusion index. Each of the two survey measures has half weight.'],
  pressure:[' pp','Six-month change in the annual growth rate, in percentage points.']
};
function evidence(){
  const point=series[index],changes=D.switches[index],total=point.r.filter(n=>n!=null).length;
  $('driversIntro').textContent=month(point.m,true)+' uses '+total+' of 14 indicators. The clock smooths three months of readings. The figures below show the final month of that window.';
  for(const [start,stop,id] of [[0,9,'growth'],[9,14,'inflation']]){
    const opened=$$('#'+id+' details[open]').map(d=>d.id);
    $(id).innerHTML='<div class="colHead"><span></span><span>Indicator</span><span>Period</span><span>Value</span><span>Rank</span></div>'+specs.slice(start,stop).map((spec,j)=>{
      const i=start+j,v=point.v[i],r=point.r[i],key='input-'+spec.id;
      const [unit,desc]=definitions[spec.kind],period=month(point.m,false,-spec.delay),feed=D.feeds[spec.id];
      const why=r==null?(feed.latest.slice(0,7)<dateOf(point.m,-spec.delay).toISOString().slice(0,7)?'Awaiting the release.':'Missing data in the comparison period.'):'';
      return `<details id="${key}" ${opened.includes(key)?'open':''}><summary>
      <span>${spec.label}</span><span>${period}</span><span>${v==null?'—':fmt(v,1)+unit}</span><span class="rank">${r==null?'—':`<i style="--rank:${r}%"></i><b>${Math.round(r)}</b>`}</span></summary>
      <p>${spec.desc}. ${desc} ${spec.delay?'This series enters a month later. ':''}${why} <a href="${feed.url}">${spec.id} ↗︎</a></p></details>`;
    }).join('');
  }
  let text=`<h3>How firm is the reading?</h3><p>${total-changes.length} of ${total} tests kept the same zone when one input was removed.</p>`;
  for(const [id,rank] of changes){
    const growthAxis=D.inputs.growth.some(s=>s.id===id);
    const band=Math.min(2,Math.floor(rank*3/100));
    const alt=growthAxis?point.z[0]+band:band+point.z[1];
    text+=`<p>Without ${byId[id].label.toLowerCase()}, ${growthAxis?'growth':'inflation pressure'} would rank at the ${ord(rank)} percentile, putting the clock in <strong>${label(alt)}</strong>.</p>`;
  }
  $('test').innerHTML=text;
}
function sources(){
  const feeds=Object.entries(D.feeds),bad=feeds.filter(([,f])=>f.status!=='ok'||f.stale);
  $('checked').textContent='Checked '+date(D.checked);
  $('fresh').textContent=`Checked ${date(D.checked)} · Economic reading for ${month(D.latest_month,true)} · Stock returns through ${month(D.returns_through,true)}. The collection runs weekly.${bad.length?'':' All '+feeds.length+' feeds passed the latest check.'}`;
  if(D.previous){
    const p=D.previous,c=series[end];
    $('fresh').insertAdjacentHTML('afterend',`<p id="prev">Since the ${date(p.date)} build for ${month(p.m)}, growth changed by ${fmt(c.x-p.x)} and inflation pressure by ${fmt(c.y-p.y)} percentile points.</p>`);
  }
  const messages=[];
  if(Date.now()-Date.parse(D.checked)>10*864e5)messages.push('The update is overdue. The last successful check was '+date(D.checked)+'.');
  if(bad.length)messages.push('Some sources are delayed or cached. See source dates below.');
  if(messages.length){$('alert').hidden=false;$('alert').textContent=messages.join(' ')}
  $('feedTable').innerHTML='<div class="feed"><span>Source</span><span>Latest data</span><span>Retrieved</span><span>Status</span></div>'+
    feeds.map(([id,f])=>`<div class="feed"><a href="${f.url}">${byId[id]?.label||(id==='FRENCH'?'Stocks and T-bills':'Recession dates')} ↗︎</a><span>${id==='ICSA'?date(f.latest):month(f.latest)}</span><span>${date(f.fetched)}</span><span>${f.stale?'Delayed':f.status==='ok'?'Verified':'Cached'}</span></div>`).join('')+
    '<p>Latest data refers to the last observation published by each source. The clock waits for closed months and uses only the periods shown in the input table.</p>';
}
function download(file,rows){
  const csv=rows.map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([csv+'\r\n'],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a');a.href=url;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function historyCSV(){
  download('market-cycle-clock-'+D.latest_month+'.csv',[
    ['month','zone','growth_percentile','inflation_pressure_percentile','recession',...specs.map(s=>s.id+'_rank'),'as_of'],
    ...series.map(p=>[p.m,label(p.z),p.x,p.y,p.rec,...p.r,D.checked])
  ]);
}
function resultsCSV(){
  const keys=['n','spells','median','mean','p10','p90','positive','beatCash','drawdown','nextN'];
  const rows=[['reading_start','return_months','group','months','runs','median_pct','mean_pct','p10_pct','p90_pct','positive_pct','beat_cash_pct','drawdown_10pct_share_pct','transitions',...zones.map(z=>'to_'+label(z)),'returns_through']];
  for(const [range,h] of Object.entries(D.outcomes))for(const [n,groups] of Object.entries(h))for(const [z,g] of Object.entries(groups)){
    const name=z==='all'?'All months':z.startsWith('row')?['Low','Middle','High'][z[3]]+' pressure':label(z);
    rows.push([range==='all'?series[0].m:'2000-01',n,name,...keys.map(k=>z==='all'&&k==='spells'?'':g[k]),...zones.map(k=>g.next[k]),D.returns_through]);
  }
  download('market-cycle-comparisons-'+D.returns_through+'.csv',rows);
}
function render(){reading();draw();timeline();markets();evidence()}
wire();setSpan();sources();render();
if(document.fonts) document.fonts.ready.then(draw);
})();
