// Aether Card Manager, GPL-3.0-or-later.
// Puts the menu music alone on a card, a function a step: a copy under another name, then the renames, undone on a failure.
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Music;

sealed class MusicCardRun(MusicCard options, string card, string source, MusicFile file, MusicCache cache)
{
    readonly string _dir = Path.Combine(card, CardPaths.Folder, "MUSIC");
    readonly string _final = Path.Combine(card, CardPaths.Folder, "MUSIC", MusicManifest.FileName);
    readonly string _copy = Path.Combine(card, CardPaths.Folder, "MUSIC", MusicManifest.FileName) + Installer.StageSuffix;
    bool _dirExisted;

    /// <summary>Returns what could not be cleaned up.</summary>
    public List<string> Run()
    {
        CheckCard();
        _dirExisted = Directory.Exists(_dir);
        string sha256 = CopyUnderOtherName();
        if (sha256 != file.Sha256) { RemoveCopy(); throw new MusicException(MusicText.NotAdded(MusicText.Damaged)); }
        if (options.Cancel.IsCancellationRequested) { RemoveCopy(); throw new MusicException(MusicText.CardCancelled); }
        string? oldFile = PutInPlace();
        var warnings = new List<string>();
        if (oldFile != null && Installer.TryDelete(oldFile) is string err)
            warnings.Add($"could not delete {oldFile} (the old copy, set aside): {err}; delete it by hand");
        cache.RememberCard(_final, file);
        return warnings;
    }

    void CheckCard()
    {
        if (!Directory.Exists(Path.Combine(card, CardPaths.Folder))) throw new MusicException(MusicText.NoAether);
        long need = file.Size + Math.Max(1_000_000, file.Size / 20);
        if ((options.FreeSpace ?? MusicDownload.Free)(card) is long have && have < need) throw new MusicException(MusicText.NotAdded(MusicText.NoRoomOnCard(need, have)));
    }

    void CheckDrive()
    {
        if (options.ConfirmedIdentity == null) return;
        string now = options.IdentityNow?.Invoke() ?? VolumeResolver.Resolve(card).Identity ?? "unresolvable";
        if (now != options.ConfirmedIdentity) throw new CardChangedException(card, options.ConfirmedIdentity, now);
    }

    void RemoveCopy()
    {
        Installer.TryDelete(_copy);
        if (!_dirExisted)
            try { Directory.Delete(_dir); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    /// <summary>Copies the music and returns the SHA-256 of what was copied. Nothing old is touched, so Cancel is safe.</summary>
    string CopyUnderOtherName()
    {
        int pieces = (int)((file.Size + (1 << 20) - 1) >> 20);
        options.Meter?.Step(MusicText.CopyingToCard, pieces, canCancel: true);
        try
        {
            CheckDrive();
            Directory.CreateDirectory(_dir);
            return CopyPieces();
        }
        catch (CardChangedException e)
        {
            // the folder leads to another card now: touch nothing there
            throw new MusicException(MusicText.NotAdded(e.Message), e);
        }
        catch (OperationCanceledException)
        {
            RemoveCopy();
            throw new MusicException(MusicText.CardCancelled);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            RemoveCopy();
            throw new MusicException(MusicText.NotAdded(e.Message), e);
        }
    }

    string CopyPieces()
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        using var input = File.OpenRead(source);
        using var output = new FileStream(_copy, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16, FileOptions.WriteThrough);
        var buffer = new byte[1 << 20];
        long at = 0;
        while (true)
        {
            if (options.Cancel.IsCancellationRequested) throw new OperationCanceledException(options.Cancel);
            options.BeforePiece?.Invoke(at);
            int n = input.ReadAtLeast(buffer, buffer.Length, throwOnEndOfStream: false);
            if (n == 0) break;
            hash.AppendData(buffer, 0, n);
            output.Write(buffer, 0, n);
            at += n;
            options.Meter?.Done();
        }
        output.Flush(flushToDisk: true);
        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    /// <summary>Renames the old file aside and the new one into place, and back again on a failure. Returns the old file's
    /// new name, or null when there was none.</summary>
    string? PutInPlace()
    {
        string? oldFile = null;
        options.Meter?.Step(MusicText.InPlace, 0, canCancel: false);
        try
        {
            if (File.Exists(_final))
            {
                string aside = FreeName(_final + Installer.HoldSuffix);
                Rename(_final, aside);
                oldFile = aside;
            }
            Rename(_copy, _final);
            return oldFile;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            string stranded = oldFile != null ? PutBack(oldFile) : "";
            if (e is not CardChangedException) Installer.TryDelete(_copy);
            throw new MusicException(stranded == "" ? MusicText.NotAdded(e.Message) : MusicText.NotAddedAndStranded(e.Message) + stranded, e);
        }
    }

    /// <summary>Returns "", or what to tell the player when the old file could not get its name back.</summary>
    string PutBack(string oldFile)
    {
        try { Rename(oldFile, _final); return ""; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { return $" The card's own music is now named {Path.GetFileName(oldFile)} in /aether/MUSIC: rename it back to {MusicManifest.FileName} ({e.Message})."; }
    }

    static string FreeName(string path)
    {
        string free = path;
        for (int n = 1; File.Exists(free); n++) free = path + "." + n.ToString(System.Globalization.CultureInfo.InvariantCulture);
        return free;
    }

    void Rename(string from, string to)
    {
        options.BeforeRename?.Invoke(from, to);
        CheckDrive();
        File.Move(from, to, overwrite: false);
    }
}
