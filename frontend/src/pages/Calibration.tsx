import { useState } from 'react';
import { Crosshair, RotateCcw, Save, ShieldCheck } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import { useLiveStore } from '../stores/liveStore';
import { StatusPill } from '../components/StatusPill';
import ReactEChartsCore from 'echarts-for-react/lib/core';
import echarts from '../charts/echarts';

type Point = { voltage: string; reference: string };
const PH_STANDARDS = ['4.01', '7.00', '10.01'];
const EC_STANDARDS: Record<string, string[]> = {
  'µS/cm': ['84', '1413', '12880'],
  'mS/cm': ['0.084', '1.413', '12.88'],
};

export default function Calibration() {
  const qc = useQueryClient();
  const records = useQuery({ queryKey: ['calibrations'], queryFn: api.calibrations });
  const latest = useLiveStore((s) => s.measurement);
  const [sensor, setSensor] = useState<'ph' | 'ec' | 'temperature'>('ph');
  const [unit, setUnit] = useState('µS/cm');
  const [points, setPoints] = useState<Point[]>([{ voltage: '', reference: '' }, { voltage: '', reference: '' }]);
  const [reference, setReference] = useState('');
  const [ecTemp, setEcTemp] = useState('');
  const [cellConstant, setCellConstant] = useState('');

  const save = useMutation({
    mutationFn: () => sensor === 'temperature'
      ? api.verifyTemperature(latest?.temperature ?? 0, Number(reference))
      : api.calibrate(
          sensor,
          points.filter((p) => p.voltage !== '' && p.reference !== '').map((p) => [Number(p.voltage), Number(p.reference)] as [number, number]),
          sensor === 'ec' ? unit : undefined,
          sensor === 'ec' ? {
            temperature_c: ecTemp !== '' ? Number(ecTemp) : undefined,
            cell_constant: cellConstant !== '' ? Number(cellConstant) : undefined,
          } : undefined,
        ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calibrations'] }),
  });
  const reset = useMutation({ mutationFn: () => api.resetCalibration(sensor), onSuccess: () => qc.invalidateQueries({ queryKey: ['calibrations'] }) });

  const current = records.data?.find((r) => r.sensor === sensor);
  const validPoints = points.filter((p) => p.voltage !== '' && p.reference !== '').map((p) => [Number(p.voltage), Number(p.reference)]);
  const liveSensorHealth = sensor !== 'temperature' && latest?.source === 'hardware' ? latest.sensor_health?.[sensor] : undefined;
  const liveVoltage = liveSensorHealth?.voltage_v;
  const canCaptureLive = liveVoltage !== undefined && liveVoltage !== null && latest?.validity?.[sensor] === true;

  const option = {
    grid: { left: 48, right: 18, top: 18, bottom: 34 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'value', name: 'Voltage (V)', nameLocation: 'middle', nameGap: 26, axisLabel: { color: '#82919f' }, splitLine: { lineStyle: { color: '#202a34' } } },
    yAxis: { type: 'value', name: sensor === 'ph' ? 'pH reference' : sensor === 'ec' ? `Conductivity (${unit})` : 'Temperature °C', axisLabel: { color: '#82919f' }, splitLine: { lineStyle: { color: '#202a34' } } },
    series: [
      { type: 'scatter', data: validPoints, symbolSize: 11, itemStyle: { color: '#62d9cb' } },
      { type: 'line', data: validPoints, showSymbol: false, smooth: false, lineStyle: { color: '#64a9ff', type: 'dashed' } },
    ],
  };

  const captureLiveVoltage = (idx: number) => {
    if (liveVoltage === undefined || liveVoltage === null) return;
    setPoints(points.map((x, j) => j === idx ? { ...x, voltage: liveVoltage.toFixed(4) } : x));
  };

  return (
    <div className="page-content">
      <div className="page-title-row">
        <div>
          <span className="eyebrow">MEASUREMENT TRACEABILITY</span>
          <h1>Sensor calibration</h1>
          <p>Calibration values establish sensor conversions. They are independent of experimental expectations.</p>
        </div>
        <div className="cal-state">
          <ShieldCheck size={17} />
          {current?.status === 'verified_by_user' ? 'VERIFIED RECORD' : 'NO VERIFIED CALIBRATION'}
        </div>
      </div>

      <div className="calibration-tabs">
        {[['ph', 'pH electrode'], ['ec', 'Conductivity cell'], ['temperature', 'DS18B20']].map(([id, label]) => (
          <button key={id} className={sensor === id ? 'selected' : ''} onClick={() => { setSensor(id as typeof sensor); setPoints([{ voltage: '', reference: '' }, { voltage: '', reference: '' }]); }}>
            {label}
          </button>
        ))}
      </div>

      <div className="calibration-layout">
        <section className="panel calibration-form">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">CALIBRATION WORKFLOW</span>
              <h2>{sensor === 'ph' ? 'pH transfer curve' : sensor === 'ec' ? 'EC transfer curve' : 'Temperature verification'}</h2>
            </div>
            <StatusPill status={current?.status === 'verified_by_user' ? 'NORMAL' : 'UNCALIBRATED'} label={current?.status === 'verified_by_user' ? 'VERIFIED' : 'UNCALIBRATED'} />
          </div>
          <div className="workflow-rail">
            {['Select sensor', 'Enter standard', 'Fit model', 'Save record'].map((s, i) => (
              <span className={i === 1 ? 'current' : ''} key={s}><i>{i + 1}</i>{s}</span>
            ))}
          </div>

          {sensor !== 'temperature' ? (
            <>
              <p className="helper-copy">
                {sensor === 'ph'
                  ? 'Use certified pH buffer solutions (4.01, 7.00, 10.01). Never use experimental NaOH as a pH calibration buffer.'
                  : 'Use certified KCl conductivity standards matching your measurement range. Never use experimental NaOH as an EC standard.'}
              </p>
              {latest?.source === 'hardware' && (
                <small className="inline-note">
                  Live {sensor.toUpperCase()} input: {liveVoltage !== undefined && liveVoltage !== null ? `${liveVoltage.toFixed(4)} V` : '—'} ({liveSensorHealth?.label ?? 'UNKNOWN'})
                </small>
              )}
              {sensor === 'ec' && (
                <div className="form-grid">
                  <label className="form-label">Conductivity units
                    <select value={unit} onChange={(e) => setUnit(e.target.value)}>
                      <option>µS/cm</option>
                      <option>mS/cm</option>
                    </select>
                  </label>
                  <label className="form-label">Standard temp · °C (optional)
                    <input type="number" step="any" placeholder="e.g. 25.0" value={ecTemp} onChange={(e) => setEcTemp(e.target.value)} />
                  </label>
                  <label className="form-label">Cell constant K (optional)
                    <input type="number" step="any" placeholder="e.g. 1.0" value={cellConstant} onChange={(e) => setCellConstant(e.target.value)} />
                  </label>
                </div>
              )}
              <div className="cal-point-head">
                <span>POINT</span>
                <span>OUTPUT VOLTAGE · V</span>
                <span>STANDARD {sensor === 'ph' ? 'pH' : unit}</span>
              </div>
              {points.map((p, i) => (
                <div className="cal-point-row" key={i}>
                  <b>0{i + 1}</b>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <input aria-label={`Point ${i + 1} voltage`} type="number" step="any" placeholder="Measured volts" value={p.voltage} onChange={(e) => setPoints(points.map((x, j) => j === i ? { ...x, voltage: e.target.value } : x))} style={{ flex: 1 }} />
                    <button type="button" className="button button-quiet small" title="Capture live hardware voltage" disabled={!canCaptureLive} onClick={() => captureLiveVoltage(i)}>
                      <Crosshair size={13} />
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <input aria-label={`Point ${i + 1} reference`} type="number" step="any" placeholder="Known standard" value={p.reference} onChange={(e) => setPoints(points.map((x, j) => j === i ? { ...x, reference: e.target.value } : x))} style={{ flex: 1 }} />
                    {(sensor === 'ph' ? PH_STANDARDS : (EC_STANDARDS[unit] ?? [])).map((std) => (
                      <button type="button" key={std} className="text-button" onClick={() => setPoints(points.map((x, j) => j === i ? { ...x, reference: std } : x))}>
                        {std}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              <button className="text-button" onClick={() => setPoints([...points, { voltage: '', reference: '' }])}>+ Add calibration point</button>
            </>
          ) : (
            <div className="temperature-verification">
              <div className="reference-reading">
                <span>LIVE DS18B20</span>
                <b>{latest?.temperature === null || latest?.temperature === undefined ? '--' : `${latest.temperature.toFixed(2)} °C`}</b>
                <small>{latest?.validity.temperature ? 'READING VALID' : 'DEVICE NOT DETECTED / READING INVALID'}</small>
              </div>
              <label>Reference thermometer · °C
                <input type="number" step="any" value={reference} onChange={(e) => setReference(e.target.value)} placeholder="Enter reference reading" />
              </label>
            </div>
          )}

          <div className="form-actions">
            <button className="button button-quiet" disabled={reset.isPending} onClick={() => reset.mutate()}><RotateCcw size={15} />Reset saved calibration</button>
            <button className="button button-primary" disabled={save.isPending || (sensor === 'temperature' ? (!reference || !latest || latest.source !== 'hardware' || !latest.validity.temperature) : validPoints.length < 2)} onClick={() => save.mutate()}>
              <Save size={15} />{save.isPending ? 'Saving…' : 'Calculate & save'}
            </button>
          </div>
          {sensor === 'temperature' && latest && latest.source !== 'hardware' && <small className="inline-note">Temperature verification applies to a physical hardware reading. Current source: {latest.source}.</small>}
          {(save.error || reset.error) && <div className="inline-error">{save.error?.message ?? reset.error?.message}</div>}
        </section>

        <section className="panel calibration-curve">
          <div className="panel-heading"><div><span className="eyebrow">MEASURED POINTS</span><h2>Calibration curve</h2></div></div>
          {sensor === 'temperature'
            ? <div className="curve-empty"><ThermoIcon /><span>Temperature verification records an offset against the current sensor reading.</span></div>
            : <ReactEChartsCore echarts={echarts} option={option} style={{ height: 300 }} opts={{ renderer: 'canvas' }} />}
          {current?.coefficients && (
            <div className="coefficient-list">
              {Object.entries(current.coefficients).map(([k, v]) => (
                <div key={k}>
                  <span>{k.replaceAll('_', ' ')}</span>
                  <b>{Array.isArray(v) ? v.map((n) => Number(n).toFixed(4)).join(', ') : typeof v === 'number' ? v.toFixed(4) : String(v)}</b>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel calibration-history">
        <div className="panel-heading"><div><span className="eyebrow">AUDITABLE RECORD</span><h2>Saved calibration history</h2></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Sensor</th><th>Model</th><th>Status</th><th>Coefficients</th><th>Recorded</th></tr></thead>
            <tbody>
              {records.data?.map((r) => (
                <tr key={r.id}>
                  <td>{r.sensor.toUpperCase()}</td>
                  <td>{r.model}</td>
                  <td><StatusPill status={r.status === 'verified_by_user' ? 'NORMAL' : 'UNCALIBRATED'} label={r.status === 'verified_by_user' ? 'VERIFIED' : r.status.toUpperCase()} /></td>
                  <td className="mono">{JSON.stringify(r.coefficients)}</td>
                  <td>{new Date(r.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {records.data?.length === 0 && <div className="empty-inline">No calibration records have been saved.</div>}
      </section>
    </div>
  );
}
function ThermoIcon() { return <span className="thermo-icon">°</span>; }
