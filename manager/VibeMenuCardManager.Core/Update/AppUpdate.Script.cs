// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: the script that swaps the files once the app has closed, and how it is started, resumed and read back.
using System.Text;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    /// <summary>The waits between the tries of a file's rename: a scan or an indexer lets go of a file in seconds.</summary>
    static readonly int[] Waits = [250, 500, 1000, 2000, 4000, 8000];

    /// <summary>The file the updater puts into the app's folder while it is between two versions (and takes away at
    /// the end): started by hand, it finishes the update when the app itself no longer starts.</summary>
    const string FinishMark = "An update of the Aether Card Manager was cut off.";

    /// <summary>The updater's folder and its finish file (told from a file of the player's by its own first words)
    /// removed from the app's folder.</summary>
    static void Clear(string appDir)
    {
        foreach (string finish in new[] { FinishName(true), FinishName(false) }.Select(n => Path.Combine(appDir, n)))
            if (File.Exists(finish) && new FileInfo(finish).Length < 4096 && File.ReadAllText(finish).Contains(FinishMark)) File.Delete(finish);
        if (Directory.Exists(Work(appDir))) Directory.Delete(Work(appDir), recursive: true);
    }

    public static string FinishName(bool windows) => windows ? "Finish the Card Manager update.cmd" : "finish-the-card-manager-update.sh";

    /// <summary>An update was cut off in `appDir` (the updater was killed, the PC went off): files of the installed
    /// version are in the updater's "old", or its last tidying is not done.</summary>
    public static bool CutOff(string appDir, bool? windows = null)
    {
        try
        {
            // (whatever has become of the lists: the script says what it finds)
            string work = Work(appDir), old = Path.Combine(work, "old");
            return File.Exists(Path.Combine(work, ScriptName(windows ?? OperatingSystem.IsWindows()))) &&
                   (File.Exists(Path.Combine(work, "done")) || File.Exists(Path.Combine(work, "clear")) ||
                    (Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any()));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>At the app's start, before anything else: when an update was cut off in `appDir` and no updater is at
    /// work there, the updater script is started again (it finishes the update, or puts the old version back, and
    /// starts the app) and true is returned: the caller exits at once. Once only on its own: a second cut-off start
    /// leaves it to the player (the Update button, or the finish file in the folder), so a start can never loop.
    /// `windows`: tests, the other OS's script (else this OS's).</summary>
    public static bool Recover(string appDir, int pid, Action<System.Diagnostics.ProcessStartInfo> start, bool? windows = null)
    {
        try
        {
            appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
            if (!CutOff(appDir, windows)) return false;
            string tried = Path.Combine(Work(appDir), "resumed");
            if (File.Exists(tried) || !ScriptWhole(appDir, windows) || Blocked(appDir) == "an update is being installed right now") return false;
            File.WriteAllText(tried, "");
            start(StartInfo(windows ?? OperatingSystem.IsWindows(), appDir, pid, resume: true));
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception or InvalidOperationException) { return false; }
    }

    /// <summary>The updater script's name in the updater's folder.</summary>
    public static string ScriptName(bool windows) => windows ? "update.ps1" : "update.sh";

    /// <summary>How the updater script in `appDir`'s updater folder is started: it waits for process `pid` to exit
    /// first. Never in the app's working folder (that is the app's own folder when Explorer started it).</summary>
    public static System.Diagnostics.ProcessStartInfo StartInfo(bool windows, string appDir, int pid, bool resume = false)
    {
        string script = Path.Combine(Work(appDir), ScriptName(windows));
        var start = windows ? new System.Diagnostics.ProcessStartInfo("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script, pid.ToString()])
                            : new System.Diagnostics.ProcessStartInfo("/bin/sh", [script, pid.ToString()]);
        if (resume) start.ArgumentList.Add("resume");
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.WorkingDirectory = Path.GetTempPath();
        return start;
    }

    /// <summary>The updater script for this OS. It lives in the updater's folder (it finds the app's folder from its own
    /// place) and carries out Plan's lists there once the process whose id it is given has exited:
    /// - one updater at a time (a lock in the folder); nothing to do without swap.txt;
    /// - a file with the name of a new-only file that is there now, though it was not when the plan was made: refused;
    /// - each changed file: the installed one into "old", the new one in, the program itself last; new-only files in;
    ///   dropped files into "old"; then "done" is written. Every rename is tried again while something holds the file;
    /// - when one cannot be done, all of it is undone by moves alone (new files back into "new", old ones back in, the
    ///   program first), so nothing is deleted before the end and an undo can be cut off and run again too;
    /// - after "done": the player's changed copies go to their kept names, emptied folders and the package go, a note
    ///   for the app is written when the update was resumed or kept a file, and the updater's folder is deleted;
    /// - then `exe` is started again, updated or not. A failure goes to `log` and `failed` (TakeFailure).
    /// Run again with "resume" (the app does at its start when it finds a half-done update), it goes on from whatever
    /// state the files are in. It renames nothing that is not in the lists and never the app's folder. PowerShell on
    /// Windows, sh elsewhere.</summary>
    public static string Script(bool windows, string appDir, string exe, string log, string failed, string finished, string package, int[]? waits = null)
    {
        appDir = appDir.TrimEnd('\\', '/');
        waits ??= Waits;
        // inside the app's folder the program is named from there: the folder may have moved since
        if (exe.StartsWith(appDir + (windows ? "\\" : "/"), windows ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)) exe = exe[(appDir.Length + 1)..];
        return windows ? WindowsScript(exe, log, failed, finished, package, waits) : UnixScript(exe, log, failed, finished, package, waits);
    }

    /// <summary>The name of the finished-update note in the app-data folder.</summary>
    public const string FinishedName = "update-finished.txt";

    /// <summary>What the updater's note says for the user (null: nothing to say); the file is removed, so it is said
    /// once. The updater writes it when it finished an update that had been cut off, or kept a file the player had
    /// changed ("&lt;path&gt;&lt;tab&gt;&lt;kept path&gt;" lines after the first).</summary>
    public static string? TakeFinished(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            var l = File.ReadAllText(path).Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries);
            File.Delete(path);
            var kept = l.Skip(1).Select(x => x.Split('\t')).Where(x => x.Length == 2).ToList();
            string said = l.Length > 0 && l[0] == "resumed" ? "An update that was cut off has now been finished: this is the new version. " : "";
            if (kept.Count > 0)
                said += (kept.Count == 1 ? "You had changed a file the update replaces. Your copy was kept: "
                                         : $"You had changed {kept.Count} files the update replaces. Your copies were kept: ") +
                        string.Join("; ", kept.Select(k => $"{k[0]} is now the new version's, yours is {k[1]}")) + ".";
            return said == "" ? null : said.Trim();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The updater script written to `path`: with a byte order mark on Windows (Windows PowerShell reads a file
    /// without one in the system's code page, and a folder named "José" would not be found).</summary>
    public static void WriteScript(string path, string script, bool windows)
    {
        var utf8 = new UTF8Encoding(encoderShouldEmitUTF8Identifier: windows);
        WriteDurable(path, [.. utf8.GetPreamble(), .. utf8.GetBytes(script)]);
    }

    /// <summary>The last line of the updater script.</summary>
    const string ScriptEnd = "# " + ListEnd;

    /// <summary>The updater script in `appDir`'s updater folder is all there (a power cut can leave it empty or cut
    /// short: started so, it would do nothing, or half of it).</summary>
    public static bool ScriptWhole(string appDir, bool? windows = null)
    {
        try { return File.ReadAllText(Path.Combine(Work(appDir), ScriptName(windows ?? OperatingSystem.IsWindows()))).TrimEnd().EndsWith(ScriptEnd, StringComparison.Ordinal); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The name of the failure file in the app-data folder.</summary>
    public const string FailedName = "update-failed.txt";

    /// <summary>What the last update's failure file says, for the user (null: none); the file is removed, so it is said
    /// once.</summary>
    public static string? TakeFailure(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            var l = File.ReadAllText(path).Split('\n').Select(x => x.Trim()).ToArray();
            File.Delete(path);
            string At(int i) => i < l.Length ? l[i] : "";
            return $"The update was not installed; this is still the old version. {At(0)} could not be replaced: {At(1).TrimEnd('.')}. " +
                   (At(2) != "" ? $"Still running from that folder: {At(2)}. " : "") +
                   "Close every window and program that uses that folder, then try again." +
                   (At(3) != "" ? $" Details: {At(3)}" : "");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
}
