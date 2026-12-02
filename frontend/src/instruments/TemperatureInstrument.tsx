import { motion } from 'framer-motion';
import { StatusPill } from '../components/StatusPill';

export function TemperatureInstrument({value,expected,tolerance,status,statusLabel}:{value:number|null;expected:number|null;tolerance:number|null;status:string;statusLabel?:string}) {
  const min=-10,max=60,range=max-min,clamp=(n:number)=>Math.max(0,Math.min(1,(n-min)/range));
  const fill=value===null?0:clamp(value)*160;
  const expY=expected===null?null:176-clamp(expected)*160;
  const tolTop=expected===null||tolerance===null?null:176-clamp(expected+tolerance)*160;
  const tolBottom=expected===null||tolerance===null?null:176-clamp(expected-tolerance)*160;
  return <section className="instrument temp-instrument">
    <header className="instrument-head"><div><span className="eyebrow">THERMAL RESPONSE</span><h2>Temperature</h2></div><span className="instrument-code">SENSOR · T-03</span></header>
    <div className="thermo-stage"><svg viewBox="0 0 100 210" role="img" aria-label={`Thermometer reading ${value===null?'unavailable':`${value.toFixed(2)} degrees Celsius`}`}>
      <defs><linearGradient id="thermo-fill" x1="0" x2="0" y1="1" y2="0"><stop stopColor="#e98770"/><stop offset="1" stopColor="#efc07a"/></linearGradient><clipPath id="tube-clip"><rect x="37" y="15" width="26" height="160" rx="13"/></clipPath></defs>
      {tolTop!==null&&tolBottom!==null&&<rect x="33" y={tolTop} width="34" height={Math.max(2,tolBottom-tolTop)} fill="#62d9cb" opacity=".15"/>}
      <rect x="37" y="15" width="26" height="160" rx="13" fill="#0b1219" stroke="#465361" strokeWidth="2"/>
      {value!==null&&<motion.rect clipPath="url(#tube-clip)" x="42" y={176-fill} width="16" height={fill+10} rx="8" fill="url(#thermo-fill)" animate={{y:176-fill,height:fill+10}} transition={{type:'spring',stiffness:55,damping:16}}/>}
      <circle cx="50" cy="177" r="20" fill="#e89176" stroke="#f2be80" strokeWidth="3"/>
      {Array.from({length:8},(_,i)=>{const y=20+i*21;return <g key={i}><line x1="67" y1={y} x2={i%2===0?78:73} y2={y} stroke="#72808c"/><text x="81" y={y+3} fill="#788795" fontSize="7">{60-i*10}</text></g>})}
      {expY!==null&&<line x1="28" x2="71" y1={expY} y2={expY} stroke="#edf3f8" strokeDasharray="3 3"/>}
      <text x="91" y="22" fill="#91a0ae" fontSize="7">°C</text>
    </svg><div className="thermo-reading"><strong>{value===null?'--':value.toFixed(2)}</strong><small>°C</small><StatusPill status={status} label={statusLabel}/></div></div>
    <div className="instrument-footer"><div><span>EXPECTED</span><b>{expected===null?'—':`${expected.toFixed(1)} °C`}</b></div><div><span>RESIDUAL</span><b>{value===null||expected===null?'—':`${value-expected>=0?'+':''}${(value-expected).toFixed(2)} °C`}</b></div><div><span>TOLERANCE</span><b>{tolerance===null?'—':`±${tolerance} °C`}</b></div></div>
  </section>;
}
