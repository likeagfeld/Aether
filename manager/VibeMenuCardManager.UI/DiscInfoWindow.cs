// Aether Card Manager, GPL-3.0-or-later.
// "Disc info…" (read only): one image's IP.BIN fields, its .cue tracks, its files and sizes, and the GAMES.DB entry it
// matched with the loader hint and compatibility notes the menu uses (Core.Disc.DiscInfo).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed class DiscInfoWindow : Window
{
    /// <summary>The window's rows as (section, label, value), in order (tests read these).</summary>
    public List<(string Section, string Label, string Value)> Rows { get; } = [];

    static string Bytes(long n) => n < 0 ? "missing" : n >= 1 << 20 ? $"{n / 1048576.0:F1} MB ({n:N0} B)" : $"{n:N0} B";

    public static List<(string, string, string)> RowsFor(DiscInfoData d, string title)
    {
        var o = new List<(string, string, string)>();
        void R(string sec, string l, string v) { if (v != "") o.Add((sec, l, v)); }
        R("Image", "Shown as", title);
        R("Image", "Path", "/" + d.Path);
        R("Image", "Total size", Bytes(d.TotalSize));
        if (d.Sid is { } s)
        {
            R("Disc header (IP.BIN)", "Title", s.Title.Trim());
            R("Disc header (IP.BIN)", "Product", s.Product.Trim());
            R("Disc header (IP.BIN)", "Version", s.Version.Trim());
            R("Disc header (IP.BIN)", "Release date", s.ReleaseDate.Trim());
            R("Disc header (IP.BIN)", "Maker", s.Maker.Trim());
            R("Disc header (IP.BIN)", "Area", s.Area.Trim());
            R("Disc header (IP.BIN)", "Disc", $"{d.Disc} of {d.Total}");
            R("Disc header (IP.BIN)", "Peripherals", s.Peripherals.Trim());
        }
        else R("Disc header (IP.BIN)", "Header", "Could not be read");
        foreach (var t in d.Tracks)
            R("Tracks (.cue)", $"Track {t.Number:00}", $"{t.Mode} · {t.File}" + (t.Size is long z ? $" · {Bytes(z)}" : ""));
        foreach (var (n, z) in d.Files) R("Files", n, Bytes(z));
        if (d.Record is { } r)
        {
            R("Database", "Entry", $"{r.TitleEn} [{d.Key}]");
            R("Database", "Region", GamesDb.RegionLettersFrom(r.RegionFlags));
            R("Database", "Year", r.Year > 0 ? r.Year.ToString(System.Globalization.CultureInfo.InvariantCulture) : "");
            R("Database", "Loader hint", d.LoaderHint);
            foreach (var c in d.Compat) R("Database", "Compatibility", c);
        }
        else R("Database", "Entry", "Not matched to a database entry");
        return o;
    }

    public DiscInfoWindow(DiscInfoData d, string title)
    {
        Title = "Disc info — " + title;
        Width = 640; Height = 600; MinWidth = 480; MinHeight = 360;
        AppTheme.ApplyToWindow(this);
        Rows.AddRange(RowsFor(d, title));
        var panel = new StackPanel { Margin = new Thickness(16), Spacing = 2 };
        string? sec = null;
        foreach (var (s, l, v) in Rows)
        {
            if (s != sec)
            {
                sec = s;
                panel.Children.Add(new TextBlock { Text = s.ToUpperInvariant(), FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1,
                                                   Margin = new Thickness(0, 12, 0, 4), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
            }
            var g = new Grid { ColumnDefinitions = new ColumnDefinitions("150,*") };
            var lab = new TextBlock { Text = l, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
            var val = new SelectableTextBlock { Text = v, TextWrapping = TextWrapping.Wrap };
            Grid.SetColumn(val, 1);
            g.Children.Add(lab); g.Children.Add(val);
            panel.Children.Add(g);
        }
        Content = new ScrollViewer { Content = panel };
    }
}
