// Aether Card Manager, GPL-3.0-or-later.
// SETTINGS.INI edited from the PC (MenuSettings), held to the menu's own host test (menu/host-tests/test_settings.c):
// the defaults, the parse rules, the merge (managed keys first, every other line byte for byte, CRLF kept), the
// button map's permutation; and Save changes writing it, the per-game options and undo. Temp cards only.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Formats;

public class MenuSettingsTests
{
    // user decision 2026-12-24: launched from another menu, per-game saves are off until turned on. That choice is its
    // own key, written only when on; saves= stays the main-menu choice (the menu's test_settings.c, the same cases)
    [Fact]
    public void Per_game_saves_from_another_menu_are_their_own_key_and_saves_stays_the_main_menus()
    {
        var d = new MenuSettings();
        Assert.True(d.Saves);
        Assert.False(d.SavesOther);
        Assert.DoesNotContain("saves_other", d.Merge(""));                                // a main-menu card: bytes as before
        var on = d with { SavesOther = true };
        string text = on.Merge("saves_other=off\nfoo=1\n");
        Assert.Contains("saves=on\n", text);
        Assert.Contains("pad_pgdn=R\nsaves_other=on\nfoo=1\n", text);                     // once, after the managed keys
        Assert.Equal(text.IndexOf("saves_other", StringComparison.Ordinal), text.LastIndexOf("saves_other", StringComparison.Ordinal));
        var back = MenuSettings.Parse(text);
        Assert.True(back.SavesOther);
        Assert.True(back.Saves);
        Assert.Null(back.Note);
        string off = (back with { Saves = false }).Merge(text);                           // the main menu's choice changes: the other stays
        Assert.Contains("saves=off\n", off);
        Assert.Contains("saves_other=on\n", off);
        Assert.DoesNotContain("saves_other", (back with { SavesOther = false }).Merge(text));   // turned off: the key goes
        Assert.False(MenuSettings.Parse("saves_other=maybe\n").SavesOther);
        Assert.Contains("saves_other", MenuSettings.Parse("saves_other=maybe\n").Note!);
        Assert.False(on.SameAs(d));                                                       // a change the Card Manager saves
    }

    [Fact]
    public void The_merge_matches_the_menus_own_test_and_keeps_every_other_line()
    {
        const string old = "# mine\nview=folders\ntheme=saturn\nsort=az\nfoo=bar\n[GS-9001]\nregion=U\nsort=year\n";
        const string want = "theme=TEST\nsort=genre\nfilter_genre=Racing\nfilter_region=UE\nmusic=off\nmusic_vol=10\n" +
                            "sfx=on\nclock=12\nanim=reduced\n" +
                            "overscan=8\nloader=auto\nigr=on\nsaves=on\nsaves_first=share\ncheats=on\n" +
                            "reselect=on\nsaver=1\nfw_check=on\n" +
                            "pad_ok=A\npad_back=B\npad_info=C\npad_fav=X\npad_sort=Y\npad_filter=Z\npad_pgup=L\npad_pgdn=R\n" +
                            "# mine\nview=folders\nfoo=bar\n[GS-9001]\nregion=U\nsort=year\n";
        var s = new MenuSettings { Theme = "TEST", Sort = 1, FilterGenre = "Racing", FilterRegion = (1 << 2) | (1 << 3), Music = false, Anim = 1 };
        Assert.Equal(want, s.Merge(old));
        Assert.Equal(297, Encoding.ASCII.GetByteCount(s.Merge("")));                      // the menu's own count, same settings
        Assert.Contains("foo=bar\r\n[GS-9001]\r\nregion=U\r\n", new MenuSettings().Merge("theme=saturn\r\nfoo=bar\r\n[GS-9001]\r\nregion=U\r\n"));
        Assert.Throws<VibeMenuCardManager.Core.Formats.FormatException>(() => s.Merge(new string('x', 300) + "\n"));        // a line the menu cannot read
    }

    [Fact]
    public void Parsing_keeps_a_previous_value_for_one_it_does_not_know_and_names_it()
    {
        var s = MenuSettings.Parse("sort=year\nfilter_region=ub\nmusic=off\nclock=24\ntheme=x\nsort=bogus\nanim=off\nanim=fast\n");
        Assert.Equal((3, (1 << 2) | (1 << 4), false, true, "x", 2), (s.Sort, s.FilterRegion, s.Music, s.Clock24, s.Theme, s.Anim));
        Assert.Contains("fast", s.Note);
        Assert.False(MenuSettings.Parse("[T-1]\nmusic=off\n").Music is false);                  // [sections] are not globals
        Assert.Equal(4, MenuSettings.Parse("music_vol=4\nmusic_vol=11\nmusic_vol=0\nmusic_vol=x\n").MusicVol);
        var o = MenuSettings.Parse("overscan=24\nloader=jhl\nigr=off\ncheats=off\noverscan=12\n");
        Assert.Equal((3, 2, false, false), (o.Overscan, o.Loader, o.Igr, o.Cheats));
        Assert.StartsWith("overscan", o.Note);
        var never = MenuSettings.Parse("saves=off\nsaves_first=\n");                            // never decided: on, Share
        Assert.Equal((true, 2), (never.Saves, never.SavesFirst));
        Assert.Equal((false, 2), (MenuSettings.Parse("saves=off\nsaves_first=share\n").Saves, 2));
        Assert.Equal("ABCXYZLR", MenuSettings.Parse("pad_ok=b\npad_back=B\n").Pad);            // B twice: the defaults
        Assert.Equal("BACXYZLR", MenuSettings.Parse("pad_ok=b\npad_back=a\n").Pad);
        Assert.Equal("CBAXYZLR", new MenuSettings().Assign(0, 'C').Pad);                        // a swap, never a duplicate
        Assert.True(new MenuSettings().SameAs(MenuSettings.Parse("")));
        // a file the menu's parser refuses reads as the defaults, as on the console; "[]" is global again
        var broken = MenuSettings.Parse("music=off\nno equals here\n");
        Assert.True(broken.Music);
        Assert.Contains("defaults", broken.Note);
        Assert.False(MenuSettings.Parse("[T-1]\nx=1\n[]\nmusic=off\n").Music);
    }

    [Fact]
    public void Every_choice_of_every_setting_in_the_list_is_written_and_read_back()
    {
        foreach (var d in MenuSettings.All.Where(d => d.Kind is SettingKind.Switch or SettingKind.Choice))
            foreach (var c in d.Choices.Where(c => c.Value != ""))                              // saves_first left empty is read as Share
            {
                var back = MenuSettings.Parse(d.Set(new MenuSettings(), c.Number).Merge(""));
                Assert.Equal((d.Key, c.Number, null), (d.Key, d.Get(back), back.Note));
            }
    }

    static string Card(TempCard c, string settings, string pergame)
    {
        Directory.CreateDirectory(Path.Combine(c.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(c.Dir, "aether", "GAMES.DB"), GamesDb.Write([new GameRecord { Key = "T-1", TitleEn = "Alpha" }], [], new Dictionary<string, string>(), 20261127));
        File.WriteAllText(Path.Combine(c.Dir, "aether", "SETTINGS.INI"), settings);
        File.WriteAllText(Path.Combine(c.Dir, "aether", "PERGAME.INI"), pergame);
        Directory.CreateDirectory(Path.Combine(c.Dir, "Alpha"));
        File.WriteAllBytes(Path.Combine(c.Dir, "Alpha", "Alpha.iso"), [.. Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-1", ["area"] = "U", ["title"] = "ALPHA", ["device"] = "CD-1/1" }), .. new byte[2048]]);
        return "T-1@U";
    }

    [Fact]
    public void Save_changes_writes_the_settings_and_per_game_options_keeping_everything_else_and_undo_reverts()
    {
        using var card = new TempCard();
        string id = Card(card, "theme=saturn\r\nmykey=1\r\n", "[T-1@U]\ntitle=My Alpha\nsaves=off\n");
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "SETTINGS.INI"), Encoding.Latin1.GetBytes("theme=saturn\r\nmykey=éÿ\r\n"));   // bytes that are not UTF-8
        var load = CardEdits.Load(card.Dir, 20261127);
        Assert.False(CardEdits.HasChanges(load));
        var h = new EditHistory();
        h.Push(load);
        load.SettingsEdit = load.Settings with { Clock24 = true, Pad = load.Settings.Assign(7, 'A').Pad };
        load.PerGameEdits[id] = new PerGameEntry { Id = id, Saves = "off", Slot = "3", Cheats = "on", Igr = "default" };
        load.Rows.Single().Loader = "jhl";
        Assert.True(CardEdits.HasChanges(load));
        h.Undo(load);
        load.Rows.Single().Loader = load.Rows.Single().OriginalLoader;
        Assert.False(CardEdits.HasChanges(load));
        h.Redo(load);
        load.Rows.Single().Loader = "jhl";
        CardEdits.Apply(new CardFs(card.Dir), load, 20261127, null, CancellationToken.None);

        string set = Encoding.Latin1.GetString(File.ReadAllBytes(Path.Combine(card.Dir, "aether", "SETTINGS.INI")));   // bytes kept as they were
        Assert.Contains("clock=24\n", set);
        Assert.Contains("pad_ok=R\n", set);                    // A went to Page down: Play took its old R
        Assert.Contains("pad_pgdn=A\n", set);
        Assert.EndsWith("mykey=\u00E9\u00FF\r\n", set);                   // unknown key kept, with its CRLF
        var pg = PerGameIni.Get(File.ReadAllText(Path.Combine(card.Dir, "aether", "PERGAME.INI")), id)!;
        Assert.Equal(("My Alpha", "jhl", "off", "3", "on", "default"), (pg.Title, pg.Loader, pg.Saves, pg.Slot, pg.Cheats, pg.Igr));
    }

    [Fact]
    public void A_settings_file_the_console_changed_since_the_card_was_opened_is_never_written_over()
    {
        using var card = new TempCard();
        Card(card, "theme=saturn\n", "");
        var load = CardEdits.Load(card.Dir, 20261127);
        load.SettingsEdit = load.Settings with { Music = false };
        File.WriteAllText(Path.Combine(card.Dir, "aether", "SETTINGS.INI"), "theme=saturn\nsort=year\n");   // the console saved
        Assert.Throws<ApplyStoppedException>(() => CardEdits.Apply(new CardFs(card.Dir), load, 20261127, null, CancellationToken.None));
        Assert.Equal("theme=saturn\nsort=year\n", File.ReadAllText(Path.Combine(card.Dir, "aether", "SETTINGS.INI")));
    }
}
