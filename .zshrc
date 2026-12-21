export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
export PATH="/opt/homebrew/bin:$PATH"
eval "$(starship init zsh)"
alias v="nvim"
alias vi="nvim"
alias vim="nvim"

export EDITOR="nvim"
export TERMINAL="ghostty"
typeset -U path
path+=("/Applications/Ghostty.app/Contents/MacOS")

simpledate() {
  date +%Y%m%d
}

opcp() {
  op item get "$1" --field password --reveal | pbcopy
  echo "Password copied to clipboard"
}

standup() {
  nb add "${NB_NOTEBOOK}:standup/$(simpledate).md"
}

meeting() {
  nb add "${NB_NOTEBOOK}:meetings/" -t "$(simpledate) $*"
}

1o1() {
  nb add "${NB_NOTEBOOK}:1o1/" -t "$(simpledate) $*"
}

whiteboard() {
  nb add "${NB_NOTEBOOK}:whiteboard/" -t "$(simpledate) $*"
}

sync() {
  nb add "${NB_NOTEBOOK}:sync/" -t "$(simpledate) $*"
}

todo() {
  nb todo add "${NB_NOTEBOOK}:todos/" "$*"
}

fin() {
  nb do "${NB_NOTEBOOK}:todos/$1" ${2:+"$2"}
}

whatelse() {
  nb tasks open "${NB_NOTEBOOK}:todos/"
}

addimage() {
  pngpaste "/tmp/$1.png"
  nb import "/tmp/$1.png" "${NB_NOTEBOOK}:_resources/"
}

addarchive() {
  nb "${NB_NOTEBOOK}:_archive/" "$(pbpaste)"
}

browse() {
  nb b -g
}

if [[ "$TERM_PROGRAM" == "iTerm.app" && -e "$HOME/.iterm2_shell_integration.zsh" ]]; then
  source "$HOME/.iterm2_shell_integration.zsh"
fi
export PATH="/opt/homebrew/opt/libpq/bin:$PATH"
export PATH="$PATH:$HOME/.local/bin"

eval "$(mise activate zsh)"

[[ -r ~/dotfiles/.config/stablebar/builds.zsh ]] && source ~/dotfiles/.config/stablebar/builds.zsh

# Machine-specific exports and private functions live outside the repo.
if [[ -r "$HOME/.zshrc.local" ]]; then
  source "$HOME/.zshrc.local"
fi
