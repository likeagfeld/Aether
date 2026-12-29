// Aether Card Manager, GPL-3.0-or-later.
// Moves a card's old /vibemenu folder, with the player's saves in it, to /aether: backed up and checked first, then renamed.
using System.Security.Cryptography;
using System.Text.Json;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Card;

public enum CardFolderState { None, New, Old, Both }

/// <param name="Moved">False when there was nothing to move.</param>
/// <param name="BackupDir">The copy of the old folder on this PC; null when nothing moved.</param>
public sealed record FolderMigrationReport(bool Moved, string? BackupDir, int Files, long Bytes, List<string> Log);

public static class CardFolderMigration
{
    const string ManifestFile = "manifest.json";
    const string BigMusic = "MUSIC/BGM.MUS";

    /// <summary>The files an install replaces; Rollback puts these back from the backup.</summary>
    static readonly string[] InstallOwned = ["GAMES.DB", "ART.PAK", "LIBRARY.IDX", "LAUNCHER.BIN", "VRTILES.BIN", "LOADBG.BIN", "CHEATS.PAK"];

    /// <summary>Tests: a failure right before and right after the move.</summary>
    internal static Action? BeforeMove, AfterMove;

    public sealed record Entry(string Path, long Size, string? Sha256);

    public static CardFolderState Detect(string card)
    {
        bool o = Directory.Exists(System.IO.Path.Combine(card, CardPaths.OldFolder));
        bool n = Directory.Exists(System.IO.Path.Combine(card, CardPaths.Folder));
        return o && n ? CardFolderState.Both : o ? CardFolderState.Old : n ? CardFolderState.New : CardFolderState.None;
    }

    /// <summary>Where the copies of moved folders are kept, apart from the backups that are deleted when they get old.</summary>
    public static string BackupRoot() => System.IO.Path.Combine(System.IO.Path.GetDirectoryName(Backup.CardBackup.Root())!, "Migrations");

    /// <summary>Said before a write that leaves nothing at /autoboot.iso, so that the player knows where the card starts.
    /// Only the official menu.bin is sure to show the Satiator's file list.</summary>
    public const string NoAutobootLine = "Nothing will be at /autoboot.iso: the card will start at the Satiator's own file list. Open the aether folder there and start Aether.iso";
    public const string NoAutobootOtherMenuBinLine = "Nothing will be at /autoboot.iso: open the aether folder in the menu this card starts with and start Aether.iso";

    public static string[] BuildWrites(string root, MenuMode? mode = null, bool restoreOtherMenu = false, bool menuBin = false)
    {
        var w = new List<string>();
        var m = mode ?? MenuImage.Mode(root) ?? MenuMode.Main;
        string menu = menuBin ? "" : "; /menu.bin is never touched";
        if (Detect(root) == CardFolderState.Old)
            w.Add("/vibemenu is renamed to /aether (your saves, favorites and settings move with it; it is backed up to this PC and checked first)");
        if (m == MenuMode.Main)
            w.Add($"/autoboot.iso, the Aether menu (the old one is kept as a .bak copy; your other files are not touched{menu})" +
                  (File.Exists(System.IO.Path.Combine(root, "aether", "Aether.iso")) ? "; Aether's copy in /aether is removed" : ""));
        else
        {
            w.Add($"/aether/Aether.iso, the Aether menu (you start it from your other menu, which is left as it is{menu})");
            string main = System.IO.Path.Combine(root, "autoboot.iso");
            bool aethers = MenuImage.IsAether(main);
            if (aethers) w.Add("Aether's old /autoboot.iso is kept as a .bak copy");
            if (restoreOtherMenu && MenuImage.RestorableBackup(root) is string bak)
                w.Add($"/autoboot.iso: your other menu, put back from its backup ({bak})");
            else if (aethers || !File.Exists(main) && MenuImage.Mode(root) != MenuMode.OtherMenu)    // only when it goes now, not at every later update
                w.Add(menuBin || OfficialMenu.Pinned.Kind(root) == MenuBinKind.Official ? NoAutobootLine : NoAutobootOtherMenuBinLine);
        }
        if (menuBin) w.Add("/menu.bin, the official Satiator menu (this card has none)");
        w.Add("Aether's game list and covers (built from the games on the card) and the menu's other files in /aether");
        return [.. w];
    }

    public static string BothMessage(string card) =>
        $"{card} has both /{CardPaths.OldFolder} (the menu's folder before the Aether rename) and /{CardPaths.Folder}. Nothing was " +
        $"changed. Keep the one with your saves: if /{CardPaths.Folder} only holds what a release copied in, delete it and run " +
        "Update card again; otherwise move your files across by hand.";

    static string Sha(string p)
    {
        using var f = File.OpenRead(p);
        return Convert.ToHexStringLower(SHA256.HashData(f));
    }

    static string Rel(string root, string full) => System.IO.Path.GetRelativePath(root, full).Replace(System.IO.Path.DirectorySeparatorChar, '/');
    static string Host(string root, string rel) => System.IO.Path.Combine(root, rel.Replace('/', System.IO.Path.DirectorySeparatorChar));

    /// <summary>Every file below `dir` with its size and hash; the music, about 1 GB, by size only.</summary>
    public static List<Entry> Inventory(string dir, Action<string>? progress = null)
    {
        var o = new List<Entry>();
        foreach (var f in Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).OrderBy(x => x, StringComparer.Ordinal))
        {
            string rel = Rel(dir, f);
            progress?.Invoke(rel);
            long size = new FileInfo(f).Length;
            o.Add(new Entry(rel, size, rel.Equals(BigMusic, StringComparison.OrdinalIgnoreCase) ? null : Sha(f)));
        }
        return o;
    }

    /// <summary>How `dir` differs from the list; empty means nothing is missing or changed. Files that are not in the list,
    /// such as those Windows or macOS add, are no difference; `extras` collects them.</summary>
    public static List<string> Compare(string dir, IReadOnlyList<Entry> want, Action<string>? progress = null, List<string>? extras = null)
    {
        var diffs = new List<string>();
        var have = Inventory(dir, progress).ToDictionary(e => e.Path, StringComparer.OrdinalIgnoreCase);
        foreach (var w in want)
        {
            if (!have.Remove(w.Path, out var h)) { diffs.Add($"missing {w.Path}"); continue; }
            if (h.Size != w.Size) diffs.Add($"{w.Path}: {h.Size} B, expected {w.Size} B");
            else if (w.Sha256 != null && h.Sha256 != w.Sha256) diffs.Add($"{w.Path}: content differs");
        }
        extras?.AddRange(have.Keys);
        return diffs;
    }

    internal static void VerifyVolume(string card, string? confirmedIdentity)
    {
        if (confirmedIdentity == null) return;
        string now = VolumeResolver.Resolve(card).Identity ?? "unresolvable";
        if (now != confirmedIdentity) throw new CardChangedException(card, confirmedIdentity, now);
    }

    /// <summary>Moves /vibemenu to /aether: copy to this PC, check, move, check. Throws, with nothing touched, when both
    /// folders are there: two folders of saves are never merged.</summary>
    public static FolderMigrationReport Migrate(string card, string? confirmedIdentity, string cardName, DateTime nowUtc,
                                                Action<string>? progress = null, string? backupRoot = null)
    {
        var log = new List<string>();
        var state = Detect(card);
        if (state == CardFolderState.Both) throw new InstallException(BothMessage(card));
        if (state != CardFolderState.Old) return new FolderMigrationReport(false, null, 0, 0, log);
        try { VerifyVolume(card, confirmedIdentity); }
        catch (CardChangedException e) { throw new InstallException(e.Message, e); }
        string old = System.IO.Path.Combine(card, CardPaths.OldFolder), neu = System.IO.Path.Combine(card, CardPaths.Folder);

        // copy to this PC, then read every copy back
        string dir = System.IO.Path.Combine(backupRoot ?? BackupRoot(), cardName, nowUtc.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture));
        string copy = System.IO.Path.Combine(dir, CardPaths.OldFolder);
        if (Directory.Exists(dir)) throw new InstallException($"backup folder {dir} already exists: nothing was changed, try again");
        progress?.Invoke($"Backing up /{CardPaths.OldFolder} to the PC");
        List<Entry> man;
        try { man = Inventory(old, f => progress?.Invoke($"Backing up {f}")); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            throw new InstallException($"/{CardPaths.OldFolder} could not be read ({e.Message}); nothing on the card was changed", e);
        }
        long need = man.Sum(e => e.Size) + (64L << 20);
        if (FreeBytes(backupRoot ?? BackupRoot()) is long free && free < need)
            throw new InstallException($"this PC needs {need >> 20} MB free for the backup of /{CardPaths.OldFolder} and has {free >> 20} MB; " +
                                       "nothing on the card was changed");
        try
        {
            Directory.CreateDirectory(copy);
            foreach (var e in man)
            {
                string dst = Host(copy, e.Path);
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(dst)!);
                File.Copy(Host(old, e.Path), dst, overwrite: false);
            }
            var bad = Compare(copy, man, f => progress?.Invoke($"Checking the backup: {f}"));
            if (bad.Count > 0) throw new IOException($"the copy does not match the card ({string.Join("; ", bad.Take(5))})");
            File.WriteAllText(System.IO.Path.Combine(dir, ManifestFile), JsonSerializer.Serialize(man));   // written last: only a checked copy has one
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            try { Directory.Delete(dir, recursive: true); } catch (IOException) { } catch (UnauthorizedAccessException) { }   // only our own unfinished copy
            throw new InstallException($"the PC backup of /{CardPaths.OldFolder} failed ({e.Message}); nothing on the card was changed", e);
        }
        log.Add($"backed up /{CardPaths.OldFolder}: {man.Count} files, {man.Sum(e => e.Size)} B, to {dir} (every copy checked)");

        // One rename on the confirmed drive. A power cut during it can still do harm, so every later error must name the backup.
        try { VerifyVolume(card, confirmedIdentity); }
        catch (CardChangedException e) { throw new InstallException(e.Message + "; nothing on the card was changed", e); }
        if (Directory.Exists(neu)) throw new InstallException(BothMessage(card));
        progress?.Invoke($"Moving /{CardPaths.OldFolder} to /{CardPaths.Folder}");
        BeforeMove?.Invoke();
        try { Directory.Move(old, neu); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            throw new InstallException($"could not move /{CardPaths.OldFolder} to /{CardPaths.Folder} ({e.Message}); nothing else on the card was changed. " +
                                       $"Backup: {dir}", e);
        }
        AfterMove?.Invoke();
        log.Add($"moved /{CardPaths.OldFolder} to /{CardPaths.Folder}");

        // check, else move back, and only on the confirmed card
        var extras = new List<string>();
        List<string> diff;
        try { diff = Directory.Exists(old) ? ["/" + CardPaths.OldFolder + " still exists"] : Compare(neu, man, f => progress?.Invoke($"Checking {f}"), extras); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { diff = [$"/{CardPaths.Folder} could not be read ({e.Message})"]; }
        if (diff.Count > 0)
        {
            string back;
            try { VerifyVolume(card, confirmedIdentity); if (!Directory.Exists(old)) Directory.Move(neu, old); back = $"moved back to /{CardPaths.OldFolder}"; }
            catch (CardChangedException e) { back = $"NOT moved back: {e.Message}"; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { back = $"could NOT move it back ({e.Message})"; }
            throw new InstallException($"after the move /{CardPaths.Folder} does not match the backup ({string.Join("; ", diff.Take(5))}); {back}. " +
                                       $"Backup: {dir}");
        }
        log.Add($"checked /{CardPaths.Folder}: every file as backed up" + (extras.Count > 0 ? $" (and {extras.Count} new: {string.Join(", ", extras.Take(5))})" : ""));
        File.WriteAllLines(System.IO.Path.Combine(dir, "migration.log"), log);
        return new FolderMigrationReport(true, dir, man.Count, man.Sum(e => e.Size), log);
    }

    static long? FreeBytes(string path)
    {
        try
        {
            string full = System.IO.Path.GetFullPath(path);
            return System.IO.Path.GetPathRoot(full) is { Length: > 0 } r ? new DriveInfo(r).AvailableFreeSpace : null;
        }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { return null; }
    }

    static bool IsVibeMenuImage(string p) =>
        Disc.SystemIdReader.ReadImage(p) is { } s && s.Title.StartsWith("VIBEMENU", StringComparison.Ordinal);

    /// <summary>Undoes a move: renames the folder back and restores the files an install replaced. Saves, favorites and
    /// settings stay as they are now. Refuses, with nothing changed, unless the backup is this card's and complete and an
    /// old autoboot.iso is there; can be run again after a stop.</summary>
    public static List<string> Rollback(string card, string backupDir, string? confirmedIdentity, string? cardName = null)
    {
        var log = new List<string>();
        try { VerifyVolume(card, confirmedIdentity); }
        catch (CardChangedException e) { throw new InstallException(e.Message, e); }
        string old = System.IO.Path.Combine(card, CardPaths.OldFolder), neu = System.IO.Path.Combine(card, CardPaths.Folder);
        string full = System.IO.Path.TrimEndingDirectorySeparator(System.IO.Path.GetFullPath(backupDir));
        string copy = System.IO.Path.Combine(full, CardPaths.OldFolder);
        if (!Directory.Exists(copy) || !File.Exists(System.IO.Path.Combine(full, "migration.log")))
            throw new InstallException($"{backupDir} is not a completed move's backup (no /{CardPaths.OldFolder} copy or migration.log); nothing was changed");
        if (cardName != null && !string.Equals(System.IO.Path.GetFileName(System.IO.Path.GetDirectoryName(full)), cardName, StringComparison.OrdinalIgnoreCase))
            throw new InstallException($"{backupDir} is another card's backup (this card is {cardName}); nothing was changed");
        string iso = System.IO.Path.Combine(card, "autoboot.iso");
        var bak = Directory.EnumerateFiles(card, "autoboot.iso.bak-*").OrderByDescending(p => p, StringComparer.Ordinal).FirstOrDefault(IsVibeMenuImage);
        bool isoBack = File.Exists(iso) && IsVibeMenuImage(iso);
        if (bak == null && !isoBack)
            throw new InstallException("no VibeMenu autoboot.iso.bak-* on the card to go back to; nothing was changed");
        var state = Detect(card);
        if (state == CardFolderState.New) { Directory.Move(neu, old); log.Add($"moved /{CardPaths.Folder} back to /{CardPaths.OldFolder}"); }
        else if (state != CardFolderState.Old)                                    // the other case is an undo that was stopped after its move
            throw new InstallException($"rollback needs /{CardPaths.Folder} alone on the card (now: {state}); nothing was changed");
        string stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture);
        foreach (var f in Directory.EnumerateFiles(copy, "*", SearchOption.AllDirectories))
        {
            string rel = Rel(copy, f);
            bool owned = InstallOwned.Contains(rel, StringComparer.OrdinalIgnoreCase) || rel.StartsWith("THEMES/", StringComparison.OrdinalIgnoreCase)
                         || rel.Equals(BigMusic, StringComparison.OrdinalIgnoreCase);
            if (!owned) continue;
            string dst = Host(old, rel), tmp = dst + Installer.StageSuffix;
            bool music = rel.Equals(BigMusic, StringComparison.OrdinalIgnoreCase);
            if (File.Exists(dst) && new FileInfo(dst).Length == new FileInfo(f).Length && (music || Sha(dst) == Sha(f))) continue;   // already back
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(dst)!);
            File.Copy(f, tmp, overwrite: true);
            File.SetAttributes(tmp, File.GetAttributes(tmp) & ~FileAttributes.ReadOnly);
            if (File.Exists(dst))
            {
                File.SetAttributes(dst, File.GetAttributes(dst) & ~FileAttributes.ReadOnly);
                if (music) File.Delete(dst);                                      // the release's music is installed again anyway
                else { File.Move(dst, dst + ".aether-" + stamp); log.Add($"kept the newer /{CardPaths.OldFolder}/{rel} as {System.IO.Path.GetFileName(dst)}.aether-{stamp}"); }
            }
            File.Move(tmp, dst);
            log.Add($"restored /{CardPaths.OldFolder}/{rel}");
        }
        if (bak != null && !isoBack)
        {
            if (File.Exists(iso)) File.Move(iso, iso + ".aether-" + stamp);
            File.Move(bak, iso);
            log.Add($"restored /autoboot.iso from {System.IO.Path.GetFileName(bak)}");
        }
        return log;
    }
}
