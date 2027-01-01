// Aether Card Manager, GPL-3.0-or-later.
// Puts the Aether Online Diagnostics Tool, our link test disc (online/sb/build/SBLINK), on every card.
namespace VibeMenuCardManager.Core.Online;

public static class DiagnosticsDisc
{
    public const string Code = "SBLINK";
    public const uint MatchId = 0x4C4E4B54;          // linktest's own match id (LT_MATCH, "LNKT")

    public static string Name =>
        SwitchboardManifest.Embedded.Discs.FirstOrDefault(d => d.Disc == Code)?.Name ?? "Aether Online Diagnostics Tool";

    /// <summary>Where the disc comes from; the tests set this to give none.</summary>
    internal static Func<byte[]?> Source = Bundled;
    public static byte[]? Current() => Held ? null : Source();
    /// <summary>Set this to true to keep the disc off cards while it does not fit the console's memory (the limit in
    /// online/sb/Makefile).</summary>
    public const bool Held = false;

    /// <summary>The disc's Track 01, or null in a build without it.</summary>
    public static byte[]? Bundled() => CardDisc.Embedded("diag/SBLINK.bin");

    /// <summary>Writes the disc unless the card has it already, and removes copies under an older name. `write` and
    /// `makeFolder` are a save's own, which can be undone. Returns what changed.</summary>
    public static List<string> Ensure(Saves.CardFs fs, byte[]? bin, Action<string, byte[]>? write = null,
                                      Action<string>? makeFolder = null)
    {
        var steps = new List<string>();
        if (bin == null) return steps;
        write ??= fs.WriteReplace;
        makeFolder ??= fs.MkDir;
        string name = Name;
        if (CardDisc.Put(fs, name, bin, write, makeFolder)) steps.Add($"{name}: written");
        string root = fs.Host($"/{CardDisc.Folder}");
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
