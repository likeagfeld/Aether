// Aether Card Manager, GPL-3.0-or-later.
// Disc image conversion (DiscConvert): CloneCD to CUE/BIN here, CHD through a chdman stand-in (a script, never the
// real tool), the closed formats named, never over a file, and part-made files removed on a failure. Temp folders.
using System.Text;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Tests.Disc;

public class DiscConvertTests
{
    const string Ccd = "[CloneCD]\r\nVersion=3\r\n[Disc]\r\nTocEntries=5\r\nSessions=1\r\n[TRACK 1]\r\nMODE=1\r\nINDEX 1=0\r\n[TRACK 2]\r\nMODE=0\r\nINDEX 0=1000\r\nINDEX 1=1150\r\n";

    [Fact]
    public void A_clonecd_image_becomes_a_cue_and_bin_byte_for_byte_and_never_over_a_file()
    {
        using var t = new TempCard();
        string src = Path.Combine(t.Dir, "src"), outd = Path.Combine(t.Dir, "out");
        Directory.CreateDirectory(src);
        File.WriteAllText(Path.Combine(src, "Game.ccd"), Ccd);
        var img = TempCard.DataBytes(7, 2352 * 1200);
        File.WriteAllBytes(Path.Combine(src, "Game.img"), img);
        var r = DiscConvert.Convert(Path.Combine(src, "Game.ccd"), outd, null);
        Assert.True(r.Ok, r.Message);
        Assert.Equal(img, File.ReadAllBytes(Path.Combine(outd, "Game.bin")));
        Assert.Equal("FILE \"Game.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:13:25\r\n    INDEX 01 00:15:25\r\n",
                     File.ReadAllText(Path.Combine(outd, "Game.cue")));
        Assert.True(File.Exists(Path.Combine(src, "Game.img")));                       // the original stays
        var again = DiscConvert.Convert(Path.Combine(src, "Game.ccd"), outd, null);
        Assert.False(again.Ok);
        Assert.Contains("nothing is ever written over", again.Message);
        Assert.Equal(img, File.ReadAllBytes(Path.Combine(outd, "Game.bin")));
        // a two-session disc is refused, with nothing left behind
        File.WriteAllText(Path.Combine(src, "Two.ccd"), Ccd.Replace("Sessions=1", "Sessions=2"));
        File.WriteAllBytes(Path.Combine(src, "Two.img"), new byte[2352]);
        var two = DiscConvert.Convert(Path.Combine(src, "Two.ccd"), outd, null);
        Assert.Contains("2 sessions", two.Message);
        Assert.False(File.Exists(Path.Combine(outd, "Two.cue")));
    }

    [Fact]
    public void Closed_formats_and_a_chd_without_chdman_are_reported_and_left_alone()
    {
        using var t = new TempCard();
        foreach (var n in new[] { "a.cdi", "b.mds", "c.chd" }) File.WriteAllBytes(Path.Combine(t.Dir, n), [1]);
        Assert.Contains("CDI2NERO", DiscConvert.Convert(Path.Combine(t.Dir, "a.cdi"), Path.Combine(t.Dir, "o"), null).Message);
        Assert.Contains("closed format", DiscConvert.Convert(Path.Combine(t.Dir, "b.mds"), Path.Combine(t.Dir, "o"), null).Message);
        Assert.Contains("needs chdman", DiscConvert.Convert(Path.Combine(t.Dir, "c.chd"), Path.Combine(t.Dir, "o"), null).Message);
        Assert.Null(DiscConvert.FindChdman(null, pathVar: t.Dir));
    }

    [SkippableFact]
    public void A_chd_goes_through_chdman_and_a_failed_run_leaves_nothing()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the chdman stand-in is a .cmd script");
        using var t = new TempCard();
        string chd = Path.Combine(t.Dir, "Game.chd"), outd = Path.Combine(t.Dir, "out");
        File.WriteAllBytes(chd, [1]);
        string ok = Path.Combine(t.Dir, "chdman-ok.cmd"), bad = Path.Combine(t.Dir, "chdman-bad.cmd");
        // extractcd -i <in> -o <cue> -ob <bin> -f: %5 the cue, %7 the bin, %8 the -f for the two files claimed first
        File.WriteAllText(ok, "@echo off\r\nif not \"%8\"==\"-f\" exit /b 9\r\necho cue> %5\r\necho bin> %7\r\necho Extracting, 50.0%% complete 1>&2\r\necho Extracting, 100.0%% complete 1>&2\r\nexit /b 0\r\n");
        File.WriteAllText(bad, "@echo off\r\necho half> %7\r\necho Error: bad CHD 1>&2\r\nexit /b 1\r\n");
        var log = new List<Core.Card.WorkProgress>();
        var r = DiscConvert.Convert(chd, outd, ok, new Core.Card.ProgressMeter(log.Add));
        Assert.True(r.Ok, r.Message);
        Assert.True(File.Exists(Path.Combine(outd, "Game.cue")) && File.Exists(Path.Combine(outd, "Game.bin")));
        Assert.Contains(log, p => p.Done == 100);
        File.Move(chd, Path.Combine(t.Dir, "Other.chd"));
        var f = DiscConvert.Convert(Path.Combine(t.Dir, "Other.chd"), outd, bad);
        Assert.False(f.Ok);
        Assert.Contains("bad CHD", f.Message);
        Assert.False(File.Exists(Path.Combine(outd, "Other.bin")));
    }
}
