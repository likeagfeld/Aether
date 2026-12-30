// Aether Card Manager, GPL-3.0-or-later.
// Save changes puts the ids right that an older Card Manager gave imported saves with bytes after their data.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Saves;

public class GeneralListTests
{
    // SAKURA_0001 has 3 bytes after its data. The ids are what the Card Managers before and after 9624b4df wrote for these two files.
    const string Plain = "BF9D6E3C", Old = "6F8E3A51", Right = "5ED54EC7";

    static byte[] Bup(string name, byte[] data, params byte[] tail) =>
        [.. Convert.FromHexString("566D656D" + new string('0', 24)), .. System.Text.Encoding.ASCII.GetBytes(name), 0,
         .. Convert.FromHexString("5445535400000000000000" + "01" + "00000BB8" + data.Length.ToString("X8") + "00000000" + "00000BB8" + new string('0', 16)),
         .. data, .. tail];

    static TempCard CardWith(string list, string set = "")
    {
        var card = new TempCard();
        Tests.Card.DiscSetEditorTests.Policenauts(card.Dir);      // a card with games, as Save changes needs one
        string dir = Path.Combine(card.Dir, "aether", "SAVES", "_GENERAL", set);
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "PLAINSV_001.BUP"), Bup("PLAINSV_001", [.. Enumerable.Range(0, 70).Select(i => (byte)i)]));
        File.WriteAllBytes(Path.Combine(dir, "SAKURA_0001.BUP"), Bup("SAKURA_0001", [.. Enumerable.Range(0, 400).Select(i => (byte)(41 * 131 + i * 7 + (i >> 8)))], 1, 2, 3));
        File.WriteAllText(ListOf(card), list);
        return card;
    }

    static string ListOf(TempCard card) => Path.Combine(card.Dir, "aether", "SAVES", "GENLIST.TXT");

    /// <summary>The list after Save changes; nothing else in SAVES may change.</summary>
    static string Saved(TempCard card)
    {
        var before = Saves(card);
        CardEdits.Apply(new CardFs(card.Dir), CardEdits.Load(card.Dir, 20261230), 20261230, null, CancellationToken.None);
        Assert.Equal(before, Saves(card));
        return File.ReadAllText(ListOf(card));
    }

    static List<TempCard.Row> Saves(TempCard card) =>
        [.. card.Manifest().Where(r => r.Path.StartsWith("aether/SAVES/", StringComparison.Ordinal) && !r.Path.EndsWith("GENLIST.TXT", StringComparison.Ordinal))];

    [Fact]
    public void The_right_id_takes_the_old_ones_place_and_that_goes_to_the_end()
    {
        using var card = CardWith($"\nI {Plain} {Old}\n");
        Assert.Equal($"\nI {Plain} {Right} {Old}\n", Saved(card));
        Assert.Equal($"\nI {Plain} {Right} {Old}\n", Saved(card));       // and only once
    }

    [Fact]
    public void The_consoles_own_lines_stay()
    {
        using var card = CardWith($"\nR 12345678 {Plain}\nA 0000BEEF\nI {Old}\n");
        Assert.Equal($"\nR 12345678 {Plain}\nA 0000BEEF\nI {Right} {Old}\n", Saved(card));
    }

    [Theory]
    [InlineData("\nI " + Plain + " " + Right + "\n")]                    // right already
    [InlineData("\nI " + Right + " " + Old + "\nR 12345678\n")]          // imported again; the console wrote its line behind it
    [InlineData("\nR " + Old + "\n")]                                    // no import: the console's own save, never to be called imported
    [InlineData("\nI " + Plain + "\n")]
    public void Any_other_list_stays_byte_for_byte(string list)
    {
        using var card = CardWith(list);
        Assert.Equal(list, Saved(card));
    }

    [Fact]
    public void The_set_the_console_uses_now_is_the_one_looked_at()
    {
        using var card = CardWith($"\nI {Old}\n", Path.Combine("G000", "G00002"));
        string g = Path.Combine(card.Dir, "aether", "SAVES", "_GENERAL", "G000");
        File.WriteAllText(Path.Combine(g, "G00002", "DONE.TXT"), "");
        Assert.Equal($"\nI {Right} {Old}\n", Saved(card));

        File.WriteAllText(ListOf(card), $"\nI {Old}\n");
        Directory.CreateDirectory(Path.Combine(g, "G00003"));
        File.WriteAllText(Path.Combine(g, "G00003", "DONE.TXT"), "");     // a newer set without the save: it is out of use already
        Assert.Equal($"\nI {Old}\n", Saved(card));
    }

    [Fact]
    public void A_card_without_the_list_gets_none()
    {
        using var card = CardWith("");
        File.Delete(ListOf(card));
        CardEdits.Apply(new CardFs(card.Dir), CardEdits.Load(card.Dir, 20261230), 20261230, null, CancellationToken.None);
        Assert.False(File.Exists(ListOf(card)));
    }

    [Fact]
    public void A_failed_save_leaves_the_list_as_it_was()
    {
        string list = $"\nI {Old}\n";
        using var card = CardWith(list);
        var load = CardEdits.Load(card.Dir, 20261230);
        Assert.Throws<ApplyStoppedException>(() => CardEdits.Apply(new CardFs(card.Dir) { FailWrite = "/aether/GAMES.DB.NEW" }, load, 20261230, null, CancellationToken.None));
        Assert.Equal(list, File.ReadAllText(ListOf(card)));
    }

    [Fact]
    public void In_a_long_list_the_right_id_is_among_the_64_the_console_reads()
    {
        string others = string.Concat(Enumerable.Range(1, 63).Select(n => " " + n.ToString("X8")));
        using var card = CardWith($"\nI{others} {Old} 0000BEEF\n");
        Assert.Equal($"\nI{others} {Right} 0000BEEF {Old}\n", Saved(card));
    }

    [Theory]
    [InlineData("in use")]
    [InlineData("a folder in the way")]
    [InlineData("cut off")]
    [InlineData("too big")]
    public void A_list_that_cannot_be_written_does_not_stop_the_other_changes(string how)
    {
        string list = $"\nI {Old}\n" + (how == "too big" ? new string('x', 40000) : "");
        using var card = CardWith(list);
        var load = CardEdits.Load(card.Dir, 20261230);
        load.Rows[0].Favorite = true;
        if (how == "a folder in the way") Directory.CreateDirectory(ListOf(card) + ".NEW");
        var fs = new CardFs(card.Dir);
        if (how == "cut off") fs.FailWrite = GeneralList.ListPath + ".NEW";
        using (how == "in use" ? File.Open(ListOf(card), FileMode.Open, FileAccess.Read, FileShare.None) : null)
            CardEdits.Apply(fs, load, 20261230, null, CancellationToken.None);
        Assert.Equal(list, File.ReadAllText(ListOf(card)));
        Assert.Contains(load.Rows[0].Path, File.ReadAllText(Path.Combine(card.Dir, "aether", "FAVS.TXT")));
    }
}
