"""Live annotated camera window. Reads images only; cannot command the robot."""
from pathlib import Path
import sys,json,tkinter as tk
from PIL import Image,ImageTk
out=Path(sys.argv[1])
config=json.loads((out/'run-config.json').read_text());mode=config.get('vision','fastsam-sift');wrist=config.get('camera')=='wrist'
root=tk.Tk();root.title('AERA - Inspect then Manipulate | wrist camera')
root.configure(bg='#132033');root.geometry('480x710+20+20')
tk.Label(root,text='WHAT THE CAMERA SEES',font=('Segoe UI',16,'bold'),fg='white',bg='#132033').pack(pady=8)
panel=tk.Label(root,text='Waiting for first camera observation...',fg='white',bg='#132033');panel.pack()
status=tk.Label(root,text='Preparing robot',wraplength=450,fg='#8de5c0',bg='#132033',font=('Segoe UI',11));status.pack(pady=8)
pipeline='FastSAM regions + SIFT matches' if mode=='fastsam-sift' else 'Color baseline: one unambiguous magenta region'
phase_text='Place ATLAS on the green target\nEach inspection command takes one wrist look.\nAERA checks the feature IDs for each mask and chooses\nwhether to look again or approach an object.'
explanation=(f'Moving wrist camera + joint encoders -> world positions\nNew SIFT landmarks enter persistent visual memory\n{phase_text}' if wrist else f'Requested identity: ATLAS | Green marker: destination\n{pipeline} -> observations\nOriginal IIIM AERA chooses commands with supplied models.')
tk.Label(root,text=explanation,fg='#d1dce9',bg='#132033',font=('Segoe UI',10)).pack()
reference=tk.Label(root,bg='#132033');reference.pack(pady=8)
with Image.open(Path(__file__).resolve().parent/'assets/atlas.png') as image:
    reference.image=ImageTk.PhotoImage(image.resize((55,55)))
reference.configure(image=reference.image)
last=None
def update():
    global last
    try:
        path=out/'camera-live.png';stamp=path.stat().st_mtime_ns
        if stamp!=last:
            with Image.open(path) as frame:image=frame.copy().resize((440,440))
            panel.image=ImageTk.PhotoImage(image);panel.configure(image=panel.image,text='');last=stamp
        if (out/'error.json').exists():
            status.configure(text='Stopped: '+json.loads((out/'error.json').read_text())['error'])
        elif (out/'mapping-validation.json').exists() and config.get('scan_only'):
            result=json.loads((out/'mapping-validation.json').read_text());counts=result['database_counts']
            status.configure(text=f"Scan complete | stable world mapping: {result['mapping_check_passed']}\nLandmarks: {counts['total_features']} | confirmed across views: {counts['confirmed_features']}")
        elif (out/'summary.json').exists():
            result=json.loads((out/'summary.json').read_text())
            status.configure(text=f"Run complete | camera check: {result['success']} | physical check: {result['truth_success']}")
        elif (out/'events.json').exists():
            e=json.loads((out/'events.json').read_text())[-1]
            status.configure(text=f"Last completed AERA command: {e['command']} {e['value']:g}")
        elif wrist and (out/'wrist-status.json').exists():
            result=json.loads((out/'wrist-status.json').read_text());counts=result['database_counts']
            status.configure(text=f"Visible: {', '.join(result['visible']) or 'no confident identity'}\nLandmarks: {counts['total_features']} | confirmed: {counts['confirmed_features']}")
    except (OSError,ValueError,IndexError):pass
    root.after(120,update)
update();root.mainloop()
