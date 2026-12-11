// Aether Card Manager, GPL-3.0-or-later.
// "Make Aether Online discs" with no card open (headless): it asks for the SD card the disc goes on before anything
// (insert it, Open card… to pick it), and nothing is patched or made until a card is open; no disc is made to a PC
// folder. The File menu's card items with no card: a "No card open" dialog whose Open card… opens the card and carries on.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using Avalonia.LogicalTree;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class MakeOnlineNoCardUiTests
{
    static byte[] Ip(string product, string area) =>
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "T", ["device"] = "CD-1/1" });

    static void MakeCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261203));
        Directory.CreateDirectory(Path.Combine(root, "Daytona USA"));
        File.WriteAllBytes(Path.Combine(root, "Daytona USA", "Daytona.iso"), [.. Ip("MK-81200", "U"), .. new byte[2048 * 20]]);
    }

    /// <summary>The user's Saturn Bomberman (USA) image (Track 01 the patch's source, Track 02 audio), the patched Track
    /// 01, and a games list whose only makeable game is it, its patch served by a fake feed.</summary>
    sealed record Fixture(string Cue, string Image, byte[] Raw, byte[] Target, byte[] Audio, Core.Online.OnlineGames List,
                          VibeMenuCardManager.Tests.Update.FakeHttp Http);

    static Fixture Bomberman(string pc)
    {
        var raw = new byte[2352 * 40];
        for (int s = 0; s < 40; s++) Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), raw.AsSpan(s * 2352, 2352));
        Ip("MK-81070", "U").CopyTo(raw, 16);
        var audio = TempCard.DataBytes(5, 2352 * 160);
        string dir = Path.Combine(pc, "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "SB.bin"), [.. raw, .. audio]);
        string cue = Path.Combine(dir, "SB.cue");
        File.WriteAllText(cue, "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:40\r\n    INDEX 01 00:02:40\r\n");
        var target = (byte[])raw.Clone();
        for (int i = 2352 * 2 + 16; i < 2352 * 2 + 300; i++) target[i] ^= 0x41;
        var patchBytes = VibeMenuCardManager.Tests.Online.BpsWriter.Simple(raw, target);
        string url = Core.Online.OnlineGames.Base + "patches/saturn-bomberman.bps";
        var patch = new Core.Online.OnlinePatch(url, Core.Online.Bps.Crc(patchBytes.AsSpan(0, patchBytes.Length - 4)), Core.Online.Bps.Crc(raw), raw.Length,
                                                Core.Online.Bps.Crc(target), target.Length, "Saturn Bomberman (USA) (Track 01).bin");
        var games = Core.Online.OnlineGames.Bundled.Games.Select(g => g.Title == "SATURN BOMBERMAN"
            ? g with { Patches = [patch], Base = [g.Base[0] with { Track01Size = raw.Length, Track01Crc = Core.Online.Bps.Crc(raw) }] } : g with { Patches = [] }).ToList();
        var http = new VibeMenuCardManager.Tests.Update.FakeHttp(r => r.RequestUri!.ToString() == url
            ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(patchBytes) }
            : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
        return new(cue, Path.Combine(dir, "SB.bin"), raw, target, audio, new Core.Online.OnlineGames { Games = games, Origin = "test" }, http);
    }

    static MainWindow Window(string card, string work, Fixture f)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card).Id!);
        w.SetOnlineListForTests(f.List);
        w.OnlineWorkDirForTests = work;
        w.UpdateHttpForTests = f.Http;
        return w;
    }

    const string Folder = "Saturn Bomberman (USA)";

    // The user (2026-12-11): an Aether Online disc is made only onto the SD card it goes on. With no card, Make Aether
    // Online discs asks for it first (insert it, then Open card… to pick it) and nothing is patched or made until a card
    // is open; there is no way to make a disc into a folder on the PC.
    [Fact]
    public async Task With_no_card_it_asks_for_the_SD_card_first_and_makes_nothing_until_one_is_open()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        var f = Bomberman(pc.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (asked, shownCancelled, shown, banner, saveButtons, staged) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir, work.Dir, f);
                w.Show();
                var asked = new List<string>();
                var answers = new Queue<bool>([false, true]);
                w.NoCardPrompt = (_, text) => { asked.Add(text); return Task.FromResult(answers.Dequeue()); };
                w.CardFolderPrompt = _ => Task.FromResult<string?>(card.Dir);
                int shown = 0;
                bool banner = true;
                int saveButtons = -1;
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    shown++;
                    banner = m.NoCardBanner.IsVisible;
                    saveButtons = m.GetLogicalDescendants().OfType<Avalonia.Controls.Button>()
                                   .Count(b => (b.Content as string ?? "").Contains("folder", StringComparison.OrdinalIgnoreCase));
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(f.Cue);
                    await m.Make();
                    Assert.True(m.Done);
                };
                await w.MakeOnlineDiscs();                               // cancelled: no window, nothing made
                int shownCancelled = shown;
                Assert.Null(w.Load);
                Assert.Empty(Directory.EnumerateFileSystemEntries(work.Dir));
                await w.MakeOnlineDiscs();                               // Open card…: the card, then the window
                return (asked, shownCancelled, shown, banner, saveButtons, w.Load!.PendingOnlineDiscs.Count);
            });
            Assert.Equal(2, asked.Count);
            Assert.Contains("Insert the SD card", asked[0]);              // RED before: the window opened with no card
            Assert.Equal(0, shownCancelled);
            Assert.Equal(1, shown);
            Assert.False(banner);                                        // a card is open when the window shows
            Assert.Equal(0, saveButtons);                                // no Save to a folder… any more
            Assert.Equal(1, staged);
            Assert.False(Directory.Exists(Path.Combine(card.Dir, "AetherOnlineGames")));   // staged, written at Save changes
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task A_File_menu_card_item_with_no_card_asks_to_open_one_and_carries_on()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (asked, settingsShown, cancelledShown, loaded) = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
                w.Show();
                var asked = new List<string>();
                bool open = false;
                w.NoCardPrompt = (_, text) => { asked.Add(text); return Task.FromResult(open); };
                w.CardFolderPrompt = _ => Task.FromResult<string?>(card.Dir);
                int shown = 0;
                w.SettingsPrompt = (_, s) => { shown++; return Task.FromResult<MenuSettings?>(null); };
                await w.EditMenuSettings();                                              // Cancel: nothing opens
                int cancelled = shown;
                bool loadedAfterCancel = w.Load != null;
                open = true;
                await w.EditMenuSettings();                                              // Open card…, then the settings
                Assert.False(loadedAfterCancel);
                return (asked, shown, cancelled, w.Load is { Problem: null });
            });
            Assert.Equal(["No card open. Open your Aether card to change its menu settings.",
                          "No card open. Open your Aether card to change its menu settings."], asked);
            Assert.Equal(0, cancelledShown);
            Assert.Equal(1, settingsShown);
            Assert.True(loaded);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task An_online_disc_copied_in_by_hand_is_marked_for_the_next_save_which_lists_it_and_adds_the_logo()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        string online = Path.Combine(card.Dir, "AetherOnlineGames");
        VibeMenuCardManager.Tests.Card.OnlineDiscFixture.Make(Path.Combine(online, "Hand Copied"), "Hand", 0x55AA0042, "SATURN BOMBERMAN");
        var before = Directory.GetFiles(card.Dir, "*", SearchOption.AllDirectories).Order().ToList();
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (status, unsaved, changes, after, reopened, reStatus) = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
                w.Show();
                w.OpenCard(card.Dir);
                string status = w.Status.Text ?? "";
                string unsaved = w.UnsavedText.Text ?? "";
                var changes = CardEditSession.Describe(w.Load!);
                var after = Directory.GetFiles(card.Dir, "*", SearchOption.AllDirectories).Order().ToList();   // nothing written on open
                await w.SaveChanges();
                w.OpenCard(card.Dir);
                return (status, unsaved, changes, after, CardEditSession.HasChanges(w.Load!), w.Status.Text ?? "");
            });
            Assert.Equal("1 online disc copied in by hand will be added to the menu when you save.", status);
            Assert.StartsWith("1 unsaved change", unsaved);
            Assert.Contains(changes, c => c.Contains("AetherOnlineGames/Hand Copied/"));
            Assert.Equal(before, after);
            string idx = File.ReadAllText(Path.Combine(card.Dir, "aether", "ONLINE.IDX"));
            Assert.Contains("55AA0042 ", idx);
            Assert.Contains("AetherOnlineGames/Hand Copied/", idx);
            Assert.True(File.Exists(Path.Combine(online, "FOLDER.PNG")));
            Assert.False(reopened);                                                      // saved: nothing left to add
            Assert.StartsWith("Opened ", reStatus);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public void A_listed_disc_with_its_logo_is_not_marked_and_a_missing_logo_alone_is()
    {
        using var card = new TempCard();
        MakeCard(card.Dir);
        string online = Path.Combine(card.Dir, "AetherOnlineGames");
        VibeMenuCardManager.Tests.Card.OnlineDiscFixture.Make(Path.Combine(online, "Listed"), "L", 0x55AA0043, "SATURN BOMBERMAN");
        OnlineIndex.Write(card.Dir);
        var load = CardEditSession.Load(card.Dir, 20261203);
        Assert.Empty(load.UnlistedOnlineDiscs);
        Assert.True(load.OnlineArtMissing);
        Assert.Equal("The AetherOnlineGames folder's logo will be added when you save.", MainWindow.HandCopiedOnlineLine(load));
        File.WriteAllBytes(Path.Combine(online, "folder.jpg"), [1, 2, 3]);                 // the user's own art, any case
        load = CardEditSession.Load(card.Dir, 20261203);
        Assert.False(load.OnlineArtMissing);
        Assert.False(CardEditSession.HasChanges(load));
        Assert.Null(MainWindow.HandCopiedOnlineLine(load));
    }
}
