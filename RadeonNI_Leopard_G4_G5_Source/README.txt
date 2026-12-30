VERSION 1.3: see M4-BUILD.txt for the direct Apple Silicon Mesa build runner.
The existing native G5 workflow and Linux cross-build remain unchanged.

VERSION 1.2 UPDATE (actual native artifact audit)
------------------------------------------------
The uploaded native-artifacts.tar.gz was inspected offline: source
manifest (629 files) matches, ABI variant is leopard-doUnmap-shim,
the native PPC32 kext defines the formerly missing ipc_port symbol,
and the vm_map symbol is imported. Reported kextlibs PASS and
relocation check pass. The GA bundle is native PPC32 and links only
system libraries, including Apple's /usr/lib/libgcc_s.1.dylib.
The packager mistakenly rejected that Apple SDK dependency in v1.1.
v1.2 allows this exact path only in the native PPC32 GA Mach-O bundle;
all Mesa slice checks remain strict. No changes to upstream driver sources.
Reuse the archive already built on the G5: no native rebuild needed.

After extracting the archive on a Python 3 Linux host:
  python3 verify-native.py native-input/native-artifacts

This runs the same native-input checks used by package.py, without any
Mesa build, installation, or kext loading. The native reports are from
the G5, not a new kextlibs test on Linux. Runtime and newer-OS compatibility
are unverified. Cross-build dependencies are still required.

VERSION 1.1 UPDATE (native validation on Mark's Sorbet Leopard G5)
----------------------------------------------------------------
The G5 successfully built PPC32 kext and GA plug-in, and passed relocation
validation. kextlibs found a single mismatch:
  __ZN25IOGeneralMemoryDescriptor7doUnmapEP8ipc_portjm
The Leopard XNU 1228.15.4 IOKit export list contains instead:
  __ZN25IOGeneralMemoryDescriptor7doUnmapEP7_vm_mapjm
A narrowly targeted PPC32 forwarding shim in compat/leopard-doUnmap.s
resolved that exact dependency on the G5. Rebuild + relocation and kextlibs
validation passed; no driver was loaded or installed. Runtime behavior
and hardware acceleration remain untested in this experiment.
The upstream source tree is unchanged. Native build applies the shim
only after that exact single-symbol failure. It also handles Leopard's
OpenSSL without SHA256 and checks actual required headers rather than
requiring the PrivateHeaders directory. New archives include the actual
native assembly and variant; package.py checks this provenance.

Reuse the completed v1.0 native build rather than compiling again:
  bash collect-native.command /path/to/old-kit/native-work.tKltQW

The collector validates source hashes (allows only the verified assembly
append), checks the actual rebuilt binaries, repeats kextlibs, and saves
a fresh native-collected.*/native-artifacts.tar.gz. The previous build
and any old failed report remain untouched. The output is only build
input for the Linux Mesa stages: it is not a complete installable driver.

RadeonNI Leopard Build Kit 1.3
==============================
28 December 2026 | PowerPC Mac OS X 10.5 | experimental 10.6–10.8.5 gate

THIS IS A BUILD TOOLKIT, NOT A PRECOMPILED DRIVER.
No driver, firmware, system file, or Open Firmware change was installed.
The original source is preserved in source/ (excluding Finder metadata and
generated Python caches). No copyrighted Apple SDKs or operating-system
images, GPU ROM dumps or third-party compiler binaries are supplied.

What the uploaded source actually contains
-----------------------------------------
Original RadeonNI-OSX-Fork.zip SHA256:
86662d9ac278f572e44f1e597e81d159379b914e974ba8114090f45e587c7bf2

The archive contains source, not the compiled kext, GA plugin, Mesa GLD,
firmware, or compiler environments. g5/install.sh is a staging installer.
docs/LEOPARD.md describes native Xcode 3.1.4 compilation and accelerated
10.5.8/10.5.9 testing, including compositor work and universal GL modules.
The installer in the uploaded archive explicitly excludes 10.6+. No
distinct 10.6 or 10.8 kernel/userland build target was found. The modified
installer permits experiments there, but is not proof of compatibility.

The root Makefile builds Linux research/test programs, not Mac drivers.
scripts/leopard.sh package-accel calls gld-relink.py, whose assumptions
reference a Darwin 8 Meson build and just the primary GLD. The actual
current Mesa target produces four GPU-indexed modules, each requiring both
PPC32 and PPC64 according to docs/LEOPARD.md and the upstream package tests.
The uploaded build-mesa-leopard*.sh scripts only request module zero despite
the documentation saying all four. The kit generates corrected copies of
these scripts. The original scripts, source, compiler flags and patches are
not rewritten.

1. Native G5 build (Sorbet Leopard or Leopard 10.5.x)
----------------------------------------------------
Extract this ZIP to a writable location without spaces if possible (legacy
build tools and Meson are easier to troubleshoot this way).

Requirements: native PowerPC Mac OS X Leopard, Xcode 3.1.4 already installed,
Apple GCC 4.0.1 (gcc-4.0 and g++-4.0), 10.4u SDK and native Kernel.framework
headers. No GPU is required to compile. Do not build this part under ML.

Double-click native-build.command, or:
  cd /path/to/RadeonNI-Leopard-BuildKit-v1.2
  bash native-build.command

The script refuses root/non-PPC/non-Leopard, verifies source hashes, copies
the source to a fresh native-work.* directory, runs the upstream Makefiles
with GCC 4.0 and LEOPARD=1, compiles the GA plugin with the original 10.4u
SDK, records file/nm/otool output, checks the upstream Leopard relocation
rule, and runs kextlibs (dependency analysis, not a kext loader).
It stops if kextlibs is unavailable or reports failure. Do not fabricate
a PASS; review output and supply the log to Mark/ChatGPT for troubleshooting.
No sudo, kextload, kextcache, installer or system writes are performed.

The resulting native-collected.*/native-artifacts.tar.gz contains the native
PPC32 RadeonNI.kext and RadeonNIGA.plugin, reports and source manifest.
Move the archive to the Linux machine and extract it in a fresh directory:
  mkdir native-input
  tar -xzf /path/to/native-artifacts.tar.gz -C native-input

2. Cross-build Mesa GL drivers on Linux
--------------------------------------
Why not compile everything on the G5? Mesa 26.2.4 requires a modern
C/C++ toolchain and build utilities which Xcode 3.1.4 does not provide.

The two cross environments in the fork are NOT supplied. The PPC32
Leopard build requires the developer's Darwin 9 image, default
darwin-legacy-cross:local, NOT the Darwin 8 Dockerfile in the repo.
It expects these exact container paths:
  /opt/darwin-legacy-cross/bin/darwin-legacy-cross-env
  /opt/darwin-legacy-cross/ppc-darwin9-gcc14-objc/bin/powerpc-apple-darwin9-{gcc,g++}
  /opt/darwin-legacy-cross/linux-ppc-darwin9-xtools/bin/powerpc-apple-darwin9-{ar,strip,ranlib}
  /opt/darwin-legacy-cross/MacOSX-SDKs/SDK/MacOSX10.5.sdk
  /opt/darwin-legacy-cross/deps/libatomic-ppc/lib
You need the developer's image or an equivalent environment with these
paths, GCC 14 and compatible cctools/ld64, static GCC runtimes and libatomic.
The source archive does not contain a recipe for this exact image.

PPC64: a Linux-hosted powerpc64-apple-darwin9 GCC/G++ and cctools toolchain,
with ar, strip, ranlib and a lawfully obtained 10.5 SDK. The developer's
machine-specific paths (/mnt/chromium-ppc/... and /home/shay/...) are
not portable; the kit requires explicit paths. Obtain these from the
developer or provision an equivalent matching cross-toolchain.
The included Darwin 8 Dockerfile is not a substitute for either above.

Also required: Docker (accessible without sudo), Python 3, Meson (upstream
Darwin 8 Dockerfile pins 1.8.2; use a compatible version), Ninja, rsync,
patch, tar/xz, openssl, sha256sum, and the Mesa Python dependencies
(mako, pyyaml, packaging; also provision numpy/six if required). The PPC32
container must have these modules and native build tools bison/flex/ninja;
use a Python module directory accessible to both container and host.
Install dependencies yourself in your build environment if needed;
the kit never installs packages or downloads tools.

Download official mesa-26.2.4.tar.xz from https://archive.mesa3d.org/
(the upstream archive source). Supply its SHA256 independently verified
against trusted release metadata. Do not replace it with a different Mesa
version: the patches are version-specific. Expect several GB of disk and
minutes to hours of compiling. A clean source extraction is mandatory.

Example (replace paths and image name with those on your own machine):
  export RDN_DARWIN9_IMAGE=darwin-legacy-cross:local
  export RDN_PPC64_TOOLCHAIN=/absolute/path/to/ppc64-darwin/toolchain
  export RDN_PPC64_SDK=/absolute/path/to/MacOSX10.5.sdk
  export RDN_PYDEPS=/absolute/path/to/pydeps
  bash cross-build.sh /absolute/path/mesa-26.2.4.tar.xz VERIFIED_SHA256

If Python modules are only in your venv, RDN_PYDEPS may be that venv's
site-packages directory if compatible with the container Python version.
The upstream scripts run in a new disposable copy of the source and
apply the supplied patches in order; the container has networking off.
The kit requests all four Ninja targets per slice and invokes upstream
package-leopard-gld.py to validate each module and create a fat binary set.
It stores cross-work.*/universal (4 modules + manifest) and
cross-work.*/mesa-licenses. Logs are next to these directories.
If a patch or cross-toolchain check fails, stop and retain the logs.
No build has been run with the actual unavailable Darwin 9 environments.

3. Firmware (explicit acquisition on Linux)
------------------------------------------
Run the upstream, checksum-pinned firmware acquisition helper:
  bash source/scripts/fetch-firmware.sh
It checks local linux-firmware then tries kernel.org; it writes to
source/firmware only. It fetches three Turks files, optional Cayman SMC
and AMD license; the kit packages only the three Turks files and license.
Network access is required only if missing from the build host.
If the network or exact pinned checksums fail, get the correct firmware
and AMD license locally and use --firmware /path/to/firmware instead.
Do not substitute a different card's VBIOS or flash anything.

4. Assemble candidate (Linux, Python 3)
--------------------------------------
  python3 package.py \
    --native native-input/native-artifacts \
    --universal cross-work.XXXXXX/universal \
    --mesa-licenses cross-work.XXXXXX/mesa-licenses \
    --firmware source/firmware \
    --output RadeonNI-Leopard-Candidate.zip

Replace XXXXXX with your actual cross-work directory name.
The packager requires native source identity, kextlibs PASS and relocation
report; checks bundle and kext type, big endian PowerPC architecture,
GLD slice hashes/export sets, firmware pinned hashes, and declared Mach-O
dependency paths. It refuses modern LC_BUILD_VERSION, explicitly too-new
minimum OS metadata, external absolute/rpath dependencies and dynamic GCC
runtimes. It provides dependency/architecture reports and a manifest.
It cannot certify symbol ABI compatibility of userland libraries or that
kernel dependencies behave correctly on 10.6/10.7/10.8.5. The older native
plugin and kext may not contain deployment-target metadata.
The four independent bundles, matching names and identifiers, correspond
to the kext's IOGLBundleName selection. All are required in accelerated
mode. Upstream uninstall now also removes all four (in modified copy).
The packaged scripts preserve original validation and device/ROM checks.
No optional QE autostart helper, boot ROM patch, VBIOS, or OF installer is
included. Upstream installer retains nocoreimage default. No claim of
hardware Core Image or of complete Quartz Extreme.

5. Newer OS installer policy (for future testing only)
-----------------------------------------------------
installer/install.sh is a modified copy, with a unified diff alongside.
Normal Leopard requires proper markers; Tiger cannot use the Leopard
package. A Leopard package can additionally be considered on 10.6.x,
10.7.x or 10.8 through 10.8.5 only with --experimental-newer-os, retaining
PowerPC, package markers, firmware, local bundle and kextload -t -n
dependency checks. Other OSes remain rejected. No driver code is modified
to implement new ABI behavior. The existing upstream --check uses a
temporary kext in /tmp, validates dependencies without loading or
installing it, and then exits. That is the only suggested first action
AFTER a real candidate is built, on a backed-up test volume:
  sudo sh ./install.sh --check --accel --experimental-newer-os
For Leopard use --check --accel without the experimental flag.
Do not run these commands now: there is no built candidate yet.
The old installer cache handling has not been adapted or validated for
10.6–10.8.5. Read the upstream LEOPARD-ACCEL-README before any live tests.
Use a known-good separate boot disk and display, and keep existing
working RadeonNI binary copies. A passing dependency check is not an
acceleration benchmark or assurance that the system will boot.
An AGP/PCI bridged G4 or early G5 differs from the native PCIe G5;
PCI bridge behavior, bus mastering, address space and power delivery
may still prevent accelerated operation.

Validation performed in this workspace
--------------------------------------
- Exact input archive identified and source SHA256 manifest verified.
- Shell and Python syntax checks.
- Six original universal GLD packaging tests using synthetic Mach-O slices.
- Local kit tests for OS boundary, architecture, dependency rejection,
  four-target wrapper generation and syntax (synthetic; no GPU).
- Four upstream native Linux host model tests: device_families,
  family_framebuffer, gart_scratch and mem_range_compat passed.
- No Xcode, PPC Darwin cross image, PPC64 Darwin toolchain or 10.5 SDK
  is available here, so neither actual driver compilation nor hardware
  runtime tests were performed. No compiled binaries shipped in this kit.

For a first practical step, run native-build.command on the G5. If it fails,
send the terminal output or the native-work build files. If it succeeds,
the most difficult remaining prerequisite is getting the developer's
exact two cross-toolchain environments or a matching modern PPC Darwin
cross compiler. This toolkit does not pretend they are in the source ZIP.
