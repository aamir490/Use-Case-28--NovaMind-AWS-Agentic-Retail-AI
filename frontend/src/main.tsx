import {CopilotActivity,CopilotReply,CopilotConversation,StopIcon} from './Copilot';
import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {demoMode,login,logout,finishLogin,signedIn,request,inventory,poll,shopPath,rupees,indiaDate,daysBefore} from './api';
import type {Item,Day,Shop,Command,Demo,Preferences,SalesSummary} from './api';
import './style.css';
import Landing from './Landing';
const name=(s:string)=>s.replace('demo-','').replace(/^./,c=>c.toUpperCase());
const tabs=['Overview','Inventory','Sales analytics','AI assistant','Transactions','Preferences'] as const;
type Tab=typeof tabs[number];
const errors=(e:unknown)=>e instanceof Error?e.message:'Operation failed.';
const categoryPalette=['#16325c','#2f6bff','#14b8a6','#8b5cf6','#22d3ee','#4f46e5','#0f766e'];
const terminalStatuses=['COMPLETED','FAILED','AWAITING_CONFIRMATION'];
const stockState=(i:Item)=>Number(i.quantity)===0?'Out of stock':i.reorder_level===undefined?'Unknown':Number(i.quantity)<=Number(i.reorder_level)?'Low stock':'Healthy';
function Counter({value,money=false}:{value:number;money?:boolean}){
 const [shown,setShown]=useState(value);
 useEffect(()=>{if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){setShown(value);return;}let id=0;const start=performance.now();const tick=(now:number)=>{const f=Math.min(1,(now-start)/450);setShown(Math.round(value*(1-Math.pow(1-f,3))));if(f<1)id=requestAnimationFrame(tick);};id=requestAnimationFrame(tick);return()=>cancelAnimationFrame(id);},[value]);
 return <>{money?rupees(shown):shown.toLocaleString('en-IN')}</>;
}
function Icon({id,size=20}:{id:string;size?:number}){
 const paths:Record<string,string>={Overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',Inventory:'M3 7l9-4 9 4-9 4-9-4zm0 0v10l9 4 9-4V7M12 11v10','Sales analytics':'M3 3v18h18M7 16l4-5 4 3 6-8','AI assistant':'M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2z',Transactions:'M3 7h17l-4-4M21 17H4l4 4M20 7l-4 4M4 17l4-4',Preferences:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2',arrow:'M5 12h14m-6-6 6 6-6 6',calendar:'M3 6h18v15H3zM7 3v6m10-6v6M3 11h18',shield:'M12 3l8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6l8-3zm-4 9 3 3 5-6',sun:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2',moon:'M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11z',refresh:'M20 8a8 8 0 1 0 0 8M20 3v5h-5',rupee:'M5 5h14M5 9h14M5 5h4a6 6 0 0 1 0 12H5l11 5',alert:'M12 3l10 18H2L12 3zm0 6v5m0 3v1'};
 return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[id]||paths.arrow}/></svg>;
}
function TrendChart({days,total}:{days:Day[];total:number}){
 const [picked,setPicked]=useState<string>('');const [hover,setHover]=useState<string>('');
 const selected=days.find(d=>d.date===(hover||picked))||days.at(-1);
 if(!days.length)return <section className="panel trend"><h2>Revenue trend</h2><p>No recorded sales in this date range.</p></section>;
 const W=720,H=228,L=58,R=18,T=20,B=36;
 const peak=Math.max(1,...days.map(d=>Number(d.sales_paise)));const step=Math.max(100,Math.ceil(peak/400000)*100000);const cap=step*4;
 const x=(i:number)=>L+(W-L-R)*(days.length===1?.5:i/(days.length-1));const y=(v:number)=>H-B-(H-T-B)*v/cap;
 const points=days.map((d,i)=>[x(i),y(Number(d.sales_paise))]);const line=points.map((p,i)=>`${i?'L':'M'}${p[0]},${p[1]}`).join(' ');const fill=`${line} L${points.at(-1)![0]},${H-B} L${points[0][0]},${H-B} Z`;
 const idx=days.findIndex(d=>d.date===selected?.date),fmt=(v:number)=>'₹'+(v/100).toLocaleString('en-IN',{maximumFractionDigits:0});
 return <section className="panel trend"><div className="panelhead"><div><span className="overline">PERFORMANCE</span><h2>Revenue trend</h2><p>Daily recorded sales · INR</p></div><span className="chartkey"><i/> Recorded revenue</span></div><div className="trendvalue"><strong>{rupees(total)}</strong><small>{days.length} recorded days</small></div><div className="trendplot"><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Daily revenue trend, zero-based rupee scale"><defs><linearGradient id="revenue-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#5685ff" stopOpacity=".34"/><stop offset="100%" stopColor="#5685ff" stopOpacity=".02"/></linearGradient></defs>{[0,1,2,3,4].map(i=><g key={i}><line x1={L} x2={W-R} y1={y(i*step)} y2={y(i*step)} className="gridline"/><text x={L-8} y={y(i*step)+4} textAnchor="end">{fmt(i*step)}</text></g>)}<path d={fill} fill="url(#revenue-fill)"/><path d={line} fill="none" stroke="#6e99ff" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" className="trendline"/>{idx>=0&&<g><line x1={x(idx)} x2={x(idx)} y1={T} y2={H-B} className="crosshair"/><circle cx={x(idx)} cy={points[idx][1]} r="5" fill="#6e99ff" stroke="white" strokeWidth="2"/></g>}{days.map((d,i)=><g key={d.date}>{(i===0||i===days.length-1||i%Math.max(1,Math.ceil(days.length/6))===0)&&<text x={x(i)} y={H-12} textAnchor="middle">{d.date.slice(5)}</text>}<circle cx={x(i)} cy={points[i][1]} r="12" fill="transparent" onMouseEnter={()=>setHover(d.date)} onMouseLeave={()=>setHover('')} onClick={()=>setPicked(d.date)}/></g>)}</svg></div><div className="chartdetail"><span>Inspect day</span><select aria-label="Inspect sales day" value={selected?.date||''} onChange={e=>setPicked(e.target.value)}>{days.map(d=><option key={d.date}>{d.date}</option>)}</select><strong>{rupees(Number(selected?.sales_paise||0))}</strong></div></section>;
}
function CategoryChart({rows,total,note,complete}:{rows:{category:string;value:number}[];total:number;note:string;complete:boolean}){
 const [active,setActive]=useState<number|null>(null);
 const visible=rows.filter(row=>row.value>0),selected=active===null?null:visible[active];
 let offset=0;
 const segments=visible.map((row,index)=>{const percentage=total?row.value/total*100:0;const segment={...row,index,percentage,offset,color:categoryPalette[index%categoryPalette.length]};offset+=percentage;return segment;});
 return <section className="panel categorypanel">
  <div className="categorypanel-head"><div><span className="overline">SALES MIX</span><h2>Category performance</h2><p>Recorded revenue · selected window</p></div><span className={'data-quality '+(complete?'complete':'partial')}>{complete?'Reconciled':'Reconciled with caveats'}</span></div>
  {total>0?<div className="category-content">
   <div className="donut-stage">
    <svg className="donut-chart" viewBox="0 0 120 120" role="img" aria-label="Category revenue distribution">
     <circle className="donut-track" cx="60" cy="60" r="46" pathLength="100"/>
     {segments.map(segment=><circle key={segment.category} className={'donut-segment '+(active===segment.index?'active':'')} cx="60" cy="60" r="46" pathLength="100"
       stroke={segment.color} strokeDasharray={`${segment.percentage} ${100-segment.percentage}`} strokeDashoffset={-segment.offset}
       tabIndex={0} aria-label={`${segment.category}: ${rupees(segment.value)}, ${segment.percentage.toFixed(1)} percent`}
       onMouseEnter={()=>setActive(segment.index)} onMouseLeave={()=>setActive(null)} onFocus={()=>setActive(segment.index)} onBlur={()=>setActive(null)}/>) }
    </svg>
    <div className="donut-center"><small>Total revenue</small><strong>{rupees(total)}</strong></div>
    {selected&&<div className="donut-tooltip" role="tooltip"><strong>{selected.category}</strong><span>{rupees(selected.value)}</span><small>{(selected.value/total*100).toFixed(1)}%</small></div>}
   </div>
   <div className="category-legend">{segments.map(segment=><button type="button" className={active===segment.index?'active':''} key={segment.category}
     onMouseEnter={()=>setActive(segment.index)} onMouseLeave={()=>setActive(null)} onFocus={()=>setActive(segment.index)} onBlur={()=>setActive(null)}>
     <span className="swatch" style={{background:segment.color}}/><span className="legend-name">{segment.category}</span><strong>{rupees(segment.value)}</strong><small>{segment.percentage.toFixed(1)}%</small>
     <i><b style={{width:`${segment.percentage}%`,background:segment.color}}/></i>
   </button>)}</div>
  </div>:<p>No recorded category sales in this window.</p>}
  <p className="category-note">{note}</p>
 </section>;
}

function LoginExperience({error,onLogin}:{error:string;onLogin:()=>void}){
 return <main className="auth-landing">
  <div className="auth-aurora auth-aurora-a"/><div className="auth-aurora auth-aurora-b"/>
  <section className="auth-shell">
   <div className="auth-copy">
    <a className="auth-brand" href="#home"><img src="/novamind-logo.png" alt="NovaMind AI"/><span>NovaMind <b>AI</b><small>AGENTIC RETAIL INTELLIGENCE</small></span></a>
    <span className="auth-kicker"><Icon id="shield" size={16}/> SECURE RETAIL WORKSPACE</span>
    <h1>Intelligence for every shelf, sale and decision.</h1>
    <p>Enter your governed NovaMind workspace to explore recorded revenue, inventory health and shop-scoped AI insights.</p>
    <div className="auth-trust"><span><Icon id="shield" size={16}/> Cognito hosted authentication</span><span><Icon id="AI assistant" size={16}/> AgentCore intelligence</span><span><Icon id="Inventory" size={16}/> Tenant-isolated data</span></div>
   </div>
   <div className="auth-visual" aria-hidden="true">
    <div className="auth-glass-card auth-chart-card"><span>REVENUE SIGNAL</span><svg viewBox="0 0 300 130"><defs><linearGradient id="auth-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4f7cff" stopOpacity=".5"/><stop offset="1" stopColor="#4f7cff" stopOpacity="0"/></linearGradient></defs><path d="M8 110 C45 96 62 101 92 72 S145 92 174 51 S225 65 292 17 L292 122 L8 122 Z" fill="url(#auth-area)"/><path d="M8 110 C45 96 62 101 92 72 S145 92 174 51 S225 65 292 17" fill="none" stroke="#78a0ff" strokeWidth="4" strokeLinecap="round"/></svg><strong>Live business context</strong></div>
    <div className="auth-glass-card auth-stock-card"><span>INVENTORY HEALTH</span><div><i/><i/><i/><i/></div><strong>Catalog-aware insights</strong></div>
    <div className="auth-orbit"><Icon id="AI assistant" size={34}/><i/><b/></div>
   </div>
   <div className="auth-signin-card">
    <div className="auth-lock"><Icon id="shield" size={28}/></div><span className="overline">AUTHORIZED ACCESS</span><h2>Welcome to NovaMind</h2>
    <p>Continue to Amazon Cognito to sign in, reset your password or complete multi-factor authentication.</p>
    {error&&<div className="auth-error" role="alert">{error}</div>}
    <button className="auth-cta" onClick={onLogin}><span>Continue securely</span><Icon id="arrow" size={18}/></button>
    <small><Icon id="shield" size={14}/> OAuth 2.0 authorization code flow with PKCE</small>
    <a className="auth-back" href="#home"><span className="auth-back-icon"><Icon id="arrow" size={15}/></span> Project introduction</a>
   </div>
  </section>
 </main>;
}
function App(){
 const [dark,setDark]=useState(true),[stockFilter,setStockFilter]=useState('All'),[category,setCategory]=useState('All'),[submitted,setSubmitted]=useState('');
 useEffect(()=>{document.documentElement.dataset.theme=dark?'dark':'light';return()=>{delete document.documentElement.dataset.theme;};},[dark]);
 const [ready,setReady]=useState(false),[shops,setShops]=useState<Shop[]>([]),[shop,setShop]=useState(''),[demo,setDemo]=useState<Demo|null>(null),[tab,setTab]=useState<Tab>('Overview');
 const [items,setItems]=useState<Item[]>([]),[days,setDays]=useState<Day[]>([]),[categoryRows,setCategoryRows]=useState<{category:string;value:number}[]>([]),[categoryNote,setCategoryNote]=useState(''),[categoryComplete,setCategoryComplete]=useState(true),[error,setError]=useState(''),[loading,setLoading]=useState(false),[refresh,setRefresh]=useState(0),[query,setQuery]=useState('');
 const [end,setEnd]=useState(indiaDate()),[range,setRange]=useState(30),[question,setQuestion]=useState(''),[answer,setAnswer]=useState(''),[status,setStatus]=useState(''),[busy,setBusy]=useState(false);
 const [kind,setKind]=useState('SALE'),[lines,setLines]=useState([{sku:'',quantity:'1'}]),[proposal,setProposal]=useState<Command|null>(null),[activeId,setActiveId]=useState(''),[prefs,setPrefs]=useState<Preferences>({}),[prefStatus,setPrefStatus]=useState('');
 const [questionStartedAt,setQuestionStartedAt]=useState<number|null>(null),[questionFinishedAt,setQuestionFinishedAt]=useState<number|null>(null);
 const [pollingPaused,setPollingPaused]=useState(false),[pauseReason,setPauseReason]=useState<'manual'|'timeout'|'error'|null>(null);
 const work=useRef<AbortController|null>(null),pending=useRef<{path:string;body:string;key:string}|null>(null);
 useEffect(()=>{let alive=true; (async()=>{try{
   if(demoMode){const r=await fetch('/demo-data.json');if(!r.ok)throw Error('Demo data missing. Run the offline export script.');const d:Demo=await r.json();if(!alive)return;setDemo(d);setEnd(d.end_date);const list=Object.keys(d.shops).map(shop_id=>({shop_id,role:'viewer' as const}));setShops(list);setShop(list[0]?.shop_id||'');}
   else {const callback=location.pathname==='/auth/callback';await finishLogin();if(callback&&signedIn())history.replaceState({},'', '/#workspace');if(signedIn()){const r=await request<{shops:Shop[]}>('/v1/shops');if(!alive)return;setShops(r.shops);setShop(r.shops[0]?.shop_id||'');}}
 }catch(e){if(alive)setError(errors(e));}finally{if(alive)setReady(true);}})();return()=>{alive=false;work.current?.abort();};},[]);
 useEffect(()=>{if(!shop)return;const ctl=new AbortController();setItems([]);setDays([]);setCategoryRows([]);setCategoryNote('');setLoading(true);setError('');const start=daysBefore(end,range-1);
 (async()=>{try{
   if(demoMode){
     const d=demo?.shops[shop];
     if(d){
       const selectedDays=d.days.filter(x=>x.date>=start&&x.date<=end),recordedTotal=selectedDays.reduce((sum,row)=>sum+Number(row.sales_paise),0);
       const totals=new Map<string,number>();
       for(const row of d.category_days||[])if(row.date>=start&&row.date<=end)totals.set(row.category,(totals.get(row.category)||0)+Number(row.sales_paise));
       let categoryData=Array.from(totals,([category,value])=>({category,value})).sort((a,b)=>b.value-a.value),componentTotal=categoryData.reduce((sum,row)=>sum+row.value,0),complete=componentTotal===recordedTotal;
       if(componentTotal<recordedTotal)categoryData=[...categoryData,{category:'Unattributed sales',value:recordedTotal-componentTotal}];
       if(componentTotal>recordedTotal)categoryData=recordedTotal?[{category:'Category unavailable',value:recordedTotal}]:[];
       setItems(d.items);setDays(selectedDays);setCategoryRows(categoryData);setCategoryComplete(complete);setCategoryNote(complete?'Category revenue reconciles to recorded shop revenue.':'Category revenue reconciles to recorded shop revenue; incomplete category records are shown explicitly.');
     }
   }else{
     const [i,s]=await Promise.all([inventory(shop,ctl.signal),request<SalesSummary>(shopPath(shop)+'/sales-summary?from='+start+'&to='+end,'GET',undefined,undefined,ctl.signal)]);
     if(!ctl.signal.aborted){setItems(i);setDays(s.days);setCategoryRows(s.category_revenue.map(row=>({category:row.category,value:Number(row.sales_paise)})));setCategoryComplete(s.category_complete);setCategoryNote(s.category_note);}
   }
  }catch(e){if(!ctl.signal.aborted)setError(errors(e));}finally{if(!ctl.signal.aborted)setLoading(false);}})();return()=>ctl.abort();},[shop,end,range,refresh,demo]);
 const role=shops.find(s=>s.shop_id===shop)?.role,canWrite=!demoMode&&(role==='owner'||role==='editor');
 const questionOutstanding=Boolean(submitted&&activeId&&!terminalStatuses.includes(status));
 const selectShop=(s:string)=>{work.current?.abort();work.current=null;pending.current=null;setBusy(false);setShop(s);setItems([]);setDays([]);setCategoryRows([]);setCategoryNote('');setProposal(null);setActiveId('');setStatus('');setAnswer('');setQuestion('');setLines([{sku:'',quantity:'1'}]);setPrefs({});setPrefStatus('');setError('');setQuery('');setCategory('All');setStockFilter('All');setSubmitted('');setPollingPaused(false);setPauseReason(null);setQuestionStartedAt(null);setQuestionFinishedAt(null);};
 const run=async(fn:(signal:AbortSignal)=>Promise<void>)=>{if(work.current)return;const ctl=new AbortController();work.current=ctl;setBusy(true);setError('');try{await fn(ctl.signal);}catch(e){if(!ctl.signal.aborted)setError(errors(e));}finally{if(work.current===ctl){work.current=null;setBusy(false);}}};
 const submit=async(path:string,body:unknown,signal:AbortSignal)=>{const encoded=JSON.stringify(body);if(!pending.current||pending.current.path!==path||pending.current.body!==encoded)pending.current={path,body:encoded,key:crypto.randomUUID()};const r=await request<Command>(path,'POST',body,pending.current.key,signal);pending.current=null;return r;};
 const wait=async(id:string,signal:AbortSignal)=>{setActiveId(id);try{const r=await poll(shop,id,signal,s=>{if(!signal.aborted)setStatus(s);});if(signal.aborted)return;setStatus(r.status);if(terminalStatuses.includes(r.status)){setQuestionFinishedAt(v=>v??Date.now());setPollingPaused(false);setPauseReason(null);}if(r.result?.reply)setAnswer(r.result.reply);if(r.result?.error)setAnswer('Command failed: '+r.result.error);if(r.status==='COMPLETED')setRefresh(x=>x+1);}catch(e){if(signal.aborted)return;setQuestionFinishedAt(Date.now());setPollingPaused(true);setPauseReason(e instanceof Error&&e.message.startsWith('Still processing')?'timeout':'error');throw e;}};
 const stopQuestionPolling=()=>{
    if(!activeId||!submitted||!busy)return;
     setQuestionFinishedAt(Date.now());
     setPollingPaused(true);
     setPauseReason('manual');
    work.current?.abort();
    work.current=null;
    setBusy(false);
 };
 const checkQuestionStatus=()=>{
   if(!activeId||busy)return;
   const elapsed=questionStartedAt?Math.max(0,(questionFinishedAt??Date.now())-questionStartedAt):0;
   setQuestionStartedAt(Date.now()-elapsed);setQuestionFinishedAt(null);setPollingPaused(false);setPauseReason(null);
   void run(signal=>wait(activeId,signal));
 };

 const ask=()=>{if(demoMode||busy||!shop||!question.trim()||questionOutstanding)return;void run(async signal=>{
    setSubmitted(question.trim());
    setAnswer('');
    setActiveId('');
    setQuestionStartedAt(Date.now());
    setQuestionFinishedAt(null);
     setPollingPaused(false);
     setPauseReason(null);
    setStatus('Submitting');
    const r=await submit(shopPath(shop)+'/questions',{text:question.trim()},signal);
    if(signal.aborted)return;
     setActiveId(r.command_id);
    setStatus(r.status);
     setQuestion('');
    await wait(r.command_id,signal);
  });};
 const preview=()=>run(async signal=>{setSubmitted('');setProposal(null);setAnswer('');const r=await submit(shopPath(shop)+'/commands',{request:{kind,lines}},signal);if(signal.aborted)return;setProposal(r);setActiveId(r.command_id);setStatus(r.status);});
 const confirm=()=>run(async signal=>{if(!proposal?.proposal_hash)return;const r=await request<Command>(shopPath(shop)+'/commands/'+proposal.command_id+'/confirm','POST',{proposal_hash:proposal.proposal_hash},undefined,signal);if(signal.aborted)return;setProposal(null);await wait(r.command_id,signal);});
 const preferenceRequest=(method:string,body?:unknown)=>run(async signal=>{const r=await request<{preferences:Preferences;retention_days:number}>(shopPath(shop)+'/preferences',method,body,undefined,signal);if(!signal.aborted){setPrefs(r.preferences);setPrefStatus('Retention: '+r.retention_days+' days');}});
 const total=days.reduce((a,d)=>a+Number(d.sales_paise),0),units=days.reduce((a,d)=>a+Number(d.sold_quantity),0),stock=items.reduce((a,d)=>a+Number(d.quantity),0),low=items.filter(i=>i.reorder_level!==undefined&&Number(i.quantity)<=Number(i.reorder_level));
 const categories=Array.from(new Set(items.map(i=>i.category||'Uncategorized'))).sort();
 const filtered=items.filter(i=>[i.sku,i.name,i.category].some(v=>v?.toLowerCase().includes(query.toLowerCase()))&&(category==='All'||(i.category||'Uncategorized')===category)&&(stockFilter==='All'||stockState(i)===stockFilter));
 const out=items.filter(i=>stockState(i)==='Out of stock').length;
 const healthy=items.filter(i=>stockState(i)==='Healthy').length, lowOnly=items.filter(i=>stockState(i)==='Low stock').length, unknown=items.filter(i=>stockState(i)==='Unknown').length;
 const attention=[...low].sort((a,b)=>Number(a.quantity)-Number(b.quantity)).slice(0,6);
 if(!ready)return <main className="welcome"><div className="orb"/><h1>NovaMind AI</h1><p>Loading retail workspace…</p></main>;
 if(!demoMode&&!signedIn())return <LoginExperience error={error} onLogin={()=>{void login().catch(e=>setError(errors(e)));}}/>;
 return <div className="shell"><aside><div className="brand"><div className="logo"><img className="nl-dashboard-logo" src="/novamind-logo.png" alt="NovaMind AI logo"/></div><div><strong>NovaMind<span> AI</span></strong><small>RETAIL OS</small></div></div><div className="workspace"><small>WORKSPACE</small><select aria-label="Shop" value={shop} onChange={e=>selectShop(e.target.value)} disabled={busy}>{shops.map(s=><option key={s.shop_id} value={s.shop_id}>{name(s.shop_id)} · {s.role}</option>)}</select></div><nav aria-label="Workspace"><small className="navlabel">WORKSPACE TOOLS</small>{tabs.map(t=><button key={t} className={tab===t?'selected':''} aria-current={tab===t?'page':undefined} onClick={()=>setTab(t)}><Icon id={t}/><span>{t}</span>{tab===t&&<i className="navactive"/>}</button>)}</nav><div className="sidefoot"><div className="indicator"/> {demoMode?'Synthetic preview':'Authenticated workspace'}<small>Bedrock · AgentCore · MCP</small><a className="nl-back-link" href="#home">← Project introduction</a>{!demoMode&&<button onClick={logout}>Sign out</button>}</div></aside><main><header><div><span className="eyebrow">WORKSPACE / {tab.toUpperCase()}</span><h1>{tab==='Overview'?'Command center':tab}</h1><p>{name(shop)} retail workspace · {demoMode?'Synthetic data':'Live API'}</p></div><div className="controls"><span className="pill">{demoMode?'DEMO · READ ONLY':'LIVE API'}</span><button className="secondary theme-toggle" aria-pressed={dark} onClick={()=>setDark(v=>!v)}>{<Icon id={dark?'sun':'moon'} size={17}/>} {dark?'Light':'Dark'}</button><button className="secondary" onClick={()=>setRefresh(v=>v+1)} disabled={loading}><Icon id="refresh" size={17}/> Refresh</button></div></header>{demoMode&&<div className="notice">Local preview using verified synthetic records. No AI inference, inventory writes or AWS calls.</div>}{error&&<div className="alert" role="alert">{error}</div>}{!shop&&<p>No available shops. Membership must be provisioned by an administrator.</p>}{loading&&<p role="status">Loading data…</p>}
 {(tab==='Overview'||tab==='Sales analytics')&&<>
 {tab==='Overview'&&<section className="hero"><div className="herotext"><span className="herokicker"><Icon id="AI assistant" size={16}/> RETAIL INTELLIGENCE</span><h2>Know your store.<br/>Move with confidence.</h2><p>One workspace for recorded revenue, inventory health and governed retail decisions.</p><button onClick={()=>setTab('AI assistant')}>Open AI copilot <Icon id="arrow" size={17}/></button></div><div className="heroart" aria-hidden="true"><div className="orbit orbit-a"/><div className="orbit orbit-b"/><div className="orbit orbit-c"/><div className="core"><Icon id="AI assistant" size={48}/></div><div className="orbitnode node-a"><Icon id="Inventory"/></div><div className="orbitnode node-b"><Icon id="Sales analytics"/></div><div className="orbitnode node-c"><Icon id="shield"/></div></div><div className="herocaption">BEDROCK / AGENTCORE / MCP</div></section>}
 <section className="datebar"><span className="overline"><Icon id="calendar" size={16}/> REPORTING WINDOW</span><div className="controls"><label>Through <input type="date" value={end} onChange={e=>{if(e.target.value)setEnd(e.target.value);}}/></label><label>Window <select value={range} onChange={e=>setRange(Number(e.target.value))}><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option></select></label></div></section>
 <section className="kpis">{[{a:'Sales value',b:total,c:'Recorded revenue · INR',icon:'rupee'},{a:'Units sold',b:units,c:'Selected reporting window',icon:'Sales analytics'},{a:'Stock on hand',b:stock,c:'Current inventory units',icon:'Inventory'},{a:'SKU count',b:items.length,c:'Loaded inventory records',icon:'Overview'}].map(({a,b,c,icon})=><article className="metric" key={a}><div className="metrichead"><span>{a}</span><span className="metricicon"><Icon id={icon} size={19}/></span></div><strong>{loading?'—':<Counter value={b} money={a==='Sales value'}/>}</strong><small>{c}</small></article>)}</section>
 <div className="analyticsgrid"><TrendChart days={days} total={total}/>{tab==='Overview'?<section className="panel health"><span className="overline">STOCK HEALTH</span><h2>Inventory status</h2><p>Current inventory · {items.length} SKUs</p><div className="healthtotal"><strong>{items.length}</strong><small>Total SKUs</small></div><div className="healthtrack" aria-label="Inventory status distribution">{[{n:healthy,c:'good'},{n:lowOnly,c:'warn'},{n:out,c:'bad'},{n:unknown,c:'unknown'}].map(x=><i key={x.c} className={x.c} style={{width:`${items.length?x.n/items.length*100:0}%`}}/>)}</div><div className="healthlist">{[{label:'Healthy',n:healthy,c:'good'},{label:'Low stock (nonzero)',n:lowOnly,c:'warn'},{label:'Out of stock',n:out,c:'bad'},{label:'Unknown threshold',n:unknown,c:'unknown'}].map(x=><div key={x.c}><span><i className={x.c}/>{x.label}</span><strong>{x.n}</strong></div>)}</div><button className="secondary" onClick={()=>setTab('Inventory')}>Explore inventory <Icon id="arrow" size={16}/></button></section>:<CategoryChart rows={categoryRows} total={total} note={categoryNote} complete={categoryComplete}/>}</div>
 <div className="bottomgrid"><section className="panel attention"><div className="panelhead"><div><span className="overline">EXCEPTIONS</span><h2>Replenishment watchlist</h2></div><span className="attentioncount">{low.length} flagged</span></div><p>Stock at or below configured threshold, including zero stock. This is not a sales-velocity forecast.</p><div className="watchlist">{attention.map(i=><div key={i.sku}><span className="producticon"><Icon id="Inventory" size={17}/></span><div><strong>{i.name||i.sku}</strong><small>{i.sku}</small></div><div className="watchquantity"><strong>{i.quantity}</strong><small>on hand</small></div><span className={'stockbadge '+stockState(i).toLowerCase().replaceAll(' ','-')}>{stockState(i)}</span></div>)}</div>{!attention.length&&<p>No products flagged in the loaded inventory.</p>}<button className="secondary" onClick={()=>setTab('Inventory')}>View inventory <Icon id="arrow" size={16}/></button></section><section className="panel copilotcard"><span className="overline"><Icon id="AI assistant" size={16}/> NOVAMIND COPILOT</span><h2>Turn data into decisions.</h2><p>Ask about stock, product discovery, recorded sales and deterministic reorder insights.</p><div className="copilottools">{['Find products','Get inventory','Sales summary','Reorder insights'].map(q=><div key={q}><Icon id="shield" size={16}/>{q}</div>)}</div><small>{demoMode?'Preview only · live inference disabled':'Shop-scoped assistant · read-only tools'}</small><button onClick={()=>setTab('AI assistant')}>Open copilot <Icon id="arrow" size={16}/></button></section></div></>}
 {tab==='Inventory'&&<section className="panel inventory-panel">
  <div className="panelhead"><div><span className="overline">CATALOG AND STOCK</span><h2>Inventory records</h2><p>{filtered.length} of {items.length} SKUs</p></div><input aria-label="Filter inventory" placeholder="Search loaded inventory…" value={query} onChange={e=>setQuery(e.target.value)}/></div>
  <div className="filterbar"><label>Category <select value={category} onChange={e=>setCategory(e.target.value)}><option>All</option>{categories.map(c=><option key={c}>{c}</option>)}</select></label><label>Stock status <select value={stockFilter} onChange={e=>setStockFilter(e.target.value)}>{['All','Out of stock','Low stock','Healthy','Unknown'].map(c=><option key={c}>{c}</option>)}</select></label></div>
  <div className="tablewrap"><table><caption className="sr-only">Shop inventory with catalog details and reorder status</caption><thead><tr><th scope="col">SKU</th><th scope="col">Product</th><th scope="col">Category</th><th scope="col">Quantity</th><th scope="col">Reorder level</th><th scope="col">Status</th></tr></thead><tbody>{filtered.map(i=><tr key={i.sku}><td className="sku-cell">{i.sku}</td><td className="product-cell"><strong>{i.name||'Name unavailable'}</strong></td><td>{i.category||'Uncategorized'}</td><td className="number-cell">{i.quantity}</td><td className="number-cell">{i.reorder_level??'Not configured'}</td><td><span className={'stockbadge '+stockState(i).toLowerCase().replaceAll(' ','-')}>{stockState(i)}</span></td></tr>)}</tbody></table></div>
 </section>}
 {tab==='AI assistant'&&<div className="assistantgrid copilot-layout">

 <section className="panel chat copilot-chat">

 <div className="chathead">
   <div className="chatlogo"><Icon id="AI assistant" size={26}/></div>
   <div>
     <span className="overline">AGENTIC INTELLIGENCE WORKSPACE</span>
     <h2>NovaMind Copilot 2.0</h2>
     <p className="copilot-inline-meta"><span>{name(shop)}</span><span className="copilot-meta-separator" aria-hidden="true"/><span>{role}</span><span className="copilot-meta-separator" aria-hidden="true"/><span>Retail business intelligence</span></p>
   </div>
 </div>

 <div className="chips">
 {['Which products need replenishment?',
   'Summarize sales for the last 7 days',
   'Find milk products'].map(q=>
   <button className="secondary" key={q} disabled={busy||questionOutstanding}
     onClick={()=>setQuestion(q)}>{q}</button>
 )}
 </div>

 {submitted&&!demoMode&&<CopilotActivity
   shop={name(shop)}
   status={status}
   busy={busy}
   startedAt={questionStartedAt}
   finishedAt={questionFinishedAt}
   pollingPaused={pollingPaused}
   pauseReason={pauseReason}
 />}

 <CopilotConversation submitted={submitted} answer={answer}>
   <div className="message agentmessage">
     <strong>NovaMind copilot</strong>
     <p>{demoMode?'Demo preview. Sign in for live AI inference.':
       'Ask a question about your authorized '+name(shop)+' retail workspace.'}</p>
   </div>

   {submitted&&<div className="message usermessage">
     <strong className="copilot-inline-meta"><span>You</span><span className="copilot-meta-separator" aria-hidden="true"/><span>{name(shop)}</span></strong>
     <p>{submitted}</p>
   </div>}

   {submitted&&answer&&
     <CopilotReply key={answer} text={answer} shop={name(shop)}/>
   }

   {submitted&&!answer&&busy&&
     <div className="copilot-thinking">
       <span/><span/><span/>
       <small>Waiting for the command result</small>
     </div>
   }

   {submitted&&!answer&&!busy&&status==='COMPLETED'&&
     <p>Command completed without a displayed answer.</p>
   }
 </CopilotConversation>

 <div className="copilot-composer">
   <textarea aria-label="Business question"
     maxLength={1000} value={question} disabled={busy}
     onChange={e=>setQuestion(e.target.value)}
     placeholder={'Ask about your '+name(shop)+' shop...'}
     onKeyDown={e=>{
       if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){
         e.preventDefault();
         if(!demoMode&&!busy&&shop&&question.trim()&&!questionOutstanding)ask();
       }
     }}/>

   <div className="copilot-composer-bar">
     <small className="copilot-inline-meta"><span>{question.length}/1000</span><span className="copilot-meta-separator" aria-hidden="true"/><span>Ctrl + Enter to send</span></small>
     {busy&&questionOutstanding&&
       <button type="button"
         className="copilot-stop"
         onClick={stopQuestionPolling}
         title="Stop frontend polling. The AWS command may continue.">
         <StopIcon/>
         Stop waiting
       </button>
     }
     <button disabled={demoMode||busy||!shop||!question.trim()||questionOutstanding}
       onClick={ask}>
       {busy?'Processing':'Send question'} <Icon id="arrow" size={17}/>
     </button>
   </div>

   {demoMode&&<small>Live inference is disabled in demo mode.</small>}
 </div>

 </section>

 {submitted&&activeId&&!demoMode&&
   <div className="notice command">
     <span className="copilot-inline-meta"><span>Command: {activeId}</span><span className="copilot-meta-separator" aria-hidden="true"/><span>{status}</span></span>
     <button className="secondary" disabled={busy}
       onClick={checkQuestionStatus}>Check status</button>
   </div>
 }

 <details className="panel agentinfo copilot-capabilities">
   <summary>
     <span className="overline">CAPABILITIES</span>
     <h2>How the copilot works</h2>
   </summary>

   <div className="copilot-capability-grid">
   {[
     {a:'Understand',b:'Strands interprets your retail question.'},
     {a:'Retrieve',b:'AgentCore Gateway exposes authorized MCP tools.'},
     {a:'Calculate',b:'Python computes business metrics from DynamoDB.'},
     {a:'Respond',b:'Bedrock explains the retrieved results.'}
   ].map((r,i)=><div className="agentstep" key={r.a}>
       <span>{i+1}</span>
       <div><strong>{r.a}</strong><p>{r.b}</p></div>
     </div>)}
   </div>

   <div className="guardrail">
     <Icon id="shield"/>
     <p>Read-only assistant. Inventory mutations require a separate explicit confirmation.</p>
   </div>
 </details>

 </div>}
 {tab==='Transactions'&&<section className="panel workflow"><span className="overline">GOVERNED OPERATIONS</span><div className="flowsteps"><span>01 · Prepare</span><span>02 · Review</span><span>03 · Confirm</span></div><h2>Inventory movement</h2><p>Review the exact server-generated proposal before confirming a mutation.</p><fieldset disabled={!canWrite||busy}><label>Movement <select value={kind} onChange={e=>{setKind(e.target.value);setProposal(null);}}><option>SALE</option><option>RESTOCK</option><option>COUNT_ADJUSTMENT</option></select></label>{lines.map((l,i)=><div className="line" key={i}><input aria-label={`SKU ${i+1}`} placeholder="SKU" value={l.sku} onChange={e=>{setProposal(null);setLines(a=>a.map((x,j)=>j===i?{...x,sku:e.target.value}:x));}}/><input aria-label={`Quantity ${i+1}`} inputMode="decimal" value={l.quantity} onChange={e=>{setProposal(null);setLines(a=>a.map((x,j)=>j===i?{...x,quantity:e.target.value}:x));}}/><button className="secondary" disabled={lines.length===1} onClick={()=>{setProposal(null);setLines(a=>a.filter((_,j)=>i!==j));}}>Remove</button></div>)}<button className="secondary" disabled={lines.length>=25} onClick={()=>{setProposal(null);setLines(a=>[...a,{sku:'',quantity:'1'}]);}}>+ Add line</button> <button onClick={preview}>Review proposal</button></fieldset>{!canWrite&&<p>Inventory mutations require an active owner or editor membership in live mode.</p>}{proposal&&<div className="confirm"><span className="eyebrow">REVIEW REQUIRED</span><h3>Confirm exact movement</h3><pre>{JSON.stringify(proposal.proposal,null,2)}</pre><p>Expires: {proposal.confirmation_expires_at}</p><button disabled={busy||!canWrite||proposal.status!=='AWAITING_CONFIRMATION'||Date.parse(proposal.confirmation_expires_at||'')<=Date.now()} onClick={confirm}>Confirm movement</button> <button className="secondary" disabled={busy} onClick={()=>setProposal(null)}>Discard preview</button></div>}{status&&<p>Command status: {status}</p>}</section>}
 {tab==='Preferences'&&<section className="panel workflow"><span className="overline">PERSONALIZATION / PRIVACY</span><h2>AgentCore Memory preferences</h2><p>Optional presentation preferences only. Memory must be enabled in the deployed environment.</p><fieldset disabled={demoMode||busy||!shop}><label>Language <select value={prefs.language||''} onChange={e=>setPrefs(p=>({...p,language:(e.target.value||undefined) as Preferences['language']}))}><option value="">Default</option><option value="en">English</option><option value="hi">Hindi</option><option value="mr">Marathi</option></select></label><label>Response detail <select value={prefs.detail||''} onChange={e=>setPrefs(p=>({...p,detail:(e.target.value||undefined) as Preferences['detail']}))}><option value="">Default</option><option value="brief">Brief</option><option value="standard">Standard</option><option value="detailed">Detailed</option></select></label><div className="controls"><button className="secondary" onClick={()=>preferenceRequest('GET')}>Load</button><button onClick={()=>preferenceRequest('PUT',{preferences:prefs})}>Save</button><button className="secondary" onClick={()=>preferenceRequest('PUT',{preferences:{}})}>Clear preferences</button></div></fieldset><p>{prefStatus}</p></section>}
 {activeId&&!demoMode&&!(tab==='AI assistant'&&submitted)&&<div className="notice command"><span>Command: {activeId} · {status}</span><button className="secondary" disabled={busy} onClick={()=>submitted?checkQuestionStatus():void run(signal=>wait(activeId,signal))}>Check status</button></div>}<footer>NovaMind AI · Retail Business Intelligence · {demoMode?'Local demonstration':'Secure workspace'}</footer></main></div>;
}
// The landing route never fetches protected data or consumes OAuth state.
// The exact Cognito callback always mounts App, which owns PKCE validation.
const workspaceRoute=()=>location.pathname==='/auth/callback'||location.hash==='#workspace';
function SiteRouter(){
 const [workspace,setWorkspace]=useState(workspaceRoute);
 useEffect(()=>{const sync=()=>setWorkspace(workspaceRoute());window.addEventListener('hashchange',sync);window.addEventListener('popstate',sync);return()=>{window.removeEventListener('hashchange',sync);window.removeEventListener('popstate',sync);};},[]);
 useEffect(()=>{let frame=0;if(workspace){window.scrollTo(0,0);}else{frame=requestAnimationFrame(()=>{const target=location.hash.slice(1);if(target&&document.getElementById(target))document.getElementById(target)?.scrollIntoView({behavior:'instant'});else window.scrollTo(0,0);});}return()=>cancelAnimationFrame(frame);},[workspace]);
 return workspace?<App/>:<Landing/>;
}
createRoot(document.getElementById('root')!).render(<SiteRouter/>);
