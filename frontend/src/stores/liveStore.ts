import { create } from 'zustand';
import type { DeviceEvent, DeviceStatus, Measurement, Source } from '../types/models';

interface LiveState {
  source: Source; measurement: Measurement|null; history: Measurement[]; events: DeviceEvent[];
  device: DeviceStatus|null; socketState: 'connecting'|'live'|'reconnecting'|'offline'; displayPaused: boolean;
  setSource: (source:Source)=>void; setMeasurement:(measurement:Measurement)=>void;
  setDevice:(device:DeviceStatus)=>void; setSocketState:(state:LiveState['socketState'])=>void;
  addEvent:(event:DeviceEvent)=>void; togglePause:()=>void; clearHistory:()=>void;
}
export const useLiveStore = create<LiveState>((set)=>({
  source:'hardware', measurement:null, history:[], events:[], device:null, socketState:'connecting', displayPaused:false,
  setSource:(source)=>set({source}), setDevice:(device)=>set({device}), setSocketState:(socketState)=>set({socketState}),
  setMeasurement:(measurement)=>set((state)=>({measurement:measurement.source===state.source?measurement:state.measurement,history:state.displayPaused?state.history:[...state.history,measurement].slice(-1800)})),
  addEvent:(event)=>set((state)=>({events:[event,...state.events].slice(0,120)})),
  togglePause:()=>set((state)=>({displayPaused:!state.displayPaused})), clearHistory:()=>set({history:[]}),
}));
