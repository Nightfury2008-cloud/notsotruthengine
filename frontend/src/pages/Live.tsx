import { useMemo, useState } from 'react';
import { Download, Pause, Play, RotateCcw } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import { useLiveStore } from '../stores/liveStore';
import { TelemetryChart } from '../charts/TelemetryChart';
import type { Parameter } from '../types/models';
import { mergeMeasurements } from '../utils/measurements';
import { StatusPill } from '../components/StatusPill';

const sensors:[Parameter,string][]=[['ph','pH'],['ec','Conductivity'],['temperature','Temperature']];
export default function Live(){
  const history=useLiveStore((s)=>s.history);const latest=useLiveStore((s)=>s.measurement);const paused=useLiveStore((s)=>s.displayPaused);const togglePause=useLiveStore((s)=>s.togglePause);const clear=useLiveStore((s)=>s.clearHistory);const socketState=useLiveStore((s)=>s.socketState);
  const source=useLiveStore((s)=>s.source);const [sensor,setSensor]=useState<Parameter>('ph');const [range,setRange]=useState('15m');const initial=useQuery({queryKey:['measurements','live',source],queryFn:()=>api.measurements(`?source=${source}&limit=1500`)});
  const data=mergeMeasurements(initial.data,history).filter((m)=>m.source===source);const visible=useMemo(()=>{const mins:Record<string,number>={'1m':1,'5m':5,'15m':15,'1h':60};const span=mins[range]??60;return data.filter((m)=>Date.now()-new Date(m.timestamp).getTime()<=span*60_000)},[data,range]);
  const exportCsv=()=>{const head='timestamp,source,ph,ec,temperature,status\n';const body=visible.map(m=>[m.timestamp,m.source,m.ph??'',m.ec??'',m.temperature??'',m.detection?.overall_status??''].join(',')).join('\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([head+body],{type:'text/csv'}));a.download='cte-live-measurements.csv';a.click();URL.revokeObjectURL(a.href)};
  return <div className="page-content"><div className="page-title-row"><div><span className="eyebrow">REAL-TIME ACQUISITION</span><h1>Live monitor</h1><p>Display pause does not stop serial acquisition or database recording.</p></div><div className="action-row"><button className="button button-quiet" onClick={togglePause}>{paused?<Play size={15}/>:<Pause size={15} />}{paused?'Resume display':'Pause display'}</button><button className="button button-quiet" onClick={clear}><RotateCcw size={15}/>Clear view</button><button className="button button-primary" onClick={exportCsv}><Download size={15}/>Export view</button></div></div>
    <div className="live-summary">{sensors.map(([key,name])=>{const r=latest?.detection?.parameters?.[key];return <div className="live-value" key={key}><span>{name}</span><strong>{latest?.[key]===null||latest?.[key]===undefined?'--':latest[key]?.toFixed(key==='ec'?1:2)}</strong><small><StatusPill status={r?.status??'INSUFFICIENT DATA'}/></small></div>})}<div className="live-value connection-value"><span>TRANSPORT</span><strong>{socketState.toUpperCase()}</strong><small>{latest?.timestamp?new Date(latest.timestamp).toLocaleTimeString():'No telemetry'}</small></div></div>
    <div className="toolbar-strip"><div className="segmented-control">{sensors.map(([key,name])=><button className={sensor===key?'selected':''} key={key} onClick={()=>setSensor(key)}>{name}</button>)}</div><div className="segmented-control">{[['1m','1 min'],['5m','5 min'],['15m','15 min'],['1h','1 hour']].map(([id,label])=><button key={id} className={range===id?'selected':''} onClick={()=>setRange(id)}>{label}</button>)}</div></div>
    <div className="panel live-chart-panel"><TelemetryChart data={visible} parameter={sensor} height={470}/></div>
    <div className="panel"><div className="panel-heading"><div><span className="eyebrow">LATEST SAMPLE</span><h2>Sensor integrity</h2></div></div><div className="sensor-health-grid">{sensors.map(([key,name])=>{const health=latest?.sensor_health?.[key];const status=latest?.detection?.parameters?.[key]?.status??'INSUFFICIENT DATA';return <article className="sensor-health" key={key}><span className={`signal-dot ${latest?.validity?.[key]?'online':'error'}`}/><div><b>{name} sensor</b><small>{health?.label??(latest?.validity?.[key]?'SIGNAL VALID':'SIGNAL INVALID')}{health?.error_code?` · ${health.error_code}`:''}</small></div><StatusPill status={status} label={health?.status==='ONLINE'?undefined:health?.label}/></article>})}</div></div>
  </div>;
}
