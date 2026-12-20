import { describe, expect, it } from 'vitest';
import { appendRefinement, boundaryFluxUnit, boundaryValueUnit, modelFingerprint, refinementTrend, solverMethods, spatialMean, storedTimeHistory } from './analysis';
import type { Model, Result } from './types';

const model={id:'test',schema_version:'1.0',physics:'thermal',geometry:{kind:'rectangle',length:1,height:1},mesh:{nx:2,ny:1},material:{conductivity:1},equation:{source:0},boundaries:{left:{kind:'dirichlet',value:400},right:{kind:'dirichlet',value:300}},initial:{value:300},solver:{method:'steady'},unit_system:'SI',provenance:{description:'one'}} as Model;
describe('actual-data analysis',()=>{
  it('computes spatial means with physical cell and nodal weights',()=>{
    expect(spatialMean([[0,10],[20,30]],[.25,.75],[.25,.75],1,1)).toBeCloseTo(15);
    expect(spatialMean([0,4,0],[0,.5,1],[0],1,1)).toBeCloseTo(2);
    expect(spatialMean([[7,7]],[.25,.75],[3.5],1,7)).toBeCloseTo(7);
  });
  it('refuses invalid shapes and nonfinite mean inputs',()=>{
    expect(spatialMean([[1,2]],[0],[0],1,1)).toBeNull();
    expect(spatialMean([[NaN,2]],[.25,.75],[0],1,1)).toBeNull();
  });
  it('plots only actual stored fields against their actual frame times',()=>{
    const result={fields:{temperature:[[100,100]],heat_flux_x:[[9,9]]},x:[.25,.75],y:[.5],metadata:{},frames:[{time:.125,fields:{temperature:[[2,4]]}},{time:.75,fields:{temperature:[[6,8]]}}]} as unknown as Result;
    expect(storedTimeHistory(result,model,'temperature')).toEqual([[.125,3],[.75,7]]);
    expect(storedTimeHistory(result,model,'heat_flux_x')).toEqual([]);
    expect(storedTimeHistory({...result,frames:[]},model,'temperature')).toEqual([]);
  });
  it('compares configurations independent of mesh, id, provenance and key order',async()=>{
    const other={...model,id:'second',mesh:{nx:20,ny:10},provenance:{description:'two'},material:{conductivity:1},geometry:{height:1,length:1,kind:'rectangle'}};
    expect(await modelFingerprint(other)).toEqual(await modelFingerprint(model));
    expect((await modelFingerprint(model)).length).toBe(64);
  });
  it('separates changed material, boundary or solver configurations',async()=>{
    const original=await modelFingerprint(model);
    expect(await modelFingerprint({...model,material:{conductivity:2}})).not.toEqual(original);
    expect(await modelFingerprint({...model,solver:{method:'implicit'}})).not.toEqual(original);
    expect(await modelFingerprint({...model,boundaries:{left:{kind:'dirichlet',value:500}}})).not.toEqual(original);
  });
  it('retains bounded scalar records and separates incomparable histories',()=>{
    const a={fingerprint:'a',field:'temperature',unit:'K',cells:4,nx:2,ny:2,mean:350,runId:'1'};
    const b={...a,cells:16,nx:4,ny:4,mean:349,runId:'2'};
    let records=appendRefinement([],a,3);records=appendRefinement(records,b,3);
    records=appendRefinement(records,{...a,fingerprint:'b',runId:'3'},3);
    expect(refinementTrend(records,'a','temperature')).toEqual([[4,350],[16,349]]);
    expect(refinementTrend(records,'b','temperature')).toEqual([[4,350]]);
    records=appendRefinement(records,{...a,mean:351,runId:'4'},3);
    expect(records).toHaveLength(3);
    expect(refinementTrend(records,'a','temperature')).toEqual([[4,351],[16,349]]);
    records=appendRefinement(records,{...a,fingerprint:'c',runId:'5'},3);
    expect(records).toHaveLength(3);
    expect(records.every(r=>Object.values(r).every(v=>!Array.isArray(v)))).toBe(true);
  });
  it('labels integrated boundary diagnostics with dimensional flux units',()=>{
    expect(boundaryFluxUnit('thermal','rectangle')).toBe('W/m');
    expect(boundaryFluxUnit('thermal','line')).toBe('W/m²');
    expect(boundaryFluxUnit('electrostatics','rectangle')).toBe('C/m');
    expect(boundaryFluxUnit('electrostatics','line')).toBe('C/m²');
  });
  it('labels boundary input quantities without mixing dimensions',()=>{
    expect(boundaryValueUnit('thermal','dirichlet')).toBe('K');
    expect(boundaryValueUnit('thermal','flux')).toBe('W/m²');
    expect(boundaryValueUnit('electrostatics','dirichlet')).toBe('V');
    expect(boundaryValueUnit('electrostatics','flux')).toBe('C/m²');
    expect(boundaryValueUnit('structural','force')).toBe('N');
    expect(boundaryValueUnit('structural','displacement')).toBe('m');
  });
  it('only offers methods supported by the selected physics',()=>{
    expect(solverMethods('thermal')).toEqual(['steady','implicit','explicit','crank_nicolson']);
    expect(solverMethods('fluids')).toEqual(['explicit']);
    for(const physics of ['structural','electrostatics','coupled'])expect(solverMethods(physics)).toEqual(['steady']);
  });
});
