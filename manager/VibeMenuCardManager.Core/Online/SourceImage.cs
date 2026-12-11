// Aether Card Manager, GPL-3.0-or-later.
// The user's own disc image as tracks, for "Make Aether Online discs": what Track 01 is and where its bytes are, so a
// patch (made against Redump's split Track 01) matches the images users actually have:
//   .cue with split tracks (Redump), a .cue with one merged .bin (cut where Redump cuts: a track starts at its INDEX 00,
//   else its INDEX 01; the first track of a file at the file's start), a .ccd with its .img (CloneCD: the same cut, LBAs
//   from the .ccd), and a TOSEC .iso (Track 01's 2,048-byte user data: each sector rebuilt as a raw Mode 1 sector,
//   Mode1Sector, as tools/omsat/mode1.py rebuilds a TOSEC ISO against Redump's Track 01), named by a .cue as MODE1/2048
//   or on its own. A .chd is not read (the window says which dump to convert it from).
// Only reads: the user's files are never written. The made disc is always split as Redump's (Track 01 its own file, every
// other track its own file, cut out of a merged one), so its cue is right whatever size the patch makes Track 01.
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Offset">where the track starts in File (bytes).</param>
/// <param name="Length">its bytes in File (for an .iso track: 2,048-byte sectors).</param>
/// <param name="Indices">(index number, frames from the track's own start).</param>
/// <param name="Extra">the track's other cue lines (FLAGS, PREGAP, POSTGAP, ISRC), carried into the made disc's cue.</param>
/// <param name="WholeFile">the track is all of File (nothing to cut out).</param>
public sealed record ImageTrack(int No, string Mode, string File, string FileType, long Offset, long Length, bool Iso,
                                IReadOnlyList<(int No, long Frames)> Indices, IReadOnlyList<string> Extra, bool WholeFile)
{
    public int SectorSize => Iso ? Mode1Sector.User : 2352;
    /// <summary>The track's raw (2,352-byte sector) size.</summary>
    public long RawLength => Iso ? Length / Mode1Sector.User * Mode1Sector.Size : Length;
}

public sealed partial class SourceImage
{
    /// <summary>The .cue, .ccd or .iso the user has.</summary>
    public required string Path { get; init; }
    /// <summary>"cue", "merged .bin", "CloneCD .img", "TOSEC .iso".</summary>
    public required string Kind { get; init; }
    public required IReadOnlyList<ImageTrack> Tracks { get; init; }
    public ImageTrack Track1 => Tracks[0];

    [GeneratedRegex("^\\s*FILE\\s+(?:\"([^\"]+)\"|(\\S+))\\s*(\\S*)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex FileRe();
    [GeneratedRegex("^\\s*TRACK\\s+(\\d+)\\s+(\\S+)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex TrackRe();
    [GeneratedRegex("^\\s*INDEX\\s+(\\d+)\\s+(\\d+):(\\d+):(\\d+)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex IndexRe();
    [GeneratedRegex("^\\s*(FLAGS|PREGAP|POSTGAP|ISRC)\\b", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex ExtraRe();

    static long Size(string p) { try { return new FileInfo(p).Length; } catch (IOException) { return -1; } }

    /// <summary>A .cue, .ccd or .iso as tracks; null when it does not read as a data disc (no Track 01 data track, a
    /// file missing).</summary>
    public static SourceImage? Open(string path)
    {
        try
        {
            string ext = System.IO.Path.GetExtension(path).ToLowerInvariant();
            return ext switch { ".cue" => Cue(path), ".ccd" => Ccd(path), ".iso" => Iso(path), _ => null };
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or FormatException or OverflowException) { return null; }
    }

    static SourceImage? Iso(string path)
    {
        long n = Size(path);
        if (n <= 0 || n % Mode1Sector.User != 0) return null;
        return new SourceImage
        {
            Path = path, Kind = "TOSEC .iso",
            Tracks = [new ImageTrack(1, "MODE1/2352", path, "BINARY", 0, n, true, [(1, 0)], [], true)],
        };
    }

    sealed class RawTrack { public int No; public string Mode = ""; public Dictionary<int, long> Index = []; public List<string> Extra = []; }

    static SourceImage? Cue(string path)
    {
        string text = File.ReadAllText(path, Encoding.Latin1);
        if (text.Length > 1 << 20) return null;
        string dir = System.IO.Path.GetDirectoryName(path)!;
        var files = new List<(string File, string Type, List<RawTrack> Tracks)>();
        foreach (var raw in text.Replace("\r", "").Split('\n'))
        {
            if (FileRe().Match(raw) is { Success: true } f)
            {
                string name = f.Groups[1].Success ? f.Groups[1].Value : f.Groups[2].Value;
                files.Add((System.IO.Path.Combine(dir, name.Replace('\\', System.IO.Path.DirectorySeparatorChar)), f.Groups[3].Value.ToUpperInvariant(), []));
            }
            else if (TrackRe().Match(raw) is { Success: true } t && files.Count > 0)
                files[^1].Tracks.Add(new RawTrack { No = int.Parse(t.Groups[1].Value, CultureInfo.InvariantCulture), Mode = t.Groups[2].Value.ToUpperInvariant() });
            else if (IndexRe().Match(raw) is { Success: true } x && files.Count > 0 && files[^1].Tracks.Count > 0)
            {
                long fr = (long.Parse(x.Groups[2].Value, CultureInfo.InvariantCulture) * 60 + long.Parse(x.Groups[3].Value, CultureInfo.InvariantCulture)) * 75
                          + long.Parse(x.Groups[4].Value, CultureInfo.InvariantCulture);
                files[^1].Tracks[^1].Index[int.Parse(x.Groups[1].Value, CultureInfo.InvariantCulture)] = fr;
            }
            else if (ExtraRe().IsMatch(raw) && files.Count > 0 && files[^1].Tracks.Count > 0)
                files[^1].Tracks[^1].Extra.Add(raw.Trim());
        }
        var o = new List<ImageTrack>();
        bool merged = false;
        foreach (var (file, type, ts) in files)
        {
            long size = Size(file);
            if (size < 0) return null;
            if (ts.Count == 0) continue;
            bool iso = ts[0].Mode == "MODE1/2048";
            if (iso && ts.Count > 1) return null;                  // an .iso holding more than Track 01: not a layout we cut
            int ss = iso ? Mode1Sector.User : 2352;
            var starts = ts.Select((t, i) => i == 0 ? 0 : t.Index.GetValueOrDefault(0, t.Index.GetValueOrDefault(1, 0))).ToList();
            if (ts.Count > 1) merged = true;
            for (int i = 0; i < ts.Count; i++)
            {
                long start = starts[i] * ss, end = i + 1 < ts.Count ? starts[i + 1] * ss : size;
                if (end < start || end > size) return null;
                var idx = ts[i].Index.OrderBy(kv => kv.Key).Select(kv => (kv.Key, kv.Value - starts[i])).ToList();
                if (idx.Count == 0) idx.Add((1, 0));
                o.Add(new ImageTrack(ts[i].No, iso ? "MODE1/2352" : ts[i].Mode, file, type == "" ? "BINARY" : type, start, end - start, iso, idx, ts[i].Extra,
                                     ts.Count == 1));
            }
        }
        if (o.Count == 0 || o[0].No != 1 || !o[0].Mode.StartsWith("MODE1", StringComparison.Ordinal)) return null;
        return new SourceImage { Path = path, Kind = o[0].Iso ? "TOSEC .iso" : merged ? "merged .bin" : "cue", Tracks = o };
    }

    /// <summary>CloneCD: [TRACK n] MODE=0 (audio) / 1 / 2, INDEX 0=lba, INDEX 1=lba; the image is the .img beside it.</summary>
    static SourceImage? Ccd(string path)
    {
        string img = System.IO.Path.ChangeExtension(path, ".img");
        long size = Size(img);
        if (size <= 0) return null;
        var ts = new List<RawTrack>();
        RawTrack? cur = null;
        foreach (var raw in File.ReadAllText(path, Encoding.Latin1).Replace("\r", "").Split('\n'))
        {
            string l = raw.Trim();
            if (l.StartsWith("[TRACK ", StringComparison.OrdinalIgnoreCase) && l.EndsWith(']'))
            {
                cur = new RawTrack { No = int.Parse(l[7..^1].Trim(), CultureInfo.InvariantCulture) };
                ts.Add(cur);
            }
            else if (l.StartsWith('[')) cur = null;
            else if (cur != null && l.Split('=') is [var k, var v])
            {
                k = k.Trim().ToUpperInvariant(); v = v.Trim();
                if (k == "MODE") cur.Mode = v switch { "0" => "AUDIO", "1" => "MODE1/2352", "2" => "MODE2/2352", _ => "?" };
                else if (k.StartsWith("INDEX ", StringComparison.Ordinal)) cur.Index[int.Parse(k[6..], CultureInfo.InvariantCulture)] = long.Parse(v, CultureInfo.InvariantCulture);
            }
        }
        ts.Sort((a, b) => a.No.CompareTo(b.No));
        if (ts.Count == 0 || ts[0].No != 1 || ts[0].Mode != "MODE1/2352") return null;
        var starts = ts.Select((t, i) => i == 0 ? 0 : t.Index.GetValueOrDefault(0, t.Index.GetValueOrDefault(1, 0))).ToList();
        var o = new List<ImageTrack>();
        for (int i = 0; i < ts.Count; i++)
        {
            long start = starts[i] * 2352, end = i + 1 < ts.Count ? starts[i + 1] * 2352 : size;
            if (end < start || end > size) return null;
            var idx = ts[i].Index.OrderBy(kv => kv.Key).Select(kv => (kv.Key, kv.Value - starts[i])).Where(x => x.Item2 >= 0).ToList();
            if (idx.Count == 0) idx.Add((1, 0));
            o.Add(new ImageTrack(ts[i].No, ts[i].Mode, img, "BINARY", start, end - start, false, idx, [], ts.Count == 1));
        }
        return new SourceImage { Path = path, Kind = "CloneCD .img", Tracks = o };
    }

    /// <summary>Track 01 as raw 2,352-byte sectors, in blocks, to `sink` (rebuilt from user data for an .iso).</summary>
    public void ReadTrack1(Action<ReadOnlySpan<byte>> sink, CancellationToken token = default)
    {
        var t = Track1;
        using var f = new FileStream(t.File, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        f.Position = t.Offset;
        long left = t.Length;
        if (!t.Iso)
        {
            var buf = new byte[1 << 20];
            while (left > 0)
            {
                token.ThrowIfCancellationRequested();
                int n = f.Read(buf, 0, (int)Math.Min(buf.Length, left));
                if (n <= 0) throw new IOException($"{System.IO.Path.GetFileName(t.File)} is shorter than its cue says");
                sink(buf.AsSpan(0, n));
                left -= n;
            }
            return;
        }
        const int Batch = 256;
        var user = new byte[Mode1Sector.User * Batch];
        var raw = new byte[Mode1Sector.Size * Batch];
        int lba = 0;
        while (left > 0)
        {
            token.ThrowIfCancellationRequested();
            int want = (int)Math.Min(user.Length, left);
            f.ReadExactly(user, 0, want);
            int secs = want / Mode1Sector.User;
            for (int s = 0; s < secs; s++) Mode1Sector.Build(lba++, user.AsSpan(s * Mode1Sector.User, Mode1Sector.User), raw.AsSpan(s * Mode1Sector.Size, Mode1Sector.Size));
            sink(raw.AsSpan(0, secs * Mode1Sector.Size));
            left -= want;
        }
    }

    public byte[] ReadTrack1Bytes(CancellationToken token = default)
    {
        var o = new byte[Track1.RawLength];
        int at = 0;
        ReadTrack1(b => { b.CopyTo(o.AsSpan(at)); at += b.Length; }, token);
        return o;
    }

    public uint Track1Crc(CancellationToken token = default)
    {
        var c = new System.IO.Hashing.Crc32();
        ReadTrack1(b => c.Append(b), token);
        return c.GetCurrentHashAsUInt32();
    }

    /// <summary>Copies a track's bytes (a whole file, or the part of a merged one) to `to`, which must not exist.</summary>
    public static void CopyTrack(ImageTrack t, string to, CancellationToken token = default)
    {
        using var src = new FileStream(t.File, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        using var dst = new FileStream(to, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20);
        src.Position = t.Offset;
        var buf = new byte[1 << 20];
        long left = t.Length;
        while (left > 0)
        {
            token.ThrowIfCancellationRequested();
            int n = src.Read(buf, 0, (int)Math.Min(buf.Length, left));
            if (n <= 0) throw new IOException($"{System.IO.Path.GetFileName(t.File)} is shorter than its cue says");
            dst.Write(buf, 0, n);
            left -= n;
        }
    }

    static string Msf(long frames) => $"{frames / 4500:00}:{frames / 75 % 60:00}:{frames % 75:00}";

    /// <summary>The made disc's cue: one FILE a track (Track 01 under `track1File`, the others under `names`).</summary>
    public string MadeCue(string track1File, IReadOnlyDictionary<int, string> names)
    {
        var sb = new StringBuilder();
        foreach (var t in Tracks)
        {
            string name = t.No == 1 ? track1File : names[t.No];
            sb.Append($"FILE \"{name}\" {(t.No == 1 ? "BINARY" : t.FileType)}\r\n");
            sb.Append($"  TRACK {t.No:00} {t.Mode}\r\n");
            foreach (var e in t.Extra) sb.Append("    ").Append(e).Append("\r\n");
            foreach (var (no, fr) in t.Indices) sb.Append($"    INDEX {no:00} {Msf(fr)}\r\n");
        }
        return sb.ToString();
    }
}
