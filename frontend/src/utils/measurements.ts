import type { Measurement } from '../types/models';

export function mergeMeasurements(...groups: (Measurement[]|undefined)[]): Measurement[] {
  const byKey=new Map<string,Measurement>();
  for(const group of groups) for(const item of group??[]){
    const key=`${item.source}:${item.timestamp}:${item.seq??''}`;
    byKey.set(key,item);
  }
  return [...byKey.values()].sort((a,b)=>Date.parse(a.timestamp)-Date.parse(b.timestamp));
}
