// Aether Card Manager, GPL-3.0-or-later.
// "Update the lobby on N discs": the tick box below Save changes (on by default, there only when a disc can take
// it), what Save changes then does, and the lines the player sees (all of them RoomUpdateText's). Headless; the disc
// is a made-up one the disc tools build.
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

    string TrackOf(string root) => Path.Combine(root, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName);

    /// <summary>The card saved once, as any card a player opens was: listed, its folder's logo there.</summary>
    static void SavedOnce(string root)
    {
        var first = CardEditSession.Load(root, 20261223);
        first.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        CardEditSession.Apply(new VibeMenuCardManager.Core.Saves.CardFs(root), first, 20261223, null, CancellationToken.None);
    }

    [SkippableFact]
    public async Task The_box_is_there_ticked_when_a_disc_can_take_it_and_Save_changes_updates_the_lobby()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        var r = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            var before = (w.LobbyBox.IsVisible, w.LobbyBox.IsChecked, w.LobbyBox.Content as string, w.SaveChangesButton.IsEnabled, w.UnsavedText.Text ?? "", w.UpdateBanner.IsVisible);
            await w.SaveChanges();
            var after = (w.Status.Text ?? "", w.LobbyBox.IsVisible, w.SaveChangesButton.IsEnabled, w.RoomUpdateCount());
            w.Close();
            return (before, after);
        });
        Assert.Equal((true, true, "Update the lobby on 1 disc", true), (r.before.Item1, r.before.Item2, r.before.Item3, r.before.Item4));
        Assert.StartsWith("1 unsaved change", r.before.Item5);
        Assert.False(r.before.Item6, "a banner offers the update: it belongs to the tick box only");
        Assert.Contains("lobby updated on 1 disc", r.after.Item1);
        Assert.StartsWith("Saved: ", r.after.Item1);
        Assert.Equal((false, false, 0), (r.after.Item2, r.after.Item3, r.after.Item4));          // nothing left: no box, nothing to save
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))));
        Assert.False(File.Exists(Path.Combine(root, "aether", "ROOM.UPD")));
        Assert.Contains(Folder + "/", File.ReadAllText(Path.Combine(root, "aether", OnlineIndex.Name)));
    }

    /// <summary>In the top bar the box pushed the search box under the buttons and the online chip off the window (seen in
    /// the packaged run at the default size): it has a row of its own, below Save changes, inside the window.</summary>
    [SkippableFact]
    public async Task The_box_has_a_row_of_its_own_below_Save_changes_and_takes_no_room_from_the_top_bar()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        var r = await HeadlessApp.Run(() =>
        {
            var w = Window(root, list, data.Dir);                               // shown at the default size
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
            Avalonia.Rect In(Control c) => Avalonia.VisualExtensions.TranslatePoint(c, new Avalonia.Point(0, 0), w) is { } p ? new Avalonia.Rect(p, c.Bounds.Size) : default;
            var got = (w.LobbyBox.IsVisible, ReferenceEquals(w.LobbyBox.Parent, w.SaveChangesButton.Parent), In(w.LobbyBox), In(w.SaveChangesButton), w.ClientSize.Width);
            w.Close();
            return Task.FromResult(got);
        });
        Assert.True(r.Item1);
        Assert.False(r.Item2, "the box is inside the top bar");
        Assert.True(r.Item3.Width > 0 && r.Item3.Left >= 0 && r.Item3.Right <= r.Item5 + 0.5 && r.Item3.Top >= r.Item4.Bottom - 0.5,
                    $"box {r.Item3}, Save changes {r.Item4}, window {r.Item5} wide");
    }

    [SkippableFact]
    public async Task Unticked_nothing_is_offered_or_written_and_the_box_is_not_there_without_a_disc_for_it()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        var r = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            w.LobbyBox.IsChecked = false;
            var off = (w.LobbyBox.IsVisible, w.SaveChangesButton.IsEnabled, w.UnsavedText.Text ?? "", w.RoomUpdateCount());
            await w.SaveChanges();
            string status = w.Status.Text ?? "";
            w.LobbyBox.IsChecked = true;
            var on = (w.SaveChangesButton.IsEnabled, w.RoomUpdateCount());
            // a list with no newer lobby for this disc: no box at all
            w.SetOnlineListForTests(new OnlineGames { Games = [], Origin = "test" });
            w.OpenCard(root);
            bool none = w.LobbyBox.IsVisible;
            w.Close();
            return (off, status, on, none);
        });
        Assert.Equal((true, false, "No unsaved changes", 0), r.off);              // still there to tick again, and nothing to save
        Assert.Equal("Nothing to save.", r.status);
        Assert.Equal((true, 1), r.on);
        Assert.False(r.none);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))));
    }

    [SkippableFact]
    public async Task A_game_that_cannot_take_it_is_named_once_in_plain_words_and_a_cut_off_update_is_said_on_opening()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        string track = TrackOf(root);
        // changed since it was made (a byte of another file on it, its sector written anew)
        byte[] changed = File.ReadAllBytes(track);
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        VibeMenuCardManager.Core.Disc.Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(track, changed);
        var (status, box, save, reopened) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            await w.SaveChanges();
            string status = w.Status.Text ?? "";
            bool box = w.LobbyBox.IsVisible, save = w.SaveChangesButton.IsEnabled;
            w.OpenCard(root);
            var r = (status, box, save, w.LobbyBox.IsVisible);
            w.Close();
            return r;
        });
        Assert.Contains("Made-up Game could not be updated. Make it again from your game image.", status);
        Assert.DoesNotContain("..", status);                                     // the line's own full stop is not doubled
        Assert.False(box, "the disc that was refused is offered again");
        Assert.False(save);
        Assert.False(reopened);
        Assert.True(changed.AsSpan().SequenceEqual(File.ReadAllBytes(track)));

        // a card whose update was cut off: said on opening, counted as a change to save, and no box over it
        using var card2 = new TempCard();
        using var data2 = new TempCard();
        var (root2, list2) = Setup(card2, data2);
        SavedOnce(root2);
        var update = Assert.Single(RoomUpdates.Find(list2, root2));
        Assert.Throws<IOException>(() => RoomUpdates.Update(new VibeMenuCardManager.Core.Saves.CardFs(root2), update, File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin")),
                                                           n => { if (n == 9) throw new IOException("the card was pulled"); }));
        var (line, lobby, canSave, unsaved, done) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root2, list2, data2.Dir);
            var r = (w.Status.Text ?? "", w.LobbyBox.IsVisible, w.SaveChangesButton.IsEnabled, w.UnsavedText.Text ?? "");
            await w.SaveChanges();
            string done = w.Status.Text ?? "";
            w.Close();
            return (r.Item1, r.Item2, r.Item3, r.Item4, done);
        });
        Assert.Equal("An online game's update did not finish. Save changes finishes it.", line);
        Assert.False(lobby);
        Assert.True(canSave, "Save changes is not offered");
        Assert.StartsWith("1 unsaved change", unsaved);
        Assert.Contains("Made-up Game updated", done);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root2))));
    }

    const string Unchanged = "The card stopped responding. Your discs are unchanged. Check the card and try again.";
    const string Named = "The card stopped responding. Made-up Game's update did not finish, and Made-up Game will not start until it does. " +
                         "Your other discs are unchanged. Check the card and try again.";

    /// <summary>The card's disc with an update of it cut after nine sectors, as an earlier session left it.</summary>
    void CutOff(string root, OnlineGames list)
    {
        byte[] b = File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin"));
        Assert.Throws<IOException>(() => RoomUpdates.Update(new VibeMenuCardManager.Core.Saves.CardFs(root), Assert.Single(RoomUpdates.Find(list, root)), b,
                                                            n => { if (n == 9) throw new IOException("the card was pulled"); }));
    }

    // The card stops while an update is finished: the disc is put back before the player is asked, so the line may say
    // "Your discs are unchanged"; "Try again" then saves, and the lobby goes in.
    [SkippableFact]
    public async Task When_the_card_stops_in_a_lobby_update_the_disc_is_put_back_before_the_player_is_asked_and_Try_again_updates_it()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        CutOff(root, list);
        var r = await HeadlessApp.Run(async () =>
        {
            int stops = 0;
            RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3 && stops++ == 0) throw new IOException("the device is not ready"); };
            try
            {
                var w = Window(root, list, data.Dir);
                var lines = new List<string>();
                var asked = new List<(bool Old, bool Kept, int Count, bool Box)>();
                w.LobbyStoppedPrompt = (_, line) =>
                {
                    lines.Add(line);            // what is true while the question is up
                    asked.Add((Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))), File.Exists(Path.Combine(root, "aether", "ROOM.UPD")), w.RoomUpdateCount(), w.LobbyBox.IsVisible));
                    return Task.FromResult<bool?>(true);
                };
                await w.SaveChanges();
                var after = (w.LobbySkipped, w.Status.Text ?? "");
                w.Close();
                return (lines, asked, after);
            }
            finally { RoomUpdates.ResumeHookForTests.Value = null; }
        });
        Assert.Equal([Unchanged], r.lines);
        Assert.Equal((true, false, 1, true), Assert.Single(r.asked));           // the old disc, nothing kept, offered its update again
        Assert.False(r.after.Item1);
        Assert.StartsWith("Saved:", r.after.Item2);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))), "Try again did not update the lobby");
        Assert.False(File.Exists(Path.Combine(root, "aether", "ROOM.UPD")));
    }

    // The card takes no write at all (neither the finish nor the put-back): the line names the game. "Skip lobby
    // updates" tries the put-back once more, and with the card answering by then the disc is the old one again.
    [SkippableFact]
    public async Task Skip_lobby_updates_puts_the_disc_back_when_the_card_takes_writes_again()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        CutOff(root, list);
        var r = await HeadlessApp.Run(async () =>
        {
            int putBacks = 0;
            RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3) throw new IOException("the device is not ready"); };
            RoomUpdates.PutBackHookForTests.Value = n => { if (n == 1) putBacks++; if (n == 2 && putBacks == 1) throw new IOException("the device is not ready"); };
            try
            {
                var w = Window(root, list, data.Dir);
                var lines = new List<string>();
                w.LobbyStoppedPrompt = (_, line) => { lines.Add(line); return Task.FromResult<bool?>(false); };
                await w.SaveChanges();
                var after = (w.LobbySkipped, w.LobbyBox.IsVisible, w.SaveChangesButton.IsEnabled, w.RoomUpdateCount(), w.Status.Text ?? "", putBacks);
                w.Close();
                var next = Window(root, list, data.Dir);                        // the next start
                var again = (next.LobbySkipped, next.LobbyBox.IsVisible, next.LobbyBox.IsChecked, next.RoomUpdateCount());
                next.Close();
                return (lines, after, again);
            }
            finally { RoomUpdates.ResumeHookForTests.Value = null; RoomUpdates.PutBackHookForTests.Value = null; }
        });
        Assert.Equal([Named], r.lines);
        Assert.Equal((true, false, false, 0, "Lobby updates are skipped until you close the Card Manager.", 2), r.after);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))), "Skip did not put the disc back");
        Assert.False(File.Exists(Path.Combine(root, "aether", "ROOM.UPD")));
        Assert.Equal((false, true, (bool?)true, 1), r.again);                   // offered again at the next start, the box ticked
    }

    // A save that only finishes a cut-off update writes into the disc as well: it waits for the reads that opening the
    // card started. A disc still being read cannot be opened for writing, and the save said "open in another program"
    // and left the update unfinished.
    [SkippableFact]
    public async Task Save_waits_for_the_cards_own_reads_before_it_finishes_a_cut_off_update()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        CutOff(root, list);
        var (early, status) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            var scan = new TaskCompletionSource();
            w.OnlineScanTaskForTests = scan.Task;
            var read = new FileStream(TrackOf(root), FileMode.Open, FileAccess.Read, FileShare.Read);   // as the scan reads it
            Task save;
            bool done;
            try
            {
                save = w.SaveChanges();
                done = await Task.WhenAny(save, Task.Delay(2000)) == save;
            }
            finally { read.Dispose(); }
            scan.SetResult();
            await save;
            string said = w.Status.Text ?? "";
            w.Close();
            return (done, said);
        });
        Assert.False(early, "saved while the card was still being read: " + status);
        Assert.Contains("Made-up Game updated", status);
        Assert.DoesNotContain("another program", status);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))));
        Assert.False(File.Exists(Path.Combine(root, "aether", "ROOM.UPD")));
    }

    // A card that takes no write at all, still so when Skip is chosen: the player is asked, "Try again" saves again (the
    // same stop), "Skip lobby updates" lets saves through until the Card Manager is closed with what is kept for the
    // disc left as it is, and the box is ticked again at the next start.
    [SkippableFact]
    public async Task When_the_card_stops_in_a_lobby_update_the_player_is_asked_to_try_again_or_skip_and_skip_lasts_until_the_app_is_closed()
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        CutOff(root, list);
        byte[] kept = File.ReadAllBytes(Path.Combine(root, "aether", "ROOM.UPD"));
        var r = await HeadlessApp.Run(async () =>
        {
            RoomUpdates.PutBackHookForTests.Value = n => { if (n == 2) throw new IOException("the device is not ready"); };
            RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3) throw new IOException("the device is not ready"); };
            try
            {
                var w = Window(root, list, data.Dir);
                var lines = new List<string>();
                var answers = new Queue<bool?>([true, false]);                  // Try again (it fails again), then Skip lobby updates
                w.LobbyStoppedPrompt = (_, line) => { lines.Add(line); return Task.FromResult(answers.Dequeue()); };
                await w.SaveChanges();
                var after = (w.LobbySkipped, w.LobbyBox.IsVisible, w.SaveChangesButton.IsEnabled, w.RoomUpdateCount(), w.Status.Text ?? "");
                w.Close();
                var next = Window(root, list, data.Dir);                        // the next start
                var again = (next.LobbySkipped, next.LobbyBox.IsChecked, next.SaveChangesButton.IsEnabled);
                next.Close();
                return (lines, after, again);
            }
            finally { RoomUpdates.ResumeHookForTests.Value = null; RoomUpdates.PutBackHookForTests.Value = null; }
        });
        Assert.Equal(2, r.lines.Count);
        Assert.All(r.lines, l => Assert.Equal(Named, l));
        Assert.Equal((true, false, false, 0), (r.after.Item1, r.after.Item2, r.after.Item3, r.after.Item4));
        Assert.Equal("Lobby updates are skipped until you close the Card Manager.", r.after.Item5);
        Assert.DoesNotContain("not ready", r.after.Item5);
        Assert.Equal((false, true, true), (r.again.Item1, r.again.Item2 == true, r.again.Item3));    // asked for again at the next start
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(root, "aether", "ROOM.UPD"))), "what is kept for the disc was changed or removed");
        Assert.Null(DiscStamp.Read(TrackOf(root)) is { } f ? DiscStamp.Parse(f) : null);            // the disc says no ids meanwhile
    }

    // ---- what is kept of an unfinished update cannot be read: one line and the offer to clear it, on opening the card ----
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task A_record_that_cannot_be_read_is_said_on_opening_the_card_and_cleared_only_on_the_players_word(bool clear)
    {
        NeedsDiscs();
        using var card = new TempCard();
        using var data = new TempCard();
        var (root, list) = Setup(card, data);
        SavedOnce(root);
        CutOff(root, list);
        string journal = Path.Combine(root, "aether", "ROOM.UPD");
        byte[] bad = File.ReadAllBytes(journal), half = File.ReadAllBytes(TrackOf(root));
        bad[bad.Length / 2] ^= 0x01;
        File.WriteAllBytes(journal, bad);
        var r = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, list, data.Dir);
            var lines = new List<string>();
            w.LobbyRecordPrompt = (_, line) => { lines.Add(line); return Task.FromResult(clear); };
            await w.RecordOffer;
            var after = (File.Exists(journal), w.Status.Text ?? "");
            w.Close();
            return (lines, after);
        });
        Assert.Equal([RoomUpdateText.RecordUnreadable], r.lines);
        Assert.Equal(!clear, r.after.Item1);
        if (clear) Assert.Equal("Record cleared.", r.after.Item2);
        else Assert.True(bad.AsSpan().SequenceEqual(File.ReadAllBytes(journal)), "the record was changed although the player said no");
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(TrackOf(root))), "the disc was written to");
    }
}
