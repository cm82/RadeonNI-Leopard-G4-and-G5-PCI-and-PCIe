#!/usr/bin/env python3
"""Synthetic offline tests. Does not install a real driver, touch system paths, or use real firmware."""
from pathlib import Path
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
def load(n,p):
    s=importlib.util.spec_from_file_location(n,p)
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
release=load("release",ROOT/"assemble-release.py")
fixtures=load("fixture",ROOT/"source/tests/test_leopard_package.py")
def thin(cpu, sub):
    out=bytearray(fixtures.slice_for(cpu))
    struct.pack_into(">I",out,8,sub)
    return bytes(out)
def populate(directory, cpu, subtype):
    directory.mkdir(parents=True)
    audit={}
    for n in release.gld.MODULES:
        path=directory/(n+".dylib")
        path.write_bytes(thin(cpu,subtype))
        audit[n]={"sha256":release.sha(path)}
    (directory/"audit.json").write_text(json.dumps(audit))
    if "slices"==directory.name:
        (directory.parent/"prepared.json").write_text(json.dumps(dict(arch="ppc32" if cpu==18 else "ppc64",
            mesa=release.MESA_SHA,source_manifest=release.sha(ROOT/"SOURCE.sha256"))))
        (directory.parent/"darwin9-cross.ini").write_text("# synthetic\n")
class TestRelease(unittest.TestCase):
    def test_release_assembly_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); build=d/"build"; build.mkdir()
            for script in ("cross-build-g4.py","cross-build-m4.py"):
                shutil.copy2(ROOT/script,build/script)
            g4=build/"mesa-g4/slices"; g5=build/"mesa-ppc32/slices"; p64=build/"mesa-ppc64/slices"
            populate(g4,18,10); populate(g5,18,100); populate(p64,0x01000012,100)
            orig=d/"RadeonNI-Leopard-experimental"; orig.mkdir()
            old=release.gld.package(g5,p64,d/"old")
            for n in release.gld.MODULES:
                dest=release.bundle_bin(orig,n)
                dest.parent.mkdir(parents=True)
                shutil.copy2(d/"old"/n,dest)
                (dest.parent.parent/"Info.plist").write_text("synthetic metadata")
            for b,kind in (("RadeonNI.kext",1),("RadeonNIGA.plugin",8)):
                p=orig/b/"Contents/MacOS"/b.split(".")[0]
                p.parent.mkdir(parents=True)
                p.write_bytes(struct.pack(">7I",0xfeedface,18,0,kind,0,0,0))
                (p.parent.parent/"Info.plist").write_text("synthetic metadata")
            (orig/"GLD-manifest.json").write_text(json.dumps(old))
            shutil.copy2(ROOT/"SOURCE.sha256",orig/"SOURCE.sha256")
            shutil.copy2(ROOT/"source/kext/RadeonNI/leopard.s",orig/"native-leopard.s")
            for n,value in {"native-abi-variant.txt":"pristine\n","kextlibs-status.txt":"PASS\n",
                "relocations.txt":"Relocation information\n","undefined.txt":"_synthetic\n",
                "kextlibs.txt":"synthetic\n","ga-dependencies.txt":"synthetic\n",
                "LEOPARD":"","LEOPARD-ACCEL":"","LICENSE":"synthetic\n","UPSTREAM-LEOPARD-README.txt":"synthetic\n",
                "mesa-archive.sha256":release.MESA_SHA+"\n"}.items():
                (orig/n).write_text(value)
            (orig/"mesa-licenses").mkdir(); (orig/"mesa-licenses/license.rst").write_text("synthetic")
            fake_fw={}
            for n in release.original.FW:
                (orig/n).write_bytes(("synthetic-"+n).encode())
                fake_fw[n]=release.sha(orig/n)
            (orig/"SHA256SUMS").write_text(release.manifest(orig))
            archive=build/"RadeonNI-Leopard-Candidate.zip"
            release.write_zip(orig,archive)
            with patch.object(release.original,"FW",fake_fw), patch.object(sys,"argv",["assemble-release.py","--build-root",str(build)]):
                release.main()
            result=build/release.NAME
            release.verify_manifest(result)
            self.assertTrue((build/(release.NAME+".zip")).is_file())
            self.assertTrue((build/(release.SOURCE_NAME+".zip")).is_file())
            g4report=release.audit_profile(result/"G4","G4")
            g5report=release.audit_profile(result/"G5","G5")
            for n in release.gld.MODULES:
                self.assertEqual(g4report[n]["ppc64"],g5report[n]["ppc64"])
                self.assertNotEqual(g4report[n]["ppc32"],g5report[n]["ppc32"])
            target=release.bundle_bin(result/"G4","RadeonNIGLDriver")
            target.write_bytes(target.read_bytes()+b"x")
            err=subprocess.run([sys.executable,str(result/"verify-payload.py"),str(result),"G4"],capture_output=True)
            self.assertNotEqual(err.returncode,0)
            # Wrong CPU profile must fail structural check even with a recomputed hash manifest.
            shutil.copy2(release.bundle_bin(result/"G5","RadeonNIGLDriver"),target)
            (result/"SHA256SUMS").write_text(release.manifest(result))
            err=subprocess.run([sys.executable,str(result/"verify-payload.py"),str(result),"G4"],capture_output=True)
            self.assertNotEqual(err.returncode,0)
            self.assertIn(b"wrong CPU profile",err.stderr)
    def test_version_bounds_and_syntax(self):
        t=(ROOT/"release-installer/install.sh").read_text()
        checks=re.findall(r"perl -e '([^']+)' \"\$version\"",t)
        self.assertEqual(len(checks),2)
        for v,allowed in [("10.4.11",False),("10.5.9",True),("10.6.8",True),("10.7.5",True),
                           ("10.8.5",True),("10.8.6",False),("10.9",False),("10.50.1",False),
                           ("10.8.5.extra",False),("26.5",False)]:
            self.assertEqual(any(subprocess.run(["perl","-e",c,v]).returncode==0 for c in checks),allowed,v)
        for p in (ROOT/"release-installer").iterdir():
            if p.suffix in (".sh",".command"):
                subprocess.run(["bash","-n",str(p)],check=True)
        self.assertIn("kextutil -n -t",t)
        self.assertIn("kextload -t -n",t)
        self.assertIn('make_backup /',t)
    def test_backup_restore_fixture(self):
        # Exercise backup/restore on temporary fake volume, with cp as a ditto stand-in.
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); volume=d/"volume"; volume.mkdir()
            existing=volume/"System/Library/Extensions/RadeonNI.kext"
            existing.mkdir(parents=True)
            (existing/"old").write_text("previous")
            fake=d/"ditto"
            fake.write_text('#!/bin/sh\ncp -a "$1" "$2"\n'); fake.chmod(0o755)
            helper=d/"backup.sh"
            helper.write_text((ROOT/"release-installer/backup-functions.sh").read_text().replace("/usr/bin/ditto",str(fake)))
            # Explicit controlled fake-volume paths only. No system files touched.
            script='''set -e
. "$1"
b=$(make_backup "$2")
test -f "$b/COMPLETE"
echo new > "$2/System/Library/Extensions/RadeonNI.kext/old"
mkdir "$2/System/Library/Extensions/RadeonNIGA.plugin"
restore_backup "$b" "$2"
test "$(cat "$2/System/Library/Extensions/RadeonNI.kext/old")" = previous
test ! -e "$2/System/Library/Extensions/RadeonNIGA.plugin"
'''
            subprocess.run(["sh","-c",script,"test",str(helper),str(volume)],check=True)
if __name__=="__main__": unittest.main()
