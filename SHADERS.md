# Prepare the Vulkan shader library

Use your own extracted Xbox 360 disc. If you have a working `fh2_shaders.nfsp` from a previous FH2 Ounce install, keep it in `sd:/switch/FH2/`. Otherwise build it on a Linux PC using Gabrick75’s [pinned shader tools and prerequisites](https://github.com/Gabrick75/fh2-recompiled/blob/7cf9ec7b70894ae5340c5217afd261921b732f8c/TUTORIAL_SHADERS_EN.md). Follow sections 1–7. The PC build is needed to prepare the shader inputs. Skip the Android app and phone installation steps.

## From an extracted game folder

After installing the prerequisites in the guide, work in a new directory. The toolchain also needs Java and Android SDK command-line tools for the pinned SPIR-V utilities.

```sh
git clone https://github.com/Gabrick75/fh2-recompiled.git
cd fh2-recompiled
git checkout --detach 7cf9ec7b70894ae5340c5217afd261921b732f8c
python3 tools/fetch_thirdparty.py
mkdir -p assets/game_root
```

Copy your extracted disc into `assets/game_root/` with `default.xex` directly inside. Run the following in the same repository.

```sh
./build_pc.sh
tools/rodar_pc.sh --xex_despejar_imagem="$PWD/app/out/shaders_fh2_imagem"
```

Wait for the PC game to boot and close it. Then run the shader build.

```sh
tools/xenos/biblioteca.sh
```

Copy `app/out/shaders_fh2/fh2_shaders.nfsp` to **`sd:/switch/FH2/fh2_shaders.nfsp`**. Keep your generated library private. The exact size and shader count can vary with the input and compiler version. A fresh library from this workflow still needs testing on Switch 2.

## Check the renderer

Launch FH2 and open `switch/FH2/boot.log` after playing. Look for `Starting native Vulkan`. If the log says the library is missing, incomplete or invalid, check the name, location and build output. In the settings panel (**R + L + Minus**) check that **System → Renderer** is set to **Auto**, then restart. The fallback renderer can run more slowly and does not enable the port's ZeroFG controls.

[Back to installation](README.md#installation)
