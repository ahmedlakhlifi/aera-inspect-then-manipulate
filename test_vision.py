"""Check the pixel boundary: no valid pixels must never fabricate a state."""
import unittest
import numpy as np
from vision import detect, WIDTH, HEIGHT

class PerceptionBoundaryTests(unittest.TestCase):
    def test_missing_object_rejected(self):
        with self.assertRaises(ValueError):
            detect(np.zeros((HEIGHT,WIDTH,3),dtype=np.uint8),np.ones((HEIGHT,WIDTH))*.6,'block')

    def test_invalid_depth_rejected(self):
        rgb=np.full((HEIGHT,WIDTH,3),[200,10,200],dtype=np.uint8)
        with self.assertRaises(ValueError):detect(rgb,np.full((HEIGHT,WIDTH),np.inf),'block')

    def test_image_motion_changes_measured_position(self):
        rgb=np.zeros((HEIGHT,WIDTH,3),dtype=np.uint8);rgb[300:320,300:320]=[200,10,200]
        depth=np.ones((HEIGHT,WIDTH))*.6
        left=detect(rgb,depth,'block')
        right=detect(np.roll(rgb,40,axis=1),depth,'block')
        self.assertGreater(np.linalg.norm(np.array(left['xyz'])-right['xyz']),.015)
        self.assertEqual(left['pixels'],400)

if __name__=='__main__':unittest.main()

