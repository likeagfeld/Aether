// Aether Card Manager, GPL-3.0-or-later.
// The one check before every write to a card: refuses a system drive, and asks the player with the target's real drive named.
using Avalonia.Controls;
using Avalonia.Layout;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public static class CardWriteGuard
{
    /// <summary>Asks the player; tests replace it, as they have no dialogs.</summary>
    public delegate Task<bool> Ask(Window owner, string title, string text);

    public static Ask Dialog = ShowDialog;

    /// <summary>Null when the player agreed, else why nothing will be written. A fixed disk also needs the player's
    /// explicit permission for that drive.</summary>
    public static async Task<string?> Check(Window owner, CardTarget t, string action, IEnumerable<string> writes, Ask? ask = null)
    {
        if (t.Refusal != null) return t.Refusal;
        if (t.NeedsFixedOverride)
            return $"{t.Root} is on a fixed (non-removable) disk. If this really is your SD card " +
                   "(some USB card readers show as fixed disks), tick \"This is not my system drive\" for this volume and try again.";
        bool ok = await (ask ?? Dialog)(owner, action, t.Describe(action, writes));
        return ok ? null : $"{action}: cancelled, nothing was written";
    }

    static async Task<bool> ShowDialog(Window owner, string title, string text)
    {
        bool result = false;
        var w = new Window { Title = title, Width = 560, SizeToContent = SizeToContent.Height, CanResize = false };
        var yes = new Button { Content = "Write to this card" };
        var no = new Button { Content = "Cancel", IsDefault = true };
        yes.Click += (_, _) => { result = true; w.Close(); };
        no.Click += (_, _) => w.Close();
        w.Content = new StackPanel
        {
            Margin = new Avalonia.Thickness(16),
            Spacing = 12,
            Children =
            {
                new TextBlock { Text = text, TextWrapping = Avalonia.Media.TextWrapping.Wrap },
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { no, yes } },
            },
        };
        await w.ShowDialog(owner);
        return result;
    }
}
