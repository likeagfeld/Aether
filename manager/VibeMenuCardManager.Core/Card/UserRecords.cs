// Aether Card Manager, GPL-3.0-or-later.
// The player's own database entry for a disc GAMES.DB does not know, kept in USEREDIT.INI so that no update loses it.
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Match;

namespace VibeMenuCardManager.Core.Card;

public static class UserRecords
{
    /// <summary>True for a product code that names no single game: blank, very short, or almost only zeros. Homebrew leaves
    /// these, and discs share them.</summary>
    public static bool IsPlaceholder(string normalised) =>
        normalised.Length <= 4 || System.Text.RegularExpressions.Regex.IsMatch(normalised, "^[A-Z-]*0{4,}[0-9]?$");

    static string Norm(GameRow r) => r.Sid != null ? Keys.Normalise(Matcher.Cleanup(r.Sid.Product)) : "";

    /// <summary>The key of a new entry: the disc's own code when it is a real one that nothing else uses, else "U" and 8
    /// hex digits made from its path.</summary>
    public static string KeyFor(CardLoad load, GameRow row)
    {
        string p = Norm(row);
        var taken = load.Db.Records.Select(r => r.Key).Concat(load.UserEdits.Keys)
                        .Concat(load.Rows.Where(r => r != row).Select(r => r.Key)).Where(k => k != "").ToHashSet();
        string title = row.Sid?.Title.Trim() ?? "";
        bool shared = load.Rows.Any(r => r != row && !r.Removed && Norm(r) == p && (r.Sid?.Title.Trim() ?? "") != title);
        if (p != "" && !IsPlaceholder(p) && !shared && !taken.Contains(p)) return p;
        uint h = CommonHeader.Crc32(Encoding.UTF8.GetBytes(row.Path));
        for (int n = 0; ; n++)
        {
            string k = "U" + (h + (uint)n).ToString("X8", System.Globalization.CultureInfo.InvariantCulture);
            if (!taken.Contains(k)) return k;
        }
    }

    /// <summary>Stages a new entry and matches the disc to it; returns its key. The caller must stage for undo first.</summary>
    public static string Add(CardLoad load, GameRow row, UserEditRecord fields)
    {
        if (fields.Title.Trim() == "") throw new ArgumentException("a database entry needs a title");
        string key = KeyFor(load, row);
        var e = fields.Clone();
        e.Title = e.Title.Trim();
        e.New = true;
        load.UserEdits[key] = e;
        row.MatchOverride = key;
        return key;
    }
}
