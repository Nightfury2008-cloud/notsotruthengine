import ReactEChartsCore from 'echarts-for-react/lib/core';
import echarts from './echarts';
import type { Measurement, Parameter } from '../types/models';

const labels:Record<Parameter,string>={ph:'pH',ec:'Electrical conductivity',temperature:'Temperature'};
const units:Record<Parameter,string>={ph:'pH',ec:'µS/cm',temperature:'°C'};
export function TelemetryChart({data,parameter='ph',height=300}:{data:Measurement[];parameter?:Parameter;height?:number}) {
  const valid=data.filter((d)=>d.validity?.[parameter]&&d[parameter]!==null);
  const latest=valid.at(-1);
  const target=latest?.expected?.[parameter]??latest?.detection?.parameters?.[parameter]?.expected??null;
  const tol=latest?.tolerances?.[parameter]??latest?.detection?.parameters?.[parameter]?.tolerance??null;
  const option={
    animationDuration:400, grid:{left:52,right:20,top:28,bottom:34},
    tooltip:{trigger:'axis',backgroundColor:'#121922',borderColor:'#293744',textStyle:{color:'#edf3f8'},axisPointer:{type:'cross'}},
    xAxis:{type:'time',boundaryGap:false,axisLine:{lineStyle:{color:'#34414d'}},axisLabel:{color:'#71808e'},splitLine:{show:false}},
    yAxis:{type:'value',name:units[parameter],nameTextStyle:{color:'#71808e'},axisLabel:{color:'#71808e'},splitLine:{lineStyle:{color:'rgba(145,160,174,.08)'}},scale:parameter==='ec'},
    dataZoom:[{type:'inside',zoomOnMouseWheel:true},{type:'slider',height:16,bottom:2,borderColor:'transparent',backgroundColor:'#111922',fillerColor:'rgba(98,217,203,.13)',handleStyle:{color:'#62d9cb'}}],
    series:[{name:labels[parameter],type:'line',smooth:.25,showSymbol:false,connectNulls:false,
      data:data.map((d)=>[d.timestamp,d.validity?.[parameter]?d[parameter]:null]),
      lineStyle:{width:2,color:'#62d9cb'},itemStyle:{color:'#62d9cb'},
      markLine:target===null?undefined:{silent:true,symbol:['none','none'],label:{color:'#aab7c2'},data:[
        {yAxis:target,name:'Expected',lineStyle:{color:'#64a9ff',type:'dashed'}},
        ...(tol===null?[]:[{yAxis:target+tol,name:'Upper tolerance',lineStyle:{color:'#f1bd67',type:'dotted'}},{yAxis:target-tol,name:'Lower tolerance',lineStyle:{color:'#f1bd67',type:'dotted'}}]),
      ]},
      markArea:target===null||tol===null?undefined:{silent:true,itemStyle:{color:'rgba(98,217,203,.07)'},data:[[{yAxis:target-tol},{yAxis:target+tol}]]},
      markPoint:{symbol:'circle',symbolSize:9,data:data.filter((d)=>d.detection?.overall_status==='ANOMALY').map((d)=>({coord:[d.timestamp,d[parameter]],itemStyle:{color:'#ff727f'}}))},
    }],
  };
  return <div className="chart-frame"><div className="chart-caption"><span>{labels[parameter]}</span><span>{data.length} samples · missing readings shown as gaps</span></div><ReactEChartsCore echarts={echarts} option={option} style={{height}} opts={{renderer:'canvas'}} notMerge lazyUpdate/></div>;
}
