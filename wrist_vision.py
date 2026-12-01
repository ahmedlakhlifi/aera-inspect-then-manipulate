"""Moving RGB-D camera -> world coordinates -> persistent visual memory.

Encoder forward kinematics compensates camera movement. Last visual object
positions can persist off-screen, explicitly marked remembered, never fresh.
"""
import os,json,math,time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from wrist_geometry import camera_pose,measure,pixel_points,WIDTH,HEIGHT
from fastsam_sift import FastSAMSIFT
from feature_database import FeatureDatabase
from vision import arc,BASE_XY

class WristVision:
    def __init__(self,sim,out):
        self.camera=sim.getDevice('wrist_rgb');self.depth=sim.getDevice('wrist_depth')
        self.display=sim.getDevice('perception_display')
        self.camera.enable(64);self.depth.enable(64)
        self.out=out;self.index=0;self.mode='wrist-fastsam-sift'
        self.origin_angle=None;self.baseline_top=None;self.target_reference=None
        self.recognizer=FastSAMSIFT(affine_views=True);self.pose_provider=None;self.memory={}
        self.feature_bank=None
        self.database=FeatureDatabase(out/'probe-memory.sqlite' if 'NED_STOP_PROBE' in os.environ else out.parent.parent/'memory'/'wrist_features_abc_v1.sqlite')
        self.scan_mode=False;self.last_current=False
        self.allow_unknown=True

    def image(self):
        rgb=np.frombuffer(self.camera.getImage(),np.uint8).reshape(HEIGHT,WIDTH,4)[:,:,[2,1,0]].copy()
        depth=np.asarray(self.depth.getRangeImage(),np.float32).reshape(HEIGHT,WIDTH)
        return rgb,depth

    def publish(self,image):
        image.save(self.out/'camera-live-tmp.png')
        try:(self.out/'camera-live-tmp.png').replace(self.out/'camera-live.png')
        except PermissionError:pass

    def preview(self,base_angle,processing=False):
        pixels=self.camera.getImage()
        if not pixels or not math.isfinite(base_angle):
            return
        image=Image.frombytes('RGB',(WIDTH,HEIGHT),pixels,'raw','BGRX').resize((440,440),Image.Resampling.BILINEAR)
        draw=ImageDraw.Draw(image)
        draw.rectangle((0,0,440,23),fill='#192631')
        stage='Processing wrist image' if processing else 'Live wrist camera'
        draw.text((8,5),f'{stage}   |   Arm angle {math.degrees(base_angle):+.0f}°',fill='white')
        self.publish(image)

    def capture(self,stem='capture'):
        rgb,depth=self.image();Image.fromarray(rgb).save(self.out/(stem+'-rgb.png'))
        np.savez_compressed(self.out/(stem+'-depth.npz'),depth=depth)
        return dict(frame=stem)

    def observe(self,hand,fingers,sim_time,save=True,look=None):
        joints=self.pose_provider()
        if not save:
            self.preview(joints[0])
            return
        self.preview(joints[0],processing=True)
        rgb,depth=self.image();pose=camera_pose(joints)
        started=time.perf_counter();stem=f'frame-{self.index:04d}';self.index+=1
        frame=str(self.out.name)+'/'+stem
        Image.fromarray(rgb).save(self.out/(stem+'-rgb.png'));np.savez_compressed(self.out/(stem+'-depth.npz'),depth=depth)
        im=Image.fromarray(rgb);draw=ImageDraw.Draw(im);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',22)
        details=[];visible={};updates=[]
        proposals=self.recognizer.proposals(rgb,full_frame=True)
        for proposal in proposals:
            try:measurement=measure(proposal['mask'],depth,pose)
            except ValueError:continue
            xyz=measurement['xyz'];radius=np.linalg.norm(np.array(xyz[:2])-BASE_XY)
            if not (.735<xyz[2]<.95 and .18<radius<.7):continue
            match=self.recognizer.identify(rgb,proposal);name=match['identity']
            # The sensing experiment maps the tabletop workspace, not features
            # on the robot itself. A known reference can still be observed when
            # lifted; anonymous regions above the table-object band are excluded.
            if not name and not (.747<xyz[2]<.81):continue
            detail=dict(box=proposal['box'],measurement=measurement,**match);details.append(detail)
            if name and (name not in visible or match['inliers']>visible[name]['inliers']):
                visible[name]=dict(**measurement,identity=name,inliers=match['inliers'],observed_at=sim_time,observed_frame=stem)
            coords,desc=self.recognizer.scene_features(rgb,proposal)
            if desc is not None:
                uv=np.clip(np.round(coords).astype(int),0,WIDTH-1);u,v=uv[:,0],uv[:,1]
                valid=proposal['mask'][v,u] & np.isfinite(depth[v,u]) & (depth[v,u]>.025) & (depth[v,u]<1.5)
                u,v=u[valid],v[valid];descriptors=desc[valid]
                # Cap writes per proposal to bound database growth and scan
                # latency; each retained descriptor still has all 128 values.
                u,v,descriptors=u[:160],v[:160],descriptors[:160]
                if len(u):
                    _,points=pixel_points(u,v,depth[v,u],*pose)
                    update=self.database.register(name or 'unidentified',descriptors,points,frame,pose,measurement,[(proposal['box'][0]+proposal['box'][2])/2,(proposal['box'][1]+proposal['box'][3])/2])
                    updates.append(dict(identity=name,**update))
            x1,y1,x2,y2=proposal['box'];color='#66ffaa' if name else '#ffd466'
            draw.rectangle(proposal['box'],outline=color,width=3)
            draw.text((x1,max(40,y1-25)),f"{name or 'tentative features'} | {match['inliers']} inliers",fill=color,font=font)
        self.memory.update(visible);self.last_current='atlas' in visible
        r,g,b=rgb.astype(float).transpose(2,0,1)
        target_mask=(g>50)&(g>r*1.5)&(g>b*1.25)
        try:
            target=measure(target_mask,depth,pose)
            box=target['bbox']
            if self.target_reference is None and min(box[0],box[1],WIDTH-1-box[2],HEIGHT-1-box[3])>10 and target['pixels']>300:
                self.target_reference=target['xyz']
            draw.rectangle(target['bbox'],outline='#66ff88',width=3)
        except ValueError:target=None
        if look is not None:
            packet=self.feature_bank.frame(self.recognizer,rgb,depth,pose,proposals,self.target_reference,
                                           float(os.environ['NED_GOAL']))
            (self.out/(stem+'-object-ids.json')).write_text(json.dumps(dict(look=look,frame=stem,objects=packet)))
        if self.origin_angle is None and 'atlas' in visible:
            block=visible['atlas'];self.origin_angle=math.atan2(block['xyz'][1]-BASE_XY[1],block['xyz'][0]-BASE_XY[0]);self.baseline_top=block['top_z']
        counts=self.database.counts()
        (self.out/'wrist-status.json').write_text(json.dumps(dict(visible=list(visible),database_counts=counts,frame=stem,camera_position=pose[0].tolist())))
        draw.rectangle((0,0,WIDTH,38),fill='#101828')
        draw.text((8,6),f"WRIST CAMERA | visible: {', '.join(visible) or 'none'} | landmarks {counts['total_features']} ({counts['confirmed_features']} confirmed)",fill='white',font=font)
        self.publish(im);im.save(self.out/(stem+'-overlay.png'));im.save(self.out/'camera-latest.png')
        metadata=dict(camera='wrist',pose_source='six joint encoders + Ned geometry + rigid mount',camera_position=pose[0].tolist(),camera_orientation=pose[1].tolist(),joints=joints,
                      visible=list(visible),candidates=details,database_updates=updates,database_counts=counts,sim_time=sim_time,seconds=time.perf_counter()-started)
        (self.out/(stem+'-recognition.json')).write_text(json.dumps(metadata,indent=2));self.database.export(self.out/'feature-memory.json')
        if self.scan_mode:return dict(frame=stem,visible=list(visible),camera_position=pose[0].tolist(),database_counts=counts)
        if 'atlas' not in self.memory or self.origin_angle is None or self.target_reference is None:
            return dict(hand=round(hand),reserved=100,object=None,held=0,localized=0,
                        xyz=None,target_arc=None,target_xy=None,block_detection={},
                        frame=stem,observed_now=self.last_current,sim_time=sim_time,
                        visible=list(visible),inference_seconds=time.perf_counter()-started,
                        database_counts=counts,source='wrist observation: localization incomplete')
        block=self.memory['atlas'];position=arc(block['xyz'],self.origin_angle);lift=block['top_z']-self.baseline_top
        held=2 if lift>.012 and fingers<.008 and abs(position-hand)<2 else 0
        return dict(hand=round(hand),reserved=100,object=round(position),held=held,localized=1,xyz=block['xyz'],target_xy=self.target_reference[:2],target_arc=round(arc(self.target_reference,self.origin_angle)),
                    raw_hand=hand,raw_object=position,gripper=fingers,lift_m=lift,source='moving wrist RGB-D + encoder kinematics',frame=stem,inference_seconds=time.perf_counter()-started,
                    block_detection=block,target_detection=target,sim_time=sim_time,observed_now=self.last_current,observation_age_s=sim_time-block['observed_at'],camera_position=pose[0].tolist(),database_counts=counts)
