// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online Diagnostics Tool: the switchboard's link test disc (online/sb/build/SBLINK, bundled at packaging),
// on every card in AetherOnlineGames under its name, so a player can run a measurement when asked. Named as
// mkonline.py names a disc it copies: "<Name>.cue" and "<Name> (Track 1).bin".
using System.Reflection;
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Online;

public static class DiagnosticsDisc
{
    public const string Code = "SBLINK";
    public const uint MatchId = 0x4C4E4B54;          // linktest's LT_MATCH ("LNKT")
    const string Folder = "AetherOnlineGames";

    public static string Name =>
        SwitchboardManifest.Embedded.Discs.FirstOrDefault(d => d.Disc == Code)?.Name ?? "Aether Online Diagnostics Tool";

    /// <summary>What Prepare, Update card and Save put on the card: the bundled disc (the test run sets null).</summary>
    internal static Func<byte[]?> Source = Bundled;
    public static byte[]? Current() => Held ? null : Source();
    /// <summary>Held (no card gets it) while the built disc is over linktest's RAM budget (online/sb/Makefile: RAM ends
    /// below 0x06070000); false: the disc that games.json lists fits.</summary>
    public const bool Held = false;

    /// <summary>The bundled disc's Track 01, or null in a build without it (a dev checkout with no online/sb build).</summary>
    public static byte[]? Bundled()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("diag/SBLINK.bin");
        if (s == null) return null;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>Puts `bin` on the card unless the copy there is already it, then removes any other AetherOnlineGames
    /// folder holding a link test disc (an older name). `write`: the caller's writer (Save's undoable one), else
    /// WriteReplace. Returns what changed, for the caller's report; nothing when `bin` is null.</summary>
    public static List<string> Ensure(Saves.CardFs fs, byte[]? bin, Action<string, byte[]>? write = null)
    {
        var steps = new List<string>();
        if (bin == null) return steps;
        write ??= fs.WriteReplace;
        string name = Name, dir = $"/{Folder}/{name}", binPath = $"{dir}/{name} (Track 1).bin", cuePath = $"{dir}/{name}.cue";
        var cue = Encoding.ASCII.GetBytes($"FILE \"{name} (Track 1).bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n");
        fs.Verify();
        bool same = !fs.Absent(binPath) && !fs.Absent(cuePath) && MD5.HashData(fs.ReadAll(binPath)).AsSpan().SequenceEqual(MD5.HashData(bin))
                    && fs.ReadAll(cuePath).AsSpan().SequenceEqual(cue);
        if (!same)
        {
            fs.MkDir($"/{Folder}");
            fs.MkDir(dir);
            write(binPath, bin);
            write(cuePath, cue);
            steps.Add($"{name}: written");
        }
        string root = fs.Host($"/{Folder}");
        foreach (var other in Directory.EnumerateDirectories(root))
        {
            string n = Path.GetFileName(other);
            if (n == name) continue;
            bool linkTest = Directory.EnumerateFiles(other, "*.cue").Any(c => Card.OnlineIndex.ReadDisc(c) is { MatchId: MatchId });
            if (!linkTest) continue;
            fs.Verify();
            Directory.Delete(other, recursive: true);
            steps.Add($"{n}: removed (the {name} replaces it)");
        }
        return steps;
    }
}
