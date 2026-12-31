# 8PM Mario Strikers — Windows portable installation

This fork is an experimental source implementation of a relocatable Windows player setup. It does not distribute game files, keys, a built game, or protected assets. It retains upstream validation of the player-supplied files and the game-free host release requirements.

## Player workflow

1. Extract a complete, verified 8PM player release into a writable local folder. Do not run from inside a ZIP.
2. Open `StrikersSetup.exe` and select your own extracted ExeFS and RomFS for the supported update, following upstream instructions. Choose the installation destination: keep the extracted folder, or create/select a separate empty local directory. Setup copies and verifies the manifest-listed package before compiling in the destination. Nonempty folders, nested destinations and junctions are refused. If the copy is interrupted, choose a new empty folder; if compilation fails after copying, run setup directly in the destination to retry.
3. Setup uses the packaged, hash-verified compiler and embedded Python/wheels, verifies local runtime dependencies, and makes independent local copies of the selected inputs.
4. Start the selected destination's root `StrikersRecomp.exe`. The launcher derives all working locations from its executable, not a shortcut or the launch directory.
5. With setup and game closed, move/copy the **whole** folder to another writable local folder or drive, then run the root executable again. Do not move only the executable, or keep using an old desktop shortcut.

Keep `userdata/` (saves and controller settings), `strikers.ini`, `cache/`, `build/` (local inputs and generated binaries), `toolchain/`, and `installer/` with the root DLLs/executables. The startup lobby assigns up to eight controllers by button press, using distinct SDL instance IDs. The existing CPU compatibility check rebuilds for an older compatible processor when necessary, using the local toolchain and game inputs.

## Long paths

The fork setup and launcher declare Win32 long-path awareness. The 0.9.4 beta rebuilds the game-free host; its runtime paths use the launcher's short-path mapping. For local paths over 100 characters or with non-ASCII characters, setup and launcher allocate a temporary free DOS drive letter in the current Windows logon session. This keeps legacy compiler and archive helper paths short without changing global long-path settings, requiring admin rights, or saving a drive letter in the installation. Each process releases its own exact mapping when it exits normally. An abrupt termination may leave a session-local alias until sign-out. A free letter (D–Z) is required for this fallback. Network/UNC paths, paths Windows Explorer cannot extract or launch from, and filesystem component limits are not guaranteed.

## Dependencies

The complete player package must contain the pinned LLVM, embedded Python ZIP, wheel cache, app-local MSVC runtime and other runtime DLLs. Setup does not download build dependencies by default or install any system-wide packages. It writes a dependency check report under `installer/portable-check.json`. Integrity failures require restoring a verified full package.

64-bit supported Windows, a working Vulkan-capable GPU/driver, Windows media components (including the VP9 extension for videos), and sufficient local storage remain destination-PC prerequisites. Drivers and Windows codecs cannot be made portable by copying the game folder.

No remote update source is configured for this fork. The signed updater can still finish a local CPU compatibility rebuild; do not direct it at an upstream release channel. Existing upstream game-free release acceptance gates are unchanged.

## Validation status

Game-free checks: `python -m unittest discover -s tests -p test_portable_install.py`. With the MSVC developer command prompt, compile and run `cl /nologo /EHsc /std:c++17 /utf-8 tests\\portable_root_win32.cpp user32.lib`, then `portable_root_win32.exe` to exercise temporary drive allocation against a synthetic deep folder (no game files needed).

0.9.4 uses the original official upstream 0.3.0 dependency bundle and a newly source-verified downstream game-free host. Existing 0.9.3 installations may apply the update archive without recompiling game files. The Windows CI workflow gates the beta on native compilation, archive/manifest integrity, and native offline dependency checks from a deep path and after relocation. Full game compilation, save/controller preservation in gameplay, and older-CPU rebuild still require a user-supplied copy and separate testing. The upstream production acceptance gates are unchanged and are not represented as passed by this downstream beta.

Run `StrikersSetup.exe --portable-check` to bootstrap and validate the offline dependencies, verify the package manifest, and compile/link a synthetic fixture without selecting game files. The result is recorded in `installer/portable-check.log` and `installer/portable-check.json`.
