import ReactEChartsCore from 'echarts-for-react/lib/core';
import echarts from './echarts';
import type { Measurement, Parameter } from '../types/models';

const names: Record<Parameter, string> = { ph: 'pH', ec: 'Conductivity', temperature: 'Temperature' };
const units: Record<Parameter, string> = { ph: 'pH', ec: 'µS/cm', temperature: '°C' };

export function ResidualChart({ data, parameter }: { data: Measurement[]; parameter: Parameter }) {
  const latest = [...data].reverse().find((sample) => sample.detection?.parameters?.[parameter]?.tolerance != null);
  const tolerance = latest?.detection?.parameters?.[parameter]?.tolerance ?? null;
  const option = {
    animationDuration: 350,
    grid: { left: 58, right: 22, top: 24, bottom: 38 },
    tooltip: { trigger: 'axis', backgroundColor: '#121922', borderColor: '#293744', textStyle: { color: '#edf3f8' }, axisPointer: { type: 'cross' } },
    xAxis: { type: 'time', axisLine: { lineStyle: { color: '#34414d' } }, axisLabel: { color: '#71808e' }, splitLine: { show: false } },
    yAxis: { type: 'value', name: `Residual · ${units[parameter]}`, nameTextStyle: { color: '#91a0ae' }, axisLabel: { color: '#71808e' }, splitLine: { lineStyle: { color: 'rgba(145,160,174,.08)' } } },
    series: [{
      name: `${names[parameter]} residual`, type: 'line', showSymbol: false, connectNulls: false,
      data: data.map((sample) => {
        const result = sample.detection?.parameters?.[parameter];
        const usable = sample.validity?.[parameter] && (result?.status === 'NORMAL' || result?.status === 'ANOMALY');
        return [sample.timestamp, usable ? result?.residual ?? null : null];
      }),
      lineStyle: { width: 2, color: '#62d9cb' }, itemStyle: { color: '#62d9cb' },
      markLine: { silent: true, symbol: ['none', 'none'], label: { color: '#aab7c2' }, data: [
        { yAxis: 0, name: 'Zero residual', lineStyle: { color: '#64a9ff', type: 'dashed' } },
        ...(tolerance === null ? [] : [
          { yAxis: tolerance, name: '+ tolerance', lineStyle: { color: '#f1bd67', type: 'dotted' } },
          { yAxis: -tolerance, name: '− tolerance', lineStyle: { color: '#f1bd67', type: 'dotted' } },
        ]),
      ] },
      markArea: tolerance === null ? undefined : { silent: true, itemStyle: { color: 'rgba(98,217,203,.07)' }, data: [[{ yAxis: -tolerance }, { yAxis: tolerance }]] },
      markPoint: { symbol: 'circle', symbolSize: 9, data: data.filter((sample) => sample.detection?.parameters?.[parameter]?.status === 'ANOMALY').map((sample) => ({ coord: [sample.timestamp, sample.detection?.parameters?.[parameter]?.residual ?? null], itemStyle: { color: '#ff727f' } })) },
    }],
  };
  return <div className="chart-frame"><div className="chart-caption"><span>{names[parameter]} residual from configured reference</span><span>Tolerance band {tolerance === null ? 'not configured' : `±${tolerance} ${units[parameter]}`}</span></div><ReactEChartsCore echarts={echarts} option={option} style={{ height: 330 }} opts={{ renderer: 'canvas' }} notMerge lazyUpdate /></div>;
}
