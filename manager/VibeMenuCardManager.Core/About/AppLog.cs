// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's own log, card-manager.log in the per-user app-data folder: the technical detail behind a line
// the player sees in plain words (which file, which sizes, which check), for a support thread. The screen never
// shows it. Each different line is written once a session, the file is flushed every second or two (never on the
// caller's time), and it starts again when it passes 1 MB (the one before is kept as card-manager.old.log).
using VibeMenuCardManager.Core.Backup;

namespace VibeMenuCardManager.Core.About;

public static class AppLog
{
    public const string Name = "card-manager.log", OldName = "card-manager.old.log";
    const long Max = 1 << 20;
    static readonly object Gate = new();
    static readonly HashSet<string> Seen = [];
    static readonly List<string> Waiting = [];
    static readonly List<string> All = [];
    static Timer? _timer;

    public static string PathOf() => Path.Combine(AppDataDir.Get(), Name);

    /// <summary>`plain` (what the player is shown), with `detail` (what a support thread needs) kept in the log.</summary>
    public static string Say(string plain, string detail)
    {
        Write(detail == plain ? plain : plain + " | " + detail);
        return plain;
    }

    /// <summary>A line for the log only.</summary>
    public static void Write(string line)
    {
        lock (Gate)
        {
            if (Seen.Count > 5000 || !Seen.Add(line)) return;
            Waiting.Add(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", System.Globalization.CultureInfo.InvariantCulture) + " " + line.Replace("\r", " ").Replace("\n", " "));
            All.Add(line);
            _timer ??= new Timer(_ => Flush(), null, 1500, 1500);
        }
    }

    /// <summary>This session's lines so far (tests read them).</summary>
    public static IReadOnlyList<string> Lines() { lock (Gate) return [.. All]; }

    /// <summary>What is waiting, written now (also at the timer's tick).</summary>
    public static void Flush()
    {
        List<string> lines;
        lock (Gate)
        {
            if (Waiting.Count == 0) return;
            lines = [.. Waiting];
            Waiting.Clear();
        }
        try
        {
            string path = PathOf();
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            if (File.Exists(path) && new FileInfo(path).Length > Max) File.Move(path, Path.Combine(Path.GetDirectoryName(path)!, OldName), overwrite: true);
            File.AppendAllLines(path, lines);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException) { }
    }
}
