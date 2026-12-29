// Aether Card Manager, GPL-3.0-or-later.
// Which online games also play from a burned disc or another drive.

namespace VibeMenuCardManager.Core.Online;

public static class OnlineLite
{
    /// <summary>The games known to play from any drive when their entry in the list does not say.</summary>
    public static readonly IReadOnlyList<string> FallbackDiscs = ["SBBOMB"];

    /// <summary>True when a game plays from any drive; the list's own word comes first.</summary>
    public static bool Is(OnlineGame g) => g.Lite ?? (g.Disc is string d && FallbackDiscs.Contains(d, StringComparer.Ordinal));

    /// <summary>The list with only those games.</summary>
    public static OnlineGames Games(OnlineGames list) => new() { Games = [.. list.Games.Where(Is)], Origin = list.Origin, Notes = list.Notes };
}
