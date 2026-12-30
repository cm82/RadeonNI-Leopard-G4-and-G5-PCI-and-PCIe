#!/usr/bin/env python3
"""Offline tests: never execute installer or load driver."""
import importlib.util, struct, subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,p):
    s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
m=load("mach",ROOT/"tools/verify-binaries.py")
class KitTests(unittest.TestCase):
    def test_newer_os_gate(self):
        text=(ROOT/"installer/install.sh").read_text()
        # Execute only the bounded version predicate, not the installer.
        predicate=text.split("    perl -e '",1)[1].split("' \"$version\"",1)[0]
        for v, allowed in [("10.6.8",True),("10.7.5",True),("10.8",True),("10.8.5",True),("10.8.6",False),("10.9",False),("11.0",False),("10.80.1",False),("10.8.5.extra",False)]:
            self.assertEqual(subprocess.run(["perl","-e",predicate,v]).returncode==0,allowed,v)
        self.assertIn('experimental_newer" = 1',text)
        self.assertIn('kextload -t -n "$tmp/$KEXT" || fail',text)
        self.assertIn('[ "$(uname -p)" = powerpc ]',text)
    def test_arch_and_type(self):
        def image(cpu,typ): return struct.pack(">7I",0xfeedface,cpu,0,typ,0,0,0)
        self.assertEqual(m.inspect(image(18,1),18,(1,),"kext")["cpu"],18)
        for data in (image(7,1),image(18,8),image(18,1)[:-1]):
            with self.assertRaises(ValueError): m.inspect(data,18,(1,),"bad")
    def test_dylib_dependency(self):
        def image(path):
            s=path.encode()+b"\0"; s+=bytes((-len(s))%4)
            cmd=struct.pack(">6I",12,24+len(s),24,0,0,0)+s
            return struct.pack(">7I",0xfeedface,18,0,8,1,len(cmd),0)+cmd
        self.assertEqual(m.inspect(image("/usr/lib/libSystem.B.dylib"),18,(8,),"ga")["dependencies"],["/usr/lib/libSystem.B.dylib"])
        for path in ("/opt/gcc/lib/libstdc++.dylib","@rpath/libatomic.dylib","/usr/lib/libstdc++.6.dylib","/usr/lib/libgcc_s.1.dylib"):
            with self.assertRaises(ValueError): m.inspect(image(path),18,(8,),"bad")
        self.assertEqual(m.inspect(image("/usr/lib/libgcc_s.1.dylib"),18,(8,),"native GA",native_apple_ga=True)["dependencies"],["/usr/lib/libgcc_s.1.dylib"])
        for path in ("/opt/gcc/lib/libgcc_s.1.dylib","/usr/lib/libgcc_s.2.dylib","/usr/lib/libatomic.dylib","/usr/lib/libstdc++.6.dylib"):
            with self.assertRaises(ValueError): m.inspect(image(path),18,(8,),"bad native GA",native_apple_ga=True)
    def test_cross_wrappers(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"scripts").mkdir()
            for name in ("build-mesa-leopard.sh","build-mesa-leopard64.sh"):
                dest=root/"scripts"/name; dest.write_bytes((ROOT/"source/scripts"/name).read_bytes())
            subprocess.run(["python3",str(ROOT/"tools/prepare-cross.py"),str(root)],check=True)
            for name in ("kit-build-mesa-leopard.sh","kit-build-mesa-leopard64.sh"):
                f=root/"scripts"/name
                subprocess.run(["bash","-n",str(f)],check=True)
                for i in ("1","2","3"):
                    self.assertIn("RadeonNIGLDriver"+i+".dylib",f.read_text())
if __name__=="__main__": unittest.main()
