// Aether Card Manager, GPL-3.0-or-later.
// The menu music on a card: at /aether/MUSIC/BGM.MUS, byte for byte where the installer has always put it; through the
// installer's own transaction at a card preparation (and not copied again when the card has it); alone through the same
// stage / commit / undo steps; a cancel, a full card or a failed rename leaves the card as it was.
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Music;

public class MusicCardTests
{
    static List<string> Under(string dir) =>
        [.. Directory.EnumerateFileSystemEntries(dir, "*", SearchOption.AllDirectories).Select(p => Path.GetRelativePath(dir, p).Replace('\\', '/')).Order(StringComparer.Ordinal)];

    [Fact]
    public void The_card_path_is_the_menus_and_the_installers()
    {
        Assert.Equal("aether/MUSIC/BGM.MUS", MusicManifest.CardPath);
        Assert.Contains("#define OM_PATH_MUSIC     \"/" + MusicManifest.CardPath + "\"", File.ReadAllText(Repo.P("menu/app/audio.h")));
        Assert.Contains("(\"" + MusicManifest.CardPath + "\", src.Music)", File.ReadAllText(Repo.P("manager/VibeMenuCardManager.Core/Install/Installer.cs")));
        Assert.Contains("\"" + MusicManifest.CardPath + "\"", File.ReadAllText(Repo.P("tools/omsat/install.py")));
    }

    [Fact]
    public void The_music_alone_goes_onto_a_card_at_the_menus_path()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached();
        var warnings = MusicCard.Add(card, src, m.File, m.Cache, VolumeResolver.Resolve(card).Identity);
        Assert.Empty(warnings);
        Assert.Equal(["aether", "aether/MUSIC", "aether/MUSIC/BGM.MUS"], Under(card));       // the exact names, nothing transient left
        Assert.Equal(m.Body, File.ReadAllBytes(Path.Combine(card, "aether", "MUSIC", "BGM.MUS")));
        Assert.True(m.Cache.KnownOnCard(MusicCard.FileOn(card), m.File));
        Assert.True(MusicCard.Has(card, m.File, m.Cache));
    }

    [Fact]
    public void An_older_music_file_on_the_card_is_replaced_whole()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached(), on = MusicCard.FileOn(card);
        Directory.CreateDirectory(Path.GetDirectoryName(on)!);
        File.WriteAllText(on, "an older mix");
        Assert.False(MusicCard.Has(card, m.File, m.Cache));
        MusicCard.Add(card, src, m.File, m.Cache);
        Assert.Equal(m.Body, File.ReadAllBytes(on));
        Assert.Equal(["aether", "aether/MUSIC", "aether/MUSIC/BGM.MUS"], Under(card));
    }

    [Fact]
    public void A_cancel_during_the_copy_leaves_no_half_file_on_the_card()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached(), on = MusicCard.FileOn(card);
        using var cts = new CancellationTokenSource();
        var pieces = new List<long>();
        var w = new MusicCard { Cancel = cts.Token, BeforePiece = at => { pieces.Add(at); if (at >= 1 << 20) cts.Cancel(); } };
        var e = Assert.Throws<MusicException>(() => w.Run(card, src, m.File, m.Cache));
        Assert.Equal(MusicText.CardCancelled, e.Message);
        Assert.Equal([0L, 1L << 20], pieces);                                                // it stops at once, not after the whole copy
        Assert.Equal(["aether"], Under(card));                                               // no MUSIC folder, no .omsat-new

        Directory.CreateDirectory(Path.GetDirectoryName(on)!);                               // and with music there before: it stays
        File.WriteAllText(on, "an older mix");
        using var cts2 = new CancellationTokenSource();
        var w2 = new MusicCard { Cancel = cts2.Token, BeforePiece = at => { if (at >= 1 << 20) cts2.Cancel(); } };
        Assert.Throws<MusicException>(() => w2.Run(card, src, m.File, m.Cache));
        Assert.Equal("an older mix", File.ReadAllText(on));
        Assert.Equal(["aether", "aether/MUSIC", "aether/MUSIC/BGM.MUS"], Under(card));
    }

    [Fact]
    public void A_card_without_room_is_refused_before_anything_is_written()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached();
        var e = Assert.Throws<MusicException>(() => MusicCard.Add(card, src, m.File, m.Cache, free: _ => 2_000_000));
        Assert.Equal(MusicText.NotAdded(MusicText.NoRoomOnCard(m.File.Size + 1_000_000, 2_000_000)), e.Message);
        Assert.Equal(["aether"], Under(card));
    }

    [Fact]
    public void A_card_that_fills_up_during_the_copy_is_left_as_it_was()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached();
        var w = new MusicCard { BeforePiece = at => { if (at >= 2 << 20) throw new IOException("There is not enough space on the disk."); } };
        var e = Assert.Throws<MusicException>(() => w.Run(card, src, m.File, m.Cache));
        Assert.Equal(MusicText.NotAdded("There is not enough space on the disk."), e.Message);
        Assert.Equal(["aether"], Under(card));
    }

    [Fact]
    public void A_rename_that_fails_puts_the_cards_own_music_back()
    {
        using var m = new Made();
        string card = m.Card(), src = m.Cached(), on = MusicCard.FileOn(card);
        Directory.CreateDirectory(Path.GetDirectoryName(on)!);
        File.WriteAllText(on, "an older mix");
        int n = 0;
        var w = new MusicCard { BeforeRename = (_, _) => { if (++n == 2) throw new IOException("the card was pulled"); } };
        var e = Assert.Throws<MusicException>(() => w.Run(card, src, m.File, m.Cache));
        Assert.Equal(MusicText.NotAdded("the card was pulled"), e.Message);
        Assert.Equal(3, n);                                                                  // aside, in (failed), back
        Assert.Equal("an older mix", File.ReadAllText(on));
        Assert.Equal(["aether", "aether/MUSIC", "aether/MUSIC/BGM.MUS"], Under(card));
        Assert.False(m.Cache.KnownOnCard(on, m.File));
    }

    [Fact]
    public void A_source_that_is_not_the_pinned_file_never_reaches_the_cards_name()
    {
        using var m = new Made();
        string card = m.Card(), other = Path.Combine(m.Tmp.Dir, "other.MUS");
        File.WriteAllBytes(other, TempCard.DataBytes(99, m.Body.Length));
        var e = Assert.Throws<MusicException>(() => MusicCard.Add(card, other, m.File, m.Cache));
        Assert.Equal(MusicText.NotAdded(MusicText.Damaged), e.Message);
        Assert.Equal(["aether"], Under(card));
    }

    [Fact]
    public void A_card_without_Aether_or_a_card_that_changed_gets_nothing()
    {
        using var m = new Made();
        string src = m.Cached(), bare = Path.Combine(m.Tmp.Dir, "bare");
        Directory.CreateDirectory(bare);
        Assert.Equal(MusicText.NoAether, Assert.Throws<MusicException>(() => MusicCard.Add(bare, src, m.File, m.Cache)).Message);
        Assert.Empty(Under(bare));
        string card = m.Card();
        var e = Assert.Throws<MusicException>(() => MusicCard.Add(card, src, m.File, m.Cache, confirmedIdentity: "another volume"));
        Assert.Contains("changed while it was being written", e.Message);
        Assert.Equal(["aether"], Under(card));
    }

    [Fact]
    public void A_card_swapped_after_the_copy_gets_no_rename()
    {
        using var m = new Made();
        string src = m.Cached(), card = m.Card();
        string id = "the card";
        var w = new MusicCard { ConfirmedIdentity = "the card", IdentityNow = () => id, BeforeRename = (_, _) => id = "another card" };
        var e = Assert.Throws<MusicException>(() => w.Run(card, src, m.File, m.Cache));
        Assert.Contains("changed while it was being written", e.Message);
        Assert.False(File.Exists(MusicCard.FileOn(card)));                                   // nothing was renamed into place
        Assert.False(m.Cache.KnownOnCard(MusicCard.FileOn(card), m.File));
    }

    [Fact]
    public void A_card_copy_of_the_right_size_is_read_once_and_a_wrong_one_is_not_taken_for_the_music()
    {
        using var m = new Made();
        string card = m.Card(), on = MusicCard.FileOn(card);
        Directory.CreateDirectory(Path.GetDirectoryName(on)!);
        File.WriteAllBytes(on, TempCard.DataBytes(99, m.Body.Length));
        Assert.False(MusicCard.Has(card, m.File, m.Cache));
        File.WriteAllBytes(on, m.Body);
        Assert.True(MusicCard.Has(card, m.File, m.Cache));
        Assert.True(m.Cache.KnownOnCard(on, m.File));
    }

    // ---- a card preparation (CardPipeline, the installer's own transaction) ----

    static (string Card, string Release) Prepared(Made m)
    {
        m.Tmp.Realize(JsonDocument.Parse(File.ReadAllText(BuildCheck.Case("card.json"))).RootElement);
        string card = Path.Combine(m.Tmp.Dir, "card");
        return (card, ReleaseFixture.Make(Path.Combine(m.Tmp.Dir, "release")));
    }

    static PipelineOptions Opts(string release) => new(release, BuildCheck.Case("covers.zip"), BuildCheck.Case("art_cache"));

    [Fact]
    public void A_card_preparation_takes_the_cached_music_along_in_the_installers_transaction()
    {
        using var m = new Made();
        var (card, release) = Prepared(m);
        m.Cached();
        try
        {
            MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);
            MusicCache.OverrideForTests = m.Cache;
            Assert.False(File.Exists(Path.Combine(release, "BGM.MUS")));                     // the release folder brings none
            var r = CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120000");
            Assert.Contains("MUSIC/BGM.MUS", r.Install.Copied);
            Assert.Equal(m.Body, File.ReadAllBytes(Path.Combine(card, "aether", "MUSIC", "BGM.MUS")));
            Assert.DoesNotContain(Under(card), p => p.EndsWith(Installer.StageSuffix, StringComparison.Ordinal) || p.Contains(Installer.HoldSuffix));

            // the card has it now: an update does not copy it again
            MusicCard.NoteInstalled(card, DateTime.UtcNow.AddMinutes(-1));
            Assert.True(m.Cache.KnownOnCard(MusicCard.FileOn(card), m.File));
            var again = CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120001");
            Assert.DoesNotContain("MUSIC/BGM.MUS", again.Install.Copied);
            Assert.Equal(m.Body, File.ReadAllBytes(Path.Combine(card, "aether", "MUSIC", "BGM.MUS")));
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
    }

    [Fact]
    public void A_card_too_full_for_the_music_is_prepared_without_it()
    {
        using var m = new Made();
        var (card, release) = Prepared(m);
        m.Cached();
        try
        {
            MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);
            MusicCache.OverrideForTests = m.Cache;
            var r = CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120000",
                                     freeSpace: _ => 2_500_000);                             // room for the menu's files, not for the 3 MB of music
            Assert.DoesNotContain("MUSIC/BGM.MUS", r.Install.Copied);
            Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
            Assert.True(File.Exists(Path.Combine(card, "aether", "LAUNCHER.BIN")));
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
    }

    [Fact]
    public void The_cards_own_free_space_counts_where_the_pipelines_figure_is_another_disks()
    {
        // a Mac or Linux card is a folder under /: the pipeline's figure is then the system disk's
        using var m = new Made();
        var (card, release) = Prepared(m);
        m.Cached();
        try
        {
            MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);
            MusicCache.OverrideForTests = m.Cache;
            MusicCard.FreeForTests = d => d == card ? 2_500_000 : null;
            var r = CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120000",
                                     freeSpace: _ => long.MaxValue / 2);
            Assert.DoesNotContain("MUSIC/BGM.MUS", r.Install.Copied);
            Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
            Assert.True(File.Exists(Path.Combine(card, "aether", "LAUNCHER.BIN")));
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; MusicCard.FreeForTests = null; }
    }

    [Fact]
    public void A_card_prepared_without_the_music_is_a_whole_card_with_no_music_folder()
    {
        using var m = new Made();
        var (card, release) = Prepared(m);
        try
        {
            MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);   // pinned, but not on this PC
            MusicCache.OverrideForTests = m.Cache;
            var r = CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120000");
            Assert.DoesNotContain("MUSIC/BGM.MUS", r.Install.Copied);
            Assert.False(Directory.Exists(Path.Combine(card, "aether", "MUSIC")));
            Assert.True(File.Exists(Path.Combine(card, "autoboot.iso")) && File.Exists(Path.Combine(card, "aether", "LAUNCHER.BIN")));
            Assert.Equal(VibeMenuCardManager.Core.About.Credits.Version, CardTarget.Inspect(card, []).VibeMenuVersion);
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
    }

    [Fact]
    public void A_release_folder_that_still_brings_its_own_music_is_used_as_before()
    {
        using var m = new Made();
        var (card, release) = Prepared(m);
        File.WriteAllText(Path.Combine(release, "BGM.MUS"), "the release's own");
        m.Cached();
        try
        {
            MusicManifest.OverrideForTests = new MusicManifest("http://127.0.0.1:9/", m.File);
            MusicCache.OverrideForTests = m.Cache;
            CardPipeline.Run(card, Opts(release), 20261223, VolumeResolver.Resolve(card).Identity, "20261223-120000");
            Assert.Equal("the release's own", File.ReadAllText(Path.Combine(card, "aether", "MUSIC", "BGM.MUS")));
        }
        finally { MusicManifest.OverrideForTests = null; MusicCache.OverrideForTests = null; }
    }
}
