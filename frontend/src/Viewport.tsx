import { useEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls, Line, Html } from '@react-three/drei';
import * as THREE from 'three';
import { axes, contourColor, displayDimensions, grid, integrateStreamline, sample } from './fields';
import type { Field, Model, Probe, Result } from './types';
import { num } from './types';

export type ViewOptions = { mode: string; palette: string; min: number; max: number; vectors: boolean; vectorScale: number; streamlines: boolean; seeds: number; step: number; stagnation: number; tracers: boolean; deformation: boolean; exaggeration: number; camera: string; reset: number };
type Props = { model: Model; result: Result | null; field?: Field; x: number[]; y: number[]; options: ViewOptions; probe: Probe | null; onProbe: (x: number, y: number) => void };

function Camera({ model, options }: Pick<Props, 'model' | 'options'>) {
  const { camera, size, controls, invalidate } = useThree();
  const {length,height}=displayDimensions(model.geometry);
  useEffect(() => {
    const orthographic = camera as THREE.OrthographicCamera;
    const d = Math.max(length, height);
    if (options.camera === 'isometric') camera.position.set(length / 2 + d * .45, height / 2 - d * .65, d);
    else camera.position.set(length / 2, height / 2, d * 2);
    camera.up.set(0, 1, 0); camera.lookAt(length / 2, height / 2, 0);
    orthographic.zoom = Math.min(size.width * .76 / length, size.height * .64 / height);
    orthographic.updateProjectionMatrix();
    if (controls && 'target' in controls) { (controls as unknown as { target: THREE.Vector3; update: () => void }).target.set(length / 2, height / 2, 0); (controls as unknown as { update: () => void }).update(); }
    invalidate();
  }, [camera, controls, size.width, size.height, length, height, options.camera, options.reset, invalidate]);
  return <OrbitControls makeDefault target={[length / 2, height / 2, 0]} enableDamping dampingFactor={.12} minZoom={.03} maxZoom={1e6}/>;
}

function Surface({ model, field, x, y, options }: Pick<Props, 'model' | 'field' | 'x' | 'y' | 'options'>) {
  const {length,height}=displayDimensions(model.geometry);
  const geometry = useMemo(() => {
    if (!field || !x.length || !y.length) return null;
    const values = grid(field);
    const xx = [0, ...x, length], yy = y.length === 1 ? [0, height] : [0, ...y, height];
    const positions: number[] = [], colors: number[] = [], indices: number[] = [];
    for (let j = 0; j < yy.length; j++) for (let i = 0; i < xx.length; i++) {
      const ii = Math.max(0, Math.min(values[0].length - 1, i - 1)), jj = y.length === 1 ? 0 : Math.max(0, Math.min(values.length - 1, j - 1));
      positions.push(xx[i], yy[j], 0);
      // HTML legends use sRGB; Three vertex attributes use linear RGB.
      const color=new THREE.Color(...contourColor(values[jj][ii], options.min, options.max, options.palette === 'diverging')).convertSRGBToLinear();
      colors.push(color.r,color.g,color.b);
      if (i < xx.length - 1 && j < yy.length - 1) { const a = j * xx.length + i, b = a + xx.length; indices.push(a, a + 1, b, a + 1, b + 1, b); }
    }
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3)); geo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3)); geo.setIndex(indices); geo.computeVertexNormals(); return geo;
  }, [field, x, y, length, height, options.min, options.max, options.palette]);
  useEffect(() => () => geometry?.dispose(), [geometry]);
  return <>
    {geometry && options.mode !== 'mesh' ? <mesh geometry={geometry}><meshBasicMaterial vertexColors toneMapped={false} side={THREE.DoubleSide}/></mesh> : <mesh position={[length/2, height/2, -.001]}><planeGeometry args={[length, height]}/><meshBasicMaterial color="#142b38" side={THREE.DoubleSide}/></mesh>}
    <Line points={[[0,0,.002],[length,0,.002],[length,height,.002],[0,height,.002],[0,0,.002]]} color="#82bdcb" lineWidth={1}/>
    {(options.mode === 'mesh' || options.mode === 'contour-mesh') && <GridLines model={model} height={height}/>}
    <Line points={[[0,-height*.12,0],[length,-height*.12,0]]} color="#546c7c" lineWidth={1}/>
    <Html position={[length/2,-height*.12,0]} center className="dimension-label">{num(length)} m</Html>
    <Html position={[-length*.04,height/2,0]} center className="axis-label">y</Html><Html position={[length*1.025,0,0]} center className="axis-label">x</Html>
  </>;
}
function GridLines({ model, height }: {model: Model; height: number}) {
  const {lines,nodes} = useMemo(() => {
    const pts: number[] = [], vertices: number[]=[], nx = model.mesh.nx, ny = model.geometry.kind === 'line' ? 1 : model.mesh.ny, length = model.geometry.length;
    for (let i = 1; i < nx; i++) pts.push(i * length / nx, 0, .003, i * length / nx, height, .003);
    for (let j = 1; j < ny; j++) pts.push(0, j * height / ny, .003, length, j * height / ny, .003);
    if(model.geometry.kind==='line')for(let i=0;i<=nx;i++)vertices.push(i*length/nx,height/2,.005);
    else for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++)vertices.push(i*length/nx,j*height/ny,.005);
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    const nodeGeometry=new THREE.BufferGeometry();nodeGeometry.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
    return {lines:geo,nodes:nodeGeometry};
  }, [model, height]);
  useEffect(() => () => {lines.dispose();nodes.dispose();}, [lines,nodes]);
  const length=model.geometry.length,line=model.geometry.kind==='line';
  return <><lineSegments geometry={lines}><lineBasicMaterial color="#86a8ba" transparent opacity={.36}/></lineSegments><points geometry={nodes}><pointsMaterial color="#99cfdd" size={3} sizeAttenuation={false} toneMapped={false}/></points><Html position={[-length*.09,height/2,.006]} center className="mesh-side-label"><span data-testid="mesh-side-left">left</span></Html><Html position={[length*1.09,height/2,.006]} center className="mesh-side-label">right</Html>{!line&&<><Html position={[length/2,-height*.05,.006]} center className="mesh-side-label">bottom</Html><Html position={[length/2,height*1.05,.006]} center className="mesh-side-label">top</Html></>}</>;
}

function Vectors({ result, options, model }: {result: Result; options: ViewOptions; model: Model}) {
  const {height,isRibbon}=displayDimensions(model.geometry);
  const pair = result.fields.velocity_x ? ['velocity_x','velocity_y'] : result.fields.heat_flux_x ? ['heat_flux_x','heat_flux_y'] : ['electric_field_x','electric_field_y'];
  const u = result.fields[pair[0]], v = result.fields[pair[1]];
  const coordinate=result.metadata.field_coordinates?.[pair[0]];
  const [x, y] = useMemo(() => coordinate?.x ? [coordinate.x as number[],(coordinate.y??[0]) as number[]] : u ? axes(u, result.x, result.y, model.geometry.length) : [[],[]], [coordinate,u,result.x,result.y,model.geometry.length]);
  const geometry = useMemo(() => {
    const pts: number[] = [];
    if (u && v) for (let j = 0; j < y.length; j += Math.max(1, Math.ceil(y.length / 15))) for (let i = 0; i < x.length; i += Math.max(1, Math.ceil(x.length / 22))) {
      const ux = sample(u, x, y, x[i], y[j]) || 0, vy = sample(v, x, y, x[i], y[j]) || 0;
      const a = ux * options.vectorScale, b = vy * options.vectorScale, px = x[i], py = isRibbon ? height/2 : y[j], z = .007;
      if (!Number.isFinite(a + b) || a*a+b*b === 0) continue;
      pts.push(px,py,z,px+a,py+b,z,px+a,py+b,z,px+a-a*.25+b*.14,py+b-b*.25-a*.14,z,px+a,py+b,z,px+a-a*.25-b*.14,py+b-b*.25+a*.14,z);
    }
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3)); return geo;
  }, [u, v, x, y, options.vectorScale, height, isRibbon]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const paths = useMemo(() => !u || !v || y.length < 2 ? [] : Array.from({length: options.seeds}, (_, i) => integrateStreamline(u, v, x, y, [x[0] + (x.at(-1)! - x[0]) * .05, y[0] + (y.at(-1)! - y[0]) * (i + .5) / options.seeds], options.step, 800, options.stagnation)), [u,v,x,y,options.seeds,options.step,options.stagnation]);
  return <>
    {options.vectors && <lineSegments geometry={geometry}><lineBasicMaterial color="#eafff7" transparent opacity={.83}/></lineSegments>}
    {options.streamlines && paths.filter(p => p.length > 1).map((path, i) => <Line key={i} points={path.map(p => [p[0],p[1],.009])} color="#f4f3bd" transparent opacity={.8} lineWidth={1}/>)}
    {options.tracers && u && v && <Tracers u={u} v={v} x={x} y={y} seeds={options.seeds} stagnation={options.stagnation} radius={model.geometry.length*.003}/>}
  </>;
}

function Tracers({ u, v, x, y, seeds, stagnation, radius }: {u: Field; v: Field; x: number[]; y: number[]; seeds: number; stagnation: number; radius: number}) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const positions = useRef<[number,number][]>([]), elapsed = useRef(0);
  const matrix = useMemo(() => new THREE.Matrix4(), []);
  useEffect(() => { positions.current = Array.from({length: seeds}, (_, i) => [x[0]+(x.at(-1)!-x[0])*.05,y[0]+(y.at(-1)!-y[0])*(i+.5)/seeds]); elapsed.current = 0; }, [u,v,x,y,seeds]);
  useFrame((_, delta) => {
    if (!ref.current) return;
    elapsed.current += Math.min(delta,.05);
    positions.current.forEach((p,i) => {
      const ux = sample(u,x,y,p[0],p[1]), vy = sample(v,x,y,p[0],p[1]);
      if (ux == null || vy == null || Math.hypot(ux,vy) <= stagnation || elapsed.current > 20) p = [x[0]+(x.at(-1)!-x[0])*.05,y[0]+(y.at(-1)!-y[0])*(i+.5)/seeds];
      else {
        // Passive particles integrate the actual velocity in simulation seconds.
        const dt = Math.min(delta,.05), mx = p[0]+ux*dt/2, my=p[1]+vy*dt/2;
        p = [p[0]+(sample(u,x,y,mx,my)??ux)*dt,p[1]+(sample(v,x,y,mx,my)??vy)*dt];
      }
      positions.current[i] = p; matrix.makeTranslation(p[0],p[1],.012); ref.current!.setMatrixAt(i,matrix);
    });
    if (elapsed.current>20) elapsed.current=0;
    ref.current.instanceMatrix.needsUpdate=true;
  });
  return <instancedMesh ref={ref} args={[undefined,undefined,seeds]}><sphereGeometry args={[radius,8,6]}/><meshBasicMaterial color="#fff7c2"/></instancedMesh>;
}

function Deformation({ result, model, exaggeration }: {result: Result; model: Model; exaggeration: number}) {
  const displacement = result.fields.displacement;
  if (!displacement || Array.isArray(displacement[0])) return null;
  const d = displacement as number[], {length,height} = displayDimensions(model.geometry), beam = model.equation.kind === 'beam';
  const points = d.map((value,i) => [i*length/Math.max(1,d.length-1)+(beam ? 0 : value*exaggeration), height/2+(beam ? value*exaggeration : 0), .015] as [number,number,number]);
  return <><Line points={[[0,height/2,.013],[length,height/2,.013]]} color="#c5d3e0" dashed dashSize={length*.02} gapSize={length*.01}/><Line points={points} color="#ffd075" lineWidth={3}/></>;
}

export function Viewport(props: Props) {
  const { model, result, field, options, probe, onProbe } = props;
  const {height:displayHeight,isRibbon}=displayDimensions(model.geometry);
  const size = Math.max(model.geometry.length, displayHeight);
  return <div className="canvas-wrap" data-testid="field-viewport" data-display-length={model.geometry.length} data-display-height={displayHeight} data-ribbon={isRibbon}>
    <Canvas orthographic camera={{ position: [model.geometry.length/2,displayHeight/2,size*2], near: .00001, far: Math.max(10000,size*100) }} gl={{ antialias: true, alpha: true }} onCreated={({gl})=>gl.setClearColor('#101923',1)}>
      <Camera model={model} options={options}/>
      <gridHelper args={[size*4,40,'#253342','#1c2935']} rotation={[Math.PI/2,0,0]} position={[model.geometry.length/2,displayHeight/2,-.02]}/>
      <Surface {...props}/>
      {result && <Vectors result={result} options={options} model={model}/>}
      {result && options.deformation && <Deformation result={result} model={model} exaggeration={options.exaggeration}/>}
      <mesh position={[model.geometry.length/2,displayHeight/2,.02]} onClick={event => { if (event.delta > 5) return; event.stopPropagation(); onProbe(event.point.x, isRibbon ? props.y[0]??0 : event.point.y); }}>
        <planeGeometry args={[model.geometry.length,displayHeight]}/><meshBasicMaterial transparent opacity={0} depthWrite={false}/>
      </mesh>
      {probe && <><mesh position={[probe.x,isRibbon?displayHeight/2:probe.y,.025]}><ringGeometry args={[size*.007,size*.012,24]}/><meshBasicMaterial color="#fff3bf" side={THREE.DoubleSide}/></mesh><Html position={[probe.x,isRibbon?displayHeight/2:probe.y,.025]} className="probe-label"><span>PROBE</span>{num(probe.value)}</Html></>}
    </Canvas>
    <div className="viewport-meta"><span className="live-dot"/> {field ? 'NUMERICAL FIELD' : 'GEOMETRY PREVIEW'} <i/> SI UNITS <i/> 2D REPRESENTATION</div>
    {!field && <div className="empty-overlay"><span>Ready for your next insight.</span><small>Configure the model and run a simulation to reveal the field.</small></div>}
    <div className="viewport-hint">Drag to orbit <span>·</span> Shift + drag to pan <span>·</span> Scroll to zoom <span>·</span> Click to probe</div>
    {options.deformation && result?.fields.displacement && <div className="deformation-label">Deformation ×{num(options.exaggeration)} · visual exaggeration</div>}
    {options.tracers && <div className="tracer-label">Passive tracers · actual velocity · 1× simulation time · reinjected at seeds</div>}
  </div>;
}
