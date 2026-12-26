# Forza Horizon 2 · Switch 2 Homebrew Port

**FH2 Ounce 0.4.8** is ZaarourZ’s experimental Switch 2 port of the Xbox 360 version. It’s a fork of [FábioAP’s original recompilation](https://github.com/fabioap-cpu/Forza-Horizon-2-Recomp), with the ARM and native graphics work from [Gabrick75’s FH2 Recompiled](https://github.com/Gabrick75/fh2-recompiled/commit/7cf9ec7b70894ae5340c5217afd261921b732f8c).

[Download the SD ZIP](https://github.com/zaarourz321/Forza-Horizon-2-Recomp/releases/download/v0.4.8/FH2-Ounce-0.4.8-SD.zip) · [Release notes](https://github.com/zaarourz321/Forza-Horizon-2-Recomp/releases/tag/v0.4.8) · [Shader setup](SHADERS.md) · [Build from source](switch2/runtime/BUILD.md)

> **Settings shortcut · R + L + Minus (−)**
> Press all three together while paused. The stock Video menu has no entry for these settings.

## Performance on Switch 2

These are ZaarourZ’s gameplay observations with **frame generation off**.

| Power source | Native gameplay FPS |
| --- | ---: |
| Plugged in and charging | Around 45–50 |
| Unplugged, on battery | Around 30 |

These are approximate results from one setup. Track, traffic, graphics settings and power conditions can change the frame rate. The port does not set CPU or GPU clocks.

## Features

- Native Vulkan rendering with shader caching, faster command processing and 16-bit index handling.
- Multicore scheduling, a dedicated command recording option and separate battery limits.
- Live reflections with adjustable update frequency. Tune render resolution, dynamic resolution, anti-aliasing, motion blur, shadows, vegetation and draw distance.
- SGSR 1, FSR 1, CAS sharpening, variable refresh and camera controls.
- Optional ZeroFG 1.3 optical flow or FH2 depth interpolation. The detailed FPS display separates game frames from added frames.

## Installation

You need a Switch 2 with KaiHEN and hbmenu in full application mode, an SD card and your own **Xbox 360** copy of Forza Horizon 2. The tested edition has title ID `4D530AA4` and media ID `7C7779D1`.

1. Close the game. If you’re updating, back up `switch/FH2/user/` and `performance.ini`.
2. Extract **FH2-Ounce-0.4.8-SD.zip** to the SD root. It contains the NRO and notices. It leaves your settings, saves and shader cache in place.
3. On first install, copy the contents of your extracted disc into `switch/FH2/game/`. Keep the original folders intact. The NRO expects the three XEX files directly inside `game/`.
4. For native Vulkan and ZeroFG, place your own [generated shader library](https://github.com/zaarourz321/Forza-Horizon-2-Recomp/blob/v0.4.8/SHADERS.md) next to the NRO. Keep your existing working library if updating.
5. Launch **Forza Horizon 2 - Ounce** through hbmenu. Use full application mode for the memory allocation.

```text
sd:/switch/FH2/
├── FH2.nro
├── fh2_shaders.nfsp
└── game/
    ├── default.xex
    ├── SpeechFacade_default.xex
    ├── XMediaFacade_default.xex
    └── media/
        └── db/gamedb.slt
```

The tree shows required paths. Copy the **entire** media folder. The download contains no disc image, original XEX files, media, saves or shader pack. A missing or invalid shader library can cause a fallback to the slower Xenos renderer. Check `switch/FH2/boot.log` for `Starting native Vulkan`.

## Opening the settings panel

**Pause the game, then press R + L + Minus (−) together.** Use the shoulder buttons, not ZR and ZL. The port’s panel is separate from the in-game Video menu.

| Button | Action |
| --- | --- |
| L / R | Switch tabs |
| Up / Down | Select a setting |
| Left / Right | Change its value |
| A | Save |
| B | Back or cancel |
| X | Reset the selected option |
| Plus | Restore defaults after confirmation |
| Hold B for one second | Close without saving pending changes |

Settings are saved in `switch/FH2/performance.ini`. Fully close and relaunch FH2 when the panel requests a restart.

## Setting up ZeroFG

1. Open the panel with **R + L + Minus** and select **Performance**.
2. Set **Show FPS** to **Detailed**, then select **FG engine → ZeroFG 1.3**.
3. Choose **Frame generation → 2× 30 to 60** for a steady 30 FPS source. Try **2× 60 to 120** only with enough rendering headroom and a 120 Hz display. These are targets.
4. Press **A** to save and restart the game. For a native baseline, choose **Off**.

After driving for a while, check the latest `Interpolation` lines in `switch/FH2/boot.log` before the next launch. Repeated `engine=ZeroFG` entries with `added` above zero show that ZeroFG is contributing frames. `engine=FH2` identifies the built-in engine and `pending` means no engine has recorded an intermediate yet. The startup field `engineRequest` only records your selection.

Interpolation can introduce artifacts and latency. Extra frames do not increase the simulation rate. Combined FPS counts frames accepted by the presenter, which can differ from panel output.

## Known limitations

This build targets offline play. Xbox Live and some platform services are incomplete. If a problem occurs, copy `boot.log` and the newest files in `switch/FH2/logs/` before restarting. Include the game edition, power source, graphics settings and the steps that triggered the problem in your report.

## Credits

- **[FábioAP (fabioap-cpu)](https://github.com/fabioap-cpu/Forza-Horizon-2-Recomp)** and contributors created the original FH2 recompilation project this repository forks.
- **[Gabrick75](https://github.com/Gabrick75/fh2-recompiled)** and the FH2 Recompiled contributors provided the ARM runtime, native Vulkan renderer, shader tools, performance work and ZeroFG integration.
- **[ZaarourZ](https://github.com/zaarourz321)** developed the Switch 2 port, including the Ounce runtime integration, performance tuning, settings panel and FPS reporting.
- **[HDErick and the FH1 Switch 2 contributors](https://github.com/HDErick/fh1-nx2)** informed the shader upload, material caching and CPU scheduling work.
- **[Tom Clay and ReXGlue contributors](https://github.com/rexglue/rexglue-sdk)** provided the recompilation SDK. **[Ben Vanik and Xenia contributors](https://xenia.jp/)** laid the groundwork for Xbox 360 emulation.
- **[hy300leosquizz and the ZeroFG contributors](https://github.com/ZeroFGLabs/ZeroFG)** developed the optical flow engine. Qualcomm Innovation Center provided SGSR technology.
- Thanks to [madelrandel-blip](https://github.com/madelrandel-blip/NFSMW-Recompiled), [StevensND](https://github.com/StevensND/nfsmw-nx), [codepdbh](https://github.com/codepdbh/nfsmw-android), [victorgbd](https://github.com/victorgbd/NFSMW-Recompiled), and the XenosRecomp, libounce, OunceVK and KaiHEN communities.
- **Sumo Digital, Playground Games, Turn 10 Studios and Microsoft Studios** are credited for the original game and its Xbox 360 edition.

This is an unofficial community port. The game and its trademarks belong to their respective owners.

## Source and notices

The [original project README](UPSTREAM.md) describes the upstream Windows work. Switch 2 sources and build instructions are in [switch2](switch2/runtime/BUILD.md). The Switch 2 additions use [GPL v3](switch2/LICENSE). The SDK, original project and third-party components keep their respective licenses. See [third-party notices](switch2/THIRD_PARTY_NOTICES.md), [graphics credits](switch2/runtime/GraphicsNotices.txt) and the licenses in the release.
