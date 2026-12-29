// Aether Card Manager, GPL-3.0-or-later.
// AppTheme: the styles of a window and of its lists.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Presenters;
using Avalonia.Controls.Primitives;
using Avalonia.Media;
using Avalonia.Styling;

namespace VibeMenuCardManager.UI;

public static partial class AppTheme
{
    /// <summary>Styles a window; every window calls this, or it shows Fluent's own look.</summary>
    public static void ApplyToWindow(Window window)
    {
        window[!TemplatedControl.BackgroundProperty] = Dyn("WindowBackground");
        window[!TemplatedControl.ForegroundProperty] = Dyn("Text");
        window.FontFamily = AppFont;
        window.Styles.Add(new Style(x => x.OfType<Border>().Class("pane"))
        {
            Setters = { DynSetter(Border.BackgroundProperty, "Panel"), DynSetter(Border.BorderBrushProperty, "Line"),
                        DynSetter(Border.BoxShadowProperty, "PaneShadow"),
                        new Setter(Border.BorderThicknessProperty, new Thickness(1)), new Setter(Border.CornerRadiusProperty, new CornerRadius(12)) },
        });
        window.Styles.Add(new Style(x => x.OfType<TextBlock>().Class("sectionHeader"))
        {
            Setters = { DynSetter(TextBlock.ForegroundProperty, "Acc2"), new Setter(TextBlock.FontWeightProperty, FontWeight.Bold),
                        new Setter(TextBlock.FontSizeProperty, 12.0) },
        });
        window.Styles.Add(new Style(x => x.OfType<Button>())
        {
            Setters = { DynSetter(Button.BackgroundProperty, "ButtonBg"), DynSetter(Button.BorderBrushProperty, "Line"),
                        new Setter(Button.BorderThicknessProperty, new Thickness(1)), new Setter(Button.CornerRadiusProperty, new CornerRadius(8)),
                        DynSetter(Button.ForegroundProperty, "Text"), new Setter(Button.PaddingProperty, new Thickness(10, 5)) },
        });
        AddMainButtonStyles(window, "primary", "PrimaryButton");
        AddMainButtonStyles(window, "prepare", "PrepareButton");
        window.Styles.Add(new Style(x => x.OfType<TextBox>())
        {
            Setters = { DynSetter(TextBox.CaretBrushProperty, "Text"),
                        new Setter(TextBox.MinHeightProperty, 28.0), new Setter(TextBox.PaddingProperty, new Thickness(6, 3)) },
        });
        window.Styles.Add(new Style(x => x.OfType<ComboBox>())
        {
            Setters = { new Setter(ComboBox.MinHeightProperty, 28.0), new Setter(ComboBox.PaddingProperty, new Thickness(6, 3)) },
        });
    }

    /// <summary>The two main buttons keep their gradient in every state but disabled; Fluent would replace it on hover.</summary>
    static void AddMainButtonStyles(Window window, string className, string key)
    {
        window.Styles.Add(new Style(x => x.OfType<Button>().Class(className))
        {
            Setters = { DynSetter(Button.BackgroundProperty, key), DynSetter(Button.ForegroundProperty, "OnAccent"),
                        DynSetter(Button.BorderBrushProperty, className == "primary" ? "PrimaryBorder" : "PrepareBorder"),
                        DynSetter(Visual.EffectProperty, className == "primary" ? "PrimaryEffect" : "PrepareEffect") },
        });
        foreach (var (state, suffix) in new[] { (":pointerover", "Hover"), (":pressed", "Pressed") })
            window.Styles.Add(new Style(x => x.OfType<Button>().Class(className).Class(state).Template().OfType<ContentPresenter>().Name("PART_ContentPresenter"))
            {
                Setters = { DynSetter(ContentPresenter.BackgroundProperty, key + suffix), DynSetter(ContentPresenter.ForegroundProperty, "OnAccent"),
                            DynSetter(ContentPresenter.BorderBrushProperty, className == "primary" ? "PrimaryBorder" : "PrepareBorder") },
            });
        window.Styles.Add(new Style(x => x.OfType<Button>().Class(className).Class(":disabled"))
        {
            Setters = { new Setter(Visual.EffectProperty, null) },
        });
    }

    /// <summary>Styles a list. Fluent paints a row's selected and hover fill on the template part PART_ContentPresenter, so
    /// the styles target that.</summary>
    public static void ApplyToList(ListBox list)
    {
        list.Background = Brushes.Transparent;
        list.Styles.Add(new Style(x => x.OfType<ListBoxItem>())
        {
            Setters = { DynSetter(ListBoxItem.ForegroundProperty, "Text"), new Setter(ListBoxItem.PaddingProperty, new Thickness(6, 1)),
                        new Setter(ListBoxItem.MinHeightProperty, 26.0) },
        });
        static Selector Part(Selector? x, string state) =>
            x.OfType<ListBoxItem>().Class(state).Template().OfType<ContentPresenter>().Name("PART_ContentPresenter");
        list.Styles.Add(new Style(x => Part(x, ":pointerover"))
        {
            Setters = { DynSetter(ContentPresenter.BackgroundProperty, "ListHover"), DynSetter(ContentPresenter.ForegroundProperty, "Text") },
        });
        list.Styles.Add(new Style(x => Part(x, ":pressed"))
        {
            Setters = { DynSetter(ContentPresenter.BackgroundProperty, "ListHover"), DynSetter(ContentPresenter.ForegroundProperty, "Text") },
        });
        list.Styles.Add(new Style(x => Part(x, ":selected"))
        {
            Setters = { DynSetter(ContentPresenter.BackgroundProperty, "Selection"), DynSetter(ContentPresenter.ForegroundProperty, "Text"),
                        DynSetter(ContentPresenter.BorderBrushProperty, "Acc"), new Setter(ContentPresenter.BorderThicknessProperty, new Thickness(3, 0, 0, 0)),
                        // the edge takes its 3 px from the padding, or a selected row is wider than the list and a
                        // scrollbar appears
                        new Setter(ContentPresenter.PaddingProperty, new Thickness(3, 1, 6, 1)) },
        });
    }
}
