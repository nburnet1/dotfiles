# Local BSP build

This config uses `enable-normalization-bsp-shape`, which is not supported by
stock AeroSpace 0.21.3-Beta.

- Source: `~/Programs/AeroSpace-bsp-local`, branch `local/bsp-0.21.3`
- Upstream base: `d56e1637c3a1ed660d0cadd7534e94fb3218d1c3`
- Cherry-picked feature: `pszypowicz/AeroSpace` commit `f73b458f`
- Cherry-picked documentation: `e59e3901`
- Local version: `0.21.3-local-bsp`
- App: `~/Applications/AeroSpace-BSP.app`
- Matching CLI: `~/.local/bin/aerospace-bsp`
- Original Homebrew app: `/Applications/AeroSpace.app` (kept intact)

## Installation and startup

`install.sh` calls `bin/install-aerospace-bsp` before linking the config.
The patch (including its tests and documentation) is shipped in `bsp/bsp.patch`,
with the upstream MIT license. The installer pins both the upstream commit and
patch checksum; it does not pull a moving fork branch.

On a new machine, install full Xcode, finish its setup, and install Bash 5+
(`brew install bash`). The installer fetches source, applies the patch, runs
the full Swift test suite, and builds/signs the app and CLI locally. This is a
source distribution: app binaries and the Xcode toolchain are not stored in Git.
It installs the app under `~/Applications`, leaving any Homebrew app intact.

```bash
~/dotfiles/bin/install-aerospace-bsp
~/dotfiles/bin/start-aerospace-bsp
~/.local/bin/aerospace-bsp --version
```

The start script opens the exact bundle path and refuses to launch alongside
another AeroSpace. `start-at-login = true` registers the running BSP bundle
with macOS; a separate LaunchAgent would duplicate that startup mechanism, so
none is installed. The current login item should point at
`~/Applications/AeroSpace-BSP.app`, not `/Applications/AeroSpace.app`.

`~/.local/bin/aerospace` links to the matching CLI. AeroSpace callbacks and the
SketchyBar workspace plugin explicitly prefer that directory. Interactive
shells that put Homebrew first can use `aerospace-bsp`, or prepend
`~/.local/bin` to PATH. The Homebrew CLI is not overwritten.

All 395 Swift tests, including 13 BSP tests, passed with Xcode 27.2.
The local app is ad-hoc signed, not notarized. Grant it Accessibility access
under System Settings → Privacy & Security → Accessibility when prompted.
Only one AeroSpace app should run at a time.

The BSP normalizer splits the most recently focused slot automatically.
For three sequential windows with focus following the newest window, this
produces one window on the left and two stacked on the right.

## Return to stock

Quit the local AeroSpace app. Remove `enable-normalization-bsp-shape = true`
from `aerospace.toml`, then open `/Applications/AeroSpace.app`. Select the stock
app as the login item if necessary. Do not start stock with the BSP key present.

A pre-switch config and window/workspace list were saved under
`~/.local/state/dotfiles/aerospace-bsp/`.

## Updates

This patch is not included in Homebrew updates. Updating or launching the
Homebrew app does not update the local BSP app. Rebase/cherry-pick and rerun
tests before replacing the local build.

To force a rebuild, quit AeroSpace first and run
`~/dotfiles/bin/install-aerospace-bsp --rebuild`, then the start script.
Existing app bundles are backed up before replacement. The installer leaves
the source/build directory under `~/.cache/dotfiles/aerospace-bsp/` for inspection.
`DEVELOPER_DIR` may override the Xcode path.
