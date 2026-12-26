# Building the Ounce port

Clone this fork and run the commands from its root. The corrected function boundaries are included in config_default.toml. Use an isolated build directory. Keep locally generated sources, object files, shader packs and full disc packages private. The public update contains the compiled runtime, instructions and notices. The build uses the standard libounce icon.

1. Run `switch2/generate.ps1` with the extracted disc directory and ReXGlue v0.10.0 to produce the local manifest. Existing users with fh2_local.toml can skip this.
2. Check out [Gabrick75/fh2-recompiled](https://github.com/Gabrick75/fh2-recompiled) at 7cf9ec7b70894ae5340c5217afd261921b732f8c. Run `python switch2/runtime/generate.py PATH_TO_ARM_REPO PATH_TO_REXGLUE_EXE` with Python 3.11 or newer. This uses the original game root in the manifest. It merges the ARM function declarations and writes new translations in switch2/build/full.
3. Use a clean ounce-devkit container with the FH2 project mounted read-only at /proj, the ARM repository read-only at /arm, writable output at /out and working directory /job. Use the development image with CMake, Ninja, Python 3, Git, curl and patch. Run `bash /proj/switch2/runtime/build.sh`. It retrieves the SDK dependency revisions, applies the local platform patch and kernel changes, and rebuilds all three images with devkitA64. The ELF, NRO and reports go to /out.
4. Run `python switch2/runtime/test_nro.py PATH_TO_FH2.NRO PATH_TO_GAMEDB.SLT` with Unicorn 2.1.4 and test.json next to the NRO. The test invokes guest functions from the packaged machine code. It does not emulate the Switch OS.
5. The optional local packager takes three arguments in order, the extracted game root, the extractor's JSON file mapping each relative path to [length,sha256], and the output folder. Run it once with those arguments to verify and stage the private game files. Repeat with the same arguments and `--nro PATH_TO_FH2.NRO` to add the executable and verify ZIP CRCs.

The NRO embeds the Xenos renderer and both facade modules. A non-stub entry in imports.tsv means a handler is registered. It is not a guarantee that every input and output is emulated. The Console dashboard, Xbox Live, Kinect and voice services in particular are incomplete.

## Guest RAM on Ounce

Version 0.3.2 uses a single contiguous area of application memory. The recompiled modules and the runtime must be built together. The guest code, kernel pointer helpers and graphics code share the offset calculation in `fh2_memory.h`. Guest permissions are tracked in software. Translated stores and raw vector accesses check page watches. Direct host writes through a pointer may miss invalidations. Explicit MMIO operations still use the runtime's MMIO callbacks. Games that rely on implicit memory faults may need additional work.

To run the Linux memory tests in /job after patching the SDK, use `r=/proj/switch2/runtime` and then `g++ -std=c++20 -pthread -O2 -D__SWITCH__ -Isdk/src/core -I"$r" "$r/direct_test.cpp" "$r/direct.cpp" -o direct_test && ./direct_test`. This needs at least 4.5 GiB of available RAM. The separate NRO tests exercise translated instructions with only the canonical locations mapped.

Use `python switch2/runtime/test_ram_nro.py PATH_TO_FH2.NRO` to test ARM64 boot allocation handling with simulated platform calls. Keep audit.json, imports.tsv and test.json beside the NRO. The update workflow below also needs the native shader library and its hash.

## Opening movie regression test

Run `python switch2/runtime/test_media_nro.py PATH_TO_FH2.NRO` after the audit. The test exercises XMedia's stream setup, the main executable's small heap allocator and both stream callbacks in the linked ARM64 code. It models the guest heap bins, thread state, locks, large buffer allocation and module lookup. It stops at the next player setup function. Movie decoding, audio and display still require a console test.

The main image keeps nonvolatile registers in locals and can spill them into PPCContext. XMedia and Speech keep their live registers in that context. Since 0.3.3, calls leaving either facade preserve r14 through r31. Rebuild both facade images when changing this boundary. The 0.3.2 allocator path through `824803A8` left r27 set to 1, causing the movie object dispatch at return PC `88055EB4` to call address zero.

## First drive

`loading.py` adapts the ARM project's tile and reflection code in the private build tree. It also stages the Ounce ring wait, virtual memory copy helpers, file position fix and load counters. The shader, read-ahead and renderer defaults in `main.cpp` apply when the corresponding settings are still at their compiled defaults.

Run `python switch2/runtime/test_loading_nro.py PATH_TO_FH2.NRO` after the audit. This invokes the linked ARM64 wrappers and models the underlying game functions, the single-pass setting and the platform wait. It checks rectangle merging, table restoration, clear bounds, memory copies and wait conditions. Actual driver compilation, frame timing and track streaming require hardware verification.

### Controller diagram and effects worker

In the 0.3.6 trace the render thread waited at `8247DAE4` for event `F80019F0`. Its last producer was at `82E97390`. The producer's worker used 96% CPU with no new waits, while the stream queues were empty. The event handle is specific to that run.

The effects job at `82E97350` calls `82E971A0`, whose context register r30 identifies the owner of the effect list. The culling routine at `82E8FEA0` passes local r24 through r31 to `824153F8` via the context. With an identity transform the original translation left the current child in r30. The iterator then compared the end node against a pointer read from the wrong object. The worker kept visiting the end node and never signaled the renderer.

`guest_abi.py` protects the generated temporary register transfers during the private guest build. It restores the outer context after copying helper results back to the local variables. Changes to that pass require rebuilding the guest objects and relinking the NRO. Run `python3 /proj/switch2/runtime/test_guest_abi.py gen/default` from the container build directory to check the generated call sites.

Run `python switch2/runtime/test_effect_job_nro.py PATH_TO_FH2.NRO --stress` with the adjacent audit files. Add `--archive PATH_TO_APP.ZIP` to exercise the binary read directly from the install package. The test drives the ARM64 scheduling call, worker, particle calculations, list iterator, event signal and render wait. It uses synthetic effects, a material callback, modeled kernel calls and a simulated work queue. It does not run the whole game. The optional negative control uses the 0.3.6 NRO with `--expect-stall` and a file named `job.sym` beside the old NRO containing the additional addresses from `aarch64-none-elf-nm --defined-only` on that build's ELF.

On the console, check that the controller diagram clears and verify input on the first drive. The `Effects complete` and `renderReturned` counters track the two sides of the handoff. A difference of one can occur while processing a frame. Look for a persistent gap together with a flat present count.

## Reproducing the 0.4.8 build

The container build runs `native.py` before compiling the SDK. It adapts the renderer from the pinned source and updates both Vulkan presenter files in the staged SDK. Apply the same step to a private host test tree with `native.py --host --sources PATH_TO_ARM_APP_SRC`. Rebuild the SDK and the app after changing the presenter header. Use the same compiler headers for all three translated images. The guest compiler uses O2, and the native renderer uses O3. Floating-point contraction stays off.

`merge.py` links the facade objects and `layout.py` clusters translated routines in `guest/drive.o`. The latter reads the 2,307 entries in `drive_order.txt` and verifies the complete global symbol and size list. No profiling is required to rebuild. To compare two links, use `python3 "$r/layout.py" --compare old.elf new.elf` with devkitA64 on PATH. The reported page counts describe address layout. Measure runtime performance on the device.

The native shader file is a separate input. Follow [shader preparation](../../SHADERS.md) or keep your working local library beside the executable. The library for this disc is 78,725,980 bytes with SHA-256 `c9ceca0c0f242c0eae23bf226d569276775e6165cab01b7ea2a126b32973dd21`. The packaged plan contains 331 portable pipeline descriptions. `pipeline_plan.py` can merge traces with `--include`. Its input parser skips device-specific binary cache data. Keep compiled Vulkan caches on the device that created them.

### Container checks

Run in /job after building. Mount the extracted source read-only at /game for the disc checks. Set `stage` to the audited output folder. The optional shader validator uses spirv-val.

```bash
set -eu
r=/proj/switch2/runtime
stage=/out
python3 "$r/test_guest_abi.py" gen/default
python3 -B "$r/test_live.py" "$stage/fh2_shaders.nfsp" /tmp/fh2-layout --sanitize
python3 -B "$r/test_formats.py" "$stage/fh2_shaders.nfsp" --sanitize
python3 "$r/test_world.py" /game
python3 "$r/test_achievement.py" /arm
for test in batches raster pm4 cache textures present ib; do
    python3 "$r/test_$test.py"
done
for test in perf draw waits record gamma progress; do
    g++ -std=gnu++23 -O3 -pthread -I"$r" -idirafter /opt/devkitpro/portlibs/switch2/include "$r/test_$test.cpp" -o "test_$test"
    "./test_$test"
done
bash "$r/test_arm_batch.sh" "$stage"
(cd "$stage" && sha256sum fh2_shaders.nfsp > fh2_shaders.sha256)
python3 "$r/check_release.py" "$stage" --spirv
```

For address and thread checking, run `SAN=address,undefined python3 "$r/test_cache.py"` and `SAN=thread python3 "$r/test_cache.py"` separately. The optional `bash "$r/test_shaders.sh"` exercises the fallback Xenos translator on the loose disc shaders. It does not generate the native library.

### ARM64 tests and packaging

With Unicorn installed on the test host, keep the audit, symbol files and probes alongside the NRO. Adapt paths to the host filesystem. From the runtime folder, use the following commands after the earlier startup, RAM, stream and loading tests.

```bash
set -eu
stage=/out
dest=/packages
python3 test_arm_batch.py "$stage"
for test in contact gamma hot fps; do
    python3 "test_${test}_nro.py" "$stage/FH2.nro"
done
python3 package.py --update "$stage/FH2.nro" "$dest"
cp "$stage/FH2.nro" "$dest/FH2-Ounce-0.4.8.nro"
python3 check_release.py "$stage" --out "$dest"
python3 test_fps_nro.py "$stage/FH2.nro" "$dest/FH2-Ounce-0.4.8-Performance-SD.zip"
for kind in App Performance-SD; do
    python3 test_effect_job_nro.py "$stage/FH2.nro" --stress --archive "$dest/FH2-Ounce-0.4.8-$kind.zip"
done
```

The SD update contains only the NRO and shader library. The App ZIP contains only the executable. Neither replaces the user's settings. Defaults include `renderer=auto`, `recording=auto`, `preset=original`, `frame_generation=off` and `fps=on`. For the render queue test, stage `native.py` and run the following from the build work directory.

```sh
g++ -std=c++20 -O3 -Wall -Wextra -Werror -pthread -Iapp/src "$r/test_idle.cpp" -o /tmp/test_idle && timeout 40 /tmp/test_idle
```

### Performance measurements

Compare the same route, camera and weather with a warm shader cache. In boot.log the game rate counts attempted swaps. The accepted rate counts distinct game sequence IDs reaching successful or suboptimal queue presents. Repeated host paints of a frame do not increase this count. The HUD uses the accepted rate over a window of at least one second. Pacing records p50, p95, p99 and the share of frame intervals within 17 ms. A PC run and simulated ARM64 tests cannot establish performance on a Switch 2.
