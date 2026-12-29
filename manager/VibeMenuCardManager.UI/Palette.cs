// Aether Card Manager, GPL-3.0-or-later.
// The colors of the dark and the light theme.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Immutable;

namespace VibeMenuCardManager.UI;

/// <summary>One theme's colors. Its brushes are immutable, so windows and threads can share them.</summary>
public sealed class Palette
{
    public required ThemeKind Kind { get; init; }
    public required Color TextColor { get; init; }
    public required IBrush WindowBackground { get; init; }
    /// <summary>The background's lightest and darkest colors, for the contrast tests.</summary>
    public required Color[] BackgroundStops { get; init; }
    public required IBrush Panel { get; init; }
    public required BoxShadows PaneShadow { get; init; }
    public required IBrush Line { get; init; }
    public required IBrush Text { get; init; }
    public required IBrush Muted { get; init; }
    public required IBrush Acc { get; init; }
    public required IBrush Acc2 { get; init; }
    public required IBrush Gold { get; init; }
    public required IBrush Warn { get; init; }
    public required IBrush WarnBadgeText { get; init; }
    public required IBrush Green { get; init; }
    public required IBrush Placeholder { get; init; }
    public required IBrush HatchLine { get; init; }
    public required IBrush ButtonBg { get; init; }
    public required IBrush HoverOverlay { get; init; }
    public required IBrush PressedOverlay { get; init; }
    public required IBrush ListHover { get; init; }
    public required IBrush HeaderBg { get; init; }
    public required IBrush HeaderBarBg { get; init; }
    public required IBrush PillBg { get; init; }
    public required IBrush Selection { get; init; }
    public required IBrush SelectionSolid { get; init; }
    public required IBrush SelectionSolidHover { get; init; }
    public required IBrush PopupBg { get; init; }
    public required IBrush FieldBg { get; init; }
    public required IBrush FieldBgHover { get; init; }
    public required IBrush FieldBgFocused { get; init; }
    public required IBrush FieldBgDisabled { get; init; }
    public required IBrush FieldBorder { get; init; }
    public required IBrush FieldBorderHover { get; init; }
    public required IBrush ToggleOnBg { get; init; }
    public required IBrush ToggleOnBgHover { get; init; }
    public required IBrush ToggleOnFg { get; init; }
    public required IBrush PrimaryButton { get; init; }
    public required IBrush PrimaryButtonHover { get; init; }
    public required IBrush PrimaryButtonPressed { get; init; }
    public required IBrush PrimaryBorder { get; init; }
    public required IBrush PrepareButton { get; init; }
    public required IBrush PrepareButtonHover { get; init; }
    public required IBrush PrepareButtonPressed { get; init; }
    public required IBrush PrepareBorder { get; init; }
    public required IBrush OnAccent { get; init; }
    public required IBrush CountBubble { get; init; }
    public required IBrush Disabled { get; init; }
    public required IBrush Watermark { get; init; }
    public required IBrush Link { get; init; }
    public required IBrush BrandPlate { get; init; }
    public required IEffect? PrimaryEffect { get; init; }
    public required IEffect? PrepareEffect { get; init; }
    public required IEffect? CoverEffect { get; init; }
    public required IEffect? TileEffect { get; init; }
    public required double ReflectionOpacity { get; init; }

    public IBrush PrepareDone => ButtonBg;

    /// <summary>The theme as resources: the "Aether.*" keys and Fluent's own. Makes a new dictionary each time, as one can
    /// only have one owner.</summary>
    public ResourceDictionary BuildResources() => AppTheme.BuildResources(this);
}

static class Palettes
{
    internal static IBrush Solid(uint argb) => new ImmutableSolidColorBrush(Color.FromUInt32(argb));
    static IBrush Vertical(uint top, uint bottom) => new LinearGradientBrush
    {
        StartPoint = new RelativePoint(0, 0, RelativeUnit.Relative),
        EndPoint = new RelativePoint(0, 1, RelativeUnit.Relative),
        GradientStops = { new GradientStop(Color.FromUInt32(top), 0), new GradientStop(Color.FromUInt32(bottom), 1) },
    }.ToImmutable();
    static IBrush Horizontal(uint left, uint right) => new LinearGradientBrush
    {
        StartPoint = new RelativePoint(0, 0, RelativeUnit.Relative),
        EndPoint = new RelativePoint(1, 0, RelativeUnit.Relative),
        GradientStops = { new GradientStop(Color.FromUInt32(left), 0), new GradientStop(Color.FromUInt32(right), 1) },
    }.ToImmutable();
    static IBrush Diagonal(uint a, uint b, uint c) => new LinearGradientBrush
    {
        StartPoint = new RelativePoint(0.1, 0, RelativeUnit.Relative),
        EndPoint = new RelativePoint(0.9, 1, RelativeUnit.Relative),
        GradientStops = { new GradientStop(Color.FromUInt32(a), 0), new GradientStop(Color.FromUInt32(b), 0.35), new GradientStop(Color.FromUInt32(c), 1) },
    }.ToImmutable();
    static IEffect Shadow(double y, double blur, uint rgb, double opacity) =>
        new ImmutableDropShadowEffect(0, y, blur, Color.FromUInt32(0xff000000 | rgb), opacity);

    // white text on these has a contrast of at least 4.5:1, in both themes
    static readonly IBrush Primary = Vertical(0xff1f74d6, 0xff0b58b0), PrimaryHover = Vertical(0xff1b6dcc, 0xff0a52a4), PrimaryPressed = Vertical(0xff0b58b0, 0xff0a4d9a);
    static readonly IBrush Prepare = Vertical(0xff168546, 0xff11703b), PrepareHover = Vertical(0xff137a40, 0xff0e6534), PreparePressed = Vertical(0xff11703b, 0xff0d5f31);

    /// <summary>The light theme.</summary>
    public static readonly Palette Light = new()
    {
        Kind = ThemeKind.Light,
        TextColor = Color.FromUInt32(0xff0f1f3d),
        WindowBackground = Diagonal(0xfff7faff, 0xffeef3fa, 0xffe6edf7),
        BackgroundStops = [Color.FromUInt32(0xfff7faff), Color.FromUInt32(0xffe6edf7)],
        Panel = Solid(0xffffffff),
        PaneShadow = BoxShadows.Parse("0 1 3 0 #1A0B2A6B, 0 4 14 0 #120B2A6B"),
        Line = Solid(0xffd3dcea),
        Text = Solid(0xff0f1f3d),
        Muted = Solid(0xff4b5b78),
        Acc = Solid(0xff0a5cb5),
        Acc2 = Solid(0xff0b5bb5),
        Gold = Solid(0xff855700),
        Warn = Solid(0xff984600),
        WarnBadgeText = Solid(0xffffffff),
        Green = Solid(0xff12763a),
        Placeholder = Solid(0xffdfe6f1),
        HatchLine = Solid(0xffb3c1d6),
        ButtonBg = Solid(0xfff2f5fa),
        HoverOverlay = Solid(0xffe3eaf5),
        PressedOverlay = Solid(0xffd6e0ef),
        ListHover = Solid(0x140a62c0),
        HeaderBg = Solid(0xfff0f4fa),
        HeaderBarBg = Solid(0xffffffff),
        PillBg = Solid(0xffeef3fa),
        Selection = Horizontal(0x2e0a62c0, 0x0a0a62c0),
        SelectionSolid = Solid(0xffdce9fa),
        SelectionSolidHover = Solid(0xffcfe0f7),
        PopupBg = Solid(0xffffffff),
        FieldBg = Solid(0xffffffff),
        FieldBgHover = Solid(0xfff7f9fd),
        FieldBgFocused = Solid(0xffffffff),
        FieldBgDisabled = Solid(0xfff2f5fa),
        FieldBorder = Solid(0xff7f8da5),
        FieldBorderHover = Solid(0xff6b7a96),
        ToggleOnBg = Solid(0xff0a5cb5),
        ToggleOnBgHover = Solid(0xff0b4f9c),
        ToggleOnFg = Solid(0xffffffff),
        PrimaryButton = Primary, PrimaryButtonHover = PrimaryHover, PrimaryButtonPressed = PrimaryPressed,
        PrimaryBorder = Solid(0xff0a4d9a),
        PrepareButton = Prepare, PrepareButtonHover = PrepareHover, PrepareButtonPressed = PreparePressed,
        PrepareBorder = Solid(0xff0e6534),
        OnAccent = Solid(0xffffffff),
        CountBubble = Solid(0x2e000000),
        Disabled = Solid(0xff56647e),
        Watermark = Solid(0xff5f6d87),
        Link = Solid(0xff0a5cb5),
        BrandPlate = Solid(0xff0b2a6b),
        PrimaryEffect = Shadow(2, 8, 0x0b2a6b, 0.25),
        PrepareEffect = Shadow(2, 8, 0x0f5132, 0.25),
        CoverEffect = Shadow(6, 18, 0x0b2a6b, 0.35),
        TileEffect = Shadow(2, 6, 0x0b2a6b, 0.28),
        ReflectionOpacity = 0.18,
    };

    /// <summary>The dark theme, which is the default.</summary>
    public static readonly Palette Dark = new()
    {
        Kind = ThemeKind.Dark,
        TextColor = Color.FromUInt32(0xffeaf1ff),
        WindowBackground = Diagonal(0xff18449c, 0xff0b2a6b, 0xff06173d),
        BackgroundStops = [Color.FromUInt32(0xff18449c), Color.FromUInt32(0xff06173d)],
        Panel = Solid(0xb8061437),
        PaneShadow = default,
        Line = Solid(0x388cb4ff),
        Text = Solid(0xffeaf1ff),
        Muted = Solid(0xffa9bce0),
        Acc = Solid(0xff3fa9ff),
        Acc2 = Solid(0xff7cd0ff),
        Gold = Solid(0xffffcc3d),
        Warn = Solid(0xffffb347),
        WarnBadgeText = Solid(0xff1a1206),
        Green = Solid(0xff3ddc84),
        Placeholder = Solid(0xff22417f),
        HatchLine = Solid(0x388cb4ff),
        ButtonBg = Solid(0x14ffffff),
        HoverOverlay = Solid(0x1effffff),
        PressedOverlay = Solid(0x2effffff),
        ListHover = Solid(0x1effffff),
        HeaderBg = Solid(0xf2061437),
        HeaderBarBg = Solid(0xf2061437),
        PillBg = Solid(0x40000814),
        Selection = Horizontal(0x473fa9ff, 0x1f3fa9ff),
        SelectionSolid = Solid(0xff1f4f99),
        SelectionSolidHover = Solid(0xff285bb0),
        PopupBg = Solid(0xff0c1f4a),
        FieldBg = Solid(0x33000814),
        FieldBgHover = Solid(0x40000814),
        FieldBgFocused = Solid(0x4d000814),
        FieldBgDisabled = Solid(0x26000814),
        FieldBorder = Solid(0x388cb4ff),
        FieldBorderHover = Solid(0x668cb4ff),
        ToggleOnBg = Solid(0xff1f5fae),
        ToggleOnBgHover = Solid(0xff2668bb),
        ToggleOnFg = Solid(0xffffffff),
        PrimaryButton = Primary, PrimaryButtonHover = PrimaryHover, PrimaryButtonPressed = PrimaryPressed,
        PrimaryBorder = Solid(0xff6cc4ff),
        PrepareButton = Prepare, PrepareButtonHover = PrepareHover, PrepareButtonPressed = PreparePressed,
        PrepareBorder = Solid(0xff7fe6a8),
        OnAccent = Solid(0xffffffff),
        CountBubble = Solid(0x2e000000),
        Disabled = Solid(0xffa9bce0),
        Watermark = Solid(0xff93a7cc),
        Link = Solid(0xff7cd0ff),
        BrandPlate = Solid(0xff0b2a6b),
        PrimaryEffect = Shadow(0, 14, 0x3fa9ff, 0.45),
        PrepareEffect = Shadow(0, 18, 0x3ddc84, 0.45),
        CoverEffect = Shadow(0, 26, 0x3fa9ff, 0.5),
        TileEffect = null,
        ReflectionOpacity = 0.35,
    };
}
