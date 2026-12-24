// Aether Card Manager, GPL-3.0-or-later.
// The crash log: an exception nothing caught is written as plain text (the time, this build, the system, the exception
// with its stack) into the app-data folder as crash-<UTC time>.log, the newest few kept; the next start says where it
// is, once, so the player can send it. A background task's error that nothing looked at does not end the app: it goes
// to error-<UTC time>.log and is not announced. The home folder is written as "~" everywhere in the text. Nothing here
// ever throws: a crash log that cannot be written is simply not written.
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Core.About;

public static partial class CrashLog
{
    public enum Kind { Crash, Background }

    /// <summary>How many logs of each kind stay in the folder.</summary>
    public const int Keep = 5;
    /// <summary>A log's longest text.</summary>
    public const int MaxChars = 64 * 1024;
    const string ToldName = "crash-told.txt";

    static readonly object Gate = new();
    static readonly List<WeakReference<Exception>> Written = [];

    static string Prefix(Kind k) => k == Kind.Crash ? "crash-" : "error-";

    [GeneratedRegex(@"(?:[A-Za-z]:)?[\\/](?:Users|home)[\\/][^\\/\s:""'<>|]+", RegexOptions.IgnoreCase)]
    private static partial Regex HomeShape();

    /// <summary>`text` with the home folder (this one, and any C:\Users\name or /home/name in it) written as "~".</summary>
    public static string Shorten(string text, string? home)
    {
        if (!string.IsNullOrEmpty(home))
        {
            string h = home.TrimEnd('\\', '/');
            if (h.Length > 1) text = text.Replace(h, "~", OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);
        }
        return HomeShape().Replace(text, "~");
    }

    /// <summary>The log's text, lines ending in LF, at most MaxChars.</summary>
    public static string Text(Exception x, Kind kind, BuildInfo build, DateTime utc, string? home)
    {
        var s = new StringBuilder();
        s.Append(Credits.Product).Append(kind == Kind.Crash ? " crash log\n" : " error log (a background task; the app went on)\n");
        s.Append("Time:    ").Append(utc.ToString("yyyy-MM-dd HH:mm:ss", System.Globalization.CultureInfo.InvariantCulture)).Append(" UTC\n");
        s.Append("Version: ").Append(build.DisplayVersion);
        if (build.Describe() is { Length: > 0 } d) s.Append(" · ").Append(d);
        s.Append('\n');
        s.Append("System:  ").Append(RuntimeInformation.OSDescription).Append(" · ").Append(RuntimeInformation.OSArchitecture)
         .Append(" · .NET ").Append(Environment.Version).Append('\n');
        s.Append('\n').Append(x).Append('\n');
        string text = Shorten(s.ToString().Replace("\r\n", "\n"), home);
        return text.Length <= MaxChars ? text : text[..(MaxChars - 20)] + "\n... (cut short)\n";
    }

    /// <summary>Writes the log into `dir` and returns its path; null when it could not be written, or when this very
    /// exception was written already (a handler that sees it again after a catch wrote it).</summary>
    public static string? Write(string dir, Exception x, Kind kind, BuildInfo build, DateTime utc, string? home)
    {
        try
        {
            lock (Gate)
            {
                Written.RemoveAll(w => !w.TryGetTarget(out _));
                if (Written.Any(w => w.TryGetTarget(out var seen) && ReferenceEquals(seen, x))) return null;
                Directory.CreateDirectory(dir);
                string stem = Prefix(kind) + utc.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture);
                string path = Path.Combine(dir, stem + ".log");
                for (int n = 2; File.Exists(path) && n < 100; n++) path = Path.Combine(dir, $"{stem}-{n}.log");
                File.WriteAllText(path, Text(x, kind, build, utc, home), new UTF8Encoding(false));
                Written.Add(new WeakReference<Exception>(x));
                foreach (var old in Logs(dir, kind).SkipLast(Keep))
                    try { File.Delete(old); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                return path;
            }
        }
        catch (Exception) { return null; }
    }

    /// <summary>The logs of one kind in `dir`, oldest first (the names order by time; a "-2" of the same second by its
    /// write time).</summary>
    static List<string> Logs(string dir, Kind kind) =>
        Directory.Exists(dir)
            ? Directory.GetFiles(dir, Prefix(kind) + "*.log")
                       .OrderBy(p => Path.GetFileName(p)[..Math.Min(Path.GetFileName(p).Length, Prefix(kind).Length + 15)], StringComparer.Ordinal)
                       .ThenBy(File.GetLastWriteTimeUtc).ThenBy(p => p, StringComparer.Ordinal).ToList()
            : [];

    /// <summary>The line the next start shows.</summary>
    public static string Notice(string path) =>
        $"The Card Manager closed unexpectedly last time. If you report it, send this file: {path}";

    /// <summary>At a start: the Notice for the newest crash log, when it has not been said yet; else null.</summary>
    public static string? TakeNotice(string dir)
    {
        try
        {
            if (Logs(dir, Kind.Crash).LastOrDefault() is not string newest) return null;
            string told = Path.Combine(dir, ToldName), name = Path.GetFileName(newest);
            if (File.Exists(told) && File.ReadAllText(told).Trim() == name) return null;
            File.WriteAllText(told, name + "\n");
            return Notice(newest);
        }
        catch (Exception) { return null; }
    }

    static string? Home()
    {
        try { return Environment.GetFolderPath(Environment.SpecialFolder.UserProfile); }
        catch (Exception) { return null; }
    }

    /// <summary>Writes a log for this running app into `dir` (now, this build, this user's home shortened).</summary>
    public static string? WriteNow(string dir, Exception x, Kind kind)
    {
        try { return Write(dir, x, kind, BuildInfo.Running(), DateTime.UtcNow, Home()); }
        catch (Exception) { return null; }
    }

    /// <summary>The app's entry point calls this once: from then on an exception nothing catches (any thread) is
    /// written as a crash log before the app ends, and a task's error nobody looked at as an error log.</summary>
    public static void Install(string dir)
    {
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
        {
            if (e.ExceptionObject is Exception x) WriteNow(dir, x, Kind.Crash);
        };
        TaskScheduler.UnobservedTaskException += (_, e) => WriteNow(dir, e.Exception, Kind.Background);
    }
}
