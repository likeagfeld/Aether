// Aether Card Manager, GPL-3.0-or-later.
// Builds the card's lists and covers again after a save, from the card's own files; no release folder is needed.
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public sealed record RebuildResult(byte[] GamesDb, byte[] LibraryIdx, byte[] ArtPak, ScanResult Scan, Formats.GamesDbData Db);

public static class CardRebuilder
{
    /// <summary>`titleOverrides` are renames by path; `userEdits` go into GAMES.DB, the only place the menu reads them
    /// from. `oldArtPak` keeps covers that cannot be made again here; null when there is none.</summary>
    public static RebuildResult Run(string card, uint date, byte[] currentGamesDb, byte[]? oldArtPak,
                                    IReadOnlyDictionary<string, string> titleOverrides,
                                    IReadOnlyDictionary<string, UserEditRecord>? userEdits = null,
                                    IReadOnlyDictionary<string, string>? matchOverrides = null, Art.CoverPackData? coverPack = null,
                                    IReadOnlyList<DiscSetEdit>? discSets = null)
    {
        // a game matched by this save gets the pack's cover, as Prepare gives it
        var build = CardBuilder.Build(card, date, new BuildOptions(currentGamesDb, new Dictionary<string, string>(),
            CoversZip: null, FontPath: null, Remote: null, FolderArt: null, ArtPrefer: null, Compat: false, ForcedKeys: matchOverrides,
            CoverPack: coverPack, DiscSets: discSets));

        byte[] gamesDb = build.GamesDb;
        if (userEdits is { Count: > 0 })
        {
            var gdb = GamesDb.Read(gamesDb);
            var genres = Formats.UserEdits.ApplyAll(gdb.Records, gdb.Genres, userEdits);
            gamesDb = GamesDb.Write(gdb.Records, genres, gdb.Aliases, gdb.BuildDate);
        }

        var lib = LibraryIndex.Read(build.LibraryIdx);
        var entries = lib.Entries.Select(e =>
        {
            string t = titleOverrides.TryGetValue(e.Path, out var v) ? v : e.TitleOverride;
            return t == e.TitleOverride ? e : e with { TitleOverride = t };
        }).ToList();
        byte[] newLib = LibraryIndex.Write(entries, lib.Folders, lib.Fingerprint, date);

        byte[] newArt = oldArtPak == null ? build.ArtPak : MergeArtForward(oldArtPak, build.ArtPak, date);

        var oldDb = GamesDb.Read(currentGamesDb);
        var scan = CardScanner.Scan(new FsSource(card), oldDb.Records.Select(r => r.Key), oldDb.Aliases, date, forcedKeys: matchOverrides);
        return new RebuildResult(gamesDb, newLib, newArt, scan, GamesDb.Read(gamesDb));
    }

    /// <summary>Fills in what an entry of the new ART.PAK lacks, a cover or a Japanese title, from the old one.</summary>
    public static byte[] MergeArtForward(byte[] oldPak, byte[] newPak, uint date)
    {
        ArtPakData nd, od;
        try { nd = ArtPak.Read(newPak); } catch (Formats.FormatException) { return newPak; }
        try { od = ArtPak.Read(oldPak); } catch (Formats.FormatException) { return newPak; }
        var oldByKey = od.Entries.ToDictionary(e => (e.Key, e.Disc));
        var merged = new List<ArtEntry>();
        foreach (var e in nd.Entries)
        {
            bool square = (e.Flags & ArtPak.FSquare) != 0;
            byte[]? hero = nd.Blob(e, "hero");
            byte[]? thumb = nd.Blob(e, "thumb");
            ArtJpTitle? jp = (e.Flags & ArtPak.FJp) != 0 ? new ArtJpTitle(e.JpW, e.JpH, nd.Blob(e, "jp")!) : null;
            if ((hero == null || jp == null) && oldByKey.TryGetValue((e.Key, e.Disc), out var oe))
            {
                if (hero == null && od.Blob(oe, "hero") is byte[] oh) { hero = oh; square = (oe.Flags & ArtPak.FSquare) != 0; }
                if (thumb == null) thumb = od.Blob(oe, "thumb");
                if (jp == null && (oe.Flags & ArtPak.FJp) != 0 && od.Blob(oe, "jp") is byte[] oj) jp = new ArtJpTitle(oe.JpW, oe.JpH, oj);
            }
            merged.Add(new ArtEntry(e.Key, e.Disc, square, thumb, hero, jp, e.ManifestRow));
        }
        return ArtPak.Write(merged, date);
    }
}
