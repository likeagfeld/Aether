// Aether Card Manager, GPL-3.0-or-later.
// The full build text for a report, such as "Aether 0.1 007dafb 2026-11-30" (menu/src/version.h, OM_BUILD_STRING).
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public static partial class AetherBuild
{
    /// <summary>A build made without git says "dev"; ReleaseAssembler.BuildOf wants a commit.</summary>
    [GeneratedRegex(CardPaths.BuildWord + @" [0-9]+\.[0-9]+[0-9A-Za-z.]* dev(?![0-9A-Za-z])(?: beta[1-9][0-9]?(?![0-9A-Za-z]))?")] private static partial Regex DevRe();

    /// <summary>The menu image's whole build text; null when it has none or cannot be read.</summary>
    public static string? Of(string iso)
    {
        try
        {
            if (!File.Exists(iso)) return null;
            if (ReleaseAssembler.BuildOf(iso).Build is string b) return b;
            var buf = new byte[4 << 20];
            int n;
            using (var f = File.OpenRead(iso)) n = f.Read(buf, 0, buf.Length);
            var m = DevRe().Match(Encoding.Latin1.GetString(buf, 0, n));
            return m.Success ? m.Value : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The card's build and where it was read: its Aether image first, then `diag` (DIAG.TXT), which can be older
    /// than an update.</summary>
    public static string ForCard(string cardRoot, ConsoleSetup? diag)
    {
        string? active = MenuImage.Active(cardRoot);
        if (active != null && Of(Path.Combine(cardRoot, active.Replace('/', Path.DirectorySeparatorChar))) is string b) return $"{b} (/{active})";
        if (diag?.AetherVersion is string v)
            return $"Aether {v}{(diag.AetherBuild is string id ? " " + id : "")} (from /{CardPaths.Folder}/DIAG.TXT)";
        return active != null ? $"Aether (build not found in /{active})" : "no Aether on the card";
    }

    /// <summary>Without a card: the build this program would install, else its own version.</summary>
    public static string Bundled(string? bundledIso) =>
        $"{(bundledIso != null && Of(bundledIso) is string b ? b : "Aether " + About.Credits.Version)} (bundled; no card open)";
}
