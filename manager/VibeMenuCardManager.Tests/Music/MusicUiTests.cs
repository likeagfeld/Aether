// Aether Card Manager, GPL-3.0-or-later.
// The menu music in the window (headless, temp-folder cards, a local server): a card preparation offers it once,
// downloads it and puts it on the card; "Not now", a failed or a cancelled download still give a whole card and say
// why it has no music; music already on this PC or on the card needs no question; Menu settings adds it to a card.
using Avalonia.LogicalTree;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.UI;
using VibeMenuCardManager.Tests.Update;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Music;

public class MusicUiTests
{
    sealed record Seen(string Status, List<bool> Offers, List<string> Asked);

    /// <summary>A card with one game and a release folder without music, in the test's own folder.</summary>
    static (string Card, string Release) Fixture(Made m, string name = "card")
    {
        string root = Path.Combine(m.Tmp.Dir, name);
        Directory.CreateDirectory(Path.Combine(root, "Games", "Alpha"));
        File.WriteAllBytes(Path.Combine(root, "Games", "Alpha", "Alpha.iso"),
            SystemIdReader.Make(new Dictionary<string, string> { ["product"] = "T-00001", ["area"] = "U", ["title"] = "ALPHA GAME", ["device"] = "CD-1/1" }));
        string release = Path.Combine(m.Tmp.Dir, "release");
        return (root, Directory.Exists(release) ? release : Card.ReleaseFixture.Make(release));
    }

    /// <summary>One card preparation in a window. `ui`: what the music window's stand-in does (default: says yes and
    /// lets the model run); `then`: more to do in the same window afterwards.</summary>
    static Task<Seen> Prepare(Made m, MusicManifest manifest, string card, string release,
                              Func<MusicModel, string?, bool, Task<(bool, string?)>>? ui = null, Func<MainWindow, Task>? then = null, long? free = null) =>
        HeadlessApp.Run(async () =>
        {
            var offers = new List<bool>();
            var asked = new List<string>();
            try
            {
                MusicManifest.OverrideForTests = manifest;
                MusicCache.OverrideForTests = m.Cache;
                var w = new MainWindow(removableDriveListForTests: () => [])
                {
                    SystemVolumes = [],
                    Ask = (_, _, text) => { asked.Add(text); return Task.FromResult(true); },
                    ReleaseOverrideForTests = release,
                    MusicDownloadOptionsForTests = Made.Fast,
                    FreeBytesForTests = free,
                    // the mode question of a new card (Aether as the main menu, no menu.bin fetched): not what these tests are about
                    InstallAsk = (_, c) => Task.FromResult<InstallChoice?>(new InstallChoice(c.Default, false, false)),
                };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card).Id!);
                w.MusicUi = async (model, c, offer) =>
                {
                    offers.Add(offer);
                    Assert.Equal(card, c);
                    return ui != null ? await ui(model, c, offer) : (true, await model.EnsureAsync(c));
                };
                w.OpenCard(card);
                await w.PrepareCard();
                string status = w.Status.Text ?? "";
                if (then != null) { await then(w); status += "\n" + w.Status.Text; }
                return new Seen(status, offers, asked);
            }
            finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
        });

    static string OnCard(string card) => Path.Combine(card, "aether", "MUSIC", "BGM.MUS");

    [Fact]
    public async Task Preparing_a_card_offers_the_music_once_downloads_it_and_puts_it_on_the_card()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        var seen = await Prepare(m, manifest, card, release);
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.DoesNotContain("no menu music", seen.Status);
        Assert.Equal([true], seen.Offers);
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card)));
        Assert.True(m.Cache.Wanted);
        Assert.True(m.Cache.KnownOnCard(OnCard(card), m.File));          // the next update does not read it back
        Assert.Equal([0L], server.RangeStarts);

        // a second card: no question, no download, the same file from this PC
        string card2 = Fixture(m, "card2").Card;
        var second = await Prepare(m, manifest, card2, release);
        Assert.Empty(second.Offers);
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card2)));
        Assert.Single(server.RangeStarts);
    }

    [Fact]
    public async Task Not_now_gives_a_whole_card_without_music_and_is_not_asked_again()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        var seen = await Prepare(m, manifest, card, release, ui: (_, _, _) => Task.FromResult<(bool, string?)>((false, null)));
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.DoesNotContain("menu music", seen.Status);
        Assert.Equal([true], seen.Offers);
        Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
        Assert.True(File.Exists(Path.Combine(card, "autoboot.iso")) && File.Exists(Path.Combine(card, "aether", "LAUNCHER.BIN")));
        Assert.False(m.Cache.Wanted);
        var again = await Prepare(m, manifest, card, release);
        Assert.Empty(again.Offers);
        Assert.Empty(server.RangeStarts);
    }

    [Fact]
    public async Task A_download_that_fails_still_prepares_the_card_says_why_and_is_tried_again_next_time()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var seen = await Prepare(m, m.Gone(), card, release);
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.EndsWith(MusicText.Without(MusicText.DidNotFinish), seen.Status);
        Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
        Assert.True(File.Exists(Path.Combine(card, "autoboot.iso")));
        Assert.True(m.Cache.Wanted);
        var (server, manifest) = m.Serve();
        var again = await Prepare(m, manifest, card, release);           // the next preparation: no question, it just tries
        Assert.Equal([false], again.Offers);
        Assert.DoesNotContain("no menu music", again.Status);
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card)));
        Assert.Single(server.RangeStarts);
    }

    [Fact]
    public async Task A_cancelled_download_still_prepares_the_card_and_is_offered_again_next_time()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var gate = new TaskCompletionSource();
        var (_, manifest) = m.Serve(_ => new Answer(CutAfter: 1_500_000, Gate: gate.Task));
        var seen = await Prepare(m, manifest, card, release, ui: async (model, c, _) =>
        {
            var run = model.EnsureAsync(c);
            for (int i = 0; i < 400 && model.Done < 1_000_000; i++) await Task.Delay(25);
            model.Cancel();
            return (true, await run);
        });
        gate.SetResult();
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.EndsWith(MusicText.Without(MusicText.Cancelled), seen.Status);
        Assert.Equal("The card has no menu music yet: the download was cancelled. Everything else works. Add it any time in Menu settings.",
                     seen.Status[seen.Status.IndexOf("The card has no", StringComparison.Ordinal)..]);
        Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
        Assert.Null(m.Cache.Wanted);
        Assert.InRange(m.Cache.PartBytes(m.File), 1, m.File.Size - 1);   // what arrived waits on the PC, never on the card
    }

    [Fact]
    public async Task A_card_that_has_the_music_gives_it_to_this_PC_without_a_question_or_a_download()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        Directory.CreateDirectory(Path.GetDirectoryName(OnCard(card))!);
        File.WriteAllBytes(OnCard(card), m.Body);                        // a card an older version prepared
        var seen = await Prepare(m, manifest, card, release);
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.Empty(seen.Offers);
        Assert.Empty(server.RangeStarts);
        Assert.Equal(m.Body, File.ReadAllBytes(m.Cache.Find(m.File)!));
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card)));
    }

    [Fact]
    public async Task A_card_too_full_for_the_music_is_told_before_the_download_and_prepared_without_it()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        var seen = await Prepare(m, manifest, card, release, free: 2_500_000);
        Assert.StartsWith("Built and installed:", seen.Status);
        Assert.EndsWith(MusicText.Without(MusicText.NoRoomOnCard(m.File.Size + 1_000_000, 2_500_000)), seen.Status);
        Assert.Empty(server.RangeStarts);
        Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
    }

    [Fact]
    public async Task Menu_settings_adds_the_music_to_the_open_card_behind_the_cards_own_confirmation()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        m.Cache.Wanted = false;                                          // "Not now" at the preparation
        MusicRow? row = null;
        string rowLine = "", rowButton = "", offerButton = "";
        var seen = await Prepare(m, manifest, card, release, then: async w =>
        {
            row = MainWindow.MusicSettingsRow();
            Assert.NotNull(row);
            offerButton = (string)row.AddButton.Content!;
            await w.AddMenuMusic(row);
            row.Refresh();
            (rowLine, rowButton) = (row.LineText.Text ?? "", (string)row.AddButton.Content!);
        });
        Assert.Empty(seen.Offers);                                       // the preparation asked nothing
        Assert.Equal("Add the menu music (2 MB, one time)", offerButton);
        Assert.EndsWith("\n" + MusicText.Added, seen.Status);
        Assert.Equal(MusicText.Added, rowLine);
        Assert.Equal(MusicText.AddToCard, rowButton);
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card)));
        Assert.Contains(seen.Asked, a => a.Contains("/aether/MUSIC/BGM.MUS"));
        Assert.Equal([0L], server.RangeStarts);
        Assert.True(m.Cache.Wanted);
    }

    [Fact]
    public async Task Menu_settings_says_so_when_the_card_has_the_music_or_the_download_fails()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        m.Cache.Wanted = false;
        var seen = await Prepare(m, m.Gone(), card, release, then: w => w.AddMenuMusic());
        Assert.EndsWith("\nThe download did not finish. Check the connection and try again: it goes on from where it stopped.", seen.Status);
        Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
        Assert.DoesNotContain(seen.Asked, a => a.Contains("/aether/MUSIC/BGM.MUS"));   // no card question before there is music

        using var h = new Made(seed: 12);
        var (card2, release2) = Fixture(h);
        var (_, manifest) = h.Serve();
        var has = await Prepare(h, manifest, card2, release2, then: w => w.AddMenuMusic());
        Assert.EndsWith("\n" + MusicText.OnCard, has.Status);
    }

    [Fact]
    public async Task The_row_draws_the_model_its_bar_and_its_buttons()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (_, manifest) = m.Serve(n => n == 0 ? new Answer(CutAfter: 1_500_000, Gate: gate.Task) : new Answer());
        var shots = await HeadlessApp.Run(async () =>
        {
            var o = new List<string>();
            var model = new MusicModel(manifest, m.Cache, () => new HttpClient(), null, Made.Fast);
            var row = new MusicRow();
            row.Bind(model);
            void Shot() { row.Refresh(); o.Add($"{row.LineText.Text}|bar {row.Bar.IsVisible}|add {(row.AddButton.IsVisible ? row.AddButton.Content : "-")}|pause {(row.PauseButton.IsVisible ? row.PauseButton.Content : "-")}|cancel {row.CancelButton.IsVisible}"); }
            Shot();
            var run = model.EnsureAsync();
            for (int i = 0; i < 400 && model.Done < 1_000_000; i++) await Task.Delay(25);
            Shot();
            model.Pause();
            for (int i = 0; i < 400 && model.Step != MusicStep.Paused; i++) await Task.Delay(25);
            gate.SetResult();
            Shot();
            Assert.InRange(row.Bar.Value, 0.3, 0.6);
            model.Resume();
            await run;
            Shot();
            return o;
        });
        Assert.Equal("Aether's menu music is a separate download (2 MB, one time). It is kept on this PC and used for every card you prepare.|bar False|add Add the menu music (2 MB, one time)|pause -|cancel False", shots[0]);
        Assert.Equal("Downloading the menu music: 1 of 2 MB|bar True|add -|pause Pause|cancel True", shots[1]);
        Assert.Equal("Paused at 1 of 2 MB|bar True|add -|pause Resume|cancel True", shots[2]);
        Assert.Equal("The menu music is on this PC.|bar False|add Add the menu music to this card|pause -|cancel False", shots[3]);
    }

    [Fact]
    public async Task Menu_settings_has_the_music_row_only_in_a_build_that_pins_the_music()
    {
        using var m = new Made();
        var (with, without) = await HeadlessApp.Run(() =>
        {
            try
            {
                MusicCache.OverrideForTests = m.Cache;
                MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);
                int a = new SettingsWindow(new MenuSettings(), ["saturn"], []).GetLogicalDescendants().OfType<MusicRow>().Count();
                MusicManifest.OverrideForTests = null;
                int b = new SettingsWindow(new MenuSettings(), ["saturn"], []).GetLogicalDescendants().OfType<MusicRow>().Count();
                return Task.FromResult((a, b));
            }
            finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
        });
        Assert.Equal(1, with);
        Assert.Equal(MusicManifest.Pinned != null ? 1 : 0, without);
    }

    // ---- the card preparation's own window (MusicWindow.Run), not its stand-in ----

    static void Click(Avalonia.Controls.Button b) => b.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Avalonia.Controls.Button.ClickEvent));

    static Task<((bool Accepted, string? Path) Result, MusicModel Model)> Dialog(Made m, MusicManifest manifest, bool offer,
                                                                                 Func<Avalonia.Controls.Window, MusicRow, MusicModel, Task> act) =>
        HeadlessApp.Run(async () =>
        {
            var model = new MusicModel(manifest, m.Cache, () => new HttpClient(), null, Made.Fast);
            var owner = new Avalonia.Controls.Window();
            owner.Show();
            Task? acting = null;
            try
            {
                MusicWindow.OpenedForTests = (w, row) => acting = act(w, row, model);
                var r = await MusicWindow.Run(owner, model, null, offer);
                Assert.NotNull(acting);                                  // the window did open
                await acting!;
                return (r, model);
            }
            finally { MusicWindow.OpenedForTests = null; owner.Close(); }
        });

    [Fact]
    public async Task The_window_offers_the_music_and_Add_downloads_it_and_closes_the_window()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        var seen = new List<string>();
        var (r, model) = await Dialog(m, manifest, offer: true, (w, row, _) =>
        {
            seen.Add($"{w.Title}|{row.LineText.Text}|{row.AddButton.Content}|{(row.OtherButton.IsVisible ? row.OtherButton.Content : "-")}");
            Click(row.AddButton);
            return Task.CompletedTask;
        });
        Assert.Equal(["Menu music|Aether's menu music is a separate download (2 MB, one time). It is kept on this PC and used for every card you prepare.|Add the menu music (2 MB, one time)|Not now"], seen);
        Assert.Equal((true, m.Cache.PathOf(m.File)), r);
        Assert.Equal(MusicStep.Ready, model.Step);
        Assert.Equal(m.Body, File.ReadAllBytes(r.Path!));
        Assert.Equal([0L], server.RangeStarts);
    }

    [Fact]
    public async Task Not_now_in_the_window_closes_it_and_nothing_is_downloaded()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        var (r, model) = await Dialog(m, manifest, offer: true, (_, row, _) => { Click(row.OtherButton); return Task.CompletedTask; });
        Assert.Equal((false, (string?)null), r);
        Assert.Equal(MusicStep.Idle, model.Step);
        Assert.Empty(server.RangeStarts);
    }

    [Fact]
    public async Task Closing_the_window_while_it_downloads_is_a_cancel_and_the_window_does_not_hang()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (_, manifest) = m.Serve(_ => new Answer(CutAfter: 1_500_000, Gate: gate.Task));
        var seen = new List<string>();
        var (r, model) = await Dialog(m, manifest, offer: true, async (w, row, mo) =>
        {
            Click(row.AddButton);
            for (int i = 0; i < 400 && mo.Done < 1_000_000; i++) await Task.Delay(25);
            row.Refresh();
            seen.Add($"{row.LineText.Text}|pause {row.PauseButton.IsVisible}|cancel {row.CancelButton.IsVisible}|other {row.OtherButton.IsVisible}");
            w.Close();
        });
        gate.SetResult();
        Assert.Equal(["Downloading the menu music: 1 of 2 MB|pause True|cancel True|other False"], seen);
        Assert.Equal((true, (string?)null), r);
        Assert.Equal(MusicText.Cancelled, model.Problem);
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
    }

    [Fact]
    public async Task A_failed_download_in_the_window_shows_why_and_Close()
    {
        using var m = new Made();
        var seen = new List<string>();
        var (r, model) = await Dialog(m, m.Gone(), offer: false, async (_, row, _) =>     // not asked again: it starts by itself
        {
            for (int i = 0; i < 400 && !(row.OtherButton.IsVisible && (string?)row.OtherButton.Content == MusicText.Close); i++) await Task.Delay(25);
            seen.Add($"{row.LineText.Text}|add {row.AddButton.IsVisible}|{(row.OtherButton.IsVisible ? row.OtherButton.Content : "-")}");
            Click(row.OtherButton);
        });
        Assert.Equal(["The download did not finish. Check the connection and try again: it goes on from where it stopped.|add False|Close"], seen);
        Assert.Equal((true, (string?)null), r);
        Assert.Equal(MusicText.DidNotFinish, model.Problem);
    }

    [Fact]
    public async Task The_settings_rows_own_button_adds_the_music_to_the_open_card()
    {
        using var m = new Made();
        var (card, release) = Fixture(m);
        var (server, manifest) = m.Serve();
        m.Cache.Wanted = false;
        string said = "";
        var seen = await Prepare(m, manifest, card, release, then: async w =>
        {
            w.Show();
            var row = MainWindow.MusicSettingsRow()!;
            var host = new Avalonia.Controls.Window { Content = row };
            host.Show(w);                                                // as Menu settings holds it: a window owned by the main one
            Click(row.AddButton);
            for (int i = 0; i < 800 && row.Said != MusicText.Added; i++) await Task.Delay(25);
            said = row.Said ?? "";
            host.Close();
            w.Close();
        });
        Assert.Equal(MusicText.Added, said);
        Assert.Equal(m.Body, File.ReadAllBytes(OnCard(card)));
        Assert.Equal([0L], server.RangeStarts);
    }
}
