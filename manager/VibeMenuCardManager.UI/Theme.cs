// Aether Card Manager, GPL-3.0-or-later.
// The app's theme, dark or light. Controls read its colors as live resources, so a switch shows at once.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Shapes;
using Avalonia.Markup.Xaml.MarkupExtensions;
using Avalonia.Media;
using Avalonia.Styling;

namespace VibeMenuCardManager.UI;

public enum ThemeKind { Light, Dark }

public static partial class AppTheme
{
    public static readonly Palette Light = Palettes.Light;
    /// <summary>The default.</summary>
    public static readonly Palette Dark = Palettes.Dark;

    public static Palette Current { get; private set; } = Dark;
    public static ThemeKind Kind => Current.Kind;

    public static Palette For(ThemeKind kind) => kind == ThemeKind.Dark ? Dark : Light;

    public static ThemeKind Parse(string? s) =>
        string.Equals(s, "light", StringComparison.OrdinalIgnoreCase) ? ThemeKind.Light : ThemeKind.Dark;

    /// <summary>Makes `kind` the theme of every open window.</summary>
    public static void Use(ThemeKind kind)
    {
        Current = For(kind);
        if (Application.Current is { } app)
        {
            var merged = app.Resources.MergedDictionaries;
            foreach (var old in merged.OfType<ResourceDictionary>().Where(d => d.ContainsKey("Aether.IsDark")).ToList()) merged.Remove(old);
            merged.Add(Current.BuildResources());
            app.RequestedThemeVariant = kind == ThemeKind.Dark ? ThemeVariant.Dark : ThemeVariant.Light;
        }
    }

    /// <summary>Binds a property to a color of the current theme, so that it follows a switch:
    /// <c>[!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted")</c>.</summary>
    public static DynamicResourceExtension Dyn(string name) => new("Aether." + name);

    // the current theme's values, for code that computes with them
    public static Color TextColor => Current.TextColor;
    public static IBrush WindowBackground => Current.WindowBackground;
    public static IBrush Panel => Current.Panel;
    public static IBrush Line => Current.Line;
    public static IBrush Text => Current.Text;
    public static IBrush Muted => Current.Muted;
    public static IBrush Acc => Current.Acc;
    public static IBrush Acc2 => Current.Acc2;
    public static IBrush Gold => Current.Gold;
    public static IBrush Warn => Current.Warn;
    public static IBrush Placeholder => Current.Placeholder;
    public static IBrush ButtonBg => Current.ButtonBg;
    public static IBrush HoverOverlay => Current.HoverOverlay;
    public static IBrush HeaderBg => Current.HeaderBg;
    public static IBrush WarnBadgeText => Current.WarnBadgeText;
    public static IBrush Selection => Current.Selection;
    public static IBrush PrimaryButton => Current.PrimaryButton;
    public static IBrush PrepareButton => Current.PrepareButton;
    public static IBrush PrepareDone => Current.PrepareDone;
    public static IBrush Disabled => Current.Disabled;
    public static IBrush Watermark => Current.Watermark;

    /// <summary>The app's font, with the one to use where Inter is missing.</summary>
    public static readonly FontFamily AppFont = new("Inter,Segoe UI");

    /// <summary>Binds a property to a color of the current theme, for use in statements.</summary>
    public static T Bind<T>(this T target, AvaloniaProperty prop, string name) where T : AvaloniaObject
    {
        target[!prop] = Dyn(name);
        return target;
    }

    static Setter DynSetter(AvaloniaProperty prop, string name) => new(prop, Dyn(name));

    /// <summary>The hatched texture of a missing cover, drawn as a path so that it follows a theme switch.</summary>
    public static Control Hatch(double w, double h)
    {
        var lines = new StreamGeometry();
        using (var drawing = lines.Open())
            for (double x = -h; x < w; x += 8) { drawing.BeginFigure(new Point(x, h), false); drawing.LineTo(new Point(x + h, 0)); drawing.EndFigure(false); }
        return new Avalonia.Controls.Shapes.Path { Data = lines, Width = w, Height = h, ClipToBounds = true, StrokeThickness = 1, [!Shape.StrokeProperty] = Dyn("HatchLine") };
    }
}
