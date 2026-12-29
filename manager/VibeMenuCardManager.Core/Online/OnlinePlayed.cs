// Aether Card Manager, GPL-3.0-or-later.
// The label that says when a game was last played without trouble on real Saturns.

namespace VibeMenuCardManager.Core.Online;

public static class OnlinePlayed
{
    /// <summary>The label's text, and whether it is a warning.</summary>
    public static (string Text, bool Warn) Chip(OnlineGame g) =>
        g.Played is not null || g.Hardware == "proven" ? ("Played on real Saturns", false) : ("Not yet played on real Saturns", true);
}
