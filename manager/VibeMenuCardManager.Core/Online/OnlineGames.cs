// Aether Card Manager, GPL-3.0-or-later.
// The online games in use: the fetched list (AetherFeed) with the discs that are only announced so far (WithSwitchboard).
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Redump">The retail disc's Redump name.</param>
/// <param name="Tosec">The name of a TOSEC .iso that holds the same Track 01.</param>
public sealed record OnlineBase(string Product, string Region, string Version, string? Redump = null, string? Tosec = null,
                                long Track01Size = 0, uint? Track01Crc = null);

/// <param name="File">The patched track's file name.</param>
public sealed record OnlinePatch(string Url, uint PatchCrc, uint SourceCrc, long SourceSize, uint TargetCrc, long TargetSize, string File);

/// <summary>Finds a listed game in GAMES.DB by its base disc's product code, with the scan's own matcher.</summary>
public static class OnlineGameNames
{
    public static (string? Key, string? Title) Resolve(OnlineGame g, Formats.GamesDbData? db)
    {
        if (db == null || g.Base.FirstOrDefault() is not { } b) return (null, null);
        var m = new Match.Matcher(db.Records.Select(r => r.Key), db.Aliases).Match(b.Product, b.Region);
        if (m.Key is not string key) return (null, null);
        var rec = db.Records.FirstOrDefault(r => r.Key == key);
        return (key, rec?.TitleEn is { Length: > 0 } t ? t : null);
    }

    /// <summary>One game for each base disc, in the list's order. Of two entries for a disc, the one with a patch comes
    /// first, then the one with more players.</summary>
    public static List<OnlineGame> OnePerDisc(IEnumerable<OnlineGame> games)
    {
        var list = games.ToList();
        var keep = list.GroupBy(g => g.Base.FirstOrDefault()?.Product ?? "\0" + g.Title)
                       .Select(grp => grp.OrderByDescending(g => g.Patches.Count > 0).ThenByDescending(g => g.Seats).First()).ToHashSet();
        return [.. list.Where(keep.Contains)];
    }
}

/// <param name="Name">The name players see, without build tags.</param>
/// <param name="ComingSoon">Only announced: shown, but it has no patch and is never made.</param>
public sealed record OnlineGame(uint MatchId, string Title, IReadOnlyList<string> TitleKeys, int Seats, int MinPlayers, int PerSaturn,
                                string Mode, string Folder, IReadOnlyList<OnlineBase> Base, IReadOnlyList<OnlinePatch> Patches,
                                string? Name = null, bool ComingSoon = false,
                                string? Hardware = null, string? TargetMd5 = null, IReadOnlyList<AetherFeedTrack>? Tracks = null, string? PatchSha256 = null,
                                string? Disc = null, string? Version = null, string? Changes = null, string? DisplayName = null,
                                bool? Lite = null, string? Played = null,
                                IReadOnlyList<uint>? RetiredIds = null);

public sealed partial class OnlineGames
{
    public required IReadOnlyList<OnlineGame> Games { get; init; }
    /// <summary>Where the list came from: "fetched", "cache", "none", or "empty" before any was read.</summary>
    public required string Origin { get; init; }
    /// <summary>Why entries of the list are not offered.</summary>
    public IReadOnlyList<string> Notes { get; init; } = [];
    /// <summary>The newest room programs, each checked and kept; AetherFeed.KeptRoom has their bytes.</summary>
    public IReadOnlyList<RoomProgram> RoomPrograms { get; init; } = [];
    /// <summary>The rows of each offered game's discs, also of a game whose patch could not be fetched: updating a lobby
    /// needs no patch.</summary>
    public IReadOnlyList<RoomGame> RoomGames { get; init; } = [];
    /// <summary>True when there is a game to make or a lobby to update.</summary>
    public bool Any => Games.Count > 0 || RoomGames.Count > 0;

    /// <summary>The list before any was read.</summary>
    public static OnlineGames Empty { get; } = new() { Games = [], Origin = "empty" };

    [GeneratedRegex(@"^[0-9a-f]{7,40}$")] internal static partial Regex CommitRe();

    /// <summary>Players per game for ONLINE.IDX: this list's first, then the built-in ones (OnlineIndex.Rules) for games it
    /// does not have.</summary>
    public (string Key, int Seats, int Min, int Per)[] Rules
    {
        get
        {
            var mine = Games.SelectMany(g => g.TitleKeys.Select(k => (Key: k.ToUpperInvariant(), g.Seats, Min: g.MinPlayers, Per: g.PerSaturn))).ToList();
            return [.. mine, .. Card.OnlineIndex.Rules.Where(r => !mine.Any(m => m.Key == r.Key))];
        }
    }

    /// <summary>Joins this list with the switchboard's own by match id: a game in both takes its numbers of players from
    /// there; one only there is added as coming soon.</summary>
    public OnlineGames WithSwitchboard(SwitchboardManifest? manifest = null)
    {
        var sb = (manifest ?? SwitchboardManifest.Embedded).Playable();
        var games = Games.Select(g => sb.TryGetValue(g.MatchId, out var d)
                                      ? g with { Seats = d.Seats, MinPlayers = d.MinPlayers, PerSaturn = d.PerSaturn } : g)
                         .Where(g => g.MinPlayers <= g.Seats).ToList();
        var ours = Games.Select(g => g.MatchId).ToHashSet();
        // a disc rebuilt since this program was made has another id: it is still the listed game, not a second one
        var discs = Games.Where(g => g.Disc != null).Select(g => g.Disc!).ToHashSet(StringComparer.Ordinal);
        foreach (var d in sb.Values.Where(d => !ours.Contains(d.MatchId) && !discs.Contains(d.Disc)))
            games.Add(new OnlineGame(d.MatchId, d.DiscTitle is { Length: > 0 } t ? t : d.Name, [], d.Seats, d.MinPlayers, d.PerSaturn, d.Method,
                                     d.Disc, [], [], d.Name, ComingSoon: true));
        return new OnlineGames { Games = games, Origin = Origin, Notes = Notes, RoomPrograms = RoomPrograms, RoomGames = RoomGames };
    }
}
