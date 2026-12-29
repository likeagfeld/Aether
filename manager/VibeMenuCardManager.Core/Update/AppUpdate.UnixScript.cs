// Aether Card Manager, GPL-3.0-or-later.
// The updater script for macOS and Linux, in sh. WindowsScript is the same, step for step: change both.


namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    static string UnixScript(string exe, string log, string failed, string finished, string package, int[] waits)
    {
        static string S(string s) => "'" + s.Replace("'", "'\\''") + "'";
        return $$"""
            #!/bin/sh
            work=$(cd "$(dirname "$0")" && pwd); app=$(dirname "$work")
            cd /
            pid=${1:-0}; mode=${2:-}
            if [ "$pid" -gt 0 ] 2>/dev/null; then while kill -0 "$pid" 2>/dev/null; do sleep 0.5; done; fi
            exe={{S(exe)}}; case "$exe" in /*|?:/*) ;; *) exe="$app/$exe";; esac
            log={{S(log)}}; failed={{S(failed)}}; finished={{S(finished)}}; pkg={{S(package)}}; code=0
            new="$work/new"; old="$work/old"
            tab=$(printf '\t')
            step() { echo "$(date '+%Y-%m-%dT%H:%M:%S') $*" >>"$log"; }
            start_app() { "$exe" >/dev/null 2>&1 & }
            there() { [ -e "$1" ] || [ -L "$1" ]; }
            move() { mkdir -p "$(dirname "$2")" && mv -f "$1" "$2"; }
            # the folders a moved file leaves empty, up to the app's own (never one that holds anything)
            emptied() { d=$(dirname "$1"); [ "$d" = . ] || (cd "$app" && rmdir -p "$d" 2>/dev/null); }
            finish="$app/"{{S(FinishName(false))}}
            wipe() { if grep -q {{S(FinishMark)}} "$finish" 2>/dev/null; then rm -f "$finish"; fi; case "$work" in */{{WorkName}}) rm -rf "$work";; esac; }
            # from "clear" on nothing in the folder is needed: noted first, so a cut inside the clearing is taken up again
            clean() { : >"$work/clear"; rm -rf "$old" "$new"; wipe; }
            aside() { [ -d "$old" ] && (cd "$old" && find . -type f | sed 's|^\./||'); }
            if [ ! -f "$work/swap.txt" ] && [ -z "$(aside | head -n 1)" ] && [ ! -f "$work/done" ] && [ ! -f "$work/clear" ]; then
              step "nothing to install in $work"; [ -z "$mode" ] || start_app; exit 0
            fi
            # one updater at a time; a lock whose updater is gone is taken over (after a power cut its number can be
            # any process's: only an updater script counts)
            if ! mkdir "$work/lock.d" 2>/dev/null; then
              i=0; while [ ! -s "$work/lock.d/pid" ] && [ $i -lt 20 ]; do sleep 0.1; i=$((i + 1)); done     # the other is just writing it
              other=$(cat "$work/lock.d/pid" 2>/dev/null)
              if [ -n "$other" ] && kill -0 "$other" 2>/dev/null && { [ ! -r "/proc/$other/cmdline" ] || grep -qa {{S(ScriptName(false))}} "/proc/$other/cmdline"; }; then step "another updater is at work in $work: nothing done"; exit 0; fi
            fi
            { echo $$ >"$work/lock.d/pid"; } 2>/dev/null
            # the other updater finished and cleared the folder while this one waited for its lock: nothing is left to
            # do, and nothing is wrong (the lists are gone because the update is in, not because a power cut took them)
            if [ ! -f "$work/swap.txt" ] && [ -z "$(aside | head -n 1)" ] && [ ! -f "$work/done" ] && [ ! -f "$work/clear" ]; then
              step "nothing to install in $work: another updater finished it"
              rm -rf "$work/lock.d"; rmdir "$work" 2>/dev/null; exit 0
            fi
            # ended while it cleared its folder: nothing in it is needed any more
            if [ -f "$work/clear" ]; then wipe; step "cleared $work"; [ -z "$mode" ] || start_app; exit 0; fi
            # Nothing is touched unless the plan is whole: every list with its end line, and every file that is aside
            # in "old" named by one. (The lists are flushed to the disk before the first move, so this is for a disk
            # that did not keep them all the same.)
            bad=
            for list in swap put drop keep sums; do
              if [ "$(tail -n 1 "$work/$list.txt" 2>/dev/null)" != {{S(ListEnd)}} ]; then bad="its list $list.txt is missing or incomplete"; break; fi
            done
            if [ -z "$bad" ]; then
              stray=$(aside | while IFS= read -r f; do grep -qxF -e "$f" "$work/swap.txt" "$work/drop.txt" || echo "$f"; done | head -n 3 | tr '\n' ' ')
              [ -z "$stray" ] || bad="its lists do not name ${stray% } in $old"
            fi
            if [ -n "$bad" ]; then
              text="The update was cut off and cannot be finished (was the PC switched off in the middle of it?). Nothing was touched. Download the new version from the release page into a new, empty folder."
              step "not updated: $bad; the old version's files that were moved aside are in $old and the new ones in $new"
              printf '%s\n%s\n\n%s\n' "$app" "$text" "$log" >"$failed"
              echo "$text" >&2
              rm -rf "$work/lock.d"; start_app; exit 1
            fi
            # the files the update put in that are not the bytes the plan names (a power cut can leave one empty)
            damaged() {
              if ! command -v sha256sum >/dev/null 2>&1; then step "no sha256sum here: the new files were not checked"; return 0; fi
              grep -v '^/end$' "$work/sums.txt" | (cd "$app" && LC_ALL=C sha256sum -c - 2>/dev/null) | sed -n 's/: FAILED.*$//p' | tr '\n' ' '
            }
            forward() {
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ] && there "$app/$n"; then
                  echo "$app/$n appeared after the update was prepared, and the new version has a file of that name. Move it somewhere else and update again" >&2; return 1
                fi
              done <"$work/put.txt"
              # while the folder is between two versions, a file in it says how to finish should the app not start
              if ! there "$finish"; then
                printf '%s\n' '#!/bin/sh' '# {{FinishMark}} This finishes it, or puts the old version back.' 'exec /bin/sh "$(dirname "$0")/{{WorkName}}/{{ScriptName(false)}}" 0 resume' >"$finish"
                chmod +x "$finish"
              fi
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ]; then
                  if [ -f "$app/$n" ]; then
                    if [ -f "$old/$n" ]; then echo "$app/$n is there twice: it was moved aside already" >&2; return 1; fi
                    move "$app/$n" "$old/$n" || return 1
                  fi
                  move "$new/$n" "$app/$n" || return 1
                fi
              done <"$work/swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ]; then move "$new/$n" "$app/$n" || return 1; fi
              done <"$work/put.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$app/$n" ] && [ ! -f "$old/$n" ]; then move "$app/$n" "$old/$n" || return 1; fi
              done <"$work/drop.txt"
              for list in swap put; do
                while IFS= read -r n; do
                  case "$n" in ''|/end) continue;; esac
                  [ -f "$app/$n" ] || { echo "$n is not in place" >&2; return 1; }
                done <"$work/$list.txt"
              done
              # taken up again after a cut: are the files that went in the plan's, byte for byte?
              if [ -n "$mode" ]; then
                lost=$(damaged)
                if [ -n "$lost" ]; then echo "the new version's ${lost% } did not come through whole (was the PC switched off in the middle of the update?)" >&2; return 1; fi
              fi
              : >"$work/done"
            }
            # back to the old version, the program first, by moves alone: an undo that is cut off can be run again
            undo() {
              sed '1!G;h;$!d' "$work/put.txt" >"$work/back-put.txt"
              sed '1!G;h;$!d' "$work/swap.txt" >"$work/back-swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$app/$n" ] && [ ! -f "$new/$n" ]; then move "$app/$n" "$new/$n" && emptied "$n"; fi
              done <"$work/back-put.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then
                  if [ -f "$app/$n" ] && [ ! -f "$new/$n" ]; then move "$app/$n" "$new/$n"; fi
                  [ -f "$app/$n" ] || move "$old/$n" "$app/$n"
                fi
              done <"$work/back-swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ] && [ ! -f "$app/$n" ]; then move "$old/$n" "$app/$n"; fi
              done <"$work/drop.txt"
              [ -z "$(find "$old" -type f 2>/dev/null | head -n 1)" ]
            }
            lost=
            if [ -f "$work/done" ] && [ -n "$mode" ]; then lost=$(damaged); fi
            if [ -f "$work/done" ] || forward 2>>"$log"; then
              # done: the old version's files in "old" are no longer needed; only the tidying is left
              while IFS="$tab" read -r n k; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then
                  # never over a file that has taken that name since
                  to=$k; i=2; while there "$app/$to"; do to="$k.$i"; i=$((i + 1)); done
                  move "$old/$n" "$app/$to" && printf '%s\t%s\n' "$n" "$to" >>"$work/kept.txt"
                fi
              done <"$work/keep.txt"
              waiting=
              while IFS="$tab" read -r n k; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then waiting="$waiting $n"; fi
              done <"$work/keep.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                emptied "$n"
              done <"$work/drop.txt"
              step "updated $app"
              # found after "done" (the old files may be half deleted by now: no way back): the file is named
              if [ -n "$lost" ]; then
                code=1; why="the update is in, but ${lost% } did not come through whole (was the PC switched off in the middle of it?). Download the new version from the release page again"
                step "$why"; printf '%s\n%s\n\n%s\n' "$app" "$why" "$log" >"$failed"
              fi
              if [ -n "$mode" ] || [ -s "$work/kept.txt" ]; then
                { if [ -n "$mode" ]; then echo resumed; else echo updated; fi; cat "$work/kept.txt" 2>/dev/null; } >"$finished"
              fi
              [ -z "$pkg" ] || rm -f "$pkg"
              # a copy the player changed that could not be moved to its kept name is still in "old": nothing is
              # cleared (the next start runs this again); it is theirs and the only one
              if [ -n "$waiting" ]; then code=1; step "your changed copy of$waiting is still in $old: it is put beside the new file at the next start"; rm -rf "$work/lock.d"
              else clean; fi
            else
              code=1; why=$(tail -n 1 "$log" 2>/dev/null)
              step "undoing: $why"
              if undo 2>>"$log"; then clean
              else why="$why (some of the old version's files could not be put back: they are in $old)"; rm -rf "$work/lock.d"; fi
              step "not updated: $app"
              printf '%s\n%s\n\n%s\n' "$app" "$why" "$log" >"$failed"
            fi
            start_app
            exit $code
            {{ScriptEnd}}

            """.ReplaceLineEndings("\n");
    }
}
