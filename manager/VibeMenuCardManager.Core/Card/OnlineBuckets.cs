// Aether Card Manager, GPL-3.0-or-later.
// The card's three folders for online games, their names, and which disc belongs in which.
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

/// <summary>What a disc is (None, Classic or AetherOnline), or the folder a game is in (all four).</summary>
public enum OnlineKind { None, Classic, AetherOnline, Homebrew }

/// <summary>Where a game goes: an online folder, the card's root, or nowhere.</summary>
public enum BucketTarget { Leave, Japan, Usa, Homebrew, AetherOnline, Root }

/// <summary>A staged move. Folder: `From` is a folder that becomes `To`; else `From` is an image that moves into the new
/// folder `To` with the files its .cue names.</summary>
public sealed record BucketMove(string From, string To, bool Folder);

/// <summary>A staged copy of an image on this PC, with its .cue's files, into the new card folder `To`.</summary>
public sealed record PendingAdd(string Source, string To, string Title, OnlineKind Kind, long Bytes);

/// <summary>One line of the Gather window: a whole folder or one image, and where it would go.</summary>
public sealed record GatherItem(string From, bool Folder, string Name, BucketTarget Target, int Discs, string Why);

public static partial class OnlineBuckets
{
    public const string ClassicFolder = "Classic Online";
    /// <summary>The old name of Classic Online; opening a card stages its rename.</summary>
    public const string OldClassicFolder = "XBAND & NetLink";
    public const string AetherFolder = OnlineIndex.Folder;
    public const string HomebrewFolder = "Online Homebrew";
    public const string Japan = "Japan", Usa = "USA", Homebrew = "Homebrew";
    /// <summary>The old place of Online Homebrew's games.</summary>
    public const string OldHomebrewFolder = OldClassicFolder + "/" + Homebrew;

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string HostPath(string root, string cardPath) => cardPath == "" ? root : Path.Combine(root, cardPath.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    /// <summary>True for a real product code. A blank one, or one whose digits are all zero, is homebrew's.</summary>
    public static bool IsRetailCode(string? product)
    {
        string code = (product ?? "").Trim().ToUpperInvariant();
        if (code == "") return false;
        int firstDigit = 0;
        while (firstDigit < code.Length && !char.IsAsciiDigit(code[firstDigit])) firstDigit++;
        if (firstDigit == code.Length || firstDigit > 5) return false;   // no digits, or too many letters before them
        if (!code[..firstDigit].All(c => char.IsAsciiLetterUpper(c) || c == '-')) return false;
        return code[firstDigit..].Any(c => c is >= '1' and <= '9');
    }

    /// <summary>The region folder of a disc in Classic Online: by its area code when it names one region, else by its
    /// product code's maker prefix; homebrew when it has no product code.</summary>
    public static BucketTarget Region(SystemId? sid)
    {
        if (sid == null || !IsRetailCode(sid.Product)) return BucketTarget.Homebrew;
        string area = sid.Area.ToUpperInvariant();
        bool japan = area.Contains('J'), usa = area.Contains('U');
        if (japan && !usa) return BucketTarget.Japan;
        if (usa && !japan) return BucketTarget.Usa;
        string code = sid.Product.Trim().ToUpperInvariant();
        if (code.StartsWith("GS-") || code.StartsWith("HSS-") || code.StartsWith("SG-") || code.StartsWith("GS ")) return BucketTarget.Japan;
        if (code.StartsWith("T-") && code.TrimEnd().EndsWith('G')) return BucketTarget.Japan;
        return BucketTarget.Usa;
    }

    /// <summary>The folder a disc of this kind belongs in.</summary>
    public static BucketTarget TargetFor(OnlineKind kind, SystemId? sid) => kind == OnlineKind.AetherOnline ? BucketTarget.AetherOnline : Region(sid);

    /// <summary>The card folder of a target; "" is the root, null means Leave.</summary>
    public static string? FolderOf(BucketTarget t) => t switch
    {
        BucketTarget.Japan => ClassicFolder + "/" + Japan,
        BucketTarget.Usa => ClassicFolder + "/" + Usa,
        BucketTarget.Homebrew => HomebrewFolder,
        BucketTarget.AetherOnline => AetherFolder,
        BucketTarget.Root => "",
        _ => null,
    };

    public static string Label(BucketTarget t) => t switch
    {
        BucketTarget.Japan => ClassicFolder + " / Japan", BucketTarget.Usa => ClassicFolder + " / USA",
        BucketTarget.Homebrew => "Online Homebrew", BucketTarget.AetherOnline => "Aether Online",
        BucketTarget.Root => "the library root", _ => "Leave it where it is",
    };

    /// <summary>The online folder a path is in, by the folder alone: a patched disc keeps its retail product code, so the
    /// code cannot tell them apart.</summary>
    public static OnlineKind BucketOf(string cardPath)
    {
        string top = cardPath.TrimStart('/').Split('/')[0];
        if (!cardPath.TrimStart('/').Contains('/')) return OnlineKind.None;   // a loose image in the root
        return Same(top, ClassicFolder) || Same(top, OldClassicFolder) ? OnlineKind.Classic : Same(top, AetherFolder) ? OnlineKind.AetherOnline
             : Same(top, HomebrewFolder) ? OnlineKind.Homebrew : OnlineKind.None;
    }

    /// <summary>The player's own folders for online games in the root: a leading '!' and one of the known words in the
    /// name.</summary>
    public static bool IsUserNetFolder(string name) =>
        name.StartsWith('!') && (name.Contains("NET", StringComparison.OrdinalIgnoreCase) || name.Contains("XBAND", StringComparison.OrdinalIgnoreCase));

    /// <summary>The name without the "!_" that sorts it to the top.</summary>
    public static string CleanName(string name)
    {
        string clean = name.Trim().TrimStart('!', '_', ' ').TrimEnd('!', '_', ' ');
        clean = DiscSetOrganizer.CleanFolderName(clean);
        return clean == "" ? DiscSetOrganizer.CleanFolderName(name) : clean;
    }

    /// <summary>A card path as it is after the staged moves.</summary>
    public static string Planned(string path, IEnumerable<BucketMove> moves)
    {
        foreach (var m in moves)
        {
            if (m.Folder)
            {
                if (path == m.From) path = m.To;
                else if (path.StartsWith(m.From + "/", StringComparison.Ordinal)) path = m.To + path[m.From.Length..];
            }
            else if (path == m.From) path = Join(m.To, Name(path));
        }
        return path;
    }

    public static string RootOf(OnlineKind bucket) => bucket switch { OnlineKind.Classic => ClassicFolder, OnlineKind.Homebrew => HomebrewFolder, _ => AetherFolder };

    /// <summary>The online folder a target is in.</summary>
    public static OnlineKind BucketOfTarget(BucketTarget t) => t switch
    {
        BucketTarget.Japan or BucketTarget.Usa => OnlineKind.Classic, BucketTarget.Homebrew => OnlineKind.Homebrew,
        BucketTarget.AetherOnline => OnlineKind.AetherOnline, _ => OnlineKind.None,
    };
}
