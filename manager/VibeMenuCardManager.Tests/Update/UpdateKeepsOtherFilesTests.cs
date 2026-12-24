// Aether Card Manager, GPL-3.0-or-later.
// Rudger's report (2026-12-22): up to 0.3 beta 6 an update renamed the whole app folder to <folder>.old and the next
// one deleted that, and the Windows package has no folder of its own, so a player who unpacked it next to their own
// files had them moved away by one update and deleted by the next. An update now replaces and removes only the files
// the Card Manager's own lists name: every other file in the folder stays exactly where it is, update after update,
// also when an update fails and is undone, and an earlier version's <folder>.old is never touched.
using System.IO.Compression;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Tests.Update;

public class UpdateKeepsOtherFilesTests
{
    static string U(string p) => p.Replace('\\', '/');
    const string GitSh = @"C:\Program Files\Git\bin\sh.exe";
    static string Sh => OperatingSystem.IsWindows() ? GitSh : "/bin/sh";

    /// <summary>The files of a `version` package: some in every version with other contents (the program among them),
    /// one that is the same in every version, one only in this one, one alone in a folder only this one has; and the
    /// package's list of them.</summary>
    static string Source(string root, string version)
    {
        string src = Path.Combine(root, "src-" + version, "AetherCardManager");
        var files = new Dictionary<string, string>
        {
            ["version.txt"] = version, ["NOTICE.txt"] = "notice " + version, ["release/autoboot.iso"] = "menu " + version,
            ["release/BGM.MUS"] = "music " + version, ["AetherCardManager.dll"] = "program " + version, ["LICENSES/gpl.txt"] = "the same in every version",
            [$"lib/only-{version}.dll"] = "a file only " + version + " has", [$"retired-{version}/data.bin"] = "a folder only " + version + " has",
        };
        foreach (var (rel, text) in files)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(src, rel))!);
            File.WriteAllText(Path.Combine(src, rel), text);
        }
        WriteList(src);
        return src;
    }

    /// <summary>The list as unixpack.py writes it: "&lt;sha256&gt;  &lt;path&gt;" for every file but the list.</summary>
    static void WriteList(string dir) =>
        File.WriteAllText(Path.Combine(dir, AppUpdate.ManifestName),
            string.Concat(AppUpdate.Files(dir).Where(f => f != AppUpdate.ManifestName).Select(f => AppUpdate.Sha(Path.Combine(dir, f)) + "  " + f + "\n")));

    /// <summary>A package of `version` as package.ps1 makes the Windows one: a zip with one folder of its own inside.</summary>
    static string Package(string root, string version)
    {
        string zip = Path.Combine(root, $"AetherCardManager-win-x64-{version}.zip");
        ZipFile.CreateFromDirectory(Source(root, version), zip, CompressionLevel.Fastest, includeBaseDirectory: true);
        return zip;
    }

    /// <summary>The player's folder: `version` unpacked into it by hand, the zip's own folder not kept (the worst
    /// case: the Card Manager's files loose among the player's), and the player's own files.</summary>
    static (string App, Dictionary<string, string> Mine) Folder(string root, string version)
    {
        string app = Path.Combine(root, "Saturn [my games]");
        string unzip = Path.Combine(root, "unzip");
        ZipFile.ExtractToDirectory(Package(root, version), unzip);
        Directory.Move(Path.Combine(unzip, "AetherCardManager"), app);
        var mine = new Dictionary<string, string>
        {
            ["notes.txt"] = "my notes",
            [Path.Combine("My discs", "Game (USA).cue")] = "my disc image",
            [Path.Combine("My discs", "saves", "game.bup")] = "my save",
            [Path.Combine("release", "my theme.txt")] = "a file of mine inside one of the app's folders",
            [Path.Combine("lib", "mine.dll")] = "and another",
        };
        foreach (var (rel, text) in mine)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(app, rel))!);
            File.WriteAllText(Path.Combine(app, rel), text);
        }
        return (app, mine);
    }

    static void InPlace(string app, Dictionary<string, string> mine, string after)
    {
        foreach (var (rel, text) in mine)
        {
            Assert.True(File.Exists(Path.Combine(app, rel)), $"{after}: {rel} is no longer in the player's folder");
            Assert.Equal(text, File.ReadAllText(Path.Combine(app, rel)));
        }
    }

    /// <summary>Every file of `version` is in the folder and none of any other version, and nothing of the updater's.</summary>
    static void IsVersion(string app, string version)
    {
        Assert.Equal(version, File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Equal("menu " + version, File.ReadAllText(Path.Combine(app, "release", "autoboot.iso")));
        Assert.Equal("program " + version, File.ReadAllText(Path.Combine(app, "AetherCardManager.dll")));
        Assert.Equal("notice " + version, File.ReadAllText(Path.Combine(app, "NOTICE.txt")));
        Assert.Equal([$"only-{version}.dll"], Directory.GetFiles(Path.Combine(app, "lib"), "only-*").Select(Path.GetFileName));
        Assert.Equal([$"retired-{version}"], Directory.GetDirectories(app, "retired-*").Select(Path.GetFileName));
        Assert.True(AppUpdate.Manifest(app)!.ContainsKey($"lib/only-{version}.dll"));
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)), "the updater's own folder is still there");
        var left = new[] { AppUpdate.FinishName(true), AppUpdate.FinishName(false) }.Where(n => File.Exists(Path.Combine(app, n))).ToList();
        Assert.True(left.Count == 0, "the finish file is still there: " + string.Join(" | ", left.Select(n => n + " = [" + File.ReadAllText(Path.Combine(app, n)) + "]")) + ShSays(app, left));
    }

    /// <summary>The stand-in for the app the updater starts again: it notes each time it ran.</summary>
    static string Restarted(string root, bool powershell)
    {
        string exe = Path.Combine(root, powershell ? "app.cmd" : "app.sh");
        // written once: a second update in the same folder finds it, maybe still open from the start the first gave it
        if (!File.Exists(exe)) File.WriteAllText(exe, powershell ? "@echo ran>> \"%~dp0restarted.txt\"\r\n" : "#!/bin/sh\necho ran >>\"$(dirname \"$0\")/restarted.txt\"\n");
        // the updater starts it as a program: on Linux that takes the executable bit (Rudger: "Permission denied" without)
        if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(exe, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        return exe;
    }

    // Seen once on the Windows runner (83389f2, A_shipped_file_the_player_changed_is_kept, its second Prepare): "The
    // process cannot access the file ...\app.cmd because it is being used by another process". The update before had
    // just started the stand-in, and the test wrote the same text into it again while it was still open.
    [Fact]
    public void The_stand_in_app_still_open_from_the_update_before_is_left_as_it_is()
    {
        using var t = new TempCard();
        string exe = Restarted(t.Dir, OperatingSystem.IsWindows()), text = File.ReadAllText(exe);
        using (new FileStream(exe, FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal(exe, Restarted(t.Dir, OperatingSystem.IsWindows()));
        Assert.Equal(text, File.ReadAllText(exe));
    }

    static void WaitFor(string file)
    {
        for (int i = 0; i < 100 && !File.Exists(file); i++) Thread.Sleep(100);
        Assert.True(File.Exists(file), file + " was not made: the app was not started again");
    }

    /// <summary>The stand-in app's note, deleted once it has let go of it.</summary>
    static void Forget(string file)
    {
        for (int i = 0; ; i++)
        {
            try { File.Delete(file); return; }
            catch (IOException) when (i < 100) { Thread.Sleep(100); }
        }
    }

    /// <summary>What the app does before it closes for an update: the package staged in the folder, the updater script
    /// written into the updater's folder, the plan. `hooks`: the script gets points where a test can end it as a kill
    /// or a power cut would (KILL_AT: at the n-th of them; KILL_COUNT: the file they are counted in), and nothing else
    /// is changed in it.</summary>
    static AppUpdate.UpdatePlan Prepare(string root, string app, bool powershell, string package, int[]? waits = null, bool hooks = false)
    {
        string staged = AppUpdate.Stage(package, app), exe = Restarted(root, powershell);
        Func<string, string> p = powershell ? s => s : U;
        string script = AppUpdate.Script(powershell, p(app), p(exe), p(Path.Combine(root, "update.log")), p(Path.Combine(root, "failed.txt")), p(Path.Combine(root, "finished.txt")),
                                         p(package), waits ?? [50, 50]);
        if (hooks) script = powershell ? Hook(Hook(Hook(Hook(script,
                "$ErrorActionPreference = 'Stop'", "$ErrorActionPreference = 'Stop'\r\nfunction Test-Kill { if ($env:KILL_AT) { $c = 1 + [int](Get-Content -LiteralPath $env:KILL_COUNT -ErrorAction SilentlyContinue); Set-Content -LiteralPath $env:KILL_COUNT $c; if ($c -eq [int]$env:KILL_AT) { [Environment]::Exit(9) } } }"),
                "try { [IO.File]::Move($from, $to); return }", "Test-Kill; try { [IO.File]::Move($from, $to); return }"),
                "[IO.File]::WriteAllText($done, '')", "Test-Kill; [IO.File]::WriteAllText($done, '')"),
                "try { [IO.Directory]::Delete($work, $true) }", "Test-Kill; try { [IO.Directory]::Delete($work, $true) }")
            : Hook(Hook(Hook(Hook(script,
                "#!/bin/sh\n", "#!/bin/sh\nkillpoint() { [ -n \"$KILL_AT\" ] || return 0; c=$(( $(cat \"$KILL_COUNT\" 2>/dev/null || echo 0) + 1 )); echo $c >\"$KILL_COUNT\"; [ \"$c\" != \"$KILL_AT\" ] || kill -9 $$; }\n"),
                "move() { mkdir -p", "move() { killpoint; mkdir -p"),
                ": >\"$work/done\"", "killpoint; : >\"$work/done\""),
                "wipe() { if grep", "wipe() { killpoint; if grep");
        AppUpdate.WriteScript(Path.Combine(Path.GetDirectoryName(staged)!, AppUpdate.ScriptName(powershell)), script, powershell);
        return AppUpdate.Plan(app, staged);
    }

    static string Hook(string script, string at, string with)
    {
        Assert.True(script.Split(at).Length == 2, "the script has not exactly one: " + at);
        return script.Replace(at, with);
    }

    /// <summary>`start` (AppUpdate.StartInfo, as the app makes it) run to its end; the exit code. sh on Windows is
    /// Git's. `path`: a folder of stand-in commands put first in sh's PATH.</summary>
    static int Run(System.Diagnostics.ProcessStartInfo start, string? cwd = null, string? path = null, int killAt = 0, string? count = null)
    {
        bool sh = start.FileName == "/bin/sh";
        if (sh)
        {
            var args = start.ArgumentList.Select(U).ToList();
            start.ArgumentList.Clear();
            start.FileName = Sh;
            if (path != null)
                foreach (string a in new[] { "-c", "chmod +x \"$1\"/*; PATH=\"$(cd \"$1\" && pwd):$PATH\"; shift; exec sh \"$@\"", "sh", U(path) }) start.ArgumentList.Add(a);
            foreach (string a in args) start.ArgumentList.Add(a);
        }
        if (cwd != null) start.WorkingDirectory = cwd;
        if (killAt != 0) { start.Environment["KILL_AT"] = killAt.ToString(); start.Environment["KILL_COUNT"] = sh ? U(count!) : count!; }
        using var proc = System.Diagnostics.Process.Start(start)!;
        Assert.True(proc.WaitForExit(120_000));
        return proc.ExitCode;
    }

    /// <summary>The prepared update's updater run as the app starts it when its window has closed.</summary>
    static int RunUpdater(string app, bool powershell, string? cwd = null, string? path = null, int killAt = 0, string? count = null, bool resume = false) =>
        Run(AppUpdate.StartInfo(powershell, app, 0, resume), cwd, path, killAt, count);

    /// <summary>What Git's sh makes of a finish file that was left (Windows; said with a failure only).</summary>
    static string ShSays(string app, List<string> left)
    {
        if (left.Count == 0 || !OperatingSystem.IsWindows() || !File.Exists(GitSh)) return "";
        var start = new System.Diagnostics.ProcessStartInfo(GitSh) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        foreach (string a in new[] { "-c", "echo \"sh: $0 $BASH_VERSION; grep: $(command -v grep) $(grep --version 2>&1 | head -n 1); LANG=$LANG LC_ALL=$LC_ALL\"; f=\"$1/$2\"; ls -la \"$1\" 2>&1 | head -n 12; grep -q 'An update of the Aether Card Manager was cut off.' \"$f\"; echo \"grep exit $?\"; grep -c 'cut off' \"$f\"; od -c \"$f\" | head -n 4", "sh", U(app), left[0] }) start.ArgumentList.Add(a);
        using var p = System.Diagnostics.Process.Start(start)!;
        string said = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
        p.WaitForExit(20_000);
        return "\n" + said;
    }

    static string LogOf(string root) => File.Exists(Path.Combine(root, "update.log")) ? File.ReadAllText(Path.Combine(root, "update.log")) : "no log";

    static void Skips(bool powershell)
    {
        if (powershell) Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        else Skip.IfNot(File.Exists(Sh), "no sh here");
        // GitHub's Windows runner: Git's sh there leaves the finish file at the clearing step (measured: gone with its
        // stderr on a pipe, which then holds the lock). The sh updater is the Linux and Mac one: the runner's Linux job runs it.
        if (!powershell) Skip.If(OperatingSystem.IsWindows() && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true",
                                 "Git's sh on the Windows runner: the sh updater is run by the Linux job");
    }

    static readonly string[] Swap03 = [AppUpdate.ManifestName, "NOTICE.txt", "release/BGM.MUS", "release/autoboot.iso", "version.txt", "AetherCardManager.dll"];

    [SkippableTheory]
    [InlineData(true)]      // the Windows updater (PowerShell)
    [InlineData(false)]     // the Linux one (sh)
    public void Two_updates_leave_the_players_own_files_where_they_are(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        // and what an update by 0.2 or earlier left beside it: the folder as it was, the player's files of then in it
        string old = app + ".old";
        Directory.CreateDirectory(Path.Combine(old, "release"));
        File.WriteAllText(Path.Combine(old, "NOTICE.txt"), "notice 0.1");
        File.WriteAllText(Path.Combine(old, "My older disc.cue"), "mine too");

        foreach (string next in new[] { "0.3", "0.4" })
        {
            string package = Package(t.Dir, next);
            Prepare(t.Dir, app, powershell, package);
            // a file of the player's is open in another program all through the update: nothing moves it or its folder
            using (new FileStream(Path.Combine(app, "My discs", "Game (USA).cue"), FileMode.Open, FileAccess.Read, FileShare.None))
                Assert.True(RunUpdater(app, powershell) == 0, LogOf(t.Dir));
            IsVersion(app, next);
            InPlace(app, mine, "after the update to " + next);
            Assert.Equal("mine too", File.ReadAllText(Path.Combine(old, "My older disc.cue")));
            Assert.Equal(["NOTICE.txt"], Directory.GetFiles(old, "NOTICE.txt").Select(Path.GetFileName));
            Assert.Null(AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt")));
            Assert.False(File.Exists(Path.Combine(t.Dir, "finished.txt")), "an update that went through has nothing to say");
            Assert.False(File.Exists(package), "the package is still in the temp folder after the update");
            WaitFor(Path.Combine(t.Dir, "restarted.txt"));
            Forget(Path.Combine(t.Dir, "restarted.txt"));
        }
        // the same version again: nothing differs, nothing is moved, the app is started again
        var plan = Prepare(t.Dir, app, powershell, Package(Path.Combine(t.Dir, "again"), "0.4"));
        Assert.Equal((0, 0, 0, 8), (plan.Swap.Count, plan.Put.Count, plan.Drop.Count, plan.Same));
        Assert.True(RunUpdater(app, powershell) == 0, LogOf(t.Dir));
        IsVersion(app, "0.4");
        InPlace(app, mine, "after an update that changes nothing");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Assert.Equal(["Saturn [my games]", "Saturn [my games].old"], Directory.GetDirectories(t.Dir, "Saturn*").Select(Path.GetFileName).Order());
        string notice = AppUpdate.OldFolderNotice(app)!;
        Assert.Contains(old, notice);
        Assert.Contains("1 file there is not the Card Manager's own (for example My older disc.cue)", notice);
    }

    [Fact]
    public void An_old_folder_with_only_the_previous_version_in_it_is_said_to_be_safe_to_delete_and_left_alone()
    {
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.3");
        Assert.Null(AppUpdate.OldFolderNotice(app));                              // none there
        Directory.CreateDirectory(app + ".old");
        File.WriteAllText(Path.Combine(app + ".old", "my own.txt"), "a folder of the player's with that name: not a Card Manager's");
        Assert.Null(AppUpdate.OldFolderNotice(app));
        Directory.CreateDirectory(Path.Combine(app + ".old", "release"));
        File.WriteAllText(Path.Combine(app + ".old", "release", "autoboot.iso"), "menu 0.2");
        File.WriteAllText(Path.Combine(app + ".old", "NOTICE.txt"), "notice 0.2");
        File.WriteAllText(Path.Combine(app + ".old", AppUpdate.ManifestName), "");
        File.Delete(Path.Combine(app + ".old", "my own.txt"));
        Assert.Contains("you can delete that folder", AppUpdate.OldFolderNotice(app));
        Assert.True(File.Exists(Path.Combine(app + ".old", "release", "autoboot.iso")));
    }

    [Fact]
    public void A_package_is_unpacked_inside_the_apps_folder_with_its_own_folder_lifted_and_checked_against_its_list()
    {
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        // the Linux package: <rid>/ at the top of a .tar.gz
        string rid = Path.Combine(t.Dir, "linux-x64"), tgz = Path.Combine(t.Dir, "AetherCardManager-linux-x64-0.3.tar.gz");
        string zip = Package(t.Dir, "0.3"), src = Path.Combine(t.Dir, "src-0.3", "AetherCardManager");
        string list = File.ReadAllText(Path.Combine(src, AppUpdate.ManifestName));
        Directory.Move(src, rid);
        using (var gz = new GZipStream(File.Create(tgz), CompressionLevel.Fastest))
            System.Formats.Tar.TarFile.CreateFromDirectory(rid, gz, includeBaseDirectory: true);
        foreach (string package in new[] { zip, tgz })
        {
            string staged = AppUpdate.Stage(package, app);
            Assert.Equal(Path.Combine(app, AppUpdate.WorkName, "new"), staged);
            Assert.Equal("0.3", File.ReadAllText(Path.Combine(staged, "version.txt")));
            Assert.Equal(list, File.ReadAllText(Path.Combine(staged, AppUpdate.ManifestName)));     // the package's own list, kept
        }
        Assert.False(Directory.Exists(app + ".update"));
        Assert.Throws<UpdateException>(() => AppUpdate.Stage(Path.Combine(t.Dir, "package.rar"), app));
        // a package whose list is not its files is not installed: no list, a file too many, a file too few
        foreach (string wrong in new[] { "no list", "extra", "missing" })
        {
            string again = Path.Combine(t.Dir, wrong, "AetherCardManager"), bad = Path.Combine(t.Dir, wrong + ".zip");
            ZipFile.ExtractToDirectory(zip, Path.Combine(t.Dir, wrong));
            if (wrong == "no list") File.Delete(Path.Combine(again, AppUpdate.ManifestName));
            if (wrong == "extra") File.WriteAllText(Path.Combine(again, "slipped in.dll"), "");
            if (wrong == "missing") File.Delete(Path.Combine(again, "NOTICE.txt"));
            ZipFile.CreateFromDirectory(again, bad, CompressionLevel.Fastest, includeBaseDirectory: true);
            var e = Assert.Throws<UpdateException>(() => AppUpdate.Stage(bad, app));
            Assert.Contains("not installed", e.Message);
        }
    }

    // The real-package run (2026-12-23): one unpacking in five ended "Access to the path ...\.aether-update\new\
    // AetherCardManager is denied". Windows does not rename a folder while any file in it is open, and something (a
    // virus scan, the indexer) opens freshly unpacked programs for a moment. Here a stand-in opens one for 0.6 seconds.
    [SkippableFact]
    public void A_scan_of_the_freshly_unpacked_files_does_not_stop_the_update()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "Windows' rule: a folder with an open file in it is not renamed");
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        string package = Package(t.Dir, "0.3"), inside = Path.Combine(app, AppUpdate.WorkName, "new", "AetherCardManager", "version.txt");
        // (opened at the moment the package is unpacked: a stand-in that raced the unpacking from a thread of its own
        // missed that moment four times on the runner, "the stand-in scan never got hold of the file")
        FileStream? scan = null;
        Timer? letGo = null;
        var took = System.Diagnostics.Stopwatch.StartNew();
        AppUpdate.AfterUnpackForTests = () =>
        {
            scan = new FileStream(inside, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            letGo = new Timer(_ => scan.Dispose(), null, 600, Timeout.Infinite);
        };
        try { Assert.Equal("0.3", File.ReadAllText(Path.Combine(AppUpdate.Stage(package, app), "version.txt"))); }
        finally { AppUpdate.AfterUnpackForTests = null; letGo?.Dispose(); scan?.Dispose(); }
        Assert.True(scan != null, "the stand-in scan never got hold of the file: nothing was tested");
        Assert.True(took.ElapsedMilliseconds >= 200, $"the rename was not refused while the file was open ({took.ElapsedMilliseconds} ms): nothing was tested");
    }

    // An AppImage's folder is a read-only mount, a folder under Program Files may not be the player's to write: said
    // before 1.2 GB are downloaded, not after.
    [Fact]
    public void A_folder_that_cannot_be_written_to_is_refused_before_the_download()
    {
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        AppUpdate.Installed(app);
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        // (a stand-in for a folder that takes no new folder: a file where the updater's own folder goes)
        File.WriteAllText(Path.Combine(app, AppUpdate.WorkName), "");
        var e = Assert.Throws<UpdateException>(() => AppUpdate.Installed(app));
        Assert.Contains("cannot be written to", e.Message);
        Assert.Contains("release page", e.Message);
    }

    // The package as package.ps1 really makes it: unixpack.py's list and its zip with one folder inside (Python on
    // this PC), then staged and planned by the Card Manager.
    [SkippableFact]
    public void A_package_made_by_unixpack_is_staged_with_the_list_unixpack_wrote()
    {
        string unixpack = Repo.P("manager/release/unixpack.py");
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        string src = Source(t.Dir, "0.3"), zip = Path.Combine(t.Dir, "AetherCardManager-win-x64-0.3.zip");
        string mine = File.ReadAllText(Path.Combine(src, AppUpdate.ManifestName));
        File.Delete(Path.Combine(src, AppUpdate.ManifestName));
        Directory.Move(src, Path.Combine(t.Dir, "win-x64"));
        foreach (string[] args in new string[][] { ["manifest", Path.Combine(t.Dir, "win-x64")], ["zip", Path.Combine(t.Dir, "win-x64"), zip, "AetherCardManager"] })
        {
            System.Diagnostics.Process? p = null;
            foreach (string python in new[] { "python", "python3" })        // Linux has it under the second name only
                try { p ??= System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(python, [unixpack, .. args]) { UseShellExecute = false, CreateNoWindow = true }); }
                catch (System.ComponentModel.Win32Exception) { }
            Skip.If(p == null, "no python here");
            Assert.True(p!.WaitForExit(60_000) && p.ExitCode == 0, "unixpack.py " + args[0]);
        }
        string wrote = File.ReadAllText(Path.Combine(t.Dir, "win-x64", AppUpdate.ManifestName));
        Assert.Equal(mine, wrote);                              // the tests' packages carry the list unixpack.py writes
        string staged = AppUpdate.Stage(zip, app);
        Assert.Equal("0.3", File.ReadAllText(Path.Combine(staged, "version.txt")));
        Assert.Equal(wrote, File.ReadAllText(Path.Combine(staged, AppUpdate.ManifestName)));
        var plan = AppUpdate.Plan(app, staged);
        Assert.Equal(Swap03, plan.Swap);
        Assert.Equal(["lib/only-0.2.dll", "retired-0.2/data.bin"], plan.Drop);
    }

    [Fact]
    public void The_plan_names_only_the_card_managers_files_the_list_first_and_the_program_last()
    {
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        var plan = AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, "0.3"), app));
        Assert.Equal(Swap03, plan.Swap);
        Assert.Equal(["lib/only-0.3.dll", "retired-0.3/data.bin"], plan.Put);
        Assert.Equal(["lib/only-0.2.dll", "retired-0.2/data.bin"], plan.Drop);
        Assert.Empty(plan.Keep);
        Assert.Equal(1, plan.Same);                             // LICENSES/gpl.txt: the same in both, not touched
        string work = Path.Combine(app, AppUpdate.WorkName);
        // each list ends with the line the script requires (a list a power cut emptied or cut short has none)
        Assert.Equal([.. plan.Swap, AppUpdate.ListEnd], File.ReadAllText(Path.Combine(work, "swap.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        Assert.Equal([.. plan.Put, AppUpdate.ListEnd], File.ReadAllText(Path.Combine(work, "put.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        Assert.Equal([.. plan.Drop, AppUpdate.ListEnd], File.ReadAllText(Path.Combine(work, "drop.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        Assert.Equal([.. plan.Keep.Select(f => f.Path + "\t" + f.Kept), AppUpdate.ListEnd], File.ReadAllText(Path.Combine(work, "keep.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        // and the hashes of what goes in, for the check when a cut-off update is taken up again
        Assert.Equal([.. plan.Swap.Concat(plan.Put).Select(f => AppUpdate.Sha(Path.Combine(work, "new", f)) + "  " + f), AppUpdate.ListEnd],
                     File.ReadAllText(Path.Combine(work, "sums.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        foreach (string rel in mine.Keys) Assert.DoesNotContain(rel.Replace('\\', '/'), plan.Swap.Concat(plan.Put).Concat(plan.Drop));
    }

    [Theory]
    [InlineData("no list")]                  // the folder has no list of the Card Manager's own files
    [InlineData("bad list")]                 // or one with a line that leaves the folder
    [InlineData("old list")]                 // or one of names alone (no release ever shipped one)
    [InlineData("file")]                     // a file of the player's has the name of one of the new version's
    [InlineData("folder")]                   // a folder of theirs has
    [InlineData("file for a folder")]        // a file of theirs where the new version has a folder
    public void An_update_that_could_touch_a_file_of_the_players_is_refused_with_nothing_changed(string what)
    {
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        string mineToo = what switch { "file" => Path.Combine("lib", "only-0.3.dll"), "folder" => Path.Combine("lib", "only-0.3.dll", "disc.cue"), "file for a folder" => "retired-0.3", _ => "more notes.txt" };
        Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(app, mineToo))!);
        File.WriteAllText(Path.Combine(app, mineToo), "mine");
        mine[mineToo] = "mine";
        if (what == "no list") File.Delete(Path.Combine(app, AppUpdate.ManifestName));
        if (what == "bad list") File.AppendAllText(Path.Combine(app, AppUpdate.ManifestName), new string('0', 64) + "  ../My other folder/thing.txt\n");
        if (what == "old list") File.WriteAllText(Path.Combine(app, AppUpdate.ManifestName), "NOTICE.txt\nversion.txt\n");
        string staged = AppUpdate.Stage(Package(t.Dir, "0.3"), app);
        var e = Assert.Throws<UpdateException>(() => AppUpdate.Plan(app, staged));
        if (what.EndsWith("list", StringComparison.Ordinal))
        {
            Assert.Contains("this copy cannot update itself", e.Message);
            Assert.Throws<UpdateException>(() => AppUpdate.Installed(app));
        }
        else Assert.Contains(Path.Combine(app, what == "folder" ? Path.GetDirectoryName(mineToo)! : mineToo), e.Message);
        Assert.Contains("new, empty folder", e.Message);
        Assert.False(File.Exists(Path.Combine(app, AppUpdate.WorkName, "swap.txt")), "there is a plan for the updater to carry out");
        AppUpdate.Unstage(app);
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        InPlace(app, mine, "after the refusal");
    }

    // Rudger's review (a): a file of the player's that takes a new file's name after the plan was made (the close was
    // cancelled, the app stayed open for hours) must not be replaced: the updater looks again before its first move.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void A_file_that_appears_under_a_new_files_name_after_the_plan_is_not_replaced(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"));
        string late = Path.Combine("lib", "only-0.3.dll");
        File.WriteAllText(Path.Combine(app, late), "mine, made after the plan");
        mine[late] = "mine, made after the plan";
        Assert.Equal(1, RunUpdater(app, powershell));
        InPlace(app, mine, "after the refused update");
        AppUpdate.Unstage(app);
        File.Delete(Path.Combine(app, late));
        IsVersion(app, "0.2");
        string said = AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt"))!;
        Assert.Contains("appeared after the update was prepared", said);
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
    }

    // Rudger's review (b): a shipped file the player changed (their own music under the shipped name BGM.MUS). The
    // list's SHA-256 shows it; a player's file is never lost: where the new version replaces it their copy is kept
    // beside it and they are told; where the new version does not change or no longer has that file, theirs stays.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void A_shipped_file_the_player_changed_is_kept(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        File.WriteAllText(Path.Combine(app, "release", "BGM.MUS"), "my own music");             // the new version replaces this one
        File.WriteAllText(Path.Combine(app, "LICENSES", "gpl.txt"), "my notes in a file that does not change");
        File.WriteAllText(Path.Combine(app, "retired-0.2", "data.bin"), "my change to a file the new version drops");
        File.WriteAllText(Path.Combine(app, "release", "BGM (your changed copy).MUS"), "a file of mine with the very name");
        mine[Path.Combine("LICENSES", "gpl.txt")] = "my notes in a file that does not change";
        mine[Path.Combine("retired-0.2", "data.bin")] = "my change to a file the new version drops";
        mine[Path.Combine("release", "BGM (your changed copy).MUS")] = "a file of mine with the very name";
        mine[Path.Combine("release", "BGM (your changed copy 2).MUS")] = "my own music";
        var plan = Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"));
        Assert.Equal([("release/BGM.MUS", "release/BGM (your changed copy 2).MUS")], plan.Keep);
        Assert.Equal(["lib/only-0.2.dll"], plan.Drop);
        Assert.True(RunUpdater(app, powershell) == 0, LogOf(t.Dir));
        Assert.Equal("music 0.3", File.ReadAllText(Path.Combine(app, "release", "BGM.MUS")));
        InPlace(app, mine, "after the update");
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        string said = AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt"))!;
        Assert.Equal("You had changed a file the update replaces. Your copy was kept: release/BGM.MUS is now the new version's, yours is release/BGM (your changed copy 2).MUS.", said);
        Assert.Null(AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt")));               // said once
        // and the next update leaves all of them alone: they are the player's files now
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.4"));
        Assert.True(RunUpdater(app, powershell) == 0, LogOf(t.Dir));
        Assert.Equal("music 0.4", File.ReadAllText(Path.Combine(app, "release", "BGM.MUS")));
        InPlace(app, mine, "after the next update");
    }

    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void A_kept_copy_never_lands_on_a_file_that_took_its_name_after_the_plan(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        File.WriteAllText(Path.Combine(app, "release", "BGM.MUS"), "my own music");
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"));
        string kept = Path.Combine("release", "BGM (your changed copy).MUS");
        File.WriteAllText(Path.Combine(app, kept), "made after the plan");
        mine[kept] = "made after the plan";
        mine[kept + ".2"] = "my own music";
        Assert.True(RunUpdater(app, powershell) == 0, LogOf(t.Dir));
        InPlace(app, mine, "after the update");
        Assert.Contains("yours is release/BGM (your changed copy).MUS.2", AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt")));
    }

    // The player's changed copy waits in the updater's folder for its move to the kept name. When that move cannot be
    // done (something holds the file), the updater's folder must not be cleared with the only copy in it: it stays,
    // nothing else clears it, and the next run puts the copy in place.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void A_kept_copy_that_cannot_be_put_in_place_stays_safe_until_it_can(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        File.WriteAllText(Path.Combine(app, "release", "BGM.MUS"), "my own music");
        string package = Package(t.Dir, "0.3"), work = Path.Combine(app, AppUpdate.WorkName), waiting = Path.Combine(work, "old", "release", "BGM.MUS");
        Prepare(t.Dir, app, powershell, package, hooks: powershell);
        int exit;
        if (powershell)
        {
            // ended just before that move (6 files replaced, 2 new, 2 removed, "done": step 18), then run again while the copy is held
            RunUpdater(app, powershell, killAt: 18, count: Path.Combine(t.Dir, "count.txt"));
            Assert.True(File.Exists(Path.Combine(work, "done")) && File.Exists(waiting), $"not the step before the kept copy's move: {string.Join(' ', Directory.GetFileSystemEntries(work).Select(Path.GetFileName))}\n{LogOf(t.Dir)}");
            using (new FileStream(waiting, FileMode.Open, FileAccess.Read, FileShare.Read))
                exit = RunUpdater(app, powershell, resume: true);
        }
        else exit = RunUpdater(app, powershell, path: FailingMv(t.Dir, "\"(your changed copy).MUS\""));
        Assert.NotEqual(0, exit);
        Assert.True(File.Exists(waiting), "the updater's folder was cleared with the player's only copy in it\n" + LogOf(t.Dir));
        Assert.Equal("my own music", File.ReadAllText(waiting));
        Assert.Equal("0.3", File.ReadAllText(Path.Combine(app, "version.txt")));         // the update itself is in
        Assert.True(AppUpdate.CutOff(app, powershell));
        Assert.Throws<UpdateException>(() => AppUpdate.Stage(package, app));
        AppUpdate.Unstage(app);
        Assert.Equal("my own music", File.ReadAllText(waiting));
        Assert.True(RunUpdater(app, powershell, resume: true) == 0, LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the update");
        Assert.Equal("my own music", File.ReadAllText(Path.Combine(app, "release", "BGM (your changed copy).MUS")));
        Assert.Contains("yours is release/BGM (your changed copy).MUS", AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt")));
    }

    /// <summary>Every file in the player's folder with its contents, but the updater's lock and its note of a try.</summary>
    static Dictionary<string, string> Snapshot(string app) =>
        AppUpdate.Files(app).Where(f => !f.StartsWith(AppUpdate.WorkName + "/lock", StringComparison.Ordinal) && f != AppUpdate.WorkName + "/resumed")
                 .ToDictionary(f => f, f => File.ReadAllText(Path.Combine(app, f)));

    /// <summary>An update with a file the player changed, ended as a power cut would end it at the script's `step`.</summary>
    string CutAt(TempCard t, bool powershell, int step, out string app, out Dictionary<string, string> mine)
    {
        (app, mine) = Folder(t.Dir, "0.2");
        File.WriteAllText(Path.Combine(app, "release", "BGM.MUS"), "my own music");
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"), hooks: true);
        RunUpdater(app, powershell, killAt: step, count: Path.Combine(t.Dir, "count.txt"));
        return Path.Combine(app, AppUpdate.WorkName);
    }

    // A power cut can leave the moves on the disk while a list written moments before them is empty or cut short
    // (Rudger, on Linux: program gone, the player's changed file gone, "finished" reported). The updater is stopped with
    // the program moved aside (the 12th step: the 6th file's new copy is not yet in), a list is damaged as the cut
    // would, and the next start runs the updater again: it must touch nothing and say so.
    [SkippableTheory]
    [InlineData(true, "lists intact")]
    [InlineData(true, "all four lists empty")]
    [InlineData(true, "keep.txt empty")]
    [InlineData(true, "swap.txt cut short")]
    [InlineData(true, "swap.txt gone")]
    [InlineData(false, "lists intact")]
    [InlineData(false, "swap.txt gone")]
    [InlineData(false, "all four lists empty")]
    [InlineData(false, "keep.txt empty")]
    [InlineData(false, "swap.txt cut short")]
    [InlineData(true, "keep.txt without its end line")]       // every name still there: only the end line says it is not whole
    [InlineData(false, "keep.txt without its end line")]
    public void A_list_the_power_cut_emptied_or_cut_short_is_not_trusted(bool powershell, string cut)
    {
        Skips(powershell);
        using var t = new TempCard();
        string work = CutAt(t, powershell, 12, out string app, out var mine), old = Path.Combine(work, "old");
        Assert.True(File.Exists(Path.Combine(old, "AetherCardManager.dll")) && !File.Exists(Path.Combine(app, "AetherCardManager.dll")), "not the step with the program moved aside\n" + LogOf(t.Dir));
        Assert.Equal("my own music", File.ReadAllText(Path.Combine(old, "release", "BGM.MUS")));
        if (cut == "all four lists empty") foreach (string l in new[] { "swap", "put", "drop", "keep" }) File.WriteAllText(Path.Combine(work, l + ".txt"), "");
        else if (cut == "keep.txt empty") File.WriteAllText(Path.Combine(work, "keep.txt"), "");
        else if (cut == "swap.txt gone") File.Delete(Path.Combine(work, "swap.txt"));
        else if (cut == "keep.txt without its end line")
        {
            var names = File.ReadAllLines(Path.Combine(work, "keep.txt")).Where(l => l.Length > 0).ToList();
            Assert.True(names.Count >= 2 && names[^1] == AppUpdate.ListEnd, "keep.txt names nothing to keep: " + string.Join("|", names));
            File.WriteAllText(Path.Combine(work, "keep.txt"), string.Concat(names.Take(names.Count - 1).Select(l => l + "\n")));
        }
        else if (cut == "swap.txt cut short") File.WriteAllText(Path.Combine(work, "swap.txt"), string.Concat(File.ReadAllText(Path.Combine(work, "swap.txt")).Split('\n').Take(2).Select(l => l + "\n")));
        var before = Snapshot(app);
        int exit = -1;
        Assert.True(AppUpdate.Recover(app, 0, s => exit = Run(s), powershell));
        if (cut == "lists intact")
        {
            // Rudger's first row: nothing damaged, so it is finished and the player's changed file kept
            Assert.True(exit == 0, LogOf(t.Dir));
            IsVersion(app, "0.3");
            InPlace(app, mine, "after the update");
            Assert.Equal("my own music", File.ReadAllText(Path.Combine(app, "release", "BGM (your changed copy).MUS")));
            WaitFor(Path.Combine(t.Dir, "restarted.txt"));
            Forget(Path.Combine(t.Dir, "restarted.txt"));
            return;
        }
        var after = Snapshot(app);
        Assert.True(before.Count == after.Count && before.All(f => after.TryGetValue(f.Key, out string? text) && text == f.Value),
                    $"the updater touched the folder though a list was damaged: gone [{string.Join(", ", before.Keys.Except(after.Keys))}] new [{string.Join(", ", after.Keys.Except(before.Keys))}]\n{LogOf(t.Dir)}");
        Assert.NotEqual(0, exit);
        Assert.Null(AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt")));              // nothing reported as finished
        Assert.Contains("Nothing was touched", File.ReadAllText(Path.Combine(t.Dir, "failed.txt")));
        InPlace(app, mine, "after the refused run");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Forget(Path.Combine(t.Dir, "restarted.txt"));
    }

    // The updater script itself can be the file the power cut emptied: the start-up check does not start it (the app
    // would exit and nothing would start it again).
    [Fact]
    public void A_script_the_power_cut_emptied_is_not_started_by_the_start_up_check()
    {
        using var t = new TempCard();
        string work = Path.Combine(t.Dir, AppUpdate.WorkName);
        Directory.CreateDirectory(Path.Combine(work, "old"));
        File.WriteAllText(Path.Combine(work, "old", "NOTICE.txt"), "the installed version's only copy");
        File.WriteAllText(Path.Combine(work, "swap.txt"), "NOTICE.txt\n" + AppUpdate.ListEnd + "\n");
        foreach (bool windows in new[] { true, false })
        {
            string script = Path.Combine(work, AppUpdate.ScriptName(windows));
            AppUpdate.WriteScript(script, AppUpdate.Script(windows, t.Dir, "app", "log", "failed", "finished", ""), windows);
            Assert.True(AppUpdate.ScriptWhole(t.Dir, windows));
            string whole = File.ReadAllText(script);
            foreach (string cut in new[] { "", whole[..(whole.Length / 2)] })
            {
                File.WriteAllText(script, cut);
                Assert.False(AppUpdate.ScriptWhole(t.Dir, windows));
                Assert.False(AppUpdate.Recover(t.Dir, 0, _ => Assert.Fail("a damaged script was started"), windows));
            }
            Assert.False(File.Exists(Path.Combine(work, "resumed")));
        }
    }

    // Ended while it cleared its own folder (everything in it is then no longer needed, which the script noted first):
    // the next start clears the rest, whatever is left of it, and a new update is not refused.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void An_updater_ended_while_it_cleared_its_folder_clears_the_rest_at_the_next_start(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        string work = CutAt(t, powershell, 19, out string app, out var mine), old = Path.Combine(work, "old");
        Assert.True(File.Exists(Path.Combine(work, "clear")), "not the step inside the clearing\n" + LogOf(t.Dir));
        // as if it had ended a moment earlier: a file of "old" not yet deleted, a list already gone
        Directory.CreateDirectory(old);
        File.WriteAllText(Path.Combine(old, "AetherCardManager.dll"), "program 0.2");
        File.Delete(Path.Combine(work, "swap.txt"));
        Assert.Null(AppUpdate.Blocked(app));
        Assert.True(AppUpdate.CutOff(app, powershell));
        int exit = -1;
        Assert.True(AppUpdate.Recover(app, 0, s => exit = Run(s), powershell));
        Assert.True(exit == 0, LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the update");
        Assert.Equal("my own music", File.ReadAllText(Path.Combine(app, "release", "BGM (your changed copy).MUS")));
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Forget(Path.Combine(t.Dir, "restarted.txt"));
    }

    // The lists are whole but do not name a file that is in "old" (a list that is wrong in a way no end line shows):
    // the updater's folder is not cleared with that file in it.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void The_updaters_folder_is_not_cleared_while_old_holds_a_file_no_list_names(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        string work = CutAt(t, powershell, 12, out string app, out var mine), old = Path.Combine(work, "old");
        string swap = File.ReadAllText(Path.Combine(work, "swap.txt"));
        Assert.Contains("AetherCardManager.dll\n", swap);
        File.WriteAllText(Path.Combine(work, "swap.txt"), swap.Replace("AetherCardManager.dll\n", ""));
        var before = Snapshot(app);
        Assert.NotEqual(0, RunUpdater(app, powershell, resume: true));
        Assert.True(File.Exists(Path.Combine(old, "AetherCardManager.dll")), "the installed program, in no list, was deleted with the updater's folder\n" + LogOf(t.Dir));
        Assert.Equal("program 0.2", File.ReadAllText(Path.Combine(old, "AetherCardManager.dll")));
        var after = Snapshot(app);                      // and nothing else was moved either: found before the first move
        Assert.True(before.Count == after.Count && before.All(f => after.TryGetValue(f.Key, out string? text) && text == f.Value),
                    $"gone [{string.Join(", ", before.Keys.Except(after.Keys))}] new [{string.Join(", ", after.Keys.Except(before.Keys))}]\n{LogOf(t.Dir)}");
        Assert.Contains("AetherCardManager.dll", LogOf(t.Dir));                 // which file: in the log, not on the screen
        InPlace(app, mine, "after the run");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Forget(Path.Combine(t.Dir, "restarted.txt"));
    }

    // A power cut can also leave a new file in place with its contents lost (empty). When a cut-off update is taken up
    // again, the files it put in are checked against the hashes of the plan before the old ones are deleted: before
    // "done" the update is undone; after it (the old files may be half deleted) the damaged file is named.
    [SkippableTheory]
    [InlineData(true, false)]
    [InlineData(false, false)]
    [InlineData(true, true)]
    [InlineData(false, true)]
    public void A_new_file_the_power_cut_left_empty_is_found_when_the_update_is_taken_up_again(bool powershell, bool done)
    {
        Skips(powershell);
        using var t = new TempCard();
        string work = CutAt(t, powershell, done ? 18 : 12, out string app, out var mine);
        Assert.Equal(done, File.Exists(Path.Combine(work, "done")));
        Assert.Equal("notice 0.3", File.ReadAllText(Path.Combine(app, "NOTICE.txt")));
        File.WriteAllText(Path.Combine(app, "NOTICE.txt"), "");
        Assert.True(RunUpdater(app, powershell, resume: true) != 0, "reported as finished with an empty file in place\n" + LogOf(t.Dir));
        Assert.Contains("NOTICE.txt", File.ReadAllText(Path.Combine(t.Dir, "failed.txt")));
        InPlace(app, mine, "after the run");
        if (!done)
        {
            IsVersion(app, "0.2");                                                          // undone: the old version is back, whole
            Assert.Equal("my own music", File.ReadAllText(Path.Combine(app, "release", "BGM.MUS")));
            Assert.Null(AppUpdate.TakeFinished(Path.Combine(t.Dir, "finished.txt")));
        }
        else Assert.Equal("my own music", File.ReadAllText(Path.Combine(app, "release", "BGM (your changed copy).MUS")));
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Forget(Path.Combine(t.Dir, "restarted.txt"));
    }

    // An update that cannot finish is undone: the new files that went in are taken out, the old ones put back, the app
    // started again and told why. The player's files are where they were all along.
    [SkippableTheory]
    [InlineData(true)]      // something holds one of the installed version's files
    [InlineData(false)]     // something holds one of the new version's
    public void A_file_that_cannot_be_moved_undoes_the_update_and_says_why(bool installed)
    {
        Skips(powershell: true);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        string package = Package(t.Dir, "0.3");
        Prepare(t.Dir, app, powershell: true, package);
        string held = Path.Combine(installed ? app : Path.Combine(app, AppUpdate.WorkName, "new"), "version.txt");
        using (new FileStream(held, FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal(1, RunUpdater(app, powershell: true, cwd: app));
        // a new file still held when the updater ended keeps the updater's folder there: the next update's Stage clears it
        Assert.Equal(!installed, Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        Assert.False(AppUpdate.CutOff(app));
        AppUpdate.Unstage(app);
        IsVersion(app, "0.2");
        InPlace(app, mine, "after the update that was undone");
        Assert.True(File.Exists(package), "the package is gone though the update did not go in: it would be downloaded again");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        string log = LogOf(t.Dir);
        Assert.Contains("not updated", log);
        Assert.Equal(3, log.Split('\n').Count(l => l.Contains("move " + held + " to", StringComparison.Ordinal)));   // tried again
        string said = AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt"))!;
        Assert.Contains("still the old version", said);
        Assert.Contains(app, said);
        Assert.Contains("update.log", said);
        Assert.Null(AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt")));                  // said once
    }

    // The Beta 5 report (2026-12-18): "Download & install" closed the window and nothing came back. An app started from
    // Explorer has its own folder as the working folder and the updater inherits it.
    [SkippableFact]
    public void The_updater_started_in_the_apps_own_folder_still_updates_it()
    {
        Skips(powershell: true);
        using var t = new TempCard();
        var (app, mine) = Folder(Path.Combine(t.Dir, "José's"), "0.2");        // and a folder with an accent and a quote
        Prepare(t.Dir, app, powershell: true, Package(t.Dir, "0.3"));
        Assert.True(RunUpdater(app, powershell: true, cwd: app) == 0, LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the update");
    }

    [SkippableFact]
    public void A_file_let_go_of_while_the_updater_waits_is_updated()
    {
        Skips(powershell: true);
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, powershell: true, Package(t.Dir, "0.3"), waits: [.. Enumerable.Repeat(200, 100)]);
        string log = Path.Combine(t.Dir, "update.log");
        var hold = new FileStream(Path.Combine(app, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read);
        var free = Task.Run(() => { for (int i = 0; i < 300 && !File.Exists(log); i++) Thread.Sleep(50); hold.Dispose(); });
        Assert.True(RunUpdater(app, powershell: true) == 0, LogOf(t.Dir));
        free.Wait();
        IsVersion(app, "0.3");
        Assert.Contains("move ", File.ReadAllText(log));
    }

    /// <summary>A stand-in mv for sh that cannot move to (or from) the path that ends in `failing`.</summary>
    static string FailingMv(string root, string failing)
    {
        string bin = Path.Combine(root, "bin");
        Directory.CreateDirectory(bin);
        File.WriteAllText(Path.Combine(bin, "mv"), "#!/bin/sh\ncase \"$2 $3\" in *" + (failing.StartsWith("/new", StringComparison.Ordinal) ? failing + "\\ *" : failing) +
                                                   ") echo \"mv: cannot move $2\" >&2; exit 1;; esac\nexec /bin/mv \"$@\"\n");
        return bin;
    }

    // The Linux updater: a move that fails part way (the first half of the new files are in) is undone the same way.
    [SkippableTheory]
    [InlineData("/new/release/autoboot.iso")]       // a new file does not go in
    [InlineData("/old/lib/only-0.2.dll")]           // one of the old version's does not step aside
    public void The_sh_updater_undoes_an_update_that_fails_part_way(string failing)
    {
        Skips(powershell: false);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, powershell: false, Package(t.Dir, "0.3"));
        Assert.Equal(1, RunUpdater(app, powershell: false, path: FailingMv(t.Dir, failing)));
        IsVersion(app, "0.2");
        InPlace(app, mine, "after the update that was undone");
        string said = AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt"))!;
        Assert.Contains("cannot move", said);
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
    }

    // Rudger's review (1): two updaters for one folder at once (a cancelled close and a second click, or the app open
    // twice) moved each other's files: 19 of his 20 runs broke the folder. Whatever starts them, one works at a time.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void Two_updaters_at_once_leave_one_good_update(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        for (int round = 0; round < 3; round++)
        {
            string root = Path.Combine(t.Dir, "r" + round);
            var (app, mine) = Folder(root, "0.2");
            Prepare(root, app, powershell, Package(root, "0.3"));
            var both = new[] { 0, 1 }.Select(_ => Task.Run(() => RunUpdater(app, powershell))).ToArray();
            Task.WaitAll(both);
            // One of them may be started so late that the other has finished and cleared the updater's folder, the
            // script with it: the shell then cannot open the script and says so with its own exit code (sh: 2), and
            // not one line of the updater has run (seen on the Linux runner, 2026-12-23: "cannot open ...update.sh",
            // "exit codes 2 and 0", one good update). That is no failed update: the program never reads the exit
            // code, and nothing is written for the player. Told apart from an updater that ran and failed: the
            // script is gone and the log has the one updater's lines only.
            bool lateStart = both.Count(b => b.Result == 0) == 1 && !File.Exists(Path.Combine(app, AppUpdate.WorkName, AppUpdate.ScriptName(powershell))) &&
                             !LogOf(root).Contains("another updater") && !LogOf(root).Contains("nothing to install");
            Assert.True(both.All(b => b.Result == 0) || lateStart, $"exit codes {both[0].Result} and {both[1].Result} (round {round})\n" + LogOf(root));
            IsVersion(app, "0.3");
            InPlace(app, mine, "after two updaters at once");
            Assert.False(File.Exists(Path.Combine(root, "failed.txt")), LogOf(root));
            WaitFor(Path.Combine(root, "restarted.txt"));
            Thread.Sleep(300);
            Assert.Single(File.ReadAllLines(Path.Combine(root, "restarted.txt")));          // and the app is started once
        }
    }

    // The late start of the test above, on purpose: the second updater is started when the first has finished and
    // cleared its folder. The shell cannot open the script (its own exit code, not the updater's); the folder stays
    // the good update, nothing is written for the player and the app is not started a second time.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void An_updater_started_after_the_other_one_finished_finds_no_script_and_changes_and_reports_nothing(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"));
        var late = AppUpdate.StartInfo(powershell, app, 0, false);                               // made while the script is there, as the app does
        Assert.Equal(0, RunUpdater(app, powershell));
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Assert.False(File.Exists(Path.Combine(app, AppUpdate.WorkName, AppUpdate.ScriptName(powershell))), "the script is still there: nothing was tested");
        string log = LogOf(t.Dir);
        int exit = Run(late);
        Assert.True(exit != 0, "a shell that cannot open its script was expected to say so");
        Assert.Equal(log, LogOf(t.Dir));                                                         // not one line of the updater ran
        Assert.False(File.Exists(Path.Combine(t.Dir, "failed.txt")), LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the late start");
        Thread.Sleep(300);
        Assert.Single(File.ReadAllLines(Path.Combine(t.Dir, "restarted.txt")));
    }

    // Seen on the Linux runner (2026-12-23): the second of two updaters waited for the first one's lock, the first
    // finished and cleared the folder meanwhile, and the second took the missing lists for a power cut's damage:
    // "cannot be taken up again", exit 1, a failure note and a second start of the app, after a good update. Here
    // the other updater runs to its end exactly between this one's first look and its lock (a stand-in mkdir).
    [SkippableFact]
    public void An_sh_updater_that_finds_the_other_one_finished_meanwhile_does_nothing_and_reports_no_failure()
    {
        Skips(false);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, false, Package(t.Dir, "0.3"));
        string bin = Path.Combine(t.Dir, "bin");
        Directory.CreateDirectory(bin);
        File.WriteAllText(Path.Combine(bin, "mkdir"), "#!/bin/sh\nfor a; do last=$a; done\nran=\"$(dirname \"$0\")/ran\"\n" +
            "case \"$last\" in */lock.d) if [ ! -e \"$ran\" ]; then : >\"$ran\"; /bin/sh \"${last%/lock.d}/" + AppUpdate.ScriptName(false) + "\" 0; fi;; esac\n" +
            "exec /bin/mkdir \"$@\"\n");
        int exit = RunUpdater(app, false, path: bin);
        Assert.True(File.Exists(Path.Combine(bin, "ran")), "the other updater never ran: nothing was tested");
        Assert.True(exit == 0, "exit " + exit + "\n" + LogOf(t.Dir));
        Assert.False(File.Exists(Path.Combine(t.Dir, "failed.txt")), LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the other updater finished meanwhile");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Thread.Sleep(300);
        Assert.Single(File.ReadAllLines(Path.Combine(t.Dir, "restarted.txt")));              // started once, by the one that updated
    }

    [SkippableFact]
    public void An_updater_does_nothing_while_another_holds_the_folder()
    {
        Skips(powershell: true);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        string package = Package(t.Dir, "0.3");
        Prepare(t.Dir, app, powershell: true, package);
        string work = Path.Combine(app, AppUpdate.WorkName);
        using (new FileStream(Path.Combine(work, "lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None))
        {
            Assert.Equal(0, RunUpdater(app, powershell: true));
            Assert.Contains("another updater is at work", LogOf(t.Dir));
            Assert.False(File.Exists(Path.Combine(t.Dir, "restarted.txt")));
            // and the app does not clear the folder under it either
            Assert.Contains("being installed right now", Assert.Throws<UpdateException>(() => AppUpdate.Stage(package, app)).Message);
            AppUpdate.Unstage(app);
            Assert.True(File.Exists(Path.Combine(work, "swap.txt")));
            Assert.False(AppUpdate.Recover(app, 0, _ => Assert.Fail("started a second updater")));
        }
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        InPlace(app, mine, "after the updater that did nothing");
    }

    // Rudger's review (3): an update cut off half way (the updater killed, the PC switched off) was never noticed. The
    // updater is ended at every one of its steps in turn, as a kill would end it. Whatever the step: no file of the
    // player's and no file of either version is lost; the updater's folder is not cleared while it holds the only copy
    // of an old file; the program goes in last; and the next start of the app finishes the update (the same script,
    // started by AppUpdate.Recover), also when that run is cut off again, and says so. `failing`: the update cannot
    // go through the first time and is cut off while it is being undone.
    [SkippableTheory]
    [InlineData(true, false)]
    [InlineData(true, true)]
    [InlineData(false, false)]
    [InlineData(false, true)]
    public void An_update_cut_off_at_any_step_is_finished_at_the_next_start(bool powershell, bool failing)
    {
        Skips(powershell);
        using var t = new TempCard();
        int steps = 0, recovered = 0;
        // every step where the script runs natively. Git's sh on Windows takes seconds a run (the sh script is the Linux
        // updater): there every fourth step, and every step when the tests run on Linux.
        int stride = !powershell && OperatingSystem.IsWindows() ? 4 : 1;
        for (int k = 1; ; k += stride)
        {
            string root = Path.Combine(t.Dir, "k" + k), count = Path.Combine(root, "count.txt");
            var (app, mine) = Folder(root, "0.2");
            string work = Path.Combine(app, AppUpdate.WorkName), package = Package(root, "0.3");
            File.WriteAllText(Path.Combine(app, "release", "BGM.MUS"), "my own music");
            Prepare(root, app, powershell, package, hooks: true);
            int exit;
            if (!failing) exit = RunUpdater(app, powershell, killAt: k, count: count);
            else if (powershell)
                using (new FileStream(Path.Combine(app, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read))
                    exit = RunUpdater(app, powershell, killAt: k, count: count);
            else exit = RunUpdater(app, powershell, path: FailingMv(root, "/old/version.txt"), killAt: k, count: count);
            if (exit == (failing ? 1 : 0)) { steps = k - 1; break; }                // it ran to its end: every step has had its turn
            Assert.True(exit is 9 or 137 or 2304, $"step {k}: exit {exit}\n{LogOf(root)}");       // PowerShell's Exit(9); kill -9 on Linux; and as Windows sees Git sh's
            string after = $"cut off at step {k}";

            // nothing is lost: the player's files are where they were, their music is somewhere, and so is every file of either version
            InPlace(app, mine, after);
            string kept = Path.Combine(app, "release", "BGM (your changed copy).MUS");
            Assert.Contains("my own music", new[] { Path.Combine(app, "release", "BGM.MUS"), Path.Combine(work, "old", "release", "BGM.MUS"), kept }.Where(File.Exists).Select(File.ReadAllText));
            // (once the script has noted "clear" the folder holds one whole version and nothing in the updater's is needed)
            bool clearing = File.Exists(Path.Combine(work, "clear"));
            foreach (string v in new[] { "0.2", "0.3" })
                foreach (string rel in new[] { "version.txt", "NOTICE.txt", "release/autoboot.iso", "AetherCardManager.dll", $"lib/only-{v}.dll", $"retired-{v}/data.bin" })
                    Assert.True(new[] { app, Path.Combine(work, "old"), Path.Combine(work, "new") }.Any(d => File.Exists(Path.Combine(d, rel)) && File.ReadAllText(Path.Combine(d, rel)).Contains(v)) ||
                                (v == "0.2" && (File.Exists(Path.Combine(work, "done")) || !Directory.Exists(work))) || File.Exists(Path.Combine(work, "clear")), $"{after}: {v}'s {rel} is nowhere");
            // the program is the last to go in: while it is the new one, everything else already is
            // (between its two moves it is in neither place: the finish file in the folder is for that moment)
            string program = Path.Combine(app, "AetherCardManager.dll");
            Assert.True(File.Exists(program) || File.Exists(Path.Combine(app, AppUpdate.FinishName(powershell))), after + ": no program and no finish file");
            if (!failing && File.Exists(program) && File.ReadAllText(program) == "program 0.3")
                foreach (string rel in Swap03.Where(f => f is not (AppUpdate.ManifestName or "release/BGM.MUS")))
                    Assert.Contains("0.3", File.ReadAllText(Path.Combine(app, rel)));

            if (clearing)
            {
                // cut off inside the clearing (the update was in, or undone): the next start clears the rest, and that is all
                recovered++;
                int cleared = -1;
                Assert.True(AppUpdate.Recover(app, 0, s => cleared = Run(s), powershell));
                Assert.True(cleared == 0 && !Directory.Exists(work), $"{after}: exit {cleared}\n{LogOf(root)}");
                WaitFor(Path.Combine(root, "restarted.txt"));
            }
            if (!AppUpdate.CutOff(app, powershell))
            {
                // cut off before the first move or after the last tidying: one whole version, and the next update goes through
                Assert.False(AppUpdate.Recover(app, 0, _ => Assert.Fail("nothing to recover"), powershell));
                string whole = File.ReadAllText(Path.Combine(app, "version.txt"));
                Assert.All(new[] { "NOTICE.txt", "release/autoboot.iso", "AetherCardManager.dll" }, rel => Assert.Contains(whole, File.ReadAllText(Path.Combine(app, rel))));
                if (whole == "0.2")
                {
                    Prepare(root, app, powershell, package);
                    Assert.True(RunUpdater(app, powershell) == 0, LogOf(root));
                }
            }
            else
            {
                recovered++;
                // the old version's files in the updater's folder are the only copy: nothing clears it
                Assert.Contains("cut off", Assert.Throws<UpdateException>(() => AppUpdate.Stage(package, app)).Message);
                AppUpdate.Unstage(app);
                Assert.True(File.Exists(Path.Combine(work, "swap.txt")), after + ": Unstage cleared the updater's folder");
                // at every third step a second cut too, early in the run that would finish it
                int again = -1;
                if (k % 3 == 0)
                {
                    File.Delete(count);
                    again = RunUpdater(app, powershell, killAt: 2, count: count, resume: true);
                    InPlace(app, mine, after + " and again");
                }
                if (AppUpdate.CutOff(app, powershell))
                {
                    // the next start of the app: the updater is run again, once, and the app exits for it
                    System.Diagnostics.ProcessStartInfo? start = null;
                    Assert.True(AppUpdate.Recover(app, 4242, s => start = s, powershell));
                    Assert.Equal(["4242", "resume"], start!.ArgumentList.TakeLast(2));
                    Assert.False(AppUpdate.Recover(app, 4242, _ => Assert.Fail("a second try at the same start-up"), powershell));
                    start.ArgumentList[^2] = "0";
                    Assert.True(Run(start) == 0, LogOf(root));
                }
                else Assert.True(again == 0, $"{after}: no longer cut off, and the second run ended {again}");     // only the clearing was left: it got done
                Assert.Contains("An update that was cut off has now been finished", AppUpdate.TakeFinished(Path.Combine(root, "finished.txt")));
            }
            IsVersion(app, "0.3");
            InPlace(app, mine, after + ", then finished");
            Assert.Equal("my own music", File.ReadAllText(kept));
            Assert.Equal("music 0.3", File.ReadAllText(Path.Combine(app, "release", "BGM.MUS")));
            WaitFor(Path.Combine(root, "restarted.txt"));
        }
        // 6 files replaced (two moves each), 2 new, 2 removed, "done", the kept copy, the clearing: every one had its turn
        Assert.True(steps >= (failing ? 17 : 19), $"only {steps} steps were cut");
        Assert.True(recovered >= (steps - 3) / stride, $"only {recovered} of {steps} cuts needed the recovery");
    }

    // Cut off between the two moves of a file the program needs to start, the app cannot start to finish the update (the real-package
    // run on Windows: 3 of its 31 steps). The file the updater leaves in the folder for that moment finishes it when started by hand.
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void The_finish_file_in_the_folder_finishes_a_cut_off_update(bool powershell)
    {
        Skips(powershell);
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        Prepare(t.Dir, app, powershell, Package(t.Dir, "0.3"), hooks: true);
        RunUpdater(app, powershell, killAt: 12, count: Path.Combine(t.Dir, "count.txt"));
        Assert.False(File.Exists(Path.Combine(app, "AetherCardManager.dll")), "not the step where the program is in neither place");
        string finish = Path.Combine(app, AppUpdate.FinishName(powershell));
        var start = powershell ? new System.Diagnostics.ProcessStartInfo("cmd.exe", ["/c", finish]) : new System.Diagnostics.ProcessStartInfo(Sh, [U(finish)]);
        start.UseShellExecute = false; start.CreateNoWindow = true; start.RedirectStandardError = true; start.RedirectStandardOutput = true;
        start.WorkingDirectory = app;                               // double-clicked in its folder
        using var p = System.Diagnostics.Process.Start(start)!;
        string said = p.StandardError.ReadToEnd() + p.StandardOutput.ReadToEnd();
        Assert.True(p.WaitForExit(120_000));
        Assert.True(said.Trim() == "", "the finish file said: " + said);
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the finish file");
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
    }

    // The state a cut-off update leaves, made by hand: the old version's file is only in the updater's folder.
    [Fact]
    public void The_updaters_folder_is_not_cleared_while_it_holds_the_only_copy_of_an_old_file_and_recovery_is_tried_once()
    {
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        string package = Package(t.Dir, "0.3"), work = Path.Combine(app, AppUpdate.WorkName), only = Path.Combine(work, "old", "version.txt");
        AppUpdate.Plan(app, AppUpdate.Stage(package, app));
        AppUpdate.WriteScript(Path.Combine(work, AppUpdate.ScriptName(OperatingSystem.IsWindows())), AppUpdate.Script(OperatingSystem.IsWindows(), app, "app", "log", "failed", "finished", ""), OperatingSystem.IsWindows());
        Assert.False(AppUpdate.CutOff(app));                                    // prepared, nothing moved: not cut off
        Assert.False(AppUpdate.Recover(app, 1, _ => Assert.Fail("nothing to recover")));
        Directory.CreateDirectory(Path.GetDirectoryName(only)!);
        File.Move(Path.Combine(app, "version.txt"), only);
        Assert.True(AppUpdate.CutOff(app));
        Assert.Contains("cut off", Assert.Throws<UpdateException>(() => AppUpdate.Stage(package, app)).Message);
        AppUpdate.Unstage(app);
        Assert.Equal("0.2", File.ReadAllText(only));
        int starts = 0;
        Assert.True(AppUpdate.Recover(app, 1, _ => starts++));
        Assert.False(AppUpdate.Recover(app, 1, _ => starts++));                 // once on its own: a start can never loop
        Assert.Equal(1, starts);
        Assert.Equal("0.2", File.ReadAllText(only));
        // and a start that cannot run the updater at all still starts the app
        File.Delete(Path.Combine(work, "resumed"));
        Assert.False(AppUpdate.Recover(app, 1, _ => throw new System.ComponentModel.Win32Exception("no shell here")));
    }

    [Fact]
    public void A_finished_update_has_nothing_to_say_but_what_it_kept_or_that_it_was_cut_off()
    {
        using var t = new TempCard();
        string note = Path.Combine(t.Dir, "finished.txt");
        Assert.Null(AppUpdate.TakeFinished(note));
        File.WriteAllText(note, "updated\n");
        Assert.Null(AppUpdate.TakeFinished(note));
        File.WriteAllText(note, "resumed\na.MUS\ta (your changed copy).MUS\nb/c.PAK\tb/c (your changed copy).PAK\n");
        string said = AppUpdate.TakeFinished(note)!;
        Assert.StartsWith("An update that was cut off has now been finished: this is the new version. You had changed 2 files the update replaces.", said);
        Assert.Contains("b/c.PAK is now the new version's, yours is b/c (your changed copy).PAK", said);
        Assert.False(File.Exists(note));
    }
}
