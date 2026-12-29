// Aether Card Manager, GPL-3.0-or-later.
// The main window: a folder's details and its art.
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public readonly Button ChangeFolderArtButton = new() { Content = "Change folder art…" };
    public readonly Button RemoveFolderArtButton = new() { Content = "Remove folder art" };

    /// <summary>Custom artwork for folders: the tree's selected folder, its current art (read
    /// the same way the menu sees it -- ART.PAK by ArtPak.FolderArtKey, then the folder's own FOLDER.*), and the two
    /// staged actions, Change folder art and Remove folder art.</summary>
    void ShowFolderDetails(string folderPath)
    {
        if (Load == null) return;
        var folder = Load.Folders.FirstOrDefault(x => x.Path == folderPath);
        if (folder == null) return;
        _selectedFolderPath = folderPath;
        SetDetailMode(folder: true);
        _detailContent.IsVisible = true;
        _emptyHint.IsVisible = false;
        DetailTitle.Text = folder.Name;
        DetailChips.Children.Clear();
        DetailCode.Text = DetailRegion.Text = DetailGenre.Text = DetailYear.Text = DetailSaves.Text = "";
        MetaTitleBox.Text = MetaPlayersBox.Text = "";
        MetaTitleBox.IsEnabled = DetailRegion.IsEnabled = DetailGenre.IsEnabled = DetailYear.IsEnabled = MetaPlayersBox.IsEnabled = false;
        int n = Load.Rows.Count(r => !r.Removed && Under(r.Folder, folderPath));
        SetPathText($"/{folderPath}  ({n} game(s))");
        ChangeFolderArtButton.IsEnabled = RemoveFolderArtButton.IsEnabled = true;
        var folderArt = FolderArtBitmap(folder);
        SetCover(folderArt, folderArt != null ? "FOLDER COVER" : null);
    }

    readonly Dictionary<FolderRow, Bitmap?> _folderArtCache = new();

    void InvalidateFolderArt(FolderRow folder) => _folderArtCache.Remove(folder);

    /// <summary>SPEC §5.2 Folder art, read side: ART.PAK's F+FNV-1a-32 entry first, else the folder's own
    /// FOLDER.PNG/.JPG/.TGA (CardBuilder.FolderArtNames) -- the same two sources CardBuilder itself draws on.</summary>
    Bitmap? FolderArtBitmap(FolderRow folder)
    {
        if (_folderArtCache.TryGetValue(folder, out var cached)) return cached;
        Bitmap? bmp = null;
        try
        {
            if (folder.PendingCover is RgbaImage pending) bmp = ToBitmap(ToRgb555Preview(pending));
            else if (!folder.RemoveArtStaged && Load != null)
            {
                string key = Core.Formats.ArtPak.FolderArtKey(folder.Path);
                if (Load.ArtData != null && Core.Art.CoverLookup.FromArtPak(Load.ArtData, key, 0) is RgbaImage art) bmp = ToBitmap(art);
                else
                {
                    string dir = Path.Combine(Load.Root, folder.Path.Replace('/', Path.DirectorySeparatorChar));
                    if (Directory.Exists(dir))
                    {
                        var here = Directory.EnumerateFiles(dir).Select(Path.GetFileName).ToList();
                        string? found = here.FirstOrDefault(n => CardBuilder.FolderArtNames.Contains(n!.ToUpperInvariant()));
                        // Coordinator fix round, item 4: Rings shows a BOX.TGA inside a non-game folder (no .cue/.iso
                        // directly in it -- that BOX.TGA is a game's cover, not this folder's) as that folder's art.
                        bool hasOwnImage = here.Any(n => n!.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || n.EndsWith(".iso", StringComparison.OrdinalIgnoreCase));
                        if (found == null && !hasOwnImage) found = here.FirstOrDefault(n => n == "BOX.TGA");
                        if (found != null) bmp = ToBitmap(ToRgb555Preview(RgbaImage.Decode(File.ReadAllBytes(Path.Combine(dir, found)))));
                    }
                }
            }
        }
        catch (Exception e) when (e is IOException or Core.Formats.FormatException or System.FormatException or UnauthorizedAccessException) { }
        _folderArtCache[folder] = bmp;
        return bmp;
    }

    async Task ChangeFolderArt()
    {
        if (_selectedFolderPath is not string path || Load == null) return;
        var folder = Load.Folders.FirstOrDefault(x => x.Path == path);
        if (folder == null) return;
        var picked = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "Choose folder art",
            FileTypeFilter = [new FilePickerFileType("Images") { Patterns = ["*.png", "*.jpg", "*.jpeg", "*.tga", "*.bmp", "*.gif"] }],
        });
        if (picked.Count == 0 || picked[0].TryGetLocalPath() is not string p) return;
        RgbaImage img;
        try { img = RgbaImage.Decode(File.ReadAllBytes(p)); }
        catch (Exception e) when (e is IOException or Core.Formats.FormatException) { Status.Text = $"Could not read {p}: {e.Message}"; return; }
        Stage();
        folder.PendingCover = img; folder.RemoveArtStaged = false;
        InvalidateFolderArt(folder);
        ShowFolderDetails(path);
        RefreshGameList();
        UpdateStatusCounts();
        Status.Text = $"Staged: folder art for /{path} (written on Save changes).";
    }

    void RemoveFolderArt()
    {
        if (_selectedFolderPath is not string path || Load == null) return;
        var folder = Load.Folders.FirstOrDefault(x => x.Path == path);
        if (folder == null) return;
        Stage();
        folder.PendingCover = null;
        folder.RemoveArtStaged = true;
        InvalidateFolderArt(folder);
        ShowFolderDetails(path);
        UpdateStatusCounts();
        Status.Text = $"Staged: remove folder art for /{path} (applied on Save changes).";
    }
}
