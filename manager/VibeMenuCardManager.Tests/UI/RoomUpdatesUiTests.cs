// Aether Card Manager, GPL-3.0-or-later.
// "An update is ready for N online games on this card": the offer on opening a card, Update, Not now, and the lines
// the player sees (all of them RoomUpdateText's). Headless; the disc is a made-up one the disc tools build.
using System.Security.Cryptography;
using Avalonia.Controls;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Online;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class RoomUpdatesUiTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    const string Folder = "AetherOnlineGames/Made-up Game (Aether)", TrackName = "T SWITCHBOARD (Track 01).bin";

    void NeedsDiscs()
    {
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
    }

    static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
    static List<string> Buttons(MainWindow w) =>
        [.. Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(w.UpdateBanner.Child!).OfType<Button>().Select(b => (string)b.Content!)];
    static void Click(MainWindow w, string label) =>
        Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(w.UpdateBanner.Child!).OfType<Button>().Single(b => (string?)b.Content == label)
            .RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));

    DiscIds Ids(string name) => DiscStamp.Parse(Convert.FromHexString(v.Info.GetProperty(name).GetProperty("stamp").GetString()!))!;
    byte[] Disc(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name, TrackName));

    /// <summary>A card with the made-up game's disc A; the app's list with the game's two discs (B the newest) and room
    /// program B's file kept in `data`, as a fetched feed leaves them.</summary>
    (string Card, OnlineGames List) Setup(TempCard card, TempCard data)
    {
        OnlineSaveTests.BuildCard(card.Dir);
        string dir = Path.Combine(card.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        byte[] b = File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin"));
        var program = new RoomProgram(Ids("B").RoomId, "1.2", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(b)));
        Directory.CreateDirectory(Path.Combine(data.Dir, AetherFeed.PatchDir));
        File.WriteAllBytes(Path.Combine(data.Dir, AetherFeed.PatchDir, program.Sha256 + AetherFeed.RoomSuffix), b);
        RoomRow Row(string n, string state) => new(Ids(n).RoomId, "v0.1", Ids(n).DataCrc, Ids(n).WholeCrc, state);
        var list = new OnlineGames
        {
            Games = [], Origin = "test", RoomPrograms = [program],
            RoomGames = [new RoomGame(Ids("A").MatchId, "Made-up Game", [Row("A", "fine"), Row("B", "newest")])],
        };
        return (card.Dir, list);
    }

    MainWindow Window(string card, OnlineGames list, string data)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true), OnlineDataDirForTests = data };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card).Id!);
        w.SetOnlineListForTests(list);
        w.Show();
        w.OpenCard(card);
        return w;
    }

    [SkippableFact]
    public async Task Opening_a_card_offers_the_update_and_Update_does_it_and_says_so()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        var (offer, buttons, status, again, count) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            string offer = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            var buttons = w.UpdateBanner.IsVisible ? Buttons(w) : new List<string>();
            await w.UpdateRooms();
            var r = (offer, buttons, w.Status.Text ?? "", w.UpdateBanner.IsVisible, w.RoomUpdateCount());
            w.Close();
            return r;
        });
        Assert.Equal("An update is ready for 1 online game on this card.", offer);
        Assert.Equal(["Update", "Not now"], buttons);
        Assert.Equal("1 online game updated.", status);
        Assert.False(again);                                                   // nothing left to offer
        Assert.Equal(0, count);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(root, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName))));
        Assert.False(File.Exists(Path.Combine(root, "aether", "ROOM.UPD")));
        Assert.Contains(Folder + "/", File.ReadAllText(Path.Combine(root, "aether", OnlineIndex.Name)));
    }

    [SkippableFact]
    public async Task Not_now_puts_the_offer_away_for_this_card_and_nothing_is_written()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        var (shown, after, reopened) = await HeadlessApp.Run(() =>
        {
            var w = Window(root, list, data.Dir);
            bool shown = w.UpdateBanner.IsVisible;
            Click(w, RoomUpdateText.NotNow);
            bool after = w.UpdateBanner.IsVisible;
            w.OpenCard(root);
            bool reopened = w.UpdateBanner.IsVisible;
            w.Close();
            return Task.FromResult((shown, after, reopened));
        });
        Assert.True(shown);
        Assert.False(after);
        Assert.False(reopened);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(root, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName))));
    }

    [SkippableFact]
    public async Task A_game_that_cannot_take_it_is_named_in_plain_words_and_a_cut_off_update_is_said_on_opening()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        string track = Path.Combine(root, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName);
        // changed since it was made (a byte of another file on it, its sector written anew)
        byte[] changed = File.ReadAllBytes(track);
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        VibeMenuCardManager.Core.Disc.Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(track, changed);
        var (status, offeredAgain) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            await w.UpdateRooms();
            var r = (w.Status.Text ?? "", w.UpdateBanner.IsVisible);
            w.Close();
            return r;
        });
        Assert.Equal("Made-up Game could not be updated. Make it again from your game image.", status);
        Assert.False(offeredAgain);
        Assert.True(changed.AsSpan().SequenceEqual(File.ReadAllBytes(track)));

        // a card whose update was cut off: said on opening, counted as a change to save, and not offered over it
        using var card2 = new TempCard();
        using var data2 = new TempCard();
        var (root2, list2) = Setup(card2, data2);
        var first = CardEditSession.Load(root2, 20261223);                     // saved once: listed, its folder's logo there
        first.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        CardEditSession.Apply(new VibeMenuCardManager.Core.Saves.CardFs(root2), first, 20261223, null, CancellationToken.None);
        var update = Assert.Single(RoomUpdates.Find(list2, root2));
        Assert.Throws<IOException>(() => RoomUpdates.Update(new VibeMenuCardManager.Core.Saves.CardFs(root2), update, File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin")),
                                                           n => { if (n == 9) throw new IOException("the card was pulled"); }));
        var (line, banner, save, unsaved) = await HeadlessApp.Run(() =>
        {
            var w = Window(root2, list2, data2.Dir);
            var r = (w.Status.Text ?? "", w.UpdateBanner.IsVisible, w.SaveChangesButton.IsEnabled, w.UnsavedText.Text ?? "");
            w.Close();
            return Task.FromResult(r);
        });
        Assert.Equal("An online game's update did not finish. Save changes finishes it.", line);
        Assert.False(banner);
        Assert.True(save, "Save changes is not offered");
        Assert.StartsWith("1 unsaved change", unsaved);
    }
}
