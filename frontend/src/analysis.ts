import { axes, grid } from './fields';
import type { Field, Model, Result } from './types';

export function fieldCoordinates(field: Field, name: string, result: Pick<Result,'x'|'y'|'metadata'>, model: Model): [number[],number[]] {
  const coordinates=result.metadata.field_coordinates?.[name];
  if(coordinates?.x)return [coordinates.x as number[],(coordinates.y??[0]) as number[]];
  const rows=grid(field);
  if(result.metadata.field_locations?.[name]==='element')return [Array.from({length:rows[0].length},(_,i)=>(i+.5)*model.geometry.length/rows[0].length),[0]];
  return axes(field,result.x,result.y,model.geometry.length);
}

function weights(coordinates: number[], extent: number): number[] | null {
  if(!coordinates.length||!Number.isFinite(extent)||extent<=0||coordinates.some((v,i)=>!Number.isFinite(v)||v<0||v>extent||(i>0&&v<=coordinates[i-1])))return null;
  if(coordinates.length===1)return [extent];
  return coordinates.map((v,i)=>(i===0?v:(v-coordinates[i-1])/2)+(i===coordinates.length-1?extent-v:(coordinates[i+1]-v)/2));
}

/** Physical integral of the displayed bilinear field / domain measure.
 * Cell centres extend constantly to their nearest boundary; nodes use trapezoidal weights. */
export function spatialMean(field: Field, x: number[], y: number[], length: number, height: number): number | null {
  const rows=grid(field),wx=weights(x,length),wy=weights(y,height);
  if(!wx||!wy||rows.length!==y.length||rows.some(row=>row.length!==x.length))return null;
  let integral=0;
  for(let j=0;j<rows.length;j++)for(let i=0;i<rows[j].length;i++){
    if(!Number.isFinite(rows[j][i]))return null;
    integral+=rows[j][i]*wx[i]*wy[j];
  }
  const mean=integral/(length*height);
  return Number.isFinite(mean)?mean:null;
}

export function storedTimeHistory(result: Result, model: Model, field: string): [number,number][] {
  const data: [number,number][]=[];
  for(const frame of result.frames){
    const values=frame.fields[field];if(!values||!Number.isFinite(frame.time))continue;
    const [x,y]=fieldCoordinates(values,field,result,model);
    const mean=spatialMean(values,x,y,model.geometry.length,model.geometry.kind==='line'?1:model.geometry.height);
    if(mean!==null)data.push([frame.time,mean]);
  }
  return data;
}

function canonical(value: unknown): unknown {
  if(Array.isArray(value))return value.map(canonical);
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>[k,canonical(v)]));
  return value;
}

export async function modelFingerprint(model: Model): Promise<string> {
  const comparable=Object.fromEntries(Object.entries(model).filter(([key])=>!['id','mesh','provenance'].includes(key)));
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(canonical(comparable))));
  return [...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,'0')).join('');
}

export type RefinementRecord={fingerprint:string;field:string;unit:string;cells:number;nx:number;ny:number;mean:number;runId:string};
export function appendRefinement(records: RefinementRecord[], record: RefinementRecord, limit=128): RefinementRecord[] {
  if(!Number.isFinite(record.mean)||record.cells<=0)return records;
  const retained=records.filter(r=>!(r.fingerprint===record.fingerprint&&r.field===record.field&&r.nx===record.nx&&r.ny===record.ny));
  return [...retained,record].slice(-Math.max(1,limit));
}
export function refinementTrend(records: RefinementRecord[], fingerprint: string, field: string): [number,number][] {
  return records.filter(r=>r.fingerprint===fingerprint&&r.field===field).sort((a,b)=>a.cells-b.cells).map(r=>[r.cells,r.mean]);
}
export function boundaryFluxUnit(physics: string, geometryKind: string): string {
  return `${physics==='electrostatics'?'C':'W'}/${geometryKind==='line'?'m²':'m'}`;
}
export function boundaryValueUnit(physics: string, kind: string): string {
  if(physics==='structural')return kind==='displacement'?'m':'N';
  if(physics==='electrostatics')return kind==='flux'?'C/m²':'V';
  return kind==='flux'?'W/m²':'K';
}
export function solverMethods(physics: string): string[] {
  return physics==='thermal'?['steady','implicit','explicit','crank_nicolson']:physics==='fluids'?['explicit']:['steady'];
}
