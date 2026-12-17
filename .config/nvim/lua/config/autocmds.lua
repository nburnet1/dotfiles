-- Autocmds are automatically loaded on the VeryLazy event
-- Default autocmds that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/autocmds.lua
--
-- Add any additional autocmds here
-- with `vim.api.nvim_create_autocmd`
--
-- Or remove existing autocmds by their group name (which is prefixed with `lazyvim_` for the defaults)
-- e.g. vim.api.nvim_del_augroup_by_name("lazyvim_wrap_spell")

vim.filetype.add({
  pattern = {
    [".*%.html%.j2"] = "htmldjango",
  },
})

vim.api.nvim_create_autocmd("FileType", {
  group = vim.api.nvim_create_augroup("dotfiles_markdown_spelling", { clear = true }),
  pattern = { "markdown", "markdown.mdx" },
  callback = function(event)
    vim.opt_local.spell = true
    vim.opt_local.spellcapcheck = ""
    vim.keymap.set("n", "z=", function()
      Snacks.picker.spelling()
    end, { buffer = event.buf, desc = "Spelling suggestions" })
  end,
})
