"""Does fuzz.py see the faults it is for? The same histories with one mend taken out each."""
import fuzz; from fuzz import *
U, W = crypt.united, model.whose_password
def run(name):
    bad = 0; tmp = tempfile.mkdtemp(dir="/dev/shm")
    for s in range(150):
        try: one(s, tmp, 60, 3)
        except Exception: bad += 1
    print("   ", name, bad, "of 150 wrong", flush=True); shutil.rmtree(tmp)
run("as it is")
crypt.united = lambda p, o: dict(p); run("united keeps only the winner's"); crypt.united = U
was = model.Notebook.seal_rest; model.Notebook.seal_rest = lambda s: None; run("nothing is sealed later"); model.Notebook.seal_rest = was
k = crypt.covers; crypt.covers = lambda p, o, b=None: True; run("any password is said to know the other"); crypt.covers = k
