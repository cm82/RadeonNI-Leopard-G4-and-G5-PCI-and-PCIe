#!/usr/bin/env python3
"""Assemble a validated candidate package, without loading or installing a driver."""
import argparse, hashlib, importlib.util, json, os, plistlib, shutil, subprocess, tempfile, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod
gld=load("gld",ROOT/"source/scripts/package-leopard-gld.py")
mach=load("mach",ROOT/"tools/verify-binaries.py")
FW={
"TURKS_pfp.bin":"65d98665384252ddd627c365dbfd2f238b0538570d9e1dad6d4382bb93723089",
"TURKS_me.bin":"37fa5fb7cdb13df94c9a64d7ba752b63119f063f64326b67ec54656cd184363b",
"TURKS_mc.bin":"f88017d12951e68b8db2695350108f43b2bbac46fd4de525a1e2612540156a3d",
"LICENSE.radeon":"fc6223d4bfe9f2f9e2eddc44b9fe5721d0caf49f01cb08d602906add686d8c6f"}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(test, message):
    if not test: raise ValueError(message)
def check_source():
    for line in (ROOT/"SOURCE.sha256").read_text().splitlines():
        digest,path=line.split("  ",1)
        require(sha(ROOT/"source"/path)==digest,"Source hash mismatch: "+path)
def check_native(native):
    check_source()
    require((native/"SOURCE.sha256").read_bytes()==(ROOT/"SOURCE.sha256").read_bytes(),"Native input source identity mismatch")
    original=(ROOT/"source/kext/RadeonNI/leopard.s").read_bytes()
    actual=(native/"native-leopard.s").read_bytes()
    variant=(native/"native-abi-variant.txt").read_text().strip()
    shim=(ROOT/"compat/leopard-doUnmap.s").read_bytes()
    require((variant=="pristine" and actual==original) or
            (variant=="leopard-doUnmap-shim" and actual.startswith(original) and
             actual[len(original):].split()==shim.split()),
            "Native source/ABI variant does not match provenance")
    require((native/"kextlibs-status.txt").read_text().strip()=="PASS","Native kextlibs check not passed")
    require((native/"kextlibs.txt").is_file(),"Missing kextlibs report")
    subprocess.run(["awk","-f",str(ROOT/"tools/check-relocations.awk"),str(native/"relocations.txt")],check=True)
    require((native/"undefined.txt").stat().st_size>0,"Missing undefined symbols report")
    report={}
    for name,kind in (("RadeonNI.kext",(1,11)),("RadeonNIGA.plugin",(8,6))):
        exe=name.split(".")[0]
        info=plistlib.loads((native/name/"Contents/Info.plist").read_bytes())
        require(info["CFBundleExecutable"]==exe,"Invalid bundle executable")
        if exe=="RadeonNI":
            libs=info["OSBundleLibraries"]
            require(all("com.apple.kpi."+x in libs for x in ("iokit","mach","libkern","bsd","unsupported")),"Not the Leopard kext")
            require("VBIOS" not in str(info),"Preembedded VBIOS forbidden")
        report[name]=mach.thin(native/name/"Contents/MacOS"/exe,kind,native_apple_ga=(exe=="RadeonNIGA"))
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native",type=Path,required=True)
    p.add_argument("--universal",type=Path,required=True)
    p.add_argument("--mesa-licenses",type=Path,required=True)
    p.add_argument("--firmware",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    check_source()
    for d in (a.native,a.universal):
        require((d/"SOURCE.sha256").read_bytes()==(ROOT/"SOURCE.sha256").read_bytes(),"Input source identity mismatch: "+str(d))
    report=check_native(a.native)
    manifest=json.loads((a.universal/"manifest.json").read_text())
    for name in gld.MODULES:
        f=a.universal/name
        slices=gld.universal(f.read_bytes())
        require(manifest[name]=={"sha256":sha(f),"ppc32":slices[18],"ppc64":slices[0x01000012]},"GL module manifest mismatch: "+name)
        report[name]=mach.fat(f)
    for name,digest in FW.items():
        require(sha(a.firmware/name)==digest,"Firmware checksum mismatch: "+name)
    require((a.mesa_licenses/"license.rst").is_file() and (a.mesa_licenses/"licenses").is_dir(),"Missing Mesa license materials")
    require(not a.output.exists(),"Output exists; select a fresh path")
    require(a.output.suffix==".zip","Output must be .zip")
    a.output=a.output.resolve()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp:
        stage=Path(tmp)/"RadeonNI-Leopard-experimental"
        stage.mkdir()
        for name in ("RadeonNI.kext","RadeonNIGA.plugin"):
            shutil.copytree(a.native/name,stage/name)
            (stage/name/"Contents/MacOS"/name.split(".")[0]).chmod(0o755)
        for name in gld.MODULES:
            bundle=stage/(name+".bundle")/"Contents"
            (bundle/"MacOS").mkdir(parents=True)
            shutil.copy2(a.universal/name,bundle/"MacOS"/name)
            (bundle/"MacOS"/name).chmod(0o755)
            info=plistlib.loads((ROOT/"source/gld/Info.plist").read_bytes())
            info.update(CFBundleExecutable=name,CFBundleName=name,CFBundleIdentifier="org.osxgpu."+name)
            (bundle/"Info.plist").write_bytes(plistlib.dumps(info,fmt=plistlib.FMT_XML))
        for name in FW: shutil.copy2(a.firmware/name,stage/name)
        for name in ("install.sh","uninstall.sh"): shutil.copy2(ROOT/"installer"/name,stage/name)
        shutil.copy2(ROOT/"source/LICENSE",stage/"LICENSE")
        shutil.copy2(ROOT/"source/g5/LEOPARD-ACCEL-README.txt",stage/"UPSTREAM-LEOPARD-README.txt")
        shutil.copytree(a.mesa_licenses,stage/"mesa-licenses")
        for marker in ("LEOPARD","LEOPARD-ACCEL"): (stage/marker).touch()
        (stage/"VERSION").write_text("Matched Leopard candidate, experimental newer OS opt-in. Not runtime-qualified.\n")
        (stage/"READ-ME-FIRST.txt").write_text("BUILD CANDIDATE ONLY. No installation was performed.\nLeopard is the build target; 10.6 through 10.8.5 PowerPC requires --experimental-newer-os.\nNever assume kernel dependency validation means OpenGL, QE or Core Image work.\nUse a bootable backup and independent recovery display; only if you choose to test later, use the installer's --check before installation.\nNo Open Firmware modifications or QE autostart included.\n")
        (stage/"binary-audit.json").write_text(json.dumps(report,indent=2)+"\n")
        for name in ("SOURCE.sha256","build-host.txt","kextlibs.txt","kextlibs-status.txt","relocations.txt","undefined.txt","ga-dependencies.txt","native-leopard.s","native-abi-variant.txt"):
            shutil.copy2(a.native/name,stage/name)
        shutil.copy2(a.universal/"manifest.json",stage/"GLD-manifest.json")
        shutil.copy2(a.universal/"mesa-archive.sha256",stage/"mesa-archive.sha256")
        (stage/"SHA256SUMS").write_text("".join(sha(f)+"  "+str(f.relative_to(stage))+"\n" for f in sorted(stage.rglob("*")) if f.is_file()))
        zpath=Path(tmp)/"candidate.zip"
        with zipfile.ZipFile(zpath,"w",zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                z.write(f,str(f.relative_to(stage.parent)))
        with zipfile.ZipFile(zpath) as z:
            require(z.testzip() is None,"ZIP validation failed")
        os.link(zpath,a.output)
    print("Candidate created:",a.output)
if __name__=="__main__": main()
