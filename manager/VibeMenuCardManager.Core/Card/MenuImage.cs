// Aether Card Manager, GPL-3.0-or-later.
// Where Aether's own image is on a card (menu/src/menuimg.h, the menu's and the launcher's rule): /aether/Aether.iso
// when Aether is launched from another menu (Kai, Rings, ... installed as /autoboot.iso on the official menu.bin), else
// /autoboot.iso when it is the main menu. Only an Aether image counts here (a pre-rename VibeMenu one too).
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

public enum MenuMode { Main, OtherMenu }

public static class MenuImage
{
    /// <summary>Card-relative paths: the main menu's image, and the image launched from another menu.</summary>
    public const string Main = "autoboot.iso", Alt = CardPaths.Folder + "/Aether.iso";
    /// <summary>The names the installer gives a replaced /autoboot.iso (Installer.PlanCommit).</summary>
    public const string BackupPattern = "autoboot.iso.bak-*";

    static string Full(string root, string rel) => Path.Combine(root, rel.Replace('/', Path.DirectorySeparatorChar));

    /// <summary>Aether's image, card-relative (Alt first, as the menu looks), or null when the card has none.</summary>
    public static string? Active(string root) =>
        IsAether(Full(root, Alt)) ? Alt : IsAether(Full(root, Main)) ? Main : null;

    /// <summary>The card's mode, from its Aether image; null: no Aether image.</summary>
    public static MenuMode? Mode(string root) => Active(root) switch
    {
        Alt => MenuMode.OtherMenu,
        Main => MenuMode.Main,
        _ => null,
    };

    /// <summary>An Aether (or pre-rename VibeMenu) menu image by its System ID title; false when missing or unreadable.</summary>
    public static bool IsAether(string imagePath)
    {
        try { return File.Exists(imagePath) && SystemIdReader.ReadImage(imagePath) is { } sid && CardPaths.IsMenuTitle(sid.Title); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The newest autoboot.iso.bak-* that is not Aether's (the user's other menu, kept when Aether became the
    /// main menu), by name; null when there is none. What a switch to OtherMenu can put back as /autoboot.iso.</summary>
    public static string? OtherMenuBackup(string root) =>
        Directory.Exists(root)
            ? Directory.EnumerateFiles(root, BackupPattern).OrderByDescending(p => p, StringComparer.Ordinal)
                       .FirstOrDefault(p => !IsAether(p)) is string b ? Path.GetFileName(b) : null
            : null;

    /// <summary>OtherMenuBackup when a switch to OtherMenu could put it back: /autoboot.iso is free or Aether's own
    /// (it moves to Alt); null otherwise (another menu already there is never replaced).</summary>
    public static string? RestorableBackup(string root) =>
        !File.Exists(Full(root, Main)) || IsAether(Full(root, Main)) ? OtherMenuBackup(root) : null;
}
