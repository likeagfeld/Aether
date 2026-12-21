// Aether Card Manager, GPL-3.0-or-later.
// "Disc info" for one image on the card (read only): its IP.BIN fields (SystemIdReader), the tracks its .cue lists
// (mode, start, size -- a track's size from the next track's INDEX 01 in the same file, else to the file's end), the
// files with their sizes, and the GAMES.DB entry it matched with its loader hint and compatibility notes (SPEC §5.3
// 0x2E, 0x2F, 0x30, 0x34).
using System.Globalization;
using System.Text;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Disc;

public sealed record CueTrack(int Number, string Mode, string File, long Start, long? Size);

public sealed record DiscInfoData(string Path, SystemId? Sid, int Disc, int Total, List<CueTrack> Tracks,
                                  List<(string Name, long Size)> Files, GameRecord? Record, string Key,
                                  string LoaderHint, List<string> Compat)
{
    public long TotalSize => Files.Where(f => f.Size > 0).Sum(f => f.Size);
}

public static class DiscInfo
{
    static int SectorSize(string mode) => mode.ToUpperInvariant() switch
    {
        "MODE1/2048" => 2048, "MODE2/2336" => 2336, "MODE2/2324" => 2324, "CDG" => 2448, _ => 2352,
    };

    /// <summary>The .cue's tracks: FILE, TRACK nn MODE, INDEX 01 mm:ss:ff (75 frames a second).</summary>
    public static List<CueTrack> Tracks(string cueText, Func<string, long?> fileSize)
    {
        var raw = new List<(int N, string Mode, string File, long? Sector)>();
        string file = "";
        foreach (var line in cueText.Replace("\r", "").Split('\n'))
        {
            var t = line.Trim();
            var w = t.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (w.Length == 0) continue;
            switch (w[0].ToUpperInvariant())
            {
                case "FILE":
                    int q1 = t.IndexOf('"'), q2 = q1 >= 0 ? t.IndexOf('"', q1 + 1) : -1;
                    file = q1 >= 0 && q2 > q1 ? t[(q1 + 1)..q2] : (w.Length > 1 ? w[1] : "");
                    break;
                case "TRACK" when w.Length >= 3 && int.TryParse(w[1], NumberStyles.None, CultureInfo.InvariantCulture, out int n):
                    raw.Add((n, w[2].ToUpperInvariant(), file, null));
                    break;
                case "INDEX" when w.Length >= 3 && w[1] == "01" && raw.Count > 0:
                    var m = w[2].Split(':');
                    if (m.Length == 3 && int.TryParse(m[0], out int mm) && int.TryParse(m[1], out int ss) && int.TryParse(m[2], out int ff))
                        raw[^1] = raw[^1] with { Sector = (mm * 60L + ss) * 75 + ff };
                    break;
            }
        }
        var o = new List<CueTrack>();
        for (int i = 0; i < raw.Count; i++)
        {
            var r = raw[i];
            int sz = SectorSize(r.Mode);
            long start = (r.Sector ?? 0) * sz;
            long? size = null;
            if (i + 1 < raw.Count && raw[i + 1].File == r.File && raw[i + 1].Sector is long next) size = (next - (r.Sector ?? 0)) * sz;
            else if (fileSize(r.File) is long fs) size = fs - start;
            o.Add(new CueTrack(r.N, r.Mode, r.File, start, size));
        }
        return o;
    }

    public static string LoaderText(int hint) => hint switch
    {
        1 => "Needs JHL (CWX is known to fail)",
        2 => "Needs CWX",
        3 => "Known to fail on both loaders",
        _ => "No hint: Auto uses CWX",
    };

    static readonly string[] Flags =
    [
        "The 3D Control Pad breaks its boot", "Needs the standard Control Pad", "Has a multitap issue",
        "Has an analog or mission stick issue", "Uses NetLink settings", "The in-game reset is known bad",
        "Cheats are known bad", "A save tool: no per-game saves",
    ];

    public static List<string> CompatTexts(GameRecord r)
    {
        var o = new List<string>();
        for (int b = 0; b < 8; b++) if ((r.CompatFlags & (1 << b)) != 0) o.Add(Flags[b]);
        if (r.CompatNote != "") o.Add(r.CompatNote);
        if (r.CompatRegions != 0 && o.Count > 0) o.Add("These notes apply to " + GamesDb.RegionLettersFrom(r.CompatRegions) + " discs");
        return o;
    }

    /// <summary>One image (SD path, no leading '/') on a card at root, with the key the scan or the user matched it to.</summary>
    public static DiscInfoData Read(string root, string sdPath, GamesDbData db, string key)
    {
        string host = Path.Combine(root, sdPath.Replace('/', Path.DirectorySeparatorChar));
        string dir = Path.GetDirectoryName(host) ?? root;
        SystemId? sid = null;
        try { sid = SystemIdReader.ReadImage(host); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        var (n, m) = sid != null ? SystemIdReader.DiscNM(sid.Device) : (1, 1);
        var files = new List<(string, long)>();
        long Size(string p) { try { return new FileInfo(p).Length; } catch (IOException) { return 0; } }
        if (File.Exists(host)) files.Add((Path.GetFileName(host), Size(host)));
        var tracks = new List<CueTrack>();
        if (sdPath.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && File.Exists(host))
        {
            string text;
            try { text = File.ReadAllText(host, Encoding.Latin1); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { text = ""; }
            long? FileSize(string f)
            {
                string p = Path.Combine(dir, f);
                return File.Exists(p) ? Size(p) : null;
            }
            tracks = Tracks(text, FileSize);
            foreach (var f in tracks.Select(t => t.File).Distinct(StringComparer.OrdinalIgnoreCase))
                files.Add((f, FileSize(f) ?? -1));
        }
        var rec = key != "" ? db.Records.FirstOrDefault(r => r.Key == key) : null;
        return new DiscInfoData(sdPath, sid, n, m, tracks, files, rec, key, rec != null ? LoaderText(rec.LoaderHint) : "",
                                rec != null ? CompatTexts(rec) : []);
    }
}
