import json,subprocess,sys,numpy as np
T=json.load(open('remotion/src/timeline_v3.json'))
FPS=30
def load(p):
    r=subprocess.run(['ffmpeg','-v','error','-i',p,'-f','f32le','-ac','1','-ar','16000','-'],capture_output=True)
    return np.frombuffer(r.stdout,dtype=np.float32)
H=0.005  # 5 ms hop
res={}
for vid in ('vertical_es','horizontal_es'):
    d=[]
    for s in T[vid]['scenes']:
        a=load('remotion/public/'+s['audio']); sr=16000; hop=int(sr*H)
        n=len(a)//hop; rms=np.sqrt((a[:n*hop].reshape(n,hop)**2).mean(1))+1e-9
        db=20*np.log10(rms); floor=np.percentile(db,10); thr=max(floor+14,-48)
        sp=db>thr
        off=s['audioFrom']
        for c in s['cues']:
            t0=(c['from']-off)/FPS  # cue start in audio time
            # nearest speech onset (silence>=100ms -> speech) within +-0.35 s
            best=None
            for i in range(int(max(0,t0-0.35)/H),min(n-1,int((t0+0.35)/H))):
                if sp[i] and i>=12 and not sp[i-12:i].any():
                    if best is None or abs(i*H-t0)<abs(best-t0): best=i*H
            if best is not None: d.append((round((t0-best)*1000),s['id'],c['text'].split('\n')[0][:30]))
    ds=np.array([x[0] for x in d])
    print(vid,'testable cues',len(ds),'mean %.0f ms'%ds.mean(),'median %.0f'%np.median(ds),'p95 abs %.0f'%np.percentile(abs(ds),95),'max abs %d'%abs(ds).max())
    for x in sorted(d,key=lambda x:-abs(x[0]))[:6]: print('   ',x)
