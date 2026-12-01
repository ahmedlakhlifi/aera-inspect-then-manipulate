from pathlib import Path
import sys,json
from fastsam_sift import FastSAMSIFT,cv2,np
from PIL import Image,ImageDraw
out=Path(sys.argv[1]);rgb=np.array(Image.open(out/'capture-rgb.png'))
depth=np.load(out/'capture-depth.npz')['depth'] if (out/'capture-depth.npz').exists() else np.load(out/'capture-depth.npy')
mask,info=FastSAMSIFT().detect(rgb,depth=depth)
(out/'recognition.json').write_text(json.dumps(info,indent=2))
image=Image.fromarray(rgb);d=ImageDraw.Draw(image)
for c in info['candidates']:
    d.rectangle(c['box'],outline='yellow',width=2)
    d.text((c['box'][0],c['box'][1]),str(c['scores']),fill='white')
image.save(out/'proposals.png')
print(json.dumps(dict(found=mask is not None,seconds=info['seconds'],candidates=[{k:c[k] for k in ['box','confidence','scores','keypoints','identity']} for c in info['candidates']]),indent=2))
