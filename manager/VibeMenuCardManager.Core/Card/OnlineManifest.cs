// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.MAN: the card's switchboard discs for R11's lab mode (switchboard #20, the S0 gate), written whenever
// the card's online discs are (with ONLINE.IDX). A port of tools/omsat/onlineman.py, byte for byte
// (contract/fixtures/online_man.json, CliParityTests); the Card Manager writes Aether cards only, so never the root
// /ONLINE.MAN that python -m omsat writes on a card without /aether.
//
// One compact JSON object (no spaces, no newline), printable-ASCII paths, at most Max bytes:
//     {"format":1,"front":..,"aether_build":..,"switchboard_commit":..,"games_json_schema":..,"written":..,"discs":[..]}
// front: "aether" or "switchboard", the front the discs were built with; aether_build: <version>-<commit> from the card's
// /autoboot.iso build string (a build without a commit, <version>-dev; none, this app's); switchboard_commit: the commit
// the pinned games.json says its discs were built from (SwitchboardManifest.BuiltFrom, what lab mode's gate compares it
// with; the pin, SwitchboardManifest.Commit, when it names none) and games_json_schema its games.json's; written: UTC yyyy-MM-ddTHH:mm:ssZ. discs: each
// {"disc","match_id","track01","track01_md5"}, sorted by disc (then track01 path): every AetherOnlineGames disc
// ReadDisc reads whose match id the pinned games.json lists (SBLINK included); card paths from the root; track01_md5 is
// the md5 of the file on the card now, never games.json's.
//
// front: each Track 01 md5 through SwitchboardDisc.FrontOf. A disc it does not know goes in with its real md5 and does
// not vote, nor does one both fronts make alike (the same md5 twice: SBLINK; only such discs: "switchboard"); every known disc must say the same front. Refused (OnlineManifestException, nothing written): fronts that
// disagree or none known, a path that is not printable ASCII, a file over Max bytes (the disc forwards only that much,
// else status 13). A refusal, or no such discs, removes an older file, so the lab never checks discs no longer there,
// unless that file still describes the card exactly (Describes: its discs are every switchboard disc on the card, any
// match id, by Track 01 path and md5): a card whose discs did not change, written at another pin (2026-12-10).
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
    public const int Max = 4096;
    public const int Format = 1;

    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})")] private static partial Regex BuildRe();
    [GeneratedRegex(CardPaths.BuildWord + @" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])")] private static partial Regex DevRe();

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
            if (BuildRe().Match(text) is { Success: true } m) return $"{m.Groups[1].Value}-{m.Groups[2].Value}";
            return DevRe().Match(text) is { Success: true } d ? $"{d.Groups[1].Value}-dev" : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The card's Aether build, else this app's (its version and commit).</summary>
    public static string AetherBuildOf(string card) =>
        BuildOfIso(Path.Combine(card, "autoboot.iso")) ?? $"{About.Credits.Version}-{Update.BuildInfo.Running().Commit ?? "dev"}";

    sealed record Found(string Disc, string MatchId, string Track01, string Md5, string? Front, string[] Parts, bool Either = false);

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

    static List<Found> Discs(string full, SwitchboardManifest manifest, List<string>? notes, Md5Cache cache)
    {
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(OnlineIndex.Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return [];
        var byId = new Dictionary<uint, SwitchboardDisc>();
        foreach (var d in manifest.Discs) byId.TryAdd(d.MatchId, d);
        var o = new List<Found>();
        foreach (var cue in Directory.EnumerateFiles(online, "*", SearchOption.AllDirectories).Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            if (OnlineIndex.ReadDisc(cue) is not { } got) continue;
            string mid = got.MatchId.ToString("X8", CultureInfo.InvariantCulture);
            if (!byId.TryGetValue(got.MatchId, out var e))
            {
                notes?.Add($"{CardPath(full, cue)}: match id {mid} is not in switchboard's games.json at {SwitchboardManifest.Commit}, left out of {Name}");
                continue;
            }
            if (OnlineIndex.Track1(cue) is not string t1 || !File.Exists(t1)) continue;
            string tp = CardPath(full, t1);         // refused before anything is cached
            string md5 = cache.Md5(tp, t1);
            // a disc both fronts make alike (the same md5 twice: SBLINK) does not vote
            string? front = e.FrontOf(md5);
            bool either = front != null && string.Equals(e.Track01Md5, e.Track01Md5Aether, StringComparison.OrdinalIgnoreCase);
            o.Add(new Found(e.Disc, mid, tp, md5, either ? null : front, tp.Split('/'), either));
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
        try
        {
            using var doc = System.Text.Json.JsonDocument.Parse(old);
            foreach (var d in doc.RootElement.GetProperty("discs").EnumerateArray())
                listed.Add((d.GetProperty("track01").GetString()!, d.GetProperty("track01_md5").GetString()!.ToLowerInvariant()));
        }
        catch (Exception e) when (e is System.Text.Json.JsonException or KeyNotFoundException or InvalidOperationException or NullReferenceException)
        {
            return false;
        }
        string? online = Directory.Exists(full)
            ? Directory.EnumerateDirectories(full).FirstOrDefault(d => Path.GetFileName(d).Equals(OnlineIndex.Folder, StringComparison.OrdinalIgnoreCase))
            : null;
        if (online == null) return false;
        var now = new HashSet<(string, string)>();
        try
        {
            foreach (var cue in Directory.EnumerateFiles(online, "*", SearchOption.AllDirectories).Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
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

    static string FrontOf(List<Found> found)
    {
        var known = found.Where(d => d.Front != null).Select(d => d.Front!).Distinct().ToList();
        if (known.Count > 1)
            throw new OnlineManifestException(
                $"the discs were built with different fronts (switchboard: {string.Join(", ", found.Where(d => d.Front == "switchboard").Select(d => d.Disc))}; " +
                $"aether: {string.Join(", ", found.Where(d => d.Front == "aether").Select(d => d.Disc))}): make them again with one");
        if (known.Count == 0 && found.Any(d => d.Either)) return "switchboard";     // only discs both fronts make alike
        if (known.Count == 0)
            throw new OnlineManifestException(
                $"no disc's Track 01 is one switchboard's games.json at {SwitchboardManifest.Commit} lists ({string.Join(", ", found.Select(d => d.Disc))}): make them again at the pin");
        return known[0];
    }

    /// <summary>A JSON string as Python's json.dumps writes printable ASCII.</summary>
    static string J(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";

    /// <summary>The file's bytes; null when the card has no switchboard discs. OnlineManifestException when refused.
    /// manifest: the pinned games.json (SwitchboardManifest.Embedded); commit: what switchboard_commit says (default: the manifest's BuiltFrom, else SwitchboardManifest.Commit); cache: the
    /// md5s of unchanged Track 01s (none: every one is read).</summary>
    public static byte[]? Build(string card, DateTime nowUtc, SwitchboardManifest? manifest = null, string? aetherBuild = null,
                                string? commit = null, List<string>? notes = null, Md5Cache? cache = null)
    {
        string full = Path.GetFullPath(card);
        manifest ??= SwitchboardManifest.Embedded;
        var found = Discs(full, manifest, notes, cache ?? new Md5Cache());
        if (found.Count == 0) return null;
        var sb = new StringBuilder();
        sb.Append("{\"format\":").Append(Format.ToString(CultureInfo.InvariantCulture))
          .Append(",\"front\":").Append(J(FrontOf(found)))
          .Append(",\"aether_build\":").Append(J(aetherBuild ?? AetherBuildOf(full)))
          .Append(",\"switchboard_commit\":").Append(J(commit ?? manifest.BuiltFrom ?? SwitchboardManifest.Commit))
          .Append(",\"games_json_schema\":").Append(manifest.Schema.ToString(CultureInfo.InvariantCulture))
          .Append(",\"written\":").Append(J(nowUtc.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture)))
          .Append(",\"discs\":[");
        for (int i = 0; i < found.Count; i++)
        {
            var d = found[i];
            if (i > 0) sb.Append(',');
            sb.Append("{\"disc\":").Append(J(d.Disc)).Append(",\"match_id\":").Append(J(d.MatchId))
              .Append(",\"track01\":").Append(J(d.Track01)).Append(",\"track01_md5\":").Append(J(d.Md5)).Append('}');
        }
        sb.Append("]}");
        var data = Encoding.ASCII.GetBytes(sb.ToString());
        if (data.Length > Max)
            throw new OnlineManifestException($"{Name} would be {data.Length} bytes, over the {Max} the disc reads ({found.Count} discs): not written");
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

    /// <summary>Writes /aether/ONLINE.MAN (write-then-replace), or removes it when the card has no switchboard discs; on the
    /// confirmed volume only, with its ONLINE.MD5. A refusal removes an older file (one that still describes the card is kept), then throws. An ONLINE.MAN that differs
    /// only in its written time is left as it is, unless force; rehash: ONLINE.MD5 is not read. Returns the file's bytes
    /// (null: none).</summary>
    public static byte[]? Write(string card, string? confirmedIdentity = null, DateTime? nowUtc = null, SwitchboardManifest? manifest = null,
                                bool force = false, bool rehash = false)
    {
        var fs = new Saves.CardFs(card, confirmedIdentity);
        fs.Verify();
        var cache = LoadCache(fs, rehash);
        byte[]? data;
        try { data = Build(fs.Root, nowUtc ?? DateTime.UtcNow, manifest, cache: cache); }
        catch (OnlineManifestException)
        {
            bool keep = !fs.Absent(SdPath) && Describes(fs.Root, fs.ReadAll(SdPath), cache);
            SaveCache(fs, cache);
            if (!fs.Absent(SdPath) && !keep) fs.Delete(SdPath);
            throw;
        }
        SaveCache(fs, cache);
        if (data == null)
        {
            if (!fs.Absent(SdPath)) fs.Delete(SdPath);
        }
        else if (force || !Same(fs.Absent(SdPath) ? null : fs.ReadAll(SdPath), data)) fs.WriteReplace(SdPath, data);
        return data;
    }
}
