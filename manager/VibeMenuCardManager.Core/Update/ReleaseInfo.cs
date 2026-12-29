// Aether Card Manager, GPL-3.0-or-later.
// A release as GitHub lists it, and comparing two versions.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Update;

public sealed record ReleaseAsset(string Name, string Url, long Size);

/// <param name="Prerelease">GitHub's own pre-release flag on the release.</param>
/// <param name="Build">the release's version.json, when it has one (null: compare by version alone).</param>
public sealed record ReleaseInfo(string Version, string Tag, string Notes, string HtmlUrl, IReadOnlyList<ReleaseAsset> Assets,
                                 bool Prerelease = false, BuildInfo? Build = null);

/// <param name="Newer">the build to offer, else null.</param>
/// <param name="Reached">GitHub answered at all (false: offline, a 404, no release -- "can't check").</param>
public sealed record UpdateCheck(ReleaseInfo? Newer, bool Reached);

public sealed class UpdateException(string message) : Exception(message);

public static partial class AppVersion
{
    [GeneratedRegex(@"\d+(\.\d+)*")] private static partial Regex Numbers();

    /// <summary>The dotted version in a tag or string ("v0.1.1", "cardmanager-0.2", "0.1"), else null.</summary>
    public static string? Parse(string s) => Numbers().Match(s) is { Success: true } m ? m.Value : null;

    /// <summary>Dotted numeric compare, missing parts as 0: 0.1 &lt; 0.1.1 &lt; 0.2 &lt; 0.10.</summary>
    public static int Compare(string a, string b)
    {
        var pa = (Parse(a) ?? "0").Split('.'); var pb = (Parse(b) ?? "0").Split('.');
        for (int i = 0; i < Math.Max(pa.Length, pb.Length); i++)
        {
            long x = i < pa.Length && long.TryParse(pa[i], out var u) ? u : 0, y = i < pb.Length && long.TryParse(pb[i], out var v) ? v : 0;
            if (x != y) return x.CompareTo(y);
        }
        return 0;
    }
}
