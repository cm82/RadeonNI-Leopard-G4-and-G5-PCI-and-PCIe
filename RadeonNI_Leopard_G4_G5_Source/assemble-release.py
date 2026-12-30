#!/usr/bin/env python3
"""Assemble the local M4 build artifacts into verified G4/G5 distribution folders.

Never installs or loads a driver. Requires the original local Leopard candidate
ZIP and the actual newly built renderer slices (not shipped in this toolkit).
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = "RadeonNI_Leopard_G4_G5"
SOURCE_NAME = NAME + "_Source"
MESA_SHA = "bce5f7fbebb934373b86c999a064d52fb5065878dc57f287f95346648ec832e9"

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

gld = load("release_gld", ROOT / "source/scripts/package-leopard-gld.py")
mach = load("release_mach", ROOT / "tools/verify-binaries.py")
original = load("release_original_packager", ROOT / "package.py")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def manifest(directory):
    return "".join(sha(f) + "  " + f.relative_to(directory).as_posix() + "\n"
                   for f in sorted(directory.rglob("*")) if f.is_file() and f != directory/"SHA256SUMS")

def verify_manifest(directory):
    entries = {}
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        pp = PurePosixPath(rel)
        require(not pp.is_absolute() and ".." not in pp.parts and "\\" not in rel and rel not in entries,
                "Unsafe or repeated candidate manifest path: " + rel)
        f = directory / rel
        require(f.is_file() and not f.is_symlink() and sha(f) == digest, "Candidate hash mismatch: " + rel)
        entries[rel] = digest
    actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*")
              if p.is_file() and p != directory/"SHA256SUMS"}
    require(set(entries) == actual, "Candidate manifest does not cover exact file set")
    return entries

def extract_original(archive, destination):
    with zipfile.ZipFile(archive) as z:
        seen = set()
        for info in z.infolist():
            name = PurePosixPath(info.filename)
            require(not name.is_absolute() and ".." not in name.parts and "\\" not in info.filename
                    and name.parts and name.parts[0] == "RadeonNI-Leopard-experimental",
                    "Unexpected candidate member: " + info.filename)
            require(not stat.S_ISLNK(info.external_attr >> 16), "Candidate symlink refused")
            key = name.as_posix()
            require(key not in seen, "Duplicate candidate member: " + key)
            seen.add(key)
        z.extractall(destination)
    base = destination / "RadeonNI-Leopard-experimental"
    verify_manifest(base)
    require((base / "SOURCE.sha256").read_bytes() == (ROOT / "SOURCE.sha256").read_bytes(),
            "Original candidate is not from this preserved fork source")
    # Original native artifact evidence.
    require((base / "kextlibs-status.txt").read_text().strip() == "PASS", "Native dependency check not passed")
    subprocess.run(["awk", "-f", str(ROOT / "tools/check-relocations.awk"), str(base / "relocations.txt")], check=True)
    require((base / "undefined.txt").stat().st_size > 0, "Missing original native undefined-symbol report")
    native = (base / "native-leopard.s").read_bytes()
    upstream = (ROOT / "source/kext/RadeonNI/leopard.s").read_bytes()
    shim = (ROOT / "compat/leopard-doUnmap.s").read_bytes()
    variant = (base / "native-abi-variant.txt").read_text().strip()
    require((variant == "pristine" and native == upstream) or
            (variant == "leopard-doUnmap-shim" and native.startswith(upstream) and
             native[len(upstream):].split() == shim.split()), "Native ABI source/provenance mismatch")
    for f, digest in original.FW.items():
        require(sha(base / f) == digest, "Firmware hash mismatch: " + f)
    report = {}
    for name, kind in (("RadeonNI.kext", (1,11)), ("RadeonNIGA.plugin", (6,8))):
        report[name] = mach.thin(base / name / "Contents/MacOS" / name.split(".")[0],
                                 kind, native_apple_ga=(name == "RadeonNIGA.plugin"))
    return base, report

def audit_slices(directory, expected_cpu, label):
    audit = json.loads((directory / "audit.json").read_text())
    result = {}
    for n in gld.MODULES:
        p = directory / (n + ".dylib")
        raw = p.read_bytes()
        subtype = gld.thin(raw, expected_cpu)
        inspected = mach.inspect(raw, expected_cpu, (6,8), n)
        require(audit[n]["sha256"] == sha(p), label + " slice differs from build audit: " + n)
        if expected_cpu == 18:
            require((subtype & 0xffffff) in (0,10,11), label + " not G4-compatible subtype: " + n)
        result[n] = {"sha256":sha(p), "audit":inspected}
    return result

def bundle_bin(path, name):
    return path / (name + ".bundle") / "Contents/MacOS" / name

def audit_profile(directory, profile):
    evidence = {}
    for n in gld.MODULES:
        p = bundle_bin(directory, n)
        raw = p.read_bytes()
        slices = gld.universal(raw)
        reports = mach.fat(p)
        by_cpu = {x["cpu"]:x for x in reports}
        subtype = by_cpu[18]["subtype"] & 0xffffff
        require(subtype in ((0,10,11) if profile == "G4" else (100,)),
                profile + " has unexpected 32-bit CPU subtype: " + n)
        evidence[n] = dict(sha256=sha(p), ppc32=slices[18], ppc64=slices[0x01000012], audit=reports)
    return evidence

def write_zip(folder, output):
    require(not output.exists(), "Archive already exists: " + str(output))
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_symlink():
                raise ValueError("Unexpected symlink in output: " + str(p))
            if any(x in ("__pycache__", ".DS_Store", ".git") for x in p.relative_to(folder).parts):
                continue
            z.write(p, folder.name + "/" + p.relative_to(folder).as_posix())
    with zipfile.ZipFile(output) as z:
        require(z.testzip() is None, "Archive CRC verification failed: " + str(output))

def build_provenance(build, dest, base, audit, g4dir, ppc64dir, include_mesa):
    prov = dest / "build-provenance"
    prov.mkdir(exist_ok=True)
    for filename in ("cross-build-g4.py", "cross-build-m4.py"):
        p = build / filename
        require(p.is_file(), "Missing actual build script: " + str(p))
        shutil.copy2(p, prov / filename)
        shutil.copy2(p, dest / filename)
    for label, directory in (("g4",g4dir), ("ppc64",ppc64dir)):
        prepared = json.loads((directory.parent / "prepared.json").read_text())
        require(prepared["arch"] == ("ppc32" if label == "g4" else "ppc64"), "Wrong prepared arch")
        require(prepared["source_manifest"] == sha(ROOT/"SOURCE.sha256") and prepared["mesa"] == MESA_SHA,
                "Build source provenance mismatch: " + label)
        fields = {k:prepared[k] for k in ("arch","mesa","source_manifest","gcc_sha","cxx_sha","atomic_sha") if k in prepared}
        (prov / (label+"-prepared.json")).write_text(json.dumps(fields,indent=2)+"\n")
        shutil.copy2(directory/"audit.json", prov/(label+"-slice-audit.json"))
        # Preserve the actual Meson flags, without the builder's personal absolute paths.
        machine = directory.parent / "darwin9-cross.ini"
        require(machine.is_file(), "Missing actual cross-machine file: " + str(machine))
        flags = machine.read_text().replace(str(build), "$RADEONNI_BUILD")
        (prov / (label+"-cross.ini.txt")).write_text(flags)
    for f in ("native-leopard.s","native-abi-variant.txt","kextlibs.txt","kextlibs-status.txt","relocations.txt","undefined.txt","ga-dependencies.txt"):
        shutil.copy2(base/f, prov/f)
    # Keep the exact native ABI source alongside the original upstream snapshot;
    # do not mutate the hash-pinned original source tree.
    (prov/"release-binary-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
    (prov/"mesa-archive.sha256").write_text(MESA_SHA+"  mesa-26.2.4.tar.xz\n")
    if include_mesa:
        mesa = build/"mesa-26.2.4.tar.xz"
        require(sha(mesa)==MESA_SHA, "Mesa archive checksum mismatch")
        target = dest/mesa.name
        if target.exists():
            require(sha(target)==MESA_SHA, "Existing source archive mismatch")
        else:
            shutil.copy2(mesa,target)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build-root", type=Path, default=Path.home()/"RadeonNI-Build")
    p.add_argument("--candidate", type=Path)
    p.add_argument("--g4-slices", type=Path)
    p.add_argument("--ppc64-slices", type=Path)
    p.add_argument("--output-dir", type=Path)
    p.add_argument("--include-mesa", action="store_true", help="Also include exact upstream Mesa tarball in source folder/ZIP")
    a=p.parse_args()
    require(os.geteuid()!=0, "Run as your ordinary build user, not sudo")
    build=a.build_root.expanduser().resolve()
    output=(a.output_dir or build).expanduser().resolve()
    candidate=(a.candidate or build/"RadeonNI-Leopard-Candidate.zip").expanduser().resolve()
    g4dir=(a.g4_slices or build/"mesa-g4/slices").expanduser().resolve()
    ppc64dir=(a.ppc64_slices or build/"mesa-ppc64/slices").expanduser().resolve()
    require(build.is_dir(), "Missing build-root directory")
    require(output != ROOT and ROOT not in output.parents, "Output directory cannot be inside the source tree")
    output.mkdir(parents=True, exist_ok=True)
    source_dest=output/SOURCE_NAME
    require(not (output/NAME).exists() and not (output/(NAME+".zip")).exists()
            and not (output/(SOURCE_NAME+".zip")).exists(), "Release output already exists; choose a fresh --output-dir")
    require(not source_dest.exists() or source_dest.resolve()==ROOT,
            "Source output already exists; choose a fresh --output-dir")
    require(candidate.is_file(), "Missing original locally built candidate ZIP: " + str(candidate))
    original.check_source()
    g4audit=audit_slices(g4dir,18,"G4")
    ppc64audit=audit_slices(ppc64dir,0x01000012,"PPC64")
    print("G4 thin modules and PPC64 modules match their build audits.",flush=True)
    with tempfile.TemporaryDirectory(prefix=".rdn-release-",dir=output) as temp:
        temp=Path(temp)
        base, native_audit=extract_original(candidate,temp/"original")
        stage=temp/NAME
        stage.mkdir()
        # Preserve all common original payload and licensing, but not the old installer or renderer set.
        for f in ("RadeonNI.kext","RadeonNIGA.plugin","LICENSE","LICENSE.radeon","TURKS_pfp.bin","TURKS_me.bin",
                  "TURKS_mc.bin","LEOPARD","LEOPARD-ACCEL","UPSTREAM-LEOPARD-README.txt","mesa-licenses",
                  "SOURCE.sha256","kextlibs.txt","kextlibs-status.txt","relocations.txt","undefined.txt",
                  "ga-dependencies.txt","native-leopard.s","native-abi-variant.txt","mesa-archive.sha256"):
            src=base/f
            if src.is_dir(): shutil.copytree(src,stage/f)
            else: shutil.copy2(src,stage/f)
        # Extracted ZIP permissions are not reliable: restore explicit Mach-O executable bits.
        for b in ("RadeonNI.kext","RadeonNIGA.plugin"):
            (stage/b/"Contents/MacOS"/b.split(".")[0]).chmod(0o755)
        old_manifest=json.loads((base/"GLD-manifest.json").read_text())
        for profile in ("G4","G5"):
            (stage/profile).mkdir()
            for n in gld.MODULES:
                src=base/(n+".bundle")
                raw=bundle_bin(base,n).read_bytes()
                slices=gld.universal(raw)
                require(old_manifest[n]==dict(sha256=sha(bundle_bin(base,n)),ppc32=slices[18],ppc64=slices[0x01000012]),
                        "Original renderer manifest mismatch: "+n)
                shutil.copytree(src,stage/profile/src.name)
        # Build G4 universal set from true thin slices, never by relabeling a CPU header.
        gld.package(g4dir,ppc64dir,temp/"g4-universal")
        for n in gld.MODULES:
            shutil.copy2(temp/"g4-universal"/n,bundle_bin(stage/"G4",n))
            for profile in ("G4","G5"):
                bundle_bin(stage/profile,n).chmod(0o755)
        profiles={profile:audit_profile(stage/profile,profile) for profile in ("G4","G5")}
        for n in gld.MODULES:
            require(profiles["G4"][n]["ppc32"]==g4audit[n]["sha256"],"G4 identity mismatch: "+n)
            require(profiles["G4"][n]["ppc64"]==profiles["G5"][n]["ppc64"]==ppc64audit[n]["sha256"],
                    "PPC64 slices do not match original candidate: "+n)
        for f in (ROOT/"release-installer").iterdir():
            if f.is_file(): shutil.copy2(f,stage/f.name)
        for f in stage.iterdir():
            if f.suffix in (".sh",".command"): f.chmod(0o755)
        audit=dict(version="G4-G5 experimental 2026-12-29", original_candidate_sha256=sha(candidate),
                   native=native_audit, profiles=profiles,
                   source_manifest_sha256=sha(ROOT/"SOURCE.sha256"), mesa_sha256=MESA_SHA)
        (stage/"binary-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
        (stage/"VERSION").write_text("RadeonNI Leopard G4/G5 experimental — 2026-12-29\n")
        (stage/"SHA256SUMS").write_text(manifest(stage))
        verify_manifest(stage)
        for profile in ("G4","G5"):
            subprocess.run([os.sys.executable,str(stage/"verify-payload.py"),str(stage),profile],check=True)
        # Export source folder with the exact local runner copies and native ABI record.
        source_temp=temp/SOURCE_NAME
        shutil.copytree(ROOT,source_temp,ignore=shutil.ignore_patterns("__pycache__",".git",".DS_Store"))
        build_provenance(build,source_temp,base,audit,g4dir,ppc64dir,a.include_mesa)
        driver_zip=temp/(NAME+".zip")
        source_zip=temp/(SOURCE_NAME+".zip")
        write_zip(stage,driver_zip)
        write_zip(source_temp,source_zip)
        # Publish only after all verification passes.
        stage.rename(output/NAME)
        if source_dest.resolve()==ROOT:
            # Preserve the source folder already extracted by the user; copy
            # only additional provenance (original source and scripts stay put).
            shutil.copytree(source_temp/"build-provenance",source_dest/"build-provenance",dirs_exist_ok=True)
            for script in ("cross-build-g4.py","cross-build-m4.py"):
                shutil.copy2(source_temp/script, source_dest/script)
            if a.include_mesa and not (source_dest/"mesa-26.2.4.tar.xz").exists():
                shutil.copy2(source_temp/"mesa-26.2.4.tar.xz",source_dest/"mesa-26.2.4.tar.xz")
        else:
            source_temp.rename(source_dest)
        driver_zip.rename(output/driver_zip.name)
        source_zip.rename(output/source_zip.name)
    print("Release assembled and verified. No installation performed.")
    for f in (output/NAME,source_dest,output/(NAME+".zip"),output/(SOURCE_NAME+".zip")):
        print(f)
if __name__=="__main__":
    main()
