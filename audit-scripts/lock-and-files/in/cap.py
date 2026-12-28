import sys; sys.argv=["x","1","0"]
exec(open("/a26/sock.py").read().split("end=time.monotonic")[0])
def one():
    s=con(); s.settimeout(5); n=0
    try:
        while n<20000: s.sendall(msg("list-methods")); n+=1; n%20 or get(k)if False else None
    except OSError as e: return s,n,repr(e)
    return s,n,"never cut"
S=[one() for _ in range(20)]; print([ (n,e) for _,n,e in S][:4], "rss with 20 cut clients",rss(),"ping %.4f"%ping())
T=[]
for _ in range(20):         # just below the limit: 3.5 MB each wait
    s=con(); size=0; s.sendall(msg("list-methods")); a=rd(s,4); L=struct.unpack("<I",a)[0]; rd(s,L); s.sendall(msg("list-methods")*(3500000//L)); T.append((s,3500000//L))
time.sleep(1); print("20 clients with 3.5 MB each unread: rss",rss(),"answer",L,"ping %.4f"%ping())
print("all read later:",all(len([get(s) for _ in range(n)])==n for s,n in T)); [s.close() for s,_ in T]; [x[0].close() for x in S]; time.sleep(1); print("after",rss(),fds())
