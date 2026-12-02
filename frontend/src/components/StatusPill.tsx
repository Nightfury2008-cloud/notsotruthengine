import { Activity, AlertTriangle, CheckCircle2, CircleOff, PlugZap } from 'lucide-react';
import type { Status } from '../types/models';
import type { ReactNode } from 'react';

const icons:Record<string,ReactNode>={
  NORMAL:<CheckCircle2 size={14}/>, ANOMALY:<AlertTriangle size={14}/>,
  SENSOR_ERROR:<CircleOff size={14}/>, SIGNAL_INVALID:<CircleOff size={14}/>, SIGNAL_REQUIRES_INSPECTION:<AlertTriangle size={14}/>, SENSOR_NOT_DETECTED:<CircleOff size={14}/>,
  NO_DATA:<Activity size={14}/>, UNCALIBRATED:<Activity size={14}/>,
  DEVICE_DISCONNECTED:<PlugZap size={14}/>, 'SENSOR ERROR':<CircleOff size={14}/>,
  'DEVICE DISCONNECTED':<PlugZap size={14}/>, 'INSUFFICIENT DATA':<Activity size={14}/>,
};
export function StatusPill({status,label}:{status:Status|string;label?:string}) {
  const tone=status==='NORMAL'?'good':status==='ANOMALY'?'bad':['SENSOR_ERROR','SIGNAL_INVALID','SIGNAL_REQUIRES_INSPECTION','SENSOR_NOT_DETECTED','NO_DATA','UNCALIBRATED','DEVICE_DISCONNECTED','SENSOR ERROR','DEVICE DISCONNECTED'].includes(status)?'warn':'muted';
  return <span className={`status-pill ${tone}`}>{icons[status]??<Activity size={14}/>}<span>{label??status.replaceAll('_',' ')}</span></span>;
}
