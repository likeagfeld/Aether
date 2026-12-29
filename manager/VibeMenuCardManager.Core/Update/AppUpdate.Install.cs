// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: unpacking it beside the app and planning which files change. Only files the package lists are ever touched.
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    /// <summary>The package's own list of its files, at its top: a line a file, "&lt;sha256&gt;  &lt;path&gt;" ('/' between
    /// folders, LF, sha256sum's format; the list itself is not in it; manager/release/unixpack.py writes it). An
    /// installed copy keeps it, so the next update knows which files in the folder are the Card Manager's and whether
    /// the player has changed one; everything else there is the player's and is never touched.</summary>
    public const string ManifestName = "aether-files.txt";
    /// <summary>The updater's own folder inside the app's folder: the new version is unpacked into its "new", the old
    /// version's files step aside into its "old" as the new ones go in, and the plan and the updater script are in it,
    /// so a cut-off update can be finished from there. The one folder the updater deletes whole, and only when it no
    /// longer holds the only copy of an old file.</summary>
    public const string WorkName = ".aether-update";

    /// <summary>File names as the file system here tells them apart.</summary>
    static StringComparer Names => OperatingSystem.IsLinux() ? StringComparer.Ordinal : StringComparer.OrdinalIgnoreCase;

    /// <summary>A manifest line the updater may act on: a relative path that stays inside the folder and outside the
    /// updater's own.</summary>
    static bool Listable(string rel) =>
        rel.Length > 0 && !rel.Any(c => char.IsControl(c) || c is '\\' or ':') && !rel.StartsWith('/') &&
        rel.Split('/') is var parts && parts.All(p => p is not ("" or "." or "..") && p.Trim() == p) && !Names.Equals(parts[0], WorkName);

    /// <summary>Every file under `dir`, '/'-separated, sorted.</summary>
    public static List<string> Files(string dir) =>
        [.. Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).Select(f => Path.GetRelativePath(dir, f).Replace(Path.DirectorySeparatorChar, '/'))
                     .Order(StringComparer.Ordinal)];

    /// <summary>A file's SHA-256, lower-case hex.</summary>
    public static string Sha(string file)
    {
        using var f = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        return Convert.ToHexStringLower(SHA256.HashData(f));
    }

    /// <summary>`dir`'s list of the Card Manager's own files, each with its SHA-256; null when there is none, it cannot
    /// be read, or a line is not "&lt;sha256&gt;  &lt;path&gt;" with a path the updater may act on: then nothing in the
    /// folder can be told from the player's files.</summary>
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

    /// <summary>Why the updater's folder in `appDir` may not be cleared, else null: an updater script is at work in it
    /// right now, or an update was cut off and its "old" holds the only copy of files of the installed version.</summary>
    public static string? Blocked(string appDir)
    {
        string work = Work(appDir), old = Path.Combine(work, "old");
        try
        {
            // the Windows script holds "lock" open; the sh one keeps its process id in lock.d
            if (File.Exists(Path.Combine(work, "lock")))
                try { using var probe = new FileStream(Path.Combine(work, "lock"), FileMode.Open, FileAccess.ReadWrite, FileShare.None); }
                catch (IOException) { return "an update is being installed right now"; }
            if (File.Exists(Path.Combine(work, "lock.d", "pid")) && int.TryParse(File.ReadAllText(Path.Combine(work, "lock.d", "pid")).Trim(), out int pid))
                try
                {
                    // (after a power cut that number can be any process's: only an updater script counts)
                    using var p = System.Diagnostics.Process.GetProcessById(pid);
                    string line = $"/proc/{pid}/cmdline";
                    if (!p.HasExited && (!File.Exists(line) || File.ReadAllText(line).Contains(ScriptName(false), StringComparison.Ordinal))) return "an update is being installed right now";
                }
                catch (Exception e) when (e is ArgumentException or InvalidOperationException or IOException or UnauthorizedAccessException) { }
            // ("clear": the script was clearing the folder, nothing in it is needed any more)
            if (!File.Exists(Path.Combine(work, "clear")) && Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any())
                return global::VibeMenuCardManager.Core.About.AppLog.Say($"an earlier update was cut off half way. Update again: that finishes it first", $"an earlier update was cut off half way, and files of the installed version are in {old}. Update again: that finishes it or puts them back first");
            return null;
        }
        catch (UnauthorizedAccessException e) { return e.Message; }
    }

    /// <summary>Unpacks a verified package into the updater's folder inside the app's (same volume: each file then
    /// goes in with one rename), a single top folder in the package lifted away, and checks that the package's list
    /// names exactly its files. Returns that folder. Refused (Blocked) while the updater's folder may not be cleared.</summary>
    /// <summary>Tests: run on the unpacking thread once the package is unpacked, before its folder is renamed.</summary>
    [ThreadStatic] internal static Action? AfterUnpackForTests;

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
        // package.ps1 packs one folder (AetherCardManager/, <rid>/): its contents are the app's folder
        var subs = Directory.GetDirectories(staged);
        if (subs.Length == 1 && Directory.GetFiles(staged).Length == 0)
        {
            AfterUnpackForTests?.Invoke();
            // Windows renames no folder while a file in it is open, and a virus scan or the indexer opens freshly
            // unpacked programs for a moment: tried again, as the updater does for its own moves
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

    /// <summary>Removes the updater's own folder from the app's (a staged version that will not be installed); left
    /// alone while it may not be cleared (Blocked).</summary>
    public static void Unstage(string appDir)
    {
        try { if (Blocked(appDir) == null) Clear(appDir.TrimEnd(Path.DirectorySeparatorChar, '/')); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The installed version's list of its own files. An UpdateException when the folder has none, or when
    /// the updater's own folder cannot be made in it (an AppImage's read-only mount, a folder the player may not write
    /// to): the update is refused before anything is downloaded.</summary>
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

    /// <param name="Swap">files both versions have, with other contents: the installed one steps aside, the new one goes in.</param>
    /// <param name="Put">files only the new version has.</param>
    /// <param name="Drop">files of the installed version that the new one no longer has: removed.</param>
    /// <param name="Keep">files of the installed version the player has changed (not the bytes its list names) that the
    /// new version replaces: the player's copy is kept in the folder under `Kept`.</param>
    /// <param name="Same">files that are the same in both versions: not touched at all.</param>
    public sealed record UpdatePlan(IReadOnlyList<string> Swap, IReadOnlyList<string> Put, IReadOnlyList<string> Drop,
                                    IReadOnlyList<(string Path, string Kept)> Keep, int Same);

    /// <summary>The order files go in: the program itself last (and back first when an update is undone), so the app
    /// that is there starts, and can finish or undo a cut-off update, for as much of the update as possible.</summary>
    static int Rank(string rel) =>
        rel.Contains('/') || !rel.StartsWith("AetherCardManager", StringComparison.OrdinalIgnoreCase) ? 0
        : rel.Equals("AetherCardManager", StringComparison.OrdinalIgnoreCase) || rel.Equals("AetherCardManager.exe", StringComparison.OrdinalIgnoreCase) ? 2 : 1;

    /// <summary>What installing the staged version does to the app's folder, file by file, written to the updater's
    /// folder for the script (swap.txt, put.txt, drop.txt, keep.txt). Only files in the installed version's list or
    /// the new one's are in it: the folder itself is never renamed or deleted, and a file that is in neither list is
    /// never moved, replaced or removed. A file both lists name with the same SHA-256 is not touched (so a file the
    /// player changed stays as it is while the shipped one does not change); one the player changed and the new version
    /// replaces is kept beside it under another name; one they changed and the new version drops stays where it is.
    /// Where a player's file would be touched the update is refused (UpdateException) with nothing changed: no list of
    /// the installed version's files, or a file or folder of the player's with the name of a new file.</summary>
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
            if (mine[rel] == sha) { same++; continue; }             // the shipped file did not change: whatever is there stays
            string have = Sha(At(rel));
            if (have == sha) { same++; continue; }
            swap.Add(rel);
            if (have != mine[rel]) keep.Add((rel, KeptName(appDir, rel, taken)));
        }
        // the list goes in first: from then on the folder says which version's files it is getting
        if (Sha(At(ManifestName)) != Sha(Path.Combine(staged, ManifestName))) swap.Insert(0, ManifestName);
        // a dropped file the player changed is theirs now: it stays (it is in no list any more)
        var drop = mine.Keys.Where(rel => !theirs.ContainsKey(rel) && File.Exists(At(rel)) && Sha(At(rel)) == mine[rel]).Order(StringComparer.Ordinal).ToList();
        string work = Path.GetDirectoryName(staged)!;
        string Sum(string rel) => (Names.Equals(rel, ManifestName) ? Sha(Path.Combine(staged, ManifestName)) : theirs[rel]) + "  " + rel;
        WriteList(Path.Combine(work, "sums.txt"), swap.Concat(put).Select(Sum));
        WriteList(Path.Combine(work, "put.txt"), put);
        WriteList(Path.Combine(work, "drop.txt"), drop);
        WriteList(Path.Combine(work, "keep.txt"), keep.Select(k => k.Path + "\t" + k.Kept));
        WriteList(Path.Combine(work, "swap.txt"), swap);        // last: the script does nothing without it
        return new UpdatePlan(swap, put, drop, keep, same);
    }

    /// <summary>The last line of each of the plan's lists (no file's name: a listed path never starts with '/'). The
    /// script requires it: a list that a power cut left empty or cut short has none, and is not trusted.</summary>
    public const string ListEnd = "/end";

    /// <summary>A list of the plan, on the disk before this returns: the script moves files moments later, and after a
    /// power cut those moves must not be there without the list that says what they were.</summary>
    static void WriteList(string path, IEnumerable<string> lines) => WriteDurable(path, Encoding.UTF8.GetBytes(string.Concat(lines.Select(l => l + "\n")) + ListEnd + "\n"));

    static void WriteDurable(string path, byte[] bytes)
    {
        using var f = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None);
        f.Write(bytes);
        f.Flush(flushToDisk: true);
    }

    /// <summary>The name a player's changed copy of a shipped file is kept under, beside it: "BGM (your changed
    /// copy).MUS", with a number when that is taken.</summary>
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

    /// <summary>What to tell the player about a &lt;folder&gt;.old beside the app's folder, else null (none there, or
    /// not a Card Manager's). 0.1, 0.2 and the 0.3 betas renamed the whole folder to that at an update, the player's
    /// own files with it. This version never deletes or changes it: it says where it is and what in it is not one of
    /// this version's own files (the old version left no list of its own, so a file only it had counts too).</summary>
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
