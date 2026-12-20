import { num } from './types';
export function Chart({ data, xLabel, yLabel, color = '#4ed3cc', logarithmic = false, testId }: {data: [number, number][]; xLabel: string; yLabel: string; color?: string; logarithmic?: boolean; testId?: string}) {
  const points = data.filter(p => p.every(Number.isFinite) && (!logarithmic || p[1] > 0));
  const xs = points.map(p => p[0]), ys = points.map(p => logarithmic ? Math.log10(p[1]) : p[1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const dx = maxX - minX || 1, dy = maxY - minY || Math.max(Math.abs(minY) * .1, 1);
  const x = (n: number) => 62 + (n - minX) / dx * 442;
  const y = (n: number) => 146 - (n - minY) / dy * 111;
  return <svg data-testid={testId} viewBox="0 0 540 192" className="scientific-chart" role="img" aria-label={`${yLabel} versus ${xLabel}`}>
    <title>{yLabel} versus {xLabel}</title>
    {[0, 1, 2, 3, 4].map(t => <g key={t}><line x1="62" x2="504" y1={35 + 111 * t / 4} y2={35 + 111 * t / 4} stroke="#25323e" strokeDasharray="3 5"/><text x="54" y={39 + 111 * t / 4} textAnchor="end" className="chart-tick">{points.length ? num(logarithmic ? 10 ** (minY + dy * (1 - t / 4)) : minY + dy * (1 - t / 4), 3) : '—'}</text></g>)}
    {[0, 1, 2, 3, 4].map(t => <g key={t}><line x1={62 + 442 * t / 4} x2={62 + 442 * t / 4} y1="35" y2="146" stroke="#25323e" strokeDasharray="3 5"/><text x={62 + 442 * t / 4} y="163" textAnchor="middle" className="chart-tick">{points.length ? num(minX + dx * t / 4, 3) : '—'}</text></g>)}
    <line x1="62" x2="504" y1="146" y2="146" stroke="#617180"/>
    {points.length > 0 ? <><polyline points={points.map((p, i) => `${x(p[0])},${y(ys[i])}`).join(' ')} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round"/>{points.length<=50&&points.map((p,i)=><circle key={i} cx={x(p[0])} cy={y(ys[i])} r={points.length===1?3:1.8} fill={color}/>)}</> : <text x="280" y="93" textAnchor="middle" className="chart-empty">No numerical data yet</text>}
    <text x="283" y="185" textAnchor="middle" className="chart-label">{xLabel}</text><text transform="translate(14 95) rotate(-90)" textAnchor="middle" className="chart-label">{yLabel}{logarithmic ? ' · log₁₀' : ''}</text>
  </svg>;
}
