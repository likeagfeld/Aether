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
    /// <summary>What a form's values make of a game's edits. A value left as it was keeps the player's edit, though the
    /// card's GAMES.DB says the same since the last save; one put back to GAMES.DB's, or emptied, is no edit.</summary>
    public static UserEditRecord FromForm(UserEditRecord typed, UserEditRecord before, GameRecord? record, IReadOnlyList<string> genres)
    {
        static string Text(string typed, string before, string? inDatabase) => typed == before ? before : typed == inDatabase ? "" : typed;
        static int Number(int typed, int before, int? inDatabase) => typed == before ? before : typed == inDatabase ? 0 : typed;
        static string Letters(string region) => region == "" ? "" : GamesDb.RegionLettersFrom(GamesDb.RegionFlagsFrom(region));
        bool sameRegion = Letters(typed.Region) == Letters(before.Region);
        return before with
        {
            Title = Text(typed.Title, before.Title, record?.TitleEn),
            Genre = Text(typed.Genre, before.Genre, record == null ? null : genres.ElementAtOrDefault(record.Genre)),
            Year = Number(typed.Year, before.Year, record?.Year),
            Region = sameRegion ? before.Region : record != null && GamesDb.RegionFlagsFrom(typed.Region) == record.RegionFlags ? "" : typed.Region,
            Players = Number(typed.Players, before.Players, record?.Players),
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
