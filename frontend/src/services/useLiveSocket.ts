import { useEffect } from 'react';
import { useLiveStore } from '../stores/liveStore';
import type { DeviceEvent, Measurement } from '../types/models';

export function useLiveSocket() {
  const setMeasurement = useLiveStore((s)=>s.setMeasurement);
  const addEvent = useLiveStore((s)=>s.addEvent);
  const setSocketState = useLiveStore((s)=>s.setSocketState);
  useEffect(()=>{
    let stopped=false; let socket:WebSocket|undefined; let timer:number|undefined; let retry=1000;
    const connect=()=>{
      if(stopped) return;
      setSocketState(socket?'reconnecting':'connecting');
      const scheme=location.protocol==='https:'?'wss:':'ws:';
      socket=new WebSocket(`${scheme}//${location.host}/ws/live`);
      socket.onopen=()=>{retry=1000;setSocketState('live')};
      socket.onmessage=(event)=>{
        try { const message=JSON.parse(event.data) as Measurement|DeviceEvent;
          if(message.type==='measurement') {
            const sample=message as Measurement;setMeasurement(sample);
            sample.events?.forEach(addEvent);
          }
          else if(message.type==='device_event') addEvent(message as DeviceEvent);
        } catch { /* Ignore malformed server messages; the API logs the origin. */ }
      };
      socket.onerror=()=>setSocketState('reconnecting');
      socket.onclose=()=>{setSocketState('reconnecting'); if(!stopped){timer=window.setTimeout(connect,retry);retry=Math.min(retry*2,15000)}};
    };
    connect();
    return ()=>{stopped=true;if(timer)window.clearTimeout(timer);socket?.close();setSocketState('offline')};
  },[addEvent,setMeasurement,setSocketState]);
}
