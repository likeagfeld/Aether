// Aether Card Manager, GPL-3.0-or-later.
// Finds the online discs in a folder on this PC or the network that have an update, and makes them again.

namespace VibeMenuCardManager.Core.Online;

/// <summary>One disc in the folder; Update is null when it is up to date.</summary>
public sealed record LiteDisc(string Folder, string Cue, OnlineGame Game, string Md5, bool SingleBin, OnlineUpdate? Update);

public static class OnlineLiteUpdates
{
    /// <summary>The online discs below a folder, without hidden folders. A disc is matched by its match id, else by its
    /// title, as a rebuilt disc has another id.</summary>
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
                var read = LiteCover.Md5s(img, token);          // a cover in it is no difference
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

    /// <summary>Makes the disc again from the player's image and swaps it in under the old name. On any failure the old
    /// disc stays whole.</summary>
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
