import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { Activity, Beaker, Bell, ChevronLeft, ChevronRight, FlaskConical, Gauge, History, LayoutDashboard, Menu, Network, Radio, Settings, ShieldAlert, SlidersHorizontal, Sparkles, Usb, X } from 'lucide-react';
import { motion } from 'framer-motion';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import { useLiveStore } from '../stores/liveStore';
import type { Source } from '../types/models';

const nav=[
  {label:'Overview',items:[['Overview','/',LayoutDashboard]]},
  {label:'Laboratory',items:[['Live monitor','/live',Activity],['Experiments','/experiments',FlaskConical],['Calibration','/calibration',SlidersHorizontal]]},
  {label:'Analytics',items:[['Detection analysis','/analysis',ShieldAlert],['History & reports','/history',History]]},
  {label:'Hardware',items:[['Device manager','/device',Usb],['Circuit topology','/topology',Network]]},
  {label:'Tools',items:[['Simulation lab','/simulation',Sparkles],['CSV replay','/replay',Gauge],['Manual entry','/manual',Beaker]]},
  {label:'System',items:[['Settings','/settings',Settings]]},
] as const;
const titles:Record<string,string>={'/':'Physical integrity monitoring','/live':'Live monitor','/experiments':'Experiment management','/calibration':'Sensor calibration','/analysis':'Detection analysis','/history':'History & reports','/device':'Device manager','/topology':'Circuit & topology','/simulation':'Simulation lab','/replay':'CSV replay','/manual':'Manual measurement','/settings':'System settings'};

export function AppShell(){
  const [collapsed,setCollapsed]=useState(false); const [mobileOpen,setMobileOpen]=useState(false); const [showNotifications,setShowNotifications]=useState(false);
  const location=useLocation(); const query=useQueryClient();
  const {source,setSource,device:liveDevice,measurement}=useLiveStore();
  const liveEvents=useLiveStore((s)=>s.events);
  const socketState=useLiveStore((s)=>s.socketState);
  const deviceQuery=useQuery({queryKey:['device'],queryFn:api.device,refetchInterval:5000});
  const latestQuery=useQuery({queryKey:['latest',source],queryFn:()=>api.measurements(`?source=${source}&limit=1`),refetchInterval:5000});
  const experimentsQuery=useQuery({queryKey:['experiments'],queryFn:api.experiments});
  const active=experimentsQuery.data?.find((e)=>e.active===1);
  const current=(measurement?.source===source?measurement:null)??latestQuery.data?.at(-1)??null;
  const device=deviceQuery.data??liveDevice;
  const simulationMutation=useMutation({mutationFn:(enabled:boolean)=>enabled?api.simulateStart(.002,7):api.simulateStop(),onSuccess:()=>query.invalidateQueries({queryKey:['device']})});
  const changeSource=(next:Source)=>{setSource(next);if(next==='simulation')simulationMutation.mutate(true);else if(source==='simulation')simulationMutation.mutate(false);if(source==='csv_replay'&&next!=='csv_replay')void api.replayStop()};
  const connected=device?.state==='connected';
  const pageTitle=titles[location.pathname]??'Chemical Truth Engine';
  return <div className={`app-shell ${collapsed?'sidebar-collapsed':''}`}>
    <aside className={`sidebar ${mobileOpen?'mobile-open':''}`}>
      <div className="brand-row"><div className="brand-mark"><FlaskConical size={19}/><i/></div>{!collapsed&&<div className="brand-copy"><b>CHEMICAL TRUTH</b><span>ENGINE <em>2.0</em></span></div>}<button className="icon-button sidebar-collapse" onClick={()=>setCollapsed(!collapsed)} aria-label={collapsed?'Expand navigation':'Collapse navigation'}>{collapsed?<ChevronRight size={16}/>:<ChevronLeft size={16}/>}</button><button className="icon-button mobile-close" onClick={()=>setMobileOpen(false)} aria-label="Close navigation"><X size={18}/></button></div>
      <div className="project-tag">LET CHEMISTRY VERIFY THE COMPUTER</div>
      <nav className="side-nav" aria-label="Main navigation">{nav.map((group)=><div className="nav-group" key={group.label}><span className="nav-label">{!collapsed&&group.label}</span>{group.items.map(([name,path,Icon])=><NavLink to={path} end={path==='/'} key={path} className={({isActive})=>`nav-link ${isActive?'active':''}`} title={collapsed?name:undefined} onClick={()=>setMobileOpen(false)}><Icon size={17} strokeWidth={1.7}/>{!collapsed&&<span>{name}</span>}{!collapsed&&path==='/analysis'&&current?.detection?.overall_status==='ANOMALY'&&<i className="nav-alert"/>}</NavLink>)}</div>)}</nav>
      {!collapsed&&<div className="sidebar-bottom"><div className="sidebar-device"><span className={`signal-dot ${connected?'online':device?.state==='error'?'error':''}`}/><div><b>{connected?'DEVICE ONLINE':device?.state==='error'?'DEVICE ERROR':'DEVICE OFFLINE'}</b><small>{device?.port??'USB serial not connected'}</small></div><Radio size={15}/></div><span className="sidebar-version">LOCAL SYSTEM · OFFLINE READY</span></div>}
    </aside>
    {mobileOpen&&<button className="mobile-scrim" aria-label="Close menu" onClick={()=>setMobileOpen(false)}/>}
    <main className="main-area">
      <header className="topbar"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={()=>setMobileOpen(true)}><Menu size={19}/></button><div className="breadcrumb"><span>CHEMICAL TRUTH</span><b>/</b><strong>{pageTitle}</strong></div><div className="topbar-right"><div className="active-experiment"><span className="signal-dot"/><span>{active?.name??'NO ACTIVE EXPERIMENT'}</span></div><div className="connection-state"><span className={`signal-dot ${connected?'online':device?.state==='error'?'error':''}`}/><span>{connected?'CONNECTED':device?.state?.toUpperCase()??'DISCONNECTED'}</span></div><label className="source-select"><span className={`source-dot ${source}`}/><select aria-label="Active measurement source" value={source} onChange={(e)=>changeSource(e.target.value as Source)}><option value="hardware">REAL HARDWARE</option><option value="simulation">SIMULATION</option><option value="manual">MANUAL INPUT</option><option value="csv_replay">CSV REPLAY</option></select></label><button className="icon-button top-icon" aria-label="Notifications" aria-expanded={showNotifications} onClick={()=>setShowNotifications(!showNotifications)}><Bell size={17}/>{liveEvents.length>0&&<i className="notification-dot"/>}</button><NavLink to="/settings" className="icon-button top-icon" aria-label="Settings"><Settings size={17}/></NavLink></div>{showNotifications&&<div className="notification-popover"><h3>Recent notifications</h3>{liveEvents.length?liveEvents.slice(0,12).map((event,i)=><div className="notification-item" key={`${event.timestamp}-${i}`}>{event.message}<small>{event.category.toUpperCase()} · {new Date(event.timestamp).toLocaleString()}</small></div>):<p>No live events received. Backend events remain available in History.</p>}</div>}</header>
      {source==='simulation'&&<div className="simulation-ribbon"><Sparkles size={14}/> SIMULATION MODE <span>· Synthetic measurements are labeled and stored separately from hardware</span></div>}
      {(device?.error||simulationMutation.error)&&<div className="global-warning"><span>{device?.error??simulationMutation.error?.message}</span></div>}
      <motion.div className="page-viewport" key={location.pathname} initial={{opacity:0,y:7}} animate={{opacity:1,y:0}} transition={{duration:.18}}><Outlet context={{current,device,source,socketState}}/></motion.div>
      <footer className="app-footer"><span>CTE / 2.0.0</span><span>PHYSICAL MEASUREMENT · DETERMINISTIC ANALYSIS</span><span>{current?.timestamp?new Date(current.timestamp).toLocaleTimeString(): 'WAITING FOR TELEMETRY'}</span></footer>
    </main>
  </div>;
}
