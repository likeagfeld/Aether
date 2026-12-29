// Aether Card Manager, GPL-3.0-or-later.
// The player's edits of games' entries, in USEREDIT.INI. Every save puts them into GAMES.DB, where the menu reads them. Of
// this file the console itself reads only the sections [MATCH] and [DISCSETS]; it skips the others.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

/// <summary>The player's edits of one game's entry. A new field also goes into UserEdits.Fields, which is how it is read
/// and written, and into UserEdits.FromForm; copying and comparing know it by themselves.</summary>
public sealed record UserEditRecord
{
    public string Title = "";
    public string Genre = "";
    public int Year;
    public string Region = "";      // any of "JTUEB"; "" changes nothing
    public int Players;
    /// <summary>The player's own entry for a game GAMES.DB does not know; written as "new=1".</summary>
    public bool New;

    static readonly UserEditRecord Empty = new();
    public bool IsEmpty => this == Empty;

    public UserEditRecord Copy() => this with { };
}

public static class UserEdits
{
    /// <summary>What a form's values make of a game's edits: `staged` as they are now, `saved` as on the card. A saved edit
    /// stays when it is typed again, though GAMES.DB says the same by then; what else GAMES.DB says is no edit.</summary>
    public static UserEditRecord FromForm(UserEditRecord typed, UserEditRecord staged, UserEditRecord saved, GameRecord? record, IReadOnlyList<string> genres)
    {
        string Text(Func<UserEditRecord, string> field, string? inDatabase)
        {
            string now = field(typed);
            return now == field(staged) || now == field(saved) ? now : now == inDatabase ? "" : now;
        }
        int Number(Func<UserEditRecord, int> field, int? inDatabase)
        {
            int now = field(typed);
            return now == field(staged) || now == field(saved) ? now : now == inDatabase ? 0 : now;
        }
        int region = GamesDb.RegionFlagsFrom(typed.Region);
        string? sameRegion = new[] { staged.Region, saved.Region }.FirstOrDefault(r => (r == "") == (typed.Region == "") && GamesDb.RegionFlagsFrom(r) == region);
        string title = Text(e => e.Title, record?.TitleEn);
        return staged with
        {
            Title = title == "" && staged.New ? staged.Title : title,      // the player's own entry is nothing without its title
            Genre = Text(e => e.Genre, record == null ? null : genres.ElementAtOrDefault(record.Genre)),
            Year = Number(e => e.Year, record?.Year),
            Region = sameRegion ?? (region == record?.RegionFlags ? "" : typed.Region),
            Players = Number(e => e.Players, record?.Players),
        };
    }

    /// <summary>The limit for the whole file, with the [MATCH] and [DISCSETS] sections.</summary>
    public const int CombinedMaxBytes = 65_536;

    /// <summary>A game's section, a line for each field; "" is not written.</summary>
    static readonly (string Name, Func<UserEditRecord, string> Get, Action<UserEditRecord, string> Set)[] Fields =
    [
        ("title", e => e.Title, (e, v) => e.Title = v),
        ("genre", e => e.Genre, (e, v) => e.Genre = v),
        ("year", e => Digits(e.Year), (e, v) => { if (int.TryParse(v, out int year)) e.Year = year; }),
        ("region", e => e.Region, (e, v) => e.Region = v),
        ("players", e => Digits(e.Players), (e, v) => { if (int.TryParse(v, out int players)) e.Players = players; }),
        ("new", e => e.New ? "1" : "", (e, v) => e.New = v == "1"),
    ];

    static string Digits(int n) => n == 0 ? "" : n.ToString(System.Globalization.CultureInfo.InvariantCulture);

    public static Dictionary<string, UserEditRecord> Parse(string text)
    {
        var o = new Dictionary<string, UserEditRecord>();
        UserEditRecord? cur = null;
        foreach (var raw in text.Replace("\r\n", "\n").Split('\n'))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            if (line[0] == '[' && line.EndsWith(']'))
            {
                string key = line[1..^1].Trim();
                if (key == "" || key == MatchOverrides.SectionName || key == DiscSetOverrides.SectionName) { cur = null; continue; }   // these two sections belong to other classes
                cur = o.TryGetValue(key, out var existing) ? existing : o[key] = new UserEditRecord();
                continue;
            }
            if (cur == null) continue;
            int eq = line.IndexOf('=');
            if (eq < 0) continue;
            string k = line[..eq].Trim().ToLowerInvariant(), v = line[(eq + 1)..].Trim();
            foreach (var field in Fields.Where(f => f.Name == k)) field.Set(cur, v);
        }
        return o;
    }

    public static string Write(IReadOnlyDictionary<string, UserEditRecord> edits)
    {
        var sb = new StringBuilder("# /aether/USEREDIT.INI -- the Aether Card Manager's edits. The menu reads [MATCH] and [DISCSETS];\n" +
                                   "# the games' own sections are put into GAMES.DB at every Save changes / Build card.\n");
        foreach (var (key, e) in edits.OrderBy(kv => kv.Key, StringComparer.Ordinal))
        {
            if (e.IsEmpty) continue;
            sb.Append('[').Append(key).Append("]\n");
            foreach (var field in Fields)
                if (field.Get(e) is { Length: > 0 } value) sb.Append(field.Name).Append('=').Append(value).Append('\n');
        }
        return sb.ToString();
    }

    /// <summary>Adds the player's own entries that the database lacks, then applies all changes. An entry that a newer
    /// release does know only changes that one.</summary>
    public static List<string> ApplyAll(List<GameRecord> records, IReadOnlyList<string> genres, IReadOnlyDictionary<string, UserEditRecord> edits)
    {
        var have = records.Select(r => r.Key).ToHashSet();
        foreach (var (key, e) in edits.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            if (e.New && e.Title != "" && !have.Contains(key)) records.Add(new GameRecord { Key = key, TitleEn = e.Title });
        return Apply(records, genres, edits);
    }

    /// <summary>Puts the changes into the records and returns the genres, with new names added; GamesDb.Write needs them.</summary>
    public static List<string> Apply(IEnumerable<GameRecord> records, IReadOnlyList<string> genres, IReadOnlyDictionary<string, UserEditRecord> edits)
    {
        var genreList = new List<string>(genres);
        int GenreIndex(string name)
        {
            int i = genreList.FindIndex(g => string.Equals(g, name, StringComparison.OrdinalIgnoreCase));
            if (i >= 0) return i;
            genreList.Add(name);
            return genreList.Count - 1;
        }
        foreach (var r in records)
        {
            if (!edits.TryGetValue(r.Key, out var e) || e.IsEmpty) { r.IsUserTitle = false; continue; }
            // marks the title as the player's own, so that the menu shows it in place of the file name
            if (e.Title != "") { r.TitleEn = e.Title; r.TitleRom = e.Title; r.IsUserTitle = true; }
            else r.IsUserTitle = false;
            if (e.Genre != "") r.Genre = GenreIndex(e.Genre);
            if (e.Year != 0) r.Year = e.Year;
            if (e.Region != "") r.RegionFlags = GamesDb.RegionFlagsFrom(e.Region);
            if (e.Players != 0) r.Players = e.Players;
        }
        return genreList;
    }
}
