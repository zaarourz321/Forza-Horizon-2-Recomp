set(REXGLUE_SHARE_DIR "${CMAKE_SOURCE_DIR}/sdk/src/ui")
set(FH2_NATIVE
  app/src/fh2_nativo_ganchos.cpp
  app/src/fh2_nativo_enlaces.cpp
  app/src/nativo/nfsmw_ajustes_graficos.cpp
  app/src/nativo/nfsmw_espera_anillo.cpp
  app/src/nativo/nfsmw_nativo_captura.cpp
  app/src/nativo/nfsmw_nativo_destinos.cpp
  app/src/nativo/nfsmw_nativo_dibujos.cpp
  app/src/nativo/nfsmw_nativo_ganchos.cpp
  app/src/nativo/nfsmw_nativo_shaders.cpp
  app/src/nativo/nfsmw_nativo_sistema.cpp
  app/src/nativo/nfsmw_nativo_texturas_pool.cpp
  app/src/nativo/nfsmw_shader_library.cpp)
set_source_files_properties(${FH2_NATIVE} PROPERTIES COMPILE_OPTIONS "-O3;-fno-math-errno")
add_executable(FH2 main.cpp stream.cpp generated/default/module_registry.cpp app/src/fh2_correcoes.cpp
  app/src/fh2_mundo.cpp
  app/src/fh2_passos.cpp
  ${FH2_NATIVE}
  guest/drive.o guest/Speech.o guest/XMedia.o)
target_compile_options(FH2 PRIVATE -fno-strict-aliasing -ffp-contract=off -fno-char8_t -g0)
target_compile_definitions(FH2 PRIVATE SPDLOG_NO_TZ_OFFSET FH2_RECOMP=1)
target_include_directories(FH2 PRIVATE app/src/nativo sdk/thirdparty/xxHash sdk/src/ui/shaders)
target_include_directories(FH2 SYSTEM BEFORE PRIVATE sdk/switch_compat)
set_property(TARGET rexglue_switch_startup PROPERTY INTERFACE_LINK_OPTIONS "")
target_link_options(FH2 PRIVATE LINKER:-Map=FH2.map LINKER:--undefined=kFH2Notices)
rexglue_switch_configure_target(FH2 GPU_PLUGINS xenos)
rexglue_switch_add_nro(FH2 NAME "Forza Horizon 2 - Ounce" AUTHOR "FH2 Recomp / ReXGlue / ZaarourZ" VERSION "0.4.8" ICON "/opt/devkitpro/libounce/default_icon.jpg")
