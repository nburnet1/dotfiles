# Sourced by interactive zsh. Keep one record per foreground run.
zmodload zsh/datetime
autoload -Uz add-zsh-hook

_bar_build_publish() {
  local dir="$HOME/.local/state/dotfiles/builds"
  local bar=/Applications/StableBar.app/Contents/MacOS/StableBar
  [[ -x $bar ]] || return 0
  mkdir -p "$dir" || return 0
  /usr/bin/jq -cn --arg project "$_bar_project" --arg tool "$_bar_tool" --arg kind "$_bar_kind" \
    --arg path "$_bar_path" --arg branch "$_bar_branch" \
    --argjson start "$_bar_started" --argjson end "$EPOCHREALTIME" --arg result "$1" \
    '{project:$project,path:$path,branch:$branch,tool:$tool,kind:$kind,start:$start,end:$end,result:$result}' > "$dir/$$.tmp" &&
    mv "$dir/$$.tmp" "$dir/$$-$_bar_run.json"
  return 0
}

_bar_build_start() {
  local -a words
  words=("${(z)1}")
  while [[ ${words[1]-} == *=* || ${words[1]-} == (command|env) ]]; do
    shift words
  done
  local tool=${words[1]:t}
  case "$tool" in
    gradlew|gradle|mvn|mvnw|make|xcodebuild) ;;
    cargo|npm|yarn|pnpm|bun|swift|go|dotnet)
      [[ " ${words[*]} " == *" "(build|test|check|clippy|publish)" "* ]] || return 0 ;;
    *) return 0 ;;
  esac
  typeset -g _bar_project=${PWD:t} _bar_tool=$tool _bar_started=$EPOCHREALTIME
  typeset -g _bar_path=$PWD _bar_branch="$(git symbolic-ref -q --short HEAD 2>/dev/null)"
  typeset -g _bar_kind=build _bar_run=$EPOCHREALTIME
  if [[ " ${words[*]} " == *[[:space:]:](test|tests|test:*|*Test)" "* ]]; then
    _bar_kind=test
  fi
  _bar_build_publish running
}

_bar_build_finish() {
  local code=$?
  [[ -n ${_bar_started-} ]] || return 0
  if (( code == 0 )); then
    _bar_build_publish passed
  else
    _bar_build_publish failed
  fi
  unset _bar_started _bar_tool _bar_project _bar_kind _bar_run _bar_path _bar_branch
}

add-zsh-hook preexec _bar_build_start
add-zsh-hook precmd _bar_build_finish
