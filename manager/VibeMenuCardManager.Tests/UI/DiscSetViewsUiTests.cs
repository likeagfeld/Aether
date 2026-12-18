// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's disc-set views (headless): "Disc sets" under LIBRARY lists every multi-disc set, "Disc sets to
// review" under CHECK only those needing a look; both are a grouped tree, a set's own row (name, N discs, region,
// loader, OK or why to review) above its discs in disc order, each set expanding and collapsing like a folder. The
// Disc column (n/N, "1/1" for one disc, "(alt)" for an alternate) shows in every list view and sorts, from its header
// and from the Sort dropdown's "Discs". And the Region column's rule: a header with one area is that area, whatever
// the file name says. Every card here is a temp directory, never an SD card.
using Avalonia.Input;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class DiscSetViewsUiTests
{
    static byte[] Header(string product, string device, string area) =>
        [.. SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "X", ["device"] = device }), .. new byte[2048]];

    static string Cue(string root, string dir, string stem, string product, string device, string area = "J")
    {
        string d = Path.Combine(root, dir);
        Directory.CreateDirectory(d);
        File.WriteAllBytes(Path.Combine(d, stem + ".bin"), Header(product, device, area));
        File.WriteAllText(Path.Combine(d, stem + ".cue"), $"FILE \"{stem}.bin\" BINARY\n  TRACK 01 MODE1/2352\n");
        return dir + "/" + stem + ".cue";
    }

    /// <summary>Three sets and two single discs: Policenauts (an alternate disc 1: to review), Enemy Zero (USA) (four
    /// discs, each in its own folder: not organized, to review), Atlantis (two discs in one folder: OK); Daytona USA
    /// with a US header, and an image named "(USA)" whose header carries only J.</summary>
    static Dictionary<string, string> Card(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write(
            [new GameRecord { Key = "T-70302G", TitleEn = "Policenauts", DiscCount = 3 }, new GameRecord { Key = "T-8120H", TitleEn = "Enemy Zero", DiscCount = 4 }],
            [], new Dictionary<string, string>(), 20261127));
        var p = new Dictionary<string, string>
        {
            ["p1"] = Cue(root, "Policenauts (Disc 1) (English v1.01)", "POLICENAUTS_1", "T-70302G", "CD-1/3"),
            ["p1alt"] = Cue(root, "Policenauts (Disc 1) (English v1.01) (AI Dub by Farkus)", "POLICENAUTS_1", "T-70302G", "CD-1/3"),
            ["p2"] = Cue(root, "Policenauts (Disc 2) (English v1.01)", "POLICENAUTS_2", "T-70302G", "CD-2/3"),
            ["p3"] = Cue(root, "Policenauts (Disc 3) (English v1.01)", "POLICENAUTS_3", "T-70302G", "CD-3/3"),
            ["a1"] = Cue(root, "Atlantis - The Lost Tales", "Atlantis - The Lost Tales (Disc 1)", "MK-81065", "CD-1/2", "E"),
            ["a2"] = Cue(root, "Atlantis - The Lost Tales", "Atlantis - The Lost Tales (Disc 2)", "MK-81065", "CD-2/2", "E"),
            ["day"] = Cue(root, "Daytona USA (USA)", "Daytona USA (USA)", "MK-81200", "CD-1/1", "U"),
            ["jp"] = Cue(root, "Gunbird (USA)", "Gunbird (USA)", "T-14301G", "CD-1/1", "J"),
        };
        for (int i = 1; i <= 4; i++)
            p[$"e{i}"] = Cue(root, $"Enemy Zero (USA) (Disc {i})", $"Enemy Zero (USA) (Disc {i})", "T-8120H", $"CD-{i}/4", "U");
        return p;
    }

    static MainWindow Window(string dir)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(dir).Id!);
        w.Show();
        w.OpenCard(dir);
        return w;
    }

    static GameRow Row(MainWindow w, string path) => w.Load!.Rows.Single(r => r.Path == path);

    /// <summary>The list as text: a set row "[name|N discs|region|loader|status]", a game row its path and Disc cell.</summary>
    static List<string> Shape(MainWindow w) =>
        [.. w.LibraryItemsForTests.Select(i => i switch
        {
            MainWindow.DiscSetListRow d => $"[{d.Set.Name}|{d.Set.Total} discs|{w.RegionLabel(d.Lead)}|{d.Lead.Loader}|{d.Set.ListStatus}]",
            GameRow r => $"{r.Path} {w.DiscText(r)}",
            _ => i.ToString() ?? "",
        })];

    [Fact]
    public async Task Disc_sets_lists_every_set_and_the_review_view_only_those_needing_a_look_each_grouped_with_its_discs()
    {
        using var card = new TempCard();
        var p = Card(card.Dir);
        await HeadlessApp.Run(() =>
        {
            var w = Window(card.Dir);
            var nav = w.ViewsList.ItemsSource!.Cast<object>().ToList();
            var all = nav.OfType<MainWindow.NavViewItem>().Single(v => v.Kind == MainWindow.LibraryView.DiscSets);
            var review = nav.OfType<MainWindow.NavViewItem>().Single(v => v.Kind == MainWindow.LibraryView.DiscSetsReview);
            Assert.Equal(("Disc sets", 3, false), (all.Text, all.Count, all.Warn));
            Assert.Equal(("Disc sets to review", 2, true), (review.Text, review.Count, review.Warn));
            Assert.True(nav.IndexOf(all) < nav.IndexOf("CHECK") && nav.IndexOf("CHECK") < nav.IndexOf(review));   // LIBRARY, then CHECK

            w.SelectViewForTests(MainWindow.LibraryView.DiscSets);
            Assert.Equal("Disc sets", w.LibraryTitle.Text);
            Assert.Equal("3 disc sets · 2 to review", w.LibrarySubtitle.Text);
            Assert.Equal(
            [
                "[Atlantis - The Lost Tales|2 discs|EU|auto|OK]", $"{p["a1"]} 1/2", $"{p["a2"]} 2/2",
                "[Enemy Zero (USA)|4 discs|US|auto|Review: not organized]", $"{p["e1"]} 1/4", $"{p["e2"]} 2/4", $"{p["e3"]} 3/4", $"{p["e4"]} 4/4",
                "[Policenauts (English v1.01)|3 discs|JP|auto|Review: 2 versions of disc 1]",
                $"{p["p1"]} 1/3", $"{p["p1alt"]} 1/3 (alt)", $"{p["p2"]} 2/3", $"{p["p3"]} 3/3",
            ], Shape(w));
            Assert.All(w.LibraryItemsForTests.OfType<GameRow>(), r => Assert.Equal(1, w.GameDepthForTests(r)));

            w.SelectViewForTests(MainWindow.LibraryView.DiscSetsReview);
            Assert.Equal("Disc sets to review", w.LibraryTitle.Text);
            Assert.Equal("3 disc sets · 2 to review", w.LibrarySubtitle.Text);
            Assert.Equal(["Enemy Zero (USA)", "Policenauts (English v1.01)"], w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Select(d => d.Set.Name));
            Assert.Equal(10, w.LibraryItemsForTests.Count);

            // a set's own row shows its lead disc in the inspector, with the DISC SET card and its buttons
            w.GameList.SelectedItem = w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Last();
            Assert.Contains("Policenauts (English v1.01) · 3 discs", ((Avalonia.Controls.TextBlock)w.DiscSetLines.Children[0]).Text);
            Assert.True(w.SplitDiscSetButton.IsVisible);
            Assert.True(w.KeepDiscSetButton.IsVisible);

            // "Looks right" pins Policenauts as it is: it leaves the review view (and its badge) but stays in Disc sets
            w.KeepDiscSet();
            Assert.Equal(["Enemy Zero (USA)"], w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Select(d => d.Set.Name));
            Assert.Equal(1, w.ViewsList.ItemsSource!.Cast<object>().OfType<MainWindow.NavViewItem>().Single(v => v.Kind == MainWindow.LibraryView.DiscSetsReview).Count);
            w.SelectViewForTests(MainWindow.LibraryView.DiscSets);
            Assert.Equal(3, w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Count());
            Assert.Equal("3 disc sets · 1 to review", w.LibrarySubtitle.Text);
            return Task.FromResult(0);
        });
    }

    [Fact]
    public async Task A_set_row_expands_and_collapses_like_a_folder_and_keeps_its_selection()
    {
        using var card = new TempCard();
        Card(card.Dir);
        await HeadlessApp.Run(() =>
        {
            var w = Window(card.Dir);
            w.SelectViewForTests(MainWindow.LibraryView.DiscSets);
            Assert.Equal(13, w.LibraryItemsForTests.Count);
            var enemy = w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Single(d => d.Set.Name == "Enemy Zero (USA)");
            w.GameList.SelectedItem = enemy;

            w.SimulateFolderListDoubleTapForTests();                  // double-click: collapsed
            Assert.True(w.IsDiscSetCollapsedForTests(enemy.Set));
            Assert.Equal(9, w.LibraryItemsForTests.Count);
            Assert.Equal("Enemy Zero (USA)", Assert.IsType<MainWindow.DiscSetListRow>(w.GameList.SelectedItem).Set.Name);

            w.SimulateFolderListKeyForTests(Key.Right);               // Right on a collapsed set: expanded
            Assert.Equal(13, w.LibraryItemsForTests.Count);
            w.SimulateFolderListKeyForTests(Key.Right);               // Right again: its first disc
            Assert.Equal("1/4", w.DiscText(Assert.IsType<GameRow>(w.GameList.SelectedItem)));
            w.SimulateFolderListKeyForTests(Key.Left);                // Left on a disc: back to its set
            Assert.IsType<MainWindow.DiscSetListRow>(w.GameList.SelectedItem);
            w.SimulateFolderListKeyForTests(Key.Left);                // Left on an open set: collapsed
            Assert.Equal(9, w.LibraryItemsForTests.Count);

            w.ToggleFavoriteForTests();                               // Favorite on a set's own row: its lead disc
            Assert.True(enemy.Lead.Favorite);
            Assert.IsType<MainWindow.DiscSetListRow>(w.GameList.SelectedItem);

            w.SetAllFoldersCollapsedForTests(true);                   // View > Collapse all: every set too
            Assert.Equal(3, w.LibraryItemsForTests.Count);
            w.SetAllFoldersCollapsedForTests(false);
            Assert.Equal(13, w.LibraryItemsForTests.Count);
            return Task.FromResult(0);
        });
    }

    [Fact]
    public async Task The_Disc_column_shows_n_of_N_in_every_view_and_sorts_from_its_header_and_the_dropdown()
    {
        using var card = new TempCard();
        var p = Card(card.Dir);
        await HeadlessApp.Run(() =>
        {
            var w = Window(card.Dir);
            Assert.Equal("1/1", w.DiscText(Row(w, p["day"])));
            Assert.Equal("1/3 (alt)", w.DiscText(Row(w, p["p1alt"])));
            Assert.Equal("3/4", w.DiscText(Row(w, p["e3"])));
            // "All games" (the folder tree) has the column as well, its own cell on each game row
            Assert.Contains(w.LibraryItemsForTests.OfType<GameRow>(), r => r.Path == p["e3"]);
            Dispatcher.UIThread.RunJobs();
            var texts = Avalonia.VisualTree.VisualExtensions.GetVisualDescendants(w.GameList).OfType<Avalonia.Controls.TextBlock>().Select(t => t.Text).ToList();
            Assert.Contains("DISC", w.HeaderTextsForTests);
            Assert.Contains("1/1", texts);
            Assert.Contains("2/4", texts);

            // a search flattens to every image: the Disc header sorts most discs first, a set's discs in order
            w.SearchBox.Text = ".cue";
            w.ClickColumnHeaderForTests("Disc");
            Assert.Equal(("disc", true), (w.SortColumnForTests, w.SortDescendingForTests));
            Assert.Contains("DISC ▼", w.HeaderTextsForTests);
            Assert.Equal(["1/4", "2/4", "3/4", "4/4", "1/3", "1/3 (alt)", "2/3", "3/3", "1/2", "2/2", "1/1", "1/1"],
                         w.LibraryItemsForTests.OfType<GameRow>().Select(w.DiscText));
            w.ClickColumnHeaderForTests("Disc");                       // again: one disc first
            Assert.False(w.SortDescendingForTests);
            Assert.Equal(["1/1", "1/1", "1/2", "2/2"], w.LibraryItemsForTests.OfType<GameRow>().Take(4).Select(w.DiscText));

            w.SortBox.SelectedItem = "Title";
            w.SortBox.SelectedItem = "Discs";                          // the dropdown: the same sort, most discs first
            Assert.Equal(("disc", true), (w.SortColumnForTests, w.SortDescendingForTests));
            Assert.Equal("1/4", w.DiscText((GameRow)w.LibraryItemsForTests[0]));

            // the Disc sets view follows it too: the sets by how many discs, each set's discs in disc order
            w.SearchBox.Text = "";
            w.SelectViewForTests(MainWindow.LibraryView.DiscSets);
            Assert.Equal(["Enemy Zero (USA)", "Policenauts (English v1.01)", "Atlantis - The Lost Tales"],
                         w.LibraryItemsForTests.OfType<MainWindow.DiscSetListRow>().Select(d => d.Set.Name));

            // a manual resize of the Disc column survives a refresh
            w.ResizeGameListColumnForTests(2, 110);
            w.RefreshGameListForTests();
            Assert.Equal(110, w.GameListColumnWidthForTests(2));
            return Task.FromResult(0);
        });
    }

    [Fact]
    public async Task Region_is_the_headers_one_area_whatever_the_file_name_says()
    {
        using var card = new TempCard();
        var p = Card(card.Dir);
        await HeadlessApp.Run(() =>
        {
            var w = Window(card.Dir);
            Assert.Equal("US", w.RegionLabel(Row(w, p["e1"])));       // "(USA)" and a U header
            Assert.Equal("US", w.RegionLabel(Row(w, p["day"])));
            Assert.Equal("EU", w.RegionLabel(Row(w, p["a1"])));
            Assert.Equal("JP", w.RegionLabel(Row(w, p["jp"])));       // "(USA)" in the name, J alone in the header: the disc is JP
            return Task.FromResult(0);
        });
    }
}
