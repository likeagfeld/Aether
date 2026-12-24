// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.MAN: the card's switchboard discs for R11's lab mode (switchboard #20, the S0 gate), written whenever
// the card's online discs are (with ONLINE.IDX). A port of tools/omsat/onlineman.py, byte for byte
// (contract/fixtures/online_man.json, CliParityTests); the Card Manager writes Aether cards only, so never the root
// /ONLINE.MAN that python -m omsat writes on a card without /aether.
//
// Fixed-size blocks, so a reader holds one block whatever the number of discs: a Head-byte header, then one Rec-byte
// record per disc (record i at Head + i * Rec; the file is exactly Head + discs * Rec bytes). Each block is one compact
// JSON object (printable ASCII), padded with spaces, its last byte "\n":
//     header  {"format":2,"aether_build":..,"switchboard_commit":..,"games_json_schema":..,"written":..,"discs":N}
//     record  {"disc":..,"match_id":..,"track01":..,"track01_md5":..}
// aether_build: <version>[-beta<N>]-<commit> from the build string of Aether's image (MenuImage.Active, else /autoboot.iso;
// a build without a commit, <version>-dev; none, this app's); switchboard_commit: the commit
// the pinned games.json says its discs were built from (SwitchboardManifest.BuiltFrom, what lab mode's gate compares it
// with; the bundled games.json's when it names none) and games_json_schema its games.json's; written: UTC
// yyyy-MM-ddTHH:mm:ssZ; discs: the number of records. Records, sorted by disc (then track01 path): every
// AetherOnlineGames disc ReadDisc reads whose match id the pinned games.json lists (SBLINK included); card paths from the
// root; track01_md5 is the md5 of the file on the card now, never games.json's.
//
// At the pin (agreed 2026-12-23, for a disc whose room program was changed in place): a disc with a stamp, of a game
// whose rows in the games list carry a body md5 ("rooms" with "body"), is at the pin when all three match one row that
// is not retired: the body md5 (computed here from Track 01, BodyMd5s, never the stamp's word), the game data's
// checksum (the stamp's first CRC) and the room program's id. A disc without a stamp, and any disc while the list has
// no body md5 for its game, is at the pin as before: its Track 01 md5 is the bundled games.json's.
// A disc whose Track 01 is not at the pin (SwitchboardDisc.AtPin, Pinned) still goes in with its real md5. Refused
// (OnlineManifestException, nothing written): no disc at the pin, a path that is not printable ASCII, a header or record
// that does not fit its block (a Track 01 path of about 280 characters or more). A refusal, or no disc the games list
// knows, removes an older file, so the lab never checks discs no longer there, unless that file still describes the card exactly
// (Describes: its discs are every switchboard disc on the card, any match id, by Track 01 path and md5): a card whose
// discs did not change, written at another pin (2026-12-10).
// An ONLINE.MAN that differs only in "written" is left as it is (python -m omsat online-man always writes it).
//
// /aether/ONLINE.MD5 beside it (Md5Cache, onlineman.py's Md5Cache, the same bytes: online_man.json "md5_cache"): the md5s
// already read, so a save reads only new or changed Track 01s, never the card's whole ~1 GB again. ASCII lines:
//     ONLINE.MD5 1
//     <md5> <size> <mtime> <track01 card path>        "\n" ends, sorted by path (ordinal)
// mtime: the last write time in ns since 1970-01-01 UTC (whole 100 ns, what both stat calls give alike). A Track 01 whose
// path, size and mtime are the cache's takes its md5; any other is read whole. The file then holds the Track 01s this run
// looked at (a removed disc drops out), is written only when it changed (also on a refusal: the md5s are still right) and
// is removed with no discs. One that does not parse counts as empty.
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Core.Card;

public sealed class OnlineManifestException(string message) : Exception(message);

public static partial class OnlineManifest
{
    public const string Name = "ONLINE.MAN";
    public const string SdPath = "/" + CardPaths.Folder + "/" + Name;
    public const string CacheName = "ONLINE.MD5";
    public const string CacheSdPath = "/" + CardPaths.Folder + "/" + CacheName;
    public const int Format = 2;
    public const int Head = 256;
    public const int Rec = 384;

    // a numbered beta's " beta<N>" follows the build id (menu/src/version.h OM_BETA_WORD): "<version>-beta<N>-<commit>"
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})[^\x00\s]*(?: [0-9]{4}-[0-9]{2}-[0-9]{2})?(?: beta([1-9][0-9]?)(?![0-9A-Za-z]))?")] private static partial Regex BuildRe();
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])(?: beta([1-9][0-9]?)(?![0-9A-Za-z]))?")] private static partial Regex DevRe();
    static string BetaOf(Group g) => g.Success ? "-beta" + g.Value : "";

    /// <summary>"&lt;version&gt;-&lt;commit&gt;" (or "&lt;version&gt;-dev") from an autoboot.iso's build string (its first 4 MB,
    /// as ReleaseAssembler.BuildOf); null when it has none or cannot be read.</summary>
    public static string? BuildOfIso(string iso)
    {
        try
        {
            if (!File.Exists(iso)) return null;
            var buf = new byte[4 << 20];
            int n;
            using (var f = File.OpenRead(iso)) n = f.ReadAtLeast(buf, buf.Length, throwOnEndOfStream: false);
            string text = Encoding.Latin1.GetString(buf, 0, n);
            if (BuildRe().Match(text) is { Success: true } m) return $"{m.Groups[1].Value}{BetaOf(m.Groups[3])}-{m.Groups[2].Value}";
            return DevRe().Match(text) is { Success: true } d ? $"{d.Groups[1].Value}{BetaOf(d.Groups[2])}-dev" : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The card's Aether build (its own image, MenuImage.Active: /aether/Aether.iso when launched from another
    /// menu, else /autoboot.iso), else this app's (its version and commit).</summary>
    public static string AetherBuildOf(string card)
    {
        if (BuildOfIso(Path.Combine(card, (MenuImage.Active(card) ?? MenuImage.Main).Replace('/', Path.DirectorySeparatorChar))) is string b) return b;
        var me = Update.BuildInfo.Running();
        return $"{About.Credits.Version}{(me.Beta > 0 ? "-beta" + me.Beta : "")}-{me.Commit ?? "dev"}";
    }

    sealed record Found(string Disc, string MatchId, string Track01, string Md5, bool Pinned, string[] Parts);

    static string CardPath(string full, string p)
    {
        string s = "/" + Path.GetRelativePath(full, p).Replace(Path.DirectorySeparatorChar, '/');
        if (s.Any(c => c < ' ' || c > '~'))
            throw new OnlineManifestException($"{s}: not a printable-ASCII path (ONLINE.MAN holds ASCII paths): rename it");
        return s;
    }

    static string Md5Of(string path)
    {
        using var f = File.OpenRead(path);
        return Convert.ToHexString(MD5.HashData(f)).ToLowerInvariant();
    }

    [GeneratedRegex(@"^([0-9a-f]{32}) (0|[1-9][0-9]*) (-?[0-9]+) (/[ -~]*)$")] private static partial Regex CacheLineRe();

    /// <summary>ONLINE.MD5: card path -> (size, mtime, md5). Old: as read; New: what this run looked at; Reads: the card
    /// paths read whole.</summary>
    public sealed class Md5Cache(IReadOnlyDictionary<string, (long Size, long Mtime, string Md5)>? old = null)
    {
        public const string Head = "ONLINE.MD5 1";
        public IReadOnlyDictionary<string, (long Size, long Mtime, string Md5)> Old { get; } = old ?? new Dictionary<string, (long, long, string)>();
        public SortedDictionary<string, (long Size, long Mtime, string Md5)> New { get; } = new(StringComparer.Ordinal);
        public List<string> Reads { get; } = [];

        public static Dictionary<string, (long Size, long Mtime, string Md5)> Parse(byte[]? data)
        {
            var o = new Dictionary<string, (long, long, string)>(StringComparer.Ordinal);
            if (data == null || data.Any(b => b > 0x7F)) return o;
            var lines = Encoding.ASCII.GetString(data).Split('\n');
            if (lines[0] != Head) return o;
            foreach (var line in lines.Skip(1))
                if (CacheLineRe().Match(line) is { Success: true } m &&
                    long.TryParse(m.Groups[2].Value, NumberStyles.None, CultureInfo.InvariantCulture, out long size) &&
                    long.TryParse(m.Groups[3].Value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long mtime))
                    o[m.Groups[4].Value] = (size, mtime, m.Groups[1].Value);
            return o;
        }

        public static Md5Cache Load(string hostPath)
        {
            byte[]? data = null;
            try { if (File.Exists(hostPath)) data = File.ReadAllBytes(hostPath); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            return new Md5Cache(Parse(data));
        }

        /// <summary>The file's modified time as ONLINE.MD5 keeps it: ns since 1970-01-01 UTC.</summary>
        public static long MtimeOf(FileInfo f) => (f.LastWriteTimeUtc.Ticks - DateTime.UnixEpoch.Ticks) * 100;

        public string Md5(string cardPath, string path)
        {
            var fi = new FileInfo(path);
            long size = fi.Length, mtime = MtimeOf(fi);
            string md5;
            if (Old.TryGetValue(cardPath, out var e) && e.Size == size && e.Mtime == mtime) md5 = e.Md5;
            else
            {
                md5 = Md5Of(path);
                Reads.Add(cardPath);
            }
            New[cardPath] = (size, mtime, md5);
            return md5;
        }

        /// <summary>The file's bytes; null when it holds nothing.</summary>
        public byte[]? Data()
        {
            if (New.Count == 0) return null;
            var sb = new StringBuilder(Head).Append('\n');
            foreach (var (k, v) in New)
                sb.Append(v.Md5).Append(' ').Append(v.Size.ToString(CultureInfo.InvariantCulture)).Append(' ')
                  .Append(v.Mtime.ToString(CultureInfo.InvariantCulture)).Append(' ').Append(k).Append('\n');
            return Encoding.ASCII.GetBytes(sb.ToString());
        }
    }

    [GeneratedRegex("\"written\":\"[^\"]*\"")] private static partial Regex WrittenRe();

    /// <summary>neu is old but for its written time.</summary>
    public static bool Same(byte[]? old, byte[] neu)
    {
        if (old == null || old.Length != neu.Length) return false;
        string o = Encoding.Latin1.GetString(old), n = Encoding.Latin1.GetString(neu);
        if (WrittenRe().Match(o) is not { Success: true } m) return false;
        return WrittenRe().Replace(n, m.Value, 1) == o;
    }

    /// <summary>The rule at the top of this file. rooms: the games list's rows by game; bodies: the body md5s kept.</summary>
    static bool Pinned(SwitchboardDisc e, string md5, string cue, string track01, IReadOnlyList<RoomGame>? rooms, BodyMd5s? bodies)
    {
        var rows = rooms?.FirstOrDefault(g => g.MatchId == e.MatchId)?.Rows.Where(r => r.Body != null).ToList();
        if (rows is not { Count: > 0 } || DiscStamp.OfCue(cue) is not { } ids) return e.AtPin(md5);
        var mine = rows.Where(r => r.State != "retired" && r.Id == ids.RoomId && r.Data == ids.DataCrc).ToList();
        return mine.Count > 0 && (bodies ?? new BodyMd5s()).Of(md5, track01) is string body && mine.Any(r => r.Body == body);
    }

    static List<Found> Discs(string full, SwitchboardManifest manifest, List<string>? notes, Md5Cache cache,
                             IReadOnlyList<RoomGame>? rooms = null, BodyMd5s? bodies = null)
    {
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(OnlineIndex.Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return [];
        var byId = new Dictionary<uint, SwitchboardDisc>();
        foreach (var d in manifest.Discs) byId.TryAdd(d.MatchId, d);
        var o = new List<Found>();
        foreach (var cue in OnlineIndex.Cues(online))
        {
            if (OnlineIndex.ReadDisc(cue) is not { } got) continue;
            string mid = got.MatchId.ToString("X8", CultureInfo.InvariantCulture);
            if (!byId.TryGetValue(got.MatchId, out var e))
            {
                notes?.Add($"{CardPath(full, cue)}: match id {mid} is not in switchboard's games.json (built at {SwitchboardManifest.Embedded.BuiltFrom}), left out of {Name}");
                continue;
            }
            if (OnlineIndex.Track1(cue) is not string t1 || !File.Exists(t1)) continue;
            string tp = CardPath(full, t1);         // refused before anything is cached
            string md5 = cache.Md5(tp, t1);
            o.Add(new Found(e.Disc, mid, tp, md5, Pinned(e, md5, cue, t1, rooms, bodies), tp.Split('/')));
        }
        // by disc, then Track 01 path (component by component, case-folded), as onlineman.py sorts
        o.Sort((a, b) => string.CompareOrdinal(a.Disc, b.Disc) is int c && c != 0 ? c : OnlineIndex.ComparePaths(a.Parts, b.Parts));
        return o;
    }

    /// <summary>old (an ONLINE.MAN's bytes) lists exactly the card's switchboard discs now: every disc ReadDisc reads,
    /// whatever its match id, by Track 01 path and md5 (onlineman.py's describes). False for a file that does not parse.</summary>
    public static bool Describes(string full, byte[] old, Md5Cache cache)
    {
        var listed = new HashSet<(string, string)>();
        if (Records(old) is not { } recs) return false;
        foreach (var r in recs)
        {
            if (r.Track01 is null || r.Md5 is null) return false;
            listed.Add((r.Track01, r.Md5.ToLowerInvariant()));
        }
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(OnlineIndex.Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return false;
        var now = new HashSet<(string, string)>();
        try
        {
            foreach (var cue in OnlineIndex.Cues(online))
            {
                if (OnlineIndex.ReadDisc(cue) is null) continue;
                if (OnlineIndex.Track1(cue) is not string t1 || !File.Exists(t1)) continue;
                string tp = CardPath(full, t1);
                now.Add((tp, cache.Md5(tp, t1)));
            }
        }
        catch (OnlineManifestException) { return false; }
        return listed.Count > 0 && listed.SetEquals(now);
    }

    static void CheckPin(List<Found> found)
    {
        if (!found.Any(d => d.Pinned))
            throw new OnlineManifestException(
                $"no disc's Track 01 is one switchboard's games.json (built at {SwitchboardManifest.Embedded.BuiltFrom}) lists ({string.Join(", ", found.Select(d => d.Disc))}): make them again at the pin");
    }

    /// <summary>A record as read back (a field that is not a string: null).</summary>
    public sealed record Record(string? Disc, string? MatchId, string? Track01, string? Md5);

    /// <summary>The records of an ONLINE.MAN's bytes; null when they are not format 2 with whole blocks
    /// (onlineman.py's parse).</summary>
    public static List<Record>? Records(byte[]? data)
    {
        if (data == null || data.Length < Head) return null;
        try
        {
            using var head = System.Text.Json.JsonDocument.Parse(data.AsMemory(0, Head));
            var h = head.RootElement;
            if (h.ValueKind != System.Text.Json.JsonValueKind.Object
                || !h.TryGetProperty("format", out var f) || f.ValueKind != System.Text.Json.JsonValueKind.Number || !f.TryGetInt32(out int fv) || fv != Format
                || !h.TryGetProperty("discs", out var n) || n.ValueKind != System.Text.Json.JsonValueKind.Number || !n.TryGetInt32(out int count)
                || count < 0 || data.Length != Head + (long)count * Rec)
                return null;
            for (long k = Head; k <= data.Length; k += Rec)
                if (data[k - 1] != (byte)'\n') return null;
            var o = new List<Record>(count);
            for (int i = 0; i < count; i++)
            {
                using var rec = System.Text.Json.JsonDocument.Parse(data.AsMemory(Head + i * Rec, Rec));
                var r = rec.RootElement;
                if (r.ValueKind != System.Text.Json.JsonValueKind.Object) return null;
                o.Add(new Record(S(r, "disc"), S(r, "match_id"), S(r, "track01"), S(r, "track01_md5")));
            }
            return o;
        }
        catch (System.Text.Json.JsonException) { return null; }
    }

    static string? S(System.Text.Json.JsonElement e, string k) =>
        e.TryGetProperty(k, out var v) && v.ValueKind == System.Text.Json.JsonValueKind.String ? v.GetString() : null;

    /// <summary>A block: the compact JSON, padded with spaces to size - 1, then "\n".</summary>
    static string Block(string json, int size, string what)
    {
        if (json.Length > size - 1)
            throw new OnlineManifestException($"{what}: {json.Length} bytes, over the {size - 1} an {Name} block holds: shorten it");
        return json.PadRight(size - 1) + "\n";
    }

    /// <summary>A JSON string as Python's json.dumps writes printable ASCII.</summary>
    static string J(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";

    /// <summary>The file's bytes; null when the card has no switchboard discs. OnlineManifestException when refused.
    /// manifest: the pinned games.json (SwitchboardManifest.Embedded); commit: what switchboard_commit says (default: the manifest's BuiltFrom, else the bundled games.json's); cache: the
    /// md5s of unchanged Track 01s (none: every one is read); rooms and bodies: for the rule of which disc is at the
    /// pin (the top of this file; without rooms, the Track 01 md5 alone).</summary>
    public static byte[]? Build(string card, DateTime nowUtc, SwitchboardManifest? manifest = null, string? aetherBuild = null,
                                string? commit = null, List<string>? notes = null, Md5Cache? cache = null,
                                IReadOnlyList<RoomGame>? rooms = null, BodyMd5s? bodies = null)
    {
        string full = Path.GetFullPath(card);
        manifest ??= SwitchboardManifest.Embedded;
        var found = Discs(full, manifest, notes, cache ?? new Md5Cache(), rooms, bodies);
        if (found.Count == 0) return null;
        CheckPin(found);
        var sb = new StringBuilder();
        sb.Append(Block(new StringBuilder("{\"format\":").Append(Format.ToString(CultureInfo.InvariantCulture))
          .Append(",\"aether_build\":").Append(J(aetherBuild ?? AetherBuildOf(full)))
          .Append(",\"switchboard_commit\":").Append(J(commit ?? manifest.BuiltFrom ?? SwitchboardManifest.Embedded.BuiltFrom ?? "unknown"))
          .Append(",\"games_json_schema\":").Append(manifest.Schema.ToString(CultureInfo.InvariantCulture))
          .Append(",\"written\":").Append(J(nowUtc.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture)))
          .Append(",\"discs\":").Append(found.Count.ToString(CultureInfo.InvariantCulture)).Append('}').ToString(), Head, "the header"));
        foreach (var d in found)
            sb.Append(Block("{\"disc\":" + J(d.Disc) + ",\"match_id\":" + J(d.MatchId) + ",\"track01\":" + J(d.Track01)
                            + ",\"track01_md5\":" + J(d.Md5) + "}", Rec, d.Track01));
        var data = Encoding.ASCII.GetBytes(sb.ToString());
        return data;
    }

    /// <summary>The card's ONLINE.MD5 as read (empty when rehash, missing or not parsed).</summary>
    public static Md5Cache LoadCache(Saves.CardFs fs, bool rehash = false) => rehash ? new Md5Cache() : Md5Cache.Load(fs.Host(CacheSdPath));

    /// <summary>Writes /aether/ONLINE.MD5 when it changed; removes it when it holds nothing.</summary>
    public static void SaveCache(Saves.CardFs fs, Md5Cache cache)
    {
        if (cache.Data() is not { } data)
        {
            if (!fs.Absent(CacheSdPath)) fs.Delete(CacheSdPath);
            return;
        }
        string host = fs.Host(CacheSdPath);
        if (!File.Exists(host) || !File.ReadAllBytes(host).AsSpan().SequenceEqual(data)) fs.WriteReplace(CacheSdPath, data);
    }

    /// <summary>ONLINE.MD5 without the line of one Track 01 (its card path, "/AetherOnlineGames/..."): its md5 is read
    /// again the next time, whatever the file's size and time say. For a Track 01 about to be changed in place.</summary>
    public static void Forget(Saves.CardFs fs, string track01)
    {
        string host = fs.Host(CacheSdPath);
        if (!File.Exists(host)) return;
        var old = Md5Cache.Parse(File.ReadAllBytes(host));
        if (!old.Remove(track01)) return;
        var left = new Md5Cache();
        foreach (var (k, v) in old) left.New[k] = v;
        SaveCache(fs, left);
    }

    /// <summary>Writes /aether/ONLINE.MAN (write-then-replace), or removes it when the card has no switchboard discs; on the
    /// confirmed volume only, with its ONLINE.MD5. A refusal removes an older file (one that still describes the card is kept), then throws. An ONLINE.MAN that differs
    /// only in its written time is left as it is, unless force; rehash: ONLINE.MD5 is not read. Returns the file's bytes
    /// (null: none).</summary>
    public static byte[]? Write(string card, string? confirmedIdentity = null, DateTime? nowUtc = null, SwitchboardManifest? manifest = null,
                                bool force = false, bool rehash = false, IReadOnlyList<RoomGame>? rooms = null, BodyMd5s? bodies = null)
    {
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        var cache = LoadCache(fs, rehash);
        byte[]? data;
        try { data = Build(fs.Root, nowUtc ?? DateTime.UtcNow, manifest, cache: cache, rooms: rooms, bodies: bodies); }
        catch (OnlineManifestException)
        {
            bool keep = !fs.Absent(SdPath) && Describes(fs.Root, fs.ReadAll(SdPath), cache);
            SaveCache(fs, cache);
            if (!fs.Absent(SdPath) && !keep) fs.Delete(SdPath);
            throw;
        }
        if (data == null)
        {
            // no disc this games list knows (a rebuild's ids are new to an older list): one that still describes the card stays
            bool keep = !fs.Absent(SdPath) && Describes(fs.Root, fs.ReadAll(SdPath), cache);
            SaveCache(fs, cache);
            if (!fs.Absent(SdPath) && !keep) fs.Delete(SdPath);
            return null;
        }
        SaveCache(fs, cache);
        if (force || !Same(fs.Absent(SdPath) ? null : fs.ReadAll(SdPath), data)) fs.WriteReplace(SdPath, data);
        return data;
    }
}
