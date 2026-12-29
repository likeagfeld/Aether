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
                // ours, out of date (checked again now: never over a logo the user put there since)
                if (!OnlineBuckets.StaleFolderArt(fs.Root).Contains(bucket)) continue;
                fs.Verify();
                string png = Directory.EnumerateFiles(dir).First(f => string.Equals(Path.GetFileName(f), "FOLDER.PNG", StringComparison.OrdinalIgnoreCase));
                byte[] prev = File.ReadAllBytes(png);
                File.WriteAllBytes(png, OnlineBuckets.FolderArt(bucket));
                UndoFile(png, prev);
                _report.Steps.Add($"FOLDER ART: /{top} (updated)");
                continue;
            }
            if (!touched) continue;
            if (HasFolderArt(dir)) continue;
            fs.Verify();
            string dest = Path.Combine(dir, "FOLDER.PNG");
            File.WriteAllBytes(dest, OnlineBuckets.FolderArt(bucket));
            UndoFile(dest, null);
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
                string dest = fs.Host("/" + (img.LastIndexOf('/') is int i and >= 0 ? img[..i] + "/" : "") + "BOX.TGA");
                byte[]? prev = File.Exists(dest) ? File.ReadAllBytes(dest) : null;
                File.WriteAllBytes(dest, TgaEncoder.Encode(set.Cover!));
                UndoFile(dest, prev);
            }
            if (_plans.FirstOrDefault(p => p.SetName == set.Name && p.SetFolder != "") is MovePlan sp)
                WriteFolderArt(sp.SetFolder, set.Cover!);
            Say($"SET COVER: {set.Name}");
        }
    }

    void WriteGameCovers()
    {
        // OwnFolder: in a shared folder or the card's root BOX.TGA is not this game's. The window checks it too
        foreach (var row in load.Rows.Where(r => !r.Removed && r.OwnFolder && (r.PendingCover != null || r.RestoreCoverStaged)))
        {
            CheckCardAndCancel();
            string folder = Map(row.Folder);
            string box = (folder == "" ? "" : folder + "/") + "BOX.TGA";
            string dest = fs.Host("/" + box);
            bool existed = File.Exists(dest);
            byte[]? prev = existed ? File.ReadAllBytes(dest) : null;
            if (row.PendingCover != null)
            {
                File.WriteAllBytes(dest, TgaEncoder.Encode(row.PendingCover));
                UndoFile(dest, prev);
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
            string dir = fs.Host("/" + Map(folder.Path));
            var existing = Directory.Exists(dir)
                ? Directory.EnumerateFiles(dir).Where(p => CardBuilder.FolderArtNames.Contains(Path.GetFileName(p).ToUpperInvariant())).ToList()
                : [];
            var backups = existing.Select(p => (Path: p, Bytes: File.ReadAllBytes(p))).ToList();
            foreach (var p in existing) File.Delete(p);
            string? written = null;
            if (folder.PendingCover != null)
            {
                Directory.CreateDirectory(dir);
                written = Path.Combine(dir, "FOLDER.PNG");
                File.WriteAllBytes(written, CoverEncoder.EncodePng(folder.PendingCover));
            }
            string? capturedWritten = written;
            _undo.Add(() =>
            {
                try
                {
                    if (capturedWritten != null && File.Exists(capturedWritten)) File.Delete(capturedWritten);
                    foreach (var (p, b) in backups) File.WriteAllBytes(p, b);
                }
                catch (IOException) { }
            });
            Say($"FOLDER ART: {folder.Path}");
        }
    }

    /// <summary>FOLDER.PNG for `folder`, any FOLDER.* there backed up and removed first; undone on a failure.</summary>
    void WriteFolderArt(string folder, RgbaImage img)
    {
        fs.Verify();
        string dir = fs.Host("/" + folder);
        var existing = Directory.EnumerateFiles(dir).Where(p => CardBuilder.FolderArtNames.Contains(Path.GetFileName(p).ToUpperInvariant())).ToList();
        var backups = existing.Select(p => (Path: p, Bytes: File.ReadAllBytes(p))).ToList();
        foreach (var p in existing) File.Delete(p);
        string written = Path.Combine(dir, "FOLDER.PNG");
        File.WriteAllBytes(written, CoverEncoder.EncodePng(img));
        _undo.Add(() =>
        {
            try { if (File.Exists(written)) File.Delete(written); foreach (var (p, b) in backups) File.WriteAllBytes(p, b); }
            catch (IOException) { }
        });
    }
}
