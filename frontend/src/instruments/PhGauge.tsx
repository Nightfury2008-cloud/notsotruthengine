import { motion } from 'framer-motion';
import { StatusPill } from '../components/StatusPill';

function point(value:number, radius=105) {
  const angle=Math.PI-(Math.max(0,Math.min(14,value))/14)*Math.PI;
  return {x:130+radius*Math.cos(angle),y:128-radius*Math.sin(angle)};
}
export function PhGauge({value,expected,tolerance,status,statusLabel}:{value:number|null;expected:number|null;tolerance:number|null;status:string;statusLabel?:string}) {
  const actual=value??0, marker=point(actual,88), expectedPoint=expected===null?null:point(expected,101);
  const start=point(0),end=point(14);
  return <section className="instrument ph-instrument">
    <header className="instrument-head"><div><span className="eyebrow">ACIDITY / ALKALINITY</span><h2>pH signal</h2></div><div className="instrument-head-meta"><span className="instrument-code">SENSOR · PH-01</span><StatusPill status={status} label={statusLabel}/></div></header>
    <div className="ph-dial">
      <svg viewBox="0 0 260 155" role="img" aria-label={`pH scale; current ${value??'unavailable'}, expected ${expected??'not configured'}`}>
        <defs><linearGradient id="ph-spectrum" x1="0" x2="1"><stop stopColor="#ff777d"/><stop offset=".45" stopColor="#edbd74"/><stop offset=".52" stopColor="#63d5a0"/><stop offset="1" stopColor="#6b9fff"/></linearGradient></defs>
        <path d={`M ${start.x} ${start.y} A 105 105 0 0 1 ${end.x} ${end.y}`} fill="none" stroke="#26323d" strokeWidth="15" strokeLinecap="round"/>
        <path d={`M ${start.x} ${start.y} A 105 105 0 0 1 ${end.x} ${end.y}`} fill="none" stroke="url(#ph-spectrum)" strokeWidth="8" strokeLinecap="round" opacity=".92"/>
        {Array.from({length:15},(_,i)=>{const p=point(i,116),q=point(i,105);return <g key={i}><line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke="#82909e" strokeWidth="1"/><text x={point(i,130).x} y={point(i,130).y+3} fill="#81909e" fontSize="8" textAnchor="middle">{i}</text></g>})}
        {expectedPoint&&<line x1="130" y1="128" x2={expectedPoint.x} y2={expectedPoint.y} stroke="#edf3f8" strokeWidth="2" strokeDasharray="3 4"/>}
        {value!==null&&<motion.line initial={false} animate={{x2:marker.x,y2:marker.y}} transition={{type:'spring',stiffness:70,damping:18}} x1="130" y1="128" x2={marker.x} y2={marker.y} stroke="#f5f8fa" strokeWidth="2.5"/>}
        <circle cx="130" cy="128" r="6" fill="#eff6fb" stroke="#091017" strokeWidth="3"/>
      </svg>
      <div className="dial-reading"><strong>{value===null?'--':value.toFixed(2)}</strong><small>pH</small></div>
    </div>
    <div className="instrument-footer"><div><span>EXPECTED</span><b>{expected===null?'—':expected.toFixed(2)}</b></div><div><span>RESIDUAL</span><b className={value!==null&&expected!==null&&Math.abs(value-expected)>(tolerance??0)?'text-danger':''}>{value===null||expected===null?'—':`${value-expected>=0?'+':''}${(value-expected).toFixed(2)}`}</b></div><div><span>TOLERANCE</span><b>{tolerance===null?'—':`±${tolerance.toFixed(2)}`}</b></div></div>
    <div className="ph-spectrum"><span>ACIDIC</span><div className="spectrum-bar"><i style={{left:`${(value??0)/14*100}%`}}/></div><span>ALKALINE</span></div>
  </section>;
}
