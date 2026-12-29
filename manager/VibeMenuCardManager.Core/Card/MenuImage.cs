// Aether Card Manager, GPL-3.0-or-later.
// Where Aether's image is on a card, by the rule the menu and the launcher use (menu/src/menuimg.h).
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

public enum MenuMode { Main, OtherMenu }

public static class MenuImage
{
    /// <summary>The image as the main menu, and the one started from another menu.</summary>
    public const string Main = "autoboot.iso", Alt = CardPaths.Folder + "/Aether.iso";
    /// <summary>The names the installer gives an /autoboot.iso it replaces.</summary>
    public const string BackupPattern = "autoboot.iso.bak-*";

    static string Full(string root, string rel) => Path.Combine(root, rel.Replace('/', Path.DirectorySeparatorChar));

    /// <summary>The card's Aether image, or null; Alt comes first, as the menu looks for it.</summary>
    public static string? Active(string root) =>
        IsAether(Full(root, Alt)) ? Alt : IsAether(Full(root, Main)) ? Main : null;

    /// <summary>How Aether starts on this card; null without Aether.</summary>
    public static MenuMode? Mode(string root) => Active(root) switch
    {
        Alt => MenuMode.OtherMenu,
        Main => MenuMode.Main,
        _ => null,
    };

    /// <summary>True for an Aether image, also one with the menu's old name; false when missing or unreadable.</summary>
    public static bool IsAether(string imagePath)
    {
        try { return File.Exists(imagePath) && SystemIdReader.ReadImage(imagePath) is { } sid && CardPaths.IsMenuTitle(sid.Title); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The newest kept autoboot.iso that is not Aether's; null when there is none.</summary>
    public static string? OtherMenuBackup(string root) =>
        Directory.Exists(root)
            ? Directory.EnumerateFiles(root, BackupPattern).OrderByDescending(p => p, StringComparer.Ordinal)
                       .FirstOrDefault(p => !IsAether(p)) is string b ? Path.GetFileName(b) : null
            : null;

    /// <summary>The same, but only when it can go back: another menu at /autoboot.iso is never replaced.</summary>
    public static string? RestorableBackup(string root) =>
        !File.Exists(Full(root, Main)) || IsAether(Full(root, Main)) ? OtherMenuBackup(root) : null;
}
