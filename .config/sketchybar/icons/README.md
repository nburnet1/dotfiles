# Custom workspace font

`herdr.svg` is the Herdr ram logo from:
https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/svg/herdr.svg

`dotfiles-app-font.ttf` preserves the installed sketchybar-app-font icons and
ligatures, adding that SVG at U+E000 and `kasm.svg` at U+E001. Its separate family name leaves the
upstream font untouched.

Kasm SVG source:
https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/svg/kasm.svg

To rebuild after updating the upstream font, run `build-font.py` with Python
and the `fonttools` package installed. It reads
`~/Library/Fonts/sketchybar-app-font.ttf` by default, or a path passed as its
first argument.

Install the generated font in `~/Library/Fonts/`, then reload SketchyBar.
