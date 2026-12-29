// Aether Card Manager, GPL-3.0-or-later.
// Copies what a rebuild cannot make again (saves, settings, the player's own covers) from the card to this PC. Only reads the card.
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Backup;

/// <summary>One file of a backup, by its card path without a leading '/'.</summary>
public sealed record ManifestEntry(string CardPath, string Sha256, long Size);

public sealed record Manifest(List<ManifestEntry> Files)
{
    /// <summary>The files by path.</summary>
    public Dictionary<string, ManifestEntry> ByPath => Files.ToDictionary(f => f.CardPath, f => f);

    /// <summary>True when both have the same files, in any order.</summary>
    public bool SameContentAs(Manifest other)
    {
        if (Files.Count != other.Files.Count) return false;
        var a = ByPath; var b = other.ByPath;
        return a.Count == b.Count && a.All(kv => b.TryGetValue(kv.Key, out var o) && o.Sha256 == kv.Value.Sha256 && o.Size == kv.Value.Size);
    }
}

public sealed record SnapshotInfo(string Dir, DateTime Time, Manifest Manifest)
{
    public string Name => Path.GetFileName(Dir);
}

/// <summary>Created is false when the last backup has the same files already.</summary>
public sealed record BackupResult(bool Created, string CardFolder, string? SnapshotDir, int Files, long Bytes);

public static class CardBackup
{
    const string ManifestFile = "manifest.json";
    public const int KeepSnapshots = 10;

    /// <summary>Copied when they are there, besides the covers and the saves. GAMES.DB, LIBRARY.IDX and ART.PAK are left
    /// out: a rebuild makes them.</summary>
    public static readonly string[] FixedFiles =
        ["/aether/USEREDIT.INI", "/aether/FAVS.TXT", "/aether/PERGAME.INI", "/aether/CHEATS.PAK", "/aether/SETTINGS.INI"];

    static readonly string[] FolderArtNames = ["FOLDER.PNG", "FOLDER.JPG", "FOLDER.TGA"];

    /// <summary>Tests: a scratch folder in place of the real one. Set per async flow, so that parallel tests never share
    /// it.</summary>
    public static string? RootOverrideForTests { get => RootOverride.Value; set => RootOverride.Value = value; }
    static readonly AsyncLocal<string?> RootOverride = new();

    public static string DefaultRoot() =>
        Path.Combine(AppDataDir.Get(), "Backups");

    public static string Root() => RootOverrideForTests ?? DefaultRoot();

    /// <summary>The card's own folder name: its label and serial number, "card" without a label.</summary>
    public static string CardFolderName(Card.CardTarget target)
    {
        string label = string.IsNullOrWhiteSpace(target.VolumeLabel) ? "card" : target.VolumeLabel!;
        string serial = "unknown";
        if (target.Volume.Id is string id)
        {
            int i = id.IndexOf("serial ", StringComparison.Ordinal);
            if (i >= 0) serial = id[(i + 7)..].Trim();
        }
        return Sanitize(label) + "-" + Sanitize(serial);
    }

    static string Sanitize(string s)
    {
        var sb = new StringBuilder();
        foreach (char c in s) sb.Append(Array.IndexOf(Path.GetInvalidFileNameChars(), c) >= 0 || c == ' ' ? '_' : c);
        return sb.Length == 0 ? "_" : sb.ToString();
    }

    /// <summary>Every file a backup copies. Read from the disk, so that files added outside this program are included.</summary>
    public static List<string> CollectFiles(string root)
    {
        var o = new List<string>();
        foreach (var f in FixedFiles)
            if (File.Exists(Host(root, f))) o.Add(f);
        o.AddRange(WalkArt(root));
        string saves = Host(root, "/aether/SAVES");
        if (Directory.Exists(saves))
            foreach (var p in Directory.EnumerateFiles(saves, "*", SearchOption.AllDirectories))
                o.Add("/" + Rel(root, p));
        return o;
    }

    /// <summary>Every BOX.TGA and FOLDER picture outside /aether.</summary>
    static IEnumerable<string> WalkArt(string root)
    {
        var o = new List<string>();
        void Walk(string dir)
        {
            IEnumerable<string> entries;
            try { entries = Directory.EnumerateFileSystemEntries(dir); }
            catch (IOException) { return; }
            catch (UnauthorizedAccessException) { return; }
            foreach (var p in entries)
            {
                if (Directory.Exists(p))
                {
                    if (dir == root && Card.CardPaths.IsMenuFolderName(Path.GetFileName(p))) continue;
                    Walk(p);
                }
                else
                {
                    string name = Path.GetFileName(p).ToUpperInvariant();
                    if (name == "BOX.TGA" || FolderArtNames.Contains(name)) o.Add("/" + Rel(root, p));
                }
            }
        }
        Walk(root);
        return o;
    }

    static string Host(string root, string sdPath) => Path.Combine(root, sdPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));
    static string Rel(string root, string full) => Path.GetRelativePath(root, full).Replace(Path.DirectorySeparatorChar, '/');

    static string Sha256Hex(byte[] data) => Convert.ToHexStringLower(SHA256.HashData(data));

    /// <summary>The card's files now, with their hashes.</summary>
    public static Manifest BuildManifest(string root)
    {
        var files = new List<ManifestEntry>();
        foreach (var p in CollectFiles(root))
        {
            byte[] data;
            try { data = File.ReadAllBytes(Host(root, p)); }
            catch (IOException) { continue; }       // gone since the listing: skip it
            catch (UnauthorizedAccessException) { continue; }
            files.Add(new ManifestEntry(p, Sha256Hex(data), data.LongLength));
        }
        return new Manifest(files);
    }

    static JsonSerializerOptions JsonOpts => new() { WriteIndented = false };

    public static Manifest? ReadManifest(string snapshotDir)
    {
        string p = Path.Combine(snapshotDir, ManifestFile);
        if (!File.Exists(p)) return null;
        try
        {
            var m = JsonSerializer.Deserialize<Manifest>(File.ReadAllText(p));
            // An old backup calls the menu's folder /vibemenu; ReadSnapshotFile finds its files under that name.
            return m == null ? null : new Manifest(m.Files.Select(f => f with { CardPath = Renamed(f.CardPath) }).ToList());
        }
        catch (JsonException) { return null; }
    }

    /// <summary>A card's backups, the newest first; their names sort by time.</summary>
    public static List<SnapshotInfo> ListSnapshots(string cardFolder)
    {
        if (!Directory.Exists(cardFolder)) return [];
        var o = new List<SnapshotInfo>();
        foreach (var dir in Directory.EnumerateDirectories(cardFolder).OrderByDescending(d => Path.GetFileName(d), StringComparer.Ordinal))
        {
            var m = ReadManifest(dir);
            if (m == null) continue;
            string name = Path.GetFileName(dir);
            DateTime t = DateTime.TryParseExact(name, "yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.None, out var dt) ? dt : Directory.GetCreationTimeUtc(dir);
            o.Add(new SnapshotInfo(dir, t, m));
        }
        return o;
    }

    /// <summary>Makes a backup unless the last one has the same files, then deletes the oldest ones.</summary>
    public static BackupResult Snapshot(string root, Card.CardTarget target, DateTime nowUtc, Card.ProgressMeter? meter = null)
    {
        meter?.Step("Backing up your saves and settings to this PC", 0);
        string cardFolder = Path.Combine(Root(), CardFolderName(target));
        var now = BuildManifest(root);
        var last = ListSnapshots(cardFolder).FirstOrDefault();
        if (last != null && now.SameContentAs(last.Manifest))
            return new BackupResult(false, cardFolder, null, now.Files.Count, now.Files.Sum(f => f.Size));

        string snap = Path.Combine(cardFolder, nowUtc.ToString("yyyyMMdd-HHmmss"));
        Directory.CreateDirectory(snap);
        meter?.Step("Backing up your saves and settings to this PC", now.Files.Count);
        foreach (var f in now.Files)
        {
            meter?.Item(f.CardPath);
            string dest = Path.Combine(snap, "files", f.CardPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
            File.Copy(Host(root, f.CardPath), dest, overwrite: true);
            meter?.Done(f.CardPath);
        }
        File.WriteAllText(Path.Combine(snap, ManifestFile), JsonSerializer.Serialize(now, JsonOpts));
        Prune(cardFolder);
        return new BackupResult(true, cardFolder, snap, now.Files.Count, now.Files.Sum(f => f.Size));
    }

    /// <summary>Deletes all but the newest KeepSnapshots backups on this PC.</summary>
    public static void Prune(string cardFolder)
    {
        if (!Directory.Exists(cardFolder)) return;
        var dirs = Directory.EnumerateDirectories(cardFolder).OrderByDescending(d => Path.GetFileName(d), StringComparer.Ordinal).ToList();
        foreach (var d in dirs.Skip(KeepSnapshots))
            try { Directory.Delete(d, recursive: true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    /// <summary>A file out of a backup.</summary>
    public static byte[] ReadSnapshotFile(string snapshotDir, string cardPath)
    {
        string F(string cp) => Path.Combine(snapshotDir, "files", cp.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));
        string p = F(cardPath), old = Card.CardPaths.Root + "/";
        if (!File.Exists(p) && cardPath.StartsWith(old, StringComparison.Ordinal))
            p = F("/" + Card.CardPaths.OldFolder + "/" + cardPath[old.Length..]);   // the menu's folder had its old name then
        return File.ReadAllBytes(p);
    }

    /// <summary>A path with the menu's old folder name, under the new one.</summary>
    public static string Renamed(string cardPath)
    {
        string old = "/" + Card.CardPaths.OldFolder + "/";
        return cardPath.StartsWith(old, StringComparison.OrdinalIgnoreCase) ? Card.CardPaths.Root + "/" + cardPath[old.Length..] : cardPath;
    }
}
