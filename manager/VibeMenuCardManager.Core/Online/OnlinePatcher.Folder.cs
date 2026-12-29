// Aether Card Manager, GPL-3.0-or-later.
// Makes an online disc in a folder instead of on a card: for burning or for another drive (Aether Online Lite).
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Online;

/// <summary>A made disc: its folder, its .cue and the names of all its files.</summary>
public sealed record OnlineFolderDisc(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

/// <param name="Written">The md5 of Track 01 as it is on the disk.</param>
/// <param name="AsListed">Its md5 without the cover, which must be the list's.</param>
public sealed record OnlineReadBack(string Written, string AsListed, bool Cover);

public static partial class OnlinePatcher
{
    /// <summary>Reads a written disc back and refuses it unless it is the list's disc with exactly `cover` in it.</summary>
    public static OnlineReadBack ReadBack(OnlineFolderDisc disc, byte[]? cover, CancellationToken token = default)
    {
        if (SourceImage.Open(disc.Cue) is not { } img) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc did not come out right: try again", $"the written disc does not read back: {disc.Cue}"));
        var (written, listed, slot) = LiteCover.Md5s(img, token);
        bool has = cover != null && slot.Length > 0;
        string got = has ? listed : written;
        if (disc.Game.TargetMd5 is string want && !string.Equals(got, want, StringComparison.OrdinalIgnoreCase))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc did not come out right: try again", $"the written Track 01 did not verify (md5 {got}, not {want})"));
        if (has && !slot.AsSpan().SequenceEqual(LiteCover.Raw(LiteCover.Slot(img.Track1.File, img.Track1.Length)!.Value, cover!)))
            throw new OnlinePatchException("the new disc's cover did not come out right: try again");
        if (has) OnlineCoverMemo.Note(written, listed);     // so that a later copy on a card is known as the list's disc
        return new OnlineReadBack(written, got, has);
    }

    /// <summary>The names a new folder must not take; upper and lower case are the same to Windows and FAT.</summary>
    public static ISet<string> FolderNames(string outDir)
    {
        var o = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            if (Directory.Exists(outDir))
                foreach (var e in Directory.EnumerateFileSystemEntries(outDir))
                    if (Path.GetFileName(e) is { Length: > 0 } n) o.Add(n);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return o;
    }

    /// <summary>Makes a disc and copies it into a new folder in `outDir`. A folder of that name stays; the disc then gets "
    /// (2)".</summary>
    public static async Task<OnlineFolderDisc> MakeToFolderAsync(HttpClient http, OnlineSourceFound found, string outDir, bool singleBin = false,
                                                                 PatchSources? sources = null, CancellationToken token = default,
                                                                 LiteCovers? covers = null)
    {
        outDir = Path.GetFullPath(outDir);
        if (SaveFolderProblem(outDir) is string why) throw new OnlinePatchException(why);
        string work = WorkDir();
        try
        {
            var made = await PrepareFolderAsync(http, found, work, singleBin, sources, FolderNames(outDir), token: token, covers: covers).ConfigureAwait(false);
            return await Task.Run(() => CopyDisc(made, outDir, token: token), token).ConfigureAwait(false);
        }
        finally { DeleteWork(work); }
    }

    /// <summary>The path for a new work folder; the caller deletes it with DeleteWork.</summary>
    public static string WorkDir() => Path.Combine(Path.GetTempPath(), "aether-lite-" + Guid.NewGuid().ToString("N"));

    public static void DeleteWork(string work)
    {
        try { if (Directory.Exists(work)) Directory.Delete(work, true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>Makes the disc in `work` and checks it, ready for CopyDisc. `name` replaces the game's own name; `covers`
    /// puts the cover in once Track 01 was checked.</summary>
    public static async Task<OnlineFolderDisc> PrepareFolderAsync(HttpClient http, OnlineSourceFound found, string work, bool singleBin,
                                                                  PatchSources? sources = null, ISet<string>? taken = null, string? name = null,
                                                                  CancellationToken token = default, LiteCovers? covers = null)
    {
        var d = await PrepareAsync(http, found, Path.Combine(work, "track1"), token, sources, taken, name).ConfigureAwait(false);
        if (singleBin) SingleCue(d);                        // throws when the tracks cannot go into one file; ask before writing anything
        byte[]? cover = covers?.For(found.Game);
        return await Task.Run(() => WriteFolder(d, Path.Combine(work, "disc"), singleBin, token, cover), token).ConfigureAwait(false);
    }

    /// <summary>Why a disc cannot be saved in this folder, in plain words; null when it can. It must be a full path, on a
    /// drive or a network share.</summary>
    public static string? SaveFolderProblem(string folder)
    {
        if (string.IsNullOrWhiteSpace(folder)) return "Choose a folder to save the disc in.";
        if (!Path.IsPathFullyQualified(folder)) return $"{folder} is not a full path: choose a folder (on a drive or a network share).";
        bool unc = (folder.StartsWith(@"\\", StringComparison.Ordinal) || folder.StartsWith("//", StringComparison.Ordinal))
                   && !folder.StartsWith(@"\\?\", StringComparison.Ordinal) && !folder.StartsWith(@"\\.\", StringComparison.Ordinal);
        if (unc && folder.Split('\\', '/').Count(p => p.Length > 0) < 2)
            return $"{folder} names a computer, not a shared folder on it: choose a folder in one of its shares.";
        return null;
    }

    /// <summary>True when the folder already has something of the disc's name.</summary>
    public static bool HasDisc(string folder, OnlineFolderDisc made)
    {
        string p = Path.Combine(folder, Path.GetFileName(made.Folder));
        return Directory.Exists(p) || File.Exists(p);
    }

    /// <summary>Copies a made disc into `folder`, checks every file, and only then gives it its name; a stopped copy leaves
    /// nothing. With `replace` the old disc stays until the new one is whole, and its other files come along.</summary>
    public static OnlineFolderDisc CopyDisc(OnlineFolderDisc made, string folder, bool replace = false, CancellationToken token = default,
                                            Action<string, string>? copyFile = null)
    {
        if (SaveFolderProblem(folder) is string why) throw new OnlinePatchException(why);
        string name = Path.GetFileName(made.Folder);
        string final = Path.Combine(folder, name), making = Path.Combine(folder, MakingPrefix + name), aside = Path.Combine(folder, ReplacedPrefix + name);
        bool there = Directory.Exists(final) || File.Exists(final);
        if (there && (!replace || File.Exists(final)))
            throw new OnlinePatchException($"{folder} already has {name}: replace it, or choose another folder.");
        copyFile ??= (from, to) => File.Copy(from, to);
        try
        {
            Directory.CreateDirectory(folder);
            if (Directory.Exists(making)) Directory.Delete(making, recursive: true);
            Directory.CreateDirectory(making);
            var files = made.Files.Select(f => (From: Path.Combine(made.Folder, f), Name: f)).ToList();
            if (there)          // the old folder's files that are not its disc, such as BOX.TGA, come along
                files.AddRange(NotDisc(final).Select(f => (From: f, Name: Path.GetFileName(f)))
                                              .Where(x => !made.Files.Contains(x.Name, StringComparer.OrdinalIgnoreCase)));
            foreach (var (from, n) in files)
            {
                token.ThrowIfCancellationRequested();
                string to = Path.Combine(making, n);
                copyFile(from, to);
                long want = new FileInfo(from).Length, got = new FileInfo(to).Length;
                string a, b;
                using (var f = File.OpenRead(from)) a = Md5Of(f, want);
                using (var f = File.OpenRead(to)) b = Md5Of(f, got);
                if (want != got || a != b)
                    throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{n} did not copy correctly", $"{n} did not copy correctly ({got:N0} bytes, md5 {b}; the made one is {want:N0} bytes, md5 {a})"));
            }
            if (there)
            {
                if (Directory.Exists(aside)) Directory.Delete(aside, recursive: true);
                MoveFolder(final, aside);               // the old disc stays until the new one has its name
                try { MoveFolder(making, final); }
                catch { MoveFolder(aside, final); throw; }
                try { Directory.Delete(aside, recursive: true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            }
            else
            {
                if (Directory.Exists(final) || File.Exists(final)) throw new OnlinePatchException($"{folder} already has {name}: replace it, or choose another folder.");
                MoveFolder(making, final);
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or OnlinePatchException or OperationCanceledException)
        {
            string left = "";
            try { if (Directory.Exists(making)) Directory.Delete(making, recursive: true); }
            catch (Exception c) when (c is IOException or UnauthorizedAccessException)
            { left = $" A hidden folder, {making}, could not be removed: delete it when the folder can be reached again."; }
            string kept = there ? $" {name} there is as it was." : "";
            throw new OnlinePatchException(left == "" ? $"Saving to {folder} stopped ({e.Message.TrimEnd('.')}): nothing was left there.{kept}"
                                                      : $"Saving to {folder} stopped ({e.Message.TrimEnd('.')}).{left}{kept}");
        }
        return new OnlineFolderDisc(made.Game, final, Path.Combine(final, Path.GetFileName(made.Cue)),
                                    [.. Directory.GetFiles(final).Select(f => Path.GetFileName(f))]);
    }

    /// <summary>Writes a prepared disc into a new folder in `outDir`, never over anything.</summary>
    public static OnlineFolderDisc WriteFolder(PendingOnlineDisc d, string outDir, bool singleBin, CancellationToken token = default,
                                               byte[]? cover = null)
    {
        string name = Path.GetFileName(d.To);
        string final = Path.Combine(outDir, name), making = Path.Combine(outDir, MakingPrefix + name);
        if (Directory.Exists(final) || File.Exists(final)) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc could not be made: try again", $"{final} is already there: nothing was written"));
        string? cueText = singleBin ? SingleCue(d) : null;
        Directory.CreateDirectory(outDir);
        if (Directory.Exists(making)) Directory.Delete(making, recursive: true);
        Directory.CreateDirectory(making);
        try
        {
            var files = new List<string>();
            long t1Length = new FileInfo(d.Track1Temp).Length;
            string t1Path;
            if (singleBin)
            {
                string bin = name + ".bin";
                t1Path = Path.Combine(making, bin);
                using (var o = new FileStream(t1Path, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20))
                {
                    using (var t1 = File.OpenRead(d.Track1Temp)) t1.CopyTo(o, 1 << 20);
                    foreach (var (t, _) in d.Others) { token.ThrowIfCancellationRequested(); AppendTrack(t, o, token); }
                }
                files.Add(bin);
            }
            else
            {
                t1Path = Path.Combine(making, d.Track1Name);
                File.Copy(d.Track1Temp, t1Path);
                files.Add(d.Track1Name);
                foreach (var (t, n) in d.Others)
                {
                    token.ThrowIfCancellationRequested();
                    SourceImage.CopyTrack(t, Path.Combine(making, n), token);
                    files.Add(n);
                }
            }
            string cue = name + ".cue";
            File.WriteAllText(Path.Combine(making, cue), cueText ?? d.Cue, Encoding.Latin1);
            files.Add(cue);
            if (cover != null && LiteCover.Slot(t1Path, t1Length) is uint slot) LiteCover.Write(t1Path, slot, cover);
            // read the finished disc back; it gets its name only when it is right
            ReadBack(new OnlineFolderDisc(d.Game, making, Path.Combine(making, cue), files), cover, token);
            if (Directory.Exists(final) || File.Exists(final)) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc could not be made: try again", $"{final} is already there: nothing was written"));
            MoveFolder(making, final);
            return new OnlineFolderDisc(d.Game, final, Path.Combine(final, cue), files);
        }
        catch
        {
            try { Directory.Delete(making, recursive: true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            throw;
        }
    }

    static string Md5Of(Stream s, long length)
    {
        using var md5 = System.Security.Cryptography.IncrementalHash.CreateHash(System.Security.Cryptography.HashAlgorithmName.MD5);
        var buf = new byte[1 << 20];
        long left = length;
        while (left > 0)
        {
            int n = s.Read(buf, 0, (int)Math.Min(buf.Length, left));
            if (n <= 0) break;
            md5.AppendData(buf, 0, n);
            left -= n;
        }
        return Convert.ToHexStringLower(md5.GetHashAndReset());
    }

    static void AppendTrack(ImageTrack t, Stream to, CancellationToken token)
    {
        using var src = new FileStream(t.File, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        src.Position = t.Offset;
        var buf = new byte[1 << 20];
        long left = t.Length;
        while (left > 0)
        {
            token.ThrowIfCancellationRequested();
            int n = src.Read(buf, 0, (int)Math.Min(buf.Length, left));
            if (n <= 0) throw new IOException($"{Path.GetFileName(t.File)} is shorter than its cue says");
            to.Write(buf, 0, n);
            left -= n;
        }
    }

    static string Msf(long frames) => string.Create(CultureInfo.InvariantCulture, $"{frames / 4500:00}:{frames / 75 % 60:00}:{frames % 75:00}");

    /// <summary>The .cue of a disc in one .bin, with every INDEX counted from the file's start. Refuses a track that is not
    /// raw sectors, such as a .wav.</summary>
    static string SingleCue(PendingOnlineDisc d)
    {
        var t1 = d.Track1 ?? throw new OnlinePatchException("this disc cannot be made as one .bin file: untick One .bin file and try again");
        long t1Length = new FileInfo(d.Track1Temp).Length;
        if (t1Length % 2352 != 0) throw new OnlinePatchException("this disc cannot be made as one .bin file: untick One .bin file and try again");
        foreach (var (t, _) in d.Others)
            if (!t.FileType.Equals("BINARY", StringComparison.OrdinalIgnoreCase) || t.Iso || t.Length % 2352 != 0)
                throw new OnlinePatchException($"Track {t.No:00} ({Path.GetFileName(t.File)}, {t.FileType}) cannot be put in one .bin: make it as separate tracks");
        var sb = new StringBuilder();
        sb.Append($"FILE \"{Path.GetFileName(d.To)}.bin\" BINARY\r\n");
        long start = 0;
        foreach (var (no, mode, extra, indices, length) in
                 new[] { (t1.No, "MODE1/2352", t1.Extra, t1.Indices, t1Length) }
                 .Concat(d.Others.Select(o => (o.Track.No, o.Track.Mode, o.Track.Extra, o.Track.Indices, o.Track.Length))))
        {
            sb.Append(CultureInfo.InvariantCulture, $"  TRACK {no:00} {mode}\r\n");
            foreach (var e in extra) sb.Append("    ").Append(e).Append("\r\n");
            foreach (var (i, fr) in indices) sb.Append(CultureInfo.InvariantCulture, $"    INDEX {i:00} {Msf(start + fr)}\r\n");
            start += length / 2352;
        }
        return sb.ToString();
    }
}
