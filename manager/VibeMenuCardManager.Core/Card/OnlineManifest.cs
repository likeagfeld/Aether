// Aether Card Manager, GPL-3.0-or-later.
// Writes /aether/ONLINE.MAN and its cache ONLINE.MD5, byte for byte as tools/omsat/onlineman.py, which describes both formats.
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

    // a numbered beta's " beta<N>" follows the build id and becomes "<version>-beta<N>-<commit>"
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})[^\x00\s]*(?: [0-9]{4}-[0-9]{2}-[0-9]{2})?(?: beta([1-9][0-9]?)(?![0-9A-Za-z]))?")] private static partial Regex BuildRe();
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])(?: beta([1-9][0-9]?)(?![0-9A-Za-z]))?")] private static partial Regex DevRe();
    static string BetaOf(Group g) => g.Success ? "-beta" + g.Value : "";

    /// <summary>"&lt;version&gt;-&lt;commit&gt;" (or "-dev") from an image's build text; null when it has none.</summary>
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

    /// <summary>The Aether build on the card, else this program's own.</summary>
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

    /// <summary>ONLINE.MD5, the sums already read. Old: as read. New: the discs of this run. Reads: the files that were
    /// read whole.</summary>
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

        /// <summary>A file's time as ONLINE.MD5 keeps it: nanoseconds since 1970, UTC.</summary>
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

        /// <summary>The file's contents; null when there is nothing to keep.</summary>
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

    /// <summary>True when only the time written differs.</summary>
    public static bool Same(byte[]? old, byte[] neu)
    {
        if (old == null || old.Length != neu.Length) return false;
        string o = Encoding.Latin1.GetString(old), n = Encoding.Latin1.GetString(neu);
        if (WrittenRe().Match(o) is not { Success: true } m) return false;
        return WrittenRe().Replace(n, m.Value, 1) == o;
    }

    /// <summary>True when a disc is one the pinned list knows. A stamped disc whose game has body sums must match one row
    /// that is not retired in body sum (read from the disc, never taken from the stamp), game data and room program; any
    /// other goes by its Track 01's md5.</summary>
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
            string tp = CardPath(full, t1);         // a refused path must not get into the cache
            string md5 = cache.Md5(tp, t1);
            o.Add(new Found(e.Disc, mid, tp, md5, Pinned(e, md5, cue, t1, rooms, bodies), tp.Split('/')));
        }
        // sorted as onlineman.py sorts, by disc, then Track 01's path
        o.Sort((a, b) => string.CompareOrdinal(a.Disc, b.Disc) is int c && c != 0 ? c : OnlineIndex.ComparePaths(a.Parts, b.Parts));
        return o;
    }

    /// <summary>True when an older manifest still lists exactly the card's discs, by path and md5.</summary>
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

    /// <summary>One record as read back; null for a field that is no string.</summary>
    public sealed record Record(string? Disc, string? MatchId, string? Track01, string? Md5);

    /// <summary>The records of a manifest; null unless it is format 2 with whole blocks.</summary>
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

    /// <summary>One block: the JSON, padded with spaces to its fixed size, with "\n" at the end.</summary>
    static string Block(string json, int size, string what)
    {
        if (json.Length > size - 1)
            throw new OnlineManifestException($"{what}: {json.Length} bytes, over the {size - 1} an {Name} block holds: shorten it");
        return json.PadRight(size - 1) + "\n";
    }

    /// <summary>A JSON string as Python writes it, for printable ASCII.</summary>
    static string J(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";

    /// <summary>The manifest's contents; null without online discs, OnlineManifestException when refused. Without `cache`
    /// every disc is read whole; `rooms` and `bodies` are for the rule at Pinned.</summary>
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

    /// <summary>The card's ONLINE.MD5; empty when missing, damaged or `rehash`.</summary>
    public static Md5Cache LoadCache(Saves.CardFs fs, bool rehash = false) => rehash ? new Md5Cache() : Md5Cache.Load(fs.Host(CacheSdPath));

    /// <summary>Writes ONLINE.MD5 when it changed, and deletes it when it is empty.</summary>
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

    /// <summary>Drops a disc's line from ONLINE.MD5. Call this before changing its Track 01 in place: size and time may not
    /// show the change.</summary>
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

    /// <summary>Writes ONLINE.MAN on the confirmed drive, or deletes it without online discs. A refusal also deletes an
    /// older one, unless that still describes the card, and then throws. One that differs only in its time stays, unless
    /// `force`.</summary>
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
            // no disc the list knows: an older manifest that still describes the card stays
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
