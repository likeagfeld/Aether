// Aether Card Manager, GPL-3.0-or-later.
// The card's three folders for online games: which disc belongs in which, moving games there, and the folders' art.
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Text;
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

public static class OnlineBuckets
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
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    // a sector's user data

    const int User = 2048;
    static readonly byte[] Sync = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00];
    static readonly ConcurrentDictionary<(string Path, long Size, DateTime Time), OnlineKind> Cache = new();

    /// <summary>The file an image's data is in: an .iso itself, or a .cue's first file; null when it is missing.</summary>
    static string? DataTrack(string image)
    {
        if (!image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return File.Exists(image) ? image : null;
        string text;
        try { using var f = File.OpenRead(image); var b = new byte[Math.Min(4096, f.Length)]; f.ReadExactly(b); text = Encoding.Latin1.GetString(b); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
        string? first = SystemIdReader.CueFiles(text).FirstOrDefault();
        if (first == null) return null;
        string p = Path.Combine(Path.GetDirectoryName(image)!, first);
        return File.Exists(p) ? p : null;
    }

    /// <summary>What an image is, on the card or this PC. Kept by path, size and time. Never throws: an unreadable disc is
    /// None.</summary>
    public static OnlineKind Detect(string image)
    {
        string? track = DataTrack(image);
        if (track == null) return OnlineKind.None;
        FileInfo fi;
        try { fi = new FileInfo(track); if (!fi.Exists) return OnlineKind.None; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return OnlineKind.None; }
        var key = (Path.GetFullPath(image), fi.Length, fi.LastWriteTimeUtc);
        if (Cache.TryGetValue(key, out var k)) return k;
        // our own boot files make it an Aether disc only with a payload; the older folder without one is a classic disc
        k = HasFrontEndBin(track) ? (image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && OnlineIndex.ReadDisc(image) != null
                                     ? OnlineKind.AetherOnline : OnlineKind.Classic)
            : HasOwnBoot(track) && image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && OnlineIndex.ReadDisc(image) != null
                ? OnlineKind.AetherOnline : OnlineKind.None;
        Cache[key] = k;
        return k;
    }

    /// <summary>True when the disc has the folder and file of a classic online game.</summary>
    public static bool HasFrontEndBin(string track) => HasImage(track, own: false);

    /// <summary>Our own boot folder and file on an online disc (online/tools/mkdisc.py).</summary>
    internal const string OwnDir = "AETHER", OwnFile = "SB.BIN";

    /// <summary>True when the disc has our own boot file.</summary>
    static bool HasOwnBoot(string track) => HasImage(track, own: true);

    static bool HasImage(string track, bool own)
    {
        try
        {
            using var f = File.OpenRead(track);
            var head = new byte[16];
            int n = f.Read(head, 0, 16);
            int size = 2048, off = 0;
            if (n == 16 && head.AsSpan(0, 12).SequenceEqual(Sync)) { size = 2352; off = head[15] == 2 ? 24 : 16; }
            byte[] Sector(long lba)
            {
                long at = lba * size + off;
                if (at + User > f.Length) return [];
                f.Position = at;
                var b = new byte[User];
                f.ReadExactly(b);
                return b;
            }
            var pvd = Sector(16);
            if (pvd.Length < 170 || !pvd.AsSpan(1, 5).SequenceEqual("CD001"u8)) return false;
            uint rootLba = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(158)), rootSize = BinaryPrimitives.ReadUInt32LittleEndian(pvd.AsSpan(166));
            if (own) return Find(Sector, rootLba, rootSize, OwnDir, dir: true) is { } o && Find(Sector, o.Lba, o.Size, OwnFile, dir: false) != null;
            var xb = Find(Sector, rootLba, rootSize, "XBAND", dir: true);
            return xb is { } x && Find(Sector, x.Lba, x.Size, "XBAND.BIN", dir: false) != null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or IndexOutOfRangeException) { return false; }
    }

    static (uint Lba, uint Size)? Find(Func<long, byte[]> sector, uint lba, uint size, string name, bool dir)
    {
        for (uint s = 0; s < Math.Min(64u, (size + User - 1) / User); s++)
        {
            var b = sector(lba + s);
            int i = 0;
            while (i + 34 <= b.Length)
            {
                int len = b[i];
                if (len == 0) break;
                if (len < 34 || i + len > b.Length) return null;
                int nl = b[i + 32];
                if (33 + nl > len) return null;
                string nm = Encoding.ASCII.GetString(b, i + 33, nl).Split(';')[0];
                if (Same(nm, name) && ((b[i + 25] & 2) != 0) == dir)
                    return (BinaryPrimitives.ReadUInt32LittleEndian(b.AsSpan(i + 2)), BinaryPrimitives.ReadUInt32LittleEndian(b.AsSpan(i + 10)));
                i += len;
            }
        }
        return null;
    }

    /// <summary>True for a real product code. A blank one, or one whose digits are all zero, is homebrew's.</summary>
    public static bool IsRetailCode(string? product)
    {
        string p = (product ?? "").Trim().ToUpperInvariant();
        if (p == "") return false;
        int d = 0;
        while (d < p.Length && !char.IsAsciiDigit(p[d])) d++;
        if (d == p.Length || d > 5) return false;                       // no digits, or too many letters before them
        if (!p[..d].All(c => char.IsAsciiLetterUpper(c) || c == '-')) return false;
        return p[d..].Any(c => c is >= '1' and <= '9');
    }

    /// <summary>The region folder of a disc in Classic Online: by its area code when it names one region, else by its
    /// product code's maker prefix; homebrew when it has no product code.</summary>
    public static BucketTarget Region(SystemId? sid)
    {
        if (sid == null || !IsRetailCode(sid.Product)) return BucketTarget.Homebrew;
        string a = sid.Area.ToUpperInvariant();
        bool j = a.Contains('J'), u = a.Contains('U');
        if (j && !u) return BucketTarget.Japan;
        if (u && !j) return BucketTarget.Usa;
        string p = sid.Product.Trim().ToUpperInvariant();
        if (p.StartsWith("GS-") || p.StartsWith("HSS-") || p.StartsWith("SG-") || p.StartsWith("GS ")) return BucketTarget.Japan;
        if (p.StartsWith("T-") && p.TrimEnd().EndsWith('G')) return BucketTarget.Japan;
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
    public static OnlineKind BucketOf(string sdPath)
    {
        string top = sdPath.TrimStart('/').Split('/')[0];
        if (!sdPath.TrimStart('/').Contains('/')) return OnlineKind.None;   // a loose image in the root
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
        string s = name.Trim().TrimStart('!', '_', ' ').TrimEnd('!', '_', ' ');
        s = DiscSetOrganizer.CleanFolderName(s);
        return s == "" ? DiscSetOrganizer.CleanFolderName(name) : s;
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

    /// <summary>The move that brings a game into `folder`: its own folder whole, else its files into a new folder named
    /// after the image or `name`.</summary>
    public static BucketMove MoveFor(string imagePath, bool ownFolder, string folder, string? name = null)
    {
        if (ownFolder && Dir(imagePath) != "")
            return new BucketMove(Dir(imagePath), Join(folder, name ?? Name(Dir(imagePath))), true);
        string stem = DiscSetOrganizer.CleanFolderName(Path.GetFileNameWithoutExtension(Name(imagePath)));
        return new BucketMove(imagePath, Join(folder, name ?? (stem == "" ? "Game" : stem)), false);
    }

    /// <summary>`name`, or "name (2)" and so on when the card or `taken` has it already.</summary>
    public static string FreeName(string root, string parent, string name, ISet<string> taken)
    {
        string n = name;
        for (int k = 2; taken.Contains(Join(parent, n)) || File.Exists(H(root, Join(parent, n))) || Directory.Exists(H(root, Join(parent, n))); k++)
            n = $"{name} ({k})";
        return n;
    }

    /// <summary>The steps for the staged moves, checked against the card and against the scan's limits. Nothing lands on an
    /// existing name. `taken` are the destinations of the same save's other plans.</summary>
    public static MovePlan Plan(string root, IReadOnlyList<BucketMove> moves, ISet<string>? taken = null)
    {
        var plan = new MovePlan { SetName = "the online buckets" };
        var made = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var dests = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        bool Exists(string sd) => File.Exists(H(root, sd)) || Directory.Exists(H(root, sd));
        void EnsureDir(string sd)
        {
            if (sd == "" || made.Contains(sd) || Directory.Exists(H(root, sd))) return;
            EnsureDir(Dir(sd));
            if (File.Exists(H(root, sd))) { plan.Errors.Add($"{sd} is a file on the card, not a folder"); return; }
            plan.Steps.Add(new MoveStep("mkdir", "", sd));
            made.Add(sd);
        }
        bool Free(string sd)
        {
            if (dests.Contains(sd) || taken?.Contains(sd) == true) { plan.Errors.Add($"two moves would land on {sd}"); return false; }
            if (Exists(sd)) { plan.Errors.Add($"{sd} already exists on the card (nothing is ever moved onto it)"); return false; }
            dests.Add(sd);
            return true;
        }
        var src = new FsSource(root);
        foreach (var m in moves)
        {
            string from = plan.Remap(m.From);
            if (!Exists(from)) { plan.Errors.Add($"{m.From} is not on the card"); continue; }
            if (m.Folder && (Same(m.To, from) || m.To.StartsWith(from + "/", StringComparison.OrdinalIgnoreCase)))
            { plan.Errors.Add($"{m.From} cannot move into itself"); continue; }
            if (m.To.Split('/').Length > CardScanner.MaxDepth)
            { plan.Errors.Add($"{m.To} is more than {CardScanner.MaxDepth} folders deep, where the card scan stops"); continue; }
            if (LibraryIndex_Hidden(Name(m.To), Dir(m.To) == ""))
            { plan.Errors.Add($"\"{Name(m.To)}\" is a name the card scan hides"); continue; }
            EnsureDir(Dir(m.To));
            if (m.Folder)
            {
                if (!Free(m.To)) continue;
                long deepest = Directory.Exists(H(root, from))
                    ? Directory.EnumerateFiles(H(root, from), "*", SearchOption.AllDirectories)
                               .Select(f => Path.GetRelativePath(H(root, from), f).Split(Path.DirectorySeparatorChar).Length).DefaultIfEmpty(0).Max()
                    : 0;
                if (m.To.Split('/').Length + deepest - 1 > CardScanner.MaxDepth)
                    plan.Errors.Add($"{m.From} has folders inside it that would end up more than {CardScanner.MaxDepth} deep in {m.To}");
                foreach (var f in Directory.Exists(H(root, from)) ? Directory.EnumerateFiles(H(root, from), "*", SearchOption.AllDirectories) : [])
                {
                    string after = Join(m.To, Path.GetRelativePath(H(root, from), f).Replace(Path.DirectorySeparatorChar, '/'));
                    if (Encoding.UTF8.GetByteCount(after) > 255) { plan.Errors.Add($"{after} would be longer than the 255 bytes a card path can have"); break; }
                }
                plan.Steps.Add(new MoveStep("move", from, m.To));
            }
            else
            {
                var files = DiscSetOrganizer.FilesOf(root, from);
                if (from.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && files.Count - 1 < src.CueFiles(from).Distinct(StringComparer.OrdinalIgnoreCase).Count())
                { plan.Errors.Add($"{m.From} names a track file that is not beside it"); continue; }
                if (!made.Contains(m.To))
                {
                    if (!Free(m.To)) continue;
                    plan.Steps.Add(new MoveStep("mkdir", "", m.To));
                    made.Add(m.To);
                }
                foreach (var f in files)
                {
                    string to = Join(m.To, f);
                    if (Encoding.UTF8.GetByteCount(to) > 255) plan.Errors.Add($"{to} would be longer than the 255 bytes a card path can have");
                    if (Free(to)) plan.Steps.Add(new MoveStep("move", Join(Dir(from), f), to));
                }
            }
            plan.Images[m.From] = plan.Remap(m.From);
        }
        return plan;
    }

    static bool LibraryIndex_Hidden(string name, bool atRoot) => Formats.LibraryIndex.IsHiddenName(name, atRoot);

    /// <summary>The files a staged copy takes: the image and what its .cue names beside it; `missing` collects those not
    /// there.</summary>
    public static List<string> AddFiles(string source, List<string>? missing = null)
    {
        var o = new List<string> { source };
        if (!source.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return o;
        string dir = Path.GetDirectoryName(source)!;
        string text;
        try { text = File.ReadAllText(source, Encoding.Latin1); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return o; }
        foreach (var f in SystemIdReader.CueFiles(text).Distinct(StringComparer.OrdinalIgnoreCase))
        {
            string p = Path.Combine(dir, f);
            if (File.Exists(p)) { if (!o.Contains(p, StringComparer.OrdinalIgnoreCase)) o.Add(p); }
            else missing?.Add(f);
        }
        return o;
    }

    /// <summary>Makes a staged copy of an image on this PC; `target` null means where its header puts it. Null, with `why`,
    /// when it cannot be added.</summary>
    public static PendingAdd? MakeAdd(string root, string source, BucketTarget? target, ISet<string> taken, out string? why)
    {
        why = null;
        if (!(source.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || source.EndsWith(".iso", StringComparison.OrdinalIgnoreCase)))
        { why = $"{Path.GetFileName(source)}: only .cue and .iso images go on the card"; return null; }
        var missing = new List<string>();
        var files = AddFiles(source, missing);
        if (missing.Count > 0) { why = $"{Path.GetFileName(source)}: {string.Join(", ", missing)} not found beside it"; return null; }
        var kind = Detect(source);
        SystemId? sid = null;
        try { sid = SystemIdReader.ReadImage(source); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        var t = target ?? TargetFor(kind, sid);
        string parent = FolderOf(t) ?? FolderOf(TargetFor(kind, sid))!;
        string title = Path.GetFileNameWithoutExtension(source);
        string folderName = Path.GetFileName(Path.GetDirectoryName(source)) is string d && d != "" && files.Count >= 1 &&
                            Directory.EnumerateFiles(Path.GetDirectoryName(source)!).Count(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || f.EndsWith(".iso", StringComparison.OrdinalIgnoreCase)) == 1
            ? d : title;                                   // a game in a folder of its own keeps that folder's name
        string clean = DiscSetOrganizer.CleanFolderName(folderName);
        if (clean == "") clean = "Game";
        string name = FreeName(root, parent, clean, taken);
        string to = Join(parent, name);
        taken.Add(to);
        long bytes = files.Sum(f => new FileInfo(f).Length);
        return new PendingAdd(source, to, title, kind, bytes);
    }

    /// <summary>A disc as Gather takes it.</summary>
    public sealed record Disc(string Path, OnlineKind Kind, SystemId? Sid);

    /// <summary>The online discs outside their folder and every disc in the player's own "!_NET..." folders, each with its
    /// place. A folder whose discs all go to one place moves whole; a mixed one is split. A move that cannot work is set to
    /// Leave.</summary>
    public static List<GatherItem> Gather(string root, IReadOnlyList<Disc> discs)
    {
        var live = discs.Where(d => BucketOf(d.Path) == OnlineKind.None).ToList();
        bool InUserFolder(string p) => p.Contains('/') && IsUserNetFolder(p.Split('/')[0]);
        BucketTarget? TargetOf(Disc d) =>
            d.Kind != OnlineKind.None ? TargetFor(d.Kind, d.Sid) : InUserFolder(d.Path) ? Region(d.Sid) : null;
        var items = new List<GatherItem>();
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        static bool Under(string p, string folder) => p.StartsWith(folder + "/", StringComparison.Ordinal);

        void Add(string from, bool folder, BucketTarget t, int n, string why, bool ownFolder)
        {
            string parent = FolderOf(t)!;
            var mv = folder ? new BucketMove(from, "", true) : MoveFor(from, ownFolder, parent);
            string baseName = folder ? CleanName(Name(from)) : Name(mv.To);
            string name = FreeName(root, parent, baseName, taken);
            string to = Join(parent, name);
            var check = Plan(root, [folder ? new BucketMove(from, to, true) : mv with { To = to }]);
            taken.Add(to);
            items.Add(new GatherItem(mv.From, mv.Folder, name, check.Ok ? t : BucketTarget.Leave, n,
                                     check.Ok ? why : why + "; can't move: " + string.Join("; ", check.Errors)));
        }

        string Why(IEnumerable<Disc> ds)
        {
            var l = ds.ToList();
            if (l.Any(d => d.Kind == OnlineKind.AetherOnline)) return "Aether Online disc (its online front end has the Aether payload)";
            if (l.All(d => d.Kind == OnlineKind.Classic)) return "a classic online front end on the disc";
            return l.Any(d => IsRetailCode(d.Sid?.Product)) ? "in your NetLink folder; region from its header" : "in your NetLink folder; no retail product code (homebrew)";
        }

        void Group(string folder)
        {
            var under = live.Where(d => Under(d.Path, folder)).ToList();
            var targets = under.Select(TargetOf).ToList();
            if (under.Count == 0 || targets.All(t => t == null)) return;
            // never "USA/USA": a folder named after a region folder, or holding one, is split
            bool regionInside = under.Any(d => d.Path[folder.Length..].Split('/').SkipLast(1).Any(IsSubName));
            bool whole = targets.All(t => t != null) && targets.Distinct().Count() == 1 && !regionInside
                         && !IsSubName(CleanName(Name(folder)));
            if (whole)
            {
                Add(folder, true, targets[0]!.Value, under.Count, Why(under), false);
                return;
            }
            var subs = under.Select(d => d.Path[(folder.Length + 1)..]).Where(r => r.Contains('/'))
                            .Select(r => Join(folder, r.Split('/')[0])).Distinct(StringComparer.Ordinal).Order(StringComparer.OrdinalIgnoreCase);
            foreach (var s in subs) Group(s);
            foreach (var d in under.Where(d => Dir(d.Path) == folder))
                if (TargetOf(d) is BucketTarget t) Add(d.Path, false, t, 1, Why([d]), false);
        }

        foreach (var top in live.Where(d => d.Path.Contains('/')).Select(d => d.Path.Split('/')[0]).Distinct(StringComparer.Ordinal).Order(StringComparer.OrdinalIgnoreCase))
            Group(top);
        foreach (var d in live.Where(d => !d.Path.Contains('/')))
            if (TargetOf(d) is BucketTarget t) Add(d.Path, false, t, 1, Why([d]), false);
        return items;
    }

    static bool IsSubName(string n) => Same(n, Japan) || Same(n, Usa) || Same(n, Homebrew);

    /// <summary>The picture of an online folder, 160 x 160.</summary>
    public static byte[] FolderArt(OnlineKind bucket)
    {
        string name = bucket switch { OnlineKind.Classic => "classic_folder.png", OnlineKind.Homebrew => "homebrew_folder.png", _ => "aether_online_folder.png" };
        using var s = typeof(OnlineBuckets).Assembly.GetManifestResourceStream(name)
                      ?? throw new InvalidOperationException($"{name} is not embedded");
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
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
        var o = new List<OnlineKind>();
        foreach (var (bucket, hashes) in OldFolderArt)
        {
            string dir = H(root, RootOf(bucket));
            if (bucket == OnlineKind.Classic && !Directory.Exists(dir)) dir = H(root, OldClassicFolder);   // not renamed yet
            if (!Directory.Exists(dir)) continue;
            string? png = Directory.EnumerateFiles(dir).FirstOrDefault(f => Same(Path.GetFileName(f), "FOLDER.PNG"));
            if (png == null) continue;
            string sha;
            try { sha = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(png))); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            if (hashes.Contains(sha)) o.Add(bucket);
        }
        return o;
    }

    /// <summary>True when an online folder has a disc in it but no art; a save then adds ours.</summary>
    public static bool FolderArtMissing(string root, OnlineKind bucket)
    {
        string dir = H(root, RootOf(bucket));
        try
        {
            if (!Directory.Exists(dir)) return false;
            if (Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()))) return false;
            return Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories)
                            .Any(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || f.EndsWith(".iso", StringComparison.OrdinalIgnoreCase));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    public static string RootOf(OnlineKind bucket) => bucket switch { OnlineKind.Classic => ClassicFolder, OnlineKind.Homebrew => HomebrewFolder, _ => AetherFolder };

    /// <summary>The online folder a target is in.</summary>
    public static OnlineKind BucketOfTarget(BucketTarget t) => t switch
    {
        BucketTarget.Japan or BucketTarget.Usa => OnlineKind.Classic, BucketTarget.Homebrew => OnlineKind.Homebrew,
        BucketTarget.AetherOnline => OnlineKind.AetherOnline, _ => OnlineKind.None,
    };

    /// <summary>Renames the old Classic Online folder: whole when the new one is not there yet, else game by game into it.
    /// Empty when there is no old folder.</summary>
    public static List<BucketMove> ClassicRename(string root)
    {
        string old = H(root, OldClassicFolder);
        if (!Directory.Exists(old)) return [];
        bool homebrew = Directory.Exists(H(root, OldHomebrewFolder));   // MigrationMoves asks the player about these
        if (!homebrew && !Directory.Exists(H(root, ClassicFolder)) && !File.Exists(H(root, ClassicFolder)))
            return [new BucketMove(OldClassicFolder, ClassicFolder, true)];
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var o = new List<BucketMove>();
        foreach (var sub in Directory.EnumerateDirectories(old).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
        {
            if (Same(sub, Homebrew)) continue;
            if (!Directory.Exists(H(root, ClassicFolder + "/" + sub)))
            {
                o.Add(new BucketMove(OldClassicFolder + "/" + sub, ClassicFolder + "/" + sub, true));
                continue;
            }
            foreach (var d in Directory.EnumerateDirectories(Path.Combine(old, sub)).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
            {
                string into = ClassicFolder + "/" + sub, to = into + "/" + FreeName(root, into, d, taken);
                taken.Add(to);
                o.Add(new BucketMove(OldClassicFolder + "/" + sub + "/" + d, to, true));
            }
        }
        return o;
    }

    /// <summary>Moves the old homebrew folder into Online Homebrew, once the player agreed: whole when that is not there
    /// yet, else game by game.</summary>
    public static List<BucketMove> MigrationMoves(string root)
    {
        string old = H(root, OldHomebrewFolder);
        if (!Directory.Exists(old)) return [];
        if (!Directory.Exists(H(root, HomebrewFolder)) && !File.Exists(H(root, HomebrewFolder)))
            return [new BucketMove(OldHomebrewFolder, HomebrewFolder, true)];
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var o = new List<BucketMove>();
        foreach (var d in Directory.EnumerateDirectories(old).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
        {
            string to = HomebrewFolder + "/" + FreeName(root, HomebrewFolder, d, taken);
            taken.Add(to);
            o.Add(new BucketMove(OldHomebrewFolder + "/" + d, to, true));
        }
        var src = new FsSource(root);
        foreach (var f in Directory.EnumerateFiles(old).Select(Path.GetFileName).OfType<string>()
                                   .Where(n => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || n.EndsWith(".iso", StringComparison.OrdinalIgnoreCase)))
        {
            var mv = MoveFor(OldHomebrewFolder + "/" + f, false, HomebrewFolder);
            string to = HomebrewFolder + "/" + FreeName(root, HomebrewFolder, mv.To[(HomebrewFolder.Length + 1)..], taken);
            taken.Add(to);
            o.Add(mv with { To = to });
        }
        return o;
    }
}
