// Aether Card Manager, GPL-3.0-or-later.
// OnlinePatcher: writes a prepared disc to the card, in a hidden folder that gets its name when the disc is whole.
using System.Text;

namespace VibeMenuCardManager.Core.Online;

/// <summary>A made disc that waits for Save changes: Track1Temp is the patched track on this PC, the other tracks come from
/// the player's image, Replaces is the folder of the disc it updates.</summary>
public sealed record PendingOnlineDisc(OnlineGame Game, string To, string Track1Temp, string Track1Name,
                                       IReadOnlyList<(ImageTrack Track, string Name)> Others, string Cue, string Source, string Label, long Bytes,
                                       string? Replaces = null,
                                       ImageTrack? Track1 = null);

public static partial class OnlinePatcher
{
    /// <summary>Writes a prepared disc into a new folder on the card, never over one. `written` collects what was made, for
    /// the caller's undo.</summary>
    public static string? WriteDisc(Saves.CardFs fs, PendingOnlineDisc d, List<string> written, CancellationToken token = default,
                                   Action<string>? note = null) => new DiscWriter(fs, d, token, note).Run(written);

    // A card pulled out halfway holds no half disc: the disc is renamed from its hidden folder only when it is whole. The
    // lists skip hidden folders, and the next write clears what is left.
    sealed class DiscWriter(Saves.CardFs fs, PendingOnlineDisc disc, CancellationToken token, Action<string>? note)
    {
        readonly string _final = fs.Host("/" + disc.To);
        readonly string _making = HiddenFolderFor(fs.Host("/" + disc.To));
        readonly List<string> _made = [];          // the hidden folder and what is in it

        string Track1 => Path.Combine(_making, disc.Track1Name);

        static string HiddenFolderFor(string folder) => Path.Combine(Path.GetDirectoryName(folder)!, MakingPrefix + Path.GetFileName(folder));

        /// <summary>Returns the hidden folder of the disc it replaced, or null.</summary>
        public string? Run(List<string> written)
        {
            CheckNotOnCard();
            fs.Verify();
            FinishEarlierUpdates();
            if (Directory.Exists(_making)) Directory.Delete(_making, recursive: true);
            Directory.CreateDirectory(_making);
            _made.Add(_making);
            string? aside;
            try
            {
                WriteTracks();
                WriteCue();
                CopyOldDiscsOtherFiles();
                CheckTrack1();
                fs.Verify();
                aside = PutInPlace();
            }
            catch
            {
                written.AddRange(_made);                // so that the caller's undo removes the hidden folder too
                throw;
            }
            written.AddRange(_made.Select(p => p == _making ? _final : Path.Combine(_final, Path.GetFileName(p))));
            return aside;
        }

        /// <summary>The folder of the disc this one replaces, when it is on the card.</summary>
        string? OldDisc() => disc.Replaces != null && Directory.Exists(fs.Host("/" + disc.Replaces)) ? fs.Host("/" + disc.Replaces) : null;

        bool IsReplaced(string cardFolder) => disc.Replaces != null && string.Equals(cardFolder.Trim('/'), disc.Replaces.Trim('/'), StringComparison.OrdinalIgnoreCase);

        void CheckNotOnCard()
        {
            string folder = "/" + disc.To;
            if (!fs.Absent(folder) && !IsReplaced(disc.To)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");
            if (SameGameOnCard(fs.Root, disc.Game.MatchId) is string other && !IsReplaced(other))
                throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        }

        void FinishEarlierUpdates()
        {
            string parent = Path.GetDirectoryName(_final)!;
            foreach (var aside in Directory.Exists(parent) ? Directory.EnumerateDirectories(parent, ReplacedPrefix + "*").ToList() : [])
                try { FinishEarlierUpdate(parent, aside); }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }

        /// <summary>An old disc an update left aside: deletes it only when the card holds a whole disc of the same game in its
        /// place, else puts it back. When something else has its name, leaves it and reports it.</summary>
        void FinishEarlierUpdate(string parent, string aside)
        {
            string home = Path.Combine(parent, Path.GetFileName(aside)[ReplacedPrefix.Length..]);
            string? product = DiscProduct(aside);
            if (Directory.Exists(home))
            {
                if (CompleteDiscOf(home, product)) Directory.Delete(aside, recursive: true);
                else note?.Invoke($"{Path.GetFileName(aside)} kept: {Path.GetFileName(home)} is on the card but is not its complete disc " +
                                  "(remove one of them by hand)");
            }
            else if (MarkedNew(aside) is string newName && CompleteDiscOf(Path.Combine(parent, newName), product))
                Directory.Delete(aside, recursive: true);
            else PutBack(aside, home);
        }

        void WriteTracks()
        {
            _made.Add(Track1);
            File.Copy(disc.Track1Temp, Track1);
            foreach (var (track, name) in disc.Others)
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                _made.Add(Path.Combine(_making, name));
                SourceImage.CopyTrack(track, Path.Combine(_making, name), token);
            }
        }

        void WriteCue()
        {
            string cue = Path.Combine(_making, Path.GetFileName(disc.To) + ".cue");
            _made.Add(cue);
            File.WriteAllText(cue, disc.Cue, Encoding.Latin1);
        }

        /// <summary>An update copies the old folder's other files, such as BOX.TGA; the old folder stays whole until the save
        /// is done.</summary>
        void CopyOldDiscsOtherFiles()
        {
            if (OldDisc() is not string old) return;
            foreach (var file in NotDisc(old))
            {
                token.ThrowIfCancellationRequested();
                string copy = Path.Combine(_making, Path.GetFileName(file));
                if (File.Exists(copy)) continue;                  // the new disc's own file stays
                fs.Verify();
                _made.Add(copy);
                File.Copy(file, copy);
            }
        }

        /// <summary>Reads the patched track back before anything else on the card changes.</summary>
        void CheckTrack1()
        {
            if (disc.Game.TargetMd5 is not string want) return;
            string got;
            using (var f = File.OpenRead(Track1)) got = Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(f));
            if (!string.Equals(got, want, StringComparison.OrdinalIgnoreCase))
                throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc did not copy to the card correctly: nothing on the card was replaced", $"the new disc's Track 01 did not verify (md5 {got}, not {want}): nothing on the card was replaced"));
        }

        /// <summary>Gives the new disc its name. The old disc stays, hidden, until the whole save is done.</summary>
        string? PutInPlace()
        {
            if (OldDisc() is not string old)
            {
                MoveFolder(_making, _final);
                return null;
            }
            string aside = Path.Combine(Path.GetDirectoryName(old)!, ReplacedPrefix + Path.GetFileName(old));
            MoveFolder(old, aside);
            try
            {
                // Written before the new folder gets its name: after a cut the old disc is then deleted, not put back
                // beside the new one.
                File.WriteAllText(Path.Combine(aside, ReplacedMarker), Path.GetFileName(_final), new UTF8Encoding(false));
                MoveFolder(_making, _final);
            }
            catch { PutBack(aside, old); throw; }
            return aside;
        }
    }

    /// <summary>The files in a disc's folder that are not part of the disc, such as BOX.TGA.</summary>
    static List<string> NotDisc(string dir)
    {
        var discFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var files = Directory.GetFiles(dir);
        // the .cue.bak and .cue.tmp of a rename are part of the disc
        discFiles.UnionWith(files.Select(f => Path.GetFileName(f)).Where(n => n.EndsWith(".cue.bak", StringComparison.OrdinalIgnoreCase) ||
                                                                         n.EndsWith(".cue.tmp", StringComparison.OrdinalIgnoreCase) ||
                                                                         n.Equals(ReplacedMarker, StringComparison.OrdinalIgnoreCase)));
        foreach (var cue in files.Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            discFiles.Add(Path.GetFileName(cue));
            foreach (var line in File.ReadAllText(cue, Encoding.Latin1).Split('\n'))
                if (FileLine().Match(line.TrimEnd('\r')) is { Success: true } m) discFiles.Add(Path.GetFileName(m.Groups[2].Value));
        }
        return [.. files.Where(f => !discFiles.Contains(Path.GetFileName(f)))];
    }

    /// <summary>The hidden folder that keeps an updated disc's old version until the save is done.</summary>
    public const string ReplacedPrefix = ".replaced-";

    /// <summary>The file in it that names the new disc's folder; written before that folder has its name.</summary>
    public const string ReplacedMarker = ".aether-replaced-by";

    /// <summary>The folder that file names; null when there is none, or when it is no plain name.</summary>
    static string? MarkedNew(string aside)
    {
        string marker = Path.Combine(aside, ReplacedMarker);
        if (!File.Exists(marker)) return null;
        string name = File.ReadAllText(marker, Encoding.UTF8).Trim();
        return name.Length == 0 || name is "." or ".." || name.IndexOfAny(['/', '\\', ':']) >= 0 ? null : name;
    }

    /// <summary>The folder's only .cue; null when it has none or several.</summary>
    static string? OnlyCue(string dir)
    {
        if (!Directory.Exists(dir)) return null;
        var cues = Directory.GetFiles(dir).Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)).ToList();
        return cues.Count == 1 ? cues[0] : null;
    }

    /// <summary>The product number in the header of the folder's disc, or null.</summary>
    static string? DiscProduct(string dir)
    {
        try
        {
            return OnlyCue(dir) is string cue && Disc.SystemIdReader.ReadImage(cue)?.Product is { Length: > 0 } p ? p : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>True only when the folder surely holds a whole disc of this game: one .cue, every file it names, and the
    /// right product number. False in any doubt, as the old disc is deleted on this answer.</summary>
    static bool CompleteDiscOf(string dir, string? product)
    {
        if (product == null || OnlyCue(dir) is not string cue || SourceImage.Open(cue) is not { } img) return false;
        try
        {
            foreach (var f in Disc.SystemIdReader.CueFiles(File.ReadAllText(cue, Encoding.Latin1)))
                if (!File.Exists(Path.Combine(dir, f)) || new FileInfo(Path.Combine(dir, f)).Length == 0) return false;
            foreach (var t in img.Tracks)
            {
                long size = new FileInfo(t.File).Length;
                if (t.Length <= 0 || size <= 0) return false;
                if (t.FileType.Equals("BINARY", StringComparison.OrdinalIgnoreCase) && !t.Iso && size % 2352 != 0) return false;
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
        return string.Equals(DiscProduct(dir), product, StringComparison.Ordinal);
    }

    /// <summary>Renames a folder, trying again for about 6 seconds: Windows refuses while any file in it is open.</summary>
    internal static void MoveFolder(string from, string to)
    {
        for (int wait = 100; ; wait *= 2)
            try { Directory.Move(from, to); return; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException && wait <= 3200 && Directory.Exists(from) && !Directory.Exists(to)) { Thread.Sleep(wait); }
    }

    /// <summary>Moves an old disc back to its place and removes the marker file.</summary>
    public static void PutBack(string aside, string home)
    {
        MoveFolder(aside, home);
        try { File.Delete(Path.Combine(home, ReplacedMarker)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The hidden folder a disc is written in before it gets its name.</summary>
    public const string MakingPrefix = ".making-";

    /// <summary>Removes what WriteDisc made; a folder only when it is then empty.</summary>
    public static void Unwrite(List<string> written)
    {
        foreach (var f in Enumerable.Reverse(written))
            try
            {
                if (File.Exists(f)) File.Delete(f);
                else if (Directory.Exists(f) && !Directory.EnumerateFileSystemEntries(f).Any()) Directory.Delete(f);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}
