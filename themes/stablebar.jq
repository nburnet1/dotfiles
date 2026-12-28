# SketchyBar exports ARGB; StableBar expects RGBA.
def rgba: "#" + .[4:] + .[2:4];
.terminal[.stablebar.status // ""] as $status |
.ui[.stablebar.inactive // ""] as $inactive |
.stablebar.useThemeCorners as $useThemeCorners |
{
  tokens: {
    surface: (env.BAR_COLOR | rgba),
    surfaceRaised: .ui.editor,
    text: (env.LABEL_COLOR | rgba),
    textMuted: (env.SUBTLE_COLOR | rgba),
    accent: (.terminal[.stablebar.accent // ""] // (env.ACCENT_COLOR | rgba)),
    focus: (env.WORKSPACE_ACTIVE_BG | rgba),
    onAccent: (env.WORKSPACE_ACTIVE_FG | rgba),
    track: .ui.surface,
    hairline: .ui.border,
    warning: (env.YELLOW | rgba),
    buildSuccess: (env.GREEN | rgba),
    critical: (env.RED | rgba)
  },
  bar: {
    appearance: "dark", height: 30, margin: 0, spacing: 2,
    textFollowsBackground: false,
    style: {background: "@token.surface", cornerRadius: 0}
  },
  defaults: {
    foreground: "@token.text", background: null, hoverBackground: .ui.hover,
    shadowColor: null, accent: "@token.accent", accentText: "@token.onAccent",
    cornerRadius: (env.ITEM_CORNER_RADIUS | tonumber),
    states: {
      open: {background: "@token.surfaceRaised", foreground: "@token.text"},
      active: {foreground: "@token.accent"},
      muted: {foreground: "@token.textMuted"},
      warning: {foreground: "@token.warning"},
      critical: {foreground: "@token.critical"}
    }
  },
  workspaceDefaults: {
    indicator: "background",
    style: {
      foreground: ($inactive // (env.WORKSPACE_INACTIVE_FG | rgba)),
      cornerRadius: (env.WORKSPACE_CORNER_RADIUS | tonumber),
      states: {
        focused: {background: "@token.focus", foreground: "@token.onAccent"},
        visible: {borderColor: "@token.focus"},
        empty: {foreground: (env.WORKSPACE_EMPTY_FG | rgba)}
      }
    },
    appStyle: {
      foreground: ($inactive // "@token.text"),
      states: {focused: {foreground: "@token.onAccent"}}
    }
  },
  popupDefaults: {
    foreground: "@token.text", background: "@token.surfaceRaised",
    borderColor: "@token.hairline", accent: "@token.accent",
    accentText: "@token.onAccent"
  }
}
# Widget foregrounds carry into built-in menus; tint controls, not the labels.
| if $status then
    .popupDefaults.background = "@token.surface"
    | .popupDefaults.hoverBackground = "@token.track"
    | .defaults.states.hover = {background: "@token.track"}
    | .roles.button = {
        foreground: "@token.text", background: "@token.surfaceRaised",
        states: {hover: {background: "@token.track", foreground: "@token.accent"}}
      }
    | .widgetOverrides = {
        sound: {style: {accent: $status}},
        battery: {style: {accent: $status}},
        "quick-toggles": {style: {
          accent: "@token.accent", accentText: "@token.onAccent",
          states: {
            hover: {foreground: $status},
            open: {foreground: "@token.focus"}
          }
        }}
      }
  else . end
| if $useThemeCorners then
    del(.defaults.cornerRadius, .workspaceDefaults.style.cornerRadius, .bar.style.cornerRadius)
  else . end
