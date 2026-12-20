import { describe, it, expect } from 'vitest';
import { sample, fieldRange, integrateStreamline, contourColor, profile, fieldsAtFrame, displayDimensions } from './fields';

describe('scientific field processing', () => {
  const x = [0, 1, 2], y = [0, 1];
  const f = [[0, 2, 4], [3, 5, 7]];
  it('bilinearly interpolates a known affine field', () => {
    expect(sample(f, x, y, 0.25, 0.5)).toBeCloseTo(2);
    expect(sample(f, x, y, 1.8, 0.2)).toBeCloseTo(4.2);
  });
  it('handles a one dimensional nodal field and rejects outside probes', () => {
    expect(sample([0, 10, 20], x, [0], 0.5, 0)).toBeCloseTo(5);
    expect(sample(f, x, y, -0.1, 0)).toBeNull();
    expect(sample(f, x, y, 1, 1.1)).toBeNull();
  });
  it('reports actual range including negative and constant values', () => {
    expect(fieldRange([[-4, -2], [-3, -1]])).toEqual([-4, -1]);
    expect(fieldRange([4, 4])).toEqual([4, 4]);
  });
  it('integrates uniform vector flow and stops at bounds', () => {
    const line = integrateStreamline([[1, 1, 1], [1, 1, 1]], [[0, 0, 0], [0, 0, 0]], x, y, [0, 0.5], 0.1, 100, 1e-9);
    expect(line.length).toBeGreaterThan(15);
    expect(line.at(-1)![0]).toBeLessThanOrEqual(2);
    expect(line.every((p: number[]) => Math.abs(p[1] - 0.5) < 1e-12)).toBe(true);
  });
  it('stops streamline integration at stagnation', () => {
    expect(integrateStreamline([[0, 0, 0], [0, 0, 0]], [[0, 0, 0], [0, 0, 0]], x, y, [1, 0.5], 0.1, 100, 1e-9)).toHaveLength(1);
  });
  it('extracts an actual horizontal profile with spatial axis', () => {
    expect(profile(f, x, y, 0.5)).toEqual([[0, 1.5], [1, 3.5], [2, 5.5]]);
  });
  it('provides bounded colors for constant and out of range scalars', () => {
    expect(contourColor(4, 4, 4).every(Number.isFinite)).toBe(true);
    expect(contourColor(-100, 0, 1)).toEqual(contourColor(0, 0, 1));
    expect(contourColor(100, 0, 1)).toEqual(contourColor(1, 0, 1));
  });
  it('never combines an earlier stored scalar with final derived fields', () => {
    const result = {fields:{temperature:[[9]],heat_flux_x:[[4]]},frames:[{time:0,fields:{temperature:[[1]]}},{time:1,fields:{temperature:[[9]]}}]};
    expect(fieldsAtFrame(result,0)).toEqual({temperature:[[1]]});
    expect(fieldsAtFrame(result,1)).toEqual({temperature:[[9]],heat_flux_x:[[4]]});
  });
  it('preserves the physical height of a one-row rectangle', () => {
    expect(displayDimensions({kind:'rectangle',length:1,height:7})).toEqual({length:1,height:7,isRibbon:false});
    expect(sample([[300,400]],[.25,.75],[3.5],.5,3.5)).toBeCloseTo(350);
    expect(sample([[300,400]],[.25,.75],[3.5],.5,0)).toBeNull();
  });
  it('uses the same explicitly artificial ribbon dimensions for every line view', () => {
    expect(displayDimensions({kind:'line',length:1,height:7})).toEqual({length:1,height:.25,isRibbon:true});
  });
});
