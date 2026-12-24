// Aether Card Manager, GPL-3.0-or-later.
// Every line a player sees about updating the online games already on a card (RoomUpdates): here, so the wording
// changes in one place and no code. Short and plain: nothing of how it is done.
namespace VibeMenuCardManager.Core.Online;

public static class RoomUpdateText
{
    public static string Update { get; set; } = "Update";
    public static string NotNow { get; set; } = "Not now";
    /// <summary>The card's confirmation dialog names what is about to be done with this.</summary>
    public static string Action { get; set; } = "Update online games";
    public static string BannerOne { get; set; } = "An update is ready for 1 online game on this card.";
    /// <summary>{0}: how many games.</summary>
    public static string BannerMany { get; set; } = "An update is ready for {0} online games on this card.";
    /// <summary>{0}: the game; {1}: which one; {2}: of how many.</summary>
    public static string ProgressLine { get; set; } = "Updating {0} ({1} of {2})...";
    public static string DoneOne { get; set; } = "1 online game updated.";
    public static string DoneMany { get; set; } = "{0} online games updated.";
    /// <summary>{0}: the game.</summary>
    public static string RefusedLine { get; set; } = "{0} could not be updated. Make it again from your game image.";
    public static string Stopped { get; set; } = "The update stopped. Save changes finishes it.";
    /// <summary>On opening a card whose update was cut off.</summary>
    public static string CutOff { get; set; } = "An online game's update did not finish. Save changes finishes it.";
    /// <summary>In Save changes' list of what it will do, and of what it did. {0}: the game.</summary>
    public static string PlanLine { get; set; } = "finish updating {0}";
    public static string FinishedLine { get; set; } = "{0} updated";
    public static string GoneLine { get; set; } = "an unfinished update was cleared ({0} is no longer on the card)";

    public static string Banner(int n) => n == 1 ? BannerOne : string.Format(BannerMany, n);
    public static string Progress(string game, int i, int n) => string.Format(ProgressLine, game, i, n);
    public static string Done(int n) => n == 1 ? DoneOne : string.Format(DoneMany, n);
    public static string Refused(string game) => string.Format(RefusedLine, game);
    public static string Plan(string game) => string.Format(PlanLine, game);
    public static string Finished(string game) => string.Format(FinishedLine, game);
    public static string Gone(string game) => string.Format(GoneLine, game);

    /// <summary>A card folder ("AetherOnlineGames/Saturn Bomberman (Aether)") as the game's name for a line.</summary>
    public static string Name(string folder)
    {
        string n = folder.TrimEnd('/');
        n = n[(n.LastIndexOf('/') + 1)..];
        return n.EndsWith(" (Aether)", StringComparison.Ordinal) ? n[..^" (Aether)".Length] : n;
    }
}
