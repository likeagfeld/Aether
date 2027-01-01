// Aether Card Manager, GPL-3.0-or-later.
// A tool disc of ours in AetherOnlineGames, written the way mkonline.py names a disc it copies.
using System.Reflection;
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Online;

static class CardDisc
{
    public const string Folder = "AetherOnlineGames";

    public static string Dir(string name) => $"/{Folder}/{name}";

    /// <summary>An embedded file, or null in a build without it.</summary>
    public static byte[]? Embedded(string resource)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource);
        if (s == null) return null;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>Writes the disc unless the card has it already; true when it was written.</summary>
    public static bool Put(Saves.CardFs fs, string name, byte[] bin, Action<string, byte[]> write, Action<string> makeFolder)
    {
        string dir = Dir(name), binPath = $"{dir}/{name} (Track 1).bin", cuePath = $"{dir}/{name}.cue";
        var cue = Encoding.ASCII.GetBytes($"FILE \"{name} (Track 1).bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n");
        fs.Verify();
        if (!fs.Absent(binPath) && !fs.Absent(cuePath) && MD5.HashData(fs.ReadAll(binPath)).AsSpan().SequenceEqual(MD5.HashData(bin))
            && fs.ReadAll(cuePath).AsSpan().SequenceEqual(cue)) return false;
        makeFolder(dir);
        write(binPath, bin);
        write(cuePath, cue);
        return true;
    }
}
