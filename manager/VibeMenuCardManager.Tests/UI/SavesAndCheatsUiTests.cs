// Aether Card Manager, GPL-3.0-or-later.
// The saves and cheats windows (headless): the import picker (ticks, the confirmation, the PC backup first, the
// console's result counts, a cancel and a decline), the read-only save browser, and the cheat editor window staged
// through the main window and written by Save changes, with undo. Temp cards only; backups into a scratch folder.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Tests.Saves;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class SavesAndCheatsUiTests
{
    static MainWindow Window(string dir, bool answer = true)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(answer) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(dir).Id!);
        return w;
    }

    static void Db(string root, params GameRecord[] recs)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write([.. recs], [], new Dictionary<string, string>(), 20261127));
    }

    [Fact]
    public async Task The_import_picker_imports_only_the_ticked_game_after_a_backup_and_shows_the_consoles_counts()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        card.Realize(ImportGolden.Spec("merge"));
        Db(card.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var before = card.Manifest();
            var (rows, heading, results, declined, canceled, shown) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir, answer: false);
                w.Show();
                w.OpenCard(card.Dir);
                var imp = new ImportWindow(w, w.Load!);
                int rows = imp.Picks.Count;
                imp.SetAll(false);
                Assert.False(imp.ImportButton.IsEnabled);
                imp.Picks.First(p => p.Row.Key != Core.Saves.ImportScan.General).Box.IsChecked = true;
                Assert.True(imp.ImportButton.IsEnabled);
                await imp.RunImport();                                   // the confirmation declined
                string declined = imp.Heading.Text ?? "";
                w.Ask = (_, _, _) => Task.FromResult(true);
                var canceled = await w.ImportSaves(new HashSet<string> { imp.Picks.First(p => p.Box.IsChecked == true).Row.Key }, null, new CancellationToken(true));   // stops before its first file
                await imp.RunImport();
                var saves = new SavesWindow(w, w.Load!);
                return (rows, imp.Heading.Text ?? "", imp.Result.Children.Count, declined, canceled.Heading, saves.Shown.Count);
            });
            Assert.True(rows >= 2);
            Assert.Equal("IMPORT NOT STARTED", declined);
            Assert.Equal("IMPORT CANCELED", canceled);
            Assert.Equal("IMPORT DONE", heading);
            Assert.True(results >= ImportWindow.Labels.Length);
            Assert.NotEmpty(Directory.GetDirectories(backups.Dir));          // the PC backup came first
            Assert.True(shown > 0);
            Assert.True(File.Exists(Path.Combine(card.Dir, "aether", "SAVES", "IMPORT.TXT")));
            // add-only: every file that was there is there, unchanged
            Assert.Empty(before.Except(card.Manifest()));
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task The_cheat_window_follows_the_console_rules_and_its_edit_is_staged_saved_and_undone()
    {
        using var card = new TempCard();
        Db(card.Dir, new GameRecord { Key = "T-1", TitleEn = "Alpha" });
        Directory.CreateDirectory(Path.Combine(card.Dir, "Alpha"));
        File.WriteAllBytes(Path.Combine(card.Dir, "Alpha", "Alpha.iso"), [.. Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-1", ["area"] = "U", ["title"] = "ALPHA", ["device"] = "CD-1/1" }), .. new byte[2048]]);
        var kai = new CheatRecord(0x06000914, 0xC305, CheatPak.GMaster | CheatPak.GCwx, 0, 8, [new Cheat("LIVES", 0, [(0x06010000, 9, 0x01)])]);
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK"), CheatPak.Write(new Dictionary<string, CheatRecord> { ["T-1"] = kai }));

        var (msg, staged, undone, saved) = await HeadlessApp.Run(async () =>
        {
            var cw = new CheatsWindow("Alpha", "T-1", kai, readOnly: false);
            Assert.False(cw.AddCheat("god", "06010001:0001:01"));
            string msg = cw.Message.Text ?? "";
            Assert.True(cw.AddCheat("god", "06010000:0001:01"));
            cw.CheatList.SelectedIndex = 0;
            Assert.False(cw.Rename("X"));                                  // Kai's: read only
            cw.CheatList.SelectedIndex = 1;
            Assert.True(cw.PutCode("06010002:0002:01", add: true));
            Assert.False(cw.DeleteCheat());                                // the first press only asks
            Assert.True(cw.Toggle(0));
            cw.Done();
            Assert.NotNull(cw.Result);

            var w = Window(card.Dir);
            w.Show();
            w.OpenCard(card.Dir);
            w.GameList.SelectedItem = w.Load!.Rows.Single();
            Assert.True(w.CheatsButton.IsEnabled);
            w.CheatsPrompt = (_, _, start) => Task.FromResult<CheatRecord?>(CheatEditor.Toggle(start, 0));
            await w.EditCheats();
            bool staged = CardEditSession.HasChanges(w.Load);
            w.UndoLast();
            bool undone = !CardEditSession.HasChanges(w.Load);
            w.RedoLast();
            await w.SaveChanges();
            return (msg, staged, undone, w.Status.Text ?? "");
        });
        Assert.Equal("A 16-bit code needs an even address.", msg);
        Assert.True(staged);
        Assert.True(undone);
        Assert.StartsWith("Saved:", saved);
        Assert.Contains("CHEATS.PAK", saved);
        Assert.True(CheatPak.Read(File.ReadAllBytes(Path.Combine(card.Dir, "aether", "CHEATS.PAK")))["T-1"].Cheats[0].On);
    }
    /// <summary>The checklist panel: a family's row "Name · N on ›" and its checklist beside the list (a tick a variant,
    /// an Amount for a ticked one of a count), Search, Tick all within the slots, Clear; staged on Done.</summary>
    [Fact]
    public async Task The_cheats_window_checklist_ticks_amounts_search_and_tick_all()
    {
        var recs = CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.var.pak")));
        var (row, names, found, staged, all, cleared) = await HeadlessApp.Run(() =>
        {
            var cw = new CheatsWindow("Test", "T-0050G", recs["T-0050G"], readOnly: false);
            string row = ((Avalonia.Controls.TextBlock)((IList<Avalonia.Controls.Control>)cw.CheatList.ItemsSource!)[0]).Text ?? "";
            cw.CheatList.SelectedIndex = 0;
            var names = ((IEnumerable<Avalonia.Controls.Control>)cw.VariantList.ItemsSource!).Count();
            Assert.True(cw.TickVariant(0, true));
            Assert.True(cw.SetAmount(0, 3));                            // x 50
            cw.SearchBox.Text = "ITEM 4";
            int found = ((IEnumerable<Avalonia.Controls.Control>)cw.VariantList.ItemsSource!).Count();
            Assert.True(cw.TickAll(false));                             // Clear with the search on: ITEM 4 alone
            bool others = cw.Record.Cheats[0].Variants![0].On && cw.Record.Cheats[0].Variants![1].On;
            Assert.True(others);
            Assert.False(cw.Record.Cheats[0].Variants![4].On);
            Assert.True(cw.TickAll(true));                              // Tick all with the search on: ITEM 4 alone
            Assert.True(cw.Record.Cheats[0].Variants![4].On);
            Assert.False(cw.Record.Cheats[0].Variants![2].On);
            cw.SearchBox.Text = "";
            cw.Done();
            var staged = cw.Result;
            var wide = new CheatsWindow("Test", "T-0300G", recs["T-0300G"] with { Flags = (byte)(recs["T-0300G"].Flags | CheatPak.GMaster) }, readOnly: false);
            wide.CheatList.SelectedIndex = 0;
            Assert.True(wide.TickAll(true));
            int all = CheatEditor.Active(wide.Record);
            Assert.True(wide.TickAll(false));
            int cleared = wide.Record.Cheats[0].Variants!.Count(v => v.On);
            return Task.FromResult((row, names, found, staged, all, cleared));
        });
        Assert.Equal("HAVE ITEMS   ·   2 on ›", row);
        Assert.Equal(6, names);
        Assert.Equal(1, found);
        Assert.NotNull(staged);
        Assert.Equal([(0x0604A670u, (ushort)50, (byte)3), (0x0604A671u, (ushort)0x32, (byte)3), (0x0604A674u, (ushort)99, (byte)3)],
                     CheatPak.ArmedCodes(staged!.Cheats[0]));
        Assert.Equal(CheatEditor.MaxActive, all);                       // Tick all stops at the slots
        Assert.Equal(0, cleared);
    }
    /// <summary>User report 2026-11-30: at its default 760x640 the checklist (a family's items, with amounts) ran over
    /// the edit panel. At the default size, the smallest the window allows and a large one, the checklist's parts (title,
    /// search, items, Tick all) and the cheat list end above the edit panel, beside each other, inside the window.</summary>
    [Theory]
    [InlineData(760, 640, false)]
    [InlineData(0, 0, false)]          // the window's MinWidth x MinHeight
    [InlineData(1400, 900, false)]
    [InlineData(760, 640, true)]       // with a refusal's message under the codes (Done stays whole)
    [InlineData(0, 0, true)]
    public async Task The_cheats_window_checklist_never_overlaps_the_edit_panel(double w0, double h0, bool say)
    {
        var recs = CheatPak.Read(File.ReadAllBytes(Repo.P("contract/fixtures/tiny.cheats.var.pak")));
        var (rects, client) = await HeadlessApp.Run(() =>
        {
            var cw = new CheatsWindow("Test", "T-0050G", recs["T-0050G"], readOnly: false);
            if (w0 > 0) { cw.Width = w0; cw.Height = h0; } else { cw.Width = cw.MinWidth; cw.Height = cw.MinHeight; }
            cw.Show();
            cw.CheatList.SelectedIndex = 0;                              // the family: its checklist shows
            Assert.True(cw.TickVariant(0, true));                        // a ticked item shows its Amount
            if (say)
            {   // a refusal's message, then the longest the editor gives (two lines at these widths)
                Assert.False(cw.AddCheat("x", "zz"));
                cw.Message.Text = $"This game's cheat list is full: a game holds up to {CheatPak.MaxCheats} cheats and {CheatPak.MaxCodes} codes (255 codes in one cheat).";
            }
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
            cw.UpdateLayout();
            Avalonia.Rect R(Avalonia.Controls.Control c) =>
                Avalonia.VisualExtensions.TranslatePoint(c, new Avalonia.Point(0, 0), cw) is { } p ? new Avalonia.Rect(p, c.Bounds.Size) : default;
            var rects = new Dictionary<string, Avalonia.Rect>
            {
                ["checklist"] = R(cw.Checklist), ["title"] = R(cw.ChecklistTitle), ["search"] = R(cw.SearchBox),
                ["items"] = R(cw.VariantList), ["tickall"] = R(cw.TickAllButton), ["list"] = R(cw.CheatList),
                ["edit"] = R(cw.EditPanel), ["done"] = R(cw.DoneButton), ["codes"] = R(cw.CodeList), ["msg"] = R(cw.Message),
            };
            Assert.True(cw.Checklist.IsVisible);
            var client = cw.ClientSize;
            cw.Close();
            return Task.FromResult((rects, client));
        });
        string Show() => string.Join("; ", rects.Select(kv => $"{kv.Key} {kv.Value}"));
        foreach (var k in new[] { "checklist", "title", "search", "items", "tickall", "list" })
        {
            Assert.True(rects[k].Width > 0 && rects[k].Height > 0, $"{k} not laid out at {w0}x{h0}: {Show()}");
            Assert.True(rects[k].Bottom <= rects["edit"].Top + 0.5, $"{k} runs into the edit panel at {w0}x{h0}: {Show()}");
        }
        Assert.False(rects["list"].Intersects(rects["checklist"]), $"list and checklist overlap at {w0}x{h0}: {Show()}");
        Assert.True(rects["codes"].Height > 0, $"the codes list has no room at {w0}x{h0}: {Show()}");
        Assert.True(rects["done"].Bottom <= rects["edit"].Bottom + 0.5, $"Done cut off at {w0}x{h0}: {Show()}");
        Assert.True(!say || rects["msg"].Height > 0, $"no message at {w0}x{h0}: {Show()}");
        // the edit panel's own rows in order, none squeezed: the codes list from its 2nd row on, the message after it
        Assert.True(rects["codes"].Top >= rects["edit"].Top + 80 && rects["codes"].Bottom <= rects["msg"].Top + 0.5
                    && rects["msg"].Bottom <= rects["done"].Top + 0.5, $"the edit panel's rows overlap at {w0}x{h0}: {Show()}");
        foreach (var k in rects.Keys)
            Assert.True(rects[k].Right <= client.Width + 0.5 && rects[k].Bottom <= client.Height + 0.5,
                        $"{k} past the window ({client}) at {w0}x{h0}: {Show()}");
    }
}
