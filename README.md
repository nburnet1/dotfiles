# Dotfiles

My macOS configuration for a tiling window manager setup with a custom status bar.

## Components

- **AeroSpace BSP** - Pinned AeroSpace build with automatic binary-space tiling
- **Sketchybar** - Custom status bar
- **Themes** - One-command desktop, editor, and browser styling
- **Finder** - Native, selection-aware Quick Actions

## Features

### Keyboard

Right Command is remapped to **F18** using macOS `hidutil`; Left Command is
unchanged. `bin/install-key-remap` applies the mapping and installs a login
LaunchAgent. No Karabiner installation is needed. The agent owns
`UserKeyMapping`; merge any additional HID mappings into its plist.

### Sketchybar
- Front app with native icon
- AeroSpace workspace integration with app icons
- System stats: CPU, RAM, network throughput/status, battery, and volume
- Media player widget
- Six switchable palettes, from Aqua-era glass to retro display themes

### AeroSpace
- Workspaces 1-9 and A-Z
- Sketchybar event integration for workspace changes

### Finder Quick Actions

The installer adds five native actions to Finder without replacing other
Services:

- **Copy Path** — copies one path, or newline-separated paths for a selection.
- **Copy SHA-256** — copies a bare hash for one file or a checksum list for
  multiple files.
- **New File Here…** — creates a named file in the selected folder (or beside a
  selected file) and never overwrites an existing item.
- **Open in iTerm Here** — opens selected folders, or the parent folders of
  selected files.
- **Open in VSCodium** — opens the selection in the current editor window.

The workflows live in `~/Library/Services` with `Dotfiles -` bundle names. The
installer also enables their Finder presentation modes without changing other
Service preferences. The three Claude workflows and all other existing Services
are preserved. Right-click a selected file or folder and look under **Quick
Actions**. If the menu does not refresh immediately, relaunch Finder:

```bash
killall Finder
```

To reinstall only these actions after an update:

```bash
bin/install-finder-quick-actions
```

## Dependencies

```bash
brew install sketchybar
brew install bash # Bash 5+ for the pinned AeroSpace build
brew install --cask font-fira-code-nerd-font
npm install --global @vscode/vsce # packages the local VSCodium themes once
```

AeroSpace BSP is built by `install.sh` from a pinned upstream commit plus the
vendored patch in `.config/aerospace/bsp/`. A full Xcode installation is required
on a new machine; no paid Apple Developer membership is needed. The installer
reuses an existing matching local build. See
[BSP setup and rollback](.config/aerospace/BSP.md).

Install [sketchybar-app-font](https://github.com/kvndrsslr/sketchybar-app-font) for workspace app icons:
```bash
git clone https://github.com/kvndrsslr/sketchybar-app-font.git
cd sketchybar-app-font
pnpm install && pnpm run build:install
```

## Installation

```bash
git clone https://github.com/nburnet1/dotfiles ~/dotfiles
cd ~/dotfiles
chmod +x install.sh
./install.sh
```

## Themes

### Persistent iTerm2 profiles

The installer creates six **Dotfiles — …** profiles and **Dotfiles — Current
Theme** in iTerm2's DynamicProfiles directory. The current-theme profile follows
`theme` changes and survives new tabs and restarts. All profiles inherit your
existing default profile's font, shell, and keyboard settings; only colors are
overridden. Existing profiles are not replaced.

The installer sets **Dotfiles — Current Theme** as the default for new windows
and tabs. To do this separately, run
`python3 bin/sync-iterm-profiles --make-default`. If iTerm2 is already running,
it may need a restart to pick up the default-profile preference. You can also
select that profile in **Settings → Profiles → Other Actions → Set as Default**
to apply the choice immediately without restarting.
Existing sessions still receive the current-session color update when `theme`
is run inside iTerm2.

To install or refresh just these profiles:

```bash
python3 bin/sync-iterm-profiles
```

The `theme` command switches the wallpaper, SketchyBar palette and shape,
current iTerm session, Neovim colors, VSCodium theme, and Zen browser chrome
as one preset:

```bash
theme list
theme snow-leopard  # aliases: snow, aqua, osx, 10.6
theme hyper90       # aliases: 90s, htmx, retro
theme vfd90         # aliases: vfd, phosphor
theme amber80       # alias: amber
theme bulwer        # aliases: painting, art
theme dark-modern   # aliases: modern, vscode
theme next          # cycle all six
```

- **Dark Modern** — Microsoft's charcoal UI and blue accents with the misty
  pine wallpaper.
- **Snow Leopard Dark** — nocturnal Aqua glass, compact Lucida Grande labels,
  cobalt controls, and a five-tone trace of Apple's Snow Leopard photograph.
- **Hyper 90** — early-web black, square chrome, HTMX-inspired blue, and a
  pixel/dithered network landscape.
- **VFD 90** — matte blue-black panel, cyan/green phosphor, and segmented
  mid-80s instrumentation.
- **Amber 80** — the same hard-edged receiver/display language in classic
  amber phosphor.
- **Dark Bulwer** — the original painting setup: warm gallery blacks, golden
  ochre, and coastal teal.

Snow Leopard Dark uses compact Aqua-style rounding in SketchyBar and
theme-controlled Zen chrome. The other presets stay hard-edged. Native macOS
and VSCodium window corners are not exposed to color themes and remain
system-controlled.

Neovim updates when it regains focus (or with `:ThemeRefresh`). SketchyBar and
VSCodium update immediately. Fully quit and reopen Zen after switching because
Firefox chrome stylesheets are only loaded at startup.

The preference is stored outside the repository at
`~/.local/state/dotfiles/theme`, so switching does not dirty the checkout.

### VSCodium and Zen

Dark Modern uses VSCodium's built-in theme. The first switch to Snow Leopard
Dark, Hyper 90, VFD 90, Amber 80, or Dark Bulwer packages and installs the
local theme extension in `.config/vscodium/dotfiles-themes`; the rest of
VSCodium's settings are preserved.

Zen uses `.config/zen/userChrome.css` for matching browser chrome. The active
release profile links `chrome/userChrome.css` to this file; its `user.js`
enables custom stylesheets. Existing mods, workspaces, and website styles are
unchanged. This profile setup is not automated by `install.sh`.

### Wallpaper

The theme wallpapers are 3840×2160:

- `dark-modern-misty-pines.png` — vectorized pine forest; editable source and
  attribution are beside it.
- `snow-leopard-dark-traced-clean.png` — Apple's Snow Leopard photograph, cropped,
  smoothed, reduced to five dark theme colors, and traced to editable SVG.
  Source and process notes are beside it.
- `hyper90-wallpaper.png` — dark pixel terrain and HTML geometry.
- `vfd90-wallpaper.png` — segmented phosphor landscape and analyzer traces.
- `amber80-wallpaper.png` — matte amber sibling of the VFD display.
- `bulwer-landscape-dark4.jpg` — darkened James Bulwer painting used by the
  `bulwer`/`painting` preset.

The original light Bulwer painting is also retained. Upstream Dos Moos licensing
is included in `wallpapers/dos-moos-LICENSE.txt`.

## Credits

- [FelixKratz/SketchyBar](https://github.com/FelixKratz/SketchyBar) - Status bar
- [FelixKratz/dotfiles](https://github.com/FelixKratz/dotfiles) - Sketchybar config inspiration
- [nikitabobko/AeroSpace](https://github.com/nikitabobko/AeroSpace) - Window manager
- [kvndrsslr/sketchybar-app-font](https://github.com/kvndrsslr/sketchybar-app-font) - App icon font
- [htmx.org](https://htmx.org/) - Hyper 90 blue and dark-site palette inspiration
- [HANCORE-linux/omarchy-dos-moos-theme](https://github.com/HANCORE-linux/omarchy-dos-moos-theme) - Dos Moos palette, Neovim theme configuration, and BG3 wallpaper
- [bjarneo/aether.nvim](https://github.com/bjarneo/aether.nvim) - Neovim colorscheme
- [mattbbia/bulwer-omarchy](https://github.com/mattbbia/bulwer-omarchy) - Previous Bulwer theme inspiration
