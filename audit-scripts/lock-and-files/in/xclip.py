import subprocess,os,sys,time
from lib import *
D=wf.call("stipc/get_xwayland_display")["display"]; env=dict(os.environ,DISPLAY=D,GDK_BACKEND="x11")
OWN='''
import sys,gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk,Gdk,GLib
c=Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
if sys.argv[1]=="set":
    w=Gtk.Window(title="xclip"); w.show_all(); w.present(); n=int(sys.argv[2]); GLib.timeout_add(700,lambda:(c.set_text(chr(65+n%26)*n+"é",-1),print("set",flush=True)) and False); Gtk.main()
else:
    w=Gtk.Window(title="xget"); w.show_all(); w.present()
    def g(): c.request_text(lambda _c,t:(print(len(t) if t else None,(t or "")[:3],flush=True),Gtk.main_quit())); return False
    GLib.timeout_add(700,g); GLib.timeout_add(8000,Gtk.main_quit); Gtk.main()'''
bad=0
for i,n in enumerate([1,500,70000,3000000,5]*2):
    p=subprocess.Popen([sys.executable,"-c",OWN,"set",str(n)],env=env,stdout=subprocess.PIPE); p.stdout.readline(); time.sleep(.3)
    g=subprocess.run(["timeout","10","wl-paste","-n"],capture_output=True).stdout.decode(errors="replace"); ok=g==chr(65+n%26)*n+"é"; print("X11 -> Wayland",n,ok,len(g)); bad+=not ok; p.kill(); p.wait()
    t="z"*n+"é"; subprocess.run(["wl-copy"],input=t.encode()); time.sleep(.2)
    r=subprocess.run([sys.executable,"-c",OWN,"get"],env=env,capture_output=True,text=True).stdout.split(); ok=r[:1]==[str(n+1)]; print("Wayland -> X11",n,ok,r); bad+=not ok
print("bad",bad)
