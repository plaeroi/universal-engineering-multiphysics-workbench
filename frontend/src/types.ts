export type Field = number[] | number[][];
export type Boundary = { kind: string; value?: number; h?: number; ambient?: number };
export type Model = {
  id: string; schema_version: string; name?: string; physics: string;
  geometry: { kind: string; length: number; height: number };
  mesh: { nx: number; ny: number };
  material: Record<string, number>;
  equation: Record<string, any>;
  boundaries: Record<string, Boundary>;
  initial: Record<string, any>;
  solver: Record<string, any>;
  outputs?: any; unit_system: string; provenance?: Record<string, any>;
  [key: string]: any;
};
export type Result = { fields: Record<string, Field>; units: Record<string, string>; x: number[]; y: number[]; diagnostics: Record<string, any>; history: Record<string, any>[]; frames: {time: number; fields: Record<string, Field>}[]; metadata: Record<string, any> };
export type Mesh = { x: number[]; y: number[]; nodes: number | number[][]; cells: number | number[][]; spacing?: any; boundaries?: any; quality?: any; [key: string]: any };
export type Probe = { x: number; y: number; value: number | null };
export async function api<T>(path: string, body?: unknown, method?: string): Promise<T> {
  const response = await fetch(`/api${path}`, { method: method || (body === undefined ? 'GET' : 'POST'), headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail || error));
  }
  return response.json();
}
export function downloadJSON(filename: string, value: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click(); URL.revokeObjectURL(url);
}
export const num = (value: number | null | undefined, digits = 4): string => value == null || !Number.isFinite(value) ? '—' : value !== 0 && (Math.abs(value) < .001 || Math.abs(value) >= 1e5) ? value.toExponential(3) : Number(value.toPrecision(digits)).toString();
