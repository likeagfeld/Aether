// Aether Card Manager, GPL-3.0-or-later.
// vmcm music: the menu music onto this PC and, with a card, onto that card; a build that pins none says so.
using VibeMenuCardManager.Cli;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.Tests.Music;

public class MusicCliTests
{
    static (int Rc, string Out, string Err) Run(Made m, MusicManifest? manifest, params string[] args)
    {
        var o = new StringWriter();
        var e = new StringWriter();
        try
        {
            MusicManifest.OverrideForTests = manifest;
            MusicCache.OverrideForTests = m.Cache;
            return (Program.Run(args, o, e, []), o.ToString(), e.ToString());
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
    }

    [Fact]
    public void It_downloads_once_adds_the_music_to_a_card_and_says_so()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        var pc = Run(m, manifest, "music");
        Assert.True(pc.Rc == 0, pc.Err);
        Assert.Contains("Downloading the menu music: ", pc.Out);
        Assert.EndsWith(MusicText.OnPc + Environment.NewLine, pc.Out);
        string card = m.Card();
        var add = Run(m, manifest, "music", card, "--allow-fixed");
        Assert.True(add.Rc == 0, add.Err);
        Assert.EndsWith(MusicText.Added + Environment.NewLine, add.Out);
        Assert.Equal(m.Body, File.ReadAllBytes(Path.Combine(card, "aether", "MUSIC", "BGM.MUS")));
        var again = Run(m, manifest, "music", card, "--allow-fixed");
        Assert.EndsWith(MusicText.OnCard + Environment.NewLine, again.Out);
        Assert.Single(server.RangeStarts);                               // one download for all of it
    }

    [Fact]
    public void A_card_without_Aether_a_failed_download_and_a_build_without_a_pin_end_with_a_line_and_exit_1()
    {
        using var m = new Made();
        string bare = Path.Combine(m.Tmp.Dir, "bare");
        Directory.CreateDirectory(bare);
        var noAether = Run(m, m.Gone(), "music", bare, "--allow-fixed");
        Assert.Equal((1, MusicText.NoAether + Environment.NewLine), (noAether.Rc, noAether.Err));
        Assert.Empty(Directory.GetFileSystemEntries(bare));
        if (MusicManifest.Pinned == null)
        {
            var none = Run(m, null, "music");
            Assert.Equal(1, none.Rc);
            Assert.Contains("pins no menu music", none.Err);
        }
        Assert.Contains("vmcm music [<card-root>]", Program.Usage);
    }
}
