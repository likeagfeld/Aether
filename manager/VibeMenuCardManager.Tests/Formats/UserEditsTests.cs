// VibeMenu Card Manager, GPL-3.0-or-later.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Tests.Formats;

public class UserEditsTests
{
    [Fact]
    public void Round_trips_through_Write_and_Parse()
    {
        var edits = new Dictionary<string, UserEditRecord>
        {
            ["MK-81214"] = new() { Title = "Golden Axe: The Duel", Genre = "Fighting", Year = 1995, Region = "U", Players = 2 },
            ["T-1"] = new() { Genre = "RPG" },
        };
        string text = UserEdits.Write(edits);
        var back = UserEdits.Parse(text);
        Assert.Equal(2, back.Count);
        Assert.Equal(edits["MK-81214"], back["MK-81214"]);
        Assert.Equal(edits["T-1"], back["T-1"]);
    }

    /// <summary>Every field of the record, set; a field added later comes in by itself.</summary>
    static UserEditRecord Full(string? only = null)
    {
        var e = new UserEditRecord();
        foreach (var field in typeof(UserEditRecord).GetFields().Where(f => !f.IsStatic && (only == null || f.Name == only)))
            field.SetValue(e, field.FieldType == typeof(string) ? field.Name == nameof(UserEditRecord.Region) ? "JU" : "x " + field.Name
                            : field.FieldType == typeof(int) ? 7 : (object)true);
        return e;
    }

    public static IEnumerable<object[]> FieldNames() => typeof(UserEditRecord).GetFields().Where(f => !f.IsStatic).Select(f => new object[] { f.Name });

    [Theory]
    [MemberData(nameof(FieldNames))]
    public void No_field_is_forgotten(string name)
    {
        var e = Full(name);
        Assert.False(e.IsEmpty);
        Assert.Equal(e, e.Copy());
        Assert.Equal(e, UserEdits.Parse(UserEdits.Write(new Dictionary<string, UserEditRecord> { ["T-1"] = e }))["T-1"]);
        Assert.Equal(e, UserEdits.FromForm(e, e, new(), null, []));
        Assert.Equal(e, UserEdits.FromForm(e, e, new(), new GameRecord { Key = "T-1", TitleEn = e.Title, Year = e.Year, Players = e.Players, RegionFlags = GamesDb.RegionFlagsFrom(e.Region) }, [e.Genre]));
    }

    [Fact]
    public void A_form_keeps_what_it_did_not_change_and_drops_what_GAMES_DB_says_already()
    {
        var record = new GameRecord { Key = "T-1", TitleEn = "Saved title", Genre = 0, Year = 1996, Players = 2, RegionFlags = GamesDb.RegionFlagsFrom("JU") };
        var before = new UserEditRecord { Title = "Saved title", New = true };
        var typed = new UserEditRecord { Title = "Saved title", Genre = "Action", Year = 1997, Players = 2, Region = "UJ" };
        Assert.Equal(new UserEditRecord { Title = "Saved title", Year = 1997, New = true }, UserEdits.FromForm(typed, before, before, record, ["Action"]));
        Assert.Equal("", UserEdits.FromForm(typed with { Title = "" }, before with { New = false }, before, record, ["Action"]).Title);
    }

    [Theory]
    [MemberData(nameof(FieldNames))]
    public void A_saved_edit_typed_again_after_another_is_the_saved_edit(string name)
    {
        if (name == nameof(UserEditRecord.New)) return;            // no form has it
        var saved = Full(name);
        var record = new GameRecord { Key = "T-1", TitleEn = saved.Title, Year = saved.Year, Players = saved.Players, RegionFlags = GamesDb.RegionFlagsFrom(saved.Region) };
        var other = new UserEditRecord { Title = "y", Genre = "y", Year = 3, Region = "E", Players = 3 };
        Assert.Equal(saved, UserEdits.FromForm(saved, other, saved, record, [saved.Genre]));
    }

    [Fact]
    public void The_players_own_entry_keeps_its_title_when_the_box_is_emptied()
    {
        var own = new UserEditRecord { Title = "Mine", New = true };
        Assert.Equal(own, UserEdits.FromForm(new(), own, own, null, []));
    }

    [Fact]
    public void Write_skips_empty_records()
    {
        var edits = new Dictionary<string, UserEditRecord> { ["X"] = new() };
        string text = UserEdits.Write(edits);
        Assert.DoesNotContain("[X]", text);
    }

    [Fact]
    public void Parse_ignores_comments_blank_lines_and_an_unknown_key()
    {
        string text = "# a comment\n\n[T-1]\n# another comment\nyear=1999\nunknown=ignored\n";
        var edits = UserEdits.Parse(text);
        Assert.Equal(1999, edits["T-1"].Year);
    }

    [Fact]
    public void Apply_overrides_only_the_non_empty_fields_and_leaves_unmatched_records_alone()
    {
        var r1 = new GameRecord { Key = "T-1", TitleEn = "Old Title", Genre = 0, Year = 1990, RegionFlags = 1, Players = 1 };
        var r2 = new GameRecord { Key = "T-2", TitleEn = "Untouched", Year = 2000 };
        var edits = new Dictionary<string, UserEditRecord> { ["T-1"] = new() { Title = "New Title", Year = 2020 } };
        var genres = UserEdits.Apply([r1, r2], ["Action"], edits);
        Assert.Equal("New Title", r1.TitleEn);
        Assert.Equal(2020, r1.Year);
        Assert.Equal(0, r1.Genre);           // not overridden: stays as it was
        Assert.Equal(1, r1.RegionFlags);     // not overridden
        Assert.Equal("Untouched", r2.TitleEn);
        Assert.Equal(2000, r2.Year);
        Assert.Equal(["Action"], genres);
    }

    [Fact]
    public void Apply_adds_a_new_genre_name_and_reuses_an_existing_one_case_insensitively()
    {
        var r1 = new GameRecord { Key = "T-1", TitleEn = "A" };
        var r2 = new GameRecord { Key = "T-2", TitleEn = "B" };
        var edits = new Dictionary<string, UserEditRecord> { ["T-1"] = new() { Genre = "Puzzle" }, ["T-2"] = new() { Genre = "action" } };
        var genres = UserEdits.Apply([r1, r2], ["Action"], edits);
        Assert.Equal(["Action", "Puzzle"], genres);
        Assert.Equal(1, r1.Genre);   // the new "Puzzle" entry
        Assert.Equal(0, r2.Genre);   // reused "Action" (case-insensitive), not a duplicate
    }

    [Fact]
    public void Apply_sets_region_flags_from_the_letters()
    {
        var r = new GameRecord { Key = "T-1", TitleEn = "A", RegionFlags = 0 };
        UserEdits.Apply([r], [], new Dictionary<string, UserEditRecord> { ["T-1"] = new() { Region = "UE" } });
        Assert.Equal(GamesDb.RegionFlagsFrom("UE"), r.RegionFlags);
    }
}
