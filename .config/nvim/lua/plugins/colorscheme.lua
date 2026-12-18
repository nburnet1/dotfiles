local state_file = (vim.env.XDG_STATE_HOME or (vim.env.HOME .. "/.local/state")) .. "/dotfiles/theme"

local palettes = require("config.dotfiles_palettes")

local function active_theme()
  local file = io.open(state_file, "r")
  local name = file and file:read("*l") or "dark-modern"
  if file then
    file:close()
  end
  return palettes[name] and name or "dark-modern"
end

local function theme_opts(name)
  local palette = palettes[name] or palettes["dark-modern"]
  local ui = palette.ui
  local syntax = palette.syntax

  local opts = {
    style = "dark",
    transparent = false,
    color_overrides = vim.deepcopy(palette.colors),
    group_overrides = {
      Comment = { fg = syntax.comment },
      String = { fg = syntax.string },
      Number = { fg = syntax.number },
      Keyword = { fg = syntax.keyword },
      Operator = { fg = syntax.operator },
      Function = { fg = syntax["function"] },
      Type = { fg = syntax.type },
      ["@variable"] = { fg = syntax.variable },
      ["@property"] = { fg = syntax.property },
      ["@tag"] = { fg = syntax.tag },
      ["@tag.attribute"] = { fg = syntax.attribute },
      DiagnosticError = { fg = palette.diagnostics.error },
      DiagnosticWarn = { fg = palette.diagnostics.warning },
      DiagnosticInfo = { fg = palette.diagnostics.info },
      Normal = { fg = ui.foreground, bg = ui.editor },
      NormalFloat = { fg = ui.foreground, bg = ui.editor },
      LineNrAbove = { fg = ui.muted },
      LineNrBelow = { fg = ui.muted },
      CursorLineNr = { fg = ui.foreground },
      StatusLine = { fg = ui.foreground, bg = ui.background },
      StatusLineNC = { fg = ui.muted, bg = ui.background },
      WinSeparator = { fg = ui.border },
      TabLineSel = { fg = ui.active, bg = ui.editor },
      TabLine = { fg = ui.muted, bg = ui.background },
      TabLineFill = { bg = ui.background },
    },
  }

  -- Tree-sitter and LSP groups can override the traditional Vim groups.
  if syntax.control then
    local roles = {
      control = "Conditional Repeat Exception Include @keyword.conditional @keyword.repeat @keyword.return @keyword.exception @keyword.import @lsp.typemod.keyword.controlFlow",
      keyword = "Statement StorageClass Boolean @keyword @keyword.function @keyword.modifier @type.builtin @type.qualifier @boolean @constant.builtin @variable.builtin",
      constant = "Constant @constant @lsp.type.enumMember @lsp.typemod.variable.readonly @lsp.typemod.property.readonly",
      ["function"] = "@function @function.call @function.builtin @function.method @function.method.call @function.macro @lsp.type.function @lsp.type.method",
      type = "@type @constructor @module @lsp.type.class @lsp.type.interface @lsp.type.struct @lsp.type.enum",
      variable = "Identifier @variable.parameter @variable.parameter.reference @lsp.type.parameter @lsp.type.variable",
      property = "@variable.member @lsp.type.property",
      number = "Float @number @number.float",
      string = "Character @character @string",
      escape = "SpecialChar @string.escape",
      operator = "@operator",
      comment = "@comment @lsp.type.comment.c",
    }
    for role, groups in pairs(roles) do
      for group in groups:gmatch("%S+") do
        opts.group_overrides[group] = { fg = syntax[role] }
      end
    end
  end
  return opts
end

return {
  {
    "Mofiqul/vscode.nvim",
    priority = 1000,
    opts = function()
      return theme_opts(active_theme())
    end,
    config = function(_, opts)
      local vscode = require("vscode")
      local loaded_theme = active_theme()

      vscode.setup(opts)
      vscode.load()
      vim.g.dotfiles_theme = loaded_theme

      local function refresh()
        local next_theme = active_theme()
        if next_theme == loaded_theme then
          return
        end

        vscode.setup(theme_opts(next_theme))
        vscode.load()
        loaded_theme = next_theme
        vim.g.dotfiles_theme = next_theme
      end

      local group = vim.api.nvim_create_augroup("dotfiles_theme", { clear = true })
      vim.api.nvim_create_autocmd("FocusGained", {
        group = group,
        callback = refresh,
        desc = "Reload the shell-selected theme",
      })
      vim.api.nvim_create_user_command("ThemeRefresh", refresh, {
        desc = "Reload the shell-selected theme",
      })
    end,
  },
  {
    "LazyVim/LazyVim",
    opts = { colorscheme = "vscode" },
  },
}
