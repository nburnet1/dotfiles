-- Keymaps are automatically loaded on the VeryLazy event
-- Default keymaps that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/keymaps.lua
-- Add any additional keymaps here

-- Rift consumes Option+J/K. Reuse LazyVim's line movers inside Neovim.
vim.keymap.set({ "n", "x" }, "<leader>mj", "<A-j>", { remap = true, desc = "Move Down" })
vim.keymap.set({ "n", "x" }, "<leader>mk", "<A-k>", { remap = true, desc = "Move Up" })
