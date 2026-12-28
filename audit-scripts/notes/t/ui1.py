from ui import *
a, b = pair()
for c,p in ((b,"second words"),(a,"first words")):
    m=c.nb(); add(m,m.page_ids[0],text("t"+c.folder[-1],"FROM"+c.folder[-1])); m.encrypt(p)
    if c is b: b.go()
x = model.create(a.folder,"Shopping"); 
def f(win):
    pump(2500); print("line:", win.sync_line.get_text()); lay=win.sync_line.get_layout(); print("cut off:", lay.is_ellipsized(), "width", win.sync_line.get_allocated_width(), "tooltip", win.sync_line.get_tooltip_text()); shot(win, "two-passwords")
    l=win.sync_line.get_layout(); 
run(a.folder, f)
