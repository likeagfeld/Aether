// Aether Card Manager, GPL-3.0-or-later. The folder rule is Pseudo Saturn Kai's (cafe-alpha, GPL-2.0).
// A game's id from its disc header, "MK-81214@UT", and its save folder, "MK-81214[UT]"; as in menu/src/gameid.c.
namespace VibeMenuCardManager.Core.Saves;

public static class GameId
{
    public const int Product = 10, Areas = 8;

    static bool IdChar(byte c) => c is >= (byte)'A' and <= (byte)'Z' or >= (byte)'0' and <= (byte)'9' or (byte)'-' or (byte)'_';

    /// <summary>The id; null when the disc has no product code.</summary>
    public static string? Ini(ReadOnlySpan<byte> product10, ReadOnlySpan<byte> areas10)
    {
        var o = new System.Text.StringBuilder();
        for (int n = 0; n < Product && n < product10.Length && product10[n] > (byte)' '; n++)
        {
            byte c = product10[n];
            if (c is >= (byte)'a' and <= (byte)'z') c -= 32;
            o.Append(IdChar(c) ? (char)c : '_');
        }
        if (o.Length == 0) return null;
        o.Append('@');
        for (int i = 0, k = 0; i < 10 && i < areas10.Length && areas10[i] != 0 && k < Areas; i++)
            if (areas10[i] is >= (byte)'A' and <= (byte)'Z') { o.Append((char)areas10[i]); k++; }
        return o.ToString();
    }

    /// <summary>True for a well-formed id.</summary>
    public static bool Check(string id)
    {
        int p = 0, k = 0;
        while (p < id.Length && IdChar((byte)id[p]) && id[p] < 128) p++;
        if (p == 0 || p > Product || p >= id.Length || id[p] != '@') return false;
        while (p + 1 + k < id.Length && id[p + 1 + k] is >= 'A' and <= 'Z') k++;
        return k <= Areas && p + 1 + k == id.Length;
    }

    /// <summary>The id's save folder; "MK-81214@" gives "MK-81214". Null when it is no id.</summary>
    public static string? Dir(string id)
    {
        if (!Check(id)) return null;
        int at = id.IndexOf('@');
        return at == id.Length - 1 ? id[..at] : id[..at] + "[" + id[(at + 1)..] + "]";
    }
}
