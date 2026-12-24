// Aether Card Manager, GPL-3.0-or-later.
// Every line about the menu music that a player reads, in one place (the window, the settings row, the command line).
using System.Globalization;

namespace VibeMenuCardManager.Core.Music;

public static class MusicText
{
    /// <summary>"945 MB" (binary megabytes, as file managers on Windows show them; never "0 MB").</summary>
    public static string Mb(long bytes) => Math.Max(1, bytes / 1048576).ToString(CultureInfo.InvariantCulture) + " MB";

    public const string Title = "Menu music";
    public static string Add(MusicManifest m) => $"Add the menu music ({m.SizeText}, one time)";
    public const string AddToCard = "Add the menu music to this card";
    public const string NotNow = "Not now";
    public static string Offer(MusicManifest m) =>
        $"Aether's menu music is a separate download ({m.SizeText}, one time). It is kept on this PC and used for every card you prepare.";
    public const string Pause = "Pause", Resume = "Resume", Cancel = "Cancel", Close = "Close";

    public const string Checking = "Checking the menu music...";
    public static string Downloading(long done, long total) =>
        string.Create(CultureInfo.InvariantCulture, $"Downloading the menu music: {done / 1048576} of {Mb(total)}");
    public static string Paused(long done, long total) =>
        string.Create(CultureInfo.InvariantCulture, $"Paused at {done / 1048576} of {Mb(total)}");
    public const string OnPc = "The menu music is on this PC.";
    public const string OnCard = "The menu music is on this card.";
    public const string CopyingToCard = "Copying the menu music to the card";
    public const string InPlace = "Putting the menu music in place";
    public const string Added = "The menu music was added to this card.";

    // why not (each fits after "The card has no menu music yet: " and after "The menu music was not added: ")
    public const string Cancelled = "the download was cancelled";
    public const string DidNotFinish = "the download did not finish. Check the connection and try again: it goes on from where it stopped";
    public const string Damaged = "the downloaded file was damaged. Try again";
    public const string PcWriteFailed = "this PC could not save the file. Check its free space and try again";
    public static string NoRoomOnPc(long need, long have) => $"not enough free space on this PC: the music needs {Mb(need)} and {Mb(have)} is free";
    public static string NoRoomOnCard(long need, long have) => $"not enough free space on the card: the music needs {Mb(need)} and {Mb(have)} is free";

    public const string NoRoomForItOnCard = "there is not enough free space on the card for it";
    public static string Without(string why) => $"The card has no menu music yet: {why}. Everything else works. Add it any time in Menu settings.";
    public static string NotAdded(string why) => $"The menu music was not added: {why}. The card is as it was.";
    public static string NotAddedAndStranded(string why) => $"The menu music was not added: {why}.";
    public const string CardCancelled = "Cancelled: the menu music was not added. The card is as it was.";
    public const string NoAether = "Prepare this card for Aether first: the menu music is added with it.";
    public const string NoCard = "Open a card first.";
}
