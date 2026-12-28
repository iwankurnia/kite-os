import os,sys,time,json,subprocess
sys.path.insert(0,"/a26")
if len(sys.argv)>1 and sys.argv[1]=="app":
    import gi; gi.require_version("Gtk","3.0"); gi.require_version("Gdk","3.0"); from gi.repository import Gtk,Gdk,GLib
    W={}
    def cmd(ch,_c):
        l=sys.stdin.readline()
        if not l: Gtk.main_quit(); return False
        a=json.loads(l); n=a["n"]; o=a["o"]
        if o=="new":
            w=Gtk.Window(type=Gtk.WindowType.POPUP if a.get("popup") else Gtk.WindowType.TOPLEVEL,title=n); W[n]=w; w.set_default_size(a["w"],a["h"])
            css=Gtk.CssProvider(); css.load_from_data(("window{background:%s}"%a["c"]).encode()); w.get_style_context().add_provider(css,900)
            if a.get("parent"): w.set_transient_for(W[a["parent"]])
            if a.get("modal"): w.set_modal(True)
            w.set_type_hint(getattr(Gdk.WindowTypeHint,a.get("hint","NORMAL"))); w.add(Gtk.Entry(valign=Gtk.Align.END))
            if a.get("popup"): w.move(*a["popup"])
            if a.get("show",1): w.show_all()
        elif o=="show": W[n].show_all()
        elif o=="kill": W.pop(n).destroy()
        elif o=="call": getattr(W[n],a["m"])(*a.get("a",[]))
        elif o=="for": W[n].set_transient_for(W[a["parent"]] if a["parent"] else None)
        elif o=="text": print(W[n].get_child().get_text(),flush=True); return True
        print("ok",flush=True); return True
    GLib.io_add_watch(0,GLib.IO_IN|GLib.IO_HUP,cmd); Gtk.main(); sys.exit()
from lib import *
hold(); D=wf.call("stipc/get_xwayland_display")["display"]
class A:
    def __init__(s): s.p=subprocess.Popen([sys.executable,__file__,"app"],env=dict(os.environ,DISPLAY=D,GDK_BACKEND="x11"),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    def __call__(s,o,n,t=.35,**k): s.p.stdin.write(json.dumps(dict(o=o,n=n,**k))+"\n"); s.p.stdin.flush(); r=s.p.stdout.readline().strip(); time.sleep(t); return r
C={"red":(255,0,0),"lime":(0,255,0),"blue":(0,0,255),"yellow":(255,255,0),"cyan":(0,255,255),"magenta":(255,0,255),"white":(255,255,255)}
def V(n): return next((v for v in wf.call("window-rules/list-views") if v["title"]==n),None)
def front(n):  # the colour in the middle of its place
    g=V(n)["geometry"]; x,y=g["x"]+g["width"]//2,g["y"]+g["height"]//2+8
    d=subprocess.run(["grim","-g","%d,%d 1x1"%(x,y),"-t","ppm","-"],capture_output=True).stdout[-3:]; return min(C,key=lambda c:sum(abs(a-b) for a,b in zip(C[c],d)))
bad=0
def ok(w,c,m=""): 
    global bad; bad+=not c; print("ok  " if c else "BAD ",w,m if not c else "",flush=True)
def act(): return next((v["title"] for v in wf.call("window-rules/list-views") if v["activated"]),None)
def foc(n): wf.call("window-rules/focus-view",{"id":V(n)["id"]}); time.sleep(.4)
def typed(a,n,t):
    typ(t); time.sleep(.3); return a("text",n)==t
a=A(); a("new","main",1.5,w=900,h=600,c="blue"); a("new","d1",1,w=420,h=300,c="red",parent="main",modal=1); a("new","d2",1,w=260,h=180,c="lime",parent="d1",modal=1)
ok("dialog of a dialog in front",front("d2")=="lime" and act()=="d2",(front("d2"),act())); ok("keyboard there",typed(a,"d2","abc"))
foc("main"); ok("main focused: all stay over",front("d2")=="lime",front("d2")); ok("  the innermost has the keyboard or main",act() in("d2","main"),act()); print("     active:",act())
b=A(); b("new","other",1.2,w=1000,h=650,c="yellow"); ok("another program over all",front("d2")=="yellow",front("d2"))
foc("main"); ok("main again: with its dialogs",front("d2")=="lime",front("d2")); g=V("d2")["geometry"]
b("kill","other"); time.sleep(.5); ok("the other closed",front("d2")=="lime" and act()=="d2",(front("d2"),act()))
wf.call("window-rules/configure-view",{"id":V("main")["id"],"geometry":{"x":60,"y":20,"width":900,"height":600}}); time.sleep(.6); print("     parent moved: d2",g,"->",V("d2")["geometry"]); ok("  still over",front("d2")=="lime",front("d2"))
wf.call("wm-actions/set-minimized",{"view_id":V("main")["id"],"state":True}); time.sleep(1); print("     parent minimised:",[(n,V(n)["minimized"]) for n in("main","d1","d2")])
wf.call("wm-actions/set-minimized",{"view_id":V("main")["id"],"state":False}); time.sleep(1); ok("back from minimised",front("d2")=="lime" and not V("d2")["minimized"],(front("d2"),act()))
wf.call("wm-actions/set-fullscreen",{"view_id":V("main")["id"],"state":True}); time.sleep(1); ok("parent full screen: dialogs over it",front("d2")=="lime",front("d2")); ok("  keyboard",act() in("d2",),act())
wf.call("wm-actions/set-fullscreen",{"view_id":V("main")["id"],"state":False}); time.sleep(.8); ok("and back",front("d2")=="lime",front("d2"))
a("call","main",.8,m="maximize"); ok("maximised",front("d2")=="lime",front("d2")); a("call","main",.8,m="unmaximize")
wf.call("wm-actions/set-always-on-top",{"view_id":V("main")["id"],"state":True}); time.sleep(.6); ok("parent always on top: dialogs over it",front("d2")=="lime",front("d2")); foc("main"); ok("  focused",front("d2")=="lime",front("d2"))
wf.call("wm-actions/set-always-on-top",{"view_id":V("main")["id"],"state":False}); time.sleep(.5); ok("  and off again",front("d2")=="lime",front("d2"))
subprocess.run(["true"]); wf.call("kite-overview/open"); time.sleep(1); subprocess.run(["grim","/a26/tv.png"]); wf.call("kite-overview/close"); time.sleep(1); ok("after Task view",front("d2")=="lime",(front("d2"),act()))
g=V("d2")["geometry"]; a("new","menu",.6,w=120,h=120,c="cyan",popup=[g["x"]+20,g["y"]+40],parent="d2",hint="POPUP_MENU"); m=V("menu"); ok("a menu over the dialog",front("menu")=="cyan",m and m["geometry"]); a("kill","menu"); ok("closed",front("d2")=="lime" and act()=="d2",act())
a("kill","d2",.8); ok("inner closed: the outer has the keyboard",front("d1")=="red" and act()=="d1",(front("d1"),act())); ok("  typing",typed(a,"d1","xy"))
a("new","d3",.8,w=300,h=200,c="magenta",parent="main",modal=1); ok("a second dialog of main",front("d3")=="magenta" and act()=="d3",(front("d3"),act())); foc("d1"); ok("d1 chosen: over d3",front("d1")=="red" or V("d1")["geometry"]!=V("d3")["geometry"],front("d1")); foc("main"); ok("main: both over it",front("d1") in("red","magenta"),front("d1"))
a("kill","d1"); a("kill","d3",.8); ok("all closed: main",act()=="main",act())
a("new","tool",.8,w=300,h=200,c="white",parent="main"); print("     not modal, NORMAL, transient: parent",V("tool")["parent"]); foc("main"); print("     then main chosen, seen there:",front("tool")); a("kill","tool")
a("new","free",.8,w=300,h=200,c="lime"); foc("main"); ok("without a parent: under main when main is chosen",front("free")=="blue",front("free")); foc("free"); ok("  over it when chosen",front("free")=="lime",front("free")); a("kill","free")
a("new","m2",.2,w=700,h=500,c="yellow",show=0); a("new","e1",.8,w=300,h=200,c="red",parent="m2",modal=1); a("show","m2",1); ok("dialog mapped before its window",front("e1")=="red" and act()=="e1",(front("e1"),act()))
a("for","m2",.6,parent="e1"); a("call","m2",.3,m="set_modal",a=[True]); a("for","e1",.6,parent="m2"); foc("m2"); foc("e1"); foc("main"); ok("each other's parent: it stands",bool(V("main")))
a("for","m2",.4,parent=None); a("kill","m2",.8); ok("the window of a dialog goes first",bool(V("main")),""); 
for i in range(25): a("new","q%d"%i,.0,w=300,h=200,c="red",parent="main" if i%5==0 else "q%d"%(i-1),modal=1)
time.sleep(1.5); ok("25 dialogs, five deep",front("q24")=="red" and act()=="q24",act()); foc("main"); ok("  main chosen",front("q24")=="red",act()); a.p.kill(); time.sleep(1); ok("its end",not V("main") and bool(wf.call("window-rules/list-outputs")))
print("bad",bad)
