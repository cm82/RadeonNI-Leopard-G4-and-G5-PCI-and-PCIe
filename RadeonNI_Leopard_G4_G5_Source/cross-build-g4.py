#!/usr/bin/env python3
"""Build the matched fork's Mesa modules on macOS using a locally built PPC Darwin GCC.

No installs/downloads. Work remains separate from the preserved source tree.
Python >=3.12 (safe tar extraction).
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
MESA_SHA = "bce5f7fbebb934373b86c999a064d52fb5065878dc57f287f95346648ec832e9"
MODULES = ["RadeonNIGLDriver" + x for x in ("", "1", "2", "3")]

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def require(test, message):
    if not test:
        raise SystemExit(message)

def source_check():
    for line in (ROOT / "SOURCE.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(sha(SOURCE / name) == digest, "Source changed: " + name)

def load_module(name, location):
    spec = importlib.util.spec_from_file_location(name, location)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def run(args, cwd, log):
    args = [str(x) for x in args]
    print("+", " ".join(args), flush=True)
    with log.open("a", encoding="utf-8") as out:
        out.write("\n+ " + " ".join(args) + "\n")
        out.flush()
        with subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True,
                              errors="replace", bufsize=1) as proc:
            for line in proc.stdout:
                print(line, end="", flush=True)
                out.write(line)
            status = proc.wait()
    if status:
        raise SystemExit("Command failed (" + str(status) + "); see " + str(log))

def check_deps():
    for cmd in ("ninja", "patch", "bison", "flex", "clang", "clang++"):
        require(shutil.which(cmd), "Missing native build tool: " + cmd)
    for mod in ("mesonbuild", "mako", "yaml", "packaging", "numpy", "six"):
        require(importlib.util.find_spec(mod), "Missing Python module in selected environment: " + mod)
    require(sys.version_info >= (3, 12), "Use host Python 3.12 or newer")

def overlay(src):
    for src_rel, dst_rel, excludes in (
        ("mesa/winsys", "src/gallium/winsys/rdn", ()),
        ("mesa/frontend", "src/gallium/frontends/rdn", ()),
        ("mesa/target", "src/gallium/targets/rdn", ("hw", "tests", "gld", "video")),
        ("hw", "src/gallium/targets/rdn/hw", ()),
        ("mesa/tests", "src/gallium/targets/rdn/tests", ()),
        ("gld", "src/gallium/targets/rdn/gld", ("build",)),
        ("video", "src/gallium/targets/rdn/video", ("tests",)),
    ):
        dst = src / dst_rel
        require(not dst.is_symlink(), "Unexpected symlink in overlay destination: " + str(dst))
        shutil.copytree(SOURCE / src_rel, dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", *excludes))

def machine_file(path, a, cc, cxx, compat, atomic_dir):
    ppc32 = a.arch == "ppc32"
    common = ["-isysroot", str(a.sdk), "-mmacosx-version-min=10.5",
              ("-mcpu=7400" if a.arch == "ppc32" else "-mcpu=970"), "-mlongcall", "-fno-strict-aliasing",
              "-isystem", str(compat / "src/include"), "-g0"]
    if ppc32:
        common += ["-mno-powerpc64"]
    link = ["-isysroot", str(a.sdk), "-mmacosx-version-min=10.5",
            "-L" + str(atomic_dir), "-static-libgcc"]
    if ppc32:
        link += ["-Wl,-dead_strip"]
    c_link = link + [str(compat / "libtigercompat.a")]
    cxx_link = link + ["-static-libstdc++", str(compat / "tiger_emutls.o"),
                       str(compat / "libtigercompat.a")]
    lines = ["[binaries]", "c = " + repr(str(cc)), "cpp = " + repr(str(cxx)),
             "objc = " + repr(str(cc))]
    for name in ("ar", "strip", "ranlib"):
        lines.append(name + " = " + repr(str(a.xtools / name)))
    lines += ["pkg-config = 'false'", "", "[properties]",
              "needs_exe_wrapper = true", "rdn_sdk = " + repr(str(a.sdk)),
              "", "[built-in options]",
              "c_args = " + repr(common),
              "cpp_args = " + repr(common + ["-include", str(compat / "src/tiger_compat.h")]),
              "objc_args = " + repr(common),
              "c_link_args = " + repr(c_link), "cpp_link_args = " + repr(cxx_link),
              "", "[host_machine]", "system = 'darwin'",
              "cpu_family = " + ("'ppc'" if ppc32 else "'ppc64'"),
              "cpu = " + ("'ppc7400'" if ppc32 else "'970'"), "endian = 'big'", ""]
    path.write_text("\n".join(lines))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", choices=("ppc32", "ppc64"), default="ppc32")
    p.add_argument("--mesa", type=Path, required=True)
    p.add_argument("--sdk", type=Path, required=True)
    p.add_argument("--toolchain", type=Path, required=True, help="Local staged GCC prefix")
    p.add_argument("--xtools", type=Path, required=True, help="Build-xtools/bin directory")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    require(platform.system() == "Darwin" and platform.machine() == "arm64",
            "This runner targets an Apple Silicon macOS build host")
    require(os.geteuid() != 0, "Do not use sudo")
    require(a.jobs > 0, "Invalid job count")
    for k in ("mesa", "sdk", "toolchain", "xtools", "work"):
        setattr(a, k, getattr(a, k).expanduser().resolve())
    require(a.mesa.is_file() and sha(a.mesa) == MESA_SHA,
            "Missing or mismatched Mesa 26.2.4 source archive")
    require((a.sdk / "System/Library/Frameworks/OpenGL.framework/Headers/gliDispatch.h").is_file(),
            "Missing Leopard SDK gliDispatch.h")
    source_check()
    check_deps()
    target = ("powerpc" if a.arch == "ppc32" else "powerpc64") + "-apple-darwin9"
    cpu = 18 if a.arch == "ppc32" else 0x01000012
    cc, cxx = (a.toolchain / "bin" / (target + "-" + n) for n in ("gcc", "g++"))
    for tool in (cc, cxx, *(a.xtools / x for x in ("ar", "as", "ld", "strip", "ranlib"))):
        require(tool.is_file() and os.access(tool, os.X_OK), "Missing tool: " + str(tool))
    for tool in (cc, cxx):
        require(subprocess.check_output([str(tool), "-dumpmachine"], text=True).strip() == target,
                "Compiler targets wrong architecture")
    atomic = Path(subprocess.check_output([str(cc), "-print-file-name=libatomic.a"], text=True).strip())
    require(atomic.is_file() and atomic.is_absolute(), "Missing target static libatomic.a")
    inputs = dict(arch=a.arch, mesa=MESA_SHA, sdk=str(a.sdk), gcc=str(cc),
                  gcc_sha=sha(cc), cxx_sha=sha(cxx), xtools=str(a.xtools),
                  atomic_sha=sha(atomic), source_manifest=sha(ROOT / "SOURCE.sha256"))
    # Prepare in a new directory, or resume only one prepared by this runner
    # with the identical declared inputs. Existing failed preparation is never overwritten.
    marker = a.work / "prepared.json"
    src = a.work / "mesa-26.2.4"
    log = a.work / "build.log"
    compat = a.work / "compat"
    atomic_dir = a.work / "static-atomic"
    if a.work.exists():
        require(marker.is_file() and json.loads(marker.read_text()) == inputs,
                "Work directory not prepared with matching inputs; choose a fresh --work")
        require(src.is_dir() and compat.is_dir(), "Work directory is incomplete")
    else:
        a.work.mkdir(parents=True)
        with tarfile.open(a.mesa, "r:xz") as t:
            t.extractall(a.work, filter="data")
        require(src.is_dir(), "Unexpected Mesa archive layout")
        overlay(src)
        for patch in sorted((SOURCE / "mesa/patches").glob("*.patch")):
            run(["patch", "-p1", "-t", "-N", "-i", patch], src, log)
        rounding = src / "src/util/rounding.h"
        rounding_text = rounding.read_text()
        require(rounding_text.count("return llrintf(x);") == 1,
                "Unexpected Mesa rounding implementation")
        rounding.write_text(rounding_text.replace(
            "return llrintf(x);", "return __builtin_llrintf(x);"))
        shutil.copytree(SOURCE / "mesa/darwin8", compat / "src")
        atomic_dir.mkdir()
        shutil.copy2(atomic, atomic_dir / "libatomic.a")
        marker.write_text(json.dumps(inputs, indent=2))
    require(sha(atomic_dir / "libatomic.a") == inputs["atomic_sha"], "Static libatomic changed")
    print("Prepared tree:", src)
    # Test compiler and static runtimes without executing target binaries.
    probe = a.work / "toolchain-probe.cpp"
    probe.write_text("#include <vector>\n#include <atomic>\nint main(){ std::vector<int> v(3,10); std::atomic<unsigned long long> a(4); return v[0]+a.fetch_add(1); }\n")
    common = ["-isysroot", a.sdk, "-mmacosx-version-min=10.5", ("-mcpu=7400" if a.arch == "ppc32" else "-mcpu=970"), "-O2", "-g0"]
    if a.arch == "ppc32":
        common += ["-mno-powerpc64"]
    run([cxx, *common, "-std=c++17", "-static-libgcc", "-static-libstdc++",
         probe, atomic_dir / "libatomic.a", "-o", a.work / "toolchain-probe"], a.work, log)
    mach = load_module("verify_native_macho", ROOT / "tools/verify-binaries.py")
    # The same deployment-target and dependency validation as final packaging.
    report = mach.inspect((a.work / "toolchain-probe").read_bytes(), cpu, (2,), "C++ runtime probe")
    print("Probe OK:", report)
    for name in ("tiger_compat", "tiger_emutls"):
        run([cc, *common, "-Wall", "-c", compat / "src" / (name + ".c"),
             "-o", compat / (name + ".o")], a.work, log)
    run([a.xtools / "ar", "rcs", compat / "libtigercompat.a", compat / "tiger_compat.o"], a.work, log)
    cross = a.work / "darwin9-cross.ini"
    machine_file(cross, a, cc, cxx, compat, atomic_dir)
    build = src / ("build-darwin9" if a.arch == "ppc32" else "build-darwin9-ppc64")
    options = ["-Drdn=true", "-Dgallium-drivers=r600,softpipe", "-Dvulkan-drivers=",
               "-Dglx=disabled", "-Degl=disabled", "-Dgbm=disabled", "-Dllvm=disabled",
               "-Dplatforms=", "-Dgles1=disabled", "-Dgles2=disabled", "-Dzstd=disabled",
               "-Dvalgrind=disabled", "-Dlibunwind=disabled", "-Dvideo-codecs=",
               "-Dgallium-va=disabled", "-Dbuildtype=release", "-Doptimization=2",
               "-Dxmlconfig=disabled", "-Dshader-cache=enabled",
               "-Dshader-cache-max-size=64M", "-Db_ndebug=true", "--wrap-mode=nodownload"]
    if not (build / "build.ninja").is_file():
        run([sys.executable, "-m", "mesonbuild.mesonmain", "setup", build,
             "--cross-file", cross, *options], src, log)
    targets = ["src/gallium/targets/rdn/" + m + ".dylib" for m in MODULES]
    run(["ninja", "-j", a.jobs, "-C", build, *targets], src, log)
    gld = load_module("verify_gld", SOURCE / "scripts/package-leopard-gld.py")
    results = {}
    for m in MODULES:
        f = build / "src/gallium/targets/rdn" / (m + ".dylib")
        data = f.read_bytes()
        gld.thin(data, cpu)
        results[m] = dict(sha256=sha(f), audit=mach.inspect(data, cpu, (6, 8), m))
    out = a.work / "slices"
    out.mkdir(exist_ok=True)
    for m in MODULES:
        shutil.copy2(build / "src/gallium/targets/rdn" / (m + ".dylib"), out)
    (out / "audit.json").write_text(json.dumps(results, indent=2))
    print("Verified thin renderer modules:", out)
    print("Not an installable driver until both architectures are matched and packaged.")

if __name__ == "__main__":
    main()
