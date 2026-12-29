// Aether Card Manager, GPL-3.0-or-later.
// A coloured dot for a state.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;

namespace VibeMenuCardManager.UI;

/// <summary>The small status dot beside "Running" (a theme color by name).</summary>
public sealed class StatusDot : Border
{
    public StatusDot() { Width = 10; Height = 10; CornerRadius = new CornerRadius(5); VerticalAlignment = VerticalAlignment.Center; this.Bind(BackgroundProperty, "Placeholder"); }
    public void Fill(string color) => this.Bind(BackgroundProperty, color);
}
