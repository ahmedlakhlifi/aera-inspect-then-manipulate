"""Anonymous FastSAM masks with registered template IDs and run-local SIFT IDs."""
from pathlib import Path
import math
import numpy as np
import vision_runtime
import cv2
from wrist_geometry import measure
from vision import BASE_XY, arc

class InspectionFeatures:
    def __init__(self, recognizer, folder):
        self.offsets = {}
        first = 1
        with (Path(folder)/"registered-sift-ids.txt").open("w") as out:
            for label, name in enumerate(("atlas", "birch", "cedar"), 1):
                for number, (points, _) in enumerate(recognizer.references[name]):
                    self.offsets[name, number] = first
                    for k in range(len(points)):
                        out.write(f"{first+k} {label}\n")
                    first += len(points)
        self.descriptors = np.empty((0,128),np.float32)
        self.first_scene_id = first
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)

    def encode(self, descriptors, memberships):
        ids = {feature for group in memberships.values() for feature in group}
        unknown = [index for index in range(len(descriptors)) if index not in memberships]
        if not unknown:
            return sorted(ids)
        desc = descriptors[unknown]
        matches = self.matcher.match(desc, self.descriptors) if len(self.descriptors) else []
        reused = {m.queryIdx:m.trainIdx for m in matches if m.distance < 140}
        ids.update(self.first_scene_id+index for index in reused.values())
        novel = [i for i in range(len(desc)) if i not in reused]
        if novel:
            start = self.first_scene_id + len(self.descriptors)
            ids.update(range(start, start+len(novel)))
            self.descriptors = np.concatenate((self.descriptors, desc[novel]))
        return sorted(ids)

    def frame(self, recognizer, rgb, depth, pose, proposals, marker, goal):
        regions = []
        for prop in proposals:
            matched = recognizer.identify(rgb, prop, self)
            ys, xs = np.nonzero(prop["mask"])
            center = [round(float(xs.mean())), round(float(ys.mean()))]
            coordinate = None
            try:
                xyz = measure(prop["mask"], depth, pose)["xyz"]
                radius = np.linalg.norm(np.asarray(xyz[:2])-BASE_XY)
                if marker is not None and .735 < xyz[2] < .85 and .18 < radius < .7:
                    angle = math.atan2(marker[1]-BASE_XY[1], marker[0]-BASE_XY[0])
                    position = round(goal + arc(xyz, angle))
                    if 0 <= position <= 25:
                        coordinate = position
            except ValueError:
                pass
            regions.append(dict(center=center, arc=coordinate, ids=matched["ids"]))
        return regions


def look_message(index, hand, held, regions):
    fields = ["LOOK", index, hand, held, len(regions)]
    for region in regions:
        ids = region["ids"]
        fields.extend([*region["center"], -1 if region["arc"] is None else region["arc"], len(ids), *ids])
    return " ".join(map(str, fields))



