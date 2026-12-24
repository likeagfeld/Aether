// Aether Card Manager, GPL-3.0-or-later.
// "Update available" per disc, on a card as a player has it when every online game was rebuilt (0.3 beta 7: new match
// ids, and the feed's first rows of each game's discs): the older disc of a game has its update, a disc that is its
// game's newest has none, a game that is not on the card has none, and the places a player reads it say the same: the
// Aether Online row's badge, the line after the card is opened, the Make Aether Online discs window (its line and its
// button) and Make's own check. Headless; the newest disc is a made-up one the disc tools build.
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Online;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class UpdateNoticeUiTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    const string Folder = "AetherOnlineGames/Made-up Game (Aether)", TrackName = "T SWITCHBOARD (Track 01).bin";
    const string OldFolder = "AetherOnlineGames/Old Game (Aether)";
    const uint OldId = 0x0C0FFEE1, RebuiltId = 0x0C0FFEE2, AbsentId = 0x0C0FFEE3;

    void NeedsDiscs()
    {
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
    }

    DiscIds Ids(string name) => DiscStamp.Parse(Convert.FromHexString(v.Info.GetProperty(name).GetProperty("stamp").GetString()!))!;
    string Md5(string name) => Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(Path.Combine(v.Dir!, name, TrackName))));

    static OnlineGame Game(uint id, string title, string disc, string md5, string version, IReadOnlyList<uint>? older = null) =>
        new(id, title, [], 4, 2, 1, "patch", disc, [], [], TargetMd5: md5, Disc: disc, Version: version, Changes: "Needed to play online now.", RetiredIds: older);

    /// <summary>The card: an ordinary game, the made-up game's newest disc (B), and the older disc of a game that was
    /// rebuilt since (its older match id). ONLINE.MAN has the newest disc's md5. The list: those two games and one that
    /// is not on the card, each with its one row, as a release that rebuilt everything gives them. target: the md5 the
    /// list has for the made-up game's disc.</summary>
    (string Card, OnlineGames List) Setup(TempCard card, string target)
    {
        OnlineSaveTests.BuildCard(card.Dir);
        string dir = Path.Combine(card.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "B")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        OnlineDiscFixture.Make(Path.Combine(card.Dir, OldFolder.Replace('/', Path.DirectorySeparatorChar)), "Old Game (Aether)", OldId, "OLD GAME");
        var b = Ids("B");
        OnlineManifest.Write(card.Dir, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{b.MatchId:X8}", Md5("B"))));
        RoomRow One(uint data, uint build, string body) => new(b.RoomId, "v0.2", data, build, "newest", body);
        var list = new OnlineGames
        {
            Games =
            [
                Game(b.MatchId, "MADE-UP GAME", "SBMADE", target, "v0.2"),
                Game(RebuiltId, "OLD GAME", "SBOLD", new string('c', 32), "v0.2", [OldId]),
                Game(AbsentId, "ABSENT GAME", "SBNONE", new string('e', 32), "v0.2", [0x0C0FFEE4]),
            ],
            Origin = "test",
            RoomPrograms = [new RoomProgram(b.RoomId, "1.0", "rooms/room-b.bin", new string('f', 64))],
            RoomGames =
            [
                new RoomGame(b.MatchId, "Made-up Game", [One(b.DataCrc, b.WholeCrc, b.BodyMd5)]),
                new RoomGame(RebuiltId, "Old Game", [One(0x11111111, 0x22222222, new string('d', 32))]),
                new RoomGame(AbsentId, "Absent Game", [One(0x33333333, 0x44444444, new string('a', 32))]),
            ],
        };
        return (card.Dir, list);
    }

    [SkippableTheory]
    [InlineData(true)]      // the newest disc as it was made: its Track 01 md5 is the list's
    [InlineData(false)]     // the newest disc by its own stamp, with another md5 (its lobby written in place, or its cover in it)
    public async Task Each_disc_has_its_update_or_none_and_every_place_says_the_same(bool asMade)
    {
        NeedsDiscs();
        using var card = new TempCard();
        var (root, list) = Setup(card, asMade ? Md5("B") : Md5("A"));
        var r = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
            w.AllowFixedVolumeForTests(VolumeResolver.Resolve(root).Id!);
            w.SetOnlineListForTests(list);
            w.Show();
            w.OpenCard(root);
            var item = ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().Single(i => i.Text == "Aether Online");
            string status = w.Status.Text ?? "";
            var folders = list.Games.Select(g => w.OnlineUpdateOf(g)?.Folder).ToArray();
            var lines = new List<(string Text, string Button)>();
            w.MakeOnlinePrompt = (_, m) =>
            {
                foreach (var g in list.Games)
                {
                    m.SelectGame(g.Title);
                    lines.Add((m.UpdateText.IsVisible ? m.UpdateText.Text ?? "" : "", m.MakeButton.Content as string ?? ""));
                }
                return Task.CompletedTask;
            };
            await w.MakeOnlineDiscs();
            var got = (item.Badge, status, Count: w.OnlineUpdateCount(), folders, lines);
            w.Close();
            return got;
        });
        // the badge and the line after opening: the one older disc
        Assert.Equal(("1 update", 1), (r.Badge, r.Count));
        Assert.Contains("1 online game has an update", r.status);
        // game by game: the newest disc none, the older disc its update, the game that is not on the card none
        Assert.Equal(new string?[] { null, OldFolder, null }, r.folders);
        Assert.Equal(new[] { ("", "Make disc"), ("Update available: v0.2 - Needed to play online now.", "Update"), ("", "Make disc") }, r.lines.ToArray());
        // and Make's own check, at the click, says what the window showed
        Assert.Equal((null, true), OnlineUpdates.Check(list.Games[0], root, list.RoomGames));
        Assert.Equal(OldFolder, OnlineUpdates.Check(list.Games[1], root, list.RoomGames).Update?.Folder);
        Assert.Equal((null, false), OnlineUpdates.Check(list.Games[2], root, list.RoomGames));
    }

    /// <summary>As the tree has it for a release that changes the lobby only (none yet): the list's disc is then the
    /// one with the newer lobby, so a disc one lobby behind has "Update available" and, beside it, the lobby update
    /// that needs no game image; once that is written the disc is its game's newest and has no update.</summary>
    [SkippableFact]
    public void A_disc_one_lobby_behind_has_its_update_until_the_lobby_is_written_in_place()
    {
        NeedsDiscs();
        using var card = new TempCard();
        OnlineSaveTests.BuildCard(card.Dir);
        string dir = Path.Combine(card.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        DiscIds a = Ids("A"), b = Ids("B");
        byte[] program = File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin"));
        var list = new OnlineGames
        {
            Games = [Game(a.MatchId, "MADE-UP GAME", "SBMADE", Md5("B"), "v0.2")],
            Origin = "test",
            RoomPrograms = [new RoomProgram(b.RoomId, "1.1", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(program)))],
            RoomGames = [new RoomGame(a.MatchId, "Made-up Game",
                [new RoomRow(a.RoomId, "v0.2", a.DataCrc, a.WholeCrc, "fine", a.BodyMd5), new RoomRow(b.RoomId, "v0.2", b.DataCrc, b.WholeCrc, "newest", b.BodyMd5)])],
        };
        void Listed(string md5) => OnlineManifest.Write(card.Dir, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{a.MatchId:X8}", md5)));
        Listed(Md5("A"));
        Assert.Equal(Folder, Assert.Single(OnlineUpdates.Find(list, card.Dir)).Folder.TrimStart('/'));
        var lobby = Assert.Single(RoomUpdates.Find(list, card.Dir));
        Assert.Equal(Folder, lobby.Folder);
        Assert.True(RoomUpdates.Update(new VibeMenuCardManager.Core.Saves.CardFs(card.Dir), lobby, program));
        Listed(Md5("B"));
        Assert.Empty(OnlineUpdates.Find(list, card.Dir));
        Assert.Empty(RoomUpdates.Find(list, card.Dir));
    }
}
