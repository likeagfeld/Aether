// Aether Card Manager, GPL-3.0-or-later.
// The two modes in the window: Prepare asks "main menu" or "from another menu" only on a card without Aether, and the
// card panel's switch asks with the other mode first; an update keeps the card's mode without asking. The switch to
// another menu offers the other menu back, the saves note shows when that mode is chosen, a card without /menu.bin is
// offered the official one (also on an update; a fake HTTP client: never the network), and a /menu.bin that is not the
// official one gets a gentle note. Temp-dir cards only.
using System.Net;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Install;
using VibeMenuCardManager.Tests.Update;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class MenuModeUiTests
{
    static readonly byte[] Bin = [.. "a stand-in for the official menu.bin"u8, .. new byte[64]];
    static readonly byte[] Zip = OfficialMenuTests.Zip(("menu.bin", Bin));

    /// <summary>A card with a game and an old Aether at <paramref name="image"/> (or none), its menu.bin as given.</summary>
    static (string Card, string Release) Setup(string dir, string? image, byte[]? menuBin)
    {
        string card = Path.Combine(dir, "card"), release = ReleaseFixture.Make(Path.Combine(dir, "release"));
        Directory.CreateDirectory(Path.Combine(card, "Games", "Alpha"));
        File.WriteAllBytes(Path.Combine(card, "Games", "Alpha", "Alpha.iso"),
            SystemIdReader.Make(new Dictionary<string, string> { ["product"] = "T-00001", ["area"] = "U", ["title"] = "ALPHA", ["device"] = "CD-1/1" }));
        if (image != null)
        {
            MenuImages.Put(card, image, MenuImages.Aether("Aether 0.0.9 1111111 2026-11-01"));
            Directory.CreateDirectory(Path.Combine(card, "aether"));
            File.Copy(Path.Combine(release, "GAMES.DB"), Path.Combine(card, "aether", "GAMES.DB"));
            File.WriteAllText(Path.Combine(card, "aether", "LAUNCHER.BIN"), "the old launcher");
        }
        if (menuBin != null) File.WriteAllBytes(Path.Combine(card, "menu.bin"), menuBin);
        return (card, release);
    }

    sealed class Seen
    {
        public InstallContext? Context;
        public List<string> Confirmations = [];
    }

    static MainWindow Window(string card, string release, Seen seen, Func<InstallContext, InstallChoice?> choose, FakeHttp? web = null)
    {
        var w = new MainWindow(removableDriveListForTests: () => [])
        {
            SystemVolumes = [], ReleaseOverrideForTests = release,
            Ask = (_, _, text) => { seen.Confirmations.Add(text); return Task.FromResult(true); },
            InstallAsk = (_, c) => { seen.Context = c; return Task.FromResult(choose(c)); },
            UpdateHttpForTests = web ?? new FakeHttp(r => throw new InvalidOperationException($"no network in tests: {r.RequestUri}")),
            OfficialMenuForTests = OfficialMenuTests.PinFor(Zip, Bin),
        };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card).Id!);
        w.CardPath.Text = card;
        return w;
    }

    static async Task<(string Status, MainWindow W)> Prepare(string card, string release, Seen seen, Func<InstallContext, InstallChoice?> choose,
                                                             FakeHttp? web = null, bool viaSwitch = false)
    {
        return await HeadlessApp.Run(async () =>
        {
            var w = Window(card, release, seen, choose, web);
            w.OpenCard(card);
            if (viaSwitch) await w.SwitchMenuMode(); else await w.PrepareCard();
            return (w.Status.Text ?? "", w);
        });
    }

    [Fact]
    public async Task A_card_without_Aether_is_asked_with_main_menu_first_and_gets_autoboot_iso()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, Bin);
        var seen = new Seen();
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, false, false));
        Assert.StartsWith("Built and installed", status);
        Assert.Equal(MenuMode.Main, seen.Context!.Default);
        Assert.Null(seen.Context.Current);
        Assert.True(seen.Context.AskMode);
        Assert.Equal(MenuMode.Main, MenuImage.Mode(card));
    }

    [Fact]
    public async Task Updating_a_main_menu_card_asks_nothing_and_keeps_it()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Main, Bin);
        var seen = new Seen();
        var (status, _) = await Prepare(card, release, seen, c => throw new InvalidOperationException("asked on an update"));
        Assert.StartsWith("Built and installed", status);
        Assert.Null(seen.Context);
        Assert.Equal(MenuMode.Main, MenuImage.Mode(card));
        Assert.Contains("/autoboot.iso", Assert.Single(seen.Confirmations));
    }

    [Fact]
    public async Task Updating_a_card_in_the_other_menu_mode_asks_nothing_and_keeps_it()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Alt, Bin);
        MenuImages.Put(card, "autoboot.iso", MenuImages.Kai());
        var seen = new Seen();
        var (status, _) = await Prepare(card, release, seen, c => throw new InvalidOperationException("asked on an update"));
        Assert.StartsWith("Built and installed", status);
        Assert.Null(seen.Context);
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(card));
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(Path.Combine(card, "autoboot.iso")));
        // the confirmation: never /autoboot.iso nor "backed up" for Kai's image in this mode
        var text = Assert.Single(seen.Confirmations);
        Assert.DoesNotContain("/autoboot.iso", text);
        Assert.DoesNotContain("backed up", text);
        Assert.Contains("/aether/Aether.iso", text);
        Assert.Contains("/menu.bin is never touched", text);
    }

    [Fact]
    public async Task Cancelling_the_question_writes_nothing()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, Bin);
        var before = t.Manifest();
        var seen = new Seen();
        var (status, _) = await Prepare(card, release, seen, _ => null);
        Assert.Contains("nothing was written", status);
        Assert.Empty(seen.Confirmations);
        Assert.Equal(before, t.Manifest());
    }

    [Fact]
    public async Task An_older_Aether_launched_from_another_menu_is_offered_the_update()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Alt, Bin);
        var (label, mode, sw) = await HeadlessApp.Run(() =>
        {
            var w = Window(card, release, new Seen(), c => null);
            w.OpenCard(card);
            return Task.FromResult((w.PrepareCardButton.Content as string, w.MenuModeText.Text, w.SwitchModeButton.Content as string));
        });
        Assert.Equal($"Update card to {Core.About.Credits.Version}", label);
        Assert.Equal("Aether starts from your other menu", mode);
        Assert.Equal("Make Aether the main menu…", sw);
    }

    [Fact]
    public async Task The_card_panel_shows_the_main_menu_mode_and_a_gentle_note_for_an_unofficial_menu_bin()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Main, "somebody's own menu"u8.ToArray());
        var (mode, sw, note, noteShown) = await HeadlessApp.Run(() =>
        {
            var w = Window(card, release, new Seen(), c => null);
            w.OpenCard(card);
            return Task.FromResult((w.MenuModeText.Text, w.SwitchModeButton.Content as string, w.MenuBinNote.Text, w.MenuBinNote.IsVisible));
        });
        Assert.Equal("Aether is your main menu", mode);
        Assert.Equal("Launch from another menu instead…", sw);
        Assert.True(noteShown);
        Assert.Equal(InstallChoiceWindow.UnofficialMenuNote, note);
    }

    [Fact]
    public async Task Switching_to_another_menu_offers_the_other_menu_back_and_restores_it()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Main, Bin);
        MenuImages.Put(card, "autoboot.iso.bak-20261201-100000", MenuImages.Kai());
        var seen = new Seen();
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, c.OtherMenuBackup != null, false), viaSwitch: true);
        Assert.StartsWith("Built and installed", status);
        Assert.Equal(MenuMode.Main, seen.Context!.Current);
        Assert.Equal(MenuMode.OtherMenu, seen.Context.Default);              // the switch: the other mode first
        Assert.True(seen.Context.AskMode);
        Assert.Equal("autoboot.iso.bak-20261201-100000", seen.Context.OtherMenuBackup);
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(card));
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(Path.Combine(card, "autoboot.iso")));
        Assert.Contains("your other menu", Assert.Single(seen.Confirmations));
    }

    [Fact]
    public async Task A_card_without_menu_bin_gets_the_official_one_when_the_user_says_yes()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, null);
        var seen = new Seen();
        var web = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Zip) });
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, false, c.MenuBin == MenuBinKind.Missing), web);
        Assert.StartsWith("Built and installed", status);
        Assert.Equal(MenuBinKind.Missing, seen.Context!.MenuBin);
        Assert.Equal(Bin, File.ReadAllBytes(Path.Combine(card, "menu.bin")));
        Assert.Single(web.Asked);
        Assert.Contains("/menu.bin, the official Satiator menu", Assert.Single(seen.Confirmations));
    }

    [Fact]
    public async Task A_card_without_menu_bin_stays_without_one_when_the_user_says_no()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, null);
        var seen = new Seen();
        var web = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Zip) });
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, false, false), web);
        Assert.StartsWith("Built and installed", status);
        Assert.Empty(web.Asked);
        Assert.False(File.Exists(Path.Combine(card, "menu.bin")));
        Assert.Contains("/menu.bin is never touched", Assert.Single(seen.Confirmations));
    }

    [Fact]
    public async Task An_update_on_a_card_without_menu_bin_offers_only_the_official_menu_and_keeps_the_mode()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, MenuImage.Alt, null);
        MenuImages.Put(card, "autoboot.iso", MenuImages.Kai());
        var seen = new Seen();
        var web = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Zip) });
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(MenuMode.Main, true, c.MenuBin == MenuBinKind.Missing), web);
        Assert.StartsWith("Built and installed", status);
        Assert.False(seen.Context!.AskMode);
        Assert.Equal(MenuMode.OtherMenu, seen.Context.Current);
        Assert.Equal(MenuBinKind.Missing, seen.Context.MenuBin);
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(card));               // only the menu.bin answer is taken
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(Path.Combine(card, "autoboot.iso")));
        Assert.Equal(Bin, File.ReadAllBytes(Path.Combine(card, "menu.bin")));
        Assert.Single(web.Asked);
    }

    [Fact]
    public async Task A_failed_download_writes_nothing()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, null);
        var before = t.Manifest();
        var seen = new Seen();
        var web = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent([1, 2, 3]) });
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, false, true), web);
        Assert.StartsWith("The official Satiator menu could not be downloaded", status);
        Assert.Contains("nothing was written", status);
        Assert.Empty(seen.Confirmations);
        Assert.Equal(before, t.Manifest());
    }

    [Fact]
    public async Task A_card_with_any_menu_bin_never_fetches_it()
    {
        using var t = new TempCard();
        var (card, release) = Setup(t.Dir, null, "somebody's own menu"u8.ToArray());
        var seen = new Seen();
        var web = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Zip) });
        var (status, _) = await Prepare(card, release, seen, c => new InstallChoice(c.Default, false, true), web);   // even a "yes"
        Assert.StartsWith("Built and installed", status);
        Assert.Equal(MenuBinKind.Other, seen.Context!.MenuBin);
        Assert.Empty(web.Asked);
        Assert.Equal("somebody's own menu", File.ReadAllText(Path.Combine(card, "menu.bin")));
    }

    [Fact]
    public async Task The_question_shows_both_choices_and_its_notes_only_when_they_apply()
    {
        var r = await HeadlessApp.Run(() =>
        {
            var fresh = new InstallChoiceWindow(new InstallContext(null, MenuMode.Main, null, MenuBinKind.Missing));
            var o = new Dictionary<string, object?>
            {
                ["main"] = fresh.MainOption.Content, ["other"] = fresh.OtherOption.Content, ["mainChecked"] = fresh.MainOption.IsChecked,
                ["savesHidden"] = !fresh.SavesNote.IsVisible, ["getMenu"] = fresh.GetMenuBin.IsVisible && fresh.GetMenuBin.IsChecked == true,
                ["restoreHidden"] = !fresh.RestoreOther.IsVisible,
            };
            fresh.OtherOption.IsChecked = true;
            o["savesShown"] = fresh.SavesNote.IsVisible ? fresh.SavesNote.Text : null;
            o["choice"] = fresh.Choice();
            var switching = new InstallChoiceWindow(new InstallContext(MenuMode.Main, MenuMode.OtherMenu, "autoboot.iso.bak-1", MenuBinKind.Other));
            o["restore"] = switching.RestoreOther.IsVisible && switching.RestoreOther.IsChecked == true;
            o["unofficialHiddenInOther"] = !switching.UnofficialNote.IsVisible;
            switching.MainOption.IsChecked = true;
            o["unofficialShownInMain"] = switching.UnofficialNote.IsVisible;
            o["restoreHiddenInMain"] = !switching.RestoreOther.IsVisible;
            var already = new InstallChoiceWindow(new InstallContext(MenuMode.OtherMenu, MenuMode.OtherMenu, null, MenuBinKind.Official));
            o["savesNotRepeated"] = !already.SavesNote.IsVisible;
            o["noMenuOffer"] = !already.GetMenuBin.IsVisible;
            var update = new InstallChoiceWindow(new InstallContext(MenuMode.OtherMenu, MenuMode.OtherMenu, "autoboot.iso.bak-1", MenuBinKind.Missing, AskMode: false));
            o["updateNoModes"] = !update.MainOption.IsVisible && !update.OtherOption.IsVisible && !update.SavesNote.IsVisible
                                 && !update.RestoreOther.IsVisible && !update.UnofficialNote.IsVisible;
            o["updateMenuOffer"] = update.GetMenuBin.IsVisible && update.GetMenuBin.IsChecked == true;
            o["updateTitle"] = update.Title;
            o["updateChoice"] = update.Choice();
            return Task.FromResult(o);
        });
        Assert.Equal("Aether as your main menu", r["main"]);
        Assert.Equal("Launch Aether from another menu (Kai, Rings...)", r["other"]);
        Assert.Equal(true, r["mainChecked"]);
        Assert.Equal(true, r["savesHidden"]);
        Assert.Equal(true, r["getMenu"]);
        Assert.Equal(true, r["restoreHidden"]);
        Assert.Equal("Saves made by games launched from your other menu stay with that menu; Settings > Manage / Import Saves brings Rings and Kai saves into Aether. " +
                     "Aether's per-game saves start off: its Settings turns them on.",
                     r["savesShown"]);
        Assert.Equal(new InstallChoice(MenuMode.OtherMenu, false, true), r["choice"]);
        Assert.Equal(true, r["restore"]);
        Assert.Equal(true, r["unofficialHiddenInOther"]);
        Assert.Equal(true, r["unofficialShownInMain"]);
        Assert.Equal(true, r["restoreHiddenInMain"]);
        Assert.Equal(true, r["savesNotRepeated"]);
        Assert.Equal(true, r["noMenuOffer"]);
        Assert.Equal(true, r["updateNoModes"]);
        Assert.Equal(true, r["updateMenuOffer"]);
        Assert.Equal("The official Satiator menu", r["updateTitle"]);
        Assert.Equal(new InstallChoice(MenuMode.OtherMenu, false, true), r["updateChoice"]);
    }

    [Fact]
    public void The_confirmation_names_the_mode_s_image_and_never_backs_up_another_menu_in_the_other_menu_mode()
    {
        using var t = new TempCard();
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());
        string other = CardTarget.MenuText(t.Dir, MenuMode.OtherMenu);
        Assert.DoesNotContain("/autoboot.iso", other);
        Assert.DoesNotContain("backed up", other);
        Assert.Contains("backed up", CardTarget.MenuText(t.Dir, MenuMode.Main));
        MenuImages.Put(t.Dir, MenuImage.Alt, MenuImages.Aether("Aether 0.3 abc1234"));
        Assert.Equal("Aether 0.3 (/aether/Aether.iso, started from your other menu)", CardTarget.MenuText(t.Dir, MenuMode.OtherMenu));
        Assert.Equal("0.3", CardTarget.Inspect(t.Dir, systemVolumes: []).VibeMenuVersion);
    }
}
