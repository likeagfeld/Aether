// Aether Card Manager, GPL-3.0-or-later.
// The card's files, with writes that are flushed to the device, read back and only then renamed into place, as the console does it.
namespace VibeMenuCardManager.Core.Saves;

public sealed class CardFs
{
    public string Root { get; }

    /// <summary>Tests: called just before a rename, where a throw stands for a power cut. FailWrite is the path whose write
    /// fails.</summary>
    internal Action<string>? BeforeRename;
    internal string? FailWrite;

    public CardFs(string root) => Root = Path.GetFullPath(root);

    /// <param name="confirmedIdentity">The drive the player confirmed (ResolvedVolume.Identity); Verify then checks it
    /// before each file.</param>
    public CardFs(string root, string? confirmedIdentity) : this(root) => ConfirmedIdentity = confirmedIdentity;

    public string? ConfirmedIdentity { get; }

    /// <summary>Throws CardChangedException when the folder no longer leads to the confirmed drive.</summary>
    public void Verify()
    {
        if (ConfirmedIdentity == null) return;
        string now = Card.VolumeResolver.Resolve(Root).Identity ?? "unresolvable";
        if (now != ConfirmedIdentity) throw new Card.CardChangedException(Root, ConfirmedIdentity, now);
    }

    /// <summary>The path on this PC of a card path.</summary>
    public string Host(string sdPath) =>
        Path.Combine(Root, sdPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));

    public readonly record struct Entry(string Name, bool IsDir, long Size)
    {
        public int NameBytes => System.Text.Encoding.UTF8.GetByteCount(Name);
    }

    /// <summary>True only when the path does not exist. Any other error is thrown: it must not pass for "not there".</summary>
    public bool Absent(string sdPath)
    {
        try { File.GetAttributes(Host(sdPath)); return false; }
        catch (FileNotFoundException) { return true; }
        catch (DirectoryNotFoundException) { return true; }
    }

    /// <summary>A folder's entries sorted by bytes, as the console lists them; empty when it does not exist. Any other
    /// error is thrown.</summary>
    public IReadOnlyList<Entry> List(string sdPath)
    {
        string h = Host(sdPath);
        FileAttributes a;
        try { a = File.GetAttributes(h); }
        catch (FileNotFoundException) { return []; }
        catch (DirectoryNotFoundException) { return []; }
        if ((a & FileAttributes.Directory) == 0) return [];
        var o = new List<Entry>();
        foreach (var e in new DirectoryInfo(h).EnumerateFileSystemInfos())
            o.Add(e is DirectoryInfo ? new Entry(e.Name, true, 0) : new Entry(e.Name, false, ((FileInfo)e).Length));
        o.Sort((x, y) => Be.CompareBytes(x.Name, y.Name));
        return o;
    }

    public byte[] ReadAll(string sdPath) => File.ReadAllBytes(Host(sdPath));

    /// <summary>Reads `n` bytes; throws when there are fewer.</summary>
    public byte[] ReadAt(string sdPath, long off, int n)
    {
        using var f = File.OpenRead(Host(sdPath));
        f.Seek(off, SeekOrigin.Begin);
        var b = new byte[n];
        int got = 0, r;
        while (got < n && (r = f.Read(b, got, n - got)) > 0) got += r;
        if (got != n) throw new ShortReadException(sdPath, off, n, got);
        return b;
    }

    public void MkDir(string sdPath) => Directory.CreateDirectory(Host(sdPath));

    /// <summary>Writes a file through to the device, reads it back and compares.</summary>
    void WriteDurable(string sdPath, byte[] data)
    {
        using (var f = new FileStream(Host(sdPath), FileMode.Create, FileAccess.Write, FileShare.None, 4096, FileOptions.WriteThrough))
        {
            if (FailWrite == sdPath)                       // a device error halfway: part of the data is on the card
            {
                f.Write(data.AsSpan(0, data.Length / 2));
                throw new IOException($"injected write failure: {sdPath}");
            }
            f.Write(data);
            f.Flush(flushToDisk: true);
        }
        if (!File.ReadAllBytes(Host(sdPath)).AsSpan().SequenceEqual(data))
            throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"a file did not read back as written (the card may be failing)", $"verify failed: {sdPath}"));
    }

    void Rename(string fromSd, string toSd)
    {
        BeforeRename?.Invoke(toSd);
        Verify();                                         // still the card the player confirmed
        File.Move(Host(fromSd), Host(toSd), overwrite: false);   // as on the console, a rename never replaces a file
    }

    /// <summary>Tests: called just before something is removed, where a throw stands for a power cut.</summary>
    internal Action<string>? BeforeRemove;

    /// <summary>Deletes a file; one that is not there is no error.</summary>
    public void Delete(string sdPath)
    {
        BeforeRemove?.Invoke(sdPath);
        Verify();
        try { File.Delete(Host(sdPath)); }
        catch (DirectoryNotFoundException) { }
    }

    /// <summary>Deletes an empty folder; one that is not there is no error, one that is not empty throws.</summary>
    public void RemoveDir(string sdPath)
    {
        BeforeRemove?.Invoke(sdPath);
        Verify();
        try { Directory.Delete(Host(sdPath), recursive: false); }
        catch (DirectoryNotFoundException) { }
    }

    /// <summary>Writes under a temporary name, checks it, then renames it; never over an existing file.</summary>
    public void WriteVerifyRename(string tmpSdPath, string finalSdPath, byte[] data)
    {
        WriteDurable(tmpSdPath, data);
        Rename(tmpSdPath, finalSdPath);
    }

    /// <summary>Renames a file or folder on the card; never over an existing one.</summary>
    public void Move(string fromSd, string toSd)
    {
        BeforeRename?.Invoke(toSd);
        Verify();
        string a = Host(fromSd), b = Host(toSd);
        if (File.Exists(b) || Directory.Exists(b)) throw new IOException($"{toSd} already exists: nothing was moved onto it");
        if (Directory.Exists(a)) Directory.Move(a, b);
        else File.Move(a, b, overwrite: false);
    }

    /// <summary>Replaces a file by way of "&lt;path&gt;.NEW", in the same steps as menu/src/sdwrite.h, so that a cut leaves
    /// the old or the new one whole. Finishes an earlier replace first.</summary>
    public void WriteReplace(string sdPath, byte[] data)
    {
        string nw = sdPath + ".NEW";
        if (Absent(sdPath) && !Absent(nw)) Rename(nw, sdPath);
        using (new FileStream(Host(sdPath), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None)) { }
        try { WriteDurable(nw, data); }
        catch
        {
            // a failed clean-up must not hide the write's own error
            try { File.Delete(Host(nw)); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            throw;
        }
        Verify();
        File.Delete(Host(sdPath));
        Rename(nw, sdPath);
    }
}

public sealed class ShortReadException(string path, long off, int want, int got)
    : IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the card returned only part of {path} (it may be failing)", $"short read: {path} at {off}: {got} of {want} bytes"));
