# Dotfiles

My macOS configuration for a tiling window manager setup with a custom status bar.

**Shortcuts:** [IntelliJ + IdeaVim](#intellij-idea--ideavim) · [Windows and workspaces](#windows-and-workspaces) ·
[Layouts](#layouts) · [Wings](#wings) · [Service mode](#service-mode) ·
[Wing widths and restart](#local-rift-build-and-wing-widths)

## Components

- **Rift** - Native binary-space tiling with global workspaces
- **[RiftBorders](https://github.com/acsandmann/riftborders)** - Accent-colored outline around the focused window
- **Sketchybar** - Custom status bar
- **Sol** - Launcher with window management disabled in favor of Rift
- **Herdr** - Power Tools layout, keybindings, and desktop palettes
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

### Ghostty

Press **Option + backtick** (the key below Esc on a US keyboard) to toggle
Ghostty's quick terminal on the primary display. It slides down in 120 ms
and hides when focus moves away, keeping the shell running. Ghostty must
be running and have **System Settings → Privacy & Security → Accessibility**
access for the global shortcut.

`theme ghostty` links the [config](.config/ghostty/config.ghostty) and applies
the desktop palette. Ghostty hides the title bar and keeps rounded corners.
Each `theme` switch
updates the local `~/.config/ghostty/themes/Dotfiles` file and asks Ghostty
to reload. Use `⌘ ⇧ ,` to reload manually. Open a new window with `⌥ ↩`
to pick up title bar changes.

### Starship

`theme` updates the Starship prompt on the next command. `theme starship`
refreshes just its colors. The first sync backs up `~/.config/starship.toml`
to `starship.toml.before-dotfiles` alongside it. Keep local customizations
below the managed colors block. New configs start with Nerd Font symbols.
For a fresh Zsh setup, install `brew install starship` and add
`eval "$(starship init zsh)"` to `~/.zshrc`.

### Herdr

Start Herdr once, then run `bin/sync-herdr` (also called by `install.sh`
when the profile exists). It restores missing [Power Tools](https://github.com/stefanoginella/herdr-powertools)
mods, layout and shortcuts from the [pinned public revision](.config/herdr/powertools.json).
Select **Power Tools** with `⌘ ⇧ L` on a new machine and choose **Dotfiles
Current** as the layout's dark theme. `theme` updates this palette even while
Herdr is closed. `bin/sync-herdr --theme dark-modern` refreshes colors only.

Sync is **one-way**. Edit [portable defaults](.config/herdr/preferences.json)
in the repo. Existing local preferences take precedence. The installer never
exports `~/.config/herdr-app` or links it to Git. Account data, terminals,
workspaces, paths, mod state, history and custom local scripts stay on the Mac.

### Zsh

After backing up any existing `~/.zshrc`, run `ln -s ~/dotfiles/.zshrc ~/.zshrc`.
Keep private functions and machine-specific settings in `~/.zshrc.local`
(`chmod 600 ~/.zshrc.local`). Set `export NB_NOTEBOOK="your-notebook"` there
for the shell shortcuts and StableBar Todos.

### Sol

Search for **Rift Shortcuts** in Sol's main search (it's a Custom item, not
a detected script) and press Return to see the keyboard
cheat sheet. Press Return or Escape to dismiss it.

Quit Sol before running `bin/link-sol`, then reopen it. Sol rewrites
`~/.config/sol/config.json` while running, replacing symlinks. The installer
backs up changed settings and copies the [tracked config](.config/sol/config.json)
into place. Run it again after pulling updates. Clipboard history, runtime
state, and scripts stay local.

### StableBar

Run `bin/install-calendar-panel` and include `~/dotfiles/.config/stablebar/clock.json`
to open the native month picker with local and Pacific clocks from the date.

For a primary-only bar, set each widget's `display` to `main` and include
`dotfiles-displays.json` after the theme. The Rift layout watcher generates
this file in `~/.config/stablebar/` to hide empty bars on secondary screen
kinds as the main display changes. Screens of the same kind share bar styling.

Run `theme stablebar` after StableBar setup, then add `"includes": ["dotfiles-theme.json"]`
to `~/.config/stablebar/config.json` (append to any existing includes). Select Rift
as the workspace source. `theme` updates the generated colors and shapes without
rewriting your widgets. Remove the include to return to StableBar’s own colors.

For a layout badge, add `~/dotfiles/.config/stablebar/rift-layout.json` to
`includes` and put this widget before the system monitor in `widgets`.
The Rift observer installed by `bin/install-bar-helpers` publishes the focused
layout on changes, including the `WING` prefix. Click the badge to see
shortcuts, select a layout or toggle Wings on any display. With Wings on,
drag either slider to resize the side columns. **Link widths** averages the
two sides and keeps them equal. Turn linking off and drag either slider to
zero for a single wing. The split preview updates on release.
At least half the display stays available to the center. Width adjustments
are saved per workspace and display in `~/.local/state/dotfiles/rift-widths.json`.
**Reset widths** restores the `wings.json` defaults for that workspace and display.

```json
{
  "id": "rift-layout", "type": "script", "position": "right",
  "command": "cat ~/.local/state/dotfiles/rift-layout",
  "interval": null, "events": ["dotfiles_rift_layout"],
  "style": {
    "foreground": "@token.accent", "background": "@token.surfaceRaised",
    "fontName": "FiraCode Nerd Font Mono", "fontWeight": "bold",
    "fontSize": 10, "paddingHorizontal": 7, "height": 22
  }
}
```

#### StableBar shortcuts

| Shortcut | Where it works | Action |
|---|---|---|
| `⌥ ;` | Global (Rift) | Toggle Development |
| `⌥ ⇧ Tab` | Global (Rift) | Toggle the selected configuration’s live application logs |
| `⌥ '` | Global (Rift) | Toggle Todos and focus the new todo field |
| `Return` | Todos input | Add the todo |
| `⌘↩` | Development | Run the selected configuration, or restart it if running |
| `⌘⇧↩` | Development | Toggle auto-restart for the selected Java or Gradle launcher |
| `⌘.` | Development | Stop the selected configuration |
| `⌥⇧B` | Development | Toggle auto-build |
| `⌥⇧T` | Development | Toggle auto-tests |
| `⌘⇧L` | Development | Open application logs in Ghostty |
| `⌘D` | Development | Debug the first listed failed test |
| `⌘B` | Development | Build the current project |
| `⌘T` | Development | Run all tests |
| `⌘P` | Development | Run pinned test classes |
| `⌘R` | Development | Retry only unresolved failing Gradle test methods, ignoring pins |
| `⌘L` | Development | Open the current project's latest saved failure log |
| `Esc` | Either popup | Go back from a nested view or close the popup |

Hover over Development or Todos in the bar to see its shortcut. Inside
Development, pause over an action to see its keyboard shortcut when available.
Development shortcuts apply only while the popup has keyboard focus. Elsewhere,
`⌥⇧B` and `⌥⇧T` move the window to workspace B or T and follow it as usual.
The popup uses the IDEA bridge and the `dotfiles-development-keys` helper built
by `bin/install-bar-helpers`. The helper exits when the popup closes.

#### Todos

Include `~/dotfiles/.config/stablebar/todos.json` in the StableBar configuration.
The checklist counts open `nb` todos in `NB_NOTEBOOK:todos/`, using the same
notebook as `todo` and `fin` in `~/.zshrc`. Press Return to add, click **Done**
to complete, or **Undo** to reopen one of the six most recently modified
completed todos. The widget reads local Markdown titles and writes through
`nb` so its usual Git and sync settings apply.

#### Docker

Run `bin/install-docker-panel` and include `~/dotfiles/.config/stablebar/docker.json`
for the Docker icon and running container count. Click it to open a native
macOS panel for the current local Docker context. Escape or click away to close.
The focused panel samples the Docker Engine Unix socket every five seconds
using one-shot requests. CPU uses consecutive samples (100% is one core).
Memory excludes inactive file cache. The trend lines show up to five minutes
of totals for running containers. Closing the panel discards the samples;
the bar only checks the running count.
Use the terminal icon to open an interactive shell in Ghostty. It prefers
Bash and falls back to `sh`. The container menu offers Start, Stop, Restart
and **Logs**. When offline, open Docker Desktop from the panel.

Click a project header to expand or collapse it. Counts show running/total.
Groups with running containers open by default. Containers outside Compose
appear under **Standalone**. The project **…** menu controls the stack;
the **…** menu on a container row controls only that container.

Compose actions use the project directory and files recorded on the containers.
**Start all** (`up -d`), **Restart all**, **Force recreate** (`up -d --force-recreate`) and **Down**
apply to the entire project. Confirm **Down** within 12 seconds to remove
containers and networks without deleting volumes. Projects taken down here
remain available for **Start all**; **Forget** removes the saved entry.

#### Development servers, builds and tests

Add **Development servers** from StableBar's store to list local listeners
on ports 3000–9999. For the local build indicator, include
`~/dotfiles/.config/stablebar/builds.json` after `dotfiles-theme.json`
and run `theme stablebar`. Source `~/dotfiles/.config/stablebar/builds.zsh`
from `~/.zshrc` for foreground builds in interactive terminals. The status
is the exit code of the whole command line; use a standalone build command.

Run `bin/install-idea-build-status` and restart IDEA 2026.3 to report
project builds, auto-compilation, Gradle tasks and IDE test runner events.
The dashboard follows the focused IDEA project through a local socket,
falling back to recent-project metadata on older plugin versions. Build
and test history are scoped by project path. Click the **On** or **Off**
button beside each automatic action to toggle it. **Auto-build** changes
IDEA's own **Build project automatically** setting for the displayed
project. Use `⌘S` in the editor to save without switching windows.
**Auto-tests** runs affected and pinned tests on save. It updates the list of trusted
Gradle project roots (absolute paths, one per line) in
`~/.config/stablebar/auto-test-projects`. Remove a line to stop scheduling
new runs. Leave IDEA's **Rerun Automatically** off for these configurations
to avoid also rerunning the entire selected suite.

**Run configurations.** Click the configuration name in the **App** row below **Tests** to
search the trusted project's existing IDEA configurations, including
temporary ones. In the header after **Test**, the play or circular arrow runs or restarts the selection;
the red square stops it. Restart waits for
the previous process to exit. The third bar icon tracks the selected
configuration: gray stop for idle, hourglass during transitions, green play
for running, a bug for debugging and a red alert for an unexpected exit.
It reports process state, not server readiness.

**Multiple applications.** Use **Pin** in the configuration picker to keep an
app visible after it stops. Other running Java applications and Gradle `run`
or `bootRun` launchers appear automatically, including launches from IDEA.
The **Other apps** list appears only when needed. Each row has independent
run/restart, stop, Auto-restart (where supported) and Ghostty log controls.
Click the app name to make it the target for the header, keyboard shortcuts,
drop-down console and settings gear. Row controls don't switch that target.
An app pin references the existing configuration; it does not make an IDEA
temporary configuration permanent.

**Auto-restart.** Click **Off** beside **Auto-restart** to enable it per checkout and configuration.
Supported configurations:

- Java Application with a module and only the standard Build step before launch.
- Gradle `run` or `bootRun` (including `:server:bootRun`) with a single matching
  task in IDEA's imported Gradle model, a local target and no before-launch steps.
  If `run` matches several projects, use a qualified task such as `:run` for the
  root project. Compound commands such as `clean run` are excluded.

**On** watches saves even if you enabled it before starting the app. After 400 ms
of quiet, a save under `src/main/java` or `src/main/resources` in its module or a runtime dependency
triggers a build. Only a successful build of the latest save starts or
restarts the app. Gradle-delegated Java launches use IDEA's production module
build. Direct Gradle launches first run the matching `classes` task (for example,
`:server:classes`) using the configuration's Gradle settings. The original launch
keeps its application arguments and environment. Test edits, generated sources and unrelated
modules are excluded.
Stopping the app or reopening IDEA pauses the watcher (**Idle**). Click **Idle**
to arm the next save, or press play to run now and resume watching.
Debug sessions are left alone.
Auto-restart is independent of auto-tests and auto-build.
Simultaneous delegated restart checks share one in-flight production build
only within the same project, source revision, module list and execution
target. IDEA auto-make and Gradle test compilation are separate operations.

**Dynamically loaded modules.** Use the selected app's gear to configure
dependencies outside its runtime classpath. For a plugin loaded from disk,
**Watch** its production module and **Add** the matching Gradle `:plugin:jar`
task. Imported `jar` and `bootJar` tasks are available. Each automatic restart
first packages the configured artifacts, then checks the host build. If either
step fails, the previous process stays up. Concurrent apps share identical
in-flight Gradle requests only for matching revisions, builds, tasks, options,
environments and targets. Missing dependencies block automatic restarts until
removed or restored. Pins and dependency choices live under
`~/.local/state/dotfiles/idea/launchers/`, keyed by checkout and configuration.

**Application logs.** Click the terminal icon to follow the selected configuration
in a new Ghostty window, even across application restarts or a switch to
another project. `Ctrl-C` stops the terminal feed. `⌥ ⇧ Tab` toggles the
drop-down console. Filter with `⌘F`, toggle errors or auto-scroll, dismiss
with `Esc` or a click outside, or choose **Open in Ghostty**. The trash button
clears the selected configuration's entire buffered log, including hidden
lines. New output continues streaming. The plugin keeps a
bounded in-memory tail of stdout and stderr per configuration. The installer
also builds the panel; use `bin/install-application-logs` to rebuild it alone.
With plugin 1.14 the viewer subscribes over the IDEA socket. Idle consoles
wait for output, a state change or a clear. Older IDEA sessions use the
previous pull protocol until IDEA restarts.

**Debug** on a failed Java test launches the matching method in IDEA's
JUnit debugger and pauses once before the recorded failure line executes.
If the test file has changed or the line can't be resolved in that method,
it pauses at method entry instead. The stop is local to that debug session
and leaves saved breakpoints alone. Use `Space d c` to resume.
The failure card uses IDEA test history for assertion details and source
lines when available. This is a separate debugging run;
Gradle-specific setup can differ. Use **Retry** for Gradle verification.

For opted-in projects the plugin waits for IDEA to save Java sources and
for 200 ms of quiet since the last edit (no extra wait if the save is later).
It skips incomplete syntax, groups
pending revisions into a single follow-up run, and follows
imports and indexed Java references back to test classes, including through
intermediate classes. It also checks matching `FooTest` and `FooTests`
files. It uses the conventional `src/main/java` and `src/test/java` layout
and Gradle module paths matching directories. Gradle's `--rerun` (7.6+)
applies only to the selected test tasks so compilation stays incremental.
Reflection, resource changes and external edits aren't covered.
The worker rechecks its selection with IDEA after acquiring the checkout
lock. If a newer edit superseded it, IDEA combines the pending sources and
selects again before Gradle starts.

Use **Pin class** to search test classes seen by StableBar's Gradle runner,
or **Pin** on a failure. IntelliJ and XML failures can also be pinned when
the class maps to a single Gradle task via history or a conventional Java
test source in the root or an immediate subproject. **Pins · N** manages
the checkout's selected classes.
**Run pinned** runs just those classes on demand, even with auto-tests paused.
With auto-tests enabled, all pinned classes join each eligible automatic
Java save, even without a reference match. **Unpin** removes one class.
If a pinned Java source disappears, **⚠ Pins** puts the affected classes
first. Restore the source or unpin the old class and pin its replacement.
For nonstandard source paths, a missing result is flagged for review
rather than treated as proof that the class was deleted.
Automatic runs combine affected and pinned classes in one Gradle invocation,
even after a failure. Use **Retry failures** (`⌘R`) to run just unresolved
methods. **Test** still runs the whole suite.

When Gradle confirms `testClasses`, the Build row can show **Compiled for
tests** before test results arrive. This only covers the prepared test
scope. A failed packaging step stays visible until a subsequent build.
The test request counts once in history and statistics. Use **Build** to
check assembly as well.

StableBar uses a new headless Gradle Tooling API client with the project's
wrapper distribution for each request. The launcher uses JDK class data
sharing (`client.jsa`) to speed up client startup. Gradle still forks fresh
test JVMs, and `--rerun` forces the selected test tasks to execute. The first
run after installation or daemon shutdown can take longer.
The launcher leaves the project's Gradle settings and test JVM arguments
alone. The installer checks downloads by SHA-256
and stores the client in `~/.local/share/dotfiles/gradle-runner`. Test
events update one StableBar record per launch. Closing the project signals
cancellation. Manual runs still use IDEA's normal Build and Run windows.

Build and test status stay visible even on the MacBook. Docker and the
server count move together into **⋯** first when space is tight. Todos
stays visible longer than ordinary widgets.
Failed tests show the exception
and message inline. Click a test to open its source or **Trace ›** for details.
IDEA auto-compilation and the headless Gradle runner also show compiler errors
in a compact, scrollable list. Click a row to open its source at the reported
line and column. Click the warning count to expand warnings. The next clean
compile clears the list. Gradle locations come from standard `javac` diagnostics
in the last 48 KiB of output; IDEA reports up to 100 entries per severity.
StableBar runs one Gradle request per checkout at a time. Distinct requests
wait; repeated clicks on the same action are ignored while it is pending.
Use **Cancel** beside a running or queued request. IDEA's native compiler,
IDE run configurations and shell commands operate independently.
Moving blue bars indicate a run in progress; the icon keeps the previous
result color until a new result or test failure arrives. IDEA reports test
counts and progress when the runner supplies a test tree. Terminal tests
report the exit status. A dash means there's no recent result.

Click the hammer or test tube for the latest project and branch, timings,
up to five failed tests, and eight recent runs. Click a run to open its
project in IDEA. For standard JUnit locations, clicking a failure opens
the matching Java or Kotlin test file in the project or an immediate
submodule, falling back to the project. **Build** runs `assemble testClasses`
and **Test** runs `test --rerun` against the displayed IDEA Gradle project’s
saved files, even when auto-tests are paused. The server icon opens the
separate store widget.

Completion-only auto-compile
events have no timing. Estimates use the median of at least three recent
successful builds for the same project, tool and task detail. Local snapshots
under `~/.local/state/dotfiles/builds` expire after 24 hours on the next refresh.

**Development updates and checks.** StableBar owns a single Development
stream. It waits in macOS `kqueue` for snapshot, configuration and IDEA
events, groups bursts over 35 ms, and updates elapsed time once a second
only during an active run. Opening the popup also refreshes external reports.
The stream provider's `interval` controls restart after exit, not idle polling.
No separate LaunchAgent is needed.

From the repository root, run `DEV_TEST_WRAPPER=/path/to/gradle9-checkout bash tests/development/check`
on macOS after installing the runner. It copies the wrapper into a temporary
multi-module project, exercises the plugin in a disposable headless IDEA
profile, checks debugger locations in a test JVM and tests the dashboard,
shortcut mapping and log renderer. Without `DEV_TEST_WRAPPER` it skips the
real Gradle fixtures. The IDEA fixture records automatic test requests and,
with a wrapper, imports an isolated Gradle build to verify `run` and a remapped
subproject's `bootRun` using a JavaExec task, concurrent app controls, packaging
failure and recovery, and dynamic JAR loading. The Gradle worker fixture runs
real builds, tests, retries and cancellation.

`/usr/bin/python3 -B tests/development/benchmark.py --records 1000 --methods 10000`
measures cold and warm dashboard rendering. Use `--checkout /path/to/project`
to run three full test passes on a temporary copy instead, or add
`--tests '*ExampleTests'` for a root test class. Use a trusted, self-contained
checkout with no symlinks. The first pass has a fresh checkout; existing
Gradle daemons and dependency caches may already be warm.

### Sketchybar
- Front app with native icon
- Clickable Rift workspaces with app icons
- SketchyBar appears only on the macOS primary display, regardless of focus.
  Rift reserves 30 points on an external primary and zero on the notched
  MacBook and secondary displays.
- The clock targets each wall-clock minute and refreshes after wake, time
  changes and time zone changes. The date and time use the Mac's local time.
- System stats: CPU, RAM, network throughput/status, battery, and volume
- Media player widget
- Seven switchable palettes, from Aqua-era glass to retro display themes

`install.sh` runs `bin/install-bar-helpers` to build the native monitor with
Apple's command line tools and install two per-user LaunchAgents. To update an
existing SketchyBar installation with this checkout already linked:

```bash
bin/install-bar-helpers
sketchybar --reload
```

`local.dotfiles.bar.monitor` runs only while SketchyBar is open. It schedules
the clock separately from the two-second CPU, memory and network sample.
`local.dotfiles.bar.rift` shares one workspace
snapshot across icons, borders and the layout indicator. It handles events
immediately, checks for wing edits every five seconds and reconciles Rift state
every 30 seconds. A bar reload restarts both helpers with the selected palette.
Logs are in `~/Library/Logs/local.dotfiles.bar.*.log`.

### RiftBorders

When the focused workspace has at least two windows, SketchyBar enables a
1.5-point inside outline at 65% opacity. A solo window gets no outline,
even with wings enabled. `theme` matches the outline to SketchyBar's
`ACCENT_COLOR` and saves it for the next login. To change the width, edit
the [border template](.config/riftborders/config.toml) and run `theme borders`.
The installed `~/.config/riftborders/config.toml` is generated.

`riftborders disable` temporarily hides the outline until the window count
crosses the threshold again or the theme reloads.
Use `riftborders status` to check the service. The installer starts it at
login via Homebrew; `brew services stop acsandmann/tap/riftborders` stops
it and removes it from login.

### Rift

**⌥ = Option (Alt)** · **⇧ = Shift** · **↩ = Return**. For navigation,
hold Option to focus; add Shift to move. [Full keymap](.config/rift/config.toml)

Press **⌥ ⇧ Backspace** to toggle the searchable shortcut reference on the
pointer's display. Type an action, app or modifier to filter. Escape or a click
outside closes it. After editing the shortcut list in `.config/rift/Shortcuts.swift`,
run `bin/install-shortcuts` to rebuild the panel.

#### Windows and workspaces

| Shortcut | Action |
|---|---|
| `⌥ ⇧ Backspace` | Toggle shortcut reference |
| `⌃ ⌥ M` · MX Master 3S thumb click | Open Rift's Niri-style overview. Click a window or press Return to select; Esc cancels. |
| `⌥ H` · `⌥ J` · `⌥ K` · `⌥ L` | Focus left · down · up · right |
| `⌥ ⇧ H` · `⌥ ⇧ J` · `⌥ ⇧ K` · `⌥ ⇧ L` | Move the focused window left · down · up · right |
| `⌥ -` · `⌥ =` | Shrink · grow the focused tile |
| `⌥ ⇧ Space` | Float or retile **only the focused window** |
| `⌥ ↩` | Open a new Ghostty window on the current workspace |
| `⌥` + workspace key | Switch to a workspace |
| `⌥ ⇧` + workspace key | Move the focused window there and follow it |
| `⌥ Tab` | Return to the previous workspace |
| `⌥ ⇧ Tab` | Toggle application logs · open in Ghostty to keep them visible |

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
Switching layouts preserves the workspace’s wings and their window assignments.
Use `⌥ 0` or the Wings toggle in StableBar to turn them off.

| Shortcut | Indicator | How windows arrange |
|---|---|---|
| `⌥ /` | `BSP` | Split the available area into tiles |
| `⌥ ⇧ /` | `BSP` | Flip the focused split between side-by-side and top/bottom |
| `⌥ ,` | `STACK` | Overlap windows like an accordion |
| Rift popup → Tile | `TILE` | Tile windows in nested horizontal and vertical groups |
| `⌥ .` | `SCROLL` | Scroll horizontally through columns |
| `⌥ Space` | `FLOAT` | Float the entire current workspace. Choose a tiling layout such as `⌥ /` to retile. |
| `⌥ \` | `MASTER` | Keep a large main pane on the left; new windows stack on the right |
| `⌥ ⇧ \` | `MASTER` | Promote the focused window to the main pane |

#### Wings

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

In Stack with occupied wings, `⌥ H` / `⌥ L` move between columns and
`⌥ J` / `⌥ K` move down or up within a column. Returning to a column
restores its last focused window.

In Scroll, `⌥ H` from the first center column enters the left wing, and
`⌥ L` from the last enters the right wing. Reverse direction to return
to the center. `⌥ J` / `⌥ K` navigate vertically within a wing.

**Example: terminal beside VSCodium.** Focus the terminal, press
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

`bin/install-rift-wings` builds the pinned Rift 0.9.7 source with the local
`.config/rift/workspace-gaps.patch`. Rift resolves margins by display UUID
and destination workspace name before calculating window positions. The Rift observer
publishes the whole set on startup, Rift `displays_changed` events and wing edits. Switching
workspaces no longer needs a second resize command.

To keep a consistent macOS identity across rebuilds, put the 40-character
fingerprint of a dedicated code-signing identity from `security find-identity
-v -p codesigning` in `~/.config/rift/signing-identity`. Keep this file local.
Approve Accessibility after switching identities. The installer defaults to
ad hoc signing for fresh installs without a signer and refuses to silently
downgrade a signed installation.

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
On each display the wings scale down proportionally if their combined width
exceeds half the display width. Use Option + 0 to enable wings
on a workspace. Changes resize wing tiles within five seconds. Editing widths
doesn't require a rebuild. For a window floated by the older build, use its
wing shortcut once to convert it to a managed tile.

Start or restart with `bin/start-rift-wings`. Rift saves and restores the
layout in `~/.rift/layout.ron` via `persist_state_between_restarts` (requires
Rift 0.9.6 or newer). A plain Homebrew `rift service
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

### Drop-down Excalidraw and Markdown

Run `brew install pngpaste` and `bin/install-sketchpad` (requires npm and
Swift). Press **Option + Shift + grave** to toggle the offline Excalidraw
panel on the pointer's display. Click outside to hide it. The scratch canvas
autosaves to `~/.local/state/dotfiles/sketchpad.excalidraw`.

Rift shortcuts take priority, including Option + Shift + C. Use Excalidraw's
**Copy as PNG** control, then in a named Markdown file in Neovim, use normal mode:

- `Space m i` saves the clipboard image in `_resources/` at the `nb` notebook
  root, creating it on first paste. Other Markdown files use `assets/` beside
  the note. Both use relative links.
- `Space c p` toggles a live browser preview with images.
- `Space u m` toggles inline Markdown formatting.

## Dependencies

```bash
brew install sketchybar jq rust acsandmann/tap/rift acsandmann/tap/riftborders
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
The Homebrew package supplies the fallback app and CLI. The matching CLI for
new upstream commands is `~/Applications/Rift\ Wings.app/Contents/MacOS/rift-cli`.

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

The installer creates seven **Dotfiles — …** profiles and **Dotfiles — Current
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

The `theme` command coordinates the wallpaper, SketchyBar, RiftBorders,
Ghostty, Starship, iTerm2, Herdr, Neovim, IntelliJ IDEA, VSCodium, Zen and
Chromium, and prepares matching Slack colors:

```bash
theme list
theme snow-leopard  # aliases: snow, aqua, osx, 10.6
theme hyper90       # aliases: 90s, htmx, retro
theme vfd90         # aliases: vfd, phosphor
theme amber80       # alias: amber
theme bulwer        # aliases: painting, art
theme md-pencil     # aliases: md, pencil
theme dark-modern   # aliases: modern, vscode
theme next          # cycle all seven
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
- **MD Pencil** — graphite with cream paper text and a bookmark-orange accent.
  Dark Modern-inspired syntax uses buttercream functions, teal types, grid-blue
  identifiers and peach strings. Inspired by the notebook ruling, grid and bookmark colors
  of [MD Colored Pencils](https://md-product-usa.com/products/md-color-pencil-6pcs)
  and the cream finish of [MD Pencils B](https://md-product-usa.com/products/md-pencil-6pcs).

Snow Leopard Dark uses compact Aqua-style rounding in SketchyBar and
theme-controlled Zen chrome. The other presets stay hard-edged. Native macOS
and VSCodium window corners are not exposed to color themes and remain
system-controlled.

The preference is stored outside the repository at
`~/.local/state/dotfiles/theme`, so switching does not dirty the checkout.
Neovim updates on focus or `:ThemeRefresh`. Starship uses the new palette
on the next prompt.

### Editor and browser setup

Run `theme setup` once after installing the apps (`install.sh` also runs it).
Normal theme switches don't rebuild plugins.

- **IntelliJ IDEA 2026.3 on macOS:** `theme idea` builds the local Dotfiles
  Themes plugin with the IDE's bundled JDK. Restart IDEA once to load it.
  The plugin reads the selected theme at startup and watches the state
  directory for changes. Its seven Islands themes pair with editor schemes
  for syntax, diagnostics, diffs, Git and the terminal. To stop following
  the desktop, disable Dotfiles Themes in Plugins and restart IDEA.
- **VSCodium:** Dark Modern is built in. The other six themes are packaged
  from `.config/vscodium/dotfiles-themes` with `vsce`. If the extension
  was just installed, reload the editor window once.
- **Zen:** The configured profile links `chrome/userChrome.css` to
  `.config/zen/userChrome.css` and enables
  `toolkit.legacyUserProfileCustomizations.stylesheets`. On a fresh profile
  set these up before running `theme setup`. Each switch updates the CSS.
  If Zen is running, `theme` reminds you to quit and reopen it when convenient.
  Run `theme zen` to refresh only the browser palette.
- **Chromium:** Quit Chromium and run `theme chromium` once to launch the
  Default profile with a local, color-only theme. MD Pencil keeps large
  surfaces graphite with orange active-tab text and grid-blue icons.
  Each switch uses a temporary Chromium profile to rebuild the theme pack
  automatically. Quit and reopen Chromium to see the new colors.
- **Slack:** `theme` prepares `~/.local/state/dotfiles/slack-theme.txt`.
  Run `theme slack` to copy the four colors and open Slack preferences.
  In **Appearance → Custom theme → Import**, paste and apply. If Slack
  opens the workspace instead, press `⌘ ,` for preferences. Repeat per
  workspace when switching palettes. Slack's dark mode is a separate setting.

### Slack import colors

Copy the line for your theme into **Appearance → Custom theme → Import**.
The colors are navigation, selection, presence, and notifications, in that order.

**Amber 80**

```text
#0B0804,#FFB000,#F0BE69,#FF6B4A
```

**Dark Bulwer**

```text
#1A1410,#BC8400,#63B7B5,#B56445
```

**Dark Modern**

```text
#181818,#0078D4,#4EC9B0,#F85149
```

**Hyper 90**

```text
#111111,#5B96D5,#56B6C2,#E06C75
```

**MD Pencil**

```text
#191B1B,#A5DCDF,#ADC69D,#F18B49
```

**Snow Leopard Dark**

```text
#0D131B,#4A9FE8,#72C7D9,#ED7779
```

**VFD 90**

```text
#061013,#57E6D9,#57E6D9,#FF6B6B
```

### Editing palettes

Edit one [palette JSON](themes/palettes) per theme. `ui` defines browser and
window colors, `terminal` supplies ANSI colors and the editor canvas,
`syntax` defines language roles and `status` supplies indicators.
The [templates](themes/templates) map those roles to app settings. Per-theme
overrides preserve details such as Snow Leopard's gradients. Dark Modern
uses VSCodium's own syntax rules.

```bash
theme build          # regenerate the tracked app assets
theme build --check  # fail if any generated asset is stale
theme setup          # reinstall the local editor plugins and Zen integration
theme "$(theme current)"
```

Restart IDEA after rebuilding its plugin and Zen after chrome CSS edits.
Commit the generated assets
with the palette changes so ordinary switches need no compiler.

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
- `md-pencil-fuji.jpg` — original pencil landscape, generated locally with
  [Python, Pillow and NumPy](wallpapers/md-pencil-fuji.py).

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
