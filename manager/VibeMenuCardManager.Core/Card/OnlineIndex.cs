// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.IDX: the Aether Online discs in the card's AetherOnlineGames/ folder (R11's switchboard discs, made by
// mkonline.py, each in a folder named after its game), for the menu's Create a room list and the helper's LOAD (menu/app/oncache.c games_load). A
// port of tools/omsat/online_idx.py; each disc's match id and title are read as online/helper/sbhelper.py read_disc
// reads them (Track 01's ISO9660, XBAND/XBAND.BIN, the mkdisc.py payload at its end). One ASCII line per disc:
//     <match id, 8 hex> <seats> <min players> <per Saturn> <folder>\t<title>[\t<display name>]\n
// with <folder> relative to the card root, '/' separated, ending '/'. Seats, minimum and players per Saturn come from
// the Aether Online games list (Online/OnlineGames.cs: its title keys, then Rules for the keys it does not have; the
// longest key the title contains, so KERIOTOSSE 4P is not taken for KERIOTOSSE), else 2 / 2 / 1. Every disc gets its
// line, whole: the menu streams the file (onidx.c), so there is no cap on the discs or on a line's folder and title.
// A disc whose title is Withdrawn gets none: a card that still has one (user data, never removed) loses its line on the
// next Save.
// Where it differs from online_idx.py: no online discs removes the file (online_idx.py writes it empty; onidx.c reads a
// missing file and an empty one the same: no games). A line's title is the disc's own payload title (read_disc's,
// games.json's disc_title), since the menu sends it as MY_GAMES and the helper matches by this title (lockstep or relay);
// else the games list's name for the disc's match id (OnlineGame.Name), else the library's name for it (Names). The
// optional third column is what players see (the menu's l.display, onidxscan.c om_idx_scan): the list's name with its
// region removed (Display), left out when there is none or it equals the title.
//
// Art: an online disc needs no mapping. mkdisc.py rewrites only XBAND.BIN's extent and its directory record, and the
// patch steps (mkbomb.py: the IP's first-read address and jump literal; mkgh/mkfm/mkdh/mkwh.py: the disc's own IP with
// a hook in its tail; mkdt.py: the Duke Nukem 3D disc's DUKEIP.BIN) keep the source disc's System ID, so the card scan gives AetherOnlineGames/<game>/<game>.cue Saturn
// Bomberman's own key and ART.PAK its cover (OnlineIndexTests.An_online_disc_scans_to_its_base_games_key).
using System.Buffers.Binary;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineIndex
{
    public const string Name = "ONLINE.IDX";
    public const string SdPath = "/aether/" + Name;
    public const string TermsPath = "/aether/TERMS.TXT";
    /// <summary>/aether/TERMS.TXT: Aether Online's help terms (menu/src/onterms.txt, byte for byte; ONLINE.BIN reads
    /// them from the card, menu/src/onterms.h), written with every card build.</summary>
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

    /// <summary>The card's folder of online discs (any case).</summary>
    public const string Folder = "AetherOnlineGames";

    /// <summary>(title key, seats, min players, players per Saturn): any title containing the key, as the helper's
    /// ROOM_GAMES; from R11's docs/games.md; the longest key wins. The built-in table, under the games list's own keys.</summary>
    public static readonly (string Key, int Seats, int Min, int Per)[] Rules =
    [
        ("WARCRAFT II 2P", 2, 2, 1),        // R11's lockstep discs, two consoles (Die Hard and Winter Heat go by their
        ("GUNGRIFFON II 2P", 2, 2, 1),      // base game's key; the classic relay rows are gone)
        ("BOMBERMAN", 10, 2, 1),       // Saturn Bomberman: 2-10 players, one a Saturn (the user, 2026-12-11: R11's feed)
        ("GUARDIAN HEROES", 6, 2, 1),
        ("FIGHTERS MEGAMIX", 2, 2, 1),
        ("DIE HARD", 2, 2, 1),
        ("DEATH TANK", 7, 2, 1),
        ("WINTER HEAT", 4, 2, 1),
        ("BLAST CHAMBER", 4, 2, 1),
        ("FIRE PRO WRESTLING S", 6, 2, 1),
        ("SONIC R", 5, 2, 1),
        ("STREET RACER EXTRA", 8, 2, 1),
        ("KERIOTOSSE", 4, 2, 1),
        ("THREE DIRTY DWARVES", 3, 2, 1),
        ("THREE DIRTY DWARVES 3P", 3, 2, 1),   // the 3-console port, one player each
        ("KERIOTOSSE 4P", 4, 2, 1),    // the 4-console port (K10a), one player each
    ];

    /// <summary>Aether's four lockstep ports made from classic builds, out of Aether Online until they are re-ported onto
    /// retail discs (Aether Online games are switchboard-made copies of retail images only; R11/switchboard#8). By payload
    /// title, which every build of them kept (their match ids changed). Their patches are kept off the repo for the
    /// re-port; take a title out of here when its retail disc is listed again (online_idx.py WITHDRAWN the same).</summary>
    public static readonly IReadOnlySet<string> Withdrawn = new HashSet<string>(StringComparer.Ordinal)
        { "KERIOTOSSE 4P", "GUNGRIFFON II 2P", "WARCRAFT II 2P", "THREE DIRTY DWARVES 3P" };

    /// <summary>A disc title ONLINE.IDX leaves out (Withdrawn).</summary>
    public static bool IsWithdrawn(string title) => Withdrawn.Contains(title.Trim().ToUpperInvariant());

    const int Sector = 2352, User = 2048, PayloadSize = 216;
    static readonly (string Magic, int Extra)[] Magics = [("FDP2", 0), ("FDP3", 4), ("FDP4", 24), ("FDP5", 24)];   // FDP3: a mailbox; FDP4: then the save; FDP5: then the save's default

    [GeneratedRegex("FILE\\s+\"([^\"]+)\"[^\\n]*\\n\\s*TRACK\\s+0?1\\s+MODE1/2352", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex Track1Re();

    [GeneratedRegex("( *\\([^()]*\\))+ *$", RegexOptions.CultureInvariant)]
    private static partial Regex RegionRe();

    /// <summary>A list name without its region ("(Japan)", "(USA) (Rev 1)"): the third column (online_idx.py _display).</summary>
    public static string Display(string name) => RegionRe().Replace(name, "").Trim(' ');

    /// <summary>Track 01's file beside the cue when it is MODE1/2352, else null (sbhelper _cue_track1).</summary>
    internal static string? Track1(string cue)
    {
        try { return Track1OrThrow(cue); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>As Track1, for whoever must tell "names no Track 01" from "does not read right now": a .cue that
    /// cannot be read is an IOException here.</summary>
    internal static string? Track1OrThrow(string cue)
    {
        string text = File.ReadAllText(cue, Encoding.Latin1);
        if (text.Length > 65536) text = text[..65536];
        var m = Track1Re().Match(text);
        return m.Success ? Path.Combine(Path.GetDirectoryName(cue)!, m.Groups[1].Value) : null;
    }

    /// <summary>A sector's user data, short (or empty) past the end of the file, as Python's f.read is.</summary>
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

    /// <summary>sbhelper _iso_records: (name, lba, size, isDir) for a directory's records; stops at a malformed one.</summary>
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

    /// <summary>COVER.BIN's first sector in Track 01's root (mkdisc.py's cover slot, Online.LiteCover.Size bytes), or
    /// null when the disc has none.</summary>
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

    /// <summary>(match id, title) from the payload mkdisc.py put in XBAND/XBAND.BIN, or null when the disc has none
    /// (sbhelper read_disc).</summary>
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
            // our own boot files first, then the older layout (sbhelper read_disc)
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
                // the default's length is the save block's last field; the default follows, padded to 4 (sbhelper payload_extra)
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

    /// <summary>Python's Windows path order (sorted Path objects): component by component, each case-folded.</summary>
    internal static int ComparePaths(string[] a, string[] b)
    {
        for (int i = 0; i < Math.Min(a.Length, b.Length); i++)
        {
            int c = string.CompareOrdinal(a[i].ToLowerInvariant(), b[i].ToLowerInvariant());
            if (c != 0) return c;
        }
        return a.Length.CompareTo(b.Length);
    }

    /// <summary>The .cue files below online, leaving out hidden folders: a folder whose name starts with "." and all below
    /// it (card swaps' backups, "/AetherOnlineGames/.Saturn Bomberman (USA).bak-20261203": 2026-12-10); onlineman.py's
    /// cues(), the same rule for ONLINE.IDX and ONLINE.MAN.</summary>
    public static IEnumerable<string> Cues(string online) =>
        // a folder it cannot read is skipped, not the whole walk (os.walk's default in onlineman.py)
        Directory.EnumerateFiles(online, "*", new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true,
                                                                       AttributesToSkip = 0 })
                 .Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) &&
                             !Path.GetRelativePath(online, Path.GetDirectoryName(p)!).Split(Path.DirectorySeparatorChar)
                                  .Any(d => d.StartsWith('.') && d != "."));

    /// <summary>The card's ONLINE.IDX lines, in online_idx.py's order, one a disc (its entries()).</summary>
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
            // the helper matches by this title (MY_GAMES): the payload's first, the list's display name only without one
            string shown = got.Title != "" ? got.Title : listed.TryGetValue(got.MatchId, out var n) ? n
                         : names.GetValueOrDefault(Path.GetRelativePath(full, cue).Replace(Path.DirectorySeparatorChar, '/'), "");
            string shownAs = Display(listed.GetValueOrDefault(got.MatchId, ""));   // what players see; only when it differs
            string tail = shownAs != "" && shownAs != shown ? "\t" + shownAs : "";
            lines.Add(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"{got.MatchId:X8} {seats} {min} {per} {folder}\t{shown}{tail}\n"));
        }
        return lines;
    }

    /// <summary>The card's AetherOnlineGames folder (any case), or null.</summary>
    static string? OnlineDir(string full) => Directory.Exists(full)
        ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(Folder, StringComparison.OrdinalIgnoreCase))
        : null;

    /// <summary>The folders ("AetherOnlineGames/&lt;game&gt;/") of the card's online discs that its ONLINE.IDX does not
    /// list: discs copied onto the card by hand (or a file the last save could not write). Read only; the next Save
    /// changes writes ONLINE.IDX. The same discs as Lines() lists (a Withdrawn one is not unlisted), so a saved card has none.</summary>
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

    /// <summary>Printable ASCII, anything else '?' (online_idx.py _ascii).</summary>
    static string Ascii(string t) => new([.. t.Select(c => c < 0x20 || c > 0x7E ? '?' : c)]);

    /// <summary>The name the library shows for each card path (any case): its LIBRARY.IDX title override, else its key's
    /// GAMES.DB title (through the aliases), from the card's /aether files; the last choice for a line's title, for a
    /// disc with no payload title and no list name. Characters outside printable ASCII become '?' (online_idx.py the
    /// same).</summary>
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

    /// <summary>The file's bytes, or null when the card has no online discs (then there is no file).</summary>
    public static byte[]? Build(string card, Online.OnlineGames? games = null) => Lines(card, games) is { Count: > 0 } l ? Encoding.ASCII.GetBytes(string.Concat(l)) : null;

    /// <summary>Writes /aether/ONLINE.IDX (write-then-replace), or removes it when the card has no online discs; on the
    /// confirmed volume only. Returns the lines written.</summary>
    public static List<string> Write(string card, string? confirmedIdentity = null, Online.OnlineGames? games = null)
    {
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        // a room update that was cut off is finished first: its disc reads as no online disc until it is
        Online.RoomUpdates.ResumePending(fs);
        var lines = Lines(card, games);
        if (lines.Count > 0) fs.WriteReplace(SdPath, Encoding.ASCII.GetBytes(string.Concat(lines)));
        else if (!fs.Absent(SdPath)) fs.Delete(SdPath);
        fs.WriteReplace(TermsPath, Terms);                 // the help terms, online discs or none
        return lines;
    }
}
