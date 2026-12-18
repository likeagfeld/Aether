// Aether Card Manager, GPL-3.0-or-later.
// The whole Aether build for a report: "Aether 0.1 <git short SHA> <commit date>" (menu/src/version.h OM_BUILD_STRING,
// the top line of Aether's diagnostics page). The version alone is "0.1" for every build, so it cannot say which one
// a report is about; the short version stays what CardTarget, ConsoleSetup.AetherVersion and the update checks compare.
// Where it comes from, in order: the card's /autoboot.iso (the menu that boots now, on every Aether card), then
// /aether/DIAG.TXT's AETHER= line (only written when the diagnostics page ran, so it can predate an update).
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public static partial class AetherBuild
{
    /// <summary>A build made without a git id says "dev" (version.h); ReleaseAssembler.BuildOf wants a commit.</summary>
    [GeneratedRegex(CardPaths.BuildWord + @" [0-9]+\.[0-9]+[0-9A-Za-z.]* dev(?![0-9A-Za-z])")] private static partial Regex DevRe();

    /// <summary>The image's whole build string ("Aether 0.1 007dafb 2026-11-30", "Aether 0.1 dev"); null when it has none
    /// or cannot be read.</summary>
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

    /// <summary>The open card's build, with where it was read. diag: the card's DIAG.TXT (ConsoleSetup.TryLoad), if any.</summary>
    public static string ForCard(string cardRoot, ConsoleSetup? diag)
    {
        string iso = Path.Combine(cardRoot, "autoboot.iso");
        if (Of(iso) is string b) return $"{b} (/autoboot.iso)";
        if (diag?.AetherVersion is string v)
            return $"Aether {v}{(diag.AetherBuild is string id ? " " + id : "")} (from /{CardPaths.Folder}/DIAG.TXT)";
        bool aether = false;
        try { aether = File.Exists(iso) && SystemIdReader.ReadImage(iso) is { } sid && CardPaths.IsMenuTitle(sid.Title); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return aether ? "Aether (build not found in /autoboot.iso)" : "no Aether on the card";
    }

    /// <summary>No card open: the build the Card Manager would install (its release's autoboot.iso), else its version.</summary>
    public static string Bundled(string? bundledIso) =>
        $"{(bundledIso != null && Of(bundledIso) is string b ? b : "Aether " + About.Credits.Version)} (bundled; no card open)";
}
