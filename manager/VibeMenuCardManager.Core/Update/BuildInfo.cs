// Aether Card Manager, GPL-3.0-or-later.
// A build's version, time and commit, so that two builds of one version can be told apart (Directory.Build.props, version.json).
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Update;

/// <param name="Stamp">The build time in UTC as yyyyMMdd.HHmm, which sorts as text; null when unknown.</param>
/// <param name="Beta">The beta's number, 0 for none.</param>
public sealed partial record BuildInfo(string Version, string? Stamp, string? Commit, bool Prerelease, int Beta = 0)
{
    public const string AssetName = "version.json";

    [GeneratedRegex(@"^\d{8}\.\d{4}$")] private static partial Regex StampShape();

    static string? CleanStamp(string? s) => s != null && StampShape().IsMatch(s) ? s : null;
    static string? CleanCommit(string? s) => string.IsNullOrWhiteSpace(s) ? null : s.Trim();

    /// <summary>Reads "0.1+20261127.1532.c33b131"; the time or the commit may be missing.</summary>
    public static BuildInfo FromInformationalVersion(string info, bool prerelease, int beta = 0)
    {
        int plus = info.IndexOf('+');
        string version = plus < 0 ? info : info[..plus];
        string meta = plus < 0 ? "" : info[(plus + 1)..];
        var m = Regex.Match(meta, @"^(\d{8}\.\d{4})?\.?(.*)$");
        return new BuildInfo(version, CleanStamp(m.Groups[1].Value), CleanCommit(m.Groups[2].Value), prerelease, CleanBeta(beta));
    }

    /// <summary>The running program's build.</summary>
    public static BuildInfo Running()
    {
        var asm = typeof(BuildInfo).Assembly;
        string info = asm.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion ?? About.Credits.Version;
        string? Meta(string key) => asm.GetCustomAttributes<AssemblyMetadataAttribute>().FirstOrDefault(a => a.Key == key)?.Value;
        bool pre = !string.Equals(Meta("AetherPrerelease"), "false", StringComparison.OrdinalIgnoreCase);
        return FromInformationalVersion(info, pre, int.TryParse(Meta("AetherBeta"), out int b) ? b : 0);
    }

    static int CleanBeta(int n) => n is > 0 and <= 99 ? n : 0;

    /// <summary>Such as "0.3 beta 1", else the version alone.</summary>
    public string DisplayVersion => Beta > 0 ? $"{Version} beta {Beta}" : Version;

    /// <summary>Reads a release's version.json; null when it is wrong.</summary>
    public static BuildInfo? FromJson(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = doc.RootElement;
            if (r.ValueKind != JsonValueKind.Object || !r.TryGetProperty("version", out var v) || v.GetString() is not string ver) return null;
            string? S(string k) => r.TryGetProperty(k, out var e) && e.ValueKind == JsonValueKind.String ? e.GetString() : null;
            bool pre = r.TryGetProperty("prerelease", out var p) && p.ValueKind == JsonValueKind.True;
            int beta = r.TryGetProperty("beta", out var n) && n.ValueKind == JsonValueKind.Number && n.TryGetInt32(out int bn) ? CleanBeta(bn) : 0;
            return new BuildInfo(ver, CleanStamp(S("build")), CleanCommit(S("commit")), pre, beta);
        }
        catch (JsonException) { return null; }
    }

    /// <summary>Such as "Build 20261127.1532 · c33b131 · pre-release"; "" when nothing is known.</summary>
    public string Describe()
    {
        var parts = new List<string>();
        if (Stamp != null) parts.Add($"Build {Stamp[..4]}-{Stamp[4..6]}-{Stamp[6..8]} {Stamp[9..11]}:{Stamp[11..]} UTC");
        if (Commit != null) parts.Add(Commit);
        if (Prerelease) parts.Add("pre-release");
        return string.Join(" · ", parts);
    }
}
