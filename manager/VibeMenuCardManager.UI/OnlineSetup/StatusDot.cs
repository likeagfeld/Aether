// Aether Card Manager, GPL-3.0-or-later.
// A colored dot for a state.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;

namespace VibeMenuCardManager.UI;

/// <summary>A dot in one of the theme's colors, by name.</summary>
public sealed class StatusDot : Border
{
    public StatusDot() { Width = 10; Height = 10; CornerRadius = new CornerRadius(5); VerticalAlignment = VerticalAlignment.Center; this.Bind(BackgroundProperty, "Placeholder"); }
    public void Fill(string color) => this.Bind(BackgroundProperty, color);
}
