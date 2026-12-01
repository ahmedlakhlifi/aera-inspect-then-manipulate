"""Encoder-only Ned forward kinematics and calibrated RGB-D projection.

Geometry is copied from NedCamera.proto. No Supervisor object/camera pose is
read here. Webots device axes: forward +X, image left +Y and image up +Z.
"""
import math
import numpy as np

BASE_POSITION=np.array([4.40242,.513432,.739997])
BASE_ANGLE=.7854
AXES=[(0,0,1),(-1,0,.000796),(0,0,1),(-.000796,1,.000001),(-1,0,.000001),(1,0,.000796)]
OFFSETS=[(0,0,.1065),(0,0,.065),(.221,.012,0),(.032,.042,0),(0,0,.188),(.0197,.00925,0)]
REST_ROTATIONS=[(0,0,1,0),(0,-1,0,1.57),(0,0,1,0),(-.5775032287046065,-.5775032287046065,-.5770442285228318,2.093475),(-.000397999936955223,-.9999998415960377,.000397999936955223,1.570796),(0,1,0,1.57)]
WIDTH=HEIGHT=1280
FOV=1.65

def rotation(axis,angle):
    axis=np.asarray(axis,float);axis=axis/np.linalg.norm(axis)
    x,y,z=axis;K=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+math.sin(angle)*K+(1-math.cos(angle))*(K@K)

def hand_pose(joints):
    R=rotation((0,0,1),BASE_ANGLE);p=BASE_POSITION.copy()
    for q,axis,offset,rest in zip(joints,AXES,OFFSETS,REST_ROTATIONS):
        # Each endpoint is at its hinge anchor, so the anchor translation is
        # unaffected by that joint's rotation. The rest orientation follows it.
        p=p+R@np.asarray(offset);R=R@rotation(axis,q)@rotation(rest[:3],rest[3])
    return p,R

# Rigid wrist mount calibrated once from geometry at the hover posture.
# Camera is 120 mm above and 140 mm to the side of the hand at this posture.
# It then moves rigidly with the hand; it is never aimed using object truth.
_P,_R=hand_pose([1.6,.69,.30,0,0,0])
MOUNT_OFFSET=_R.T@np.array([.14,0,.12])
MOUNT_ROTATION=_R.T@np.array([[0.,0.,1.],[0.,1.,0.],[-1.,0.,0.]])

def camera_pose(joints):
    p,R=hand_pose(joints)
    return p+R@MOUNT_OFFSET,R@MOUNT_ROTATION

def pixel_points(u,v,depth,position,orientation):
    f=WIDTH/(2*math.tan(FOV/2))
    rays=np.column_stack((np.ones(len(u)),(WIDTH/2-np.asarray(u)-.5)/f,
                          (HEIGHT/2-np.asarray(v)-.5)/f))
    camera=np.asarray(depth)[:,None]*rays
    return camera,camera@np.asarray(orientation).T+np.asarray(position)

def measure(mask,depth,pose):
    valid=mask & np.isfinite(depth) & (depth>.025) & (depth<1.5)
    v,u=np.nonzero(valid)
    if len(u)<12:raise ValueError('Insufficient valid wrist RGB-D pixels')
    camera,world=pixel_points(u,v,depth[v,u],*pose)
    return dict(xyz=np.median(world,axis=0).tolist(),camera_xyz=np.median(camera,axis=0).tolist(),
                top_z=float(np.percentile(world[:,2],95)),pixels=len(u),
                bbox=[int(u.min()),int(v.min()),int(u.max()),int(v.max())])
