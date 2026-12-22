// Aether Card Manager, GPL-3.0-or-later.
// vmcm make-online <image|folder> --out <folder> [--single-bin] [--game <disc|title>] [--dry-run]: the CLI form of "Make
// a disc for another drive or for burning", for players without the Card Manager. The games list and the patch from a
// fake feed (LiteFixture); the real CLI loads R11's live feed, the kept copy when offline.
using VibeMenuCardManager.Cli;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class MakeOnlineCliTests
{
    const string Name = LiteImage.Name;

    static (int Rc, string Out, string Err) Run(LiteImage? s, Update.FakeHttp? http, params string[] a) => Run(s, http, null, a);

    static (int Rc, string Out, string Err) Run(LiteImage? s, Update.FakeHttp? http, LiteCovers? covers, string[] a)
    {
        var o = new StringWriter();
        var e = new StringWriter();
        int rc = Program.MakeOnlineVerb(a, o, e, s?.List, http, covers);
        return (rc, o.ToString(), e.ToString());
    }

    [Theory]
    [InlineData(new[] { "make-online", "x.cue", "--out", "o" }, "x.cue", "o", false, null, false)]
    [InlineData(new[] { "make-online", "--out", "o", "imgs", "--single-bin", "--game", "SBBOMB", "--dry-run" }, "imgs", "o", true, "SBBOMB", true)]
    [InlineData(new[] { "make-online", "x.cue", "--game", "Saturn Bomberman", "--out", "o" }, "x.cue", "o", false, "Saturn Bomberman", false)]
    public void The_arguments_read_in_any_order(string[] a, string source, string output, bool single, string? game, bool dry)
    {
        var p = Program.MakeOnlineArgs.Parse(a);
        Assert.NotNull(p);
        Assert.Equal((source, output, single, game, dry), (p!.Source, p.Out, p.SingleBin, p.Game, p.DryRun));
    }

    [Theory]
    [InlineData("make-online x.cue")]                         // no --out
    [InlineData("make-online --out o")]                       // no image
    [InlineData("make-online x.cue y.cue --out o")]           // two images
    [InlineData("make-online x.cue --out")]                   // --out with no folder
    [InlineData("make-online x.cue --out o --bogus")]
    public void Bad_arguments_print_the_usage_and_exit_2(string line)
    {
        var a = line.Split(' ');
        Assert.Null(Program.MakeOnlineArgs.Parse(a));
        var (rc, _, e) = Run(null, null, a);
        Assert.Equal(2, rc);
        Assert.Contains("vmcm make-online <image.cue|.iso|.ccd|folder> --out <folder>", e);
    }

    [Fact]
    public void The_usage_names_the_verb() => Assert.Contains("make-online", Program.Usage);

    [Fact]
    public void A_dry_run_says_what_it_would_make_and_writes_and_downloads_nothing()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string outDir = Path.Combine(t.Dir, "out");
        var http = s.Serve();
        var (rc, o, e) = Run(s, http, "make-online", s.Cue, "--out", outDir, "--dry-run");
        Assert.True(rc == 0, e);
        Assert.Contains($"Would make {Name} in {Path.Combine(outDir, Name)}", o);
        Assert.Empty(http.Asked);
        Assert.False(Directory.Exists(outDir));
    }

    [Fact]
    public void An_image_is_made_into_a_disc_folder_and_its_track_01_md5_printed()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string outDir = Path.Combine(t.Dir, "out");
        var (rc, o, e) = Run(s, s.Serve(), "make-online", s.Cue, "--out", outDir);
        Assert.True(rc == 0, e);
        string dir = Path.Combine(outDir, Name);
        Assert.Contains($"Made {Name}: {Path.Combine(dir, Name + ".cue")}", o);
        Assert.Contains($"Track 01 read back: md5 {s.Game.TargetMd5}, the games list's.", o);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(Path.Combine(dir, Name + " (Track 01).bin"))));
    }

    // 2026-12-21: a Burning Rangers disc whose Track 01 was cb46991c (its cover in COVER.BIN) was announced as 81f3ab63,
    // the feed's text and not the file's md5, so a good disc read as a broken one.
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void The_md5_printed_is_the_written_files_and_a_cover_is_named_as_the_one_difference(bool singleBin)
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), cover: true);
        string outDir = Path.Combine(t.Dir, "out");
        var (covers, pack) = LiteCoverTests.Covers();
        using (pack)
        {
            string[] a = ["make-online", s.Cue, "--out", outDir];
            var (rc, o, e) = Run(s, s.Serve(), covers, singleBin ? [.. a, "--single-bin"] : a);
            Assert.True(rc == 0, e);
            string bin = Path.Combine(outDir, Name, singleBin ? Name + ".bin" : Name + " (Track 01).bin");
            string written = LiteImage.Md5(File.ReadAllBytes(bin)[..s.Target.Length]);
            Assert.NotEqual(s.Game.TargetMd5, written);
            Assert.Contains($"Track 01 read back: md5 {written}. It holds the game's cover; without it the md5 is {s.Game.TargetMd5}, the games list's.", o);
        }
    }

    [Fact]
    public void A_folder_and_single_bin_make_one_bin_for_the_game_named()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), merged: true);
        string outDir = Path.Combine(t.Dir, "out");
        var (rc, _, e) = Run(s, s.Serve(), "make-online", Path.Combine(t.Dir, "images"), "--out", outDir, "--single-bin", "--game", "sbbomb");
        Assert.True(rc == 0, e);
        Assert.Equal([Name + ".bin", Name + ".cue"], Directory.GetFiles(Path.Combine(outDir, Name)).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
    }

    [Fact]
    public void An_image_no_listed_game_is_made_from_says_why_and_writes_nothing()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string t1 = Path.Combine(s.Dir, "Saturn Bomberman (USA) (1S) (Track 01).bin");
        var b = File.ReadAllBytes(t1);
        b[5000] ^= 1;
        File.WriteAllBytes(t1, b);
        string outDir = Path.Combine(t.Dir, "out");
        var (rc, _, e) = Run(s, s.Serve(), "make-online", s.Cue, "--out", outDir);
        Assert.Equal(1, rc);
        Assert.Contains("Not a clean retail dump", e);
        Assert.False(Directory.Exists(outDir));
    }

    [Fact]
    public void A_game_not_on_the_list_is_refused_naming_the_games_that_are()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var (rc, _, e) = Run(s, s.Serve(), "make-online", s.Cue, "--out", Path.Combine(t.Dir, "out"), "--game", "Daytona");
        Assert.Equal(1, rc);
        Assert.Contains("No game on the Aether Online list is called Daytona", e);
        Assert.Contains("SBBOMB (Saturn Bomberman (Aether))", e);
    }

    [Fact]
    public void A_game_that_does_not_play_from_a_plain_disc_yet_is_not_made()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var notLite = s with { List = new OnlineGames { Games = [s.Game with { Lite = false }], Origin = "test" } };
        string outDir = Path.Combine(t.Dir, "out");
        var (rc, _, e) = Run(notLite, s.Serve(), "make-online", s.Cue, "--out", outDir);
        Assert.Equal(1, rc);
        Assert.Contains("does not play from a plain disc yet", e);
        Assert.False(Directory.Exists(outDir));
    }

    // ----- vmcm lite-updates <folder> [--apply --image <image|folder>] -----

    static (int Rc, string Out, string Err) Updates(LiteImage s, Update.FakeHttp http, params string[] a)
    {
        var o = new StringWriter();
        var e = new StringWriter();
        return (Program.LiteUpdatesVerb(a, o, e, s.List, http), o.ToString(), e.ToString());
    }

    static string OldDisc(LiteImage s, string folder)
    {
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!));
        var made = OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), found, folder).GetAwaiter().GetResult();
        string t1 = Path.Combine(made.Folder, Name + " (Track 01).bin");
        var b = File.ReadAllBytes(t1);
        b[^5] ^= 1;
        File.WriteAllBytes(t1, b);
        return made.Folder;
    }

    [Fact]
    public void Lite_updates_lists_each_disc_and_changes_nothing_without_apply()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string folder = Path.Combine(t.Dir, "Burned"), disc = OldDisc(s, folder);
        var before = File.ReadAllBytes(Path.Combine(disc, Name + " (Track 01).bin"));
        var (rc, o, e) = Updates(s, s.Serve(), "lite-updates", folder);
        Assert.True(rc == 0, e);
        Assert.Contains($"{disc}: Update available: {s.Game.Version} - {s.Game.Changes}", o);
        Assert.Equal(before, File.ReadAllBytes(Path.Combine(disc, Name + " (Track 01).bin")));
    }

    [Fact]
    public void Lite_updates_apply_remakes_the_disc_from_the_image_given()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string folder = Path.Combine(t.Dir, "Burned"), disc = OldDisc(s, folder);
        var (rc, o, e) = Updates(s, s.Serve(), "lite-updates", folder, "--apply", "--image", s.Cue);
        Assert.True(rc == 0, e);
        Assert.Contains($"Updated {disc}", o);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(Path.Combine(disc, Name + " (Track 01).bin"))));
        var (rc2, o2, _) = Updates(s, s.Serve(), "lite-updates", folder);
        Assert.Equal(0, rc2);
        Assert.Contains($"{disc}: up to date ({s.Game.Version})", o2);
    }

    [Theory]
    [InlineData("lite-updates")]
    [InlineData("lite-updates f --apply")]
    [InlineData("lite-updates f --image x.cue")]
    public void Lite_updates_bad_arguments_print_the_usage(string line)
    {
        var o = new StringWriter();
        var e = new StringWriter();
        Assert.Equal(2, Program.LiteUpdatesVerb(line.Split(' '), o, e, null, null));
        Assert.Contains("vmcm lite-updates <folder> [--apply --image <image|folder>]", e.ToString());
        Assert.Contains("lite-updates", Program.Usage);
    }
}
