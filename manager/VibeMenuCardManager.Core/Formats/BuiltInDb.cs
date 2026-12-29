// Aether Card Manager, GPL-3.0-or-later.
// The GAMES.DB built into this program, for looking up games the card's own does not have. A build without build/db has none.
using System.Reflection;

namespace VibeMenuCardManager.Core.Formats;

public static class BuiltInDb
{
    public static byte[]? Bytes()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("GAMES.DB");
        if (s == null) return null;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>Null when this build has none or it cannot be read.</summary>
    public static GamesDbData? Load()
    {
        if (Bytes() is not byte[] b) return null;
        try { return GamesDb.Read(b); }
        catch (FormatException) { return null; }
    }
}
