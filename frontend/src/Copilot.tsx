import {useEffect,useRef,useState,type ReactNode} from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import './copilot.css';

type ActivityGlyph='spark'|'check'|'alert'|'pause';

function ActivityIcon({kind,size=22}:{kind:ActivityGlyph;size?:number}){
  const paths:Record<ActivityGlyph,string>={
    spark:'M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4L12 2z',
    check:'M5 12.5l4.2 4.2L19 7',
    alert:'M12 3l9 17H3L12 3zm0 6v5m0 3v.1',
    pause:'M8 6v12m8-12v12',
  };
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
    strokeLinejoin="round"><path d={paths[kind]}/></svg>;
}

function MetaSeparator(){return <span className="copilot-meta-separator" aria-hidden="true"/>;}

export function StopIcon(){
  return <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24">
    <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/>
  </svg>;
}

export function CopilotReply({text,shop}:{text:string;shop:string}){
  const [copy,setCopy]=useState('Copy response');
  async function copyAnswer(){
    try{await navigator.clipboard.writeText(text);setCopy('Copied');}
    catch{setCopy('Copy unavailable');}
  }
  return <article className="message agentmessage copilot-answer">
    <div className="copilot-answer-head">
      <div><strong>NovaMind Copilot</strong>
        <small className="copilot-inline-meta"><span>{shop}</span><MetaSeparator/><span>Business intelligence</span></small>
      </div>
      <button className="secondary" onClick={copyAnswer}>{copy}</button>
    </div>
    <div className="copilot-markdown">
      <Markdown remarkPlugins={[remarkGfm]} skipHtml components={{
        table:({children})=><div className="copilot-table" role="region" aria-label="Business report table" tabIndex={0}><table>{children}</table></div>,
        a:({children})=><span>{children}</span>,img:()=>null
      }}>{text}</Markdown>
    </div>
  </article>;
}

export function CopilotConversation({children,submitted,answer}:{children:ReactNode;submitted:string;answer:string}){
  const ref=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const el=ref.current;if(!el)return;
    const report=el.querySelector<HTMLElement>('.copilot-answer');
    el.scrollTop=answer&&report?Math.max(0,report.offsetTop-12):el.scrollHeight;
  },[submitted,answer]);
  return <div ref={ref} className={'conversation copilot-conversation'+(answer?' is-expanded':'')} aria-live="polite">{children}</div>;
}

export function CopilotActivity({shop,status,busy,startedAt,finishedAt,pollingPaused,pauseReason}:{
  shop:string;status:string;busy:boolean;startedAt:number|null;finishedAt:number|null;
  pollingPaused:boolean;pauseReason:'manual'|'timeout'|'error'|null;
}){
  const [now,setNow]=useState(Date.now);
  const completed=status==='COMPLETED',failed=status==='FAILED';
  const terminal=completed||failed||status==='AWAITING_CONFIRMATION';
  const accepted=Boolean(status&&status!=='Submitting'),processing=status==='PROCESSING';
  const active=busy&&!terminal&&!pollingPaused;
  useEffect(()=>{
    setNow(Date.now());if(!active||!startedAt)return;
    const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);
  },[startedAt,active]);
  const seconds=startedAt?Math.max(0,Math.floor(((finishedAt??now)-startedAt)/1000)):0;
  const elapsed=`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;
  const steps=[
    {title:'Request accepted',state:accepted?'done':active?'running':'pending'},
    {title:'Agent processing',state:completed?'done':failed?'failed':pollingPaused?'paused':processing?'running':'pending'},
    {title:'Response ready',state:completed?'done':failed?'failed':'pending'}
  ];
  const note=pauseReason==='manual'
    ? 'Frontend polling is paused. The AWS command was not cancelled; use Check status to resume.'
    : pauseReason==='timeout'
      ? 'Automatic polling reached its limit. AWS execution may continue; use Check status to resume.'
      : pauseReason==='error'
        ? 'Frontend polling stopped after a request error. AWS execution may continue; use Check status.'
        : 'Tracks reported backend command states. Individual tool stages are not measured.';
  return <section className={'copilot-activity '+(active?'is-running':'')+(pollingPaused?' is-paused':'')}>
    <div className="copilot-activity-head">
      <div className="copilot-orb" aria-hidden="true"><i/><ActivityIcon kind={pollingPaused?'pause':'spark'} size={28}/></div>
      <div className="copilot-activity-title">
        <span className="overline">LIVE AGENT ACTIVITY</span>
        <strong>{completed?'Analysis completed':failed?'Command failed':pollingPaused?'Waiting paused':processing?'Analyzing retail data':status==='Submitting'?'Submitting question':'Command tracking'}</strong>
        <small className="copilot-inline-meta"><span>{shop}</span><MetaSeparator/><span>Amazon Bedrock</span><MetaSeparator/><span>AgentCore</span><MetaSeparator/><span>MCP</span></small>
      </div>
      <div className="copilot-activity-meta">
        <span role="status">{status||'Submitting'}{pollingPaused?' · POLLING PAUSED':''}</span>
        <small>{elapsed} elapsed</small>
      </div>
    </div>
    <div className={'copilot-progress '+(completed?'complete':failed?'failed':pollingPaused?'paused':'')}>{active&&<i/>}</div>
    <div className="copilot-steps">
      {steps.map((step,i)=><div className={'copilot-step '+step.state} key={step.title}>
        <b>{step.state==='done'?<ActivityIcon kind="check" size={15}/>:step.state==='failed'?<ActivityIcon kind="alert" size={15}/>:step.state==='paused'?<ActivityIcon kind="pause" size={15}/>:i+1}</b>
        <span>{step.title}</span>
      </div>)}
    </div>
    <small className="copilot-telemetry-note">{note}</small>
  </section>;
}
