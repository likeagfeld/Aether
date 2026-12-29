// Aether Card Manager, GPL-3.0-or-later.
// OnlineBuckets: the online folders' pictures.
namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineBuckets
{
    /// <summary>The picture of an online folder, 160 x 160.</summary>
    public static byte[] FolderArt(OnlineKind bucket)
    {
        string name = bucket switch { OnlineKind.Classic => "classic_folder.png", OnlineKind.Homebrew => "homebrew_folder.png", _ => "aether_online_folder.png" };
        using var s = typeof(OnlineBuckets).Assembly.GetManifestResourceStream(name)
                      ?? throw new InvalidOperationException($"{name} is not embedded");
        using var png = new MemoryStream();
        s.CopyTo(png);
        return png.ToArray();
    }

    /// <summary>The SHA-256 of every FOLDER.PNG an earlier version wrote: a save replaces those and leaves any other, as it
    /// is the player's. Add the outgoing one here whenever the art changes.</summary>
    public static readonly Dictionary<OnlineKind, string[]> OldFolderArt = new()
    {
        [OnlineKind.Classic] = ["9d14514e54fcda6c70d0bc5105470897cecd01c31defdf55c6b231f521b643de",
                              "507deb3e3e3c399da0a4ac8fcb796db47f0a324d8a3cf0a181e1841aa6b3cbc2"],
        [OnlineKind.AetherOnline] = ["1212e528e4b9cce7547e7ebf091a594c624bb74bfec7b3000b9dea4fefa67ed5"],
        [OnlineKind.Homebrew] = ["cf43fa2666e0f564a9a1aa96cea65f2e09297aa9953f3c15b52f233ab9f5735b"],
    };

    /// <summary>The online folders whose FOLDER.PNG is an older one of ours.</summary>
    public static List<OnlineKind> StaleFolderArt(string root)
    {
        var stale = new List<OnlineKind>();
        foreach (var (bucket, hashes) in OldFolderArt)
        {
            string dir = HostPath(root, RootOf(bucket));
            if (bucket == OnlineKind.Classic && !Directory.Exists(dir)) dir = HostPath(root, OldClassicFolder);   // not renamed yet
            if (!Directory.Exists(dir)) continue;
            string? png = Directory.EnumerateFiles(dir).FirstOrDefault(f => Same(Path.GetFileName(f), "FOLDER.PNG"));
            if (png == null) continue;
            string sha;
            try { sha = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(png))); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            if (hashes.Contains(sha)) stale.Add(bucket);
        }
        return stale;
    }

    /// <summary>True when an online folder has a disc in it but no art; a save then adds ours.</summary>
    public static bool FolderArtMissing(string root, OnlineKind bucket)
    {
        string dir = HostPath(root, RootOf(bucket));
        try
        {
            if (!Directory.Exists(dir)) return false;
            if (Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()))) return false;
            return Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories)
                            .Any(IsImageFile);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }
}
