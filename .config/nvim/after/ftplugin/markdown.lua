vim.keymap.set("n", "<leader>mi", function()
  local note = vim.api.nvim_buf_get_name(0)
  if note == "" or vim.bo.buftype ~= "" or not vim.bo.modifiable or note:match("^%w+://") then
    return vim.notify("Open a writable Markdown file first", vim.log.levels.WARN)
  end
  if vim.fn.executable("pngpaste") ~= 1 then
    return vim.notify("Install pngpaste with brew install pngpaste", vim.log.levels.ERROR)
  end
  local buf = vim.api.nvim_get_current_buf()
  local image = vim.system({ "pngpaste", "-" }):wait(5000)
  if vim.api.nvim_get_current_buf() ~= buf then
    return
  end
  if image.code ~= 0 or not (image.stdout or ""):match("^\137PNG\r\n\26\n") then
    return vim.notify("Copy an image or use Excalidraw’s Copy as PNG first", vim.log.levels.WARN)
  end

  local parent = vim.fs.dirname(note)
  local root = vim.fs.root(parent, ".git")
  local relative = "assets/"
  if root and vim.fn.filereadable(root .. "/.index") == 1 then
    local _, depth = parent:sub(#root + 1):gsub("/", "")
    relative = string.rep("../", depth) .. "_resources/"
  end
  local dir = vim.fs.normalize(vim.fs.joinpath(parent, relative))
  vim.fn.mkdir(dir, "p")
  local fd, tmp = vim.uv.fs_mkstemp(vim.fs.joinpath(dir, os.date("image-%Y%m%d-%H%M%S-") .. "XXXXXX"))
  if not fd then
    return vim.notify(tmp, vim.log.levels.ERROR)
  end
  local written, failure = vim.uv.fs_write(fd, image.stdout, 0)
  vim.uv.fs_close(fd)
  local target = tmp .. ".png"
  if written ~= #image.stdout or not vim.uv.fs_rename(tmp, target) then
    vim.uv.fs_unlink(tmp)
    return vim.notify(failure or "Could not save PNG", vim.log.levels.ERROR)
  end
  local link = "![image](" .. relative .. vim.fs.basename(target) .. ")"
  local row, col = unpack(vim.api.nvim_win_get_cursor(0))
  row = math.max(row, 1)
  local line = vim.api.nvim_get_current_line()
  col = col + #vim.fn.strcharpart(line:sub(col + 1), 0, 1)
  vim.api.nvim_buf_set_text(0, row - 1, col, row - 1, col, { link })
  vim.api.nvim_win_set_cursor(0, { row, col + #link - 1 })
end, { buffer = true, desc = "Paste clipboard image" })
