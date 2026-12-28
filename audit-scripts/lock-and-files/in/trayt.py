from lib import *
APP='''
import gi,sys; from gi.repository import Gio,GLib
b=Gio.bus_get_sync(Gio.BusType.SESSION,None)
X=Gio.DBusNodeInfo.new_for_xml('<node><interface name="org.kde.StatusNotifierItem"><property name="Id" type="s" access="read"/><property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/><property name="IconName" type="s" access="read"/><property name="Category" type="s" access="read"/></interface></node>').interfaces[0]
V={"Id":"t","Title":"T","Status":"Active","IconName":"folder","Category":"ApplicationStatus"}
b.register_object("/StatusNotifierItem",X,None,lambda *a: GLib.Variant("s",V[a[4]]),None)
def go(): b.call_sync("org.kde.StatusNotifierWatcher","/StatusNotifierWatcher","org.kde.StatusNotifierWatcher","RegisterStatusNotifierItem",GLib.Variant("(s)",("/StatusNotifierItem",)),None,0,3000,None); return False
GLib.timeout_add(int(sys.argv[1]),go); GLib.MainLoop().run()'''
def run(name,wait,shell=False):
    wf.call("kite-busy/begin",{"app":"t."+name,"token":name,"seconds":10}); t=time.monotonic()
    a=[sys.executable,"-c",APP,str(wait)]; p=subprocess.Popen(["sh","-c",'"$@"; true',"x"]+a if shell else a)
    wf.call("kite-busy/process",{"token":name,"pid":p.pid})
    while time.monotonic()-t<12 and "t."+name in json.dumps(wf.call("kite-busy/state")) or name in json.dumps(wf.call("kite-busy/state")): time.sleep(.05)
    print(name,"busy for %.1f s"%(time.monotonic()-t)); subprocess.run(["pkill","-P",str(p.pid)]); p.kill()
print(wf.call("kite-busy/state")); run("icon",300); run("child",300,True); run("late",7000); run("none",60000)
