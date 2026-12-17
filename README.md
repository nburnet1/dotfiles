# Dotfiles

My macOS configuration for a tiling window manager setup with a custom status bar.

**Shortcuts:** [IntelliJ + IdeaVim](#intellij-idea--ideavim) · [Windows and workspaces](#windows-and-workspaces) ·
[Layouts](#layouts) · [Wings](#wings-on-the-lg) · [Service mode](#service-mode) ·
[Wing widths and restart](#local-rift-build-and-wing-widths)

## Components

- **Rift** - Native binary-space tiling with global workspaces
- **Sketchybar** - Custom status bar
- **Sol** - Launcher with window management disabled in favor of Rift
- **Themes** - One-command desktop, editor, and browser styling
- **Finder** - Native, selection-aware Quick Actions

## Features

### Keyboard

Right Command is remapped to **F18** using macOS `hidutil`; Left Command is
unchanged. `bin/install-key-remap` applies the mapping and installs a login
LaunchAgent. No Karabiner installation is needed. The agent owns
`UserKeyMapping`; merge any additional HID mappings into its plist.

### Markdown in LazyVim

Markdown uses English spell checking without sentence-capitalization or
`markdownlint` style warnings. In normal mode, use `]s` / `[s` to jump
between misspellings, then `z=` to pick a correction with Return. Use `zg`
to add a word to your dictionary or `zG` to accept it for this session.
`Space u s` toggles spelling.

### IntelliJ IDEA + IdeaVim

Install **VSCode Keymap** and **IdeaVim** in IntelliJ's Plugins settings.
After first launch, quit IntelliJ and run `bin/link-intellij` (also run by
`install.sh`). It selects **VSCode OSX** in the newest IntelliJ IDEA profile,
links [`.ideavimrc`](.ideavimrc), and backs up files it replaces. Run it again
after a major IDE upgrade. To reload Vim settings in the editor, use
`:source ~/.ideavimrc`.

| Shortcut | Action |
|---|---|
| `⌘ P` | Go to file |
| `⌘ ⇧ P` | Find action |
| `⌘ D` | Select next occurrence |
| `⌃ D` | Scroll down half a page in Vim normal mode |
| `` ⌃ ` `` | Toggle terminal |
| `gcc` | Toggle line comment in normal mode |

#### Shared LazyVim and IdeaVim shortcuts

Press `Esc` in an editor, then tap `Space` and the following keys in sequence.
For example, `Space f f` opens file search. Hold `Ctrl` for editor splits
and `Option` for Rift windows. Command shortcuts use the VSCode OSX keymap.

| Keys | Action |
|---|---|
| `Space e` or `Space f e` | Toggle project explorer |
| `Ctrl h` / `j` / `k` / `l` | Focus left / down / up / right editor split |
| `Space \|` / `Space -` | Split vertically / horizontally |
| `Space w d` / `Space w m` | Remove split / toggle maximized editor |
| `H` / `L` or `[b` / `]b` | Previous / next buffer or editor tab |
| `Space b b` / `Space b d` / `Space b o` | Alternate file / close current / close others |
| `Space ,` | List buffers (IntelliJ shows recent files) |
| `Space m j` / `Space m k` | Move line or visual selection down / up |
| `<` / `>` | Indent left / right and keep visual selection |
| `Space Space` or `Space f f` / `Space f r` | Find file / recent files |
| `Space /` or `Space s g` / `Space s r` | Search project / replace in project |
| `Space s s` / `Space s C` | Document symbols / commands (capital C) |
| `gd` / `gI` / `gr` / `K` | Declaration / implementation / usages / documentation |
| `Space c a` / `Space c r` / `Space c f` | Code actions / rename / format (also visual selection) |
| `[d` / `]d` / `Space x x` or `Space s d` | Previous diagnostic / next diagnostic / diagnostics list |
| `Space f t` | Open terminal from editor |
| `Space g g` / `Space g b` | Version control / blame |

**IntelliJ only:** `Space i e` reveals the current file, `Space i r` runs the
selected configuration, `Space i d` opens Debug, `Space d b` toggles a
breakpoint, `Space d c` resumes, and `Space g c` opens Commit.

**Inside either explorer:** `j`/`k` move, `l` opens, `h` collapses, `a` adds a
file, `r` renames, `y`/`p` copy/paste, `d` deletes, and `u` refreshes.
In IntelliJ, `s`/`i` open vertical/horizontal splits, `N` creates a
directory, `gp` jumps to the parent, and `q` closes the tree. If moving
opens files automatically, turn off **Open Files with Single Click** in Project.

**Shortcut conflicts:** In normal mode, `Space i h/j/k/l` access the IntelliJ
actions displaced by split navigation: type hierarchy, join lines, delete to
line end, and center editor. In insert mode those `Ctrl` shortcuts stay with
IntelliJ. `gI` uses a capital I so `gi` still resumes inserting. The mappings
apply to editors and the Project tree, not every dialog or tool window.

### Sol

Search for **Rift Shortcuts** in Sol's main search (it's a Custom item, not
a detected script) and press Return to see the keyboard
cheat sheet. Press Return or Escape to dismiss it.

Quit Sol before running `bin/link-sol`, then reopen it. Sol rewrites
`~/.config/sol/config.json` while running, replacing symlinks. The installer
backs up changed settings and copies the [tracked config](.config/sol/config.json)
into place. Run it again after pulling updates. Clipboard history, runtime
state, and scripts stay local.

### Sketchybar
- Front app with native icon
- Clickable Rift workspaces with app icons
- SketchyBar follows the macOS main display. Only an external main display
  needs 30 points of extra space; the MacBook uses its notch area. Allow
  five seconds after changing the main display or reconnecting a monitor.
- System stats: CPU, RAM, network throughput/status, battery, and volume
- Media player widget
- Six switchable palettes, from Aqua-era glass to retro display themes

### Rift

**⌥ = Option (Alt)** · **⇧ = Shift** · **↩ = Return**. For navigation,
hold Option to focus; add Shift to move. [Full keymap](.config/rift/config.toml)

#### Windows and workspaces

| Shortcut | Action |
|---|---|
| `⌃ ⌥ M` · MX Master 3S thumb click | Open Rift's Niri-style overview. Click a window or press Return to select; Esc cancels. |
| `⌥ H` · `⌥ J` · `⌥ K` · `⌥ L` | Focus left · down · up · right |
| `⌥ ⇧ H` · `⌥ ⇧ J` · `⌥ ⇧ K` · `⌥ ⇧ L` | Move the focused window left · down · up · right |
| `⌥ -` · `⌥ =` | Shrink · grow the focused tile |
| `⌥ ⇧ Space` | Float or retile **only the focused window** |
| `⌥ ↩` | Open a new Ghostty window on the current workspace |
| `⌥` + workspace key | Switch to a workspace |
| `⌥ ⇧` + workspace key | Move the focused window there and follow it |
| `⌥ Tab` | Return to the previous workspace |
| `⌥ ⇧ Tab` | Move the entire workspace to the display on the right, wrapping around |

Workspace keys: `1–9` and `A–Z` except `H J K L`. You can also click a
workspace in SketchyBar.

**Thumb click:** In Logi Options+ → MX Master 3S → Buttons, select the
thumb-rest button. Choose **Keyboard shortcut** and record **Control + Option + M**.
If Rift intercepts the keystroke, temporarily comment out the `Alt + Ctrl + M`
binding in `.config/rift/config.toml`, record it in Options+, then uncomment it.
The **Mission Control** action opens Apple's overview instead. To keep directional
gestures, use **Gestures → Custom** and assign the shortcut to **Click**.
Rift's overview hides empty
workspaces. After first enabling it, restart with `~/dotfiles/bin/start-rift-wings`.

**Where did my app go?** New windows follow these workspace rules:

| Key | App | Key | App |
|---|---|---|---|
| `1` | Herdr | `2` | Kasm Workspaces |
| `3` | Teams | `A` | ChatGPT |
| `D` | iTerm2 with `nb` in the title | `E` | Outlook |
| `F` | Finder | `Q` | 1Password |
| `R` | System Settings | `S` | VSCodium |
| `T` | Other iTerm2 windows | `V` | Excel |
| `W` | Zen Browser | | |

#### Layouts

Look just left of **NET** in SketchyBar for the focused workspace's layout.
Choosing a layout below exits wing mode on that workspace.

| Shortcut | Indicator | How windows arrange |
|---|---|---|
| `⌥ /` | `BSP` | Split the available area into tiles |
| `⌥ ,` | `STACK` | Overlap windows like an accordion |
| `⌥ .` | `SCROLL` | Scroll horizontally through columns |
| `⌥ Space` | `FLOAT` | Float the entire current workspace. Choose a tiling layout such as `⌥ /` to retile. |
| `⌥ \` | `MASTER` | Keep a large main pane on the left; new windows stack on the right |
| `⌥ ⇧ ↩` | `MASTER` | Promote the focused window to the main pane |

#### Wings on the LG

```text
┌────────────┬────────────────────────┬────────────┐
│ Left wing  │     Center layout      │ Right wing │
│    512     │          1536          │    512     │
└────────────┴────────────────────────┴────────────┘
```

| Shortcut | Action |
|---|---|
| `⌥ 0` | Toggle wings for this workspace. Turning them off returns wing tiles to the regular layout. |
| `⌥ ⇧ [` | Tile the focused window in the left wing |
| `⌥ ⇧ ]` | Tile the focused window in the right wing |
| Repeat the same bracket shortcut | Return that window to the center |
| Use the opposite bracket shortcut | Move that window to the other wing |

The bracket shortcuts enable wings automatically. Windows on the same side
share the column vertically. `WING BSP` means the center still uses BSP.
Each workspace remembers its wing setting across monitor reconnects.

**Example: terminal beside VSCodium.** On the LG, focus the terminal, press
`⌥ ⇧ S` to move it to the editor workspace, then `⌥ ⇧ ]` to tile it on the
right. Repeat `⌥ ⇧ ]` to bring it back into the center.

#### Service mode

Press `⌥ ⇧ ;`, release the keys, then choose one action. Each returns to normal mode.

| Next key | Action |
|---|---|
| `Esc` | Reload the Rift configuration |
| `R` | Balance the tiles |
| `F` | Toggle floating for the focused window |
| `⌥ ⇧ H` · `⌥ ⇧ J` · `⌥ ⇧ K` · `⌥ ⇧ L` | Join with the window to the left · below · above · right |

For Sidecar, run `rift-cli query displays` with the iPad connected and replace
`Sidecar` in [config.toml](.config/rift/config.toml) with its exact display name.

#### Local Rift build and wing widths

`bin/install-rift-wings` builds the pinned Rift 0.9.1 source with the local
`.config/rift/workspace-gaps.patch`. Rift resolves margins by display UUID
and destination workspace name before calculating window positions. SketchyBar
publishes the whole set on startup, display changes and wing edits. Switching
workspaces no longer needs a second resize command.

Edit `.config/rift/wings.json` in this checkout. For example:

```json
{
  "left": 512,
  "right": 512,
  "workspaces": {
    "S": { "left": 400, "right": 320 },
    "1": { "right": 480 }
  }
}
```

Widths are non-negative integer points. Overrides inherit omitted sides.
Keep the total smaller than the LG's width. Use Option + 0 to enable wings
on a workspace. Changes resize wing tiles within five seconds. Editing widths
doesn't require a rebuild. For a window floated by the older build, use its
wing shortcut once to convert it to a managed tile.

Start or restart with `bin/start-rift-wings`. A plain Homebrew `rift service
restart` selects the stock executable again. To switch back intentionally,
run `"$(brew --prefix)/bin/rift" service restart` with Homebrew first on PATH.
Stock Rift uses display-wide fallback margins, so switches may resize twice.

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
brew install sketchybar jq rust acsandmann/tap/rift
brew install --cask font-fira-code-nerd-font
npm install --global @vscode/vsce # packages the local VSCodium themes once
```

Enable **System Settings → Desktop & Dock → Mission Control → Displays have
separate Spaces**. Log out and back in if you changed it. When migrating,
reload the AeroSpace config to disable its login item, then quit AeroSpace.
The installer links `~/.config/rift/config.toml` and starts the locally built
service. Grant `~/Applications/Rift Wings.app` **Privacy & Security →
Accessibility** access, then run `bin/start-rift-wings`. Verify the local
build with `rift-cli execute config get | jq '.settings.layout.gaps.workspace_outer'`.
The Homebrew package supplies the compatible `rift-cli` and fallback app.

For rollback, run `rift service stop` and `rift service uninstall`, then
`bin/start-aerospace-bsp` and `sketchybar --reload` on an existing BSP install.
Restore `start-at-login = true` in the AeroSpace config for persistent rollback.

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
- [acsandmann/rift](https://github.com/acsandmann/rift) - Window manager
- [nikitabobko/AeroSpace](https://github.com/nikitabobko/AeroSpace) - Previous window manager
- [kvndrsslr/sketchybar-app-font](https://github.com/kvndrsslr/sketchybar-app-font) - App icon font
- [htmx.org](https://htmx.org/) - Hyper 90 blue and dark-site palette inspiration
- [HANCORE-linux/omarchy-dos-moos-theme](https://github.com/HANCORE-linux/omarchy-dos-moos-theme) - Dos Moos palette, Neovim theme configuration, and BG3 wallpaper
- [bjarneo/aether.nvim](https://github.com/bjarneo/aether.nvim) - Neovim colorscheme
- [mattbbia/bulwer-omarchy](https://github.com/mattbbia/bulwer-omarchy) - Previous Bulwer theme inspiration
