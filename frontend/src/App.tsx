import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useLiveSocket } from './services/useLiveSocket';
import { AppShell } from './layout/AppShell';

const Overview=lazy(()=>import('./pages/Overview'));
const Live=lazy(()=>import('./pages/Live'));
const Experiments=lazy(()=>import('./pages/Experiments'));
const Calibration=lazy(()=>import('./pages/Calibration'));
const Analysis=lazy(()=>import('./pages/Analysis'));
const HistoryPage=lazy(()=>import('./pages/HistoryPage'));
const Device=lazy(()=>import('./pages/Device'));
const Topology=lazy(()=>import('./pages/Topology'));
const Simulation=lazy(()=>import('./pages/Simulation'));
const Manual=lazy(()=>import('./pages/Manual'));
const Replay=lazy(()=>import('./pages/Replay'));
const SettingsPage=lazy(()=>import('./pages/SettingsPage'));

export default function App(){
  useLiveSocket();
  return <Suspense fallback={<div className="page-loading" role="status">Loading workspace…</div>}><Routes><Route element={<AppShell/>}>
    <Route index element={<Overview/>}/><Route path="live" element={<Live/>}/>
    <Route path="experiments" element={<Experiments/>}/><Route path="calibration" element={<Calibration/>}/>
    <Route path="analysis" element={<Analysis/>}/><Route path="history" element={<HistoryPage/>}/>
    <Route path="device" element={<Device/>}/><Route path="topology" element={<Topology/>}/>
    <Route path="simulation" element={<Simulation/>}/><Route path="manual" element={<Manual/>}/>
    <Route path="replay" element={<Replay/>}/><Route path="settings" element={<SettingsPage/>}/>
    <Route path="*" element={<Navigate to="/" replace/>}/>
  </Route></Routes></Suspense>;
}
