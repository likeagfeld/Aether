// Aether Card Manager, GPL-3.0-or-later.
// The menu music on a card: /aether/MUSIC/BGM.MUS, where the menu reads it and the installer has always put it.
//   - ForInstall: a card preparation or update takes the cached music along in the installer's own transaction
//     (Install/Installer.cs: staged, renamed into place, undone on failure), unless the card holds that file already.
//   - Add: the music alone onto a card that has Aether, in the same three steps and with the same transient names:
//     the copy is staged as BGM.MUS.omsat-new (written through, its SHA-256 worked out as it goes; Cancel is honoured
//     here and removes it), then the old file steps aside as BGM.MUS.omsat-old and the new one takes its name, and a
//     failed rename puts the old file back. The card is re-resolved before the copy and before every rename.
// A card without the file is a working card: the menu says "Music not installed" once on its status line and
// stays quiet (menu/app/audiomusic.c music_open, menu/src/sndfmt.c om_mus_retry).
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Music;

public sealed class MusicCard
{
    public static string FileOn(string card) => Path.Combine(card, "aether", "MUSIC", MusicManifest.FileName);

    /// <summary>Whether the card holds the pinned music: by its size first; a copy not seen before is read once
    /// (its SHA-256) and remembered.</summary>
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

    /// <summary>CardPipeline's sources with the cached music added, when the release folder brings none, this build
    /// pins one, it is on this PC, the card does not hold it already (945 MB are not copied again at an update) and
    /// has room for it: a card too full for the music is still prepared, without it.</summary>
    public static InstallSources ForInstall(InstallSources src, string card, long freeBytes)
    {
        if (src.Music != null || MusicManifest.Current is not { } m) return src;
        var cache = MusicCache.Default;
        if (cache.Find(m.File) is not string cached || Has(card, m.File, cache)) return src;
        // the pipeline's figure is the volume of the path's root: off Windows that is the system disk (a card is a
        // folder under /), so the card's own free bytes are asked too and the smaller figure counts
        long free = (FreeForTests ?? MusicDownload.Free)(card) is long own ? Math.Min(freeBytes, own) : freeBytes;
        var with = src with { Music = cached };
        return Installer.PreCheck(card, with, free).Any(p => p.StartsWith("Not enough free space", StringComparison.Ordinal)) ? src : with;
    }

    static readonly AsyncLocal<Func<string, long?>?> FreeOverride = new();
    /// <summary>Tests: the card's own free bytes, as ForInstall asks for them.</summary>
    internal static Func<string, long?>? FreeForTests { get => FreeOverride.Value; set => FreeOverride.Value = value; }

    /// <summary>After a card preparation that had the cached music to give: a card copy of the pinned size written
    /// since `sinceUtc` came from that checked file, so the next update need not read 945 MB back to know it.</summary>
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

    /// <summary>Test hooks (fault injection): before every rename (commit and undo) and before every piece of the
    /// staged copy (its offset).</summary>
    internal Action<string, string>? BeforeRename;
    internal Action<long>? BeforePiece;
    /// <summary>Tests: what the card resolves to now (a card swapped between the copy and a rename).</summary>
    internal Func<string>? IdentityNow;

    public string? ConfirmedIdentity { get; init; }
    public ProgressMeter? Meter { get; init; }
    public CancellationToken Cancel { get; init; }
    public Func<string, long?>? FreeSpace { get; init; }

    /// <summary>The music alone onto a card that has Aether. Returns what is left to tidy (an old copy that could not
    /// be deleted); a MusicException says in the player's words why nothing was added, and then the card is as it was.</summary>
    public static List<string> Add(string card, string source, MusicFile f, MusicCache cache, string? confirmedIdentity = null,
                                   ProgressMeter? meter = null, CancellationToken cancel = default, Func<string, long?>? free = null) =>
        new MusicCard { ConfirmedIdentity = confirmedIdentity, Meter = meter, Cancel = cancel, FreeSpace = free }.Run(card, source, f, cache);

    string _card = "";

    void Verify()
    {
        if (ConfirmedIdentity == null) return;
        string now = IdentityNow?.Invoke() ?? VolumeResolver.Resolve(_card).Identity ?? "unresolvable";
        if (now != ConfirmedIdentity) throw new CardChangedException(_card, ConfirmedIdentity, now);
    }

    void Rename(string a, string b)
    {
        BeforeRename?.Invoke(a, b);
        Verify();
        File.Move(a, b, overwrite: false);
    }

    public List<string> Run(string card, string source, MusicFile f, MusicCache cache)
    {
        _card = card;
        string vm = Path.Combine(card, CardPaths.Folder);
        if (!Directory.Exists(vm)) throw new MusicException(MusicText.NoAether);
        long need = f.Size + Math.Max(1_000_000, f.Size / 20);
        if ((FreeSpace ?? MusicDownload.Free)(card) is long have && have < need) throw new MusicException(MusicText.NotAdded(MusicText.NoRoomOnCard(need, have)));
        string dir = Path.Combine(vm, "MUSIC"), final = Path.Combine(dir, MusicManifest.FileName), tmp = final + Installer.StageSuffix;
        bool dirExisted = Directory.Exists(dir);
        void Drop()
        {
            Installer.TryDelete(tmp);
            if (!dirExisted)
                try { Directory.Delete(dir); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }

        // 1. stage: the copy under a transient name; nothing old is touched (Cancel is safe here)
        int pieces = (int)((f.Size + (1 << 20) - 1) >> 20);
        Meter?.Step(MusicText.CopyingToCard, pieces, canCancel: true);
        string got;
        try
        {
            Verify();
            Directory.CreateDirectory(dir);
            using var h = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            using (var i = File.OpenRead(source))
            using (var o = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16, FileOptions.WriteThrough))
            {
                var buf = new byte[1 << 20];
                long at = 0;
                while (true)
                {
                    if (Cancel.IsCancellationRequested) throw new OperationCanceledException(Cancel);
                    BeforePiece?.Invoke(at);
                    int n = i.ReadAtLeast(buf, buf.Length, throwOnEndOfStream: false);
                    if (n == 0) break;
                    h.AppendData(buf, 0, n);
                    o.Write(buf, 0, n);
                    at += n;
                    Meter?.Done();
                }
                o.Flush(flushToDisk: true);
            }
            got = Convert.ToHexStringLower(h.GetHashAndReset());
        }
        catch (CardChangedException e)
        {
            // the target now resolves to another card: nothing more is touched there
            throw new MusicException(MusicText.NotAdded(e.Message), e);
        }
        catch (OperationCanceledException)
        {
            Drop();
            throw new MusicException(MusicText.CardCancelled);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Drop();
            throw new MusicException(MusicText.NotAdded(e.Message), e);
        }
        if (got != f.Sha256) { Drop(); throw new MusicException(MusicText.NotAdded(MusicText.Damaged)); }
        if (Cancel.IsCancellationRequested) { Drop(); throw new MusicException(MusicText.CardCancelled); }

        // 2. commit: the old file steps aside, the new one takes its name; 3. undo: a failed rename puts the old one back
        string? held = null;
        Meter?.Step(MusicText.InPlace, 0, canCancel: false);
        try
        {
            if (File.Exists(final))
            {
                held = final + Installer.HoldSuffix;
                for (int n = 1; File.Exists(held); n++) held = final + Installer.HoldSuffix + "." + n.ToString(System.Globalization.CultureInfo.InvariantCulture);
                try { Rename(final, held); }
                catch { held = null; throw; }
            }
            Rename(tmp, final);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            string back = "";
            if (held != null)
                try { Rename(held, final); }
                catch (Exception u) when (u is IOException or UnauthorizedAccessException)
                { back = $" The card's own music is now named {Path.GetFileName(held)} in /aether/MUSIC: rename it back to {MusicManifest.FileName} ({u.Message})."; }
            if (e is not CardChangedException) Installer.TryDelete(tmp);
            throw new MusicException(back == "" ? MusicText.NotAdded(e.Message) : MusicText.NotAddedAndStranded(e.Message) + back, e);
        }
        var warnings = new List<string>();
        if (held != null && Installer.TryDelete(held) is string err)
            warnings.Add($"could not delete {held} (the old copy, set aside): {err}; delete it by hand");
        cache.RememberCard(final, f);
        return warnings;
    }
}
