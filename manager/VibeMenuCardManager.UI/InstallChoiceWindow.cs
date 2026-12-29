// Aether Card Manager, GPL-3.0-or-later.
// Asks how Aether starts on this card: as the main menu, or from another menu (Core.Card.MenuImage).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.UI;

/// <param name="Current">The card's mode now; null without Aether.</param>
/// <param name="Default">The choice selected at first.</param>
/// <param name="OtherMenuBackup">The player's other menu that OtherMenu can put back.</param>
/// <param name="AskMode">False for an update: it keeps the mode and only offers the official menu.bin.</param>
public sealed record InstallContext(MenuMode? Current, MenuMode Default, string? OtherMenuBackup, MenuBinKind MenuBin, bool AskMode = true);

/// <param name="GetOfficialMenu">Download the official Satiator menu; without effect when the card has a menu.bin.</param>
public sealed record InstallChoice(MenuMode Mode, bool RestoreOtherMenu, bool GetOfficialMenu);

public sealed class InstallChoiceWindow : Window
{
    public const string SavesNoteText =
        "Saves made by games launched from your other menu stay with that menu; Settings > Manage / Import Saves brings Rings and Kai saves into Aether.";
    public const string UnofficialMenuNote =
        "This card's /menu.bin isn't the official Satiator menu Aether was tested with, so Aether may not start at power-on.";

    public readonly RadioButton MainOption = new() { Content = "Aether as your main menu", GroupName = "mode" };
    public readonly RadioButton OtherOption = new() { Content = "Launch Aether from another menu (Kai, Rings...)", GroupName = "mode" };
    public readonly TextBlock SavesNote = new() { Text = SavesNoteText, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(28, 0, 0, 0) };
    public readonly CheckBox RestoreOther = new() { IsChecked = true, Margin = new Thickness(28, 0, 0, 0) };
    public readonly TextBlock UnofficialNote = new() { Text = UnofficialMenuNote, TextWrapping = TextWrapping.Wrap };
    public readonly CheckBox GetMenuBin = new() { IsChecked = true };
    readonly InstallContext _ctx;
    InstallChoice? _result;

    public InstallChoiceWindow(InstallContext ctx)
    {
        _ctx = ctx;
        Title = ctx.AskMode ? "How should Aether start?" : "The official Satiator menu";
        Width = 520; SizeToContent = SizeToContent.Height; CanResize = false;
        AppTheme.ApplyToWindow(this);
        foreach (var t in new[] { SavesNote, UnofficialNote }) t[!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted");
        RestoreOther.Content = new TextBlock
        {
            Text = $"Put your other menu back so it starts at power-on (from {ctx.OtherMenuBackup})", TextWrapping = TextWrapping.Wrap,
        };
        GetMenuBin.Content = new TextBlock
        {
            Text = $"This card has no /menu.bin, which the Satiator needs to start any menu. Download the official one " +
                   $"(v{OfficialMenu.Pinned.Version}, from info.satiator.net)",
            TextWrapping = TextWrapping.Wrap,
        };
        GetMenuBin.IsVisible = ctx.MenuBin == MenuBinKind.Missing;
        MainOption.IsVisible = OtherOption.IsVisible = ctx.AskMode;
        (ctx.Default == MenuMode.OtherMenu ? OtherOption : MainOption).IsChecked = true;
        // this keeps exactly one of the two on even before the window is shown, when the buttons' own group does not work yet
        MainOption.IsCheckedChanged += (_, _) => { if (MainOption.IsChecked == true) OtherOption.IsChecked = false; Refresh(); };
        OtherOption.IsCheckedChanged += (_, _) => { if (OtherOption.IsChecked == true) MainOption.IsChecked = false; Refresh(); };
        Refresh();

        var ok = new Button { Content = "Continue", Classes = { "primary" }, IsDefault = true };
        var cancel = new Button { Content = "Cancel", IsCancel = true };
        ok.Click += (_, _) => { _result = Choice(); Close(); };
        cancel.Click += (_, _) => Close();
        Content = new StackPanel
        {
            Margin = new Thickness(16), Spacing = 10,
            Children =
            {
                MainOption, UnofficialNote, OtherOption, SavesNote, RestoreOther, GetMenuBin,
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { cancel, ok } },
            },
        };
    }

    void Refresh()
    {
        bool other = OtherOption.IsChecked == true, ask = _ctx.AskMode;
        SavesNote.IsVisible = ask && other && _ctx.Current != MenuMode.OtherMenu;     // only when this mode is newly chosen
        RestoreOther.IsVisible = ask && other && _ctx.OtherMenuBackup != null;
        UnofficialNote.IsVisible = ask && !other && _ctx.MenuBin == MenuBinKind.Other;
    }

    /// <summary>The answer the window would give now.</summary>
    public InstallChoice Choice()
    {
        bool other = OtherOption.IsChecked == true;
        return new InstallChoice(other ? MenuMode.OtherMenu : MenuMode.Main, other && RestoreOther.IsVisible && RestoreOther.IsChecked == true,
                                 GetMenuBin.IsVisible && GetMenuBin.IsChecked == true);
    }

    /// <summary>Shows the window; null when cancelled.</summary>
    public static async Task<InstallChoice?> Ask(Window owner, InstallContext ctx)
    {
        var w = new InstallChoiceWindow(ctx);
        await w.ShowDialog(owner);
        return w._result;
    }
}
