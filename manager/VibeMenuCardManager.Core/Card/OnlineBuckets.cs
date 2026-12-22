// Aether Card Manager, GPL-3.0-or-later.
// The card's three online game buckets: real folders at the card root (the menu reaches them from its Aether Online row).
//   AetherOnlineGames/<game>/              Aether Online discs (mkdisc's FDP2/3/4 payload in XBAND/XBAND.BIN;
//                                          OnlineIndex lists them in ONLINE.IDX)
//   Classic Online/{Japan,USA}/<game>/     every other retail classic online disc
//   Online Homebrew/<game>/                NetLink homebrew (no retail product code); before 2026-12-03 this was
//                                          the old classic folder's Homebrew, which the Card Manager offers to move here
// Membership is the path, never the game's key: a patched disc keeps its retail product code (11 of 11 patched/retail
// pairs on the user's backup card share it), so a key flag would also tag the untouched retail copy.
//
// Detection (Detect): Track 01's ISO9660 root (a .iso's 2048-byte sectors, or a .cue's first track: MODE1/2352 at byte
// 16, MODE2/2352 at 24, 2048 when there is no sync): /XBAND/XBAND.BIN with the mkdisc payload is Aether Online, without it
// Classic Online (59 of 59 patched/online discs on that card have it; of 25 retail discs, exactly the 6 NetLink editions
// do), neither is not online. Homebrew NetLink discs have no /XBAND/ at all: they are placed by hand or by the Gather
// wizard (the user's own "!_NET..." folders). The ISO walk is a small copy of OnlineIndex's (that one reads MODE1/2352
// cues only); the payload itself is checked by OnlineIndex.ReadDisc so the two never disagree on what an online disc is.
//
// The subfolder (Region): the disc header's area codes (SystemId.Area, ST-040-R4 0x40): J without U is Japan, U without
// J is USA; blank or several regions fall back to the product code's maker convention (GS-/HSS-/SG-, T-nnnnnG: Japan;
// MK-, T-nnnnnH and the rest: USA). A disc with no retail product code (blank, or no non-zero digit, as BattleCubes'
// SG0000000) is Homebrew. Dragon's Dream (GS-7114, area blank or J) lands in Japan.
//
// Moves are staged (CardLoad.BucketMoves) and written by Save changes as one more MovePlan beside the disc-set organize
// (same journal, same undo, same Map of FAVS/RECENT/USEREDIT paths); adds from the PC (CardLoad.PendingAdds) are copies.
// When a save makes a bucket's root folder, or the folder has no FOLDER.* art yet, it gets the bucket's FOLDER.PNG
// (FolderArt: 160 x 160 like the menu's VRTILES tiles; the card build packs it into ART.PAK as folder art).
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Text;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

/// <summary>A disc's kind (Detect: None, Classic or AetherOnline) or a bucket (BucketOf: the three, or None).</summary>
public enum OnlineKind { None, Classic, AetherOnline, Homebrew }

/// <summary>Where a game goes: a bucket (and for Classic Online its subfolder), the card root, or nowhere.</summary>
public enum BucketTarget { Leave, Japan, Usa, Homebrew, AetherOnline, Root }

/// <summary>A staged move: `From` (an SD path, no leading '/') is a folder moved whole to `To` (Folder), or an image
/// whose files (the image and what its .cue names beside it) move into the new folder `To`.</summary>
public sealed record BucketMove(string From, string To, bool Folder);

/// <summary>A staged copy from the PC: the image at `Source` (and the files its .cue names beside it) into the new card
/// folder `To`.</summary>
public sealed record PendingAdd(string Source, string To, string Title, OnlineKind Kind, long Bytes);

/// <summary>One line of the Gather wizard: `From` (a folder moved whole, or one image) and where it goes by default.</summary>
public sealed record GatherItem(string From, bool Folder, string Name, BucketTarget Target, int Discs, string Why);

public static class OnlineBuckets
{
    public const string ClassicFolder = "Classic Online";
    /// <summary>The classic bucket's folder before 2026-12-17; Load stages its rename (ClassicRename).</summary>
    public const string OldClassicFolder = "XBAND & NetLink";
    public const string AetherFolder = OnlineIndex.Folder;
    public const string HomebrewFolder = "Online Homebrew";
    public const string Japan = "Japan", Usa = "USA", Homebrew = "Homebrew";
    /// <summary>Where homebrew went before the Online Homebrew bucket (MigrationMoves).</summary>
    public const string OldHomebrewFolder = OldClassicFolder + "/" + Homebrew;

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    // ---------------- detection ----------------

    const int User = 2048;
    static readonly byte[] Sync = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00];
    static readonly ConcurrentDictionary<(string Path, long Size, DateTime Time), OnlineKind> Cache = new();

    /// <summary>The data track an image reads from: a .iso itself, a .cue's first FILE (null when missing).</summary>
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

    /// <summary>Aether Online / Classic Online / not online, for an image on the card or the PC (.cue or .iso);
    /// cached by the data track's path, size and time. Never throws: an unreadable disc is None.</summary>
    public static OnlineKind Detect(string image)
    {
        string? track = DataTrack(image);
        if (track == null) return OnlineKind.None;
        FileInfo fi;
        try { fi = new FileInfo(track); if (!fi.Exists) return OnlineKind.None; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return OnlineKind.None; }
        var key = (Path.GetFullPath(image), fi.Length, fi.LastWriteTimeUtc);
        if (Cache.TryGetValue(key, out var k)) return k;
        // our own boot files hold a payload or are no online disc; the older layout without one is a classic disc
        k = HasFrontEndBin(track) ? (image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && OnlineIndex.ReadDisc(image) != null
                                     ? OnlineKind.AetherOnline : OnlineKind.Classic)
            : HasOwnBoot(track) && image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && OnlineIndex.ReadDisc(image) != null
                ? OnlineKind.AetherOnline : OnlineKind.None;
        Cache[key] = k;
        return k;
    }

    /// <summary>The ISO9660 root of the track holds a directory XBAND with a file XBAND.BIN.</summary>
    public static bool HasFrontEndBin(string track) => HasImage(track, own: false);

    /// <summary>The folder and file of an online disc's image with our own boot files (online/tools/mkdisc.py).</summary>
    internal const string OwnDir = "AETHER", OwnFile = "SB.BIN";

    /// <summary>The ISO9660 root of the track holds AETHER/SB.BIN.</summary>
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

    // ---------------- classification ----------------

    /// <summary>A retail product code: letters (or three digits and a dash) then digits, at least one of them not zero.
    /// Blank (homebrew built with the usual tools) or all zeros (BattleCubes' SG0000000) is not.</summary>
    public static bool IsRetailCode(string? product)
    {
        string p = (product ?? "").Trim().ToUpperInvariant();
        if (p == "") return false;
        int d = 0;
        while (d < p.Length && !char.IsAsciiDigit(p[d])) d++;
        if (d == p.Length || d > 5) return false;                       // no digits, or a long word first
        if (!p[..d].All(c => char.IsAsciiLetterUpper(c) || c == '-')) return false;
        return p[d..].Any(c => c is >= '1' and <= '9');
    }

    /// <summary>The Classic Online subfolder for a disc (see the file comment).</summary>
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

    /// <summary>Where a disc of this kind belongs: Aether Online, else Classic Online's subfolder by its header.</summary>
    public static BucketTarget TargetFor(OnlineKind kind, SystemId? sid) => kind == OnlineKind.AetherOnline ? BucketTarget.AetherOnline : Region(sid);

    /// <summary>The card folder a target's games go into ("" = the card root; null = Leave).</summary>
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

    /// <summary>The bucket an SD path is in (by its first folder, any case): Classic, AetherOnline, or None.</summary>
    public static OnlineKind BucketOf(string sdPath)
    {
        string top = sdPath.TrimStart('/').Split('/')[0];
        if (!sdPath.TrimStart('/').Contains('/')) return OnlineKind.None;   // a loose image at the root
        return Same(top, ClassicFolder) || Same(top, OldClassicFolder) ? OnlineKind.Classic : Same(top, AetherFolder) ? OnlineKind.AetherOnline
             : Same(top, HomebrewFolder) ? OnlineKind.Homebrew : OnlineKind.None;
    }

    /// <summary>The user's own NetLink folders at the card root: "!_NET...", "!_XBAND...", "!_TDD NETLINK..." (a leading
    /// '!' so they sort first, and NET or XBAND in the name).</summary>
    public static bool IsUserNetFolder(string name) =>
        name.StartsWith('!') && (name.Contains("NET", StringComparison.OrdinalIgnoreCase) || name.Contains("XBAND", StringComparison.OrdinalIgnoreCase));

    /// <summary>A folder name without the "!_" / "_!" sort decoration ("!_NETLINK COUP TEST" -> "NETLINK COUP TEST").</summary>
    public static string CleanName(string name)
    {
        string s = name.Trim().TrimStart('!', '_', ' ').TrimEnd('!', '_', ' ');
        s = DiscSetOrganizer.CleanFolderName(s);
        return s == "" ? DiscSetOrganizer.CleanFolderName(name) : s;
    }

    // ---------------- paths after the staged moves ----------------

    /// <summary>A card path as it reads after the staged moves, in order.</summary>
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

    /// <summary>The move that puts a game into `folder` (a target's folder): its own folder moved whole when it has one,
    /// else the image and its files into a new folder named after the image. `name` overrides the new folder's name.</summary>
    public static BucketMove MoveFor(string imagePath, bool ownFolder, string folder, string? name = null)
    {
        if (ownFolder && Dir(imagePath) != "")
            return new BucketMove(Dir(imagePath), Join(folder, name ?? Name(Dir(imagePath))), true);
        string stem = DiscSetOrganizer.CleanFolderName(Path.GetFileNameWithoutExtension(Name(imagePath)));
        return new BucketMove(imagePath, Join(folder, name ?? (stem == "" ? "Game" : stem)), false);
    }

    /// <summary>`name` in `parent`, or "name (2)", "name (3)"... when the card or `taken` already has it.</summary>
    public static string FreeName(string root, string parent, string name, ISet<string> taken)
    {
        string n = name;
        for (int k = 2; taken.Contains(Join(parent, n)) || File.Exists(H(root, Join(parent, n))) || Directory.Exists(H(root, Join(parent, n))); k++)
            n = $"{name} ({k})";
        return n;
    }

    // ---------------- the plan Save changes runs ----------------

    /// <summary>The steps that carry out the staged moves: the bucket folders made first when missing, then each move
    /// (a folder renamed whole, or an image's files into a new folder). Checked against the card: the source is there,
    /// nothing lands on an existing name (never moved onto), the scan's depth and 255-byte path limits, and a name the
    /// scan hides. `taken`: destinations other plans of the same save use.</summary>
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

    /// <summary>The files a staged add copies: the image and every file its .cue names beside it (by the names on the
    /// PC); missing ones are listed in `missing`.</summary>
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

    /// <summary>A staged add for an image on the PC, into `target` (null: where its own header puts it); null with
    /// `why` when it cannot be added (not a .cue/.iso, a track missing).</summary>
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

    // ---------------- the Gather wizard ----------------

    /// <summary>A game row as the wizard reads it.</summary>
    public sealed record Disc(string Path, OnlineKind Kind, SystemId? Sid);

    /// <summary>The Gather wizard's list for a card: every detected online disc outside its bucket, and every disc in
    /// the user's own "!_NET..." folders, each classified by its own header (Aether Online, else Classic Online's
    /// Japan / USA / Homebrew). A folder whose discs all go to the same place (and that holds nothing else) moves whole,
    /// named without its "!_" decoration; a mixed one is split into its subfolders and loose discs. Nothing in a bucket
    /// already is listed. Each item's default is Leave when its move would not work (too deep, name too long).</summary>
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
            // never "USA/USA" or "USA/NET LINK PATCHED/USA": a folder named after a subfolder, or holding one, splits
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

    // ---------------- folder art ----------------

    /// <summary>The bucket's folder art (FOLDER.PNG), embedded in the Card Manager: Classic Online is the Aether ring with a
    /// phone; Aether Online is the VRTILES Online tile (tools/omsat/gen_vrtiles.py online()) at 16 levels, both in the aether
    /// theme's colours, 160 x 160.</summary>
    public static byte[] FolderArt(OnlineKind bucket)
    {
        string name = bucket switch { OnlineKind.Classic => "classic_folder.png", OnlineKind.Homebrew => "homebrew_folder.png", _ => "aether_online_folder.png" };
        using var s = typeof(OnlineBuckets).Assembly.GetManifestResourceStream(name)
                      ?? throw new InvalidOperationException($"{name} is not embedded");
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>The SHA-256 of every FOLDER.PNG an earlier Card Manager wrote (git history of Online/Art): a bucket's
    /// FOLDER.PNG with one of these is ours and out of date, so a save replaces it; any other is the user's, never
    /// touched. Add the outgoing hash here whenever the art changes.</summary>
    public static readonly Dictionary<OnlineKind, string[]> OldFolderArt = new()
    {
        [OnlineKind.Classic] = ["9d14514e54fcda6c70d0bc5105470897cecd01c31defdf55c6b231f521b643de",
                              "507deb3e3e3c399da0a4ac8fcb796db47f0a324d8a3cf0a181e1841aa6b3cbc2"],
        [OnlineKind.AetherOnline] = ["1212e528e4b9cce7547e7ebf091a594c624bb74bfec7b3000b9dea4fefa67ed5"],
        [OnlineKind.Homebrew] = ["cf43fa2666e0f564a9a1aa96cea65f2e09297aa9953f3c15b52f233ab9f5735b"],
    };

    /// <summary>The buckets whose FOLDER.PNG on the card is an earlier one of ours (OldFolderArt), to replace.</summary>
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

    /// <summary>The bucket's folder holds a disc (a .cue or .iso anywhere in it) but no folder art of its own: one
    /// filled by hand. Save changes adds the logo (never over any art the user put there).</summary>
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

    /// <summary>The bucket a target's games are in.</summary>
    public static OnlineKind BucketOfTarget(BucketTarget t) => t switch
    {
        BucketTarget.Japan or BucketTarget.Usa => OnlineKind.Classic, BucketTarget.Homebrew => OnlineKind.Homebrew,
        BucketTarget.AetherOnline => OnlineKind.AetherOnline, _ => OnlineKind.None,
    };

    /// <summary>The classic bucket's old folder renamed to Classic Online (staged by Load, written by Save changes):
    /// the folder renamed whole when Classic Online is not there yet, else each game in its region folders moved in beside
    /// what is there (a name already taken gets " (2)"). Empty when there is no old folder.</summary>
    public static List<BucketMove> ClassicRename(string root)
    {
        string old = H(root, OldClassicFolder);
        if (!Directory.Exists(old)) return [];
        bool homebrew = Directory.Exists(H(root, OldHomebrewFolder));   // left for MigrationMoves (the user's yes)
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

    /// <summary>Moving the old classic folder's Homebrew subfolder into Online Homebrew (staged, after the user says
    /// yes): the folder renamed whole when Online Homebrew is not there yet, else each thing in it moved in beside what
    /// is there (a name already taken gets " (2)"). Empty when there is no old folder.</summary>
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
