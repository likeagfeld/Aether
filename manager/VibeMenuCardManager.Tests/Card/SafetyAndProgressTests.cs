// Aether Card Manager, GPL-3.0-or-later.
// Card Manager safety and polish: the install's pre-checks (free space with a margin, files open elsewhere, a message
// saying what to do) before Prepare/Update write anything; detailed progress (steps, files done of total, the current
// file, an ETA only when measurable, Cancel only where safe) for Save changes, the install and the PC backup; and the
// disc info read (IP.BIN, .cue tracks, sizes, the database entry). Temp folders only.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Tests.Install;

namespace VibeMenuCardManager.Tests.Card;

[Collection("CardBackup (static RootOverrideForTests)")]
public class SafetyAndProgressTests
{
    [Fact]
    public void The_install_precheck_refuses_a_full_card_and_an_open_file_and_says_what_to_do()
    {
        var (t, src, target) = InstallCheck.Realize("replace");
        using (t)
        {
            Assert.Empty(Installer.PreCheck(target, src, long.MaxValue));
            var full = Installer.PreCheck(target, src, 1000);
            Assert.Contains(full, p => p.Contains("Not enough free space", StringComparison.Ordinal) && p.Contains("Make room", StringComparison.Ordinal));
            File.WriteAllBytes(Path.Combine(target, "autoboot.iso"), [1, 2, 3]);
            using (File.Open(Path.Combine(target, "autoboot.iso"), FileMode.Open, FileAccess.Read, FileShare.Read))
                Assert.Contains(Installer.PreCheck(target, src, long.MaxValue), p => p.Contains("/autoboot.iso is open in another program: close it", StringComparison.Ordinal));
        }
    }

    [Fact]
    public void Prepare_writes_nothing_on_a_card_without_room()
    {
        var t = new TempCard();
        using (t)
        {
            t.Realize(System.Text.Json.JsonDocument.Parse(File.ReadAllText(BuildCheck.Case("card.json"))).RootElement);
            string card = Path.Combine(t.Dir, "card"), release = ReleaseFixture.Make(Path.Combine(t.Dir, "release"));
            var before = t.Manifest().Where(r => r.Path.StartsWith("card/", StringComparison.Ordinal)).ToList();
            var log = new List<WorkProgress>();
            var e = Assert.Throws<InstallException>(() => CardPipeline.Run(card, new PipelineOptions(release), 20261127, null,
                meter: new ProgressMeter(log.Add), freeSpace: _ => 10_000));
            Assert.StartsWith("Nothing was written. Not enough free space", e.Message);
            Assert.Equal(before, t.Manifest().Where(r => r.Path.StartsWith("card/", StringComparison.Ordinal)).ToList());
            Assert.Contains(log, p => p.Step.StartsWith("Checking free space", StringComparison.Ordinal));
            // a cancel during staging replaces nothing either
            var cts = new CancellationTokenSource();
            var log2 = new List<WorkProgress>();
            var meter = new ProgressMeter(p => { log2.Add(p); if (p.Step == "Copying Aether to the card" && p.Done == 2) cts.Cancel(); });
            var c = Assert.Throws<InstallException>(() => CardPipeline.Run(card, new PipelineOptions(release), 20261127, null, meter: meter, cancel: cts.Token));
            Assert.Contains("cancelled", c.Message);
            Assert.False(File.Exists(Path.Combine(card, "autoboot.iso")));
            Assert.Empty(Directory.EnumerateFiles(card, "*" + Installer.StageSuffix, SearchOption.AllDirectories));
            // and a full run: the copies count up, the renames cannot be cancelled
            var log3 = new List<WorkProgress>();
            CardPipeline.Run(card, new PipelineOptions(release), 20261127, null, meter: new ProgressMeter(log3.Add));
            var copy = log3.Where(p => p.Step == "Copying Aether to the card").ToList();
            Assert.True(copy[^1].Done == copy[^1].Total && copy[^1].Total > 3);
            Assert.Contains(copy, p => p.Current == "autoboot.iso");
            Assert.All(log3.Where(p => p.Step == "Putting the new files in place"), p => Assert.False(p.CanCancel));
            Assert.All(copy, p => Assert.True(p.CanCancel));
        }
    }

    [Fact]
    public void The_eta_is_only_given_when_measurable_and_the_text_reads_plainly()
    {
        var log = new List<WorkProgress>();
        var m = new ProgressMeter(log.Add);
        m.Step("Copying", 4);
        m.Done("a");
        m.Done("b");                                                       // under a second: no ETA
        Assert.All(log, p => Assert.Null(p.Eta));
        Assert.Equal("Copying · 2 of 4 · b", log[^1].Text);
        Assert.Equal("Copying · 3 of 4 · c · about 5 s left", new WorkProgress("Copying", 3, 4, "c", true, TimeSpan.FromSeconds(4.2)).Text);
        Assert.Equal("Rebuilding", new WorkProgress("Rebuilding", 0, 0, "", true, null).Text);
    }

    [Fact]
    public void Save_changes_and_the_backup_report_their_steps()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261127));
        File.WriteAllText(Path.Combine(card.Dir, "aether", "FAVS.TXT"), "");
        File.WriteAllText(Path.Combine(card.Dir, "aether", "PERGAME.INI"), "");
        var load = CardEditSession.Load(card.Dir, 20261127);
        var log = new List<WorkProgress>();
        CardEditSession.Apply(new Core.Saves.CardFs(card.Dir), load, 20261127, null, CancellationToken.None, meter: new ProgressMeter(log.Add));
        Assert.Contains(log, p => p.Step == "Writing covers and settings" && p.Current == "aether/FAVS.TXT");
        Assert.Contains(log, p => p.Step.StartsWith("Rebuilding", StringComparison.Ordinal));

        var blog = new List<WorkProgress>();
        string? old = CardBackup.RootOverrideForTests;
        try
        {
            CardBackup.RootOverrideForTests = backups.Dir;
            CardBackup.Snapshot(card.Dir, CardTarget.Inspect(card.Dir), DateTime.UtcNow, new ProgressMeter(blog.Add));
        }
        finally { CardBackup.RootOverrideForTests = old; }
        var files = blog.Where(p => p.Total > 0).ToList();
        Assert.Equal(files[^1].Total, files[^1].Done);
        Assert.Contains(files, p => p.Current == "/aether/FAVS.TXT");
    }

    [Fact]
    public void Disc_info_reads_the_header_the_tracks_their_sizes_and_the_database_entry()
    {
        using var card = new TempCard();
        string dir = Path.Combine(card.Dir, "Game");
        Directory.CreateDirectory(dir);
        var head = Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-1", ["area"] = "JU", ["title"] = "THE GAME", ["device"] = "CD-2/3", ["version"] = "V1.001", ["peripherals"] = "JA" });
        File.WriteAllBytes(Path.Combine(dir, "game (Track 1).bin"), [.. head, .. new byte[2352 * 10 - head.Length]]);
        File.WriteAllBytes(Path.Combine(dir, "game (Track 2).bin"), new byte[2352 * 200]);
        File.WriteAllText(Path.Combine(dir, "game.cue"),
            "FILE \"game (Track 1).bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n" +
            "FILE \"game (Track 2).bin\" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:02:00\n");
        var db = GamesDb.Read(GamesDb.Write([new GameRecord { Key = "T-1", TitleEn = "The Game", LoaderHint = 1, CompatFlags = 0x22, CompatNote = "Use pad 1" }],
                                            [], new Dictionary<string, string>(), 20261127));
        var d = DiscInfo.Read(card.Dir, "Game/game.cue", db, "T-1");
        Assert.Equal(("T-1", "THE GAME", 2, 3), (d.Sid!.Product.Trim(), d.Sid.Title.Trim(), d.Disc, d.Total));
        Assert.Equal([(1, "MODE1/2352", (long?)(2352 * 10)), (2, "AUDIO", (long?)(2352 * 50))],
                     d.Tracks.Select(t => (t.Number, t.Mode, t.Size)));
        Assert.Equal(3, d.Files.Count);
        Assert.Equal("Needs JHL (CWX is known to fail)", d.LoaderHint);
        Assert.Equal(["Needs the standard Control Pad", "The in-game reset is known bad", "Use pad 1"], d.Compat);
        // one file, two tracks: the first's size runs to the second's start
        var one = DiscInfo.Tracks("FILE \"a.bin\" BINARY\nTRACK 01 MODE1/2352\nINDEX 01 00:00:00\nTRACK 02 AUDIO\nINDEX 01 00:00:10\n", _ => 2352L * 30);
        Assert.Equal([(long?)(2352 * 10), (long?)(2352 * 20)], one.Select(x => x.Size));
        var rows = VibeMenuCardManager.UI.DiscInfoWindow.RowsFor(d, "The Game");
        Assert.Contains(("Database", "Loader hint", "Needs JHL (CWX is known to fail)"), rows);
        Assert.Contains(rows, r => r.Item1 == "Tracks (.cue)" && r.Item3.StartsWith("AUDIO", StringComparison.Ordinal));
    }
}
