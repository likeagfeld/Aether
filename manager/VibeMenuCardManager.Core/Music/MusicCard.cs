// Aether Card Manager, GPL-3.0-or-later.
// Puts the menu music on a card (/aether/MUSIC/BGM.MUS), with an install or alone. A card without it works all the same.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Music;

public sealed class MusicCard
{
    public static string FileOn(string card) => Path.Combine(card, "aether", "MUSIC", MusicManifest.FileName);

    /// <summary>True when the card has the right music; a copy not seen before is read whole once.</summary>
    public static bool Has(string card, MusicFile f, MusicCache cache)
    {
        string p = FileOn(card);
        try
        {
            if (!File.Exists(p) || new FileInfo(p).Length != f.Size) return false;
            if (cache.KnownOnCard(p, f)) return true;
            if (MusicCache.HashAsync(p, default).GetAwaiter().GetResult() != f.Sha256) return false;
            cache.RememberCard(p, f);
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>Adds the music from this PC to an install, unless the card has it or has no room: then the card is prepared
    /// without it.</summary>
    public static InstallSources ForInstall(InstallSources src, string card, long freeBytes)
    {
        if (src.Music != null || MusicManifest.Current is not { } m) return src;
        var cache = MusicCache.Default;
        if (cache.Find(m.File) is not string cached || Has(card, m.File, cache)) return src;
        // Ask the card's own folder too: except on Windows, `freeBytes` may be the system disk's.
        long free = (FreeForTests ?? MusicDownload.Free)(card) is long own ? Math.Min(freeBytes, own) : freeBytes;
        var with = src with { Music = cached };
        return Installer.PreCheck(card, with, free).Any(p => p.StartsWith("Not enough free space", StringComparison.Ordinal)) ? src : with;
    }

    static readonly AsyncLocal<Func<string, long?>?> FreeOverride = new();
    /// <summary>Tests: the card's free space.</summary>
    internal static Func<string, long?>? FreeForTests { get => FreeOverride.Value; set => FreeOverride.Value = value; }

    /// <summary>Remembers that an install since `sinceUtc` wrote the right file, so that the next update need not read
    /// it.</summary>
    public static void NoteInstalled(string card, DateTime sinceUtc)
    {
        try
        {
            if (MusicManifest.Current is not { } m) return;
            var cache = MusicCache.Default;
            var i = new FileInfo(FileOn(card));
            if (i.Exists && i.Length == m.File.Size && i.LastWriteTimeUtc >= sinceUtc.AddSeconds(-2) && cache.Find(m.File) != null)
                cache.RememberCard(i.FullName, m.File);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>Tests: called before every rename and every piece of the copy.</summary>
    internal Action<string, string>? BeforeRename;
    internal Action<long>? BeforePiece;
    /// <summary>Tests: which card the folder leads to now.</summary>
    internal Func<string>? IdentityNow;

    public string? ConfirmedIdentity { get; init; }
    public ProgressMeter? Meter { get; init; }
    public CancellationToken Cancel { get; init; }
    public Func<string, long?>? FreeSpace { get; init; }

    /// <summary>Puts the music alone on a card with Aether, and returns what could not be cleaned up. When it throws
    /// MusicException, the card is as it was.</summary>
    public static List<string> Add(string card, string source, MusicFile f, MusicCache cache, string? confirmedIdentity = null,
                                   ProgressMeter? meter = null, CancellationToken cancel = default, Func<string, long?>? free = null) =>
        new MusicCard { ConfirmedIdentity = confirmedIdentity, Meter = meter, Cancel = cancel, FreeSpace = free }.Run(card, source, f, cache);

    public List<string> Run(string card, string source, MusicFile f, MusicCache cache) => new MusicCardRun(this, card, source, f, cache).Run();
}
