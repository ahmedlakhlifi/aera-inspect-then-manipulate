"""Reproducible scene setup and supplied reference labels. No perception oracle."""
from pathlib import Path
import random,math,json
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parent
SCENARIOS=('clear','distractors','lighting','background','occlusion','alternate','absent')

def textures():
    folder=ROOT/'assets';folder.mkdir(exist_ok=True)
    for index,name in enumerate(('atlas','birch','cedar')):
        rng=random.Random(310+index)
        color=((245,200,15),(210,40,40),(35,90,220))[index]
        im=Image.new('RGB',(256,256),color);d=ImageDraw.Draw(im)
        # Several broad irregular features survive the small projected image.
        for row in range(4):
            for col in range(4):
                x,y=16+col*56,16+row*56
                fill=(245,245,245) if rng.random()<.5 else (12,12,12)
                if rng.random()<.5:d.ellipse((x,y,x+42,y+42),fill=fill)
                else:d.rectangle((x,y,x+42,y+42),fill=fill)
                if rng.random()<.7:d.rectangle((x+12,y+12,x+28,y+28),fill=color)
        d.line([(5,5),(250,5),(250,250),(5,250),(5,5)],fill='white',width=5)
        # A distinct border motif and readable letter aid the human observer.
        # Preserve the irregular interior landmarks for robust SIFT matching.
        for k in range(8):
            x=8+k*30
            if index==0:
                d.rectangle((x,8,x+13,20),fill='black' if k%2==0 else 'white')
            elif index==1:
                d.line((x,8,x+12,21),fill='white',width=5)
            else:
                d.ellipse((x,8,x+10,18),fill='white')
        d.rounded_rectangle((88,87,168,169),radius=7,fill=color,outline='white',width=3)
        font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf',72)
        d.text((128,126),'ABC'[index],font=font,anchor='mm',fill='black' if index==0 else 'white',stroke_width=1)
        im.save(folder/(name+'.png'))

def build(scenario='distractors',seed=1,camera='fixed'):
    if scenario not in SCENARIOS:raise ValueError(scenario)
    textures()
    src=ROOT/'worlds/ned_camera.wbt';text=src.read_text()
    text=text.replace('width 640 height 640','width 1280 height 1280').replace('fieldOfView 1.3 near','fieldOfView 1.0 near')
    text=text.replace('title "Ned Camera + Original IIIM AERA"',f'title "Ned | FastSAM + SIFT | {scenario}"')
    # Same collision geometry, mass and object poses as the calibrated grasp.
    texture=f'appearance PBRAppearance {{ baseColorMap ImageTexture {{ url ["../assets/{"birch" if scenario=="absent" else "atlas"}.png"] }} roughness 0.8 metalness 0 }}'
    text=text.replace('appearance PBRAppearance { baseColor 0.9 0.03 0.9 roughness 0.5 metalness 0 }',texture)
    rng=random.Random(seed)
    if scenario!='clear':
        # Inside the pickup/transport arc, with clearance from the gripper path.
        # Previous outer-arc distractors caused contact; those development logs
        # remain preserved but are not the visual-only comparison configuration.
        for i,(name,x,y) in enumerate([('birch',4.23,.34),('cedar',4.25,.66)]):
            x+=rng.uniform(-.015,.015);y+=rng.uniform(-.015,.015)
            text+=f'''\nDEF DISTRACTOR_{i} Solid {{ translation {x} {y} .7635 rotation 0 0 1 {rng.uniform(-1,1)}
 name "{name}" children [ Shape {{ appearance PBRAppearance {{ baseColorMap ImageTexture {{ url ["../assets/{name}.png"] }} roughness .8 metalness 0 }} geometry Box {{ size .03 .015 .047 }} }} ]
 boundingObject Box {{ size .03 .015 .047 }} physics Physics {{ density 2700 }} }}\n'''
    if scenario=='lighting':text=text.replace('intensity 2','intensity 0.8').replace('intensity 0.5','intensity 0.25')
    if scenario=='background':text=text.replace('baseColor 0.24 0.29 0.36','baseColor 0.58 0.42 0.28')
    if scenario=='occlusion':
        # Small visual-only panel between camera and lower object. Not a collision
        # task: it is outside the gripper's contact geometry.
        text+='\nPose { translation 4.135 .302 .767 children [ Shape { appearance PBRAppearance { baseColor .3 .3 .3 roughness 1 metalness 0 } geometry Box { size .002 .016 .027 } } ] }\n'
    if camera=='wrist':
        from wrist_geometry import MOUNT_OFFSET,MOUNT_ROTATION,FOV
        import numpy as np
        angle=float(np.arccos(np.clip((np.trace(MOUNT_ROTATION)-1)/2,-1,1)))
        axis=np.array([MOUNT_ROTATION[2,1]-MOUNT_ROTATION[1,2],MOUNT_ROTATION[0,2]-MOUNT_ROTATION[2,0],MOUNT_ROTATION[1,0]-MOUNT_ROTATION[0,1]])/(2*np.sin(angle))
        translation=' '.join(map(str,MOUNT_OFFSET));rotation=' '.join(map(str,[*axis,angle]))
        direction=MOUNT_OFFSET/np.linalg.norm(MOUNT_OFFSET)
        bracket_axis=np.cross([0.,0.,1.],direction);bracket_axis/=np.linalg.norm(bracket_axis)
        bracket_rotation=' '.join(map(str,[*bracket_axis,float(np.arccos(direction[2]))]))
        bracket_center=' '.join(map(str,MOUNT_OFFSET/2))
        wrist=f'''wristCameraSlot [ DEF WRIST_MOUNT Pose {{ translation {translation} rotation {rotation} children [
          DEF WRIST_RGB Camera {{ name "wrist_rgb" width 1280 height 1280 fieldOfView {FOV} near .005 }}
          RangeFinder {{ name "wrist_depth" width 1280 height 1280 fieldOfView {FOV} near .005 minRange .025 maxRange 1.5 }}
          Pose {{ translation -.02 0 0 children [ Shape {{ appearance PBRAppearance {{ baseColor .12 .12 .12 roughness .8 metalness 0 }} geometry Box {{ size .035 .025 .018 }} }} ] }}
        ] }}
        Pose {{ translation {bracket_center} rotation {bracket_rotation} children [ Shape {{ appearance PBRAppearance {{ baseColor .15 .17 .19 roughness .7 metalness .4 }} geometry Cylinder {{ radius .003 height {np.linalg.norm(MOUNT_OFFSET)} }} }} ] }} ]
        '''
        text=text.replace('  cameraSlot [', '  '+wrist+'cameraSlot [')
        # Fixed sensors remain available only for legacy mode; wrist mode never
        # reads them. The separate viewer makes the active source explicit.
    dest=ROOT/'worlds'/f'case-{scenario}-{seed}{"-wrist" if camera=="wrist" else ""}.wbt';dest.write_text(text)
    project=ROOT/'worlds/.ned_camera.wbproj'
    layout=dest.parent/('.'+dest.stem+'.wbproj')
    if project.exists() and not layout.exists():layout.write_text(project.read_text())
    return dest

if __name__=='__main__':
    for scenario in SCENARIOS:print(build(scenario))
