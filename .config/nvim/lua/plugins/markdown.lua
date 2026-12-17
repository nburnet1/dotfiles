return {
  {
    "mfussenegger/nvim-lint",
    opts = function(_, opts)
      -- Keep link diagnostics from Marksman, but skip Markdown style checks.
      for _, ft in ipairs({ "markdown", "markdown.mdx" }) do
        local linters = opts.linters_by_ft[ft]
        if linters then
          opts.linters_by_ft[ft] = vim.tbl_filter(function(name)
            return name ~= "markdownlint-cli2"
          end, linters)
        end
      end
    end,
  },
}
