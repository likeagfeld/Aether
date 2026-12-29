// Aether Card Manager, GPL-3.0-or-later.
// Save changes: covers and folder art.
using VibeMenuCardManager.Core.Art;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave
{
    void WriteBucketArt()
    {
        foreach (var bucket in new[] { OnlineKind.Classic, OnlineKind.AetherOnline, OnlineKind.Homebrew })
        {
            string top = OnlineBuckets.RootOf(bucket);
            bool touched = load.BucketMoves.Any(m => OnlineBuckets.BucketOf(m.To) == bucket || string.Equals(m.To, top, StringComparison.OrdinalIgnoreCase)) || load.PendingAdds.Any(a => OnlineBuckets.BucketOf(a.To) == bucket)
                           || (bucket == OnlineKind.AetherOnline && (load.PendingOnlineDiscs.Count > 0 || load.OnlineArtMissing));
            string dir = fs.Host("/" + top);
            if (!Directory.Exists(dir)) continue;
            if (load.StaleBucketArt.Contains(bucket))
            {
                // look again now: the player may have put a logo of their own there
                if (!OnlineBuckets.StaleFolderArt(fs.Root).Contains(bucket)) continue;
                fs.Verify();
                string png = Directory.EnumerateFiles(dir).First(f => string.Equals(Path.GetFileName(f), "FOLDER.PNG", StringComparison.OrdinalIgnoreCase));
                UndoFile(png, File.ReadAllBytes(png));
                File.WriteAllBytes(png, OnlineBuckets.FolderArt(bucket));
                _report.Steps.Add($"FOLDER ART: /{top} (updated)");
                continue;
            }
            if (!touched) continue;
            if (HasFolderArt(dir)) continue;
            fs.Verify();
            string dest = Path.Combine(dir, "FOLDER.PNG");
            UndoFile(dest, null);
            File.WriteAllBytes(dest, OnlineBuckets.FolderArt(bucket));
            _report.Steps.Add($"FOLDER ART: /{top}");
        }
    }

    void WriteSetCovers()
    {
        foreach (var set in load.DiscSets.Where(s => s.Cover != null && !s.Split))
        {
            token.ThrowIfCancellationRequested();
            foreach (var m in set.Members)
            {
                string img = Map(m.Path);
                if (!File.Exists(fs.Host("/" + img)) || !DiscSetOrganizer.OwnFolder(fs.Root, img)) { _report.Steps.Add($"SET COVER skipped: {img} shares its folder"); continue; }
                fs.Verify();
                WriteCover("/" + (img.LastIndexOf('/') is int i and >= 0 ? img[..i] + "/" : "") + "BOX.TGA", set.Cover!);
            }
            if (_plans.FirstOrDefault(p => p.SetName == set.Name && p.SetFolder != "") is MovePlan sp)
            {
                fs.Verify();
                ReplaceFolderArt(sp.SetFolder, set.Cover!);
            }
            Say($"SET COVER: {set.Name}");
        }
    }

    void WriteGameCovers()
    {
        // Only with a folder of its own: a shared folder's BOX.TGA belongs to other games too. The window checks this as well.
        foreach (var row in load.Rows.Where(r => !r.Removed && r.OwnFolder && (r.PendingCover != null || r.RestoreCoverStaged)))
        {
            CheckCardAndCancel();
            string folder = Map(row.Folder);
            if (row.PendingCover != null)
            {
                WriteCover("/" + (folder == "" ? "" : folder + "/") + "BOX.TGA", row.PendingCover);
                row.HasBox = true;
            }
            Say($"COVER: {row.Path}");
        }
    }

    void WriteFolderCovers()
    {
        foreach (var folder in load.Folders.Where(f => f.PendingCover != null || f.RemoveArtStaged))
        {
            CheckCardAndCancel();
            ReplaceFolderArt(Map(folder.Path), folder.PendingCover);
            Say($"FOLDER ART: {folder.Path}");
        }
    }

    void WriteCover(string sdPath, RgbaImage cover)
    {
        string host = fs.Host(sdPath);
        UndoFile(host, Now(host));
        fs.WriteReplace(sdPath, TgaEncoder.Encode(cover));
    }

    /// <summary>Makes `art` a folder's only FOLDER.*, null: leaves it none. The old art goes once the new one is whole.</summary>
    void ReplaceFolderArt(string folder, RgbaImage? art)
    {
        string dir = fs.Host("/" + folder), png = Path.Combine(dir, "FOLDER.PNG");
        foreach (var old in FolderArtIn(dir)) UndoFile(old, File.ReadAllBytes(old));
        if (art != null)
        {
            MakeFolder(folder);
            if (!File.Exists(png)) UndoFile(png, Now(png));
            fs.WriteReplace("/" + (folder == "" ? "" : folder + "/") + "FOLDER.PNG", CoverEncoder.EncodePng(art));
        }
        // listed again: on a card FOLDER.PNG has just replaced a folder.png, whatever its case was
        foreach (var other in FolderArtIn(dir).Where(f => art == null || Path.GetFileName(f) != "FOLDER.PNG")) File.Delete(other);
    }

    static List<string> FolderArtIn(string dir) => !Directory.Exists(dir) ? [] :
        [.. Directory.EnumerateFiles(dir).Where(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()))];
}
