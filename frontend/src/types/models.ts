export type Source = 'hardware' | 'simulation' | 'manual' | 'csv_replay';
export type Parameter = 'ph' | 'ec' | 'temperature';
export type Status = 'NORMAL' | 'ANOMALY' | 'SENSOR_ERROR' | 'NO_DATA' | 'DEVICE_DISCONNECTED' | 'UNCALIBRATED' | 'INSUFFICIENT DATA' | 'SIGNAL_INVALID' | 'SIGNAL_REQUIRES_INSPECTION' | 'SENSOR_NOT_DETECTED';

export interface SensorHealthDetail {
  status: string;
  label: string;
  valid?: boolean;
  calibrated?: boolean;
  acquisition_ok?: boolean;
  signal_state?: string | null;
  error_code?: string | null;
  raw_adc?: number | null;
  raw_min?: number | null;
  raw_max?: number | null;
  raw_stddev?: number | null;
  millivolts?: number | null;
  voltage_v?: number | null;
  pin?: number | null;
  diagnostics?: Record<string, any>;
}

export interface ParameterResult {
  parameter: Parameter; expected: number | null; actual: number | null; tolerance: number | null;
  residual: number | null; status: Status | string; explanation: string;
}
export interface Detection {
  overall_status: Status | string; timestamp: string;
  parameters: Record<Parameter, ParameterResult>; explanation: string;
}
export interface Measurement {
  type?: string; id?: number; seq?: number; timestamp: string; source: Source;
  ph: number | null; ec: number | null; temperature: number | null;
  validity: Record<Parameter, boolean>; calibrated: Record<'ph' | 'ec', boolean>;
  detection: Detection; expected: Record<Parameter, number | null>;
  tolerances: Record<Parameter, number | null>; experiment?: { id: number | null; name: string | null };
  errors?: Record<string, string | null>;
  diagnostics?: Record<string, any>;
  sensor_health?: Record<Parameter, SensorHealthDetail>;
  events?: DeviceEvent[];
}
export interface Experiment {
  id: number; name: string; profile: string; description: string; expected: Record<Parameter, number | null>;
  tolerances: Record<Parameter, number | null>; units: { ec?: string }; active: number; status: string;
  created_at: string; started_at?: string | null; ended_at?: string | null; measurement_count: number;
}
export interface DeviceStatus {
  state: 'connected' | 'connecting' | 'disconnected' | 'error'; port: string | null; baud: number;
  connected: boolean; error: string | null; firmware_version?: string; last_message_at?: string; last_seq?: number;
  stats?: {valid_messages:number;malformed_messages:number;duplicate_messages:number;sequence_gaps:number;dropped_messages:number};
  sensor_health?: Record<Parameter, SensorHealthDetail>;
}
export interface DeviceEvent { type: string; timestamp: string; category: string; message: string; source?:Source; sensor?:Parameter; status?:string; details?:Record<string,any> }
export interface CalibrationRecord { id: number; sensor: Parameter; model: string; coefficients: Record<string, number | string>; status: string; created_at: string }
