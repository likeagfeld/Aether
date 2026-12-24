// Aether Card Manager, GPL-3.0-or-later.
// The full Aether build a report carries ("Aether 0.1 <sha> <date>", the top line of Aether's diagnostics page): the
// version alone is "0.1" for every build, so it cannot tell builds apart. The card's /autoboot.iso first (what boots),
// DIAG.TXT's AETHER= next (the last build that ran the diagnostics page), never the version word alone when more is known.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Tests.Card;

public class AetherBuildTests
{
    static void Iso(string dir, string build) =>
        File.WriteAllBytes(Path.Combine(dir, "autoboot.iso"),
            [.. SystemIdReader.Make(new Dictionary<string, string> { ["title"] = "AETHER", ["product"] = "OMSAT-MENU" }), .. new byte[2048],
             .. System.Text.Encoding.ASCII.GetBytes(build + "\0")]);

    static readonly ConsoleSetup Diag = ConsoleSetup.Parse("FORMAT=1\nAETHER=0.1 7699725 2026-11-28\n");

    [Fact]
    public void The_cards_autoboot_iso_gives_the_whole_build_ahead_of_diag_txt()
    {
        using var card = new TempCard();
        Iso(card.Dir, "Aether 0.1 007dafb 2026-11-30");
        Assert.Equal("Aether 0.1 007dafb 2026-11-30 (/autoboot.iso)", AetherBuild.ForCard(card.Dir, Diag));
        Iso(card.Dir, "Aether 0.1 007dafb-dirty 2026-11-30");
        Assert.Equal("Aether 0.1 007dafb-dirty 2026-11-30 (/autoboot.iso)", AetherBuild.ForCard(card.Dir, null));
    }

    [Fact]
    public void Diag_txt_is_the_fallback_with_its_whole_aether_line()
    {
        using var card = new TempCard();
        Assert.Equal("Aether 0.1 7699725 2026-11-28 (from /aether/DIAG.TXT)", AetherBuild.ForCard(card.Dir, Diag));
        Iso(card.Dir, "Aether 0.1 dev");                     // a build without a git id (version.h): that is its build
        Assert.Equal("Aether 0.1 dev (/autoboot.iso)", AetherBuild.ForCard(card.Dir, Diag));
    }

    [Fact]
    public void A_card_without_aether_says_so_and_never_claims_no_card_is_open()
    {
        using var card = new TempCard();
        Assert.Equal("no Aether on the card", AetherBuild.ForCard(card.Dir, null));
        Iso(card.Dir, "Aether 0.1");
        Assert.Equal("Aether (build not found in /autoboot.iso)", AetherBuild.ForCard(card.Dir, null));
    }

    [Fact]
    public void Launched_from_another_menu_the_build_comes_from_the_alt_image()
    {
        using var card = new TempCard();
        MenuImages.Put(card.Dir, "autoboot.iso", MenuImages.Kai());
        MenuImages.Put(card.Dir, "aether/Aether.iso", MenuImages.Aether("Aether 0.3 007dafb 2026-12-17"));
        Assert.Equal("Aether 0.3 007dafb 2026-12-17 (/aether/Aether.iso)", AetherBuild.ForCard(card.Dir, Diag));
        MenuImages.Put(card.Dir, "aether/Aether.iso", MenuImages.Aether("Aether 0.3"));
        Assert.Equal("Aether (build not found in /aether/Aether.iso)", AetherBuild.ForCard(card.Dir, null));
    }

    [Fact]
    public void With_no_card_the_bundled_build_is_reported()
    {
        using var rel = new TempCard();
        Iso(rel.Dir, "Aether 0.1 007dafb 2026-11-30");
        Assert.Equal("Aether 0.1 007dafb 2026-11-30 (bundled; no card open)", AetherBuild.Bundled(Path.Combine(rel.Dir, "autoboot.iso")));
        Assert.Equal($"Aether {VibeMenuCardManager.Core.About.Credits.Version} (bundled; no card open)",
                     AetherBuild.Bundled(Path.Combine(rel.Dir, "missing.iso")));
        Assert.Equal($"Aether {VibeMenuCardManager.Core.About.Credits.Version} (bundled; no card open)", AetherBuild.Bundled(null));
    }

    [Fact]
    public void The_short_version_everything_else_compares_is_unchanged()
    {
        using var card = new TempCard();
        Iso(card.Dir, "Aether 0.1 007dafb 2026-11-30");
        Assert.Equal("0.1", CardTarget.Inspect(card.Dir, []).VibeMenuVersion);
        Assert.Equal(("0.1", "7699725 2026-11-28"), (Diag.AetherVersion, Diag.AetherBuild));
    }

    [Fact]
    public void A_numbered_beta_is_part_of_the_reported_build_and_the_short_version_stays()
    {
        // menu/src/version.h OM_BETA_WORD: " beta<N>" after the build id
        using var card = new TempCard();
        Iso(card.Dir, "Aether 0.3 007dafb beta1");
        Assert.Equal("Aether 0.3 007dafb beta1 (/autoboot.iso)", AetherBuild.ForCard(card.Dir, null));
        Assert.Equal(("Aether 0.3 007dafb beta1", "007dafb"), ReleaseAssembler.BuildOf(Path.Combine(card.Dir, "autoboot.iso")));
        Assert.Equal("0.3", CardTarget.Inspect(card.Dir, []).VibeMenuVersion);
        Iso(card.Dir, "Aether 0.3 007dafb 2026-11-30 beta12");
        Assert.Equal("Aether 0.3 007dafb 2026-11-30 beta12 (/autoboot.iso)", AetherBuild.ForCard(card.Dir, null));
        Iso(card.Dir, "Aether 0.3 dev beta2");
        Assert.Equal("Aether 0.3 dev beta2 (/autoboot.iso)", AetherBuild.ForCard(card.Dir, null));
    }
}
