// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: the script that swaps the files once the app has closed, how it is started, and what it reports.
using System.Text;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    /// <summary>The waits between tries of a rename: a virus scanner lets go of a file after some seconds.</summary>
    static readonly int[] Waits = [250, 500, 1000, 2000, 4000, 8000];

    /// <summary>The first words of the file the updater puts into the app's folder while it works; started by hand, that
    /// file finishes a cut-off update.</summary>
    const string FinishMark = "An update of the Aether Card Manager was cut off.";

    /// <summary>Removes the updater's folder and that file, which is told from one of the player's by its first words.</summary>
    static void Clear(string appDir)
    {
        foreach (string finish in new[] { FinishName(true), FinishName(false) }.Select(n => Path.Combine(appDir, n)))
            if (File.Exists(finish) && new FileInfo(finish).Length < 4096 && File.ReadAllText(finish).Contains(FinishMark)) File.Delete(finish);
        if (Directory.Exists(Work(appDir))) Directory.Delete(Work(appDir), recursive: true);
    }

    public static string FinishName(bool windows) => windows ? "Finish the Card Manager update.cmd" : "finish-the-card-manager-update.sh";

    /// <summary>True when an update was cut off: "old" still has installed files, or the clean-up is not done.</summary>
    public static bool CutOff(string appDir, bool? windows = null)
    {
        try
        {
            // also when the lists are damaged: the script says what it finds
            string work = Work(appDir), old = Path.Combine(work, "old");
            return File.Exists(Path.Combine(work, ScriptName(windows ?? OperatingSystem.IsWindows()))) &&
                   (File.Exists(Path.Combine(work, "done")) || File.Exists(Path.Combine(work, "clear")) ||
                    (Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any()));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>Call at the start, before anything else. Starts a cut-off update's script again and returns true: the app
    /// must then exit at once. It does this only once by itself, so that a start can never go in circles.</summary>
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

    /// <summary>The script's file name.</summary>
    public static string ScriptName(bool windows) => windows ? "update.ps1" : "update.sh";

    /// <summary>How to start the script, which first waits for process `pid` to end. Never in the app's own folder, which
    /// could then not be changed.</summary>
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

    /// <summary>The script for this system. It carries out the plan by renames alone and deletes nothing before all are
    /// done, so it can be cut off, undone or run again ("resume") at any point. It touches only listed files and starts the
    /// app again at the end.</summary>
    public static string Script(bool windows, string appDir, string exe, string log, string failed, string finished, string package, int[]? waits = null)
    {
        appDir = appDir.TrimEnd('\\', '/');
        waits ??= Waits;
        // name the program from its folder, which may have been moved since
        if (exe.StartsWith(appDir + (windows ? "\\" : "/"), windows ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)) exe = exe[(appDir.Length + 1)..];
        return windows ? WindowsScript(exe, log, failed, finished, package, waits) : UnixScript(exe, log, failed, finished, package, waits);
    }

    /// <summary>The file with the updater's note for the player.</summary>
    public const string FinishedName = "update-finished.txt";

    /// <summary>That note, once: a cut-off update was finished, or a changed file was kept. Null when there is none.</summary>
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

    /// <summary>Writes the script; on Windows with a byte order mark, as PowerShell otherwise misreads a folder name such
    /// as "José".</summary>
    public static void WriteScript(string path, string script, bool windows)
    {
        var utf8 = new UTF8Encoding(encoderShouldEmitUTF8Identifier: windows);
        WriteDurable(path, [.. utf8.GetPreamble(), .. utf8.GetBytes(script)]);
    }

    /// <summary>The script's last line.</summary>
    const string ScriptEnd = "# " + ListEnd;

    /// <summary>True when the script is whole; one that a power cut shortened would do only half of its work.</summary>
    public static bool ScriptWhole(string appDir, bool? windows = null)
    {
        try { return File.ReadAllText(Path.Combine(Work(appDir), ScriptName(windows ?? OperatingSystem.IsWindows()))).TrimEnd().EndsWith(ScriptEnd, StringComparison.Ordinal); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The file with the reason an update failed.</summary>
    public const string FailedName = "update-failed.txt";

    /// <summary>That reason, once; null when there is none.</summary>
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
