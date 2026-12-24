// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games in use: R11's feed (AetherFeed: switchboard main's aether/games.json and its patches, kept in
// the app-data folder), joined with the vendored switchboard's manifest for its coming-soon discs (WithSwitchboard). The
// app bundles no games list and no patch (the user, 2026-12-11: one source of truth).
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Redump">the retail disc's name (the feed's source.release); Tosec: a TOSEC name whose ISO is its Track 01's
/// user data; Track01Size/Track01Crc: the retail Track 01's.</param>
public sealed record OnlineBase(string Product, string Region, string Version, string? Redump = null, string? Tosec = null,
                                long Track01Size = 0, uint? Track01Crc = null);

/// <param name="File">the patched track's file name in the game's folder.</param>
public sealed record OnlinePatch(string Url, uint PatchCrc, uint SourceCrc, long SourceSize, uint TargetCrc, long TargetSize, string File);

/// <summary>A games-list game as the library knows it: its base disc's GAMES.DB key (the scanner's own matcher, so Sega's
/// "MK-81070" is the database's "81070") and the database's title ("Saturn Bomberman", "Keriotosse!").</summary>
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

    /// <summary>The games a user picks from: one a base disc (a disc with two entries, as KERIOTOSSE and KERIOTOSSE 4P,
    /// shows the one with a published patch, else the one with the most seats), in the list's order.</summary>
    public static List<OnlineGame> OnePerDisc(IEnumerable<OnlineGame> games)
    {
        var list = games.ToList();
        var keep = list.GroupBy(g => g.Base.FirstOrDefault()?.Product ?? "\0" + g.Title)
                       .Select(grp => grp.OrderByDescending(g => g.Patches.Count > 0).ThenByDescending(g => g.Seats).First()).ToHashSet();
        return [.. list.Where(keep.Contains)];
    }
}

/// <param name="Name">the list's display name for the disc (optional "name"): the title ONLINE.IDX shows first
/// (Card/OnlineIndex.Lines), so a disc shows "Die Hard Arcade", not its build tag or its base disc's library title.
/// ComingSoon: a disc only switchboard's manifest lists (no Aether patch yet): shown, never made, never naming ONLINE.IDX.</param>
public sealed record OnlineGame(uint MatchId, string Title, IReadOnlyList<string> TitleKeys, int Seats, int MinPlayers, int PerSaturn,
                                string Mode, string Folder, IReadOnlyList<OnlineBase> Base, IReadOnlyList<OnlinePatch> Patches,
                                string? Name = null, bool ComingSoon = false,
                                string? Hardware = null, string? TargetMd5 = null, IReadOnlyList<AetherFeedTrack>? Tracks = null, string? PatchSha256 = null,
                                string? Disc = null, string? Version = null, string? Changes = null, string? DisplayName = null,
                                bool? Lite = null, string? Played = null,
                                IReadOnlyList<uint>? RetiredIds = null /* its older discs' match ids, newest first (OnlineRetired) */);   /* the feed's played date */   /* the feed's lite (OnlineLite) */   /* the feed's display_name */   /* the feed's disc name, version and changes */   /* R11's feed: proven | untested, the patched Track 01's md5, every retail track's md5 */

public sealed partial class OnlineGames
{
    public required IReadOnlyList<OnlineGame> Games { get; init; }
    /// <summary>"fetched", "cache" or "none" (AetherFeed), "empty" before any.</summary>
    public required string Origin { get; init; }
    /// <summary>Why a feed entry is not offered (not ready, another compat, a patch that did not check).</summary>
    public IReadOnlyList<string> Notes { get; init; } = [];
    /// <summary>The room programs that are some game's newest (the feed's room_programs), each checked and kept
    /// (AetherFeed.KeptRoom has its bytes); one that could not be checked is not here.</summary>
    public IReadOnlyList<RoomProgram> RoomPrograms { get; init; } = [];
    /// <summary>The feed's rows of each game's discs (AetherFeed.ReadRooms), for every game the feed offers: also one
    /// whose patch could not be fetched and so is not in Games (a disc on the card needs no patch to be updated).</summary>
    public IReadOnlyList<RoomGame> RoomGames { get; init; } = [];
    /// <summary>The list holds something to work with: a game to make, or a game's rows (a disc on a card can take
    /// its lobby update without the game's patch being on this computer).</summary>
    public bool Any => Games.Count > 0 || RoomGames.Count > 0;

    /// <summary>No games: the list before the feed is read (and with no feed at all).</summary>
    public static OnlineGames Empty { get; } = new() { Games = [], Origin = "empty" };

    [GeneratedRegex(@"^[0-9a-f]{7,40}$")] internal static partial Regex CommitRe();

    /// <summary>(title key, seats, min players, per Saturn) for ONLINE.IDX: this list's games first, then the built-in
    /// table's keys this list does not have (OnlineIndex.Rules), so a list without a game never loses its seats.</summary>
    public (string Key, int Seats, int Min, int Per)[] Rules
    {
        get
        {
            var mine = Games.SelectMany(g => g.TitleKeys.Select(k => (Key: k.ToUpperInvariant(), g.Seats, Min: g.MinPlayers, Per: g.PerSaturn))).ToList();
            return [.. mine, .. Card.OnlineIndex.Rules.Where(r => !mine.Any(m => m.Key == r.Key))];
        }
    }

    /// <summary>This list joined with switchboard's manifest on match id (SwitchboardManifest): an entry the manifest has
    /// takes its seats, min players and players per Saturn; every other manifest disc (lockstep or relay) is added after
    /// ours as coming soon, by its manifest name, with no title keys (ONLINE.IDX's seats for it stay the built-in
    /// table's) and no patch.</summary>
    public OnlineGames WithSwitchboard(SwitchboardManifest? manifest = null)
    {
        var sb = (manifest ?? SwitchboardManifest.Embedded).Playable();
        var games = Games.Select(g => sb.TryGetValue(g.MatchId, out var d)
                                      ? g with { Seats = d.Seats, MinPlayers = d.MinPlayers, PerSaturn = d.PerSaturn } : g)
                         .Where(g => g.MinPlayers <= g.Seats).ToList();
        var ours = Games.Select(g => g.MatchId).ToHashSet();
        // a disc the feed has under another id (rebuilt since this program was made) is the feed's game, not a second row
        var discs = Games.Where(g => g.Disc != null).Select(g => g.Disc!).ToHashSet(StringComparer.Ordinal);
        foreach (var d in sb.Values.Where(d => !ours.Contains(d.MatchId) && !discs.Contains(d.Disc)))
            games.Add(new OnlineGame(d.MatchId, d.DiscTitle is { Length: > 0 } t ? t : d.Name, [], d.Seats, d.MinPlayers, d.PerSaturn, d.Method,
                                     d.Disc, [], [], d.Name, ComingSoon: true));
        return new OnlineGames { Games = games, Origin = Origin, Notes = Notes, RoomPrograms = RoomPrograms, RoomGames = RoomGames };
    }
}
