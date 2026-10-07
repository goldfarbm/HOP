# Sourced by the generated hop alias; argv[1] is the bound Python interpreter.
set __hop_file = `/usr/bin/mktemp /tmp/hop-shell.XXXXXXXX`
if ( $status == 0 ) then
    "$argv[1]" -m hop.shell_cli --shell tcsh --output "$__hop_file" -- $argv[2-]:q
    set __hop_result = $status
    if ( $__hop_result == 0 ) then
        source "$__hop_file"
        set __hop_result = $status
    endif
    /bin/rm -f -- "$__hop_file"
    unset __hop_file
else
    set __hop_result = 1
    unset __hop_file
endif
eval "unset __hop_result; /bin/test $__hop_result = 0"
