"""Cell-centered orthogonal finite volumes for -div(a grad u)=source."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import numpy as np
from scipy.sparse import diags, lil_matrix

from .contracts import validated
from .limits import MAX_FRAMES
from .mesh import generate_mesh
from .numerics import linear_solve


def array(value: Any, shape: tuple[int, int], name: str) -> Any:
    a=np.asarray(value,dtype=float)
    if a.ndim==0:
        a=np.full(shape,float(a))
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError(f'{name} requires scalar or array shape {shape}, finite values')
    return a


def solve(model: dict[str, Any], cancel: Callable[[],bool] | None = None) -> dict[str, Any]:
    start=time.perf_counter()
    m=validated(model)
    if m['physics'] not in ('thermal','electrostatics'):
        raise ValueError('diffusion requires thermal or electrostatics')
    def check() -> None:
        if cancel and cancel():
            raise RuntimeError('cancelled')
    check()
    mesh=generate_mesh(m)
    ny,nx=mesh['shape']
    shape=(ny,nx)
    line=m['geometry']['kind']=='line'
    dx,dy=mesh['spacing'].values()
    volume=dx if line else dx*dy
    electric=m['physics']=='electrostatics'
    coefficient='permittivity' if electric else 'conductivity'
    source_key='charge_density' if electric else 'source'
    if set(m['equation']) - {source_key}:
        raise ValueError('unsupported diffusion equation options')
    a=array(m['material'][coefficient],shape,coefficient)
    source=array(m['equation'].get(source_key,0),shape,source_key)
    if np.any(a<=0):
        raise ValueError('coefficient must be positive')
    A=lil_matrix((nx*ny,nx*ny))
    b=source.ravel()*volume
    edges: list[tuple[int,str,float,float]]=[]
    anchored=False
    for j in range(ny):
        for i in range(nx):
            p=j*nx+i
            for di,dj,side,distance,face in [(-1,0,'left',dx,1 if line else dy),
                (1,0,'right',dx,1 if line else dy), (0,-1,'bottom',dy,dx),(0,1,'top',dy,dx)]:
                if line and dj:
                    continue
                ii,jj=i+di,j+dj
                if 0<=ii<nx and 0<=jj<ny:
                    harmonic=2*a[j,i]*a[jj,ii]/(a[j,i]+a[jj,ii])
                    g=harmonic*face/distance
                    A[p,p]+=g
                    A[p,jj*nx+ii]-=g
                else:
                    bc=m['boundaries'][side]
                    kind=bc['kind']
                    if kind=='dirichlet':
                        g=a[j,i]*face/(distance/2)
                        c=-g*float(bc['value'])
                        anchored=True
                    elif kind=='robin':
                        g=face/(distance/(2*a[j,i])+1/float(bc['h']))
                        c=-g*float(bc['ambient'])
                        anchored=True
                    else:
                        g=0.
                        c=(float(bc.get('value',0)) if kind=='flux' else 0.)*face
                    A[p,p]+=g
                    b[p]-=c
                    edges.append((p,side,g,c))
    if not anchored:
        raise ValueError('at least one Dirichlet or Robin anchor is required; pure Neumann unsupported')
    A=A.tocsr()
    assembly=time.perf_counter()-start
    settings=m['solver']
    method=settings['method']
    if electric and method!='steady':
        raise ValueError('electrostatics requires steady method')
    frames=[]
    if method=='steady':
        u,diag,history=linear_solve(A,b,settings)
        storage=0.
        balance_field=u
        final_time=0.
    else:
        capacity=float(m['material']['density'])*float(m['material']['specific_heat'])*volume
        theta={'explicit':0.,'implicit':1.,'crank_nicolson':.5}[method]
        dt=settings['dt']
        steps=max(1,int(np.ceil(settings['final_time']/dt-1e-12)))
        if steps>settings['max_steps']:
            raise ValueError('time integration exceeds max_steps')
        stride=settings['output_interval']
        if int(np.ceil(steps/stride))+1>MAX_FRAMES:
            raise ValueError(f'output exceeds {MAX_FRAMES} stored frames; increase output_interval')
        stable=capacity/float(A.diagonal().max())
        if theta==0 and dt>stable*(1+1e-12):
            raise ValueError(f'explicit stability requires dt <= {stable:g}')
        u=array(m['initial'].get('value',300),shape,'initial').ravel()
        frames.append({'time':0.,'fields':{'temperature':u.reshape(shape).copy()}})
        history=[]
        final_time=0.
        for step in range(1,steps+1):
            check()
            h=min(dt,settings['final_time']-final_time)
            old=u.copy()
            rhs=(capacity/h)*old-(1-theta)*(A@old)+b
            if theta:
                u,diag,_=linear_solve(diags(np.full(nx*ny,capacity/h))+theta*A,rhs,settings)
            else:
                u=rhs*h/capacity
                diag={'matrix_dimensions':list(A.shape),'nonzeros':int(A.nnz),'iterations':0,
                      'residual_norm':float(np.linalg.norm(capacity/h*(u-old)+A@old-b)),
                      'termination':'explicit update completed','relative_residual':0.}
                diag['relative_residual']=diag['residual_norm']/max(float(np.linalg.norm(rhs)),1e-300)
            if not np.isfinite(u).all():
                raise RuntimeError('transient diffusion diverged')
            final_time=min(settings['final_time'],step*dt)
            balance_field=theta*u+(1-theta)*old
            storage=float(np.sum(capacity*(u-old)/h))
            residual=float(np.linalg.norm(capacity*(u-old)/h+A@balance_field-b))
            history.append({'iteration':step,'time':final_time,'residual':residual})
            if step%stride==0 or step==steps:
                frames.append({'time':final_time,'fields':{'temperature':u.reshape(shape).copy()}})
        diag['explicit_stability_dt']=stable
    check()
    U=u.reshape(shape)
    fx=np.zeros((ny,nx+1))
    fy=np.zeros((ny+1,nx))
    fx[:,1:nx]=-2*a[:,:-1]*a[:,1:]/(a[:,:-1]+a[:,1:])*(U[:,1:]-U[:,:-1])/dx
    if not line:
        fy[1:ny,:]=-2*a[:-1,:]*a[1:,:]/(a[:-1,:]+a[1:,:])*(U[1:,:]-U[:-1,:])/dy
    boundary_integrals={s:0. for s in m['boundaries']}
    for p,side,g,c in edges:
        j,i=divmod(p,nx)
        flux=g*u[p]+c
        boundary_integrals[side]+=float(g*balance_field[p]+c)
        if side=='left':
            fx[j,0]=-flux/(1 if line else dy)
        elif side=='right':
            fx[j,-1]=flux/(1 if line else dy)
        elif side=='bottom':
            fy[0,i]=-flux/dx
        else:
            fy[-1,i]=flux/dx
    qx=(fx[:,:-1]+fx[:,1:])/2
    qy=(fy[:-1,:]+fy[1:,:])/2
    gx=-qx/a
    gy=-qy/a
    field='potential' if electric else 'temperature'
    fields={field:U}
    units={field:'V' if electric else 'K'}
    if electric:
        fields.update(electric_field_x=gx*-1,electric_field_y=gy*-1,
                      electric_field_magnitude=np.hypot(gx,gy),electric_flux_x=qx,electric_flux_y=qy)
        # q=-epsilon grad(phi), so E=q/epsilon.
        fields['electric_field_x']=qx/a
        fields['electric_field_y']=qy/a
        units.update(electric_field_x='V/m',electric_field_y='V/m',electric_field_magnitude='V/m',
                     electric_flux_x='C/m2',electric_flux_y='C/m2')
    else:
        fields.update(heat_flux_x=qx,heat_flux_y=qy,temperature_gradient_x=gx,temperature_gradient_y=gy)
        units.update(heat_flux_x='W/m2',heat_flux_y='W/m2',temperature_gradient_x='K/m',temperature_gradient_y='K/m')
    total_source=float(np.sum(source)*volume)
    outflux=sum(boundary_integrals.values())
    diag.update(converged=True,termination='steady solution' if method=='steady' else 'final time reached',
        balance_error=outflux-total_source+storage,integrated_source=total_source,
        outward_boundary_flux=boundary_integrals,storage_rate=storage,
        assembly_seconds=assembly,total_seconds=time.perf_counter()-start,final_time=final_time)
    return {'fields':fields,'units':units,'x':np.asarray(mesh['x']),'y':np.asarray(mesh['y']),
            'diagnostics':diag,'history':history,'frames':frames,
            'metadata':{'field_location':'cell centers','dimension':1 if line else 2,
                        'flux_convention':'positive outward; source per volume, unit cross-section in 1D',
                        'mesh':mesh,'method':'cell-centered finite volume, harmonic face coefficient'}}
