"""RGB-D pixels -> object surface position. No Supervisor or world-state API.

Known camera intrinsics/extrinsics are calibration, not object measurements.
Color thresholds are supplied; this is not FastSAM/SIFT or learned perception.
"""
import math,os,json,time
from vision_runtime import MODEL
import numpy as np
from PIL import Image, ImageDraw, ImageFont

CAMERA_XYZ = np.array([3.65, .50, 1.15])
FORWARD = np.array([4.2, .50, .80]) - CAMERA_XYZ
FORWARD /= np.linalg.norm(FORWARD)
LEFT = np.cross([0., 0., 1.], FORWARD); LEFT /= np.linalg.norm(LEFT)
UP = np.cross(FORWARD, LEFT)
BASE_XY = np.array([4.40242, .513432])
WIDTH, HEIGHT, FOV = 1280, 1280, 1.0

def detect(rgb, depth, color):
    r, g, b = rgb.astype(float).transpose(2, 0, 1)
    if color == 'block':
        mask = (r > 60) & (b > 60) & (r > g * 1.7) & (b > g * 1.7)
    else:
        mask = (g > 50) & (g > r * 1.5) & (g > b * 1.25)
    return measure_mask(mask,depth)

def measure_mask(mask,depth):
    mask = mask & np.isfinite(depth) & (depth > .3) & (depth < 1.2)
    v, u = np.nonzero(mask)
    if len(u) < 12:
        raise ValueError(f'Object not visible: {len(u)} valid pixels; stopping, no truth fallback')
    f = WIDTH / (2 * math.tan(FOV / 2))
    d = depth[v, u]
    points = CAMERA_XYZ + d[:, None] * (FORWARD +
             ((WIDTH/2-u-.5)/f)[:, None]*LEFT + ((HEIGHT/2-v-.5)/f)[:, None]*UP)
    # Visible surface centroid, not hidden geometric object center.
    xyz = np.median(points, axis=0)
    return dict(xyz=xyz.tolist(), top_z=float(np.percentile(points[:, 2], 95)),
                pixels=len(u), bbox=[int(u.min()), int(v.min()), int(u.max()), int(v.max())])

def arc(xyz, origin_angle):
    angle = math.atan2(xyz[1]-BASE_XY[1], xyz[0]-BASE_XY[0])
    return ((origin_angle-angle+math.pi) % (2*math.pi)-math.pi)*10

class Vision:
    def __init__(self, sim, out):
        self.camera = sim.getDevice('overhead_rgb')
        self.depth = sim.getDevice('overhead_depth')
        self.display = sim.getDevice('perception_display')
        self.camera.enable(64); self.depth.enable(64)
        self.out = out; self.index = 0
        self.origin_angle = None; self.baseline_top = None; self.target_reference = None
        self.mode=os.environ.get('NED_VISION','fastsam-sift')
        self.last_metadata={}
        if self.mode=='fastsam-sift':
            from fastsam_sift import FastSAMSIFT
            self.recognizer=FastSAMSIFT()

    def capture(self,stem='capture'):
        rgb=np.frombuffer(self.camera.getImage(),dtype=np.uint8).reshape(HEIGHT,WIDTH,4)[:,:,[2,1,0]].copy()
        depth=np.asarray(self.depth.getRangeImage(),dtype=np.float32).reshape(HEIGHT,WIDTH)
        Image.fromarray(rgb).save(self.out/(stem+'-rgb.png'));np.savez_compressed(self.out/(stem+'-depth.npz'),depth=depth)
        return dict(frame=stem)

    def observe(self, hand, fingers, sim_time, save=True):
        raw = self.camera.getImage()
        rgb = np.frombuffer(raw, dtype=np.uint8).reshape(HEIGHT, WIDTH, 4)[:, :, [2, 1, 0]].copy()
        depth = np.asarray(self.depth.getRangeImage(), dtype=np.float32).reshape(HEIGHT, WIDTH)
        if not save:
            # Live pixels during motion; new AERA facts require a fresh inference
            # at the next stable action boundary. No cached detection is fed back.
            image=Image.fromarray(rgb);draw=ImageDraw.Draw(image)
            draw.text((12,12),'LIVE CAMERA - moving; recognition updates after motor skill',fill='white')
            image.thumbnail((640,640));image.save(self.out/'camera-live-tmp.png')
            try:(self.out/'camera-live-tmp.png').replace(self.out/'camera-live.png')
            except PermissionError:pass
            return
        # Save raw evidence before detection, including failed observations.
        stem = f'frame-{self.index:04d}'
        if save:
            self.index += 1
            Image.fromarray(rgb).save(self.out/(stem+'-rgb.png'))
            np.savez_compressed(self.out/(stem+'-depth.npz'), depth=depth)
        started=time.perf_counter()
        if self.mode=='fastsam-sift':
            mask,metadata=self.recognizer.detect(rgb,depth=depth)
            (self.out/(stem+'-recognition.json')).write_text(json.dumps(metadata,indent=2))
            self.last_metadata=metadata
            if mask is None:raise ValueError('Reference object atlas not confidently identified by FastSAM/SIFT; see recognition.json')
            block=measure_mask(mask,depth)
            block['identity']='atlas';block['fastsam_sift']={k:v for k,v in metadata['selected'].items() if k!='points'}
        else:
            import cv2
            r,g,b=rgb.astype(float).transpose(2,0,1)
            mask=((r>60)&(b>60)&(r>g*1.7)&(b>g*1.7)).astype(np.uint8)
            # Merge nearby color fragments from one textured face, while the
            # separated distractor objects remain separate identity candidates.
            grouped=cv2.dilate(mask,np.ones((31,31),np.uint8))
            n,labels,stats,_=cv2.connectedComponentsWithStats(grouped)
            candidates=[i for i in range(1,n) if np.count_nonzero(mask & (labels==i))>70]
            if len(candidates)!=1:raise ValueError(f'Color identity ambiguous: {len(candidates)} magenta objects; no action issued')
            block=measure_mask((labels==candidates[0]) & mask.astype(bool),depth);block['identity']='magenta category (not texture identity)'
        target = detect(rgb, depth, 'target')
        if self.origin_angle is None:
            self.origin_angle = math.atan2(block['xyz'][1]-BASE_XY[1], block['xyz'][0]-BASE_XY[0])
            self.baseline_top = block['top_z']
            self.target_reference = target['xyz'][:]
        position = arc(block['xyz'], self.origin_angle)
        # Fixed target calibrated before occlusion by the transported block.
        target_position = arc(self.target_reference, self.origin_angle)
        lift = block['top_z']-self.baseline_top
        held = 2 if lift > .012 and fingers < .008 and abs(position-hand) < 2 else 0
        image = Image.fromarray(rgb); draw = ImageDraw.Draw(image)
        font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',24)
        if self.mode=='fastsam-sift':
            for candidate in self.last_metadata['candidates']:
                if candidate['inliers']>=4:
                    draw.rectangle(candidate['box'],outline='#ffff66',width=2)
                    draw.text((candidate['box'][0],candidate['box'][1]-26),f"{candidate['identity'] or '?'} | {candidate['inliers']} inliers",fill='#ffff66',font=font)
            for point in self.last_metadata['selected']['points'][:120]:
                x,y=point;draw.ellipse((x-2,y-2,x+2,y+2),fill='white')
        for name, obj, color in [('BLOCK', block, '#ff77ee'), ('TARGET', target, '#66ff88')]:
            draw.rectangle(obj['bbox'], outline=color, width=3)
            draw.text((obj['bbox'][0],obj['bbox'][3]+6), f"{name}", fill=color,font=font)
        draw.rectangle((0,0,WIDTH,35), fill='#101828')
        draw.text((8,5), f'{self.mode} | block {position:.1f} | target {target_position:.1f} | held {held==2}', fill='white',font=font)
        # Separate viewer avoids Webots' global sensor-overlay visibility setting.
        image.save(self.out/'camera-live-tmp.png')
        try:
            (self.out/'camera-live-tmp.png').replace(self.out/'camera-live.png')
        except PermissionError:
            pass  # A viewer may briefly hold the preceding frame on Windows.
        if save:
            image.save(self.out/(stem+'-overlay.png')); image.save(self.out/'camera-latest.png')
        small=image.resize((400,400))
        ref=self.display.imageNew(small.tobytes(), self.display.RGB, 400,400)
        self.display.imagePaste(ref,0,0,False); self.display.imageDelete(ref)
        return dict(hand=round(hand), reserved=100, object=round(position), held=held,
                    xyz=block['xyz'], target_xy=self.target_reference[:2], target_arc=round(target_position),
                    raw_hand=hand, raw_object=position, gripper=fingers, lift_m=lift,
                    source=self.mode+' RGB-D + joint encoders', frame=stem,inference_seconds=time.perf_counter()-started,
                    block_detection=block, target_detection=target, sim_time=sim_time)
