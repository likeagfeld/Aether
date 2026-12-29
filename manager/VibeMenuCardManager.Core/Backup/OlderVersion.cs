// Aether Card Manager, GPL-3.0-or-later.
// Takes settings and backups over from another folder of a Card Manager: one with its old name, or one from another PC.
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VibeMenuCardManager.Core.Backup;

public static class OlderVersion
{
    public const string SettingsName = "ui-settings.json";
    static readonly string[] Files = ["known-hosts.json", "online-leave.json"];
    static readonly string[] Dirs = ["Backups", "online-made"];

    /// <summary>What was taken, what was left as it is, and the sentence for the player.</summary>
    public sealed record Report(string Source, IReadOnlyList<string> Imported, IReadOnlyList<string> Kept, string Text);

    /// <summary>True when the folder has something of a Card Manager's.</summary>
    public static bool Holds(string folder) =>
        File.Exists(Path.Combine(folder, SettingsName)) || Files.Any(f => File.Exists(Path.Combine(folder, f))) ||
        Dirs.Any(d => Directory.Exists(Path.Combine(folder, d)) && Directory.EnumerateFiles(Path.Combine(folder, d), "*", SearchOption.AllDirectories).Any());

    static bool IsProgramFolder(string folder) =>
        new[] { "AetherCardManager.dll", "AetherCardManager.exe", "AetherCardManager", "VibeMenuCardManager.UI.dll", "VibeMenuCardManager.Core.dll" }
            .Any(f => File.Exists(Path.Combine(folder, f)));

    static bool Same(string a, string b) =>
        string.Equals(Path.TrimEndingDirectorySeparator(Path.GetFullPath(a)), Path.TrimEndingDirectorySeparator(Path.GetFullPath(b)),
                      OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);

    /// <summary>The chosen folder, or the app-data folder inside it; null when neither has anything.</summary>
    static string? SourceIn(string picked)
    {
        try
        {
            if (!Directory.Exists(picked)) return null;
            if (Holds(picked)) return picked;
            foreach (var name in new[] { AppDataDir.Name, AppDataDir.OldName })
                if (Directory.Exists(Path.Combine(picked, name)) && Holds(Path.Combine(picked, name))) return Path.Combine(picked, name);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return null;
    }

    /// <summary>The folders on this PC with an older version's settings: the app-data folder's old name, and those beside
    /// the program.</summary>
    public static IReadOnlyList<string> Find(string appDir, string appData)
    {
        var found = new List<string>();
        void Look(string? dir)
        {
            if (dir == null || SourceIn(dir) is not string s || Same(s, appData) || found.Any(f => Same(f, s))) return;
            found.Add(s);
        }
        try
        {
            if (Path.GetDirectoryName(Path.TrimEndingDirectorySeparator(Path.GetFullPath(appData))) is string @base)
                foreach (var name in new[] { AppDataDir.OldName, AppDataDir.Name }) Look(Path.Combine(@base, name));
            appDir = Path.TrimEndingDirectorySeparator(Path.GetFullPath(appDir));
            if (Path.GetDirectoryName(appDir) is string beside && Directory.Exists(beside))
                foreach (var d in Directory.EnumerateDirectories(beside).Take(500))
                    if (!Same(d, appDir) && File.Exists(Path.Combine(d, SettingsName))) Look(d);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return found;
    }

    /// <summary>Copies them into `appData`. A file here is replaced only by a newer one, and a setting only while it still
    /// has the value in `defaultSettings`, which the player has then not chosen.</summary>
    public static Report Import(string picked, string appData, string defaultSettings, string? settingsFile = null)
    {
        if (Same(picked, appData))
            return new Report(picked, [], [], $"{appData} is the folder this version already uses: there is nothing to import.");
        if (SourceIn(picked) is not string src || Same(src, appData))
        {
            bool program = Directory.Exists(picked) && IsProgramFolder(picked);
            return new Report(picked, [], [], program
                ? $"Nothing to import from {picked}: this version already has your settings and PC backups."
                : $"No Card Manager settings were found in {picked}.");
        }

        var imported = new List<string>();
        var kept = new List<string>();
        Directory.CreateDirectory(appData);
        void Take(string rel)
        {
            string from = Path.Combine(src, rel), to = Path.Combine(appData, rel);
            var f = new FileInfo(from);
            var t = new FileInfo(to);
            if (t.Exists)
            {
                if (t.Length == f.Length && t.LastWriteTimeUtc == f.LastWriteTimeUtc) return;      // the same file
                if (t.LastWriteTimeUtc >= f.LastWriteTimeUtc) { kept.Add(rel.Replace('\\', '/')); return; }
            }
            Directory.CreateDirectory(Path.GetDirectoryName(to)!);
            File.Copy(from, to, overwrite: true);
            imported.Add(rel.Replace('\\', '/'));
        }
        try
        {
            if (File.Exists(Path.Combine(src, SettingsName)) && MergeSettings(Path.Combine(src, SettingsName), settingsFile ?? Path.Combine(appData, SettingsName), defaultSettings))
                imported.Add(SettingsName);
            foreach (var f in Files) if (File.Exists(Path.Combine(src, f))) Take(f);
            foreach (var d in Dirs)
                if (Directory.Exists(Path.Combine(src, d)))
                    foreach (var f in Directory.EnumerateFiles(Path.Combine(src, d), "*", SearchOption.AllDirectories).Order(StringComparer.Ordinal))
                        Take(Path.GetRelativePath(src, f));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            return new Report(src, imported, kept, $"The import from {src} stopped: {e.Message} {Said(imported, kept)}".TrimEnd());
        }
        return new Report(src, imported, kept, imported.Count == 0
            ? $"Nothing new in {src}: what is there is already here.{Left(kept)}"
            : $"Imported from {src}: {Said(imported, kept)}");
    }

    static string Said(List<string> imported, List<string> kept)
    {
        var parts = new List<string>();
        if (imported.Contains(SettingsName)) parts.Add("your settings");
        int backups = imported.Count(f => f.StartsWith("Backups/", StringComparison.Ordinal));
        if (backups > 0) parts.Add(backups == 1 ? "1 backup file" : backups + " backup files");
        if (imported.Contains("known-hosts.json")) parts.Add("the DreamPi you set up");
        if (imported.Contains("online-leave.json") || imported.Any(f => f.StartsWith("online-made/", StringComparison.Ordinal))) parts.Add("your online choices");
        return (parts.Count == 0 ? "" : string.Join(", ", parts) + ".") + Left(kept);
    }

    static string Left(List<string> kept) => kept.Count == 0 ? ""
        : $" {(kept.Count == 1 ? "1 file was" : kept.Count + " files were")} kept as it is here (newer here): {string.Join(", ", kept.Take(5))}{(kept.Count > 5 ? ", ..." : "")}.";

    /// <summary>Merges the older settings into those here; true when something changed.</summary>
    static bool MergeSettings(string from, string to, string defaultSettings)
    {
        JsonObject? Read(string text) { try { return JsonNode.Parse(text) as JsonObject; } catch (JsonException) { return null; } }
        if (Read(File.ReadAllText(from)) is not JsonObject older) return false;
        var here = File.Exists(to) ? Read(File.ReadAllText(to)) : null;
        if (here == null)
        {
            if (Path.GetDirectoryName(to) is { Length: > 0 } dir) Directory.CreateDirectory(dir);
            File.Copy(from, to, overwrite: true);
            return true;
        }
        var defaults = Read(defaultSettings) ?? new JsonObject();
        static bool Eq(JsonNode? a, JsonNode? b) => JsonNode.DeepEquals(a, b);
        bool changed = false;
        foreach (var (key, value) in older)
        {
            if (here.ContainsKey(key) && !(defaults.ContainsKey(key) && Eq(here[key], defaults[key]))) continue;   // the player chose this one here
            if (here.ContainsKey(key) && Eq(here[key], value)) continue;
            here[key] = value?.DeepClone();
            changed = true;
        }
        if (changed) File.WriteAllText(to, here.ToJsonString());
        return changed;
    }
}
