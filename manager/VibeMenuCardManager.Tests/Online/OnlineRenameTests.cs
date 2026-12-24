// Aether Card Manager, GPL-3.0-or-later.
// OnlineRename: an Aether Online disc on the card under a code name (AetherOnlineGames/SBGH/SBGH SWITCHBOARD.cue) renamed
// to its feed name (OnlineNames) by Save changes, through the disc-set organize's journaled moves: the plan (discs matched
// by match id, already-named ones left out, skips with their reason), the staged apply (every file moved, its size and md5
// checked, the old .cue kept beside the new one, nothing deleted), a card pulled part-way put back from the journal by the
// next save, and ONLINE.IDX after. Temp card roots only.
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineRenameTests
{
    internal const uint Gh = 0x1234ABCD, Wh = 0x0BADF00D;
    internal const string GhName = "Guardian Heroes (Aether)", WhName = "Winter Heat (Aether)";
    const uint Date = 20261213;

    internal static OnlineGames Feed() => new()
    {
        Origin = "test",
        Games =
        [
            OnlineGamesTests.Sample("GUARDIAN HEROES") with { MatchId = Gh, DisplayName = GhName },
            OnlineGamesTests.Sample("WINTER HEAT 4P") with { MatchId = Wh, DisplayName = null, Name = "Winter Heat (USA)" },
        ],
    };

    internal static string NewCard(TempCard t)
    {
        Directory.CreateDirectory(Path.Combine(t.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(t.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), Date));
        return t.Dir;
    }

    /// <summary>A switchboard disc in AetherOnlineGames/&lt;folder&gt;: &lt;files&gt;.cue, "&lt;files&gt; (Track 01).bin" (the
    /// payload) and "&lt;files&gt; (Track 02).bin" (or .wav, its FILE line WAVE), and a BOX.TGA.</summary>
    internal static string Disc(string root, string folder, string files, uint id, string title, bool wave = false)
    {
        string dir = Path.Combine(root, "AetherOnlineGames", folder);
        string made = OnlineDiscFixture.Make(dir, "tmp", id, title);
        string t1 = files + " (Track 01).bin", t2 = files + " (Track 02)" + (wave ? ".wav" : ".bin");
        File.Move(Path.Combine(dir, "tmp SWITCHBOARD (Track 01).bin"), Path.Combine(dir, t1));
        File.WriteAllBytes(Path.Combine(dir, t2), TempCard.DataBytes((int)(id & 0xFF), 4704));
        File.Delete(made);
        string cue = Path.Combine(dir, files + ".cue");
        File.WriteAllText(cue, $"FILE \"{t1}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                               $"FILE \"{t2}\" {(wave ? "WAVE" : "BINARY")}\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n");
        File.WriteAllBytes(Path.Combine(dir, "BOX.TGA"), TempCard.DataBytes(7, 300));
        return cue;
    }

    static string Md5(string f) => Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(f)));

    /// <summary>Every file under AetherOnlineGames: (name in its folder, md5), the folder left out.</summary>
    static Dictionary<string, string> Files(string dir) =>
        Directory.EnumerateFiles(dir).ToDictionary(f => Path.GetFileName(f), Md5);

    [Fact]
    public void Plan_lists_a_disc_under_a_code_name_and_leaves_out_one_already_named()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        Disc(root, WhName, WhName, Wh, "WINTER HEAT 4P");
        var items = OnlineRename.Plan(root, Feed());
        var i = Assert.Single(items);
        Assert.Equal(new OnlineRenameItem("AetherOnlineGames/SBGH", "AetherOnlineGames/" + GhName, null), i);
    }

    [Fact]
    public void A_disc_in_its_named_folder_with_code_named_files_is_listed()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, GhName, "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal(new OnlineRenameItem("AetherOnlineGames/" + GhName, "AetherOnlineGames/" + GhName, null), i);
    }

    [Fact]
    public void A_disc_the_feed_does_not_list_is_left_alone()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBXX", "SBXX SWITCHBOARD", 0x5555, "SOMETHING ELSE");
        Assert.Empty(OnlineRename.Plan(root, Feed()));
    }

    [Fact]
    public void A_target_folder_already_on_the_card_skips_that_game()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        Directory.CreateDirectory(Path.Combine(root, "AetherOnlineGames", GhName));
        File.WriteAllText(Path.Combine(root, "AetherOnlineGames", GhName, "notes.txt"), "mine");
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal($"a folder named {GhName} is already on the card", i.Skip);
    }

    [Fact]
    public void A_target_file_already_in_the_folder_skips_that_game()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        File.WriteAllText(Path.Combine(root, "AetherOnlineGames", "SBGH", GhName + " (Track 02).bin"), "stray");
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal($"a file named {GhName} (Track 02).bin is already in its folder", i.Skip);
    }

    [Fact]
    public void A_cue_not_in_the_expected_form_skips_that_game()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        string cue = Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        // a merged image's shape: one FILE, two TRACKs
        File.WriteAllText(cue, "FILE \"SBGH SWITCHBOARD (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:10:00\r\n");
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal("its cue is not in the expected form", i.Skip);
    }

    [Fact]
    public void Two_discs_in_one_folder_skip_that_game()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        File.WriteAllText(Path.Combine(root, "AetherOnlineGames", "SBGH", "other.cue"), "FILE \"x.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n");
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal("its folder holds more than one .cue", i.Skip);
    }

    /// <summary>The card's files outside /aether: (path, size, sha256); the bucket's logo (a save adds it) left out.</summary>
    static List<TempCard.Row> Games(TempCard t) =>
        [.. t.Manifest().Where(r => !r.Path.StartsWith("aether/", StringComparison.Ordinal) && r.Path != "AetherOnlineGames/FOLDER.PNG")];

    static (byte[] PerGame, byte[] Save) SavesAndPerGame(string root)
    {
        string pg = Path.Combine(root, "aether", "PERGAME.INI"), sv = Path.Combine(root, "aether", "SAVES", "MK-81035", "GHEROES.BUP");
        if (!File.Exists(pg))
        {
            File.WriteAllText(pg, "[MK-81035 U]\nloader=jhl\nsaves=card\n");
            Directory.CreateDirectory(Path.GetDirectoryName(sv)!);
            File.WriteAllBytes(sv, TempCard.DataBytes(3, 8192));
        }
        return (File.ReadAllBytes(pg), File.ReadAllBytes(sv));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Save_changes_renames_the_folder_and_its_files_and_every_file_verifies(bool wave)
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES", wave);
        Disc(root, WhName, WhName, Wh, "WINTER HEAT 4P");
        var (perGame, save) = SavesAndPerGame(root);
        string oldDir = Path.Combine(root, "AetherOnlineGames", "SBGH"), newDir = Path.Combine(root, "AetherOnlineGames", GhName);
        var before = Files(oldDir);
        string oldCue = File.ReadAllText(Path.Combine(oldDir, "SBGH SWITCHBOARD.cue"));
        var whBefore = Files(Path.Combine(root, "AetherOnlineGames", WhName));
        string idxBefore = string.Concat(OnlineIndex.Lines(root, Feed()));

        var load = CardEditSession.Load(root, Date);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        Assert.True(CardEditSession.HasChanges(load));
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("rename 1 Aether Online game", StringComparison.Ordinal));
        Assert.Empty(PreSaveChecks.Run(root, load, null, long.MaxValue));
        Assert.True(Directory.Exists(oldDir));                                                   // nothing moved before Save changes

        CardEditSession.Apply(new CardFs(root), load, Date, null, CancellationToken.None, onlineGames: Feed());

        Assert.False(Directory.Exists(oldDir));
        string ext = wave ? ".wav" : ".bin";
        var after = Files(newDir);
        Assert.Equal(before["SBGH SWITCHBOARD (Track 01).bin"], after[GhName + " (Track 01).bin"]);
        Assert.Equal(before["SBGH SWITCHBOARD (Track 02)" + ext], after[GhName + " (Track 02)" + ext]);
        Assert.Equal(before["BOX.TGA"], after["BOX.TGA"]);
        Assert.Equal(before["SBGH SWITCHBOARD.cue"], after["SBGH SWITCHBOARD.cue.bak"]);        // the old cue kept, not deleted
        Assert.Equal(5, after.Count);
        Assert.Equal($"FILE \"{GhName} (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     $"FILE \"{GhName} (Track 02){ext}\" {(wave ? "WAVE" : "BINARY")}\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n",
                     File.ReadAllText(Path.Combine(newDir, GhName + ".cue")));
        Assert.Equal(whBefore, Files(Path.Combine(root, "AetherOnlineGames", WhName)));        // the named disc untouched
        Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
        Assert.Equal(perGame, File.ReadAllBytes(Path.Combine(root, "aether", "PERGAME.INI")));
        Assert.Equal(save, File.ReadAllBytes(Path.Combine(root, "aether", "SAVES", "MK-81035", "GHEROES.BUP")));
        // ONLINE.IDX names the new folder, same match id, same title and display name
        string idx = File.ReadAllText(Path.Combine(root, "aether", OnlineIndex.Name));
        Assert.Equal(idxBefore.Replace("AetherOnlineGames/SBGH/", $"AetherOnlineGames/{GhName}/"), idx);
        Assert.Contains($"{Gh:X8} ", idx);
        Assert.Contains($"AetherOnlineGames/{GhName}/\tGUARDIAN HEROES", idx);
        // the card scan sees the disc at its new path, and the plan has nothing left
        Assert.Contains(CardEditSession.Load(root, Date).Rows, r => r.Path == $"AetherOnlineGames/{GhName}/{GhName}.cue");
        Assert.Empty(OnlineRename.Plan(root, Feed()));
    }

    [Fact]
    public void A_favorite_follows_the_renamed_disc()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        File.WriteAllText(Path.Combine(root, "aether", "FAVS.TXT"), "AetherOnlineGames/SBGH/SBGH SWITCHBOARD.cue\n");
        var load = CardEditSession.Load(root, Date);
        Assert.Contains(load.Rows, r => r.Favorite);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        CardEditSession.Apply(new CardFs(root), load, Date, null, CancellationToken.None, onlineGames: Feed());
        Assert.Equal($"AetherOnlineGames/{GhName}/{GhName}.cue\n", File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT")));
    }

    [Fact]
    public void Skipped_games_are_not_staged()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        Directory.CreateDirectory(Path.Combine(root, "AetherOnlineGames", GhName));
        var load = CardEditSession.Load(root, Date);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        Assert.Empty(load.OnlineRenames);
        Assert.False(CardEditSession.Moves(load));
    }

    [Fact]
    public void A_file_changed_during_the_move_fails_its_md5_and_everything_is_put_back()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        var games = Games(t);
        var load = CardEditSession.Load(root, Date);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        string box = Path.Combine(root, "AetherOnlineGames", "SBGH", "BOX.TGA");
        bool done = false;
        var fs = new CardFs(root)
        {
            BeforeRename = to =>
            {   // just before the folder move, BOX.TGA changes under it (a bad card); put back afterwards for the compare
                if (!done && to.EndsWith(GhName, StringComparison.Ordinal)) { done = true; File.AppendAllText(box, "x"); }
            },
        };
        var e = Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(fs, load, Date, null, CancellationToken.None, onlineGames: Feed()));
        Assert.Contains("BOX.TGA", e.Message);
        Assert.Contains("changed while it was moved", e.Message);
        File.WriteAllBytes(box, File.ReadAllBytes(box)[..^1]);
        Assert.Equal(games, Games(t));
        Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
    }

    [Fact]
    public void A_card_pulled_part_way_is_put_back_by_the_next_save_and_the_rename_runs_again()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES", wave: true);
        var (perGame, save) = SavesAndPerGame(root);
        var games = Games(t);
        var load = CardEditSession.Load(root, Date);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        // the card goes after two moves: every rename from then on fails, the undo's too, so the journal stays
        int moves = 0;
        var pulled = new CardFs(root) { BeforeRename = to => { if (!to.EndsWith(".tmp", StringComparison.Ordinal) && !to.EndsWith(".JNL", StringComparison.Ordinal) && ++moves > 2) throw new IOException("card pulled"); } };
        var e = Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(pulled, load, Date, null, CancellationToken.None, onlineGames: Feed()));
        Assert.Contains("card pulled", e.Message);
        Assert.True(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
        Assert.NotEqual(games, Games(t));

        var again = CardEditSession.Load(root, Date);
        Assert.NotNull(again.PendingRecovery);
        Assert.Contains(CardEditSession.Describe(again), d => d.Contains("cut off", StringComparison.Ordinal));
        // the half-moved disc is not offered (its cue names a Track 01 that is not there: no disc), and a rename staged
        // on top of the journal is refused until it is put back
        Assert.Empty(OnlineRename.Plan(root, Feed()));
        again.OnlineRenames.Add(new OnlineRenameItem("AetherOnlineGames/SBGH", "AetherOnlineGames/" + GhName, null));
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new CardFs(root), again, Date, null, CancellationToken.None, onlineGames: Feed()));
        again.OnlineRenames.Clear();
        CardEditSession.Apply(new CardFs(root), again, Date, null, CancellationToken.None, onlineGames: Feed());
        // every file back where it was, byte for byte; only the new .cue written before the journal is left, beside it
        string tmp = $"AetherOnlineGames/SBGH/{GhName}.cue.tmp";
        Assert.Equal(games, Games(t).Where(r => r.Path != tmp).ToList());
        Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
        Assert.Equal(perGame, File.ReadAllBytes(Path.Combine(root, "aether", "PERGAME.INI")));
        Assert.Equal(save, File.ReadAllBytes(Path.Combine(root, "aether", "SAVES", "MK-81035", "GHEROES.BUP")));

        // offered again, it runs to the end
        var third = CardEditSession.Load(root, Date);
        Assert.Null(third.PendingRecovery);
        OnlineRename.Stage(third, OnlineRename.Plan(root, Feed()));
        CardEditSession.Apply(new CardFs(root), third, Date, null, CancellationToken.None, onlineGames: Feed());
        Assert.True(File.Exists(Path.Combine(root, "AetherOnlineGames", GhName, GhName + " (Track 02).wav")));
        Assert.Empty(OnlineRename.Plan(root, Feed()));
    }

    // Review of the display-names work (2026-12-13): a card pulled at ANY move of a two-game rename. Guardian Heroes: every
    // name new (folder, tracks, cue). Winter Heat: its cue already under the new name, its folder and tracks not (the old
    // and new .cue share a name). At each cut, the half-moved card opens with every game still a favourite, still in
    // Recently played, still with its title and match override; the next save puts every file back byte for byte under its
    // ORIGINAL name, and FAVS.TXT, RECENT.TXT, USEREDIT.INI's [MATCH] and LIBRARY.IDX's title overrides are as they were.
    const string GhOld = "AetherOnlineGames/SBGH/SBGH SWITCHBOARD.cue", WhOld = "AetherOnlineGames/SBWH/" + WhName + ".cue";
    /// <summary>Winter Heat's card name (OnlineNames): WhName but for its case, so its old .cue is "the same name" on FAT.</summary>
    static readonly string WhNew = OnlineNames.For(Feed().Games[1]);

    static string TwoGameCard(TempCard t)
    {
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES", wave: true);
        string wh = Disc(root, "SBWH", "SBWH SWITCHBOARD", Wh, "WINTER HEAT 4P");
        File.Move(wh, Path.Combine(Path.GetDirectoryName(wh)!, WhName + ".cue"));
        var load = CardEditSession.Load(root, Date);
        foreach (var r in load.Rows)
        {
            bool gh = r.Path == GhOld;
            Assert.True(gh || r.Path == WhOld, r.Path);
            r.Favorite = true;
            r.TitleOverride = gh ? "My Heroes" : "My Heat";
            r.MatchOverride = gh ? "T-11111" : "T-22222";
        }
        CardEditSession.Apply(new CardFs(root), load, Date, null, CancellationToken.None, onlineGames: Feed());
        File.WriteAllText(Path.Combine(root, "aether", "RECENT.TXT"), $"{WhOld}\n{GhOld}\n");
        return root;
    }

    static Dictionary<string, string> TitleOverrides(string root) =>
        LibraryIndex.Read(File.ReadAllBytes(Path.Combine(root, "aether", "LIBRARY.IDX"))).Entries
                    .Where(e => e.TitleOverride != "").ToDictionary(e => e.Path, e => e.TitleOverride);

    static Dictionary<string, string> Matches(string root) =>
        MatchOverrides.Parse(File.ReadAllText(Path.Combine(root, "aether", "USEREDIT.INI")));

    [Fact]
    public void A_card_pulled_at_any_move_of_a_two_game_rename_keeps_every_file_and_every_favourite_recent_and_override()
    {
        int cuts = 0;
        for (int k = 1; ; k++)
        {
            using var t = new TempCard();
            string root = TwoGameCard(t);
            var games = Games(t);
            string favs = File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT"));
            string recent = File.ReadAllText(Path.Combine(root, "aether", "RECENT.TXT"));
            var titles = TitleOverrides(root);
            var matches = Matches(root);
            Assert.Equal(new Dictionary<string, string> { [GhOld] = "My Heroes", [WhOld] = "My Heat" }, titles);
            Assert.Equal(new Dictionary<string, string> { [GhOld] = "T-11111", [WhOld] = "T-22222" }, matches);
            Assert.Equal($"{GhOld}\n{WhOld}\n", favs);

            var load = CardEditSession.Load(root, Date);
            OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
            Assert.Equal(2, load.OnlineRenames.Count);
            // the card goes at the k-th move: that rename and every one after it fails (the undo's too), so the journal stays
            int n = 0;
            bool pulled = false;
            var fs = new CardFs(root)
            {
                BeforeRename = to =>
                {
                    if (!pulled && !to.StartsWith('/') && ++n >= k) pulled = true;
                    if (pulled) throw new IOException("card pulled");
                },
            };
            try { CardEditSession.Apply(fs, load, Date, null, CancellationToken.None, onlineGames: Feed()); }
            catch (ApplyStoppedException) { }
            if (!pulled) break;                                                   // k is past the last move: every cut is done
            cuts++;
            if (!File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)))
            {   // nothing had moved: the save was undone whole on the spot
                Assert.Equal(games, Games(t).Where(r => !r.Path.EndsWith(".cue.tmp", StringComparison.Ordinal)).ToList());
                Assert.Equal(favs, File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT")));
                continue;
            }

            // the half-moved card: each game still seen, each row a favourite with its overrides
            var again = CardEditSession.Load(root, Date);
            Assert.NotNull(again.PendingRecovery);
            Assert.Contains(again.Rows, r => r.Path.Contains("SBGH", StringComparison.Ordinal) || r.Path.Contains(GhName, StringComparison.Ordinal));
            Assert.Contains(again.Rows, r => r.Path.Contains("SBWH", StringComparison.Ordinal) || r.Path.Contains(WhNew + "/", StringComparison.Ordinal));
            foreach (var r in again.Rows)
            {
                bool gh = r.Path.Contains("SBGH", StringComparison.Ordinal) || r.Path.Contains(GhName, StringComparison.Ordinal);
                Assert.True(r.Favorite, $"cut {k}: {r.Path} lost its favourite");
                Assert.Equal(gh ? "My Heroes" : "My Heat", r.TitleOverride);
                Assert.Equal(gh ? "T-11111" : "T-22222", r.MatchOverride);
            }
            // no rename is offered while it is put back
            Assert.Empty(OnlineRename.Plan(root, Feed()));

            CardEditSession.Apply(new CardFs(root), again, Date, null, CancellationToken.None, onlineGames: Feed());
            Assert.False(File.Exists(Path.Combine(root, DiscSetOrganizer.Journal)));
            Assert.Equal(games, Games(t).Where(r => !r.Path.EndsWith(".cue.tmp", StringComparison.Ordinal)).ToList());
            // every favourite kept (a save writes FAVS.TXT in the card scan's order, as every save does)
            Assert.Equal(favs.Split('\n').Order(), File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT")).Split('\n').Order());
            Assert.Equal(recent, File.ReadAllText(Path.Combine(root, "aether", "RECENT.TXT")));
            Assert.Equal(titles, TitleOverrides(root));
            Assert.Equal(matches, Matches(root));
        }
        Assert.True(cuts >= 10, $"only {cuts} cut points");
    }

    [Fact]
    public void The_two_game_rename_runs_to_the_end_with_every_favourite_recent_and_override_following()
    {
        using var t = new TempCard();
        string root = TwoGameCard(t);
        var load = CardEditSession.Load(root, Date);
        OnlineRename.Stage(load, OnlineRename.Plan(root, Feed()));
        Assert.Empty(PreSaveChecks.Run(root, load, null, long.MaxValue));      // no file the moves make reads as one in use
        CardEditSession.Apply(new CardFs(root), load, Date, null, CancellationToken.None, onlineGames: Feed());
        string gh = $"AetherOnlineGames/{GhName}/{GhName}.cue", wh = $"AetherOnlineGames/{WhNew}/{WhNew}.cue";
        Assert.Equal($"{gh}\n{wh}\n", File.ReadAllText(Path.Combine(root, "aether", "FAVS.TXT")));
        Assert.Equal($"{wh}\n{gh}\n", File.ReadAllText(Path.Combine(root, "aether", "RECENT.TXT")));
        Assert.Equal(new Dictionary<string, string> { [gh] = "My Heroes", [wh] = "My Heat" }, TitleOverrides(root));
        Assert.Equal(new Dictionary<string, string> { [gh] = "T-11111", [wh] = "T-22222" }, Matches(root));
        // Winter Heat's old cue (same name as the new one) kept as .bak, its new cue naming the renamed tracks
        string dir = Path.Combine(root, "AetherOnlineGames", WhNew);
        Assert.True(File.Exists(Path.Combine(dir, WhName + ".cue.bak")));
        Assert.Contains($"FILE \"{WhNew} (Track 01).bin\"", File.ReadAllText(Path.Combine(dir, WhNew + ".cue")), StringComparison.Ordinal);
        Assert.Empty(OnlineRename.Plan(root, Feed()));
    }

    [Fact]
    public void A_folder_only_rename_moves_the_folder_and_sets_no_cue_aside()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", GhName, Gh, "GUARDIAN HEROES");
        // an earlier rename's .bak in the folder does not stop it either
        File.WriteAllText(Path.Combine(root, "AetherOnlineGames", "SBGH", GhName + ".cue.bak"), "old");
        var before = Files(Path.Combine(root, "AetherOnlineGames", "SBGH"));
        var load = CardEditSession.Load(root, Date);
        var item = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Null(item.Skip);
        OnlineRename.Stage(load, [item]);
        CardEditSession.Apply(new CardFs(root), load, Date, null, CancellationToken.None, onlineGames: Feed());
        Assert.Equal(before, Files(Path.Combine(root, "AetherOnlineGames", GhName)));       // the same files, no second .bak
    }

    [Fact]
    public void A_disc_loose_in_AetherOnlineGames_is_skipped_with_its_reason()
    {
        using var t = new TempCard();
        string root = NewCard(t);
        Disc(root, "SBGH", "SBGH SWITCHBOARD", Gh, "GUARDIAN HEROES");
        string loose = Path.Combine(root, "AetherOnlineGames");
        foreach (var f in Directory.GetFiles(Path.Combine(loose, "SBGH"))) File.Move(f, Path.Combine(loose, Path.GetFileName(f)));
        Directory.Delete(Path.Combine(loose, "SBGH"));
        var i = Assert.Single(OnlineRename.Plan(root, Feed()));
        Assert.Equal("AetherOnlineGames/.", i.OldFolder);
        Assert.Equal("its disc is not in a folder of its own (it sits loose in AetherOnlineGames)", i.Skip);
    }
}
