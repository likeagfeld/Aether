// Aether Card Manager, GPL-3.0-or-later.
// The disc-set editor in the window (headless): the "Edit disc set" dialog's slots, launch pick, header warnings,
// organize preview and Apply gate; the inspector's DISC SET card, the "Disc sets to review" view, Split up and Looks
// right; and Save changes organizing a set on a temp card after a PC backup into a scratch folder.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class DiscSetEditorUiTests
{
    static byte[] Header(string product, string device) =>
        [.. SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = "J", ["title"] = "X", ["device"] = device }), .. new byte[2048]];

    static string Cue(string root, string dir, string stem, string product, string device)
    {
        string d = Path.Combine(root, dir);
        Directory.CreateDirectory(d);
        File.WriteAllBytes(Path.Combine(d, stem + ".bin"), Header(product, device));
        File.WriteAllText(Path.Combine(d, stem + ".cue"), $"FILE \"{stem}.bin\" BINARY\n  TRACK 01 MODE1/2352\n");
        return dir + "/" + stem + ".cue";
    }

    /// <summary>The mockup's Policenauts: discs 1-3 and an AI Dub disc 1, each in its own folder at the root.</summary>
    static string[] Card(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"),
            GamesDb.Write([new GameRecord { Key = "T-70302G", TitleEn = "Policenauts", DiscCount = 3 }], [], new Dictionary<string, string>(), 20261127));
        return
        [
            Cue(root, "Policenauts (Disc 1) (English v1.01)", "POLICENAUTS_1", "T-70302G", "CD-1/3"),
            Cue(root, "Policenauts (Disc 1) (English v1.01) (AI Dub by Farkus)", "POLICENAUTS_1", "T-70302G", "CD-1/3"),
            Cue(root, "Policenauts (Disc 2) (English v1.01)", "POLICENAUTS_2", "T-70302G", "CD-2/3"),
            Cue(root, "Policenauts (Disc 3) (English v1.01)", "POLICENAUTS_3", "T-70302G", "CD-3/3"),
        ];
    }

    static MainWindow Window(string dir)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(dir).Id!);
        return w;
    }

    [Fact]
    public async Task The_dialog_picks_the_disc_that_launches_warns_on_a_header_it_disagrees_with_and_previews_the_organize()
    {
        using var card = new TempCard();
        var p = Card(card.Dir);
        await HeadlessApp.Run(async () =>
        {
            var load = CardEditSession.Load(card.Dir, 20261127);
            var set = Assert.Single(DiscSetViews.All(load));
            Assert.Equal("Policenauts (English v1.01)", set.Name);
            Assert.Contains("Two versions of Disc 1: pick which one launches.", set.Warnings);
            Assert.True(set.NeedsReview);

            var d = new DiscSetWindow(load, set.ToEdit());
            Assert.Equal(4, d.SlotCount);
            Assert.Equal(4, d.SlotsPanel.Children.Count);
            Assert.Equal("", d.WarningsText.Text);                             // the header agrees with every slot
            Assert.Contains("not organized", d.AfterTree.Text);
            int alt = Enumerable.Range(0, 4).Single(i => d.SlotAt(i).Path == p[1]);
            d.SetLaunch(alt);
            Assert.False(d.SlotAt(alt).Alt);
            Assert.True(d.SlotAt(Enumerable.Range(0, 4).Single(i => d.SlotAt(i).Path == p[0])).Alt);

            // disc 3 put in slot 2: a warning, not a block
            int three = Enumerable.Range(0, 4).Single(i => d.SlotAt(i).Path == p[3]);
            d.SetDisc(three, 2);
            Assert.Contains("header says disc 3 of 3", d.WarningsText.Text);
            Assert.True(d.ApplyButton.IsEnabled);
            d.SetDisc(three, 3);

            d.OrganizeSwitch.IsChecked = true;
            Assert.NotNull(d.Plan);
            Assert.True(d.Plan!.Ok);
            Assert.Contains("/Policenauts (English v1.01)/Disc 1 (alternate)/", d.AfterTree.Text ?? "");
            d.FolderBox.Text = "aether";
            Assert.False(d.ApplyButton.IsEnabled);
            Assert.Contains("hides", d.AfterTree.Text);
            d.FolderBox.Text = "";

            d.NameBox.Text = "";
            Assert.False(d.ApplyButton.IsEnabled);
            Assert.Null(d.Commit());
            d.NameBox.Text = "Policenauts";

            var res = d.Commit();
            Assert.NotNull(res);
            Assert.True(res!.Organize);
            Assert.Equal("Policenauts", res.FolderName);
            Assert.Contains(new DiscSetMember(p[1], 1, false), res.Members);
            Assert.Contains(new DiscSetMember(p[0], 1, true), res.Members);
            for (int i = d.SlotCount - 1; i > 0; i--) d.Remove(i);
            Assert.False(d.ApplyButton.IsEnabled);
            Assert.Contains("at least two", d.ApplyHint.Text);
            return 0;
        });
    }

    [Fact]
    public async Task The_inspector_review_view_split_and_save_organize_the_set_on_the_card()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        var p = Card(card.Dir);
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (status, lines, review, afterSplit, afterUndo) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                int review = w.DiscSetList.Count(v => v.NeedsReview);
                w.SelectViewForTests(MainWindow.LibraryView.DiscSetsReview);
                Assert.Equal(5, w.LibraryItemsForTests.Count);                 // the set's own row, then its four images
                Assert.IsType<MainWindow.DiscSetListRow>(w.LibraryItemsForTests[0]);
                var row = w.Load!.Rows.Single(r => r.Path == p[2]);
                w.GameList.SelectedItem = row;
                int lines = w.DiscSetLines.Children.Count;
                Assert.True(w.SplitDiscSetButton.IsVisible);
                Assert.True(w.KeepDiscSetButton.IsVisible);

                w.SplitDiscSet();
                int afterSplit = w.DiscSetList.Count;
                w.UndoLast();
                int afterUndo = w.DiscSetList.Count;

                // two pinned sets of one name stay two sets (USEREDIT.INI groups lines by name)
                w.StageDiscSet(new DiscSetEdit { Name = "Policenauts (English v1.01)", Members = [new(p[0], 1, false), new(p[2], 2, false)] }, []);
                w.StageDiscSet(new DiscSetEdit { Name = "policenauts (english v1.01)", Members = [new(p[1], 1, false), new(p[3], 2, false)] }, []);
                Assert.Equal(["Policenauts (English v1.01)", "policenauts (english v1.01) 2"], w.Load!.DiscSets.Select(e => e.Name));
                Assert.Equal(2, DiscSetOverrides.Parse(DiscSetOverrides.Write(w.Load.DiscSets)).Count);
                w.UndoLast();
                w.UndoLast();
                Assert.Empty(w.Load.DiscSets);

                // the editor (answered here): the AI Dub launches, organized into one folder
                w.GameList.SelectedItem = row;
                w.DiscSetEditorPrompt = (_, start) =>
                {
                    var e = start.Clone();
                    e.Members = [.. e.Members.Select(m => m.Path == p[1] ? m with { Alt = false } : m.Path == p[0] ? m with { Alt = true } : m)];
                    e.Organize = true;
                    return Task.FromResult<DiscSetEdit?>(e);
                };
                await w.EditDiscSet();
                Assert.True(CardEditSession.HasChanges(w.Load!));
                Assert.Contains("organized into /Policenauts (English v1.01)", w.Status.Text);
                await w.SaveChanges();
                return (w.Status.Text ?? "", lines, review, afterSplit, afterUndo);
            });
            Assert.StartsWith("Saved:", status);
            Assert.Contains("ORGANIZED: Policenauts (English v1.01)", status);
            Assert.True(lines >= 5, $"{lines} lines");                         // title + 4 discs (+ the two-versions warning)
            Assert.Equal(1, review);
            Assert.Equal(0, afterSplit);
            Assert.Equal(1, afterUndo);
            Assert.NotEmpty(Directory.GetDirectories(backups.Dir));             // the PC backup came first
            string set = Path.Combine(card.Dir, "Policenauts (English v1.01)");
            Assert.True(File.Exists(Path.Combine(set, "Disc 1 (alternate)", "POLICENAUTS_1.bin")));
            Assert.True(File.Exists(Path.Combine(set, "Disc 3", "POLICENAUTS_3.cue")));
            var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card.Dir, "aether", "LIBRARY.IDX"))).Entries.ToDictionary(e => e.Path);
            Assert.Equal(1 << 4, lib["Policenauts (English v1.01)/Disc 1/POLICENAUTS_1.cue"].Sets); // the AI Dub launches
            Assert.Equal(1 << 4 | DiscSets.FlagAlt, lib["Policenauts (English v1.01)/Disc 1 (alternate)/POLICENAUTS_1.cue"].Sets);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }
}
