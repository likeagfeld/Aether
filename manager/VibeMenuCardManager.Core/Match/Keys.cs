// Aether Card Manager, GPL-3.0-or-later.
// Brings product codes into one form, by the same rule as tools/omsat/keys.py.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Match;

public static partial class Keys
{
    [GeneratedRegex("\\([^)]*\\)")] private static partial Regex Paren();
    [GeneratedRegex("\\s+")] private static partial Regex Ws();
    [GeneratedRegex("-(50|18)$")] private static partial Regex Pal();

    /// <summary>The first line without (groups) and spaces, in capitals, at most 16 characters.</summary>
    public static string Normalise(string s)
    {
        string first = s.Replace("\r", "\n").Split('\n', 2)[0];
        string t = Ws().Replace(Paren().Replace(first, ""), "").ToUpperInvariant();
        return t.Length > 16 ? t[..16] : t;
    }

    public static bool IsPalSuffixed(string key) => Pal().IsMatch(key);
}
