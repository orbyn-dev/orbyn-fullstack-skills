# Shell: contracts to preserve

## Resolve the target

Resolve the shebang, actual shell/version and OS utilities. POSIX sh, Bash and zsh differ. macOS ships Bash 3.2 and BSD utilities: `sed -i` and `date` flags differ from GNU/Linux.

## Apply at the affected boundary

- Pass arguments as separate quoted words or native arrays, and preserve `"$@"`. Never treat JSON escaping as shell quoting or eval untrusted text.
- Inspect every external effect and its exit status. `set -e` has conditional and pipeline exceptions. POSIX.1-2024 adds `pipefail`, but check the deployed shell rather than assuming every sh provides it.
- Own temporary paths with `mktemp`, and trap cleanup only for resources you created. A nonempty-variable guard such as `"${dir:?}"` prevents an empty value, not a root, wrong workspace, or symlink. Verify the destination and its ownership before any destructive action, and check every `cd`.
- Do not reset or clean arbitrary Git work, or remove a user's or another worker's output, to make a retry succeed.
- **Target only owned PIDs:** Never run `pkill -f`, `pgrep | kill`, or kill by process name, path, or worktree string. Parallel agents share one machine and carry worktree paths in their own `argv`, and other dev servers share the host. Kill only a PID captured at spawn, or the exact listener PID on your owned port after confirming its working directory (`cwd`) belongs to your worktree.
- Keep credentials out of traces, logs and command-substitution output. Use structured APIs or body files for multiline content.

## Check an owned build location

This POSIX example checks a fixed `build` child. The caller establishes
`trusted_root` independently from the request and confirms it is the canonical,
absolute directory owned by this task. `requested_parent` comes from the caller's
request. The callback is a harmless inspection supplied by the caller.

```sh
(
    case ${trusted_root-} in
        /*) ;;
        *) exit 1 ;;
    esac
    [ "$trusted_root" != / ] || exit 1
    [ "${requested_parent-}" = "$trusted_root" ] || exit 1
    [ ! -L "$trusted_root" ] || exit 1
    cd -P "$trusted_root" || exit 1
    actual_root=$(pwd -P) || exit 1
    [ "$actual_root" = "$trusted_root" ] || exit 1
    [ -d ./build ] && [ ! -L ./build ] || exit 1
    cd -P ./build || exit 1
    actual_build=$(pwd -P) || exit 1
    [ "$actual_build" = "$trusted_root/build" ] || exit 1
    inspect_owned_build "$actual_build" || exit 1
)
```

This demonstrates path checks, not authorization to remove data. For deletion,
use the project's approved cleanup operation and revalidate ownership and the
target at the point of action. Shell path checks alone cannot eliminate races
when another process can replace directories or symlinks between checks and use.

## Worked failure and correction

Preserve a filename containing spaces as one argument, and stop option parsing:

```sh
if ! cp -- "$source_path" "$destination_path"; then
    printf '%s\n' 'Copy failed' >&2
    exit 1
fi
```

Check that the actual utility supports `--`. Quoting alone does not stop a leading
dash being read as an option.

## Traps to check

- Do not loop over `$(ls)` or `$(find ...)`: filenames split on whitespace and glob. Use a glob, or `find ... -print0 | xargs -0` where supported.
- Read lines with `while IFS= read -r line`. In `cmd | while ...`, the loop usually runs in a subshell, so its variables vanish afterwards; redirect from a file instead.
- Use `printf` for data: `echo` varies on backslashes and leading dashes.
- Use `curl --fail` when a script depends on the response. By default an HTTP 500 exits 0.
- Separate declarations from status-bearing substitutions: `local value=$(cmd)` and `export value=$(cmd)` report the builtin's status, not cmd's. Declare, assign and check, then export. `local` is not POSIX sh.
- A pipeline returns the last command's status: `make check | tail -20` exits 0
  when the check fails. Use `set -o pipefail` where the shell has it, read Bash's
  `PIPESTATUS` on the very next command, or write the output to a file and read the
  real status.
- BSD `sed -i` (macOS) takes the next argument as a backup suffix:
  `sed -i -E 's/a/b/' f` leaves a file named `f-E`. Edit with a script that rewrites
  the file in place, which works the same everywhere. A temp file plus `mv` replaces
  `f` itself: it drops `f`'s mode, owner, group and ACLs and replaces a symlink rather than
  its target. `sed -i.bak` overwrites an existing `f.bak`, so use it only where the
  script owns that name.

## Evidence to report

Run syntax checks for the actual interpreter, ShellCheck where configured, and authorized disposable failure/recovery fixtures. bash -n does not execute the path, prove portability or validate a remote deployment.

For CLI input/help/stdin/result design or real PTY prompt/resize/signal checks,
use the [CLI contract](../../architect/references/cli-contract.md). Shell quoting
alone does not qualify that interface.

## Primary references

Reviewed 24 October 2026: [GNU Bash quoting](https://www.gnu.org/software/bash/manual/html_node/Quoting.html), [GNU Bash set builtin](https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html).

Focused semantics reviewed 30 October 2026: [ShellCheck SC2155](https://www.shellcheck.net/wiki/SC2155).

Reviewed 1 November 2026: [POSIX.1-2024 pipelines](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html).
