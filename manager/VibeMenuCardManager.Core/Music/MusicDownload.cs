// Aether Card Manager, GPL-3.0-or-later.
// Fetching the menu music into the cache: room is checked first, on this PC and on the card it is meant for, before a
// byte is asked for; the file arrives as BGM.MUS.part through the app update's own range download (it goes on from the
// byte a dropped or stalled connection stopped at, and a part left by an earlier try is taken up again); its SHA-256 is
// then checked against the pin, and only a file that matches gets its name. Nothing fetched is ever run.
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Core.Music;

public static class MusicDownload
{
    /// <summary>The free bytes of the volume a folder is on (null: cannot be told, and then nothing is refused).</summary>
    public static long? Free(string dir)
    {
        try
        {
            string at = Path.GetFullPath(dir);
            while (!Directory.Exists(at) && Path.GetDirectoryName(at) is { Length: > 0 } up) at = up;
            // Windows: the volume by its root. Elsewhere a card is a folder under / (/Volumes/SD, /media/me/SD) and the
            // root would be the system disk: the folder itself is asked.
            return new DriveInfo(OperatingSystem.IsWindows() ? Path.GetPathRoot(at) ?? at : at).AvailableFreeSpace;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return null; }
    }

    static long Margin(long need) => need + Math.Max(1_000_000, need / 20);

    /// <summary>Before anything is fetched: why there is no room for the music (null: there is). On this PC the part
    /// still to come; on the card (when one is given and it does not hold the file's place already) the whole file,
    /// because a card write keeps the old copy until the new one is whole.</summary>
    public static string? SpaceProblem(MusicManifest m, MusicCache cache, string? card, Func<string, long?>? free = null)
    {
        free ??= Free;
        long pc = Margin(Math.Max(0, m.File.Size - cache.PartBytes(m.File)));
        if (cache.Find(m.File) == null && free(cache.Root) is long havePc && havePc < pc)
            return MusicText.NoRoomOnPc(pc, havePc);
        long onCard = Margin(m.File.Size);
        if (card != null && free(card) is long haveCard && haveCard < onCard)
            return MusicText.NoRoomOnCard(onCard, haveCard);
        return null;
    }

    /// <summary>The music in the cache, downloading whatever of it is not there yet: its path. A MusicException says
    /// in the player's words why not (the technical line goes to `log`); a cancel is `token`'s own
    /// OperationCanceledException, and what arrived stays for the next try.</summary>
    public static async Task<string> FetchAsync(HttpClient http, MusicManifest m, MusicCache cache, IProgress<(long Done, long Total)>? progress = null,
                                                CancellationToken token = default, AppUpdate.DownloadOptions? options = null, Action<string>? log = null)
    {
        var f = m.File;
        if (!MusicSwitch.On) throw new MusicException(MusicText.DidNotFinish);
        if (cache.Find(f) is string have) { progress?.Report((f.Size, f.Size)); return have; }
        string part = cache.PartOf(f);
        try { Directory.CreateDirectory(Path.GetDirectoryName(part)!); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { log?.Invoke(e.Message); throw new MusicException(MusicText.PcWriteFailed, e); }
        var asset = new ReleaseAsset(f.Name, m.Url, f.Size);
        for (bool again = false; ; again = true)
        {
            bool earlier;
            try { earlier = await AppUpdate.FetchAsync(http, asset, part, token, progress, options ?? AppUpdate.DownloadOptions.Default, log).ConfigureAwait(false); }
            catch (UpdateException e)
            {
                log?.Invoke(e.Message);
                throw new MusicException(e.Message.Contains("could not be written", StringComparison.Ordinal) ? MusicText.PcWriteFailed : MusicText.DidNotFinish, e);
            }
            string got = await MusicCache.HashAsync(part, token).ConfigureAwait(false);
            if (got == f.Sha256) break;
            log?.Invoke($"{f.Name}: SHA-256 {got}, pinned {f.Sha256}" + (earlier && !again ? " (it went on from an earlier part): fetched again from the start" : ""));
            Install.Installer.TryDelete(part);
            if (!earlier || again) throw new MusicException(MusicText.Damaged);
        }
        try { return cache.Accept(f); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { log?.Invoke(e.Message); throw new MusicException(MusicText.PcWriteFailed, e); }
    }
}
