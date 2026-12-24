// Aether Card Manager, GPL-3.0-or-later.
// Aether Online Lite's "Check for updates in a folder": the online discs in a folder on the PC or a network share (made
// earlier by the Lite tool: <folder>/<name>/<name>.cue, split or one .bin), each matched to a feed game by its payload's
// match id (OnlineIndex.ReadDisc, as OnlineUpdates.CardDiscs does on a card), else by the payload's disc title (a rebuild
// gives a game a new match id), and its Track 01 md5 (read through its cue: a single .bin's Track 01 only) compared with
// the feed's target: another md5 is an update, worded as the card's (OnlineUpdates.Text). UpdateAsync remakes the disc
// from the user's vanilla image (the same patch and checks, OnlinePatcher.PrepareFolderAsync) under the old folder's name
// and layout, then swaps it in (OnlinePatcher.CopyDisc with replace: every copy checked, the old disc kept whole on any
// failure; the old folder's other files, a BOX.TGA, come along).

namespace VibeMenuCardManager.Core.Online;

/// <param name="Folder">the disc's folder; Cue its .cue; Md5 its Track 01's; Update null when it is the feed's.</param>
public sealed record LiteDisc(string Folder, string Cue, OnlineGame Game, string Md5, bool SingleBin, OnlineUpdate? Update);

public static class OnlineLiteUpdates
{
    /// <summary>The discs under `folder` that are feed games (hidden folders left out), each with its update or none.</summary>
    public static List<LiteDisc> Find(OnlineGames list, string folder, CancellationToken token = default)
    {
        var o = new List<LiteDisc>();
        if (!Directory.Exists(folder)) return o;
        foreach (var cue in Card.OnlineIndex.Cues(folder).Order(StringComparer.OrdinalIgnoreCase))
        {
            token.ThrowIfCancellationRequested();
            if (Card.OnlineIndex.ReadDisc(cue) is not { } d) continue;
            var g = list.Games.FirstOrDefault(x => x.MatchId == d.MatchId)
                    ?? list.Games.FirstOrDefault(x => x.Title.Trim().Equals(d.Title.Trim(), StringComparison.OrdinalIgnoreCase));
            if (g == null || SourceImage.Open(cue) is not { } img) continue;
            string md5;
            try
            {
                var read = LiteCover.Md5s(img, token);          // a cover in COVER.BIN is the user's own: compared as the feed's zeros
                md5 = read.AsListed;
                OnlineCoverMemo.Note(read.Written, md5);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            bool single = img.Tracks.Count > 1 && img.Tracks.All(t => string.Equals(t.File, img.Track1.File, StringComparison.OrdinalIgnoreCase));
            string dir = Path.GetDirectoryName(cue)!;
            var update = g.TargetMd5 is string want && !string.Equals(md5, want, StringComparison.OrdinalIgnoreCase)
                ? new OnlineUpdate(g, dir, OnlineUpdates.Text(g)) : null;
            o.Add(new LiteDisc(dir, cue, g, md5, single, update));
        }
        return o;
    }

    /// <summary>The disc remade from `found` (the user's vanilla image of the same game) and swapped in for the old one,
    /// under its folder's name and in its layout; the old disc stays whole on any failure.</summary>
    public static async Task<OnlineFolderDisc> UpdateAsync(HttpClient http, LiteDisc disc, OnlineSourceFound found, PatchSources? sources = null,
                                                           CancellationToken token = default, Action<string, string>? copyFile = null,
                                                           LiteCovers? covers = null)
    {
        if ((found.Game.Disc ?? found.Game.Folder) != (disc.Game.Disc ?? disc.Game.Folder))
            throw new OnlinePatchException($"That image is {OnlineNames.For(found.Game)}, not {OnlineNames.For(disc.Game)}: nothing was changed.");
        string work = OnlinePatcher.WorkDir();
        try
        {
            var made = await OnlinePatcher.PrepareFolderAsync(http, found, work, disc.SingleBin, sources, name: Path.GetFileName(disc.Folder), token: token,
                                                                   covers: covers)
                                          .ConfigureAwait(false);
            return await Task.Run(() => OnlinePatcher.CopyDisc(made, Path.GetDirectoryName(disc.Folder)!, replace: true, token, copyFile), token)
                             .ConfigureAwait(false);
        }
        finally { OnlinePatcher.DeleteWork(work); }
    }
}
