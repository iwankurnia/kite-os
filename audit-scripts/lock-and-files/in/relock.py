# lock again at once after the right password: Super+L MS after the lock screen lets go
from lib import *
hold()
for ms in [0,5,10,20,30,50,80,120,200,300]*2:
    subprocess.run(["kite-lock"]); typ("secret"); key("KEY_ENTER"); waitfor(lambda: not noted(),5,.001); time.sleep(ms/1000)
    t=time.monotonic(); rc=subprocess.run(["kite-lock"],stderr=subprocess.DEVNULL).returncode; d=time.monotonic()-t; op=openp(); time.sleep(1.5); s=state()
    print(ms,"rc",rc,"%.2f"%d,"open",op,"later",s,"SAID LOCKED, OPEN" if rc==0 and s["open"] else "",flush=True)
    if not s["open"]: unlock()
    waitfor(lambda: not procs(),5)
