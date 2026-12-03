import json,subprocess,sys,numpy as np
T=json.load(open('remotion/src/timeline_v3.json')); FPS=30
def pcm(args,sr=16000):
    r=subprocess.run(['ffmpeg','-v','error']+args+['-f','f32le','-ac','1','-ar',str(sr),'-'],capture_output=True); return np.frombuffer(r.stdout,dtype=np.float32)
def env(a,hop=160):
    n=len(a)//hop; return np.sqrt((a[:n*hop].reshape(n,hop)**2).mean(1))  # 10 ms
for vid,f,box in (('vertical_es','final/pricing-demo-vertical-es-voz-propia.mp4',None),('horizontal_es','final/pricing-demo-horizontal-es-voz-propia.mp4',None)):
    t=T[vid]; sc=t['scenes']
    # 1) audio offset: reference voice track from the scene wavs vs the final mp4's audio
    total=int(t['seconds']*16000)+16000; ref=np.zeros(total,dtype=np.float32)
    for s in sc:
        w=pcm(['-i','remotion/public/'+s['audio']]); st=int((s['from']+s['audioFrom'])/FPS*16000); ref[st:st+len(w)]+=w[:total-st]
    fin=pcm(['-i',f])[:total]
    e1,e2=env(ref),env(fin); n=min(len(e1),len(e2)); e1,e2=e1[:n]-e1[:n].mean(),e2[:n]-e2[:n].mean()
    F=np.fft.rfft(e1,2*n)*np.conj(np.fft.rfft(e2,2*n)); c=np.fft.irfft(F); lag=int(np.argmax(np.r_[c[-100:],c[:100]]))-100
    print(vid,'audio vs voice reference: lag %d ms'%(-lag*10))
    # 2) caption on-screen appearance (frame luminance in the caption box area) vs the cue start in the timeline
    r=subprocess.run(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=width,height','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip().split(',')
    W,H=map(int,r)
    x0,x1,y0,y1=(int(W*.1),int(W*.9),int(H*.80),int(H*.94)) if W>H else (int(W*.05),int(W*.95),int(H*.55),int(H*.80))
    raw=subprocess.run(['ffmpeg','-v','error','-i',f,'-vf',f'crop={x1-x0}:{y1-y0}:{x0}:{y0},scale=64:36,format=gray','-f','rawvideo','-'],capture_output=True).stdout
    fr=np.frombuffer(raw,dtype=np.uint8).reshape(-1,36,64).astype(float)
    dark=(fr<70).mean((1,2))  # share of near-black caption box pixels
    shown=dark>0.04
    starts=[i for i in range(1,len(shown)) if shown[i] and not shown[i-1]]
    cues=[(s['from']+c['from']) for s in sc for c in s['cues']]
    d=[]
    for c in cues:
        near=[x for x in starts if abs(x-c)<=6]
        if near: d.append((min(near,key=lambda x:abs(x-c))-c)*1000/FPS)
    print(vid,'caption box appears vs timeline cue start: %d/%d cues matched, max |diff| %.0f ms'%(len(d),len(cues),max(abs(x) for x in d) if d else -1))
