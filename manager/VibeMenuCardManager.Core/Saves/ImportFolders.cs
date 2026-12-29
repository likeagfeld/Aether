// Aether Card Manager, GPL-3.0-or-later. Folder rules: Pseudo Saturn Kai (cafe-alpha, GPL-2.0), Satiator Rings (retrohead).
// Turns the names of Kai's and Rings' save folders into ours, as menu/launcher/pgsbak.c does.
using System.Text;

namespace VibeMenuCardManager.Core.Saves;

public static class ImportFolders
{
    static bool PChar(byte c) => c is >= (byte)'A' and <= (byte)'Z' or >= (byte)'0' and <= (byte)'9' or (byte)'_' or (byte)'-';

    /// <summary>Our folder for one of theirs, cleaned as Kai does it: capitals, and '_' for other characters. Null for a
    /// name that is no game's.</summary>
    public static string? VibeFolder(string name)
    {
        byte[] s = Encoding.UTF8.GetBytes(name);
        if (s.Length == 0 || s[0] == (byte)'_' || s[0] == (byte)'[') return null;
        var o = new List<byte>();
        int i = 0;
        for (; i < s.Length && s[i] != (byte)'['; i++)
        {
            byte c = s[i] is >= (byte)'a' and <= (byte)'z' ? (byte)(s[i] - 32) : s[i];
            if (o.Count >= GameId.Product) return null;
            o.Add(PChar(c) ? c : (byte)'_');
        }
        int n = o.Count;
        while (n > 0 && o[n - 1] == (byte)'_' && s[n - 1] == (byte)' ') n--;    // Kai drops spaces at the end first
        if (n == 0) return null;
        o.RemoveRange(n, o.Count - n);
        if (i < s.Length)                                                          // s[i] == '['
        {
            o.Add((byte)'[');
            int a = 0;
            for (i++; i < s.Length && s[i] is >= (byte)'A' and <= (byte)'Z' && a < GameId.Areas; i++, a++) o.Add(s[i]);
            if (a == 0 || i >= s.Length || s[i] != (byte)']' || i + 1 != s.Length) return null;
            o.Add((byte)']');
        }
        return Encoding.ASCII.GetString(o.ToArray());
    }

    /// <summary>The number in "[SLOTnn]"; 0 for any other name.</summary>
    public static int RingsSlot(string n) =>
        n.Length == 8 && n.StartsWith("[SLOT", StringComparison.Ordinal) && char.IsAsciiDigit(n[5]) && char.IsAsciiDigit(n[6])
        && n[7] == ']' ? (n[5] - '0') * 10 + (n[6] - '0') : 0;
}
