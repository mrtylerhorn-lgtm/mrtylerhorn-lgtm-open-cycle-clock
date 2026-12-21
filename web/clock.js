(() => {
'use strict';
const D = /*model*/null, series = D.series, end = series.length-1;
const $ = id=>document.getElementById(id), $$ = sel=>Array.from(document.querySelectorAll(sel));
const specs = [...D.inputs.growth,...D.inputs.inflation], byId = Object.fromEntries(specs.map(x=>[x.id,x]));
const mNames='January February March April May June July August September October November December'.split(' ');
const dateOf=(m,shift=0)=>{const [y,n]=m.split('-').map(Number);return new Date(Date.UTC(y,n-1+shift,1))};
// Reuse formatters while the reader drags through many months.
const monthFormats=['short','long'].map(month=>new Intl.DateTimeFormat('en-US',{month,year:'numeric',timeZone:'UTC'}));
const month=(m,full=false,shift=0)=>monthFormats[+full].format(dateOf(m,shift));
const date=s=>s?new Date(s+'T00:00:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}):'Unknown';
const ord=v=>{let n=Math.round(v); if(n===0)return '<1st'; return n+([11,12,13].includes(n%100)?'th':({1:'st',2:'nd',3:'rd'}[n%10]||'th'))};
const fmt=(n,d=1,s=true)=>{
  if(n==null)return '—';
  const value=Math.abs(n).toFixed(d);
  return (+value===0?'':n<0?'−':s?'+':'')+value;
};
const pct=(n,d=1,s=true)=>n==null?'—':fmt(n,d,s)+'%';
const label=z=>D.zones[z].name;
const zones=['20','21','22','10','11','12','00','01','02'];
const growth=['weak','typical','strong'],pressure=['low','moderate','high'];
const axis=(z)=>growth[z[1]]+' growth and '+pressure[z[0]]+' inflation pressure';
const q=new URLSearchParams(location.search);
let index=series.findIndex(x=>x.m===q.get('month'));
if(index<0) index=end;
const option=(key,allowed,fallback)=>allowed.includes(q.get(key))?q.get(key):fallback;
let span=+option('span',['0','5','10'],'10'),hi=end,lo=0,timer;
let horizon=+option('months',['3','6','12'],'12'),sample=option('sample',['2000'],'all');
let dialView=option('dial',['path'],'returns');
let chosen=option('zone',zones,series[index].z);
const periodWindow=()=>series.slice(Math.max(0,index-2),index+1);
function testCount(){
  const rows=periodWindow();
  return specs.filter((_,i)=>rows.some(p=>p.r[i]!=null)).length;
}
const keyOf=m=>+m.slice(0,4)*12 + +m.slice(-2);
function syncURL(section){
  const url=new URL(location.href);
  if(!url.protocol.startsWith('http'))return;
  if(typeof section==='string')url.hash=section;
  const set=(k,v,initial)=>v===initial?url.searchParams.delete(k):url.searchParams.set(k,v);
  set('month',series[index].m,series[end].m);
  set('zone',chosen,url.hash==='#markets'?'':series[index].z);
  set('months',horizon,12);
  set('sample',sample,'all');
  set('span',span,10);
  set('dial',dialView,'returns');
  if(url.href!==location.href)history.replaceState(null,'',url);
}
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
  if(!timer)return;
  $('marketIntro').setAttribute('aria-live','polite');
  clearInterval(timer);timer=null;$('play').classList.remove('playing');
  $('play').setAttribute('aria-label','Play monthly history');$('play').title='Play monthly history';
}
function move(i,playing=false,dragging=false){
  $('tip').hidden=true;
  if(!playing) pause();
  index=Math.min(end,Math.max(0,i));chosen=series[index].z;
  if(index<lo||index>hi)setSpan();
  // Only commit the URL once per gesture, including on mobile Safari.
  if(!playing&&!dragging)syncURL('');
  render();
}
function choose(section='markets'){
  pause();syncURL(section);draw();markets();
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
  $('dateButton').onclick=()=>{pause();syncURL();picker($('dateBox').hidden)};
  $('pickYear').onchange=limitPicker;
  $('jump').onclick=()=>{move(series.findIndex(x=>x.m===$('pickYear').value+'-'+$('pickMonth').value));picker(false);$('dateButton').focus()};
  document.addEventListener('click',e=>{if(!e.target.closest('.picker'))picker(false)});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){pause();syncURL();if(!$('dateBox').hidden){picker(false);$('dateButton').focus()}}});
  $('before').onclick=()=>move(index-1);$('after').onclick=()=>move(index+1);
  $('latest').onclick=()=>{index=end;setSpan();move(end)};
  $('scrub').oninput=e=>move(+e.target.value,false,true);
  $('scrub').onchange=()=>syncURL('');
  $('scrub').onpointermove=e=>{
    if(e.buttons||e.pointerType!=='mouse')return;
    const rect=e.target.getBoundingClientRect(),offset=Math.min(rect.width,Math.max(0,e.clientX-rect.left));
    const f=Math.min(1,Math.max(0,(offset-9)/(rect.width-18)));
    const i=lo+Math.round((hi-lo)*f),p=series[i];
    $('tip').hidden=false;$('tip').style.left=Math.max(110,Math.min(rect.width-110,offset))+'px';
    $('tip').innerHTML=`<strong>${month(p.m)} · ${label(p.z)}</strong>Growth ${ord(p.x)}<br>Pressure ${ord(p.y)}${p.rec?'<br>U.S. recession':''}`;
  };
  $('scrub').onpointerleave=()=>{$('tip').hidden=true};
  $('play').onclick=()=>{
    if(timer){move(index);return}
    dialView='path';
    if(index===hi)move(lo);else {draw();syncURL('')}
    $('play').classList.add('playing');$('play').setAttribute('aria-label','Pause history');$('play').title='Pause history';
    $('marketIntro').setAttribute('aria-live','off');
    timer=setInterval(()=>move(index+1,index+1<hi),540);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&timer) move(index)});
  // Stop the replay before changing another section. Otherwise the next
  // tick overrides the zone the reader chose and replaces focused controls.
  for(const id of ['markets','drivers','method']) {
    const stop=()=>{if(timer){pause();syncURL()}};
    $(id).addEventListener('focusin',stop);
    $(id).addEventListener('pointerdown',stop);
  }
  $$('#spans button').forEach(b=>b.onclick=()=>{pause();span=+b.value;setSpan();timeline();syncURL('timeline')});
  $$('#horizons button').forEach(b=>b.onclick=()=>{horizon=+b.value;choose()});
  $$('#dialViews button').forEach(b=>b.onclick=()=>{dialView=b.value;choose('')});
  $('exportMonthly').onclick=monthlyCSV;
  $('dialSample').onchange=$('sample').onchange=e=>{sample=e.target.value;choose(e.target.id==='sample'?'markets':'')};
  $('comparison').innerHTML=zones.map(z=>`<option value="${z}">${label(z)}</option>`).join('');
  $('comparison').onchange=e=>{chosen=e.target.value;choose()};
  $('match').onclick=()=>{chosen=series[index].z;choose();$('comparison').focus()};
  $('zones').innerHTML=zones.map(z=>`<button class="band${z[0]}" value="${z}" aria-label="${label(z)}, ${axis(z)}. Show market history."><span>${label(z)}</span></button>`).join('');
  $$('#zones button').forEach(b=>b.onclick=()=>inspect(b.value));
  $('zoneReturn').onclick=()=>{horizon=12;inspect(series[index].z)};
  function inspect(z){
    chosen=z;choose();$('markets').focus({preventScroll:true});
    $('markets').scrollIntoView({block:'start'});
  }
  $('periods').onclick=e=>{
    const b=e.target.closest('button');
    if(!b)return;
    move(+b.value);$('dateButton').focus({preventScroll:true});
    $('top').scrollIntoView({block:'start'});
  };
  $('export').onclick=historyCSV;$('exportResults').onclick=resultsCSV;
  let lastWidth=-1;
  new ResizeObserver(()=>{if(lastWidth!==$('zones').clientWidth){lastWidth=$('zones').clientWidth;draw();timeline()}}).observe($('zones'));
}
function draw(){
  const current=series[index],group=D.monthly[sample],base=group.all.annualized,grid=dialView==='returns';
  $('dial').dataset.view=dialView;
  $$('#dialViews button').forEach(b=>b.setAttribute('aria-pressed',b.value===dialView));
  $('dialSample').value=sample;
  for(const id of ['gridBase','gridTitle','gridScope','dialSample'])$(id).hidden=!grid;
  $('pathKey').hidden=$('pathHint').hidden=grid;
  $('gridBase').textContent='All months '+pct(base);
  const year=D.outcomes[sample][12],out=year[current.z];
  const start=sample==='all'?'1973':sample;
  const full=keyOf(current.m)<keyOf(D.returns_through);
  $('gridScope').textContent='Returns through '+month(D.returns_through)+(full?' · Includes later history':' · One month allowed for releases');
  $('zoneReturn').innerHTML=`<span class="between"><strong>Historical 12-month average</strong><b>${pct(out.mean)} ↘︎</b></span>
    <span>All months ${pct(year.all.mean)} · ${pct(out.positive,0,false)} positive in this zone</span>
    <span class="risk">${out.n<10?'Too few observations for a reliable range':`Middle 80% from ${pct(out.p10)} to ${pct(out.p90)}`}</span>
    <small>${out.n} periods since ${start} · ${out.spells} ${out.spells===1?'stretch':'stretches'}${Math.min(out.spells,out.disjoint)<10?' · Small sample':''}</small>
    ${full?`<small>Uses returns through ${month(D.returns_through)}, including later data.</small>`:''}`;
  $('zoneHelp').textContent=grid&&zones.some(z=>group[z].n<10)?'* Fewer than 10 months':'Select a zone for details ↓';
  for(const b of $$('#zones button')){
    const z=b.value,g=group[z],gap=g.annualized-base;
    const desc=grid?` ${pct(g.annualized)} annualized over ${g.n} months.${g.n<10?' Small sample.':''}`:'';
    b.setAttribute('aria-label',label(z)+', '+axis(z)+'.'+desc+' Show market history.');
    if(z===current.z)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
    if(grid){
      const amount=g.n<10?0:Math.min(26,3+Math.abs(gap)*1.45);
      b.style.cssText=`--shade:color-mix(in srgb,var(--${gap>=0?'blue':'red'}) ${amount}%,var(--paper))`;
      b.innerHTML=`<span>${label(z)}</span><b>${pct(g.annualized)}</b><small>${g.n} months${g.n<10?'*':''}</small>`;
    }else if(b.childElementCount>1){
      b.removeAttribute('style');
      b.innerHTML=`<span>${label(z)}</span>`;
    }
  }
  if(grid)return;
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
  $('trailLabel').textContent=first===index?'First month':month(series[first].m)+' → '+month(last.m);
  $$('#zones button').forEach(b=>{
    // Find an uncrowded corner for the label, giving the current point priority.
    const dx=b.clientWidth,dy=b.clientHeight,x0=b.offsetLeft,y0=b.offsetTop;
    const style=getComputedStyle(b),px=parseFloat(style.paddingLeft),py=parseFloat(style.paddingTop);
    const t=b.firstElementChild;
    let best=Infinity,corner=0;
    for(let k=0;k<4;k++){
      const left=x0+(k%2?dx-t.offsetWidth-px:px),top=y0+(k>1?dy-t.offsetHeight-py:py);
      let cost=k*.08;
      for(let n=0;n<path.length;n++){
        const [x,y]=xy(path[n]),pad=n===path.length-1?19:8;
        const gap=Math.max(left-x,x-left-t.offsetWidth,top-y,y-top-t.offsetHeight);
        if(gap<pad)cost+=n===path.length-1?100-4*gap:1;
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
  for(const [v,tick] of [[0,'0'],[100/3,'33'],[200/3,'67'],[100,'100']]){
    svg+=`<text x="-5" y="${y(v)+4}" text-anchor="end" fill="var(--mut)" font-family="var(--mono)" font-size="11">${tick}</text>`;
  }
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
  $('scrub').value=index;
  const p=series[index];
  $('trackZone').textContent=label(p.z);
  $('growthRank').textContent=ord(p.x);$('pressureRank').textContent=ord(p.y);
  $('scrub').setAttribute('aria-valuetext',month(p.m,true)+', '+label(p.z)+', growth '+ord(p.x)+', inflation pressure '+ord(p.y)+(p.rec?', U.S. recession':''));
  $('windowText').textContent=month(series[lo].m)+' – '+month(series[hi].m);
}
function ruler(name,v,color){
  const suffix=ord(v).slice(-2),display=Math.round(v)||'&lt;1';
  return `<div class="measure" style="--accent:var(--${color})"><div class="between"><span>${name}</span><span class="number">${display}<sup>${suffix}</sup></span></div><div class="scale"><i style="width:${v}%"></i><b style="left:${v}%"></b></div></div>`;
}
function reading(){
  const p=series[index],last=series[index-1],name=label(p.z),changes=D.switches[index],n=p.r.filter(v=>v!=null).length;
  const tested=testCount();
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
    if(Math.abs(delta)>=1){
      const rank=v=>(v<.5?'below the 1st':'the '+ord(v));
      statement=context+' '+(isG?'Growth':'Inflation pressure')+(delta<0?' fell from ':' rose from ')+rank(last[v])+' to '+rank(p[v])+' percentile.';
    }
  }
  $('observation').textContent=statement;
  $('rulers').innerHTML=ruler('Growth',p.x,'blue')+ruler('Inflation pressure',p.y,'red');
  const rows=periodWindow();
  const observed=rows.reduce((sum,row)=>sum+row.r.filter(v=>v!=null).length,0);
  $('coverage').textContent=rows.length===3?`${observed} of 42 inputs over 3 months ↓`:`${n} of 14 inputs ↓`;
  const list=new Intl.ListFormat('en',{type:'disjunction'}).format(changes.slice(0,2).map(([id])=>byId[id].label.toLowerCase()));
  $('sensitivity').innerHTML=changes.length?`<b>Sensitive to inputs.</b> ${changes.length<=2?'Leaving out '+list+' changes the zone.':'The zone changes in '+changes.length+' of '+tested+' single-input tests.'} <a href="#test">See why ↓</a>`:
    `<b>Stable across inputs.</b> The zone holds when each indicator is removed in turn. <a href="#test">See tests ↓</a>`;
  $('dateButton').textContent=month(p.m,true);$('before').disabled=!index;$('after').disabled=$('latest').disabled=index===end;
  if(!timer)$('announce').textContent=month(p.m,true)+'. '+name+'. '+statement;
}
let marketKey;
function markets(){
  const selected=series[index],cutoff=keyOf(D.returns_through)-horizon-1;
  $('match').hidden=chosen===selected.z;
  $('match').textContent='Use '+label(selected.z)+' from '+month(selected.m);
  const start=sample==='all'?'1973':sample;
  // A historical selection changes the zone, not the comparison's date range.
  const context=selected.m.slice(0,4)<start?' The selected reading predates this sample.':
    keyOf(selected.m)<cutoff?' The sample includes months after the selected '+month(selected.m)+' reading.':'';
  const timing=chosen===selected.z?` For ${month(selected.m)}, the return window runs from ${month(selected.m,false,2)} to ${month(selected.m,false,horizon+1)}.`:'';
  $('marketScope').textContent='Readings from Jan '+start+' to '+month(D.returns_through,false,-horizon-1)+'. We allow one month for releases.'+timing+context;
  const key=[horizon,sample,chosen].join('/');
  if(key===marketKey)return;
  marketKey=key;
  active('horizons',horizon);$('comparison').value=chosen;$('sample').value=sample;
  const table=D.outcomes[sample][horizon],one=table[chosen],row=table['row'+chosen[0]],base=table.all;
  const groups=[one,row,base],names=[label(chosen),'Same row','All months'];
  const low=Math.min(0,...groups.map(g=>g.p10)),high=Math.max(0,...groups.map(g=>g.p90));
  const pos=n=>18+64*(n-low)/Math.max(high-low,.01);
  // Group only eligible readings. A trailing episode stops at the last
  // reading with a complete return window, even if the zone persists.
  const stretches=[];
  series.forEach((p,i)=>{
    if(p.m.slice(0,4)<start||p.z!==chosen||keyOf(p.m)>cutoff)return;
    const last=stretches.at(-1);
    if(last&&last.to===i-1)last.to=i;
    else stretches.push({from:i,to:i});
  });
  $('episodeCount').textContent=`Explore ${one.n} matching months in ${one.spells} ${one.spells===1?'stretch':'stretches'}`;
  $('sampleDates').textContent='Select a stretch to visit its first reading. Return windows for consecutive months overlap.';
  $('periods').innerHTML=stretches.reverse().map(({from,to})=>{
    const caption=month(series[from].m)+(to===from?'':' – '+month(series[to].m));
    return `<button value="${from}">${caption}</button>`;
  }).join('');
  const caution=Math.min(one.spells,one.disjoint)<10?` These results cover just ${one.n} matching months across ${one.spells} ${one.spells===1?'stretch':'stretches'}.`:'';
  $('marketIntro').textContent=`After ${axis(chosen)}, U.S. stocks averaged ${pct(one.mean)} over ${horizon} months, versus ${pct(base.mean)} across all months. The median in this zone was ${pct(one.median)}.`+caution;
  const count=one.spells===1?'stretch':'stretches';
  const overlap=one.n-one.disjoint;
  $('overlap').innerHTML=one.n?
    `<p><strong>How much history is there?</strong> ${overlap?`At most <b>${one.disjoint} of ${one.n}</b> periods can be selected without counting a return month twice.`:`All ${one.n} return windows are separate.`}</p>
    <p>Weight each of the ${one.spells} ${count} equally and the average is <b>${pct(one.runMean)}</b>. Weight every matching month equally and it’s <b>${pct(one.mean)}</b>.</p>`:'';
  const short=D.monthly[sample][chosen];
  $('oneMonthTitle').textContent=`How the grid gets ${pct(short.annualized)} for ${label(chosen)}`;
  $('oneMonthStats').textContent=`From January ${start} through ${month(D.returns_through,true,-2)}, ${short.n} readings in ${short.spells} ${short.spells===1?'stretch':'stretches'} had a completed monthly return after the one-month publication lag. The monthly average was ${pct(short.mean,2)}. Stocks rose in ${pct(short.positive,0,false)} of these months.`;
  $('returnTitle').textContent=horizon+'-month U.S. stock returns';
  $('ranges').innerHTML=groups.map((g,i)=>`<div class="rangeRow" style="color:var(--${['red','blue','ink'][i]})"><span>${names[i]}</span>
    <div class="whisker" style="--zero:${pos(0)}%">${g.n>=10?`<div class="spread" style="left:${pos(g.p10)}%;width:${pos(g.p90)-pos(g.p10)}%"><span>${pct(g.p10)}</span><span>${pct(g.p90)}</span></div><b style="left:${pos(g.median)}%"></b>`:g.n?`Only ${g.n} observations`:'No results'}</div></div>`).join('');
  $('stats').innerHTML=`<div class="headStat" role="row"><span role="columnheader"></span>${names.map(n=>`<span role="columnheader">${n}</span>`).join('')}</div>`+
    [['Median return','median'],['Mean return','mean'],['Positive return','positive'],['Beat T-bills','beatCash'],['10%+ decline','drawdown'],['Months','n']].map(([title,k],j)=>
      `<div class="stat" role="row"><span role="rowheader">${title}</span>${groups.map(g=>`<span role="cell">${k==='n'?g.n:pct(g[k],1,j<2)}</span>`).join('')}</div>`).join('');
  $('moveTitle').textContent='Clock after '+horizon+' months';
  const max=Math.max(1,...Object.values(one.next));
  $('moves').innerHTML=zones.map(z=>{
    const count=one.next[z], intensity=Math.round(count/max*34+3);
    return `<div ${z===chosen?'class="origin"':''} style="background:color-mix(in srgb,var(--blue) ${intensity}%,var(--paper))"><b>${one.nextN?pct(100*count/one.nextN,0,false):'—'}</b><span>${label(z)}</span><small>${count} of ${one.nextN}</small></div>`;
  }).join('');
  const extra=one.nextN-one.n;
  const difference=extra>0?` This includes ${extra} newer ${extra===1?'reading':'readings'} still awaiting complete stock returns.`:
    extra<0?' Some stock returns are available before the next clock reading.':'';
  $('movement').textContent=`Of ${one.nextN} ${label(chosen)} readings through ${month(D.latest_month,false,-horizon)}, ${one.next[chosen]||'none'} had the same zone ${horizon} months later.`+difference;
  $('marketNote').textContent=`“Same row” groups all three zones with ${pressure[chosen[0]]} inflation pressure. We skip one month after each reading to allow for publication, then measure returns. A 10% decline is measured from a peak using month-end values. Return windows overlap and historical results do not predict future returns.`;
}
const definitions={
  annual:['%','Change from a year earlier.'], homes:['%','Change in the three-month average from a year earlier.'],
  rate:[' pp','Change over 12 months, in percentage points.'],survey:['','Three-month average of the diffusion index. Each of the two survey measures has half weight.'],
  pressure:[' pp','Six-month change in the annual growth rate, in percentage points.']
};
function evidence(){
  const point=series[index],changes=D.switches[index],total=testCount(),available=point.r.filter(n=>n!=null).length;
  const rows=periodWindow(), gaps=[];
  for(const row of rows){
    const missing=specs.filter((spec,i)=>row.r[i]==null).map(s=>s.label.toLowerCase());
    if(missing.length)gaps.push(`${month(row.m)} lacks ${new Intl.ListFormat('en').format(missing)}.`);
  }
  $('driversIntro').textContent=(rows.length===3?
    `The clock uses 14 indicators each month from ${month(rows[0].m)} through ${month(point.m)}. ${gaps.length?gaps.join(' '):'All 14 inputs are present in each month.'}`:
    `${month(point.m,true)} has ${available} of 14 inputs. Monthly detail starts in January 1973.`)+' Select an indicator for its values and source.';
  for(const [start,stop,id] of [[0,9,'growth'],[9,14,'inflation']]){
    const opened=$$('#'+id+' details[open]').map(d=>d.id);
    $(id).innerHTML='<div class="colHead"><span></span><span>Indicator</span><span>Period</span><span>Value</span><span>Rank</span></div>'+specs.slice(start,stop).map((spec,j)=>{
      const i=start+j,v=point.v[i],r=point.r[i],key='input-'+spec.id;
      const [unit,desc]=definitions[spec.kind],period=month(point.m,false,-spec.delay),feed=D.feeds[spec.id];
      const why=r==null?(feed.latest.slice(0,7)<dateOf(point.m,-spec.delay).toISOString().slice(0,7)?'Awaiting the release.':'Missing data in the comparison period.'):'';
      const rows=periodWindow().map(item=>{
        const value=item.v[i]==null?'—':fmt(item.v[i],2)+unit;
        return `<tr><th scope="row">${month(item.m,false,-spec.delay)}</th><td>${value}</td><td>${item.r[i]??'—'}</td></tr>`;
      }).join('');
      return `<details id="${key}" ${opened.includes(key)?'open':''}><summary>
      <span>${spec.label}</span><span>${period}</span><span>${v==null?'—':fmt(v,1)+unit}</span><span class="rank">${r==null?'—':`<i style="--rank:${r}%"></i><b>${Math.round(r)}</b>`}</span></summary>
      <p>${spec.desc}. ${desc} ${spec.delay?'This series enters a month later. ':''}${why} <a href="${feed.url}">${spec.id} ↗︎</a></p>
      <table><caption class="sr">${spec.label} in the current three-month window</caption>
      <thead><tr><th scope="col">Period</th><th scope="col">Value</th><th scope="col">Rank</th></tr></thead><tbody>${rows}</tbody></table>
      ${index<2?'<p>Monthly detail begins in January 1973.</p>':''}</details>`;
    }).join('');
  }
  let text=`<h3>How firm is the reading?</h3><p>The zone held in ${total-changes.length} of ${total} tests. Each test drops one indicator from all three months.${available<total?' Earlier values still count when a release is missing.':''}</p>`;
  for(const [id,rank] of changes){
    const growthAxis=D.inputs.growth.some(s=>s.id===id);
    const band=Math.min(2,Math.floor(rank*3/100));
    const alt=growthAxis?point.z[0]+band:band+point.z[1];
    text+=`<p>Without ${byId[id].label.toLowerCase()}, ${growthAxis?'growth':'inflation pressure'} would rank ${rank<.5?'below the 1st':'at the '+ord(rank)} percentile, putting the clock in <strong>${label(alt)}</strong>.</p>`;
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
function monthlyCSV(){
  const rows=[['reading_start','group','months','runs','annualized_pct','mean_monthly_pct','positive_pct','returns_through']];
  for(const [range,groups] of Object.entries(D.monthly))for(const z of [...zones,'all']){
    const g=groups[z];
    rows.push([range==='all'?series[0].m:'2000-01',z==='all'?'All months':label(z),g.n,z==='all'?'':g.spells,g.annualized,g.mean,g.positive,D.returns_through]);
  }
  download('market-cycle-monthly-'+D.returns_through+'.csv',rows);
}
function resultsCSV(){
  const keys=['n','spells','median','mean','p10','p90','positive','beatCash','drawdown','nextN'];
  const rows=[['reading_start','return_months','group','months','runs','median_pct','mean_pct','p10_pct','p90_pct','positive_pct','beat_cash_pct','drawdown_10pct_share_pct','transitions',...zones.map(z=>'to_'+label(z)),'returns_through','max_nonoverlapping_windows','equal_run_mean_pct']];
  for(const [range,h] of Object.entries(D.outcomes))for(const [n,groups] of Object.entries(h))for(const [z,g] of Object.entries(groups)){
    const name=z==='all'?'All months':z.startsWith('row')?['Low','Middle','High'][z[3]]+' pressure':label(z);
    rows.push([range==='all'?series[0].m:'2000-01',n,name,...keys.map(k=>z==='all'&&k==='spells'?'':g[k]),...zones.map(k=>g.next[k]),D.returns_through,g.disjoint,z==='all'?'':g.runMean]);
  }
  download('market-cycle-comparisons-'+D.returns_through+'.csv',rows);
}
function render(){reading();draw();timeline();markets();evidence()}
wire();setSpan();sources();render();
// A shared comparison must land on the selected zone, even if the
// dashboard's current month has since moved to another one.
if(location.hash==='#markets')$('markets').scrollIntoView({block:'start'});
if(document.fonts) document.fonts.ready.then(draw);
})();
