from lib import *
r=[]
for i in range(12):
    key("KEY_LEFTMETA", True); key("KEY_L", True); t=time.monotonic(); key("KEY_L", False); key("KEY_LEFTMETA", False)
    a=waitfor(noted, 10, .005); 
    p=subprocess.run(["kite-lock"]).returncode; b=time.monotonic()-t
    ok=openp(); u=unlock(); r.append((a,b)); print(i, a and round(a,3), round(b,3), p, "open!" if ok else "", u, flush=True); time.sleep(1)
r.sort(key=lambda x:x[1]); print("median", r[6])
