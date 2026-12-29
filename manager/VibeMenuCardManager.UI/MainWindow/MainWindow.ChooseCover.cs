// Aether Card Manager, GPL-3.0-or-later.
// The main window: Change cover: the dialog and the file picker.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ----- Choose cover… -----

    public enum CoverChoiceKind { Cancel, Image, Box }
    /// <param name="Image">the chosen cover (pack or file); null when Kind is Box or Cancel.</param>
    public readonly record struct CoverChoice(CoverChoiceKind Kind, RgbaImage? Image)
    {
        public static readonly CoverChoice Cancel = new(CoverChoiceKind.Cancel, null);
    }

    /// <summary>Tests answer the Choose-cover dialog without showing it.</summary>
    public Func<MainWindow, GameRow, Task<CoverChoice>>? ChooseCoverDialogPrompt;

    async Task ChooseCover()
    {
        // Final review I1: the button is disabled for a loose game, but guard here too (defense in depth) --
        // this must never stage a write to a shared or root BOX.TGA.
        if (SelectedGame is not GameRow row || !row.OwnFolder) return;
        var choice = await (ChooseCoverDialogPrompt ?? DefaultChooseCoverDialog)(this, row);
        switch (choice.Kind)
        {
            case CoverChoiceKind.Cancel: return;
            case CoverChoiceKind.Box:
                Stage(); row.PendingCover = null; row.RestoreCoverStaged = true; break;
            case CoverChoiceKind.Image:
                if (choice.Image == null) return;
                Stage(); row.PendingCover = choice.Image; row.RestoreCoverStaged = false; break;
        }
        InvalidateCover(row);
        ShowDetails(row);
        RefreshGameList();
        UpdateStatusCounts();
        Status.Text = $"Staged: cover for {row.FileName} (written as BOX.TGA on Save changes).";
    }

    /// <summary>A grid of every pack cover for the game's matched code (each labeled with its source), plus the
    /// game's own BOX.TGA when it has one, plus "From file…" (M-art-pack §4).</summary>
    async Task<CoverChoice> DefaultChooseCoverDialog(Window owner, GameRow row)
    {
        CoverChoice result = CoverChoice.Cancel;
        var w = new Window { Title = $"Choose a cover — {row.FileName}", Width = 560, Height = 480, CanResize = true };
        AppTheme.ApplyToWindow(w);
        var grid = new WrapPanel { Margin = new Thickness(4) };

        Control Tile(string label, Bitmap? bmp, Action pick)
        {
            var img = bmp != null
                ? new Image { Width = 90, Height = 112, Stretch = Stretch.Uniform, Source = bmp }
                : (Control)new Border { Width = 90, Height = 112, [!Border.BackgroundProperty] = AppTheme.Dyn("Placeholder") };
            var cell = new StackPanel
            {
                Width = 106, Margin = new Thickness(4), Spacing = 2,
                Children = { img, new TextBlock { Text = label, TextWrapping = Avalonia.Media.TextWrapping.Wrap, TextAlignment = Avalonia.Media.TextAlignment.Center, FontSize = 11 } },
            };
            var btn = new Button { Content = cell, Padding = new Thickness(2) };
            btn.Click += (_, _) => pick();
            return btn;
        }

        if (row.Key != "" && EnsureCoverPack() is { } pack)
        {
            foreach (var src in PackCoverOrder)
                if (pack.For(row.Key).FirstOrDefault(e => e.Source == src) is { } e)
                {
                    Bitmap? bmp = null;
                    try { bmp = ToBitmap(ToRgb555Preview(RgbaImage.Decode(pack.Blob(e)))); } catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { }
                    if (bmp == null) continue;
                    grid.Children.Add(Tile(src, bmp, () => { try { result = new CoverChoice(CoverChoiceKind.Image, RgbaImage.Decode(pack.Blob(e))); } catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { result = CoverChoice.Cancel; } w.Close(); }));
                }
        }
        else if (row.Key == "")
            grid.Children.Add(new TextBlock { Text = "Match this game to a database entry first to see its cover pack options.", TextWrapping = Avalonia.Media.TextWrapping.Wrap, Width = 420, Margin = new Thickness(8) });
        else
            grid.Children.Add(new TextBlock { Text = "Cover pack not installed.", TextWrapping = Avalonia.Media.TextWrapping.Wrap, Width = 420, Margin = new Thickness(8) });

        RgbaImage? boxImg = null;
        try { if (row.HasBox) boxImg = BoxTgaImage(row); } catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { }
        if (boxImg != null)
        {
            Bitmap? bmp = null;
            try { bmp = ToBitmap(ToRgb555Preview(boxImg)); } catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { }
            grid.Children.Add(Tile("this game's BOX.TGA", bmp, () => { result = new CoverChoice(CoverChoiceKind.Box, null); w.Close(); }));
        }

        grid.Children.Add(Tile("From file…", null, async () =>
        {
            var img = await PickCoverFile();
            if (img == null) return;
            result = new CoverChoice(CoverChoiceKind.Image, img);
            w.Close();
        }));

        var cancel = new Button { Content = "Cancel", HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 10, 0, 0) };
        cancel.Click += (_, _) => { result = CoverChoice.Cancel; w.Close(); };
        w.Content = new DockPanel
        {
            Margin = new Thickness(16),
            Children = { cancel.Also(c => DockPanel.SetDock(c, Dock.Bottom)), new ScrollViewer { Content = grid } },
        };
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>The actual file-picking flow "From file..." uses, in ChooseCover's dialog and as a fallback when no
    /// prompt is wired (tests). Returns the decoded image, or null on cancel/a read error (status is set either way).</summary>
    async Task<RgbaImage?> PickCoverFile()
    {
        var picked = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "Choose a cover image",
            FileTypeFilter = [new FilePickerFileType("Images") { Patterns = ["*.png", "*.jpg", "*.jpeg", "*.tga", "*.bmp", "*.gif"] }],
        });
        if (picked.Count == 0 || picked[0].TryGetLocalPath() is not string p) return null;
        try { return RgbaImage.Decode(File.ReadAllBytes(p)); }
        catch (Exception e) when (e is IOException or Core.Formats.FormatException) { Status.Text = $"Could not read {p}: {e.Message}"; return null; }
    }
}
