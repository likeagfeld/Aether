// Aether Card Manager, GPL-3.0-or-later.
// Writes /aether/ONLINE.IDX, the card's online discs for the menu. Its format is written out in tools/omsat/online_idx.py.
using System.Buffers.Binary;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineIndex
{
    public const string Name = "ONLINE.IDX";
    public const string SdPath = "/aether/" + Name;
    public const string TermsPath = "/aether/TERMS.TXT";
    /// <summary>The help terms the menu shows, written to TERMS.TXT with every build. Must be the same as
    /// menu/src/onterms.txt.</summary>
    public static readonly byte[] Terms = Encoding.ASCII.GetBytes(
        "Lobby\tWhere you land online. Rooms left, free players right.\n" +
        "Room\tUp to 16 people. The game sets how many play; the rest watch.\n" +
        "Host\tPicks the game, starts and ends it, can remove players.\n" +
        "Seat\tA player slot in this game. A on an open seat takes it.\n" +
        "Ready\tSet to start.\n" +
        "Watching\tIn the room, not playing this game. Needs the game.\n" +
        "Private\tInvite only.\n" +
        "Ping\tTime for a press to reach a player and back. Lower is better.\n" +
        "Bars\tLink quality: 3 good, 1 laggy.\n" +
        "Input delay\tFrames each press waits so every Saturn stays in step.\n" +
        "Adaptive delay\tRises when a link slows, falls slowly when it is steady.\n" +
        "Fixed delay\tMeasured in the first minute of a game, then kept.\n" +
        "Delay at breaks\tChanges only when play pauses, like between rounds.\n" +
        "Host's save\tThe game uses the host's save. Yours isn't touched.\n" +
        "Other version\tYour online version doesn't match the host's.\n" +
        "End for all\tHost's A+B+C+Start ends the game for everyone.\n" +
        "Leave\tAnyone else's A+B+C+Start leaves. The game goes on.\n" +
        "Idle\tA dropped player's character stands still.\n" +
        "Online version\tA game patched for online play.\n" +
        "Classic games\tPatched NetLink games, for players not on Aether.\n" +
        "Per player delay\tEach player's delay follows their own link, not the slowest.\n");

    /// <summary>The card's folder of online discs, in any case.</summary>
    public const string Folder = "AetherOnlineGames";

    /// <summary>Players per game for discs the online list does not know, by a word in the title; the longest match wins.</summary>
    public static readonly (string Key, int Seats, int Min, int Per)[] Rules =
    [
        ("WARCRAFT II 2P", 2, 2, 1),
        ("GUNGRIFFON II 2P", 2, 2, 1),
        ("BOMBERMAN", 10, 2, 1),       // 2 to 10 players, one on each Saturn
        ("GUARDIAN HEROES", 6, 2, 1),
        ("FIGHTERS MEGAMIX", 2, 2, 1),
        ("DIE HARD", 2, 2, 1),
        ("DEATH TANK", 7, 2, 1),
        ("WINTER HEAT", 4, 2, 1),
        ("BLAST CHAMBER", 4, 2, 1),
        ("FIRE PRO WRESTLING S", 6, 2, 1),
        ("SONIC R", 5, 2, 1),
        ("STREET RACER EXTRA", 8, 2, 1),
        ("SEGA RALLY CHAMP. PLUS", 4, 2, 1),
        ("KERIOTOSSE", 4, 2, 1),
        ("THREE DIRTY DWARVES", 3, 2, 1),
        ("THREE DIRTY DWARVES 3P", 3, 2, 1),   // one player on each Saturn
        ("KERIOTOSSE 4P", 4, 2, 1),    // one player on each Saturn
    ];

    /// <summary>Titles that ONLINE.IDX leaves out: old ports that were not made from a retail disc. Take one out here and
    /// in online_idx.py once a retail disc of it is listed.</summary>
    public static readonly IReadOnlySet<string> Withdrawn = new HashSet<string>(StringComparer.Ordinal)
        { "KERIOTOSSE 4P", "GUNGRIFFON II 2P", "WARCRAFT II 2P", "THREE DIRTY DWARVES 3P" };

    /// <summary>True when ONLINE.IDX leaves this title out.</summary>
    public static bool IsWithdrawn(string title) => Withdrawn.Contains(title.Trim().ToUpperInvariant());

    const int Sector = 2352, User = 2048, PayloadSize = 216;
    static readonly (string Magic, int Extra)[] Magics = [("FDP2", 0), ("FDP3", 4), ("FDP4", 24), ("FDP5", 24)];   // FDP3 adds a mailbox, FDP4 also the save, FDP5 also the save's default

    [GeneratedRegex("FILE\\s+\"([^\"]+)\"[^\\n]*\\n\\s*TRACK\\s+0?1\\s+MODE1/2352", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex Track1Re();

    [GeneratedRegex("( *\\([^()]*\\))+ *$", RegexOptions.CultureInvariant)]
    private static partial Regex RegionRe();

    /// <summary>The list's name without its region.</summary>
    public static string Display(string name) => RegionRe().Replace(name, "").Trim(' ');

    /// <summary>Track 01's file, or null unless it is MODE1/2352.</summary>
    internal static string? Track1(string cue)
    {
        try { return Track1OrThrow(cue); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The same, but throws an IOException when the .cue cannot be read just now.</summary>
    internal static string? Track1OrThrow(string cue)
    {
        string text = File.ReadAllText(cue, Encoding.Latin1);
        if (text.Length > 65536) text = text[..65536];
        var m = Track1Re().Match(text);
        return m.Success ? Path.Combine(Path.GetDirectoryName(cue)!, m.Groups[1].Value) : null;
    }

    /// <summary>A sector's user data, cut off at the end of the file.</summary>
    static byte[] ReadUser(FileStream f, long lba)
    {
        long at = lba * Sector + 16;
        if (at >= f.Length) return [];
        f.Position = at;
        var b = new byte[(int)Math.Min(User, f.Length - at)];
        f.ReadExactly(b);
        return b;
    }

    static byte[] ReadExtent(FileStream f, long lba, long size)
    {
        var o = new List<byte>();
        for (long k = 0; k < (size + User - 1) / User; k++) o.AddRange(ReadUser(f, lba + k));
        return o.Count > size ? o.GetRange(0, (int)size).ToArray() : o.ToArray();
    }

    /// <summary>The entries of a directory on the disc; stops at a malformed one.</summary>
    static IEnumerable<(string Name, uint Lba, uint Size, bool Dir)> Records(FileStream f, long lba, long size)
    {
        var raw = ReadExtent(f, lba, size);
        int i = 0;
        while (i < raw.Length)
        {
            int n = raw[i];
            if (n == 0) { i = (i / User + 1) * User; continue; }
            var e = raw.AsSpan(i, Math.Min(n, raw.Length - i));
            if (n < 34 || 33 + e[32] > n) yield break;
            var nm = e[33..Math.Min(e.Length, 33 + e[32])];
            string name = new string([.. nm.ToArray().Select(c => c < 0x80 ? (char)c : '\uFFFD')]).Split(';')[0].ToUpperInvariant();
            yield return (name, BinaryPrimitives.ReadUInt32LittleEndian(e[2..6]), BinaryPrimitives.ReadUInt32LittleEndian(e[10..14]), (e[25] & 2) != 0);
            i += n;
        }
    }

    /// <summary>The first sector of the disc's cover file, COVER.BIN; null when the disc has none.</summary>
    public static uint? CoverLba(string bin)
    {
        try
        {
            using var f = File.OpenRead(bin);
            var pvd = ReadUser(f, 16);
            if (pvd.Length < 6 || !pvd.AsSpan(1, 5).SequenceEqual("CD001"u8)) return null;
            uint rootLba = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(158, 4)), rootSize = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(166, 4));
            var c = Records(f, rootLba, rootSize).FirstOrDefault(r => r.Name == "COVER.BIN" && !r.Dir);
            return c.Name != null && c.Size == Online.LiteCover.Size ? c.Lba : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or IndexOutOfRangeException)
        {
            return null;
        }
    }

    /// <summary>The match id and title in an online disc's payload; null when it has none. Must read as
    /// online/helper/sbhelper.py does.</summary>
    public static (uint MatchId, string Title)? ReadDisc(string cue)
    {
        string? bin = Track1(cue);
        if (bin == null) return null;
        byte[] blob;
        try
        {
            using var f = File.OpenRead(bin);
            var pvd = ReadUser(f, 16);
            if (pvd.Length < 6 || !pvd.AsSpan(1, 5).SequenceEqual("CD001"u8)) return null;
            uint rootLba = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(158, 4)), rootSize = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(166, 4));
            // our own boot files first, then the older layout
            var own = Records(f, rootLba, rootSize).FirstOrDefault(r => r.Name == OnlineBuckets.OwnDir && r.Dir);
            var sb = own.Name == null ? default : Records(f, own.Lba, own.Size).FirstOrDefault(r => r.Name == OnlineBuckets.OwnFile && !r.Dir);
            var xb = Records(f, rootLba, rootSize).FirstOrDefault(r => r.Name == "XBAND" && r.Dir);
            if (xb.Name == null && sb.Name == null) return null;
            var fb = Records(f, xb.Lba, xb.Size).FirstOrDefault(r => r.Name == "XBAND.BIN" && !r.Dir);
            if (sb.Name != null) fb = sb;
            if (fb.Name == null || fb.Size > 4 << 20) return null;
            blob = ReadExtent(f, fb.Lba, fb.Size);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or IndexOutOfRangeException)
        {
            return null;
        }
        foreach (var (magic, fixedExtra) in Magics)
        {
            var m = Encoding.ASCII.GetBytes(magic);
            for (int at = blob.AsSpan().IndexOf(m); at >= 0; at = Next(blob, m, at + 1))
            {
                int extra = fixedExtra;
                if (at + PayloadSize + extra > blob.Length) continue;
                // the length of the default save is the save block's last field; the default follows, padded to 4 bytes
                if (magic == "FDP5") extra += (BinaryPrimitives.ReadUInt16BigEndian(blob.AsSpan(at + PayloadSize + 22)) + 3) / 4 * 4;
                var v = blob.AsSpan(at, PayloadSize);
                uint id = BinaryPrimitives.ReadUInt32BigEndian(v[8..]);
                long sizes = 0;
                foreach (int o in new[] { 204, 208, 212 }) sizes += ((long)BinaryPrimitives.ReadUInt32BigEndian(v[o..]) + 3) / 4 * 4;
                if (id != 0 && at + PayloadSize + extra + sizes == blob.Length)
                {
                    var t = v.Slice(16, 32);
                    int nul = t.IndexOf((byte)0);
                    if (nul >= 0) t = t[..nul];
                    return (id, new string([.. t.ToArray().Select(c => c < 0x80 ? (char)c : '?')]));
                }
            }
        }
        return null;
    }

    static int Next(byte[] b, byte[] m, int from)
    {
        if (from >= b.Length) return -1;
        int k = b.AsSpan(from).IndexOf(m);
        return k < 0 ? -1 : from + k;
    }

    /// <summary>The order Python sorts Windows paths in, so that both writers give the same file.</summary>
    internal static int ComparePaths(string[] a, string[] b)
    {
        for (int i = 0; i < Math.Min(a.Length, b.Length); i++)
        {
            int c = string.CompareOrdinal(a[i].ToLowerInvariant(), b[i].ToLowerInvariant());
            if (c != 0) return c;
        }
        return a.Length.CompareTo(b.Length);
    }

    /// <summary>The .cue files below `online`, without folders that start with ".": those are copies a card tool set aside.
    /// ONLINE.MAN uses the same rule.</summary>
    public static IEnumerable<string> Cues(string online) =>
        // a folder that cannot be read is skipped, as in the Python version
        Directory.EnumerateFiles(online, "*", new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true,
                                                                       AttributesToSkip = 0 })
                 .Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) &&
                             !Path.GetRelativePath(online, Path.GetDirectoryName(p)!).Split(Path.DirectorySeparatorChar)
                                  .Any(d => d.StartsWith('.') && d != "."));

    /// <summary>The lines of ONLINE.IDX, one for each disc.</summary>
    public static List<string> Lines(string card, Online.OnlineGames? games = null)
    {
        string full = Path.GetFullPath(card);
        if (OnlineDir(full) is not string online) return [];
        var cues = Cues(online)
                            .Select(p => (Path: p, Parts: Path.GetRelativePath(online, p).Split(Path.DirectorySeparatorChar)))
                            .ToList();
        cues.Sort((x, y) => ComparePaths(x.Parts, y.Parts));
        var list = games ?? Online.OnlineGames.Empty;
        var rules = list.Rules;
        var listed = new Dictionary<uint, string>();
        foreach (var g in list.Games) if (g.Name != null && !g.ComingSoon) listed.TryAdd(g.MatchId, Ascii(g.Name));
        var names = Names(full);
        var lines = new List<string>();
        foreach (var (cue, _) in cues)
        {
            if (ReadDisc(cue) is not { } got || IsWithdrawn(got.Title)) continue;
            string dir = Path.GetDirectoryName(cue)!;
            string title = got.Title.ToUpperInvariant();
            var (seats, min, per) = rules.Where(r => title.Contains(r.Key, StringComparison.Ordinal)).OrderByDescending(r => r.Key.Length)
                                         .FirstOrDefault() is { Key: not null } r ? (r.Seats, r.Min, r.Per) : (2, 2, 1);
            string folder = Path.GetRelativePath(full, dir).Replace(Path.DirectorySeparatorChar, '/') + "/";
            // The helper finds the game by this title, so it must be the payload's own; another only when there is none.
            string shown = got.Title != "" ? got.Title : listed.TryGetValue(got.MatchId, out var n) ? n
                         : names.GetValueOrDefault(Path.GetRelativePath(full, cue).Replace(Path.DirectorySeparatorChar, '/'), "");
            string shownAs = Display(listed.GetValueOrDefault(got.MatchId, ""));   // what players see, written only when it differs
            string tail = shownAs != "" && shownAs != shown ? "\t" + shownAs : "";
            lines.Add(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"{got.MatchId:X8} {seats} {min} {per} {folder}\t{shown}{tail}\n"));
        }
        return lines;
    }

    /// <summary>The card's folder of online discs, or null.</summary>
    static string? OnlineDir(string full) => Directory.Exists(full)
        ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(Folder, StringComparison.OrdinalIgnoreCase))
        : null;

    /// <summary>The online discs that ONLINE.IDX does not list, such as those copied in by hand. Reads only.</summary>
    public static List<string> Unlisted(string card)
    {
        string full = Path.GetFullPath(card);
        if (OnlineDir(full) is not string online) return [];
        var listed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            string idx = Path.Combine(full, CardPaths.Folder, Name);
            if (File.Exists(idx))
                foreach (var line in Encoding.ASCII.GetString(File.ReadAllBytes(idx)).Split('\n'))
                    if (line.Split('\t')[0].Split(' ', 5) is { Length: 5 } f) listed.Add(f[4]);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        var o = new List<string>();
        foreach (var cue in Cues(online))
        {
            string folder = Path.GetRelativePath(full, Path.GetDirectoryName(cue)!).Replace(Path.DirectorySeparatorChar, '/') + "/";
            if (listed.Contains(folder) || o.Contains(folder, StringComparer.OrdinalIgnoreCase) || ReadDisc(cue) is not { } d || IsWithdrawn(d.Title)) continue;
            o.Add(folder);
        }
        return o;
    }

    /// <summary>Replaces everything but printable ASCII with '?'.</summary>
    static string Ascii(string t) => new([.. t.Select(c => c < 0x20 || c > 0x7E ? '?' : c)]);

    /// <summary>The library's name for each path, for a disc with no title of its own and none in the list.</summary>
    static Dictionary<string, string> Names(string full)
    {
        var o = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            string a = Path.Combine(full, CardPaths.Folder);
            var db = Formats.GamesDb.Read(File.ReadAllBytes(Path.Combine(a, "GAMES.DB")));
            var lib = Formats.LibraryIndex.Read(File.ReadAllBytes(Path.Combine(a, "LIBRARY.IDX")));
            var byKey = new Dictionary<string, string>();
            foreach (var r in db.Records) byKey.TryAdd(r.Key, r.TitleEn);
            foreach (var e in lib.Entries)
            {
                string t = e.TitleOverride != "" ? e.TitleOverride
                         : e.Key != "" && byKey.TryGetValue(db.Aliases.GetValueOrDefault(e.Key, e.Key), out var k) ? k : "";
                t = Ascii(t);
                if (t != "") o.TryAdd(e.Path.TrimStart('/'), t);
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or Formats.FormatException or ArgumentException
                                       or InvalidDataException) { o.Clear(); }
        return o;
    }

    /// <summary>The file's contents; null when the card has no online discs.</summary>
    public static byte[]? Build(string card, Online.OnlineGames? games = null) => Lines(card, games) is { Count: > 0 } l ? Encoding.ASCII.GetBytes(string.Concat(l)) : null;

    /// <summary>Writes ONLINE.IDX, or deletes it when there are no online discs; only on the confirmed drive. Returns its
    /// lines.</summary>
    public static List<string> Write(string card, string? confirmedIdentity = null, Online.OnlineGames? games = null)
    {
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        // a cut-off lobby update must be finished first, or its disc does not read as an online disc
        Online.RoomUpdates.ResumePending(fs);
        var lines = Lines(card, games);
        if (lines.Count > 0) fs.WriteReplace(SdPath, Encoding.ASCII.GetBytes(string.Concat(lines)));
        else if (!fs.Absent(SdPath)) fs.Delete(SdPath);
        fs.WriteReplace(TermsPath, Terms);                 // written also without online discs
        return lines;
    }
}
