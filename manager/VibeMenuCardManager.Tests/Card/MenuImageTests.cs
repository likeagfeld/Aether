// Aether Card Manager, GPL-3.0-or-later.
// Aether's image on a card (menu/src/menuimg.h's rule): /aether/Aether.iso first, else /autoboot.iso; another menu's
// /autoboot.iso (Kai, Rings) is never Aether's. Temp-dir cards only.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Tests.Card;

public static class MenuImages
{
    public static byte[] Aether(string build = "Aether 0.3 test") =>
        [.. SystemIdReader.Make(new Dictionary<string, string> { ["title"] = "AETHER", ["product"] = "OMSAT-MENU" }), .. new byte[2048],
         .. System.Text.Encoding.ASCII.GetBytes(build + "\0")];

    public static byte[] Kai() =>
        [.. SystemIdReader.Make(new Dictionary<string, string> { ["title"] = "PSEUDO SATURN KAI", ["product"] = "KAI" }), .. new byte[512]];

    public static void Put(string root, string rel, byte[] b)
    {
        string p = Path.Combine(root, rel.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(p)!);
        File.WriteAllBytes(p, b);
    }
}

public class MenuImageTests
{
    [Fact]
    public void No_image_means_no_mode()
    {
        using var t = new TempCard();
        Assert.Null(MenuImage.Active(t.Dir));
        Assert.Null(MenuImage.Mode(t.Dir));
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());          // another menu alone: still no Aether
        Assert.Null(MenuImage.Active(t.Dir));
        Assert.Null(MenuImage.Mode(t.Dir));
    }

    [Fact]
    public void Main_only_alt_only_and_both()
    {
        using var t = new TempCard();
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Aether());
        Assert.Equal("autoboot.iso", MenuImage.Active(t.Dir));
        Assert.Equal(MenuMode.Main, MenuImage.Mode(t.Dir));
        MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether());   // both: the alt image wins, as on the console
        Assert.Equal("aether/Aether.iso", MenuImage.Active(t.Dir));
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(t.Dir));
        File.Delete(Path.Combine(t.Dir, "autoboot.iso"));
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(t.Dir));
    }

    [Fact]
    public void Another_menus_autoboot_beside_the_alt_image_is_OtherMenu_and_left_alone()
    {
        using var t = new TempCard();
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());
        MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether());
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(t.Dir));
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(Path.Combine(t.Dir, "autoboot.iso")));
    }

    [Fact]
    public void IsAether_reads_the_title_and_takes_a_pre_rename_image()
    {
        using var t = new TempCard();
        MenuImages.Put(t.Dir, "a.iso", MenuImages.Aether());
        MenuImages.Put(t.Dir, "k.iso", MenuImages.Kai());
        MenuImages.Put(t.Dir, "v.iso", [.. SystemIdReader.Make(new Dictionary<string, string> { ["title"] = "VIBEMENU" })]);
        MenuImages.Put(t.Dir, "x.iso", "Satiator Rings"u8.ToArray());
        Assert.True(MenuImage.IsAether(Path.Combine(t.Dir, "a.iso")));
        Assert.True(MenuImage.IsAether(Path.Combine(t.Dir, "v.iso")));
        Assert.False(MenuImage.IsAether(Path.Combine(t.Dir, "k.iso")));
        Assert.False(MenuImage.IsAether(Path.Combine(t.Dir, "x.iso")));
        Assert.False(MenuImage.IsAether(Path.Combine(t.Dir, "missing.iso")));
    }

    [Fact]
    public void OtherMenuBackup_is_the_newest_backup_that_is_not_Aether()
    {
        using var t = new TempCard();
        Assert.Null(MenuImage.OtherMenuBackup(t.Dir));
        MenuImages.Put(t.Dir, "autoboot.iso.bak-20261101-100000", MenuImages.Kai());
        MenuImages.Put(t.Dir, "autoboot.iso.bak-20261201-100000", MenuImages.Kai());
        MenuImages.Put(t.Dir, "autoboot.iso.bak-20261215-100000", MenuImages.Aether());   // an older Aether: never the other menu
        Assert.Equal("autoboot.iso.bak-20261201-100000", MenuImage.OtherMenuBackup(t.Dir));
    }

    // what the switch offers to put back: only when /autoboot.iso is free or Aether's own (which moves away)
    [Fact]
    public void The_other_menu_is_offered_back_only_when_autoboot_iso_is_free_or_Aethers()
    {
        using var t = new TempCard();
        MenuImages.Put(t.Dir, "autoboot.iso.bak-20261201-100000", MenuImages.Kai());
        Assert.Equal("autoboot.iso.bak-20261201-100000", MenuImage.RestorableBackup(t.Dir));     // free
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Aether());
        Assert.Equal("autoboot.iso.bak-20261201-100000", MenuImage.RestorableBackup(t.Dir));     // Aether's own
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());
        Assert.Null(MenuImage.RestorableBackup(t.Dir));                                          // another menu is there
        Assert.Equal("autoboot.iso.bak-20261201-100000", MenuImage.OtherMenuBackup(t.Dir));
    }

    // the confirmation before a write says when the card will be left with nothing at /autoboot.iso (started from
    // another menu, but no other menu's image there and none put back), and only then; the Satiator's file list is
    // promised only with the official menu.bin
    [Fact]
    public void The_confirmation_says_when_nothing_will_be_at_autoboot_iso()
    {
        const string List = CardFolderMigration.NoAutobootLine, Plain = CardFolderMigration.NoAutobootOtherMenuBinLine;
        static string? Says(string root, MenuMode m, bool restore = false, bool menuBin = false) =>
            CardFolderMigration.BuildWrites(root, m, restore, menuBin).FirstOrDefault(l => l.StartsWith("Nothing will be at /autoboot.iso", StringComparison.Ordinal));
        using (var t = new TempCard())                                     // a new card, no menu image at all
        {
            Assert.Equal(Plain, Says(t.Dir, MenuMode.OtherMenu));          // no menu.bin, none being added: no promise
            Assert.Equal(List, Says(t.Dir, MenuMode.OtherMenu, menuBin: true));
            Assert.Null(Says(t.Dir, MenuMode.Main));
        }
        using (var t = new TempCard())                                     // Aether is the main menu, no other menu kept
        {
            MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Aether());
            MenuImages.Put(t.Dir, "menu.bin", "somebody's own menu"u8.ToArray());
            Assert.Equal(Plain, Says(t.Dir, MenuMode.OtherMenu));
            Assert.Equal(Plain, Says(t.Dir, MenuMode.OtherMenu, restore: true));   // asked for, but there is none to put back
            Assert.Null(Says(t.Dir, MenuMode.Main));
            MenuImages.Put(t.Dir, "autoboot.iso.bak-20261201-000000", MenuImages.Kai());
            Assert.Null(Says(t.Dir, MenuMode.OtherMenu, restore: true));   // the other menu goes back
            Assert.Equal(Plain, Says(t.Dir, MenuMode.OtherMenu));          // not asked for: still nothing there
            // Aether at both paths (a hand copy): the one at /autoboot.iso is still moved away, and that is said
            MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether());
            Assert.Equal(Plain, Says(t.Dir, MenuMode.OtherMenu));
            Assert.Contains(CardFolderMigration.BuildWrites(t.Dir, MenuMode.OtherMenu), l => l.Contains("Aether's old /autoboot.iso is kept as a .bak copy", StringComparison.Ordinal));
        }
        using (var t = new TempCard())                                     // already set up this way: an update says nothing new
        {
            MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether());
            Assert.Null(Says(t.Dir, MenuMode.OtherMenu));
        }
        using (var t = new TempCard())                                     // another menu is at /autoboot.iso and stays
        {
            MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());
            Assert.Null(Says(t.Dir, MenuMode.OtherMenu));
            MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether());
            Assert.Null(Says(t.Dir, MenuMode.OtherMenu));
        }
    }
}
