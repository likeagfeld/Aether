// Aether Card Manager, GPL-3.0-or-later.
// Converts CHD and CloneCD images to CUE/BIN in a folder on this PC, never over a file. Other forms are only named.
using System.Diagnostics;
using System.Globalization;
using System.Text;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.Core.Disc;

public enum ConvertKind { Chd, Ccd, Cdi, Mds, Other }

public sealed record ConvertResult(string Source, bool Ok, string Message, List<string> Written);

public static class DiscConvert
{
    public static ConvertKind KindOf(string path) => Path.GetExtension(path).ToLowerInvariant() switch
    {
        ".chd" => ConvertKind.Chd, ".ccd" or ".img" => ConvertKind.Ccd, ".cdi" => ConvertKind.Cdi, ".mds" or ".mdf" => ConvertKind.Mds,
        _ => ConvertKind.Other,
    };

    /// <summary>The player's own chdman, else the first on the PATH, else null; it is never shipped.</summary>
    public static string? FindChdman(string? userPath, string? pathVar = null)
    {
        if (!string.IsNullOrWhiteSpace(userPath) && File.Exists(userPath)) return userPath;
        string exe = OperatingSystem.IsWindows() ? "chdman.exe" : "chdman";
        foreach (var d in (pathVar ?? Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
        {
            try { string p = Path.Combine(d.Trim('"'), exe); if (File.Exists(p)) return p; }
            catch (ArgumentException) { }
        }
        return null;
    }

    static string Msf(long lba) => $"{lba / 4500:00}:{lba / 75 % 60:00}:{lba % 75:00}";

    /// <summary>The .cue for a CloneCD image; throws FormatException, with the reason, when it cannot be converted.</summary>
    public static string CueFromCcd(string ccdText, string binName)
    {
        var tracks = new SortedDictionary<int, (int Mode, SortedDictionary<int, long> Index)>();
        int sessions = 1;
        int cur = -1;
        foreach (var raw in ccdText.Replace("\r", "").Split('\n'))
        {
            string l = raw.Trim();
            if (l.StartsWith('['))
            {
                cur = -1;
                string h = l.Trim('[', ']').Trim();
                if (h.StartsWith("TRACK ", StringComparison.OrdinalIgnoreCase) && int.TryParse(h[6..], NumberStyles.None, CultureInfo.InvariantCulture, out int n))
                    tracks[cur = n] = (-1, new SortedDictionary<int, long>());
                continue;
            }
            int eq = l.IndexOf('=');
            if (eq < 0) continue;
            string k = l[..eq].Trim(), v = l[(eq + 1)..].Trim();
            if (k.Equals("Sessions", StringComparison.OrdinalIgnoreCase) && int.TryParse(v, out int s)) sessions = s;
            if (cur < 0) continue;
            if (k.Equals("MODE", StringComparison.OrdinalIgnoreCase) && int.TryParse(v, out int m)) tracks[cur] = (m, tracks[cur].Index);
            else if (k.StartsWith("INDEX ", StringComparison.OrdinalIgnoreCase) && int.TryParse(k[6..], out int ix) && long.TryParse(v, out long lba))
                tracks[cur].Index[ix] = lba;
        }
        if (sessions != 1) throw new FormatException($"this CloneCD image has {sessions} sessions; only a single-session disc converts");
        if (tracks.Count == 0) throw new FormatException("no [TRACK n] entries in the .ccd");
        var sb = new StringBuilder();
        sb.Append("FILE \"").Append(binName).Append("\" BINARY\r\n");
        foreach (var (n, (mode, index)) in tracks)
        {
            string type = mode switch { 0 => "AUDIO", 1 => "MODE1/2352", 2 => "MODE2/2352", _ => throw new FormatException($"track {n}: unknown MODE {mode}") };
            if (!index.ContainsKey(1)) throw new FormatException($"track {n} has no INDEX 1");
            sb.Append($"  TRACK {n:00} {type}\r\n");
            foreach (var (i, lba) in index) sb.Append($"    INDEX {i:00} {Msf(lba)}\r\n");
        }
        return sb.ToString();
    }

    /// <summary>Converts one image. After a failure or a cancel only the files it made are deleted.</summary>
    public static ConvertResult Convert(string source, string outDir, string? chdman, ProgressMeter? meter = null, CancellationToken token = default)
    {
        string stem = Path.GetFileNameWithoutExtension(source);
        string cue = Path.Combine(outDir, stem + ".cue"), bin = Path.Combine(outDir, stem + ".bin");
        var made = new List<string>();
        ConvertResult Fail(string why)
        {
            foreach (var f in made) try { File.Delete(f); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            return new ConvertResult(source, false, why, []);
        }
        try
        {
            var kind = KindOf(source);
            if (kind is ConvertKind.Cdi) return Fail("DiscJuggler (.cdi) is a closed format the Card Manager cannot read; convert it with a tool such as CDI2NERO or IsoBuster first.");
            if (kind is ConvertKind.Mds) return Fail("Alcohol 120% (.mds/.mdf) is a closed format the Card Manager cannot read; convert it with a tool such as IsoBuster first.");
            if (kind is ConvertKind.Other) return Fail("Not a format this converts (CHD, or CloneCD .ccd/.img).");
            Directory.CreateDirectory(outDir);
            if (File.Exists(cue) || File.Exists(bin)) return Fail($"{Path.GetFileName(cue)} or {Path.GetFileName(bin)} is already in {outDir}: nothing is ever written over.");
            if (kind == ConvertKind.Ccd)
            {
                string ccd = Path.ChangeExtension(source, ".ccd"), img = Path.ChangeExtension(source, ".img");
                if (!File.Exists(ccd) || !File.Exists(img)) return Fail("A CloneCD image needs both its .ccd and its .img, side by side.");
                string text = CueFromCcd(File.ReadAllText(ccd, Encoding.Latin1), Path.GetFileName(bin));
                long len = new FileInfo(img).Length;
                if (len % 2352 != 0) return Fail("The .img is not a complete CloneCD image.");
                using (var o = new FileStream(cue, FileMode.CreateNew, FileAccess.Write)) { made.Add(cue); o.Write(new UTF8Encoding(false).GetBytes(text)); }
                using (var i = File.OpenRead(img))
                using (var o = new FileStream(bin, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20))
                {
                    made.Add(bin);
                    int mb = (int)Math.Max(1, (len + (1 << 20) - 1) >> 20);
                    meter?.Step($"Converting {Path.GetFileName(source)}", mb);
                    var buf = new byte[1 << 20];
                    int n;
                    while ((n = i.Read(buf, 0, buf.Length)) > 0)
                    {
                        token.ThrowIfCancellationRequested();
                        o.Write(buf, 0, n);
                        meter?.Done($"{o.Length >> 20} MB");
                    }
                }
                return new ConvertResult(source, true, "Converted", made);
            }
            // CHD through chdman
            if (chdman == null) return Fail("CHD needs chdman (part of MAME): install it or point the Card Manager at chdman, then convert again.");
            meter?.Step($"Converting {Path.GetFileName(source)} with chdman", 100);
            // Create both files first, so that they are ours for certain; only then may chdman overwrite them (-f).
            foreach (var f in new[] { cue, bin }) { new FileStream(f, FileMode.CreateNew, FileAccess.Write).Dispose(); made.Add(f); }
            var psi = new ProcessStartInfo(chdman) { RedirectStandardError = true, RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true };
            foreach (var a in new[] { "extractcd", "-i", source, "-o", cue, "-ob", bin, "-f" }) psi.ArgumentList.Add(a);
            using var p = Process.Start(psi) ?? throw new IOException("chdman did not start");
            var err = new StringBuilder();
            int last = 0;
            void Line(string? l)
            {
                if (l == null) return;
                lock (err) err.AppendLine(l);
                int pc = l.IndexOf('%');
                if (pc > 0 && double.TryParse(l[..pc].Split(' ', ',').Last(), NumberStyles.Float, CultureInfo.InvariantCulture, out double v) && (int)v > last)
                    for (; last < (int)v; last++) meter?.Done($"{(int)v}%");
            }
            p.ErrorDataReceived += (_, e) => Line(e.Data);
            p.OutputDataReceived += (_, e) => Line(e.Data);
            p.BeginErrorReadLine(); p.BeginOutputReadLine();
            while (!p.WaitForExit(200))
                if (token.IsCancellationRequested) { try { p.Kill(true); } catch (InvalidOperationException) { } p.WaitForExit(); throw new OperationCanceledException(token); }
            p.WaitForExit();
            if (p.ExitCode != 0 || new FileInfo(cue).Length == 0 || new FileInfo(bin).Length == 0)
                return Fail($"chdman could not convert it (exit {p.ExitCode}): {err.ToString().Trim().Split('\n').LastOrDefault()?.Trim()}");
            return new ConvertResult(source, true, "Converted with chdman", made);
        }
        catch (OperationCanceledException) { return Fail("Cancelled: the part-made files were removed."); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or FormatException or System.ComponentModel.Win32Exception)
        {
            return Fail(e.Message);
        }
    }
}
