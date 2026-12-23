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

    /// <summary>The files of a `version` package: some in every version, one only in this one, one alone in a folder
    /// only this one has; and the package's list of them.</summary>
    static string Source(string root, string version)
    {
        string src = Path.Combine(root, "src-" + version, "AetherCardManager");
        var files = new Dictionary<string, string>
        {
            ["version.txt"] = version, ["NOTICE.txt"] = "notice " + version, ["release/autoboot.iso"] = "menu " + version,
            [$"lib/only-{version}.dll"] = "a file only " + version + " has", [$"retired-{version}/data.bin"] = "a folder only " + version + " has",
        };
        foreach (var (rel, text) in files)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(src, rel))!);
            File.WriteAllText(Path.Combine(src, rel), text);
        }
        File.WriteAllText(Path.Combine(src, AppUpdate.ManifestName), string.Concat(files.Keys.Append(AppUpdate.ManifestName).Order(StringComparer.Ordinal).Select(f => f + "\n")));
        return src;
    }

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

    /// <summary>Every file of `version` is in the folder and none of any other version.</summary>
    static void IsVersion(string app, string version)
    {
        Assert.Equal(version, File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Equal("menu " + version, File.ReadAllText(Path.Combine(app, "release", "autoboot.iso")));
        Assert.Equal([$"only-{version}.dll"], Directory.GetFiles(Path.Combine(app, "lib"), "only-*").Select(Path.GetFileName));
        Assert.Equal([$"retired-{version}"], Directory.GetDirectories(app, "retired-*").Select(Path.GetFileName));
        Assert.Contains($"lib/only-{version}.dll", AppUpdate.Manifest(app)!);
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)), "the updater's own folder is still there");
    }

    /// <summary>The stand-in for the app the updater starts again: it notes that it ran.</summary>
    static string Restarted(string root, bool powershell)
    {
        string exe = Path.Combine(root, powershell ? "app.cmd" : "app.sh");
        File.WriteAllText(exe, powershell ? "@echo ran> \"%~dp0restarted.txt\"\r\n" : "#!/bin/sh\necho ran >\"$(dirname \"$0\")/restarted.txt\"\n");
        // the updater starts it as a program: on Linux that takes the executable bit (Rudger: "Permission denied" without)
        if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(exe, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        return exe;
    }

    static void WaitFor(string file)
    {
        for (int i = 0; i < 100 && !File.Exists(file); i++) Thread.Sleep(100);
        Assert.True(File.Exists(file), file + " was not made: the app was not started again");
    }

    /// <summary>The updater script run to its end the way the app starts it, from `cwd`; the exit code. `path`: a
    /// folder of stand-in commands put first in sh's PATH.</summary>
    static int RunUpdater(string root, string app, bool powershell, string? cwd = null, int[]? waits = null, string? path = null)
    {
        string script = Path.Combine(root, powershell ? "update.ps1" : "update.sh"), exe = Restarted(root, powershell);
        string log = Path.Combine(root, "update.log"), failed = Path.Combine(root, "failed.txt");
        Func<string, string> p = powershell ? s => s : U;
        AppUpdate.WriteScript(script, AppUpdate.Script(powershell, powershell ? 0 : 99999999, p(app), p(exe), p(log), p(failed), waits ?? [50, 50]), powershell);
        var start = powershell ? new System.Diagnostics.ProcessStartInfo("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script])
                  : path == null ? new System.Diagnostics.ProcessStartInfo(Sh, [U(script)])
                  : new System.Diagnostics.ProcessStartInfo(Sh, ["-c", "chmod +x \"$1\"/*; PATH=\"$(cd \"$1\" && pwd):$PATH\" sh \"$2\"", "sh", U(path), U(script)]);
        start.UseShellExecute = false; start.CreateNoWindow = true; start.WorkingDirectory = cwd ?? root;
        using var proc = System.Diagnostics.Process.Start(start)!;
        Assert.True(proc.WaitForExit(120_000));
        return proc.ExitCode;
    }

    static string LogOf(string root) => File.Exists(Path.Combine(root, "update.log")) ? File.ReadAllText(Path.Combine(root, "update.log")) : "no log";

    static void Skips(bool powershell)
    {
        if (powershell) Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        else Skip.IfNot(File.Exists(Sh), "no sh here");
    }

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
            AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, next), app));
            // a file of the player's is open in another program all through the update: nothing moves it or its folder
            using (new FileStream(Path.Combine(app, "My discs", "Game (USA).cue"), FileMode.Open, FileAccess.Read, FileShare.None))
                Assert.True(RunUpdater(t.Dir, app, powershell) == 0, LogOf(t.Dir));
            IsVersion(app, next);
            InPlace(app, mine, "after the update to " + next);
            Assert.Equal("mine too", File.ReadAllText(Path.Combine(old, "My older disc.cue")));
            Assert.Equal(["NOTICE.txt"], Directory.GetFiles(old, "NOTICE.txt").Select(Path.GetFileName));
            Assert.Null(AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt")));
            WaitFor(Path.Combine(t.Dir, "restarted.txt"));
            // the stand-in app may still be writing its note: deleted once it lets go
            for (int i = 0; ; i++)
            {
                try { File.Delete(Path.Combine(t.Dir, "restarted.txt")); break; }
                catch (IOException) when (i < 100) { Thread.Sleep(100); }
            }
        }
        // the usual case, no file of the old version to remove (0.2 and 0.3 beta 6 differ in none): the same again
        Assert.Empty(AppUpdate.Plan(app, AppUpdate.Stage(Package(Path.Combine(t.Dir, "again"), "0.4"), app)).Drop);
        Assert.True(RunUpdater(t.Dir, app, powershell) == 0, LogOf(t.Dir));
        IsVersion(app, "0.4");
        InPlace(app, mine, "after an update that removes nothing");
        Assert.Equal(["Saturn [my games]", "Saturn [my games].old"], Directory.GetDirectories(t.Dir, "Saturn*").Select(Path.GetFileName).Order());
        string notice = AppUpdate.OldFolderNotice(app)!;
        Assert.Contains(old, notice);
        Assert.Contains("1 file there is not among this version's own files (for example My older disc.cue)", notice);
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
        File.Delete(Path.Combine(app + ".old", "my own.txt"));
        Assert.Contains("you can delete that folder", AppUpdate.OldFolderNotice(app));
        Assert.True(File.Exists(Path.Combine(app + ".old", "release", "autoboot.iso")));
    }

    [Fact]
    public void A_package_is_unpacked_inside_the_apps_folder_with_its_own_folder_lifted_and_its_files_listed()
    {
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        // the Linux package: <rid>/ at the top of a .tar.gz
        string src = Source(t.Dir, "0.3"), rid = Path.Combine(t.Dir, "linux-x64"), tgz = Path.Combine(t.Dir, "AetherCardManager-linux-x64-0.3.tar.gz");
        File.Delete(Path.Combine(src, AppUpdate.ManifestName));                 // a package without its list still gets one
        Directory.Move(src, rid);
        using (var gz = new GZipStream(File.Create(tgz), CompressionLevel.Fastest))
            System.Formats.Tar.TarFile.CreateFromDirectory(rid, gz, includeBaseDirectory: true);
        foreach (string package in new[] { Package(t.Dir, "0.3"), tgz })
        {
            string staged = AppUpdate.Stage(package, app);
            Assert.Equal(Path.Combine(app, AppUpdate.WorkName, "new"), staged);
            Assert.Equal("0.3", File.ReadAllText(Path.Combine(staged, "version.txt")));
            Assert.Equal(["NOTICE.txt", AppUpdate.ManifestName, "lib/only-0.3.dll", "release/autoboot.iso", "retired-0.3/data.bin", "version.txt"],
                         File.ReadAllText(Path.Combine(staged, AppUpdate.ManifestName)).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        }
        Assert.False(Directory.Exists(app + ".update"));
        Assert.Throws<UpdateException>(() => AppUpdate.Stage(Path.Combine(t.Dir, "package.rar"), app));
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
        File.Delete(Path.Combine(src, AppUpdate.ManifestName));
        Directory.Move(src, Path.Combine(t.Dir, "win-x64"));
        foreach (string[] args in new string[][] { ["manifest", Path.Combine(t.Dir, "win-x64")], ["zip", Path.Combine(t.Dir, "win-x64"), zip, "AetherCardManager"] })
        {
            System.Diagnostics.Process? p = null;
            try { p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("python", [unixpack, .. args]) { UseShellExecute = false, CreateNoWindow = true }); }
            catch (System.ComponentModel.Win32Exception) { }
            Skip.If(p == null, "no python here");
            Assert.True(p!.WaitForExit(60_000) && p.ExitCode == 0, "unixpack.py " + args[0]);
        }
        string wrote = File.ReadAllText(Path.Combine(t.Dir, "win-x64", AppUpdate.ManifestName));
        string staged = AppUpdate.Stage(zip, app);
        Assert.Equal("0.3", File.ReadAllText(Path.Combine(staged, "version.txt")));
        Assert.Equal(wrote, File.ReadAllText(Path.Combine(staged, AppUpdate.ManifestName)));
        var plan = AppUpdate.Plan(app, staged);
        Assert.Equal(wrote.Split('\n', StringSplitOptions.RemoveEmptyEntries), plan.Put);
        Assert.Equal(["lib/only-0.2.dll", "retired-0.2/data.bin"], plan.Drop);
    }

    [Fact]
    public void The_plan_names_only_the_card_managers_files()
    {
        using var t = new TempCard();
        var (app, mine) = Folder(t.Dir, "0.2");
        var plan = AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, "0.3"), app));
        Assert.Equal(["NOTICE.txt", AppUpdate.ManifestName, "lib/only-0.3.dll", "release/autoboot.iso", "retired-0.3/data.bin", "version.txt"], plan.Put);
        Assert.Equal(["lib/only-0.2.dll", "retired-0.2/data.bin"], plan.Drop);
        string work = Path.Combine(app, AppUpdate.WorkName);
        Assert.Equal(plan.Put, File.ReadAllText(Path.Combine(work, "put.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        Assert.Equal(plan.Drop, File.ReadAllText(Path.Combine(work, "drop.txt")).Split('\n', StringSplitOptions.RemoveEmptyEntries));
        foreach (string rel in mine.Keys) Assert.DoesNotContain(rel.Replace('\\', '/'), plan.Put.Concat(plan.Drop));
    }

    [Theory]
    [InlineData("no list")]                  // the folder has no list of the Card Manager's own files
    [InlineData("bad list")]                 // or one with a line that leaves the folder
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
        if (what == "bad list") File.AppendAllText(Path.Combine(app, AppUpdate.ManifestName), "../My other folder/thing.txt\n");
        string staged = AppUpdate.Stage(Package(t.Dir, "0.3"), app);
        var e = Assert.Throws<UpdateException>(() => AppUpdate.Plan(app, staged));
        if (what.EndsWith("list", StringComparison.Ordinal))
        {
            Assert.Contains("no list of its own files", e.Message);
            Assert.Throws<UpdateException>(() => AppUpdate.Installed(app));
        }
        else Assert.Contains(Path.Combine(app, what == "folder" ? Path.GetDirectoryName(mineToo)! : mineToo), e.Message);
        Assert.Contains("new, empty folder", e.Message);
        Assert.False(File.Exists(Path.Combine(app, AppUpdate.WorkName, "put.txt")), "there is a plan for the updater to carry out");
        AppUpdate.Unstage(app);
        Assert.False(Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        InPlace(app, mine, "after the refusal");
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
        string staged = AppUpdate.Stage(Package(t.Dir, "0.3"), app);
        AppUpdate.Plan(app, staged);
        string held = Path.Combine(installed ? app : staged, "version.txt");
        using (new FileStream(held, FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal(1, RunUpdater(t.Dir, app, powershell: true, cwd: app));
        // a new file still held when the updater ended keeps the updater's folder there: the next update's Stage clears it
        Assert.Equal(!installed, Directory.Exists(Path.Combine(app, AppUpdate.WorkName)));
        AppUpdate.Unstage(app);
        IsVersion(app, "0.2");
        InPlace(app, mine, "after the update that was undone");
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
        AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, "0.3"), app));
        Assert.True(RunUpdater(t.Dir, app, powershell: true, cwd: app) == 0, LogOf(t.Dir));
        IsVersion(app, "0.3");
        InPlace(app, mine, "after the update");
    }

    [SkippableFact]
    public void A_file_let_go_of_while_the_updater_waits_is_updated()
    {
        Skips(powershell: true);
        using var t = new TempCard();
        var (app, _) = Folder(t.Dir, "0.2");
        AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, "0.3"), app));
        string log = Path.Combine(t.Dir, "update.log");
        var hold = new FileStream(Path.Combine(app, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read);
        var free = Task.Run(() => { for (int i = 0; i < 300 && !File.Exists(log); i++) Thread.Sleep(50); hold.Dispose(); });
        Assert.True(RunUpdater(t.Dir, app, powershell: true, waits: [.. Enumerable.Repeat(200, 100)]) == 0, LogOf(t.Dir));
        free.Wait();
        IsVersion(app, "0.3");
        Assert.Contains("move ", File.ReadAllText(log));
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
        AppUpdate.Plan(app, AppUpdate.Stage(Package(t.Dir, "0.3"), app));
        string bin = Path.Combine(t.Dir, "bin");
        Directory.CreateDirectory(bin);
        File.WriteAllText(Path.Combine(bin, "mv"), "#!/bin/sh\ncase \"$2 $3\" in *" + (failing.StartsWith("/new", StringComparison.Ordinal) ? failing + "\\ *" : failing) +
                                                   ") echo \"mv: cannot move $2\" >&2; exit 1;; esac\nexec /bin/mv \"$@\"\n");
        Assert.Equal(1, RunUpdater(t.Dir, app, powershell: false, path: bin));
        IsVersion(app, "0.2");
        InPlace(app, mine, "after the update that was undone");
        string said = AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt"))!;
        Assert.Contains("cannot move", said);
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
    }
}
