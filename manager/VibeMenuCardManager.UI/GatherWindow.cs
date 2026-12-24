// Aether Card Manager, GPL-3.0-or-later.
// "Gather from my folders…" (the online buckets, Core/Card/OnlineBuckets.Gather): every online disc found outside its
// bucket and every disc in the user's own "!_NET..." folders, each line with where it would go (Japan / USA / Online Homebrew
// from its own header, Aether Online for an Aether Online disc) and a choice to change it or leave it. Nothing moves here:
// "Stage these moves" only stages them; Save changes writes them through the card write confirmation.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed class GatherWindow : Window
{
    static readonly BucketTarget[] Choices = [BucketTarget.Japan, BucketTarget.Usa, BucketTarget.AetherOnline, BucketTarget.Homebrew, BucketTarget.Leave];

    /// <summary>The items with the destinations chosen (null: cancelled).</summary>
    public IReadOnlyList<GatherItem>? Result { get; private set; }
    public readonly List<ComboBox> Destinations = [];

    public GatherWindow(IReadOnlyList<GatherItem> items)
    {
        Title = "Gather online games into the buckets";
        Width = 900; Height = 600;
        AppTheme.ApplyToWindow(this);
        var rows = new StackPanel { Spacing = 2 };
        var head = new Grid { ColumnDefinitions = new ColumnDefinitions("*,270"), Margin = new Thickness(4, 0, 4, 4) };
        var h1 = new TextBlock { Text = "ON THE CARD NOW", FontSize = 11, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
        var h2 = new TextBlock { Text = "GOES TO", FontSize = 11, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
        Grid.SetColumn(h2, 1);
        head.Children.Add(h1); head.Children.Add(h2);
        foreach (var it in items)
        {
            var g = new Grid { ColumnDefinitions = new ColumnDefinitions("*,270"), Margin = new Thickness(4, 3) };
            var left = new StackPanel { Children =
            {
                new TextBlock { Text = "/" + it.From + (it.Folder ? "/" : ""), FontWeight = FontWeight.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis },
                new TextBlock { Text = $"{it.Discs} disc{(it.Discs == 1 ? "" : "s")} · {it.Why} · as \"{it.Name}\"", FontSize = 11, TextWrapping = TextWrapping.Wrap,
                                [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            } };
            ToolTip.SetTip(left, it.From);
            var box = new ComboBox { ItemsSource = Choices.Select(OnlineBuckets.Label).ToList(), SelectedIndex = Array.IndexOf(Choices, it.Target), MinWidth = 260,
                                     VerticalAlignment = VerticalAlignment.Center };
            Destinations.Add(box);
            Grid.SetColumn(box, 1);
            g.Children.Add(left); g.Children.Add(box);
            rows.Children.Add(g);
        }
        var stage = new Button { Content = "Stage these moves", Classes = { "primary" } };
        var cancel = new Button { Content = "Cancel", IsDefault = true };
        stage.Click += (_, _) =>
        {
            Result = [.. items.Select((it, i) => it with { Target = Choices[Math.Max(0, Destinations[i].SelectedIndex)] })];
            Close();
        };
        cancel.Click += (_, _) => Close();
        var intro = new TextBlock
        {
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 8),
            Text = "Each line shows where the game will go. " +
                   "Change any line, or pick \"Leave it where it is\". Nothing moves until you click " +
                   "Save changes; files are moved on the card, never copied or deleted, and your saves stay where they are.",
        };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 8, 0, 0), Children = { cancel, stage } };
        var dock = new DockPanel { Margin = new Thickness(16) };
        DockPanel.SetDock(intro, Dock.Top); DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(buttons, Dock.Bottom);
        dock.Children.Add(intro); dock.Children.Add(head); dock.Children.Add(buttons);
        dock.Children.Add(new ScrollViewer { Content = rows });
        Content = dock;
    }
}
