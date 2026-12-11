// Aether Card Manager, GPL-3.0-or-later.
// The per-user app-data folder (%AppData%\AetherCardManager on Windows): PC backups, UI settings. Before the Aether
// rename (2026-11-25) it was VibeMenuCardManager; the first start after it moves that folder across (one rename on the
// same volume), so earlier snapshots and settings are kept. If the move cannot be made the old folder is used as is.
namespace VibeMenuCardManager.Core.Backup;

public static class AppDataDir
{
    public const string Name = "AetherCardManager", OldName = "VibeMenuCardManager";

    static readonly Lazy<string> Once = new(() => Resolve(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)));

    static string? _testRun;

    /// <summary>Resolved once a session, so the folder never changes under a running app. In a test run, the test
    /// folder (UseForTestRun), never the real one.</summary>
    public static string Get() => _testRun ?? Guard(Once.Value);

    /// <summary>Tests: called once as the test assembly loads. The whole process then uses `root` for everything that
    /// lives in the app-data folder, and Guard refuses the real folder for the rest of the run.</summary>
    public static void UseForTestRun(string root)
    {
        Directory.CreateDirectory(root);
        _testRun = root;
    }

    /// <summary>`path`, unless this is a test run and it is in the real per-user folder: then it throws, so no test
    /// can ever read or write the user's settings, backups or known hosts.</summary>
    public static string Guard(string path)
    {
        if (_testRun == null) return path;
        string real = Path.TrimEndingDirectorySeparator(Path.GetFullPath(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)));
        string full = Path.GetFullPath(path);
        foreach (var name in new[] { Name, OldName })
        {
            string dir = Path.Combine(real, name);
            if (string.Equals(full, dir, StringComparison.OrdinalIgnoreCase) || full.StartsWith(dir + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("A test run reached the real app-data folder: " + full);
        }
        return path;
    }

    /// <summary>base/AetherCardManager, after moving base/VibeMenuCardManager there when only the old one exists.</summary>
    public static string Resolve(string @base)
    {
        string now = Path.Combine(@base, Name), old = Path.Combine(@base, OldName);
        if (!Directory.Exists(now) && Directory.Exists(old))
        {
            try { Directory.Move(old, now); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return old; }
        }
        return now;
    }
}
