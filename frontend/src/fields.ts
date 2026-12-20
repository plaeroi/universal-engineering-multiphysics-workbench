import type { Field } from './types';

export function displayDimensions(geometry: {kind: string; length: number; height: number}): {length: number; height: number; isRibbon: boolean} {
  const isRibbon=geometry.kind==='line';
  return {length:geometry.length,height:isRibbon?Math.max(geometry.length*.12,Math.min(geometry.height,geometry.length*.25)):geometry.height,isRibbon};
}

export function fieldsAtFrame(result: {fields: Record<string, Field>; frames: {time: number; fields: Record<string, Field>}[]}, index: number): Record<string, Field> {
  if (!result.frames.length) return result.fields;
  const frame=result.frames[Math.max(0,Math.min(result.frames.length-1,index))];
  return index>=result.frames.length-1 ? {...result.fields,...frame.fields} : frame.fields;
}

export function grid(field: Field): number[][] { return Array.isArray(field[0]) ? field as number[][] : [field as number[]]; }
export function fieldRange(field: Field): [number, number] {
  let min = Infinity, max = -Infinity;
  for (const row of grid(field)) for (const value of row) if (Number.isFinite(value)) { min = Math.min(min, value); max = Math.max(max, value); }
  return min === Infinity ? [0, 0] : [min, max];
}
export function axes(field: Field, x: number[], y: number[], length?: number): [number[], number[]] {
  const rows = grid(field), nx = rows[0]?.length || 0, ny = rows.length;
  // Coupled outputs may contain structural nodes and thermal cell centres together.
  // Use the recorded thermal coordinates where supplied; otherwise locate uniform cells/nodes explicitly.
  const xx = x.length === nx ? x : Array.from({length: nx}, (_, i) => nx === 1 ? (length ?? x.at(-1) ?? 0) / 2 : i * (length ?? x.at(-1) ?? 1) / (nx - 1));
  return [xx, y.length === ny ? y : ny === 1 ? [0] : Array.from({length: ny}, (_, i) => i * (y.at(-1) ?? 1) / Math.max(ny - 1, 1))];
}
function bracket(axis: number[], value: number): [number, number] | null {
  if (!axis.length || value < axis[0] - 1e-12 || value > axis[axis.length - 1] + 1e-12) return null;
  if (axis.length === 1) return [0, 0];
  let lo = 0, hi = axis.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (axis[mid] > value) hi = mid; else lo = mid; }
  return [lo, Math.max(0, Math.min(1, (value - axis[lo]) / (axis[hi] - axis[lo])))];
}
export function sample(field: Field, x: number[], y: number[], px: number, py: number): number | null {
  const rows = grid(field), bx = bracket(x, px), by = bracket(y, py);
  if (!bx || !by || !rows.length) return null;
  const [i, tx] = bx, [j, ty] = by, ii = Math.min(i + 1, x.length - 1), jj = Math.min(j + 1, y.length - 1);
  const a = rows[j]?.[i], b = rows[j]?.[ii], c = rows[jj]?.[i], d = rows[jj]?.[ii];
  if (![a, b, c, d].every(Number.isFinite)) return null;
  return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty;
}
export function integrateStreamline(u: Field, v: Field, x: number[], y: number[], seed: [number, number], step: number, maxSteps: number, stagnation: number): [number, number][] {
  const points: [number, number][] = [seed];
  if (!Number.isFinite(step) || step <= 0) return points;
  for (let i = 0; i < maxSteps; i++) {
    const [px, py] = points[points.length - 1], ux = sample(u, x, y, px, py), vy = sample(v, x, y, px, py);
    if (ux == null || vy == null || Math.hypot(ux, vy) <= stagnation) break;
    const speed = Math.hypot(ux, vy), mx = px + ux / speed * step / 2, my = py + vy / speed * step / 2;
    const um = sample(u, x, y, mx, my), vm = sample(v, x, y, mx, my);
    if (um == null || vm == null || Math.hypot(um, vm) <= stagnation) break;
    const sm = Math.hypot(um, vm), next: [number, number] = [px + um / sm * step, py + vm / sm * step];
    if (sample(u, x, y, next[0], next[1]) == null) break;
    if (points.length > 15 && Math.hypot(next[0] - seed[0], next[1] - seed[1]) < step * .5) break;
    points.push([Math.max(x[0], Math.min(x[x.length - 1], next[0])), Math.max(y[0], Math.min(y[y.length - 1], next[1]))]);
  }
  return points;
}
export function profile(field: Field, x: number[], y: number[], crossY: number): [number, number][] {
  return x.map(px => [px, sample(field, x, y, px, crossY)] as [number, number | null]).filter((p): p is [number, number] => p[1] !== null);
}
export function contourColor(value: number, min: number, max: number, diverging = false): [number, number, number] {
  const t = min === max ? .5 : Math.max(0, Math.min(1, (value - min) / (max - min)));
  const palette = diverging ? [[.17,.37,.77], [.88,.92,.95], [.95,.28,.22]] : [[.12,.19,.46], [.11,.51,.68], [.2,.78,.69], [.85,.9,.35], [.98,.57,.22]];
  const z = t * (palette.length - 1), i = Math.min(palette.length - 2, Math.floor(z)), a = z - i;
  return palette[i].map((c, k) => c * (1 - a) + palette[i + 1][k] * a) as [number, number, number];
}
