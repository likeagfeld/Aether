// Aether Card Manager, GPL-3.0-or-later.
// The names of save folders and files, by the same rules as menu/src/pgsplan.c.
namespace VibeMenuCardManager.Core.Saves;

public static class SaveNames
{
    /// <summary>The save with which Aether marks the console's memory.</summary>
    public const string Marker = "VIBEMENU_PG";

    /// <summary>True for saves that belong to a menu and not to a game: Aether's, Pseudo Saturn Kai's and Satiator
    /// Rings'.</summary>
    public static bool Reserved(ReadOnlySpan<byte> name12)
    {
        Span<byte> a = stackalloc byte[12];
        if (!BupFile.NameNorm(name12, a)) return false;
        return a.SequenceEqual("VIBEMENU_PG\0"u8) || a.StartsWith("PSEUDO_"u8) || a.StartsWith("_CARTDMP"u8)
            || a.StartsWith("SAVRING"u8);
    }

    /// <summary>A save's file name: '_' for unusual characters, then ".BUP", with ~1 to ~9 before it when `taken` has the
    /// name. Null for a bad name or when all are taken.</summary>
    public static string? FileName(ReadOnlySpan<byte> name12, IReadOnlyCollection<string> taken)
    {
        Span<byte> nm = stackalloc byte[12];
        if (!BupFile.NameNorm(name12, nm)) return null;
        var b = new System.Text.StringBuilder();
        for (int n = 0; n < 11 && nm[n] != 0; n++)
        {
            byte c = nm[n];
            b.Append(c is >= (byte)'A' and <= (byte)'Z' or >= (byte)'0' and <= (byte)'9' or (byte)'_' or (byte)'-' ? (char)c : '_');
        }
        string stem = b.ToString();
        for (int i = 0; i <= 9; i++)
        {
            string f = stem + (i > 0 ? "~" + i.ToString(System.Globalization.CultureInfo.InvariantCulture) : "") + ".BUP";
            if (!taken.Any(t => Be.AsciiIEq(f, t))) return f;
        }
        return null;
    }

    /// <summary>A slot's folder; slot 0 is the game's own. `productOnly` leaves out the areas. Null for a bad id or a slot
    /// above 9.</summary>
    public static string? SlotDir(string gid, int slot, bool productOnly = false)
    {
        if (slot is < 0 or > 9) return null;
        string? f = GameId.Dir(gid);
        if (f == null) return null;
        if (productOnly && f.IndexOf('[') is int b and >= 0) f = f[..b];
        return "SAVES/" + f + (slot > 0 ? "/0" + slot.ToString(System.Globalization.CultureInfo.InvariantCulture) : "");
    }

    /// <summary>The folder without areas; null when the id has none.</summary>
    public static string? ProductDir(string gid)
    {
        string? f = GameId.Dir(gid);
        return f == null || !f.Contains('[') ? null : SlotDir(gid, 0, productOnly: true);
    }
}
