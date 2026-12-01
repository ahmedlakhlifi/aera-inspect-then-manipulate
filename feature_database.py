"""Persistent visual landmarks; novel features are tentative, not new objects.

All 128 SIFT values are stored. Descriptor AND world-position gating merges
reobservations. Stored positions are visible surface landmarks, not centers.
"""
from pathlib import Path
import sqlite3,json
import numpy as np

class FeatureDatabase:
    def __init__(self,path):
        path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
        self.path=path;self.db=sqlite3.connect(path)
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS landmarks (
          id INTEGER PRIMARY KEY, object_key TEXT, descriptor BLOB,
          x REAL,y REAL,z REAL, sightings INTEGER, first_frame TEXT,last_frame TEXT,
          first_camera TEXT, confirmed INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS observations (
          id INTEGER PRIMARY KEY, frame TEXT, object_key TEXT, pixel_x REAL,pixel_y REAL,
          camera_x REAL,camera_y REAL,camera_z REAL,world_x REAL,world_y REAL,world_z REAL,
          camera_pose TEXT,new_features INTEGER,matched_features INTEGER);
        ''')

    def register(self,key,descriptors,world_points,frame,pose,measurement,pixel):
        rows=self.db.execute('SELECT id,descriptor,x,y,z,sightings,first_frame,first_camera FROM landmarks WHERE object_key=? OR object_key=?',(key,'unidentified')).fetchall()
        existing_desc=np.array([np.frombuffer(r[1],np.float32) for r in rows],np.float32).reshape(-1,128)
        existing_xyz=np.array([r[2:5] for r in rows],float).reshape(-1,3)
        new=matched=0;claimed=set()
        for desc,point in zip(descriptors,world_points):
            desc=np.asarray(desc,np.float32);point=np.asarray(point,float)
            dd=np.linalg.norm(existing_desc-desc,axis=1);spatial=np.linalg.norm(existing_xyz-point,axis=1)
            eligible=np.nonzero((dd<140)&(spatial<.025))[0]
            choices=[(dd[i]+spatial[i]*1000,rows[i]) for i in eligible if rows[i][0] not in claimed]
            if choices:
                _,r=min(choices,key=lambda pair:pair[0]);claimed.add(r[0]);matched+=1
                # Confirmation requires a distinct frame and camera translation
                # >15 mm or orientation change >5 degrees, not a repeated frame.
                first=json.loads(r[7]);moved=np.linalg.norm(np.array(pose[0])-first['position'])>.015
                Ra=np.array(first['orientation']);Rb=np.array(pose[1])
                turned=np.arccos(np.clip((np.trace(Ra.T@Rb)-1)/2,-1,1))>np.deg2rad(5)
                confirmed=int(frame!=r[6] and (moved or turned))
                # Preserve first world anchor: averaging an object in motion would
                # erase the distinction between landmarks and moving instances.
                self.db.execute('UPDATE landmarks SET sightings=sightings+1,last_frame=?,confirmed=max(confirmed,?),object_key=? WHERE id=?',(frame,confirmed,key,r[0]))
            else:
                self.db.execute('INSERT INTO landmarks(object_key,descriptor,x,y,z,sightings,first_frame,last_frame,first_camera) VALUES(?,?,?,?,?,1,?,?,?)',
                    (key,desc.tobytes(),*point,frame,frame,json.dumps(dict(position=np.asarray(pose[0]).tolist(),orientation=np.asarray(pose[1]).tolist()))))
                new+=1
        self.db.execute('INSERT INTO observations(frame,object_key,pixel_x,pixel_y,camera_x,camera_y,camera_z,world_x,world_y,world_z,camera_pose,new_features,matched_features) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (frame,key,*pixel,*measurement['camera_xyz'],*measurement['xyz'],json.dumps(dict(position=np.asarray(pose[0]).tolist(),orientation=np.asarray(pose[1]).tolist())),new,matched))
        self.db.commit()
        return dict(new_features=new,matched_features=matched,**self.counts())

    def counts(self):
        total,confirmed=self.db.execute('SELECT count(*),coalesce(sum(confirmed),0) FROM landmarks').fetchone()
        return dict(total_features=total,confirmed_features=confirmed,tentative_features=total-confirmed,
                    observations=self.db.execute('SELECT count(*) FROM observations').fetchone()[0])

    def export(self,path):
        names=['frame','object_key','pixel_x','pixel_y','camera_x','camera_y','camera_z','world_x','world_y','world_z','new_features','matched_features']
        rows=self.db.execute('SELECT '+','.join(names)+' FROM observations ORDER BY id').fetchall()
        Path(path).write_text(json.dumps(dict(database=str(self.path),counts=self.counts(),observations=[dict(zip(names,row)) for row in rows]),indent=2))
