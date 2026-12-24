// Aether Card Manager, GPL-3.0-or-later.
// What a write to a card is about to touch (Task 8 and its re-review). The target folder is resolved to the
// volume it really lives on (VolumeResolver: SUBST drives, junctions, symbolic links and UNC loopbacks all resolved
// away), and refused outright when that volume holds Windows, the system folder or the user profile, or cannot be
// resolved to a local volume. A fixed (non-removable) disk is refused unless the user explicitly overrides for that
// resolved volume ("this is not my system drive"): some USB card readers present as fixed disks. The Aether version on
// the card (Aether's own image, MenuImage.Active: its System ID title and the menu's build string, menu/src/version.h
// OM_BUILD_STRING "Aether <version> <build id>") is shown in the confirmation; it never decides anything.
using System.Text;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

/// <param name="Refusal">why no write may happen at all (a system volume, an unresolvable or network target); null otherwise.</param>
/// <param name="NeedsFixedOverride">a fixed disk not overridden for this volume: blocked until the user overrides.</param>
public sealed partial record CardTarget(string Root, ResolvedVolume Volume, string DriveRoot, string? VolumeLabel,
                                        bool IsSystemDrive, string? Refusal, bool NeedsFixedOverride,
                                        string? VibeMenuVersion, string MenuOnCard)
{
    [GeneratedRegex(CardPaths.BuildWord + " ([0-9]+\\.[0-9]+[0-9A-Za-z.]*)")] private static partial Regex BuildString();

    /// <param name="systemVolumes">the volume ids refused (default: VolumeResolver.SystemVolumes()).</param>
    /// <param name="fixedOverride">the volume id the user said is not the system drive (only that one is allowed).</param>
    /// <param name="mode">the mode the write will install (MenuOnCard says what happens to the card's menu in it);
    /// null: the card's own mode, else Main.</param>
    public static CardTarget Inspect(string root, IReadOnlyList<string>? systemVolumes = null, string? fixedOverride = null, MenuMode? mode = null)
    {
        string full = Path.GetFullPath(root);
        var vol = VolumeResolver.Resolve(full);
        string drive = Path.GetPathRoot(vol.FinalPath) is string r && r != "" ? r : vol.FinalPath;
        string? label = null;
        try { if (drive.Length <= 3) { var di = new DriveInfo(drive); if (di.IsReady) label = di.VolumeLabel; } }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
        bool sys = vol.Id != null && (systemVolumes ?? VolumeResolver.SystemVolumes()).Contains(vol.Id);
        string? refusal = !vol.Resolved
            ? $"{full} ({vol.FinalPath}): {vol.Error}; Aether Card Manager writes only to a local card"
            : sys ? global::VibeMenuCardManager.Core.About.AppLog.Say($"{full} is on the system drive ({vol.FinalPath}: it holds Windows or your user profile): Aether Card Manager never writes to it", $"{full} is on the system drive ({vol.FinalPath}, {vol.Id}: it holds Windows or your user profile): Aether Card Manager never writes to it")
            : null;
        bool needsOverride = refusal == null && vol.Kind == VolumeKind.Fixed && fixedOverride != vol.Id;
        var (version, menu) = Menu(full, mode ?? MenuImage.Mode(full) ?? MenuMode.Main);
        return new CardTarget(full, vol, drive, label, sys, refusal, needsOverride, version, menu);
    }

    /// <summary>"Menu on the card" for a write that installs <paramref name="mode"/>.</summary>
    public static string MenuText(string root, MenuMode mode) => Menu(Path.GetFullPath(root), mode).Menu;

    /// <summary>The Aether version in an image (its build string), or null.</summary>
    static string? VersionOf(string image)
    {
        var buf = new byte[4 << 20];                       // the menu's 1st Read program sits early in the image
        int n;
        using (var f = File.OpenRead(image)) n = f.Read(buf, 0, buf.Length);
        var m = BuildString().Match(Encoding.Latin1.GetString(buf, 0, n));
        return m.Success ? m.Groups[1].Value : null;
    }

    // Aether's own image (MenuImage.Active) first; else what is at /autoboot.iso: another menu is backed up only when
    // Aether becomes the main menu, and left as it is (never named as written) when Aether runs from it.
    static (string? Version, string Menu) Menu(string root, MenuMode mode)
    {
        string iso = Path.Combine(root, "autoboot.iso");
        try
        {
            if (MenuImage.Active(root) is string active)
            {
                string? v = VersionOf(Path.Combine(root, active.Replace('/', Path.DirectorySeparatorChar)));
                string where = active == MenuImage.Alt ? "/aether/Aether.iso, started from your other menu"
                             : mode == MenuMode.OtherMenu ? "/autoboot.iso, moving to /aether/Aether.iso" : "/autoboot.iso";
                return (v, v != null ? $"Aether {v} ({where})" : $"Aether, version not found ({where})");
            }
            if (!File.Exists(iso))
                return (null, mode == MenuMode.OtherMenu ? "no Aether yet, and no other menu to start it from" : "no /autoboot.iso (no Aether, Rings or Kai menu installed)");
            var sid = SystemIdReader.ReadImage(iso);
            string what = sid == null ? "no Saturn System ID" : "title " + sid.Title;
            return (null, mode == MenuMode.OtherMenu ? $"your other menu ({what}), left as it is"
                                                     : $"/autoboot.iso is not Aether ({what}): it will be backed up");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)          // re-review Important
        {
            return (null, mode == MenuMode.OtherMenu ? $"the card's menu could not be read ({e.Message})"
                                                     : $"/autoboot.iso could not be read ({e.Message}): treated as not Aether");
        }
    }

    /// <summary>The confirmation's text: the resolved volume, its label, the menu on the card, and what will be written.</summary>
    public string Describe(string action, IEnumerable<string> writes) =>
        $"{action} on {DriveRoot} ({(string.IsNullOrEmpty(VolumeLabel) ? "no volume label" : "label \"" + VolumeLabel + "\"")}, {Volume.Kind})\n" +
        $"Folder: {Root}" + (string.Equals(Root.TrimEnd('\\'), Volume.FinalPath.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase) ? "" : $" (really {Volume.FinalPath})") + "\n" +
        $"Menu on the card: {MenuOnCard}\nIt will write:\n" + string.Join("\n", writes.Select(w => "  " + w));
}
