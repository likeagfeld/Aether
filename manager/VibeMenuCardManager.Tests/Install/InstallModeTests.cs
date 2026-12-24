// Aether Card Manager, GPL-3.0-or-later.
// The install by mode (Aether as the main menu, /autoboot.iso; or launched from another menu, /aether/Aether.iso):
// another menu's /autoboot.iso (Kai, Rings) is never written, moved or deleted in OtherMenu; a switch either way is
// one stage/commit/undo transaction (a failure at any rename leaves the card as it was); at most one Aether image after
// any install; menu.bin never touched. Temp-dir cards only.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Install;

public class InstallModeTests
{
    const string Stamp = "20261217-120000";
    static readonly byte[] NewAether = MenuImages.Aether("Aether 0.3 new"), OldAether = MenuImages.Aether("Aether 0.3 old");

    static (TempCard T, InstallSources Src, string Target) Setup(MenuMode mode, bool restore = false)
    {
        var (t, src, target) = InstallCheck.Realize("fresh");
        File.WriteAllBytes(src.Iso, NewAether);
        File.WriteAllText(Path.Combine(target, "menu.bin"), "the official menu");
        return (t, src with { Mode = mode, RestoreOtherMenu = restore }, target);
    }

    static byte[] Read(string target, string rel) => File.ReadAllBytes(Path.Combine(target, rel.Replace('/', Path.DirectorySeparatorChar)));
    static bool Has(string target, string rel) => File.Exists(Path.Combine(target, rel.Replace('/', Path.DirectorySeparatorChar)));

    static int AetherImages(string target) =>
        new[] { MenuImage.Main, MenuImage.Alt }.Count(r => MenuImage.IsAether(Path.Combine(target, r.Replace('/', Path.DirectorySeparatorChar))));

    static void NoTransients(string target) =>
        Assert.DoesNotContain(Directory.EnumerateFiles(target, "*", SearchOption.AllDirectories),
                              f => f.EndsWith(Installer.StageSuffix) || f.Contains(Installer.HoldSuffix));

    [Fact]
    public void OtherMenu_writes_the_alt_image_and_never_touches_another_menus_autoboot()
    {
        var (t, src, target) = Setup(MenuMode.OtherMenu);
        using (t)
        {
            MenuImages.Put(target, "autoboot.iso", MenuImages.Kai());
            var r = Installer.Install(target, src, Stamp);
            Assert.Equal(NewAether, Read(target, "aether/Aether.iso"));
            Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso"));
            Assert.Empty(r.Backups);
            Assert.Empty(Directory.EnumerateFiles(target, "autoboot.iso.bak-*"));
            Assert.Equal("aether/Aether.iso", r.Image);
            Assert.Contains("Aether.iso", r.Copied);
            Assert.DoesNotContain("autoboot.iso", r.Copied);
            Assert.Equal("the official menu", File.ReadAllText(Path.Combine(target, "menu.bin")));
            Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(target));
            Assert.Equal(1, AetherImages(target));
            NoTransients(target);
            // an update in the same mode: the alt image replaced, the other menu still untouched
            File.WriteAllBytes(src.Iso, OldAether);
            r = Installer.Install(target, src, "20261217-130000");
            Assert.Equal(OldAether, Read(target, "aether/Aether.iso"));
            Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso"));
            Assert.Empty(r.Backups);
            NoTransients(target);
        }
    }

    [Fact]
    public void Switching_to_OtherMenu_moves_Aether_off_autoboot_and_restores_the_other_menu_only_when_asked()
    {
        foreach (bool restore in new[] { false, true })
        {
            var (t, src, target) = Setup(MenuMode.OtherMenu, restore);
            using (t)
            {
                MenuImages.Put(target, "autoboot.iso", OldAether);
                MenuImages.Put(target, "autoboot.iso.bak-20261101-100000", MenuImages.Kai());
                Assert.Equal("autoboot.iso.bak-20261101-100000", MenuImage.OtherMenuBackup(target));   // what the UI offers
                var r = Installer.Install(target, src, Stamp);
                Assert.Equal(NewAether, Read(target, "aether/Aether.iso"));
                Assert.Equal(OldAether, Read(target, "autoboot.iso.bak-" + Stamp));   // the old Aether kept, as every update does
                Assert.Equal(1, AetherImages(target));
                Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(target));
                if (restore)
                {
                    Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso"));
                    Assert.False(Has(target, "autoboot.iso.bak-20261101-100000"));
                    Assert.Equal("autoboot.iso.bak-20261101-100000", r.Restored);
                }
                else
                {
                    Assert.False(Has(target, "autoboot.iso"));
                    Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso.bak-20261101-100000"));
                    Assert.Null(r.Restored);
                }
                Assert.Equal("the official menu", File.ReadAllText(Path.Combine(target, "menu.bin")));
                NoTransients(target);
            }
        }
    }

    [Fact]
    public void Restore_never_writes_over_another_menus_autoboot()
    {
        var (t, src, target) = Setup(MenuMode.OtherMenu, restore: true);
        using (t)
        {
            MenuImages.Put(target, "autoboot.iso", MenuImages.Kai());
            MenuImages.Put(target, "autoboot.iso.bak-20261101-100000", "Satiator Rings"u8.ToArray());
            var r = Installer.Install(target, src, Stamp);
            Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso"));
            Assert.Equal("Satiator Rings"u8.ToArray(), Read(target, "autoboot.iso.bak-20261101-100000"));
            Assert.Null(r.Restored);
        }
    }

    [Fact]
    public void Switching_to_Main_backs_up_the_other_menu_and_removes_the_alt_image()
    {
        var (t, src, target) = Setup(MenuMode.Main);
        using (t)
        {
            MenuImages.Put(target, "autoboot.iso", MenuImages.Kai());
            MenuImages.Put(target, "aether/Aether.iso", OldAether);
            var r = Installer.Install(target, src, Stamp);
            Assert.Equal(NewAether, Read(target, "autoboot.iso"));
            Assert.Equal(MenuImages.Kai(), Read(target, "autoboot.iso.bak-" + Stamp));
            Assert.Equal(["autoboot.iso.bak-" + Stamp], r.Backups);
            Assert.False(Has(target, "aether/Aether.iso"));
            Assert.Equal("autoboot.iso", r.Image);
            Assert.Equal(MenuMode.Main, MenuImage.Mode(target));
            Assert.Equal(1, AetherImages(target));
            Assert.Equal("the official menu", File.ReadAllText(Path.Combine(target, "menu.bin")));
            NoTransients(target);
        }
    }

    [Fact]
    public void Main_clears_any_file_at_the_alt_path_because_the_console_would_boot_it()
    {
        var (t, src, target) = Setup(MenuMode.Main);
        using (t)
        {
            MenuImages.Put(target, "aether/Aether.iso", "not a menu"u8.ToArray());
            Installer.Install(target, src, Stamp);
            Assert.False(Has(target, "aether/Aether.iso"));
            Assert.Equal(NewAether, Read(target, "autoboot.iso"));
            NoTransients(target);
        }
    }

    public static TheoryData<string> Switches => new() { "to-other-menu", "to-main" };

    [Theory]
    [MemberData(nameof(Switches))]
    public void A_failure_at_any_rename_of_a_switch_leaves_the_card_as_it_was(string which)
    {
        void Arrange(string target)
        {
            if (which == "to-other-menu")
            {
                MenuImages.Put(target, "autoboot.iso", OldAether);
                MenuImages.Put(target, "autoboot.iso.bak-20261101-100000", MenuImages.Kai());
            }
            else
            {
                MenuImages.Put(target, "autoboot.iso", MenuImages.Kai());
                MenuImages.Put(target, "aether/Aether.iso", OldAether);
            }
        }
        var mode = which == "to-other-menu" ? MenuMode.OtherMenu : MenuMode.Main;
        int renames;
        {
            var (t, src, target) = Setup(mode, restore: true);
            using (t) { Arrange(target); renames = Installer.Install(target, src, Stamp).Renames; }
        }
        Assert.True(renames >= 8, $"{renames} renames");
        for (int k = 1; k <= renames; k++)
        {
            var (t, src, target) = Setup(mode, restore: true);
            using (t)
            {
                Arrange(target);
                var before = InstallCheck.CardTree(t);
                int n = 0;
                var inst = new Installer { BeforeRename = (_, _) => { if (++n == k) throw new IOException($"injected at rename {k}"); } };
                var e = Assert.Throws<InstallException>(() => inst.Run(target, src, Stamp));
                Assert.StartsWith("install failed, card restored", e.Message);
                var bad = InstallCheck.Diff(InstallCheck.CardTree(t), before);
                Assert.True(bad.Count == 0, $"{which}, rename {k} of {renames}: " + string.Join("; ", bad));
            }
        }
    }

    [Fact]
    public void The_menu_bin_check_still_stops_an_install_in_either_mode()
    {
        foreach (var mode in new[] { MenuMode.Main, MenuMode.OtherMenu })
        {
            var (t, src, target) = Setup(mode);
            using (t)
            {
                var inst = new Installer { AfterCommit = () => File.WriteAllText(Path.Combine(target, "menu.bin"), "changed") };
                Assert.Contains("menu.bin changed", Assert.Throws<InstallException>(() => inst.Run(target, src, Stamp)).Message);
            }
        }
    }

    [Fact]
    public void PreCheck_in_OtherMenu_never_opens_another_menus_autoboot()
    {
        foreach (var mode in new[] { MenuMode.Main, MenuMode.OtherMenu })
        {
            var (t, src, target) = Setup(mode);
            using (t)
            {
                MenuImages.Put(target, "autoboot.iso", MenuImages.Kai());
                List<string> problems;
                using (File.Open(Path.Combine(target, "autoboot.iso"), FileMode.Open, FileAccess.Read, FileShare.None))
                    problems = Installer.PreCheck(target, src, long.MaxValue);
                if (mode == MenuMode.Main) Assert.Contains(problems, p => p.Contains("/autoboot.iso"));
                else Assert.DoesNotContain(problems, p => p.Contains("/autoboot.iso"));
            }
        }
    }
}
