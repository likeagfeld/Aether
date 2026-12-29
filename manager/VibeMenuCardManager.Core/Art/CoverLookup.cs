// Aether Card Manager, GPL-3.0-or-later.
// Finds the cover ART.PAK has for a game.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Art;

public static class CoverLookup
{
    /// <summary>The entry for this disc, else the one for all discs (disc 0), else null.</summary>
    static ArtKeyEntry? Entry(ArtPakData? pak, string key, int disc)
    {
        if (pak == null || key == "") return null;
        return pak.Entries.FirstOrDefault(x => x.Key == key && x.Disc == disc) ?? pak.Entries.FirstOrDefault(x => x.Key == key && x.Disc == 0);
    }

    /// <summary>True when there is a cover. Reads only flags, so it is quick enough for every row.</summary>
    public static bool HasCover(ArtPakData? pak, string key, int disc) =>
        Entry(pak, key, disc) is { } e && (e.Flags & (ArtPak.FHero | ArtPak.FThumb)) != 0;

    /// <summary>The large cover, else the small one, else null. It is decoded here: call it only for rows that are on
    /// screen.</summary>
    public static RgbaImage? FromArtPak(ArtPakData? pak, string key, int disc)
    {
        if (Entry(pak, key, disc) is not { } e) return null;
        if (pak!.Blob(e, "hero") is byte[] hero) return CoverEncoder.DecodeRgb555(hero, e.HeroW, e.HeroH);
        if (pak.Blob(e, "thumb") is byte[] thumb) return CoverEncoder.DecodeRgb555(thumb, e.ThumbW, e.ThumbH);
        return null;
    }
}
