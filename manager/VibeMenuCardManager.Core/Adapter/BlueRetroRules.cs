// Aether Card Manager, GPL-3.0-or-later.
// Which BlueRetro adapters may get our firmware. Only those the whole way there and back was tried with; anything else is
// refused in one sentence, and nothing is written to it.
using System.Text;

namespace VibeMenuCardManager.Core.Adapter;

/// <summary>What a connected BlueRetro says about itself.</summary>
public sealed record BlueRetroSelf(string Version, string Name, string Address)
{
    /// <summary>"v1.8.3" of "v1.8.3 hw1 saturn".</summary>
    public string Short => Version.Split(' ')[0];
}

public static class BlueRetroRules
{
    /// <summary>Read over Bluetooth: at most 23 characters of the version.</summary>
    const int Seen = 23;

    // The official Saturn files for the one-plug board, as they name themselves. From v1.9.1 on the name says it too.
    static readonly (string Version, bool Named)[] Known =
    [
        ("v1.8.3 hw1 saturn", false), ("v1.8.4 hw1 saturn", false), ("v1.9 hw1 saturn", false), ("v1.9.1 hw1 saturn", true), ("v24.04 hw1 saturn", true),
        ("v24.10 hw1 saturn", true), ("v25.01 hw1 saturn", true), ("v25.04 hw1 saturn", true), ("v25.10-beta-2-g83e989b hw1 satu", true),
    ];
    const string KnownName = "BlueRetro_hw1_saturn";

    /// <summary>Whether this version answers when asked for its name (older ones answer something else).</summary>
    public static bool TellsName(string version) => version.StartsWith("v1.9.", StringComparison.Ordinal) || version.StartsWith("v2", StringComparison.Ordinal);

    static string Cut(string s) => (s.Length > Seen ? s[..Seen] : s).TrimEnd();

    /// <summary>Null when it may be installed; else the sentence for the player.</summary>
    public static string? Refuse(BlueRetroSelf a)
    {
        string v = a.Version, all = v + " " + a.Name;
        if (all.Contains("hw2", StringComparison.OrdinalIgnoreCase)) return "This is the other kind of BlueRetro board (HW2). Our firmware doesn't fit it.";
        foreach (var (known, named) in Known)
            if (Cut(known) == v && (!named || a.Name == KnownName)) return null;
        if (all.Contains("hw1", StringComparison.OrdinalIgnoreCase) && !all.Contains("satu", StringComparison.OrdinalIgnoreCase) && !all.Contains("BlueRetro_hw1_saturn", StringComparison.Ordinal))
            return "This BlueRetro isn't the Saturn version. Our firmware is only for that one.";
        return $"This BlueRetro version ({(a.Short == "" ? "unknown" : a.Short)}) hasn't been tested with our firmware, so it can't be installed.";
    }

    /// <summary>Text from the adapter: up to the first zero, printable characters only.</summary>
    public static string Text(byte[] b)
    {
        int n = Array.IndexOf(b, (byte)0);
        var s = new StringBuilder();
        foreach (var c in n < 0 ? b : b[..n]) if (c is >= 32 and < 127) s.Append((char)c);
        return s.ToString().Trim();
    }

    public static string AddressText(byte[] b) => b.Length < 6 ? "" : string.Join(":", b.Take(6).Reverse().Select(x => x.ToString("x2")));
}
