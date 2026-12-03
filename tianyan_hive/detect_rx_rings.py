"""Offline RX ring center detection on an externally rectified plane.

No camera/serial/motion access. No hidden arc completion is used as evidence.
Requires a supplied raw-to-plane homography and its nominal metric scale;
this v1 does not independently calibrate optics or solve a tilted marker plane.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import cv2
import numpy as np
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
SPEC_PATH = HERE / 'assets/rx_ring_spec.json'


def read_image(path, flags=cv2.IMREAD_COLOR):
    im = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), flags)
    if im is None:
        raise ValueError(f'Cannot decode {path}')
    return im


def save_image(path, im):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix, im)
    if not ok:
        raise ValueError(f'Cannot encode {path}')
    path.write_bytes(encoded.tobytes())


def project(H, points):
    points = np.asarray(points, np.float64).reshape(-1, 2)
    q = np.column_stack((points, np.ones(len(points)))) @ np.asarray(H).T
    if np.any(np.abs(q[:, 2]) < 1e-8):
        raise ValueError('Projection crosses plane horizon')
    return q[:, :2] / q[:, 2:]


def rectify(image, H_raw_to_plane_mm, mask=None, ppm=7.0):
    H = np.asarray(H_raw_to_plane_mm, np.float64)
    if H.shape != (3, 3) or not np.all(np.isfinite(H)) or abs(np.linalg.det(H)) < 1e-12:
        raise ValueError('Invalid homography')
    h, w = image.shape[:2]
    corners = np.array([[0,0],[w-1,0],[w-1,h-1],[0,h-1]], float)
    denominators = np.column_stack((corners, np.ones(4))) @ H[2]
    if not (np.all(denominators > 0) or np.all(denominators < 0)):
        raise ValueError('Homography horizon crosses source image')
    world = project(H, corners)
    lo = np.floor(world.min(axis=0))-1
    hi = np.ceil(world.max(axis=0))+1
    size = np.ceil((hi-lo)*ppm).astype(int)+1
    if np.any(size < 16) or np.any(size > 4096):
        raise ValueError('Invalid or oversized rectified canvas')
    plane_to_rect = np.array([[ppm,0,-lo[0]*ppm],[0,ppm,-lo[1]*ppm],[0,0,1.]])
    transform = plane_to_rect @ H
    rect = cv2.warpPerspective(image, transform, tuple(size), borderValue=(127,127,127))
    valid = cv2.warpPerspective(np.full((h,w),255,np.uint8),transform,tuple(size),
                                flags=cv2.INTER_NEAREST)>0
    valid = cv2.erode(valid.astype(np.uint8),np.ones((5,5),np.uint8))>0
    if mask is None:
        ignored = np.zeros(valid.shape, np.uint8)
    else:
        if mask.shape != (h,w):
            raise ValueError('Mask shape differs from source image')
        ignored = cv2.warpPerspective(mask,transform,tuple(size),
                                     flags=cv2.INTER_NEAREST,borderValue=255)
        ignored = cv2.dilate((ignored>0).astype(np.uint8),np.ones((3,3),np.uint8))*255
    return rect, valid, ignored, lo, plane_to_rect


def sample(image, points):
    p = np.asarray(points,np.float32)
    return cv2.remap(image,p[:,0].reshape(1,-1),p[:,1].reshape(1,-1),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0).ravel()


def photometric_support(gray, usable, center, scale, ppm, radii, width):
    theta = np.arange(96)*2*np.pi/96
    unit = np.column_stack((np.cos(theta),np.sin(theta)))
    results = []
    for r in radii:
        # Sample the actual black band, with whites on either side. Border
        # pixels are not filled or synthetically completed before measuring.
        sample_r = np.array([r-.30*width,r,r+.30*width,
                             r-width/2-1.0,r+width/2+1.0])*scale*ppm
        points = center[None,None,:]+unit[:,None,:]*sample_r[None,:,None]
        values = sample(gray,points.reshape(-1,2)).reshape(96,5)
        available = sample(usable,points.reshape(-1,2)).reshape(96,5)>254
        good = available.all(axis=1)
        black = np.median(values[:,:3],axis=1)
        contrast = (values[:,3].astype(float)+values[:,4])/2-black
        hit = good & (contrast>=16)
        quadrants = np.unique(np.flatnonzero(hit)//24).tolist()
        sectors = np.unique(np.flatnonzero(hit)//8).tolist()
        results.append({'centerline_radius_mm':float(r),
                        'available_angle_bins':int(good.sum()),
                        'supported_angle_bins':int(hit.sum()),
                        'supported_degrees_approx':float(hit.sum()*3.75),
                        'supported_fraction_of_full_ring':float(hit.mean()),
                        'supported_fraction_of_available':float(hit.sum()/max(good.sum(),1)),
                        'supported_quadrants':quadrants,'supported_30deg_sectors':sectors,
                        'median_contrast_gray':float(np.median(contrast[good])) if good.any() else None,
                        'good_ring':bool(hit.sum()>=18 and hit.sum()/max(good.sum(),1)>=.55
                                         and len(quadrants)>=3)})
    return results


def detect_rectified(image, valid, ignored, ppm, spec, proposal_centers_rect_px=None,
                     edge_thresholds=(45, 110)):
    start = time.perf_counter()
    gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY) if image.ndim==3 else image.copy()
    gray = cv2.GaussianBlur(gray,(0,0),.8)
    usable = (valid & (ignored==0)).astype(np.uint8)*255
    gx = cv2.Sobel(gray,cv2.CV_32F,1,0,ksize=3)
    gy = cv2.Sobel(gray,cv2.CV_32F,0,1,ksize=3)
    low, high = map(float, edge_thresholds)
    if not 0 < low < high:
        raise ValueError('Invalid Canny thresholds')
    canny = cv2.Canny(gray,low,high)
    # Edges are detected on original brightness first; removing the mask
    # cannot create artificial contour edges along a mask cut.
    ys,xs = np.nonzero((canny>0)&(usable>0))
    points = np.column_stack((xs,ys)).astype(float)
    gradient = np.column_stack((gx[ys,xs],gy[ys,xs]))
    norms = np.maximum(np.linalg.norm(gradient,axis=1),1)
    normals = gradient/norms[:,None]
    radii = np.asarray(spec['ring_centerline_radii_mm'],float)
    width = float(spec['line_width_mm'])
    boundaries = np.sort(np.concatenate((radii-width/2,radii+width/2)))*ppm
    votes = np.zeros(gray.shape,np.float32)
    for scale in (.97,1.,1.03):
        for r in boundaries:
            for sign in (-1,1):
                centers = np.rint(points+sign*r*scale*normals).astype(int)
                keep = ((centers[:,0]>=0)&(centers[:,0]<gray.shape[1])&
                        (centers[:,1]>=0)&(centers[:,1]<gray.shape[0]))
                c = centers[keep]
                np.add.at(votes,(c[:,1],c[:,0]),np.minimum(norms[keep]/250,1))
    votes = cv2.GaussianBlur(votes,(0,0),1.5)
    remaining = votes.copy()
    seeds = []
    for _ in range(12):
        _,peak,_,xy = cv2.minMaxLoc(remaining)
        if peak<=0:
            break
        seeds.append((np.asarray(xy,float),float(peak)))
        cv2.circle(remaining,xy,round(5*ppm),0,-1)
    # Automatic coarse proposals add starting positions only. Every proposal
    # still undergoes this detector's original fit, photometry and ambiguity
    # gates; no coarse support score can grant fine acceptance.
    for center in ([] if proposal_centers_rect_px is None else proposal_centers_rect_px):
        center = np.asarray(center, float)
        if center.shape != (2,) or not np.isfinite(center).all():
            raise ValueError('Invalid proposed center')
        x, y = np.rint(center).astype(int)
        if 0 <= x < valid.shape[1] and 0 <= y < valid.shape[0] and valid[y, x]:
            seeds.append((center, 0.))
    candidates=[]
    for seed,peak in seeds:
        p = np.r_[seed,1.]
        used_points = np.empty((0,2))
        labels = np.array([],int)
        for _ in range(3):
            delta=points-p[:2]
            distance=np.linalg.norm(delta,axis=1)
            orientation=np.abs(np.sum(delta*normals,axis=1)/np.maximum(distance,1))
            labels_all=np.argmin(np.abs(distance[:,None]-boundaries[None,:]*p[2]),axis=1)
            error=distance-boundaries[labels_all]*p[2]
            keep=(np.abs(error)<max(2.,.50*ppm))&(orientation>.85)
            if keep.sum()<24:
                break
            used_points=points[keep]
            labels=labels_all[keep]
            angle=np.arctan2(delta[keep,1],delta[keep,0])
            sectors=np.floor((angle+np.pi)/(2*np.pi)*12).astype(int)%12
            bucket=labels*12+sectors
            counts=np.bincount(bucket,minlength=72)
            weights=1/np.sqrt(np.maximum(counts[bucket],1))
            weights*=np.sqrt(len(weights)/np.sum(weights**2))
            target=boundaries[labels]
            def residual(q):
                return (np.linalg.norm(used_points-q[:2],axis=1)-target*q[2])*weights
            fit=least_squares(residual,p,bounds=(np.r_[seed-3*ppm,.93],np.r_[seed+3*ppm,1.07]),
                              loss='soft_l1',f_scale=1.2,max_nfev=60)
            p=fit.x
        if len(used_points)<24:
            continue
        support=photometric_support(gray,usable,p[:2],p[2],ppm,radii,width)
        score=float(np.mean([r['supported_fraction_of_full_ring'] for r in support]))
        errors=np.abs(np.linalg.norm(used_points-p[:2],axis=1)-boundaries[labels]*p[2])
        good_count=sum(r['good_ring'] for r in support)
        candidates.append({'center_rect_px':p[:2].tolist(),'scale_relative_to_spec':float(p[2]),
                           'score':score,'good_ring_count':good_count,'ring_support':support,
                           'edge_inliers':len(used_points),'edge_residual_median_mm':float(np.median(errors)/ppm),
                           'edge_residual_p90_mm':float(np.percentile(errors,90)/ppm),
                           'vote_peak':peak,
                           'passes_local_gates':bool(good_count>=2 and score>=.22),
                           'support_edges_rect_px':used_points[::max(1,len(used_points)//240)].tolist()})
    candidates.sort(key=lambda c:(c['passes_local_gates'],c['score']),reverse=True)
    # Duplicate nearby optimizations are one candidate, not extra center votes.
    unique=[]
    for c in candidates:
        if all(np.linalg.norm(np.array(c['center_rect_px'])-d['center_rect_px'])>3*ppm for d in unique):
            unique.append(c)
    best=unique[0] if unique else None
    runner=unique[1] if len(unique)>1 else None
    margin=best['score']-(runner['score'] if runner else 0) if best else 0
    accepted=bool(best and best['passes_local_gates'] and margin>=.06)
    return {'status':'accepted_provisional' if accepted else 'not_accepted',
            'accepted':accepted,'best_candidate':best,'runner_up_score_margin':float(margin),
            'candidates':unique[:5],'elapsed_detection_seconds':time.perf_counter()-start,
            'score_is_probability':False,
            'model':'externally rectified metric plane; gradient center votes + shared robust fit',
            'gates_are_experimental':True,
            'tilted_marker_independent_pose_solved':False,
            'hardware_commands_sent':False},votes


def analyze(image,H_raw_to_plane_mm,mask=None,ppm=7.0,spec=None,proposal_centers_plane_mm=None,
            edge_thresholds=(45, 110)):
    start=time.perf_counter()
    spec=spec or json.loads(SPEC_PATH.read_text(encoding='utf-8'))
    rect,valid,ignored,lo,plane_to_rect=rectify(image,H_raw_to_plane_mm,mask,ppm)
    seeds = None if proposal_centers_plane_mm is None else (np.asarray(proposal_centers_plane_mm, float).reshape(-1, 2)-lo)*ppm
    result,votes=detect_rectified(rect,valid,ignored,ppm,spec,seeds,edge_thresholds)
    best=result['best_candidate']
    if best:
        center=np.asarray(best['center_rect_px'])/ppm+lo
        best['center_plane_mm']=center.tolist()
        best['center_raw_px']=project(np.linalg.inv(H_raw_to_plane_mm),[center])[0].tolist()
    result.update({'elapsed_total_seconds':time.perf_counter()-start,
                   'H_raw_to_plane_mm':np.asarray(H_raw_to_plane_mm).tolist(),
                   'plane_to_rectified':plane_to_rect.tolist(),
                   'plane_canvas_minimum_mm':lo.tolist(),'pixels_per_mm':ppm,
                   'spec':spec,'coordinate_status':'inherited nominal plane calibration, not mechanical XY'})
    result['additional_proposal_count'] = 0 if seeds is None else len(seeds)
    result['canny_edge_thresholds'] = list(edge_thresholds)
    overlay=rect.copy()
    overlay[ignored>0]=(overlay[ignored>0].astype(float)*.55+np.array([125,0,125])*.45).astype(np.uint8)
    if best:
        c=np.asarray(best['center_rect_px'])
        for r in spec['ring_centerline_radii_mm']:
            cv2.circle(overlay,tuple(np.rint(c).astype(int)),round(r*ppm*best['scale_relative_to_spec']),
                       (255,220,0),1,cv2.LINE_AA)
        for pt in best['support_edges_rect_px']:
            cv2.circle(overlay,tuple(np.rint(pt).astype(int)),1,(0,210,40),-1)
        cv2.drawMarker(overlay,tuple(np.rint(c).astype(int)),(0,0,255),cv2.MARKER_CROSS,20,2)
    return result,overlay


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image',type=Path,required=True)
    p.add_argument('--calibration',type=Path,required=True,help='JSON containing H_raw_to_plane_mm')
    p.add_argument('--mask',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--ppm',type=float,default=7)
    args=p.parse_args()
    calibration=json.loads(args.calibration.read_text(encoding='utf-8'))
    H=np.asarray(calibration['H_raw_to_plane_mm'],float)
    result,overlay=analyze(read_image(args.image),H,
                           read_image(args.mask,cv2.IMREAD_GRAYSCALE) if args.mask else None,args.ppm)
    result['source_image']=args.image.name
    result['source_sha256']=hashlib.sha256(args.image.read_bytes()).hexdigest()
    result['calibration_file']=args.calibration.name
    result['calibration_sha256']=hashlib.sha256(args.calibration.read_bytes()).hexdigest()
    result['mask_file']=args.mask.name if args.mask else None
    result['mask_sha256']=hashlib.sha256(args.mask.read_bytes()).hexdigest() if args.mask else None
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'detection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    save_image(args.out/'detection_rectified.png',overlay)
    print(json.dumps({'status':result['status'],'seconds':result['elapsed_total_seconds'],
                      'candidate_center_plane_mm':result['best_candidate']['center_plane_mm'] if result['best_candidate'] else None}))


if __name__=='__main__':
    main()
