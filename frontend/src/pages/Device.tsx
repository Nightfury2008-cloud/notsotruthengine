import { useEffect, useState } from 'react';
import { Cable, Check, Plug, RefreshCw, Search, Unplug, Usb } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import { useLiveStore } from '../stores/liveStore';
import { StatusPill } from '../components/StatusPill';

export default function Device() {
  const qc = useQueryClient();
  const ports = useQuery({ queryKey: ['ports'], queryFn: api.ports, refetchInterval: 10000 });
  const status = useQuery({ queryKey: ['device'], queryFn: api.device, refetchInterval: 2500 });
  const events = useQuery({ queryKey: ['events'], queryFn: api.events, refetchInterval: 5000 });
  const settings = useQuery({ queryKey: ['settings'], queryFn: api.settings });
  const [port, setPort] = useState('');
  const [baud, setBaud] = useState(115200);
  const connect = useMutation({ mutationFn: () => api.connect(port, baud), onSuccess: () => qc.invalidateQueries({ queryKey: ['device'] }) });
  const disconnect = useMutation({ mutationFn: api.disconnect, onSuccess: () => qc.invalidateQueries({ queryKey: ['device'] }) });
  const rescanBus = useMutation({ mutationFn: api.rescanOneWire, onSuccess: () => qc.invalidateQueries({ queryKey: ['events'] }) });
  const [sampling, setSampling] = useState(1000);

  useEffect(() => {
    if (settings.data?.sampling_interval_ms !== undefined) setSampling(Number(settings.data.sampling_interval_ms));
  }, [settings.data]);

  useEffect(() => {
    if (!port && ports.data?.length) {
      const usb = ports.data.find((p) => p.port.includes('ttyUSB') || p.port.includes('ttyACM') || p.port.includes('COM'));
      if (usb) setPort(usb.port);
    }
  }, [port, ports.data]);

  const applySampling = useMutation({ mutationFn: () => api.setSamplingInterval(sampling), onSuccess: () => qc.invalidateQueries({ queryKey: ['settings'] }) });
  const measurement = useLiveStore((s) => s.measurement);
  const live = measurement?.source === 'hardware' ? measurement : null;
  const eventLog = useLiveStore((s) => s.events);
  const socketState = useLiveStore((s) => s.socketState);
  const device = status.data;
  const health = device?.sensor_health ?? live?.sensor_health;

  return (
    <div className="page-content">
      <div className="page-title-row">
        <div>
          <span className="eyebrow">HARDWARE ACQUISITION</span>
          <h1>Device manager</h1>
          <p>Python owns the USB serial connection. The browser never opens a serial device directly.</p>
        </div>
        <StatusPill status={device?.connected ? 'NORMAL' : device?.state === 'error' ? 'SENSOR_ERROR' : 'DEVICE_DISCONNECTED'} />
      </div>
      <div className="device-grid">
        <section className="panel device-connect">
          <div className="panel-heading"><div><span className="eyebrow">USB SERIAL</span><h2>ESP32 DevKit V1</h2></div><Usb size={18} /></div>
          <div className="device-hero">
            <div className={`device-emblem ${device?.connected ? 'connected' : ''}`}><Cable size={28} /></div>
            <div><b>{device?.state?.toUpperCase() ?? 'DISCONNECTED'}</b><span>{device?.port ?? 'No port selected'}</span></div>
          </div>
          <label>Detected serial port
            <select value={port} onChange={(e) => setPort(e.target.value)}>
              <option value="">Select a device port</option>
              {ports.data?.map((p) => <option value={p.port} key={p.port}>{p.port} · {p.description}</option>)}
            </select>
          </label>
          <label>Baud rate
            <select value={baud} onChange={(e) => setBaud(Number(e.target.value))}>
              <option value={115200}>115200 baud · firmware default</option>
              <option value={9600}>9600 baud</option>
            </select>
          </label>
          <div className="action-row">
            <button className="button button-primary" disabled={!port || connect.isPending} onClick={() => connect.mutate()}><Plug size={15} />Connect</button>
            <button className="button button-quiet" onClick={() => disconnect.mutate()}><Unplug size={15} />Disconnect</button>
            <button className="button button-quiet" onClick={() => ports.refetch()}><RefreshCw size={15} />Scan</button>
            <button className="button button-quiet" disabled={!device?.connected || rescanBus.isPending} onClick={() => rescanBus.mutate()}><Search size={15} />Rescan OneWire</button>
          </div>
          {(connect.error || device?.error || rescanBus.error) && <div className="inline-error">{connect.error?.message ?? device?.error ?? rescanBus.error?.message}</div>}
          <div className="sampling-control">
            <label>Firmware sampling interval
              <input aria-label="Firmware sampling interval in milliseconds" type="number" min="250" max="60000" step="250" value={sampling} onChange={(e) => setSampling(Number(e.target.value))} />
            </label>
            <span>milliseconds</span>
            <button className="button button-quiet small" disabled={!device?.connected || applySampling.isPending || sampling < 250 || sampling > 60000} onClick={() => applySampling.mutate()}><Check size={14} />Apply to ESP32</button>
            {applySampling.error && <div className="inline-error">{applySampling.error.message}</div>}
            {applySampling.isSuccess && <small>Command queued. Check the communication log for the firmware acknowledgement.</small>}
          </div>
        </section>
        <section className="panel telemetry-health">
          <div className="panel-heading"><div><span className="eyebrow">DEVICE TELEMETRY</span><h2>Connection diagnostics</h2></div></div>
          <div className="device-facts">
            <div><span>CONNECTION</span><b>{device?.state?.toUpperCase() ?? 'UNKNOWN'}</b></div>
            <div><span>FIRMWARE</span><b>{device?.firmware_version ?? '—'}</b></div>
            <div><span>BAUD</span><b>{device?.baud ?? 115200}</b></div>
            <div><span>LAST SEQUENCE</span><b>{device?.last_seq ?? '—'}</b></div>
            <div><span>VALID MESSAGES</span><b>{device?.stats?.valid_messages ?? 0}</b></div>
            <div><span>MALFORMED MESSAGES</span><b>{device?.stats?.malformed_messages ?? 0}</b></div>
            <div><span>SEQUENCE GAPS</span><b>{device?.stats?.sequence_gaps ?? 0}</b></div>
            <div><span>DROPPED BUFFER</span><b>{device?.stats?.dropped_messages ?? 0}</b></div>
            <div><span>LAST TELEMETRY</span><b>{device?.last_message_at ? new Date(device.last_message_at).toLocaleTimeString() : '—'}</b></div>
            <div><span>WEBSOCKET</span><b>{socketState.toUpperCase()}</b></div>
          </div>
          <div className="sensor-health-grid">
            {([
              ['pH', live?.sensor_health?.ph?.label ?? (live?.validity.ph ? 'SIGNAL AVAILABLE' : 'NO VALID SIGNAL'), live?.validity.ph, live?.calibrated.ph],
              ['EC', live?.sensor_health?.ec?.label ?? (live?.validity.ec ? 'SIGNAL AVAILABLE' : 'NO VALID SIGNAL'), live?.validity.ec, live?.calibrated.ec],
              ['Temperature', live?.sensor_health?.temperature?.label ?? (live?.validity.temperature ? 'READING VALID' : 'DEVICE NOT DETECTED'), live?.validity.temperature, true],
            ] as const).map(([name, stateText, valid, calibrated]) => (
              <article className="sensor-health" key={String(name)}>
                <span className={`signal-dot ${valid ? 'online' : 'error'}`} />
                <div>
                  <b>{name}</b>
                  <small>{stateText} · {calibrated ? 'verified' : 'uncalibrated'}</small>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
      <section className="panel hardware-sensor-diagnostics">
        <div className="panel-heading"><div><span className="eyebrow">CURRENT SENSOR HEALTH · TRANSITION EVENTS ONLY</span><h2>Signal diagnostics</h2></div></div>
        <div className="diagnostic-sensor-grid">
          {(['ph', 'ec', 'temperature'] as const).map((sensor) => {
            const item = health?.[sensor];
            const diagnostic = item?.diagnostics ?? {};
            const needsAttention = item?.status === 'SIGNAL_INVALID' || item?.status === 'SIGNAL_REQUIRES_INSPECTION' || item?.status === 'SENSOR_NOT_DETECTED';
            const advice = sensor === 'temperature'
              ? 'Check DS18B20 pinout, GPIO18 DATA, the 4.7 kΩ pull-up to 3V3, and common ground.'
              : item?.status === 'SIGNAL_REQUIRES_INSPECTION'
                ? 'Signal is near the ESP32 ADC floor (~142 mV zero-code offset) or unstable/floating. Measure AO vs module GND with a multimeter, verify power/ground, and confirm AO vs DO before calibrating.'
                : item?.raw_adc === 0
                  ? 'ADC reads zero. Check transmitter power, common ground, the signal wire, and voltage at the ESP32 input. Do not connect an unverified 5 V output.'
                  : 'Verify transmitter power and output at the conditioned ESP32 input; confirm its output stays within the ADC electrical range.';
            return (
              <article className="diagnostic-sensor" key={sensor}>
                <div className="diagnostic-sensor-heading">
                  <div>
                    <span>{sensor === 'ph' ? 'pH' : sensor === 'ec' ? 'EC' : 'DS18B20'}</span>
                    <b>{item?.label ?? (device?.connected ? 'WAITING FOR TELEMETRY' : 'DEVICE DISCONNECTED')}</b>
                  </div>
                  <StatusPill status={item?.status ?? (device?.connected ? 'NO_DATA' : 'DEVICE_DISCONNECTED')} label={item?.label} />
                </div>
                <div className="diagnostic-values">
                  {sensor !== 'temperature' ? (
                    <>
                      <div><span>GPIO</span><b>{item?.pin ?? (sensor === 'ph' ? 34 : 35)}</b></div>
                      <div><span>RAW ADC</span><b>{item?.raw_adc ?? '—'}</b></div>
                      <div><span>INPUT</span><b>{item?.millivolts === undefined || item?.millivolts === null ? '—' : `${item.millivolts} mV`}</b></div>
                      <div><span>VOLTAGE</span><b>{item?.voltage_v === undefined || item?.voltage_v === null ? '—' : `${item.voltage_v.toFixed(4)} V`}</b></div>
                      <div><span>MIN / MAX</span><b>{item?.raw_min !== undefined && item?.raw_max !== undefined && item.raw_min !== null ? `${item.raw_min} / ${item.raw_max}` : '—'}</b></div>
                      <div><span>STDDEV</span><b>{item?.raw_stddev !== undefined && item.raw_stddev !== null ? `${item.raw_stddev.toFixed(2)} cts` : '—'}</b></div>
                    </>
                  ) : (
                    <>
                      <div><span>GPIO</span><b>{item?.pin ?? 18}</b></div>
                      <div><span>DEVICES</span><b>{diagnostic.device_count ?? '—'}</b></div>
                      <div><span>ADDRESS</span><b>{diagnostic.address ?? '—'}</b></div>
                      <div><span>READ RESULT</span><b>{diagnostic.read_result ?? item?.error_code ?? '—'}</b></div>
                      <div><span>BUS IDLE</span><b>{diagnostic.bus_idle_high === undefined ? '—' : (diagnostic.bus_idle_high ? 'HIGH (pull-up OK)' : 'LOW (check pull-up)')}</b></div>
                      <div><span>FAMILY / CRC</span><b>{diagnostic.family_code ? `${diagnostic.family_code} · ${diagnostic.crc_valid ? 'CRC OK' : 'CRC ERR'}` : '—'}</b></div>
                    </>
                  )}
                </div>
                {item?.error_code && <code className="sensor-error-code">{item.error_code}</code>}
                {needsAttention && <p>{advice}</p>}
              </article>
            );
          })}
        </div>
      </section>
      <section className="panel">
        <div className="panel-heading"><div><span className="eyebrow">SERIAL AND DEVICE EVENTS</span><h2>Communication log</h2></div></div>
        <div className="log-list">
          {[...eventLog, ...(events.data?.device ?? []).map((e: any) => ({ timestamp: String(e.timestamp), category: String(e.event), message: String(e.details ?? '') }))].slice(0, 50).map((e, i) => (
            <div className="log-row" key={`${e.timestamp}-${i}`}><time>{new Date(e.timestamp).toLocaleString()}</time><span>{e.category?.toUpperCase()}</span><code>{e.message}</code></div>
          ))}
          {!eventLog.length && !events.data?.device.length && <div className="empty-inline">No serial events recorded.</div>}
        </div>
      </section>
      <div className="electrical-note"><b>Electrical qualification</b><span>pH and EC transmitter models and analog output ranges remain unverified. Confirm the actual module voltage range and conditioning before wiring GPIO34 or GPIO35.</span></div>
    </div>
  );
}
