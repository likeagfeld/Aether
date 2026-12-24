// Aether Card Manager, GPL-3.0-or-later.
// Aether Online Lite (a disc for another drive or for burning): an Aether Online disc made exactly as for a card
// (PrepareAsync: the vanilla source checked, the feed's patch applied, the patched Track 01 checked against the feed's
// target md5) and written to a folder instead: <folder>/<name>/<name>.cue + "<name> (Track NN).bin", the same files and
// names a card's disc gets, or (singleBin, for drives that want one file) <name>.bin holding every track back to back and
// a cue whose INDEX lines are each track's start in it (the patched Track 01's size) plus its own indexes. Nothing
// card-only: no AetherOnlineGames, ONLINE.IDX, ONLINE.MAN, card identity or journal. Two steps: PrepareFolderAsync makes
// the disc in a local work folder (written in a hidden ".making-" folder, Track 01 read back against the target md5),
// then CopyDisc copies it to the folder the user chose (any full path, a network share too), each file checked by size
// and md5, in a hidden ".making-" folder named only once whole; a copy that stops leaves nothing there, and a replace
// keeps the old disc until the new one is whole. MakeToFolderAsync (the CLI) does both, a folder of the name already
// there kept and the disc named "<name> (2)" (OnlineNames.Unique). The user's image is only read.
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Folder">the disc's folder on the PC; Cue its .cue; Files every file in it (names).</param>
public sealed record OnlineFolderDisc(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

/// <param name="Written">the written Track 01's md5, as it is on the disk.</param>
/// <param name="AsListed">its md5 with the cover's place as the games list has it: the list's own.</param>
/// <param name="Cover">it holds the game's cover (then the two differ).</param>
public sealed record OnlineReadBack(string Written, string AsListed, bool Cover);

public static partial class OnlinePatcher
{
    /// <summary>A written disc's Track 01 read back from its folder: the games list's md5 everywhere but the cover's place,
    /// and there exactly `cover` (null: nothing). Anything else is refused.</summary>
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
        if (has) OnlineCoverMemo.Note(written, listed);     // copied to a card later, it is known as the list's disc
        return new OnlineReadBack(written, got, has);
    }

    /// <summary>The names in `outDir` a new disc's folder must not take (case-insensitive, as Windows and FAT are).</summary>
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

    /// <summary>Gets the patch, checks it and the source, applies it and makes the disc in a work folder (Track 01 checked
    /// against the feed's target), then copies it into a new folder in `outDir` with every file checked (CopyDisc). A
    /// folder of the name already in `outDir` is kept and the disc gets "&lt;name&gt; (2)".</summary>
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

    /// <summary>A new work folder in the system's temp folder (the caller deletes it: DeleteWork).</summary>
    public static string WorkDir() => Path.Combine(Path.GetTempPath(), "aether-lite-" + Guid.NewGuid().ToString("N"));

    public static void DeleteWork(string work)
    {
        try { if (Directory.Exists(work)) Directory.Delete(work, true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The disc made in `work` (its own folder there), Track 01 checked against the feed's target: ready for
    /// CopyDisc. `name`: the disc's name instead of the game's (unique among `taken`). `covers`: the game's cover goes
    /// into the disc's COVER.BIN once Track 01 has checked (LiteCover).</summary>
    public static async Task<OnlineFolderDisc> PrepareFolderAsync(HttpClient http, OnlineSourceFound found, string work, bool singleBin,
                                                                  PatchSources? sources = null, ISet<string>? taken = null, string? name = null,
                                                                  CancellationToken token = default, LiteCovers? covers = null)
    {
        var d = await PrepareAsync(http, found, Path.Combine(work, "track1"), token, sources, taken, name).ConfigureAwait(false);
        if (singleBin) SingleCue(d);                        // refused before anything is written
        byte[]? cover = covers?.For(found.Game);
        return await Task.Run(() => WriteFolder(d, Path.Combine(work, "disc"), singleBin, token, cover), token).ConfigureAwait(false);
    }

    /// <summary>Null when `folder` is a place a disc can be saved: a full path, a drive's (D:\Burn) or a network share's
    /// (\\server\share\folder); else why not, in plain words.</summary>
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

    /// <summary>`folder` already has a folder (or file) of the made disc's name.</summary>
    public static bool HasDisc(string folder, OnlineFolderDisc made)
    {
        string p = Path.Combine(folder, Path.GetFileName(made.Folder));
        return Directory.Exists(p) || File.Exists(p);
    }

    /// <summary>Copies a made disc (PrepareFolderAsync) into `folder`/&lt;its name&gt;: written in a hidden ".making-"
    /// folder there, each file checked against the made one (size and md5), and only then named. `replace`: a folder of
    /// the name there is swapped out only once the new one is whole (its files that are not its disc, a BOX.TGA, come
    /// along) and is kept as it was on any failure; without it, such a folder is refused. A copy that stops (a network
    /// share gone mid-copy) leaves nothing there and says so. `copyFile`: tests.</summary>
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
            if (there)          // the old folder's own files that are not its disc (a BOX.TGA, notes) come along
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
                MoveFolder(final, aside);               // the old disc kept until the new one has its name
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

    /// <summary>Writes a prepared disc into its new folder in `outDir` (never over anything there).</summary>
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
            // the finished Track 01 read back, its cover in it: the feed's target, else nothing is named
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

    /// <summary>The single-.bin disc's cue: one FILE, each track's INDEX lines its start in the .bin (every earlier
    /// track's sectors, the patched Track 01's own size) plus its own. Refused for a track that is not raw BINARY
    /// sectors (a TOSEC .wav cannot be put in one .bin).</summary>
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
