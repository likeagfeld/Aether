// Aether Card Manager, GPL-3.0-or-later.
// CardBuild: the cover of every matched game, and the sources it can come from.
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardBuild
{
    /// <param name="Counter">The count in the report that goes up for it.</param>
    /// <param name="Source">Its source as the manifest names it.</param>
    sealed record Cover(RgbaImage Image, int Disc, string Counter, string Source, string File);

    CoverZip? _coverZip;
    JsonObject _coverCounts = [];
    readonly JsonArray _coverPerTitle = [];
    readonly List<string> _rejectedCovers = [];
    readonly Dictionary<string, List<string>> _listNames = [];         // a game's Redump names in the online games' list
    readonly Dictionary<string, List<GameRecord>> _sameTitle = [];     // by ComparableTitle

    bool HasRemote => _options.Remote != null;

    void StartCoverCounts()
    {
        _coverCounts = new JsonObject { ["zip"] = 0, ["box_tga"] = 0, ["none"] = 0, ["box_tga_unreadable"] = 0 };
        if (HasRemote)
        {
            _coverCounts["zip_title"] = 0;
            _coverCounts["retrohead"] = 0;
            _coverCounts["libretro"] = 0;
            _coverCounts["region_fallback"] = 0;
            _coverCounts["generated"] = 0;
        }
        if (_options.CoverPack != null) _coverCounts["cover_pack"] = 0;
    }

    void Count(string counter) => _coverCounts[counter] = _coverCounts[counter]!.GetValue<int>() + 1;

    void NoteTitle(LibEntry entry, string source, string file) =>
        _coverPerTitle.Add(new JsonObject { ["path"] = entry.Path, ["key"] = entry.Key, ["source"] = source, ["file"] = file });

    void ReadListNames()
    {
        foreach (var game in (_options.OnlineGames ?? Online.OnlineGames.Empty).Games)
            foreach (var disc in game.Base)
                if (disc.Redump is { } redump && Online.OnlineGameNames.Resolve(game with { Base = [disc] }, _db).Key is string key)
                {
                    if (!_listNames.TryGetValue(key, out var names)) _listNames[key] = names = [];
                    if (!names.Contains(redump)) names.Add(redump);
                }
    }

    void IndexTitles()
    {
        foreach (var record in _db.Records)
        {
            var title = ComparableTitle(record.TitleEn);
            if (!_sameTitle.TryGetValue(title, out var records)) _sameTitle[title] = records = [];
            records.Add(record);
        }
    }

    /// <summary>A title for comparing: small letters, single spaces, no other signs, and no leading "the".</summary>
    static string ComparableTitle(string title)
    {
        var words = new string([.. title.ToLowerInvariant().Select(c => char.IsLetterOrDigit(c) ? c : ' ')]).Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return string.Join(' ', words.Length > 0 && words[0] == "the" ? words[1..] : words);
    }

    void AddGameCovers()
    {
        // A folder's BOX.TGA is a game's own cover when its loose images are one game; when several games share the folder
        // it is only the last resort.
        var looseGames = _scan.Entries.Where(e => e.FolderId != 0 && IsLoose(e)).GroupBy(e => e.FolderId)
                                      .ToDictionary(g => g.Key, g => g.Select(e => e.Key != "" ? e.Key : e.Path).Distinct().Count());
        foreach (var entry in _matched)
        {
            bool ownBox = (!IsLoose(entry) || looseGames.GetValueOrDefault(entry.FolderId) == 1) && entry.HasBox;
            AddGameCover(entry, ownBox);
        }
        _coverCounts["denominator"] = $"{_matched.Count} matched images";
    }

    bool IsLoose(LibEntry entry) => ParentPath(entry.Path) == _scan.Folders[entry.FolderId].Path;

    // The order must be the menu's own: a game's own BOX.TGA first, a shared folder's last. ArtPrefer "boxtga" follows the
    // same rule.
    void AddGameCover(LibEntry entry, bool ownBox)
    {
        var record = _recordByKey.GetValueOrDefault(entry.Key);
        string? preferred = _options.ArtPrefer?.GetValueOrDefault(entry.Key) ?? (ownBox ? "boxtga" : null);
        if (preferred != null && CoverFrom(preferred, preferred == "boxtga" ? entry with { HasBox = ownBox } : entry, record) is Cover first)
        {
            AddCover(entry, first);
            return;
        }
        if (preferred == "boxtga" && ownBox)   // counted once as unreadable, then the other sources are tried
        {
            Count("box_tga_unreadable");
            entry = entry with { HasBox = false };
        }
        if (AddZipCover(entry)) return;
        if (entry.HasBox) AddSharedBoxCover(entry);
        else if ((PackedCover(entry) ?? RemoteCover(entry, record) ?? OtherRegionCover(record)) is Cover other) AddCover(entry, other);
        else
        {
            Count("none");
            NoteTitle(entry, "NONE", "");
        }
    }

    void AddCover(LibEntry entry, Cover cover)
    {
        ArtFor(entry.Key, cover.Disc, cover.Source, cover.File, CoverTransform).Hero ??= cover.Image;
        Count(cover.Counter);
        NoteTitle(entry, cover.Source, cover.File);
    }

    /// <summary>The cover from one of CardBuilder.ArtPreferSources, or null when it has none.</summary>
    Cover? CoverFrom(string source, LibEntry entry, GameRecord? record)
    {
        switch (source)
        {
            case "zip":
                if (_coverZip == null) return null;
                string? member = ZipMemberByName(entry);
                bool byTitle = false;
                if (member == null && !entry.HasBox && HasRemote && record != null)
                {
                    member = ZipMemberByTitle(record);
                    byTitle = member != null;
                }
                if (member == null) return null;
                return new Cover(_coverZip.Image(member), CoverZip.DiscOf(member), byTitle ? "zip_title" : "zip", "coverproject" + (byTitle ? " (by title)" : ""), member);
            case "boxtga":
                if (!entry.HasBox) return null;
                var boxImage = CardBuilder.TryImage(BoxFile(entry.Path));
                return boxImage == null ? null : new Cover(boxImage, 0, "box_tga", "user", BoxCardPath(entry.Path));
            case "retrohead":
                if (_options.Remote == null) return null;
                var (retrohead, retroheadFile) = _options.Remote.RetroheadCover(entry.Key);
                return retrohead == null ? null : new Cover(retrohead, 0, "retrohead", "retrohead", retroheadFile!);
            case "libretro":
                if (_options.Remote == null || record == null) return null;
                var (libretro, libretroFile) = _options.Remote.LibretroCover(record.TitleEn, record.RegionFlags);
                return libretro == null ? null : new Cover(libretro, 0, "libretro", "libretro", libretroFile!);
        }
        return null;
    }

    bool AddZipCover(LibEntry entry)
    {
        string? member = _coverZip != null ? ZipMemberByName(entry) : null;
        bool byTitle = false;
        if (member == null && !entry.HasBox)
        {
            member = ZipMemberByListOrTitle(entry);
            byTitle = member != null;
        }
        if (member == null) return false;
        ArtFor(entry.Key, CoverZip.DiscOf(member), "coverproject", member, CoverTransform).Hero ??= _coverZip!.Image(member);
        Count(byTitle ? "zip_title" : "zip");
        NoteTitle(entry, "coverproject" + (byTitle ? " (by title)" : ""), member);
        return true;
    }

    /// <summary>The cover zip's file named as the image, else as the folder it is in.</summary>
    string? ZipMemberByName(LibEntry entry)
    {
        var (name, parent) = NameAndFolder(entry.Path);
        return _coverZip!.Find(name) ?? (parent != "" ? _coverZip.Find(parent) : null);
    }

    string? ZipMemberByTitle(GameRecord record)
    {
        foreach (var region in RemoteArt.RegionNames(record.RegionFlags))
            if (_coverZip!.Find(RemoteArt.ZipTitleStem(record.TitleEn, region)) is string member) return member;
        return null;
    }

    // The list's Redump name is tried before the GAMES.DB title, which can be another edition's: T-4511G is titled as
    // Gungriffon II's link-cable box, which has no cover.
    string? ZipMemberByListOrTitle(LibEntry entry)
    {
        if (_coverZip == null || !_recordByKey.TryGetValue(entry.Key, out var record) || !HasRemote) return null;
        foreach (var name in _listNames.GetValueOrDefault(entry.Key) ?? [])
            if (_coverZip.Find(name.Replace('\'', '_')) is string member) return member;
        return ZipMemberByTitle(record);
    }

    /// <summary>The BOX.TGA of a folder with several games.</summary>
    void AddSharedBoxCover(LibEntry entry)
    {
        var image = CardBuilder.TryImage(BoxFile(entry.Path));
        if (image == null)
        {
            Count("box_tga_unreadable");
            Count("none");
            return;
        }
        AddCover(entry, new Cover(image, 0, "box_tga", "user", BoxCardPath(entry.Path)));
    }

    static Cover CoverWithNote(RgbaImage image, string source, string file, string note) => new(image, 0, source, source + note, file);

    Cover? PackedCover(LibEntry entry)
    {
        if (_options.CoverPack == null || CardBuilder.PackCover(_options.CoverPack, entry.Key) is not var (image, file, fallback)) return null;
        string note = fallback != null ? $" (fallback_region {fallback.FallbackRegion}, from {fallback.FallbackFrom})" : "";
        return CoverWithNote(image, "cover_pack", file, note);
    }

    Cover? RemoteCover(LibEntry entry, GameRecord? record)
    {
        if (_options.Remote == null) return null;
        var (image, file) = _options.Remote.RetroheadCover(entry.Key);
        string source = "retrohead";
        if (image == null && file != null) _rejectedCovers.Add(file);
        if (image == null && record != null)
        {
            (image, file) = _options.Remote.LibretroCover(record.TitleEn, record.RegionFlags);
            source = "libretro";
        }
        return image == null ? null : new Cover(image, 0, source, source, file!);
    }

    /// <summary>A game without a cover of its own region takes the same title's from US, then JP, then EU. Only another
    /// record of exactly the same title counts.</summary>
    Cover? OtherRegionCover(GameRecord? record)
    {
        if (record == null || _options.Remote == null) return null;
        foreach (char letter in "UJE")
        {
            if (HasRegion(record.RegionFlags, letter)) continue;
            var candidates = new List<GameRecord> { record };
            candidates.AddRange(_sameTitle.GetValueOrDefault(ComparableTitle(record.TitleEn), []).Where(x => x.Key != record.Key && HasRegion(x.RegionFlags, letter))
                                          .OrderBy(x => x.Key, StringComparer.Ordinal));
            foreach (var candidate in candidates)
                if (CoverOfRegion(candidate, letter, retrohead: candidate != record) is var (image, file))
                    return CoverWithNote(image, "region_fallback", file, $" (fallback_region {letter}, from {candidate.Key})");
        }
        return null;
    }

    (RgbaImage Image, string File)? CoverOfRegion(GameRecord record, char letter, bool retrohead)
    {
        string region = letter switch { 'U' => "USA", 'J' => "Japan", _ => "Europe" };
        if (_coverZip?.Find(RemoteArt.ZipTitleStem(record.TitleEn, region)) is string member) return (_coverZip.Image(member), member);
        if (retrohead && _options.Remote!.RetroheadCover(record.Key) is ({ } retroheadImage, { } retroheadFile)) return (retroheadImage, retroheadFile);
        if (_options.Remote!.LibretroCover(record.TitleEn, RegionFlag(letter)) is ({ } libretroImage, { } libretroFile)) return (libretroImage, libretroFile);
        return null;
    }

    static int RegionFlag(char letter) => 1 << "JTUEB".IndexOf(letter);
    static bool HasRegion(int flags, char letter) => (flags & RegionFlag(letter)) != 0;

    static string ParentPath(string path) => path.LastIndexOf('/') is int i and >= 0 ? path[..i] : "";

    static (string Name, string Folder) NameAndFolder(string path)
    {
        string parent = ParentPath(path);
        return (path[(path.LastIndexOf('/') + 1)..], parent[(parent.LastIndexOf('/') + 1)..]);
    }

    string BoxFile(string path) => Path.Combine(_card, ParentPath(path).Replace('/', Path.DirectorySeparatorChar), "BOX.TGA");
    static string BoxCardPath(string path) => (ParentPath(path) == "" ? "." : ParentPath(path)) + "/BOX.TGA";
}
