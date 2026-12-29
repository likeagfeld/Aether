// Aether Card Manager, GPL-3.0-or-later.
// Stages a backup's files into the open card, like any other edit. Only Save changes writes them, and never /menu.bin.
using System.Text;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.Core.Backup;

public enum RestoreAction { WillRestore, Unchanged, Skipped }

public sealed record RestoreDiffEntry(string CardPath, RestoreAction Action, string Reason);

public static class CardRestore
{
    static string Host(string root, string sdPath) => Path.Combine(root, sdPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));

    static string Sha256Hex(byte[] data) => Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(data));

    /// <summary>Whether a file can be restored, else why not. A shared folder's BOX.TGA cannot: it belongs to several
    /// games.</summary>
    static (bool Ok, string Reason) CanStage(CardLoad load, string cardPath)
    {
        if (CardBackup.FixedFiles.Contains(cardPath)) return (true, "USEREDIT.INI/FAVS.TXT/PERGAME.INI/CHEATS.PAK");
        if (cardPath.StartsWith("/aether/SAVES/", StringComparison.Ordinal)) return (true, "a save file");
        string rel = cardPath.TrimStart('/');
        if (Path.GetFileName(rel).Equals("BOX.TGA", StringComparison.OrdinalIgnoreCase))
        {
            string folder = rel.Length > "BOX.TGA".Length ? rel[..^"/BOX.TGA".Length] : "";
            bool has = load.Rows.Any(r => !r.Removed && r.OwnFolder && r.Folder == folder);
            return has ? (true, "this folder's own cover") : (false, "a shared folder's BOX.TGA belongs to no single game: no safe place to stage it");
        }
        string name = Path.GetFileName(rel).ToUpperInvariant();
        if (name is "FOLDER.PNG" or "FOLDER.JPG" or "FOLDER.TGA")
        {
            string folder = rel.Length > name.Length ? rel[..^(name.Length + 1)] : "";
            bool has = load.Folders.Any(f => f.Path == folder);
            return has ? (true, "this folder's art") : (false, "this folder no longer exists on the card");
        }
        return (false, "not a file this app restores");
    }

    /// <summary>What the backup would change on the card now; reads only.</summary>
    public static List<RestoreDiffEntry> Plan(CardLoad load, string root, SnapshotInfo snap)
    {
        var o = new List<RestoreDiffEntry>();
        foreach (var f in snap.Manifest.Files.OrderBy(f => f.CardPath, StringComparer.Ordinal))
        {
            string host = Host(root, f.CardPath);
            string? curHash = null;
            try { if (File.Exists(host)) curHash = Sha256Hex(File.ReadAllBytes(host)); }
            catch (IOException) { } catch (UnauthorizedAccessException) { }
            if (curHash == f.Sha256) { o.Add(new(f.CardPath, RestoreAction.Unchanged, "already matches the card")); continue; }
            var (ok, reason) = CanStage(load, f.CardPath);
            o.Add(new(f.CardPath, ok ? RestoreAction.WillRestore : RestoreAction.Skipped, reason));
        }
        return o;
    }

    /// <summary>Stages everything Plan says will be restored and returns the same list. The card is not touched.</summary>
    public static List<RestoreDiffEntry> Stage(CardLoad load, string root, SnapshotInfo snap)
    {
        var plan = Plan(load, root, snap);
        int staged = 0;
        foreach (var e in plan.Where(e => e.Action == RestoreAction.WillRestore))
        {
            byte[] data = CardBackup.ReadSnapshotFile(snap.Dir, e.CardPath);
            switch (e.CardPath)
            {
                case "/aether/USEREDIT.INI":
                    StageUserEdit(load, data);
                    break;
                case "/aether/FAVS.TXT":
                    StageFavs(load, data);
                    break;
                case "/aether/PERGAME.INI":
                    load.PerGameText = Encoding.ASCII.GetString(data);
                    break;
                case "/aether/CHEATS.PAK":
                    StageRaw(load, e.CardPath, data);
                    break;
                case "/aether/SETTINGS.INI":                      // the menu's settings
                    load.SettingsEdit = Formats.MenuSettings.Parse(Encoding.Latin1.GetString(data));
                    break;
                default:
                    if (e.CardPath.StartsWith("/aether/SAVES/", StringComparison.Ordinal)) { StageRaw(load, e.CardPath, data); break; }
                    StageCoverOrFolderArt(load, e.CardPath, data);
                    break;
            }
            staged++;
        }
        if (staged > 0) load.PendingRestoreFrom = snap.Name;
        return plan;
    }

    /// <summary>True when the player changed this game's entry since the card was opened; a restore must not throw that
    /// away.</summary>
    static bool HasUnsavedUserEdit(CardLoad load, string key)
    {
        var now = load.UserEdits.GetValueOrDefault(key) ?? new Formats.UserEditRecord();
        var was = load.OriginalUserEdits.GetValueOrDefault(key) ?? new Formats.UserEditRecord();
        return now != was;
    }

    static void StageUserEdit(CardLoad load, byte[] data)
    {
        string text = Encoding.UTF8.GetString(data);
        var backupEdits = Formats.UserEdits.Parse(text);
        // Key by key and not as a whole: an edit that is not saved yet stays.
        var keys = new HashSet<string>(backupEdits.Keys);
        keys.UnionWith(load.UserEdits.Keys);
        var merged = new Dictionary<string, Formats.UserEditRecord>();
        foreach (var key in keys)
        {
            if (HasUnsavedUserEdit(load, key))
            {   // an edit just taken away has nothing there: it stays away
                if (load.UserEdits.TryGetValue(key, out var unsaved)) merged[key] = unsaved;
                continue;
            }
            if (backupEdits.TryGetValue(key, out var be)) merged[key] = be.Copy();
        }
        load.UserEdits = merged;
        var matchByPath = Formats.MatchOverrides.Parse(text);
        foreach (var row in load.Rows.Where(r => !r.Removed && r.MatchOverride == r.OriginalMatchOverride))
            row.MatchOverride = matchByPath.GetValueOrDefault(row.Path, "");        // the disc sets too, unless they were changed since the card was opened
        if (!Card.CardEdits.DiscSetsDirty(load)) load.DiscSets = Formats.DiscSetOverrides.Parse(text);
    }

    static void StageFavs(CardLoad load, byte[] data)
    {
        string text = Encoding.ASCII.GetString(data);
        var favs = Formats.PathList.Parse(text, Formats.PathList.FavsMax).Paths.ToHashSet();
        // A favorite the player changed since the card was opened stays as well.
        foreach (var row in load.Rows.Where(r => !r.Removed && r.Favorite == r.OriginalFavorite))
            row.Favorite = favs.Contains(row.Path);
    }

    static void StageCoverOrFolderArt(CardLoad load, string cardPath, byte[] data)
    {
        string rel = cardPath.TrimStart('/');
        RgbaImage img;
        try { img = RgbaImage.Decode(data); } catch (Formats.FormatException) { return; }   // damaged in the backup: leave it out, restore the rest
        if (Path.GetFileName(rel).Equals("BOX.TGA", StringComparison.OrdinalIgnoreCase))
        {
            string folder = rel.Length > "BOX.TGA".Length ? rel[..^"/BOX.TGA".Length] : "";
            var row = load.Rows.FirstOrDefault(r => !r.Removed && r.OwnFolder && r.Folder == folder);
            if (row != null) { row.PendingCover = img; row.RestoreCoverStaged = false; }
        }
        else
        {
            string name = Path.GetFileName(rel).ToUpperInvariant();
            string folder = rel.Length > name.Length ? rel[..^(name.Length + 1)] : "";
            var fr = load.Folders.FirstOrDefault(f => f.Path == folder);
            if (fr != null) { fr.PendingCover = img; fr.RemoveArtStaged = false; }
        }
    }

    static void StageRaw(CardLoad load, string cardPath, byte[] data)
    {
        if (cardPath.Equals("/menu.bin", StringComparison.OrdinalIgnoreCase)) return;   // never, even when a damaged list names it
        load.PendingRestoreRawFiles.RemoveAll(f => f.CardPath == cardPath);
        load.PendingRestoreRawFiles.Add((cardPath, data));
    }
}
