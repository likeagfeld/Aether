// Aether Card Manager, GPL-3.0-or-later.
// The theme converter (ThemeMaker): BG.BIN laid out as SPEC §5.7 says and tools/omsat/theme.py checks it (72,256 B,
// OMSATBGI, palette bit 15 clear, indices 1-255, aspect kept with black bars), THEME.INI's keys, and a theme staged from
// the window and written by Save changes (never over an existing one), made the menu's theme. Temp cards only.
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Art;

public class ThemeMakerTests
{
    /// <summary>A wide picture: left half red, right half a blue gradient.</summary>
    static RgbaImage Wide()
    {
        int w = 400, h = 100;
        var px = new byte[w * h * 4];
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                int i = (y * w + x) * 4;
                (px[i], px[i + 1], px[i + 2], px[i + 3]) = x < w / 2 ? ((byte)220, (byte)20, (byte)20, (byte)255) : ((byte)0, (byte)(x / 4), (byte)(100 + y), (byte)255);
            }
        return new RgbaImage(w, h, px);
    }

    [Fact]
    public void The_background_is_a_valid_bg_bin_with_the_picture_letterboxed()
    {
        var bg = ThemeMaker.EncodeBg(Wide(), 20261127);
        Assert.Equal(72_256, bg.Length);
        var h = CommonHeader.Unpack(bg);
        Assert.Equal("OMSATBGI"u8.ToArray(), h.Magic);
        Assert.Equal((1u, 64u, 72_192u), (h.Count, h.TableOff, h.TableSize));
        Assert.Equal(CommonHeader.Crc32(bg.AsSpan(64)), h.TableCrc);
        for (int i = 0; i < 256; i++) Assert.Equal(0, VibeMenuCardManager.Core.Be.Get16(bg, 64 + 2 * i) & 0x8000);          // RGB555, bit 15 clear
        Assert.DoesNotContain((byte)0, bg.AsSpan(576).ToArray());                                     // index 0 is reserved
        var back = ThemeMaker.DecodeBg(bg);
        static (int, int, int) At(RgbaImage im, int x, int y) { int i = (y * im.W + x) * 4; return (im.Rgba[i], im.Rgba[i + 1], im.Rgba[i + 2]); }
        Assert.Equal((0, 0, 0), At(back, 160, 5));                                    // the bar above (400 x 100 -> 320 x 80)
        var red = At(back, 40, 112);
        Assert.True(red.Item1 > 180 && red.Item2 < 60, red.ToString());
        Assert.Equal(bg, ThemeMaker.EncodeBg(Wide(), 20261127));                       // deterministic
    }

    [Fact]
    public void Theme_ini_has_the_menus_keys_and_refuses_bad_colours()
    {
        string ini = ThemeMaker.ThemeIni("Sunset", "Me\nbg=evil", new ThemeColors(Panel: "102030", PanelAlpha: 70));
        Assert.Equal("name=Sunset\nauthor=Mebg=evil\ntext=E8EEF8\ntext_hi=78C8FF\npanel=102030\npanel_alpha=70\ncursor=409CFF\nbg=BG.BIN\n", ini);
        Assert.Throws<ArgumentException>(() => ThemeMaker.ThemeIni("x", "", new ThemeColors(Text: "red")));
        Assert.Throws<ArgumentException>(() => ThemeMaker.ThemeIni("x", "", new ThemeColors(PanelAlpha: 101)));
        Assert.Equal("My Theme", ThemeMaker.CleanName("  ../My: Theme?  "[3..].Replace(":", "").Replace("?", "")));
        Assert.Equal(31, ThemeMaker.CleanName(new string('a', 40)).Length);
        Assert.Equal("foo", ThemeMaker.CleanName(".  foo"));
        Assert.Equal(new string('x', 30), ThemeMaker.CleanName(new string('x', 30) + ".yyyy"));
        var c = ThemeMaker.FromPicture(Wide());
        Assert.Matches("^[0-9A-F]{6}$", c.Panel);
    }

    [Fact]
    public async Task A_theme_from_the_window_is_written_by_save_changes_and_becomes_the_menus_theme()
    {
        using var card = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether", "THEMES", "Taken"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261127));
        var (status, refused) = await VibeMenuCardManager.Tests.UI.HeadlessApp.Run(async () =>
        {
            var tw = new ThemeWindow(["Taken"], null);
            tw.SetPicture(Wide());
            tw.NameBox.Text = "taken";
            bool refused = !tw.AddButton.IsEnabled;
            tw.NameBox.Text = "Sunset";
            var res = tw.Commit();
            Assert.NotNull(res);

            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
            w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
            w.Show();
            w.OpenCard(card.Dir);
            w.ThemePrompt = (_, names) => { Assert.Contains("Taken", names); return Task.FromResult(res); };
            await w.MakeTheme();
            Assert.True(CardEditSession.HasChanges(w.Load!));
            await w.SaveChanges();
            return (w.Status.Text ?? "", refused);
        });
        Assert.True(refused);
        Assert.StartsWith("Saved:", status);
        string dir = Path.Combine(card.Dir, "aether", "THEMES", "Sunset");
        Assert.Equal(72_256, new FileInfo(Path.Combine(dir, "BG.BIN")).Length);
        Assert.StartsWith("name=Sunset\n", File.ReadAllText(Path.Combine(dir, "THEME.INI")));
        Assert.Contains("theme=Sunset\n", File.ReadAllText(Path.Combine(card.Dir, "aether", "SETTINGS.INI")));
        // the menu lists 14 theme folders: one more would not show, and is refused
        var full = CardEditSession.Load(card.Dir, 20261127);
        for (int i = 0; i < 13; i++) Directory.CreateDirectory(Path.Combine(card.Dir, "aether", "THEMES", $"T{i}"));
        full.PendingThemes.Add(new StagedTheme("New", [1], [2]));
        Assert.Contains(PreSaveChecks.Run(card.Dir, full, null, long.MaxValue), p => p.Contains("would not show", StringComparison.Ordinal));
        // a theme of that name now exists: staging it again is refused before anything is written
        var load = CardEditSession.Load(card.Dir, 20261127);
        load.PendingThemes.Add(new StagedTheme("Sunset", [1], [2]));
        Assert.Contains(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue), p => p.Contains("already on the card", StringComparison.Ordinal));
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new Core.Saves.CardFs(card.Dir), load, 20261127, null, CancellationToken.None));
        Assert.Equal(72_256, new FileInfo(Path.Combine(dir, "BG.BIN")).Length);
    }
}
