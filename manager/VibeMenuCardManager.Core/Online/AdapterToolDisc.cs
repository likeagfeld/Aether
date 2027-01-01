// Aether Card Manager, GPL-3.0-or-later.
// Puts the Aether WiFi Adapter Tool (online/sb/build.sh's SBADAPT) on every card: the adapter's update, and the way back to BlueRetro.
namespace VibeMenuCardManager.Core.Online;

/// <summary>The disc has no online game's data: it is in no room and in no list of games.</summary>
public static class AdapterToolDisc
{
    public const string Name = "Aether WiFi Adapter Tool";
    public const string Product = "SB-ADAPT";        // the menu starts it without a room (menu/src/browse.h)

    /// <summary>Where the disc comes from; the tests set this to give none.</summary>
    internal static Func<byte[]?> Source = Bundled;
    public static byte[]? Current() => Source();
    /// <summary>The disc's Track 01, or null in a build without it.</summary>
    public static byte[]? Bundled() => CardDisc.Embedded("diag/SBADAPT.bin");

    /// <summary>Writes the disc unless the card has it already, and its cover where the folder has none. Returns what changed.</summary>
    public static List<string> Ensure(Saves.CardFs fs, byte[]? bin, Action<string, byte[]>? write = null, Action<string>? makeFolder = null)
    {
        var steps = new List<string>();
        if (bin == null) return steps;
        write ??= fs.WriteReplace;
        if (CardDisc.Put(fs, Name, bin, write, makeFolder ?? fs.MkDir)) steps.Add($"{Name}: written");
        string box = CardDisc.Dir(Name) + "/BOX.TGA";
        if (fs.Absent(box) && CardDisc.Embedded("adapter_tool_box.png") is byte[] png)
        {
            write(box, Art.TgaEncoder.Encode(Art.RgbaImage.Decode(png)));
            steps.Add($"{Name}: cover written");
        }
        return steps;
    }
}
