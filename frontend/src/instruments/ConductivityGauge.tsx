import { Activity } from 'lucide-react';
import { StatusPill } from '../components/StatusPill';

export function ConductivityGauge({value,expected,tolerance,unit='µS/cm',status,statusLabel,history=[]}:{value:number|null;expected:number|null;tolerance:number|null;unit?:string;status:string;statusLabel?:string;history?:number[]}) {
  const max=Math.max(1,expected===null?0:expected*1.5,(value??0)*1.15,expected===null?0:(expected+(tolerance??0))*1.15);
  const pct=Math.max(0,Math.min(100,(value??0)/max*100));
  const line=history.length?history:[]; const points=line.map((n,i)=>`${line.length<2?50:i/(line.length-1)*100},${34-(n/max)*30}`).join(' ');
  return <section className="instrument ec-instrument">
    <header className="instrument-head"><div><span className="eyebrow">IONIC CONDUCTANCE</span><h2>Conductivity</h2></div><div className="instrument-head-meta"><span className="instrument-code">SENSOR · EC-02</span><StatusPill status={status} label={statusLabel}/></div></header>
    <div className="ec-display"><div className="ec-number"><strong>{value===null?'--':value.toLocaleString(undefined,{maximumFractionDigits:1})}</strong><span>{unit}</span></div><div className="ec-orbit"><div className="orbit-ring"/><div className="orbit-ring inner"/><div className="orbit-core"><Activity size={19}/></div><span className="orbit-dot" style={{transform:`rotate(${pct*2.6}deg) translateX(48px)`}}/></div></div>
    <div className="meter-track"><i style={{width:`${pct}%`}}/></div>
    <div className="ec-stats"><div><span>EXPECTED</span><b>{expected===null?'—':`${expected.toLocaleString()} ${unit}`}</b></div><div><span>RESIDUAL</span><b>{value===null||expected===null?'—':`${value-expected>=0?'+':''}${(value-expected).toFixed(1)}`}</b></div></div>
    <svg className="ec-spark" viewBox="0 0 100 38" preserveAspectRatio="none" aria-label="Recent conductivity trend"><polyline points={points} fill="none" stroke="#62d9cb" strokeWidth="1.5" vectorEffect="non-scaling-stroke"/></svg>
    <div className="ec-scale"><span>0</span><span>PROFILE-SCALED · {statusLabel??status.replaceAll('_',' ')}</span><span>{max.toLocaleString()} {unit}</span></div>
    <span className="sr-only">Tolerance {tolerance===null?'not set':`${tolerance} ${unit}`}</span>
  </section>;
}
