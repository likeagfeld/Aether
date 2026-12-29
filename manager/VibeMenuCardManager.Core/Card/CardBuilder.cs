// Aether Card Manager, GPL-3.0-or-later.
// Builds a card's LIBRARY.IDX, GAMES.DB and ART.PAK from its discs. Must give the same bytes as tools/omsat/cardbuild.py,
// but for the Japanese titles' bitmaps (TitleRenderer).
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public sealed record BuildOptions(
    byte[] GamesDb, IReadOnlyDictionary<string, string> JpTitles, string? CoversZip = null, string? FontPath = null,
    RemoteArt? Remote = null, IReadOnlyDictionary<string, string>? FolderArt = null, IReadOnlyDictionary<string, string>? ArtPrefer = null,
    bool Compat = true, string? LoaderCompatJson = null, string? ControllerCompatJson = null, string? SaveToolsJson = null,
    string? FolderArtBase = null,    // where a relative FolderArt path starts; null means the current directory
    IReadOnlyDictionary<string, string>? ForcedKeys = null,
    CoverPackData? CoverPack = null,  // the cover for a matched game that has none on the card
    IReadOnlyList<DiscSetEdit>? DiscSets = null,  // the player's own disc sets, merged into the detected ones
    Online.OnlineGames? OnlineGames = null)        // gives the base discs' Redump names
{
    /// <summary>Tests: the height of a Japanese title's bitmap, 16 on every card.</summary>
    internal int JpHeight { get; init; } = TitleRenderer.Height;
}

public sealed record BuildResult(byte[] LibraryIdx, byte[] GamesDb, byte[] ArtPak, string ManifestCsv, JsonObject Report);

public static class CardBuilder
{
    public static readonly string[] FolderArtNames = ["FOLDER.PNG", "FOLDER.JPG", "FOLDER.TGA"];
    public static readonly string[] ArtPreferSources = ["zip", "boxtga", "retrohead", "libretro"];

    internal static RgbaImage? TryImage(string path)
    {
        try { return RgbaImage.Decode(File.ReadAllBytes(path)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.FormatException) { return null; }
    }

    /// <summary>The order in which the cover pack's sources are tried.</summary>
    public static readonly string[] PackOrder = ["coverproject", "retrohead2d", "libretro", "retrohead3d"];

    internal static (RgbaImage Img, string Src, CoverPackEntry? Fallback)? PackCover(CoverPackData pack, string key)
    {
        var all = pack.For(key);
        foreach (var source in PackOrder)
            if (all.FirstOrDefault(x => x.Source == source) is { } entry)
            {
                try { return (RgbaImage.Decode(pack.Blob(entry)), $"COVERS.PAK:{key}:{entry.Source}", entry.FallbackRegion != "" ? entry : null); }
                catch (Exception ex) when (ex is IOException or Formats.FormatException or System.FormatException) { }
            }
        return null;
    }

    /// <summary>Reads the card and builds its files; writes nothing.</summary>
    public static BuildResult Build(string card, uint date, BuildOptions options) => new CardBuild(card, date, options).Run();

    /// <summary>The warning that Japanese titles were left out because the font is missing, else null. Every caller must
    /// show it.</summary>
    public static string? JpWarning(BuildResult r) =>
        r.Report["jp"]?["status"]?.GetValue<string>() == "SKIPPED"
            ? $"Japanese titles were not drawn: {r.Report["jp"]!["reason"]} ({r.Report["jp"]!["denominator"]}). " +
              "Reinstall Aether Card Manager to fix this."
            : r.Report["jp"]?["warning"]?.GetValue<string>() is string w      // titles too tall for the bitmap
                ? $"{w} ({string.Join(", ", r.Report["jp"]!["too_tall"]!.AsArray().Select(k => k!.GetValue<string>()))})"
                : null;

    public static void WriteTo(string outDir, BuildResult r)
    {
        Directory.CreateDirectory(outDir);
        var fs = new Saves.CardFs(outDir);
        fs.WriteReplace("/LIBRARY.IDX", r.LibraryIdx);
        fs.WriteReplace("/GAMES.DB", r.GamesDb);
        fs.WriteReplace("/ART.PAK", r.ArtPak);
        fs.WriteReplace("/manifest.csv", Encoding.UTF8.GetBytes(r.ManifestCsv));
        fs.WriteReplace("/report.json", Encoding.UTF8.GetBytes(r.Report.ToJsonString(new JsonSerializerOptions { WriteIndented = true,
            Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping })));
    }
}
