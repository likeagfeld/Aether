// Aether Card Manager, GPL-3.0-or-later.
// The updater script for Windows, in PowerShell. UnixScript is the same, step for step: change both.


namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    static string WindowsScript(string exe, string log, string failed, string finished, string package, int[] waits)
    {
        static string Q(string s) => "'" + s.Replace("'", "''") + "'";
        return $$"""
            param([int]$AppPid = 0, [string]$Mode = '')
            $ErrorActionPreference = 'Stop'
            $work = $PSScriptRoot; $app = [IO.Path]::GetDirectoryName($work)
            [Environment]::CurrentDirectory = [IO.Path]::GetTempPath()
            Set-Location -LiteralPath ([IO.Path]::GetTempPath())
            $exe = {{Q(exe)}}; if (-not [IO.Path]::IsPathRooted($exe)) { $exe = [IO.Path]::Combine($app, $exe) }
            $log = {{Q(log)}}; $failed = {{Q(failed)}}; $finished = {{Q(finished)}}; $pkg = {{Q(package)}}; $waits = @({{string.Join(", ", waits)}})
            $new = [IO.Path]::Combine($work, 'new'); $old = [IO.Path]::Combine($work, 'old'); $done = [IO.Path]::Combine($work, 'done'); $clear = [IO.Path]::Combine($work, 'clear')
            function Write-Step($text) { try { [IO.File]::AppendAllText($log, (Get-Date -Format s) + ' ' + $text + "`r`n") } catch { } }
            function Get-Names($file) {
              $f = [IO.Path]::Combine($work, $file)
              if (-not [IO.File]::Exists($f)) { return @() }
              @([IO.File]::ReadAllLines($f, [Text.Encoding]::UTF8) | Where-Object { $_ })
            }
            # a list of the plan: whole only with its end line (a power cut can leave one empty or cut short)
            function Get-List($file) {
              $l = @(Get-Names $file)
              if (-not $l.Count -or $l[-1] -cne {{Q(ListEnd)}}) { throw "$file is missing or incomplete" }
              @($l | Select-Object -First ($l.Count - 1))
            }
            # the files the update put in that are not the bytes the plan names (a power cut can leave one empty)
            function Get-Damaged {
              $sha = [Security.Cryptography.SHA256]::Create()
              foreach ($line in $sums) {
                $n = $line.Substring(66); $have = ''
                try { $s = [IO.File]::OpenRead((Join-Name $app $n)); try { $have = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString('x2') }) } finally { $s.Dispose() } } catch { }
                if ($have -ne $line.Substring(0, 64)) { $n }
              }
            }
            function Clear-Work {
              try { if ((Test-File $finish) -and [IO.File]::ReadAllText($finish).Contains({{Q(FinishMark)}})) { [IO.File]::Delete($finish) } } catch { }
              try { [IO.Directory]::Delete($work, $true) } catch { Write-Step "remove $work`: $($_.Exception.GetBaseException().Message)" }
            }
            function Join-Name($root, $name) { [IO.Path]::Combine($root, $name.Replace('/', '\')) }
            function Test-File($path) { [IO.File]::Exists($path) }
            function Test-Any($path) { [IO.File]::Exists($path) -or [IO.Directory]::Exists($path) }
            function Move-File($from, $to) {
              [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to))
              for ($i = 0; ; $i++) {
                try { [IO.File]::Move($from, $to); return }
                catch {
                  Write-Step "move $from to $to`: $($_.Exception.GetBaseException().Message)"
                  if ($i -ge $waits.Count) { throw }
                  Start-Sleep -Milliseconds $waits[$i]
                }
              }
            }
            # the folders a moved file leaves empty, up to the app's own (never one that holds anything)
            function Remove-Empty($file) {
              $d = [IO.Path]::GetDirectoryName($file)
              while ($d.Length -gt $app.Length) { try { [IO.Directory]::Delete($d) } catch { break }; $d = [IO.Path]::GetDirectoryName($d) }
            }
            function Start-App {
              try {
                $start = New-Object Diagnostics.ProcessStartInfo $exe
                $start.WorkingDirectory = [IO.Path]::GetDirectoryName($exe)
                [void][Diagnostics.Process]::Start($start)
                Write-Step "started $exe"
              } catch { Write-Step "could not start $exe`: $($_.Exception.GetBaseException().Message)"; $script:code = 1 }
            }
            if ($AppPid -gt 0) { try { Wait-Process -Id $AppPid -ErrorAction SilentlyContinue } catch { } }
            $code = 0; $left = $false; $lock = $null; $damaged = @()
            # while the folder is between two versions, a file in it says how to finish should the app not start
            $finish = [IO.Path]::Combine($app, {{Q(FinishName(true))}})
            $aside = @(); if ([IO.Directory]::Exists($old)) { $aside = @([IO.Directory]::EnumerateFiles($old, '*', 'AllDirectories') | ForEach-Object { $_.Substring($old.Length + 1).Replace('\', '/') }) }
            if (-not (Test-File ([IO.Path]::Combine($work, 'swap.txt'))) -and -not $aside.Count -and -not (Test-File $done) -and -not (Test-File $clear)) {
              Write-Step "nothing to install in $work"; if ($Mode) { Start-App }; exit $code
            }
            try { $lock = [IO.File]::Open([IO.Path]::Combine($work, 'lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
            catch { Write-Step "another updater is at work in $work`: nothing done"; exit 0 }
            # ended while it cleared its folder: nothing in it is needed any more
            if (Test-File $clear) { $lock.Dispose(); Clear-Work; Write-Step "cleared $work"; if ($Mode) { Start-App }; exit $code }
            # Nothing is touched unless the plan is whole: every list with its end line, and every file that is
            # aside in "old" named by one. (The lists are flushed to the disk before the first move, so this is
            # for a disk that did not keep them all the same.)
            $bad = ''
            try {
              $swap = Get-List 'swap.txt'; $put = Get-List 'put.txt'; $drop = Get-List 'drop.txt'; $keep = Get-List 'keep.txt'; $sums = Get-List 'sums.txt'
              $named = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
              foreach ($n in @($swap) + @($drop)) { [void]$named.Add($n) }
              $stray = @($aside | Where-Object { -not $named.Contains($_) })
              if ($stray.Count) { $bad = "its lists do not name $(@($stray | Select-Object -First 3) -join ', ') in $old" }
            } catch { $bad = "its list $($_.Exception.GetBaseException().Message)" }
            if ($bad) {
              $text = "The update was cut off and cannot be finished (was the PC switched off in the middle of it?). Nothing was touched. " +
                      "Download the new version from the release page into a new, empty folder."
              Write-Step "not updated: $bad; the old version's files that were moved aside are in $old and the new ones in $new"
              try { [IO.File]::WriteAllText($failed, "$app`n$text`n`n$log`n") } catch { }
              try { [Console]::Error.WriteLine($text) } catch { }
              $lock.Dispose(); Start-App; exit 1
            }
            try {
              if (Test-File $done) { if ($Mode) { $damaged = @(Get-Damaged) } }
              else {
                try {
                  foreach ($n in $put) {
                    if ((Test-File (Join-Name $new $n)) -and (Test-Any (Join-Name $app $n))) { throw "$(Join-Name $app $n) appeared after the update was prepared, and the new version has a file of that name. Move it somewhere else and update again" }
                  }
                  if (-not (Test-Any $finish)) {
                    [IO.File]::WriteAllText($finish, "@echo off`r`nrem {{FinishMark}} This finishes it, or puts the old version back.`r`nrem (the updater deletes this file at its end: (goto) ends the batch first, the rest of the line still runs)`r`n(goto) 2>nul & powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"%~dp0{{WorkName}}\{{ScriptName(true)}}`" 0 resume || pause`r`n", [Text.Encoding]::ASCII)
                  }
                  foreach ($n in $swap) {
                    $f = Join-Name $app $n; $s = Join-Name $new $n; $o = Join-Name $old $n
                    if (Test-File $s) {
                      if (Test-File $f) { if (Test-File $o) { throw "$f is there twice: it was moved aside already" }; Move-File $f $o }
                      Move-File $s $f
                    }
                  }
                  foreach ($n in $put) { $s = Join-Name $new $n; if (Test-File $s) { Move-File $s (Join-Name $app $n) } }
                  foreach ($n in $drop) { $f = Join-Name $app $n; $o = Join-Name $old $n; if ((Test-File $f) -and -not (Test-File $o)) { Move-File $f $o } }
                  foreach ($n in @($swap) + @($put)) { if (-not (Test-File (Join-Name $app $n))) { throw "$n is not in place" } }
                  # taken up again after a cut: are the files that went in the plan's, byte for byte?
                  if ($Mode) { $lost = @(Get-Damaged); if ($lost.Count) { throw "the new version's $($lost -join ', ') did not come through whole (was the PC switched off in the middle of the update?)" } }
                  [IO.File]::WriteAllText($done, '')
                }
                catch {
                  $why = $_
                  Write-Step "undoing: $($_.Exception.GetBaseException().Message)"
                  # back to the old version, the program first, by moves alone: an undo that is cut off can be run again
                  $back = @($put); [array]::Reverse($back)
                  foreach ($n in $back) {
                    $f = Join-Name $app $n
                    try { if ((Test-File $f) -and -not (Test-File (Join-Name $new $n))) { Move-File $f (Join-Name $new $n); Remove-Empty $f } }
                    catch { Write-Step "take out $n`: $($_.Exception.GetBaseException().Message)" }
                  }
                  $back = @($swap); [array]::Reverse($back)
                  foreach ($n in $back) {
                    $f = Join-Name $app $n; $s = Join-Name $new $n; $o = Join-Name $old $n
                    try {
                      if (Test-File $o) {
                        if ((Test-File $f) -and -not (Test-File $s)) { Move-File $f $s }
                        if (-not (Test-File $f)) { Move-File $o $f }
                      }
                    }
                    catch { Write-Step "put back $n`: $($_.Exception.GetBaseException().Message)" }
                  }
                  foreach ($n in $drop) {
                    $f = Join-Name $app $n; $o = Join-Name $old $n
                    try { if ((Test-File $o) -and -not (Test-File $f)) { Move-File $o $f } } catch { Write-Step "put back $n`: $($_.Exception.GetBaseException().Message)" }
                  }
                  if ([IO.Directory]::Exists($old)) { $left = @([IO.Directory]::EnumerateFiles($old, '*', 'AllDirectories')).Count -gt 0 }
                  throw $why
                }
              }
              # done: the old version's files in "old" are no longer needed; only the tidying is left
              foreach ($line in $keep) {
                $n, $k = $line.Split("`t")
                $o = Join-Name $old $n
                if (Test-File $o) {
                  # never over a file that has taken that name since
                  $to = $k; for ($i = 2; Test-Any (Join-Name $app $to); $i++) { $to = "$k.$i" }
                  try {
                    Move-File $o (Join-Name $app $to)
                    [IO.File]::AppendAllText([IO.Path]::Combine($work, 'kept.txt'), "$n`t$to`n")
                  } catch { Write-Step "keep $n`: $($_.Exception.GetBaseException().Message)" }
                }
              }
              $kept = @(Get-Names 'kept.txt')
              foreach ($n in $drop) { Remove-Empty (Join-Name $app $n) }
              Write-Step "updated $app`: $($swap.Count) files replaced, $($put.Count) new, $($drop.Count) of the old version's removed, $($kept.Count) changed by you kept"
              if ($Mode -or $kept.Count) { try { [IO.File]::WriteAllText($finished, (@($(if ($Mode) { 'resumed' } else { 'updated' })) + $kept -join "`n") + "`n") } catch { } }
              try { if ($pkg -and (Test-File $pkg)) { [IO.File]::Delete($pkg) } } catch { }
              # found after "done" (the old files may be half deleted by now: no way back): the file is named
              if ($damaged.Count) { throw "the update is in, but $($damaged -join ', ') did not come through whole (was the PC switched off in the middle of it?). Download the new version from the release page again" }
            }
            catch {
              $code = 1
              $text = $_.Exception.GetBaseException().Message -replace '\s+', ' '
              if ($left) { $text += " (some of the old version's files could not be put back: they are in $old)" }
              $users = ''
              try { $users = @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($app + '\', 'OrdinalIgnoreCase') } | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', ' } catch { }
              Write-Step "not updated: $text (running from the folder: $users)"
              try { [IO.File]::WriteAllText($failed, "$app`n$text`n$users`n$log`n") } catch { }
            }
            # a copy the player changed that could not be moved to its kept name is still in "old": nothing is cleared
            # (the next start runs this again); it is theirs and the only one
            $waiting = @()
            try { $waiting = @($keep | ForEach-Object { $_.Split("`t")[0] } | Where-Object { Test-File (Join-Name $old $_) }) } catch { $waiting = @('?') }
            if ($waiting.Count) { $code = 1; Write-Step "your changed copy of $($waiting -join ', ') is still in $old`: it is put beside the new file at the next start" }
            if (-not $left -and -not $waiting.Count) {
              # from here on nothing in the folder is needed: noted first, so a cut inside the clearing is taken up again
              try {
                [IO.File]::WriteAllText($clear, '')
                foreach ($d in @($old, $new)) { if ([IO.Directory]::Exists($d)) { [IO.Directory]::Delete($d, $true) } }
              } catch { Write-Step "clear $work`: $($_.Exception.GetBaseException().Message)" }
              $lock.Dispose()
              Clear-Work
            } else { $lock.Dispose() }
            Start-App
            exit $code
            {{ScriptEnd}}

            """.ReplaceLineEndings("\r\n");
    }
}
