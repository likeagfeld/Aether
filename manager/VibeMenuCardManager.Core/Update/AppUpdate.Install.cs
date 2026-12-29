// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: unpacks the package and plans which files change. Only files that a package lists are ever touched.
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    /// <summary>The package's list of its own files, one "&lt;sha256&gt;  &lt;path&gt;" a line
    /// (manager/release/unixpack.py). Everything in the folder that is not in it belongs to the player.</summary>
    public const string ManifestName = "aether-files.txt";
    /// <summary>The updater's folder inside the app's: "new" has the new files, "old" those they replaced, with the plan
    /// and the script beside them. The only folder it ever deletes whole, and only when "old" is not the only copy of a
    /// file.</summary>
    public const string WorkName = ".aether-update";

    /// <summary>Compares file names as this system does.</summary>
    static StringComparer Names => OperatingSystem.IsLinux() ? StringComparer.Ordinal : StringComparer.OrdinalIgnoreCase;

    /// <summary>True for a path that stays inside the app's folder and outside the updater's.</summary>
    static bool Listable(string rel) =>
        rel.Length > 0 && !rel.Any(c => char.IsControl(c) || c is '\\' or ':') && !rel.StartsWith('/') &&
        rel.Split('/') is var parts && parts.All(p => p is not ("" or "." or "..") && p.Trim() == p) && !Names.Equals(parts[0], WorkName);

    /// <summary>Every file below a folder, sorted, with '/' between folders.</summary>
    public static List<string> Files(string dir) =>
        [.. Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).Select(f => Path.GetRelativePath(dir, f).Replace(Path.DirectorySeparatorChar, '/'))
                     .Order(StringComparer.Ordinal)];

    /// <summary>A file's SHA-256 in small hex letters.</summary>
    public static string Sha(string file)
    {
        using var f = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        return Convert.ToHexStringLower(SHA256.HashData(f));
    }

    /// <summary>The list in a folder; null when it is missing or any line is wrong. Without it nothing there can be told
    /// from the player's files.</summary>
    public static Dictionary<string, string>? Manifest(string dir)
    {
        try
        {
            string file = Path.Combine(dir, ManifestName);
            if (!File.Exists(file)) return null;
            var list = new Dictionary<string, string>(Names);
            foreach (string line in File.ReadAllText(file).Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries))
            {
                if (line.Length < 67 || line[64] != ' ' || line[65] != ' ' || !line.AsSpan(0, 64).ToString().All(char.IsAsciiHexDigit) || !Listable(line[66..])) return null;
                list[line[66..]] = line[..64].ToLowerInvariant();
            }
            return list.Count > 0 ? list : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    static string Work(string appDir) => Path.Combine(appDir.TrimEnd(Path.DirectorySeparatorChar, '/'), WorkName);

    /// <summary>Why the updater's folder must not be cleared now, or null: a script is at work in it, or it has the only
    /// copy of the installed files.</summary>
    public static string? Blocked(string appDir)
    {
        string work = Work(appDir), old = Path.Combine(work, "old");
        try
        {
            // the Windows script holds "lock" open, the other one writes its process id into lock.d
            if (File.Exists(Path.Combine(work, "lock")))
                try { using var probe = new FileStream(Path.Combine(work, "lock"), FileMode.Open, FileAccess.ReadWrite, FileShare.None); }
                catch (IOException) { return "an update is being installed right now"; }
            if (File.Exists(Path.Combine(work, "lock.d", "pid")) && int.TryParse(File.ReadAllText(Path.Combine(work, "lock.d", "pid")).Trim(), out int pid))
                try
                {
                    // after a power cut any process can have that id: only an updater script counts
                    using var p = System.Diagnostics.Process.GetProcessById(pid);
                    string line = $"/proc/{pid}/cmdline";
                    if (!p.HasExited && (!File.Exists(line) || File.ReadAllText(line).Contains(ScriptName(false), StringComparison.Ordinal))) return "an update is being installed right now";
                }
                catch (Exception e) when (e is ArgumentException or InvalidOperationException or IOException or UnauthorizedAccessException) { }
            // "clear": the script was deleting the folder, so nothing in it is needed
            if (!File.Exists(Path.Combine(work, "clear")) && Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any())
                return global::VibeMenuCardManager.Core.About.AppLog.Say($"an earlier update was cut off half way. Update again: that finishes it first", $"an earlier update was cut off half way, and files of the installed version are in {old}. Update again: that finishes it or puts them back first");
            return null;
        }
        catch (UnauthorizedAccessException e) { return e.Message; }
    }

    /// <summary>Tests: runs right after a package was unpacked, on the same thread.</summary>
    [ThreadStatic] internal static Action? AfterUnpackForTests;

    /// <summary>Unpacks a checked package into the updater's folder and checks its list against its files. On the same
    /// drive, so that each file later needs only a rename. Throws when Blocked.</summary>
    public static string Stage(string package, string appDir)
    {
        string work = Work(appDir), staged = Path.Combine(work, "new");
        if (Blocked(appDir) is string why) throw new UpdateException(why);
        Clear(appDir.TrimEnd(Path.DirectorySeparatorChar, '/'));
        Directory.CreateDirectory(staged);
        if (package.EndsWith(".zip", StringComparison.OrdinalIgnoreCase)) ZipFile.ExtractToDirectory(package, staged);
        else if (package.EndsWith(".tar.gz", StringComparison.OrdinalIgnoreCase))
        {
            using var gz = new GZipStream(File.OpenRead(package), CompressionMode.Decompress);
            System.Formats.Tar.TarFile.ExtractToDirectory(gz, staged, overwriteFiles: true);
        }
        else throw new UpdateException($"{Path.GetFileName(package)}: not a package this updater unpacks");
        // a package has one folder at its top: its contents are what is wanted
        var subs = Directory.GetDirectories(staged);
        if (subs.Length == 1 && Directory.GetFiles(staged).Length == 0)
        {
            AfterUnpackForTests?.Invoke();
            // Try again for a while: a virus scanner may have a new file open, and Windows then refuses to rename its folder.
            string lifted = Path.Combine(work, "lift");
            Patiently(() => Directory.Move(subs[0], lifted));
            Patiently(() => Directory.Delete(staged));
            Patiently(() => Directory.Move(lifted, staged));
        }
        if (Manifest(staged) is not { } list) throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package has no list of its files ({ManifestName}): not installed"));
        var files = Files(staged).Where(f => !Names.Equals(f, ManifestName)).ToList();
        if (files.FirstOrDefault(f => !list.ContainsKey(f)) is string extra) throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package holds a file its list does not name ({extra}): not installed"));
        if (list.Keys.FirstOrDefault(f => !File.Exists(Path.Combine(staged, f.Replace('/', Path.DirectorySeparatorChar)))) is string missing)
            throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package's list names a file it does not hold ({missing}): not installed"));
        return staged;
    }

    static void Patiently(Action move)
    {
        for (int i = 0; ; i++)
        {
            try { move(); return; }
            catch (Exception e) when ((e is IOException or UnauthorizedAccessException) && i < Waits.Length) { Thread.Sleep(Waits[i]); }
        }
    }

    /// <summary>Deletes the updater's folder, unless it is Blocked.</summary>
    public static void Unstage(string appDir)
    {
        try { if (Blocked(appDir) == null) Clear(appDir.TrimEnd(Path.DirectorySeparatorChar, '/')); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The installed version's list. Throws UpdateException, before any download, when there is none or the folder
    /// cannot be written.</summary>
    public static Dictionary<string, string> Installed(string appDir)
    {
        const string page = "Download the new version from the release page and unpack it into a new, empty folder";
        var mine = Manifest(appDir) ?? throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this copy cannot update itself. {page}", $"this copy has no list of its own files ({ManifestName}), so they cannot be told from other files in {appDir}. {page}"));
        string work = Work(appDir);
        if (Directory.Exists(work)) return mine;
        try { Directory.CreateDirectory(work); Directory.Delete(work); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new UpdateException($"{appDir} cannot be written to ({e.Message.TrimEnd('.')}). {page}"); }
        return mine;
    }

    /// <param name="Swap">In both versions, with other contents.</param>
    /// <param name="Put">Only in the new version.</param>
    /// <param name="Drop">Only in the installed version: removed.</param>
    /// <param name="Keep">Changed by the player and replaced: their copy is kept as `Kept`.</param>
    /// <param name="Same">The same in both: not touched.</param>
    public sealed record UpdatePlan(IReadOnlyList<string> Swap, IReadOnlyList<string> Put, IReadOnlyList<string> Drop,
                                    IReadOnlyList<(string Path, string Kept)> Keep, int Same);

    /// <summary>The program itself is replaced last and put back first, so that for as long as possible there is one that
    /// starts.</summary>
    static int Rank(string rel) =>
        rel.Contains('/') || !rel.StartsWith("AetherCardManager", StringComparison.OrdinalIgnoreCase) ? 0
        : rel.Equals("AetherCardManager", StringComparison.OrdinalIgnoreCase) || rel.Equals("AetherCardManager.exe", StringComparison.OrdinalIgnoreCase) ? 2 : 1;

    /// <summary>Plans the install file by file and writes the plan for the script. A file in neither list is never touched,
    /// and one the player changed is kept under another name. Throws UpdateException, with nothing changed, when a new file
    /// would land on one of the player's.</summary>
    public static UpdatePlan Plan(string appDir, string staged)
    {
        appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
        const string elsewhere = "Move it somewhere else and update again, or download the new version from the release page into a new, empty folder";
        var mine = Installed(appDir);
        var theirs = Manifest(staged) ?? throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package has no list of its files ({ManifestName}): not installed"));
        string At(string rel) => Path.Combine(appDir, rel.Replace('/', Path.DirectorySeparatorChar));
        var swap = new List<string>();
        var put = new List<string>();
        var keep = new List<(string Path, string Kept)>();
        int same = 0;
        var taken = new HashSet<string>(theirs.Keys, Names) { ManifestName };
        foreach (var (rel, sha) in theirs.OrderBy(f => Rank(f.Key)).ThenBy(f => f.Key, StringComparer.Ordinal))
        {
            if (Directory.Exists(At(rel)))
                throw new UpdateException($"{At(rel)} is a folder, and the new version has a file of that name. {elsewhere}");
            if (File.Exists(At(rel)) && !mine.ContainsKey(rel))
                throw new UpdateException($"{At(rel)} is not a file the Card Manager put there, and the new version has a file of that name. {elsewhere}");
            for (int i = rel.IndexOf('/'); i >= 0; i = rel.IndexOf('/', i + 1))
                if (File.Exists(At(rel[..i])) && !(mine.ContainsKey(rel[..i]) && !theirs.ContainsKey(rel[..i])))
                    throw new UpdateException($"{At(rel[..i])} is a file, and the new version has a folder of that name. {elsewhere}");
            if (!File.Exists(At(rel))) { put.Add(rel); continue; }
            if (mine[rel] == sha) { same++; continue; }             // the release did not change it: whatever is there stays
            string have = Sha(At(rel));
            if (have == sha) { same++; continue; }
            swap.Add(rel);
            if (have != mine[rel]) keep.Add((rel, KeptName(appDir, rel, taken)));
        }
        // the list goes in first, so that the folder always says which version it is getting
        if (Sha(At(ManifestName)) != Sha(Path.Combine(staged, ManifestName))) swap.Insert(0, ManifestName);
        // a file the player changed is theirs once the new version drops it
        var drop = mine.Keys.Where(rel => !theirs.ContainsKey(rel) && File.Exists(At(rel)) && Sha(At(rel)) == mine[rel]).Order(StringComparer.Ordinal).ToList();
        string work = Path.GetDirectoryName(staged)!;
        string Sum(string rel) => (Names.Equals(rel, ManifestName) ? Sha(Path.Combine(staged, ManifestName)) : theirs[rel]) + "  " + rel;
        WriteList(Path.Combine(work, "sums.txt"), swap.Concat(put).Select(Sum));
        WriteList(Path.Combine(work, "put.txt"), put);
        WriteList(Path.Combine(work, "drop.txt"), drop);
        WriteList(Path.Combine(work, "keep.txt"), keep.Select(k => k.Path + "\t" + k.Kept));
        WriteList(Path.Combine(work, "swap.txt"), swap);        // last: without it the script does nothing
        return new UpdatePlan(swap, put, drop, keep, same);
    }

    /// <summary>The last line of each list. The script does not trust a list without it: a power cut may have cut it
    /// short.</summary>
    public const string ListEnd = "/end";

    /// <summary>Writes a list through to the disk: after a power cut there must be no moved file without the list that says
    /// so.</summary>
    static void WriteList(string path, IEnumerable<string> lines) => WriteDurable(path, Encoding.UTF8.GetBytes(string.Concat(lines.Select(l => l + "\n")) + ListEnd + "\n"));

    static void WriteDurable(string path, byte[] bytes)
    {
        using var f = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None);
        f.Write(bytes);
        f.Flush(flushToDisk: true);
    }

    /// <summary>The name the player's changed copy is kept under: "BGM (your changed copy).MUS", with a number when that is
    /// taken.</summary>
    static string KeptName(string appDir, string rel, HashSet<string> taken)
    {
        string dir = rel.Contains('/') ? rel[..(rel.LastIndexOf('/') + 1)] : "", name = rel[dir.Length..];
        string ext = Path.GetExtension(name), stem = name[..(name.Length - ext.Length)];
        for (int i = 1; ; i++)
        {
            string kept = $"{dir}{stem} (your changed copy{(i == 1 ? "" : " " + i)}){ext}";
            string full = Path.Combine(appDir, kept.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(full) && !Directory.Exists(full) && taken.Add(kept)) return kept;
        }
    }

    /// <summary>What to tell the player about the ".old" folder that early versions left with their own files in it; null
    /// when there is none. It is never changed.</summary>
    public static string? OldFolderNotice(string appDir)
    {
        try
        {
            appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
            string old = appDir + ".old";
            if (!Directory.Exists(Path.Combine(old, "release")) || !File.Exists(Path.Combine(old, "NOTICE.txt")) || Manifest(appDir) is not { } mine) return null;
            var others = Files(old).Where(f => !mine.ContainsKey(f) && !Names.Equals(f, ManifestName)).ToList();
            if (others.Count == 0)
                return $"An earlier update left the previous version in {old}. It holds only the Card Manager's own files: you can delete that folder.";
            return $"An earlier update moved everything that was in this folder to {old}. {others.Count} " + (others.Count == 1 ? "file there is" : "files there are") +
                   $" not the Card Manager's own (for example {others[0]}): if they are yours, move them back." +
                   "";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
}
