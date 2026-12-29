// Aether Card Manager, GPL-3.0-or-later.
// The app-data folder with the settings and backups. A folder with the program's old name is renamed once, or used as it is.
namespace VibeMenuCardManager.Core.Backup;

public static class AppDataDir
{
    public const string Name = "AetherCardManager", OldName = "VibeMenuCardManager";

    static readonly Lazy<string> Once = new(() => Resolve(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)));

    static string? _testRun;

    /// <summary>The folder, the same for the whole run; in a test run always the test's own.</summary>
    public static string Get() => _testRun ?? Guard(Once.Value);

    /// <summary>Tests: called once before anything else. From then on `root` is the folder, and the real one is refused.</summary>
    public static void UseForTestRun(string root)
    {
        Directory.CreateDirectory(root);
        _testRun = root;
    }

    /// <summary>Returns `path`, or throws when a test run would touch the player's real folder.</summary>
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

    /// <summary>The folder inside `base`, after the rename of the old one when only that exists.</summary>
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
