# HOP session integration; source this file. No startup files are modified.
hop() {
    local __hop_file __hop_result __hop_name __hop_decl __hop_flags
    __hop_file=$(/usr/bin/mktemp /tmp/hop-shell.XXXXXXXX) || return 1
    if /Users/goldfarb/Desktop/HOP/.venv/bin/python -m hop.shell_cli --shell bash --output "$__hop_file" -- "$@"; then
        if builtin source "$__hop_file"; then __hop_result=0; else __hop_result=$?; fi
    else
        __hop_result=$?
    fi
    /bin/rm -f -- "$__hop_file"
    return "$__hop_result"
}
