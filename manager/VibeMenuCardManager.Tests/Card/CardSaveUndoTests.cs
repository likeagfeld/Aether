// Aether Card Manager, GPL-3.0-or-later.
// A save that fails leaves the card as it was, never touches another card, and says what it could not undo.
using System.Diagnostics;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Card;

public class CardSaveUndoTests
{
    static ApplyStoppedException Fails(CardFs fs, CardLoad load) =>
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(fs, load, 20261229, null, CancellationToken.None));

    static RgbaImage Cover() => new(40, 60, TempCard.DataBytes(3, 40 * 60 * 4));

    static CardLoad Organized(TempCard card) => DiscSetEditorTests.StageOrganize(card.Dir, DiscSetEditorTests.Policenauts(card.Dir));

    [Theory]
    [InlineData("DISCSET.JNL")]
    [InlineData("FAVS.TXT")]
    [InlineData("PERGAME.INI")]
    [InlineData("USEREDIT.INI")]
    [InlineData("GAMES.DB")]
    [InlineData("LIBRARY.IDX")]
    [InlineData("ART.PAK")]
    public void A_file_cut_while_it_is_written_leaves_no_trace(string name)
    {
        using var card = new TempCard();
        var paths = DiscSetEditorTests.Policenauts(card.Dir);
        var before = card.Manifest();
        var load = DiscSetEditorTests.StageOrganize(card.Dir, paths);
        Fails(new CardFs(card.Dir) { FailWrite = "/aether/" + name + ".NEW" }, load);
        Assert.Equal(before, card.Manifest());
    }

    [Theory]
    [InlineData("FOLDER.TGA")]
    [InlineData("FOLDER.PNG")]
    public void A_folders_own_art_stays_when_the_new_art_cannot_be_written(string name)
    {
        using var card = new TempCard();
        DiscSetEditorTests.Policenauts(card.Dir);
        string folder = "Policenauts (Disc 1) (English v1.01)";
        File.WriteAllText(Path.Combine(card.Dir, folder, name), "the player's art");
        var before = card.Manifest();
        var load = CardEditSession.Load(card.Dir, 20261229);
        load.Folders.Single(f => f.Path == folder).PendingCover = Cover();
        Fails(new CardFs(card.Dir) { FailWrite = "/" + folder + "/FOLDER.PNG.NEW" }, load);
        Assert.Equal(before, card.Manifest());
    }

    [Fact]
    public void New_folder_art_is_the_only_one_afterwards()
    {
        using var card = new TempCard();
        DiscSetEditorTests.Policenauts(card.Dir);
        string folder = "Policenauts (Disc 1) (English v1.01)", dir = Path.Combine(card.Dir, folder);
        File.WriteAllText(Path.Combine(dir, "FOLDER.TGA"), "old");
        File.WriteAllText(Path.Combine(dir, "folder.png"), "older");
        var load = CardEditSession.Load(card.Dir, 20261229);
        load.Folders.Single(f => f.Path == folder).PendingCover = Cover();
        CardEditSession.Apply(new CardFs(card.Dir), load, 20261229, null, CancellationToken.None);
        Assert.Equal(["FOLDER.PNG"], Directory.EnumerateFiles(dir).Select(f => Path.GetFileName(f)!).Where(f => f.StartsWith("folder", StringComparison.OrdinalIgnoreCase)));
    }

    [Fact]
    public void A_write_the_console_was_cut_off_in_is_not_lost()
    {
        using var card = new TempCard();
        var load = Organized(card);
        string perGame = Path.Combine(card.Dir, "aether", "PERGAME.INI");
        File.WriteAllText(perGame + ".NEW", "the console's own");
        Fails(new CardFs(card.Dir) { FailWrite = "/aether/GAMES.DB.NEW" }, load);
        Assert.Equal("the console's own", File.ReadAllText(perGame));
    }

    [Fact]
    public void What_cannot_be_undone_is_said()
    {
        using var card = new TempCard();
        var load = Organized(card);
        string favourites = Path.Combine(card.Dir, "aether", "FAVS.TXT");
        var fs = new CardFs(card.Dir)
        {
            BeforeRename = to =>
            {
                if (!to.EndsWith("GAMES.DB", StringComparison.Ordinal)) return;
                File.Delete(favourites);
                Directory.CreateDirectory(favourites);              // the file can't be put back over a folder
                File.WriteAllText(Path.Combine(favourites, "x"), "");
                throw new IOException("the card failed");
            },
        };
        File.WriteAllText(favourites, "was here\n");
        Assert.Contains("Could NOT undo", Fails(fs, load).Message);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void A_cancelled_save_says_what_it_could_not_undo(bool cardTakenOut)
    {
        using var home = new TempCard();
        string dir = Path.Combine(home.Dir, "card");
        Directory.CreateDirectory(dir);
        var load = DiscSetEditorTests.StageOrganize(dir, DiscSetEditorTests.Policenauts(dir));
        load.PendingRestoreRawFiles.Add(("/aether/SAVES/A/B.BUP", TempCard.DataBytes(1, 64)));
        var before = home.Manifest();
        using var cancel = new CancellationTokenSource();
        void Progress(string step)
        {
            if (!step.StartsWith("RESTORED", StringComparison.Ordinal)) return;
            if (cardTakenOut) Directory.Move(dir, dir + " taken out");
            cancel.Cancel();
        }
        void Save() => CardEditSession.Apply(new CardFs(dir), load, 20261229, Progress, cancel.Token);
        if (cardTakenOut)
        {
            Assert.Equal("Save changes was cancelled. Could NOT undo: the card is not there any more", Assert.Throws<ApplyStoppedException>(Save).Message);
            return;
        }
        Assert.ThrowsAny<OperationCanceledException>(Save);
        Assert.Equal(before, home.Manifest());
    }

    static void PointAt(string link, string target)
    {
        if (Directory.Exists(link)) Directory.Delete(link);              // the link only
        if (!OperatingSystem.IsWindows()) { Directory.CreateSymbolicLink(link, target); return; }
        using var made = Process.Start(new ProcessStartInfo("cmd.exe", $"/c mklink /J \"{link}\" \"{target}\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true })!;
        made.WaitForExit();
    }

    [Theory]
    [InlineData("PERGAME.INI")]
    [InlineData("ART.PAK")]
    public void Another_card_put_in_during_the_save_is_left_alone(string at)
    {
        using var card = new TempCard();
        using var other = new TempCard();
        using var links = new TempCard();
        DiscSetEditorTests.Policenauts(card.Dir);
        Directory.CreateDirectory(Path.Combine(other.Dir, "aether"));
        foreach (string name in new[] { "FAVS.TXT", "PERGAME.INI", "GAMES.DB" }) File.WriteAllText(Path.Combine(other.Dir, "aether", name), "another card's");
        var otherBefore = other.Manifest();
        string link = Path.Combine(links.Dir, "card");
        PointAt(link, card.Dir);
        try
        {
            var load = CardEditSession.Load(link, 20261229);
            var fs = new CardFs(link, VolumeResolver.Resolve(link).Identity)
            { BeforeRename = to => { if (to.EndsWith(at, StringComparison.Ordinal)) PointAt(link, other.Dir); } };
            Assert.Contains("Could NOT undo", Fails(fs, load).Message);
            Assert.Equal(otherBefore, other.Manifest());
        }
        finally { if (Directory.Exists(link)) Directory.Delete(link); }
    }
}
