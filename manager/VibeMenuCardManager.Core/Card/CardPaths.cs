// Aether Card Manager, GPL-3.0-or-later.
// The name of the menu's folder on the card (menu/src/carddir.h, OM_CARD_DIR), and its old one.
namespace VibeMenuCardManager.Core.Card;

public static class CardPaths
{
    public const string Folder = "aether";
    /// <summary>The folder as a card path, with no '/' at its end.</summary>
    public const string Root = "/" + Folder;
    /// <summary>The folder's old name. Such a folder is found, hidden from the list and moved, never written.</summary>
    public const string OldFolder = "vibemenu";

    /// <summary>The disc title of the menu's image, now or under its old name. Both must be known, or an update takes an
    /// old card's menu for a foreign one and makes no backup.</summary>
    public static bool IsMenuTitle(string? title) =>
        title != null && (title.StartsWith("AETHER", StringComparison.Ordinal) || title.StartsWith("VIBEMENU", StringComparison.Ordinal));

    /// <summary>The first word of the menu's build text, now or under its old name (menu/src/version.h, OM_BUILD_STRING).</summary>
    public const string BuildWord = "(?:Aether|VibeMenu)";

    /// <summary>True for the menu's own folder, now or under its old name; FAT ignores upper and lower case.</summary>
    public static bool IsMenuFolderName(string? name) =>
        string.Equals(name, Folder, StringComparison.OrdinalIgnoreCase) || string.Equals(name, OldFolder, StringComparison.OrdinalIgnoreCase);
}
