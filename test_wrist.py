"""Physical-frame invariance and persistent visual-memory boundaries."""
import unittest,tempfile
from pathlib import Path
import numpy as np
from wrist_geometry import pixel_points,WIDTH,HEIGHT,FOV,rotation
from feature_database import FeatureDatabase

class WristTests(unittest.TestCase):
    def test_camera_motion_preserves_stationary_world_point(self):
        point=np.array([.2,.04,.75]);f=WIDTH/(2*np.tan(FOV/2));pixels=[]
        for position in (np.array([0.,0.,1.]),np.array([.08,-.03,1.08])):
            R=rotation((0,1,0),np.pi/2)
            q=R.T@(point-position)
            u=WIDTH/2-.5-f*q[1]/q[0];v=HEIGHT/2-.5-f*q[2]/q[0]
            _,world=pixel_points([u],[v],[q[0]],position,R)
            np.testing.assert_allclose(world[0],point,atol=1e-10);pixels.append([u,v])
        self.assertGreater(np.linalg.norm(np.subtract(*pixels)),100)

    def test_features_persist_and_repeated_frame_does_not_confirm(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            path=Path(folder)/'memory.sqlite';db=FeatureDatabase(path)
            desc=np.arange(128,dtype=np.float32)[None];point=np.array([[.1,.2,.75]])
            pose=(np.zeros(3),np.eye(3));measurement=dict(xyz=point[0].tolist(),camera_xyz=[.4,.1,.2])
            db.register('atlas',desc,point,'run/frame0',pose,measurement,[100,200])
            again=db.register('atlas',desc,point,'run/frame0',pose,measurement,[100,200])
            self.assertEqual(again['total_features'],1);self.assertEqual(again['confirmed_features'],0)
            moved=(np.array([.03,0,0]),np.eye(3))
            matched=db.register('atlas',desc,point,'run/frame1',moved,measurement,[200,100])
            self.assertEqual(matched['matched_features'],1);self.assertEqual(matched['confirmed_features'],1)
            db.db.close();reopened=FeatureDatabase(path)
            self.assertEqual(reopened.counts()['total_features'],1);reopened.db.close()

if __name__=='__main__':unittest.main()
