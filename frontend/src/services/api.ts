import type { CalibrationRecord, DeviceStatus, Experiment, Measurement } from '../types/models';

const API = import.meta.env.VITE_API_BASE ?? '';
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers,
  });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
const post = <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => request<{status:string}>('/api/health'),
  ports: () => request<{port:string;description:string}[]>('/api/device/ports'),
  device: () => request<DeviceStatus>('/api/device/status'),
  connect: (port:string, baud=115200) => post<DeviceStatus>('/api/device/connect',{port,baud}),
  disconnect: () => post<DeviceStatus>('/api/device/disconnect'),
  setSamplingInterval: (interval_ms:number) => post<{status:string;interval_ms:number}>('/api/device/sampling-interval',{interval_ms}),
  rescanOneWire: () => post<{status:string}>('/api/device/rescan-onewire'),
  latest: () => request<Measurement|null>('/api/measurements/latest'),
  measurements: (params='') => request<Measurement[]>(`/api/measurements${params}`),
  experiments: () => request<Experiment[]>('/api/experiments'),
  createExperiment: (body:Partial<Experiment>) => post<Experiment>('/api/experiments',body),
  updateExperiment: (id:number, body:Partial<Experiment>) => request<Experiment>(`/api/experiments/${id}`,{method:'PUT',body:JSON.stringify(body)}),
  startExperiment: (id:number) => post<Experiment>(`/api/experiments/${id}/start`),
  stopExperiment: (id:number) => post<Experiment>(`/api/experiments/${id}/stop`),
  archiveExperiment: (id:number) => post(`/api/experiments/${id}/archive`),
  profiles: () => request<{name:string;values:Record<string,unknown>}[]>('/api/profiles'),
  saveProfile: (name:string, values:Record<string,unknown>) => post('/api/profiles',{name,values}),
  calibrations: () => request<CalibrationRecord[]>('/api/calibrations'),
  calibrate: (sensor:'ph'|'ec', points:[number,number][], unit?:string, metadata?:{temperature_c?:number;cell_constant?:number}) => post(`/api/calibrations/${sensor}`,{points,unit,...metadata}),
  verifyTemperature: (measured_c:number, reference_c:number) => post('/api/calibrations/temperature/verify',{measured_c,reference_c}),
  resetCalibration: (sensor:string) => post(`/api/calibrations/${sensor}/reset`),
  events: () => request<{ anomalies: Record<string,unknown>[]; device: Record<string,unknown>[] }>('/api/events'),
  simulateStart: (noise:number, seed:number, interval=1) => post('/api/simulation/start?noise='+noise+'&seed='+seed+'&interval_seconds='+interval),
  simulatePause: () => post('/api/simulation/pause'),
  simulateResume: () => post('/api/simulation/resume'),
  simulateStop: () => post('/api/simulation/stop'),
  simulateAnomaly: (enabled:boolean) => post('/api/simulation/anomaly?enabled='+enabled),
  simulateFault: (sensor:string, mode:string) => post(`/api/simulation/fault/${sensor}?mode=${mode}`),
  manual: (body:Record<string,unknown>) => post<Measurement>('/api/manual',body),
  replayUpload: (rows:Record<string,unknown>[]) => post('/api/replay/upload',rows),
  replayStatus: () => request<{status:string;index:number;total:number}>('/api/replay/status'),
  replayStart: (interval:number) => post('/api/replay/start?interval_seconds='+interval),
  replayPause: () => post('/api/replay/pause'), replayResume: () => post('/api/replay/resume'), replayStop: () => post('/api/replay/stop'),
  settings: () => request<Record<string,unknown>>('/api/settings'),
  saveSettings: (values:Record<string,unknown>) => request('/api/settings',{method:'PUT',body:JSON.stringify({values})}),
};
