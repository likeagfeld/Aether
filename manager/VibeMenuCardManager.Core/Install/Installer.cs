// Aether Card Manager, GPL-3.0-or-later.
// Installs the menu on a card in one piece: copies everything under other names, then renames, and undoes all of it on a failure.
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Install;

/// <param name="Cheats">The release's cheats; merged with the card's own.</param>
/// <param name="Mode">Where the menu's image goes.</param>
/// <param name="RestoreOtherMenu">Puts the player's other menu back at /autoboot.iso when that is free.</param>
/// <param name="MenuBin">The official menu.bin; written only when the card has none.</param>
public sealed record InstallSources(string Iso, string Launcher, string DataDir, string VrTiles, string? LoadBg = null,
                                    string? Music = null, IReadOnlyDictionary<string, string>? Themes = null, string? Cheats = null,
                                    Card.MenuMode Mode = Card.MenuMode.Main, bool RestoreOtherMenu = false,
                                    string? MenuBin = null, string? MenuBinSha256 = null);

/// <param name="Warnings">What was left over; the install itself worked.</param>
/// <param name="Image">Where the menu's image went.</param>
/// <param name="Restored">The backup put back as /autoboot.iso, or null.</param>
/// <param name="MenuBinPresent">The card had a menu.bin, which was not touched.</param>
public sealed record InstallReport(List<string> Backups, List<string> Copied, bool MenuBinPresent, bool OldOpenMenuFolder, int Renames,
                                   List<string> Warnings, Formats.CheatMergeReport? Cheats = null, string? Image = null, string? Restored = null,
                                   bool MenuBinWritten = false);

public sealed class InstallException(string message, Exception? inner = null) : Exception(message, inner);

public sealed class Installer
{
    public static readonly string[] DataFiles = ["GAMES.DB", "ART.PAK", "LIBRARY.IDX"];
    // must be the same as OM_TRIP_MARK in menu/app/sd.h
    public const string TripMark = "AETHER.TRP";
    static readonly byte[] TripText = System.Text.Encoding.ASCII.GetBytes("Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n");

    public static readonly string[] ThemeFiles = ["THEME.INI", "BG.BIN"];

    /// <summary>The image's place on the card in a mode.</summary>
    public static string ImagePath(Card.MenuMode mode) => mode == Card.MenuMode.OtherMenu ? Card.MenuImage.Alt : Card.MenuImage.Main;
    public const string StageSuffix = ".omsat-new", HoldSuffix = ".omsat-old";

    /// <summary>Tests: called before every rename and copy, and after the last rename, to make each of them fail.</summary>
    internal Action<string, string>? BeforeRename;
    internal Action<string>? BeforeCopy;
    internal Action? AfterCommit;
    internal Action? BeforeCleanup;

    /// <param name="confirmedIdentity">The drive the player confirmed. It is checked before every copy and rename; on
    /// another one nothing more is touched, not even to undo.</param>
    public static InstallReport Install(string target, InstallSources src, string? stamp = null, string? confirmedIdentity = null,
                                        Card.ProgressMeter? meter = null, CancellationToken cancel = default) =>
        new Installer { ConfirmedIdentity = confirmedIdentity, Meter = meter, Cancel = cancel }.Run(target, src, stamp);

    /// <summary>Reports the progress. Cancel only works while files are copied; the renames always run to the end or are
    /// undone.</summary>
    public Card.ProgressMeter? Meter { get; init; }
    public CancellationToken Cancel { get; init; }

    /// <summary>Every file an install writes, with its source.</summary>
    static List<(string Final, string Source)> Files(InstallSources src, string target)
    {
        var o = new List<(string, string)> { (ImagePath(src.Mode), src.Iso) };
        if (src.MenuBin != null && !File.Exists(Path.Combine(target, "menu.bin"))) o.Add(("menu.bin", src.MenuBin));
        foreach (var n in DataFiles) o.Add(("aether/" + n, Path.Combine(src.DataDir, n)));
        o.Add(("aether/LAUNCHER.BIN", src.Launcher));
        o.Add(("aether/VRTILES.BIN", src.VrTiles));
        if (src.LoadBg != null) o.Add(("aether/LOADBG.BIN", src.LoadBg));
        if (src.Cheats != null) o.Add(("aether/" + Formats.CheatPak.Name, src.Cheats));
        if (src.Music != null) o.Add(("aether/MUSIC/BGM.MUS", src.Music));
        foreach (var (n, d) in src.Themes ?? new Dictionary<string, string>())
            foreach (var f in ThemeFiles)
                if (File.Exists(Path.Combine(d, f))) o.Add(($"aether/THEMES/{n}/{f}", Path.Combine(d, f)));
        return o;
    }

    /// <summary>What stops an install, in words for the player: too little room (old and new files are there together for a
    /// while), or a file in use. Empty means go.</summary>
    public static List<string> PreCheck(string target, InstallSources src, long freeBytes)
    {
        var problems = new List<string>();
        long needed = 0;
        foreach (var (_, s) in Files(src, target)) if (File.Exists(s)) needed += new FileInfo(s).Length;
        long required = needed + Math.Max(1_000_000, needed / 20);
        if (freeBytes < required)
            problems.Add($"Not enough free space: this needs about {required / 1_048_576 + 1} MB on the card and {freeBytes / 1_048_576} MB is free. " +
                         "Make room on the card (move a few games off it to the PC), then try again.");
        // a card with the menu's old folder: its files are still there until the move
        bool old = !Directory.Exists(Path.Combine(target, Core.Card.CardPaths.Folder)) && Directory.Exists(Path.Combine(target, Core.Card.CardPaths.OldFolder));
        foreach (var (f, _) in Files(src, target))
        {
            string rel = old && f.StartsWith(Core.Card.CardPaths.Folder + "/", StringComparison.Ordinal) ? Core.Card.CardPaths.OldFolder + f[Core.Card.CardPaths.Folder.Length..] : f;
            string p = Path.Combine(target, rel.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(p)) continue;
            try { using (File.Open(p, FileMode.Open, FileAccess.Read, FileShare.None)) { } }
            catch (UnauthorizedAccessException) { problems.Add($"/{rel} cannot be opened (permissions): check the card is not write-protected, then try again."); }
            catch (IOException) { problems.Add($"/{rel} is open in another program: close it (an emulator, a file preview, a sync or backup tool), then try again."); }
        }
        return problems;
    }

    public string? ConfirmedIdentity { get; init; }
    string _target = "";

    void Verify()
    {
        if (ConfirmedIdentity == null) return;
        string now = Core.Card.VolumeResolver.Resolve(_target).Identity ?? "unresolvable";
        if (now != ConfirmedIdentity) throw new Core.Card.CardChangedException(_target, ConfirmedIdentity, now);
    }

    static string? Sha(string p) => File.Exists(p) ? Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(p))) : null;

    void Rename(string a, string b)
    {
        BeforeRename?.Invoke(a, b);
        Verify();
        if (Directory.Exists(a)) Directory.Move(a, b);
        else File.Move(a, b, overwrite: false);
    }

    /// <summary>Deletes one of our temporary files, also a read-only one. Returns the error, or null when it is gone.</summary>
    internal static string? TryDelete(string p)
    {
        for (int attempt = 0; ; attempt++)
        {
            try { File.Delete(p); return null; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                if (attempt > 0 || !File.Exists(p)) return e.Message;
                try { File.SetAttributes(p, File.GetAttributes(p) & ~FileAttributes.ReadOnly); }
                catch (Exception e2) when (e2 is IOException or UnauthorizedAccessException) { return e2.Message; }
            }
        }
    }

    static void CopyDurable(string from, string to)
    {
        using var i = File.OpenRead(from);
        using var o = new FileStream(to, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16, FileOptions.WriteThrough);
        i.CopyTo(o);
        o.Flush(flushToDisk: true);
    }

    public InstallReport Run(string target, InstallSources src, string? stamp = null)
    {
        var temps = new List<string>();
        try { return RunWith(target, src, stamp, temps); }
        finally { foreach (var t in temps) TryDelete(t); }
    }

    // The menu and LAUNCHER.BIN always go together: each refuses the other from another build (menu/src/handoff.h).
    InstallReport RunWith(string target, InstallSources src, string? stamp, List<string> temps)
    {
        var themes = (src.Themes ?? new Dictionary<string, string>()).ToDictionary(kv => kv.Key, kv => kv.Value);
        foreach (var (n, d) in themes)
            if (n == "" || n.Contains('/') || n.Contains('\\') || n.Length > 31 || !File.Exists(Path.Combine(d, "THEME.INI")))
                throw new InstallException($"theme '{n}': needs a plain name (31 chars at most) and {Path.Combine(d, "THEME.INI")}");
        if (!Directory.Exists(target)) throw new InstallException($"target {target} is not a directory");
        if (Directory.Exists(Path.Combine(target, Core.Card.CardPaths.OldFolder)))   // never beside the old folder
            throw new InstallException($"{target} still has /{Core.Card.CardPaths.OldFolder}, the menu's folder from before the Aether rename: " +
                                       "build or update the card (vmcm build / Update card), which backs it up and moves it to " +
                                       $"/{Core.Card.CardPaths.Folder} first; nothing was written");
        _target = target;
        try { Verify(); }
        catch (Core.Card.CardChangedException e) { throw new InstallException(e.Message, e); }
        foreach (var p in new[] { src.Iso, src.Launcher, src.VrTiles, src.LoadBg, src.Music, src.Cheats, src.MenuBin }.OfType<string>())
            if (!File.Exists(p)) throw new InstallException($"missing {p}");
        var missing = DataFiles.Where(n => !File.Exists(Path.Combine(src.DataDir, n))).ToList();
        if (missing.Count > 0) throw new InstallException($"missing data file(s): {string.Join(", ", missing)}");
        var lb = File.ReadAllBytes(src.Launcher);
        try { LauncherHeader.Parse(lb); }
        catch (FormatException e) { throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the Card Manager's own Aether files are damaged: reinstall the Card Manager", $"LAUNCHER.BIN rejected: {e.Message}")); }

        // An existing /menu.bin is only read. A missing one is added like every other file, so that an undo takes it away again.
        string menu = Path.Combine(target, "menu.bin");
        string? before = Sha(menu);
        string? newMenu = null;
        if (src.MenuBin != null && before == null)
        {
            newMenu = Sha(src.MenuBin);
            if (newMenu != (src.MenuBinSha256 ?? OfficialMenu.Pinned.BinSha256))
                throw new InstallException("the downloaded menu.bin is not the official Satiator menu; nothing was written");
        }
        stamp ??= DateTime.Now.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture);
        bool oldOm = Directory.Exists(Path.Combine(target, "openmenu"));

        string vm = Path.Combine(target, "aether");
        bool vmExisted = Directory.Exists(vm);
        Directory.CreateDirectory(vm);
        string image = ImagePath(src.Mode);
        var sources = new List<(string Label, string Final, string Source)> { (image, Path.Combine(target, image.Replace('/', Path.DirectorySeparatorChar)), src.Iso) };
        if (newMenu != null) sources.Add(("menu.bin", menu, src.MenuBin!));
        foreach (var n in DataFiles) sources.Add(($"aether/{n}", Path.Combine(vm, n), Path.Combine(src.DataDir, n)));
        sources.Add(("aether/LAUNCHER.BIN", Path.Combine(vm, "LAUNCHER.BIN"), src.Launcher));
        sources.Add(("aether/VRTILES.BIN", Path.Combine(vm, "VRTILES.BIN"), src.VrTiles));
        if (src.LoadBg != null) sources.Add(("aether/LOADBG.BIN", Path.Combine(vm, "LOADBG.BIN"), src.LoadBg));
        Formats.CheatMergeReport? cheatsRep = null;
        string? cheatsBak = null;
        if (src.Cheats != null)
        {
            // Merge, never overwrite. When any of the card's cheats cannot be read, its file is kept under a free name.
            byte[]? old = Formats.CheatPak.ReadCardCopy(vm);
            byte[] merged;
            try { (merged, cheatsRep) = Formats.CheatPak.Merge(old, File.ReadAllBytes(src.Cheats)); }
            catch (Formats.FormatException e) { throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the cheat list could not be built: reinstall the Card Manager", $"CHEATS.PAK rejected: {e.Message}")); }
            string Temp(byte[] b) { string t = Path.GetTempFileName(); temps.Add(t); File.WriteAllBytes(t, b); return t; }
            sources.Add(($"aether/{Formats.CheatPak.Name}", Path.Combine(vm, Formats.CheatPak.Name), Temp(merged)));
            if ((cheatsRep.OldError != null || cheatsRep.Unreadable.Count > 0) && old != null)
            {
                string bak = Formats.CheatPak.BakNameFor(vm);
                sources.Add(($"aether/{bak}", Path.Combine(vm, bak), Temp(old)));
                cheatsBak = cheatsRep.OldError != null
                    ? global::VibeMenuCardManager.Core.About.AppLog.Say($"the cheats on the card could not be read: the standard cheats were installed and the card's copy kept as {bak}", $"CHEATS.PAK: the card's copy did not read ({cheatsRep.OldError}): the shipped cheats were installed and the card's copy kept as {bak}")
                    : $"the cheats of {string.Join(", ", cheatsRep.Unreadable)} on the card did not read: the shipped ones were " +
                      $"installed for them, every other game's choices were kept, and the card's copy was kept as {bak}";
            }
        }
        string mus = Path.Combine(vm, "MUSIC");
        bool musExisted = Directory.Exists(mus);
        if (src.Music != null)
        {
            Directory.CreateDirectory(mus);
            sources.Add(("aether/MUSIC/BGM.MUS", Path.Combine(mus, "BGM.MUS"), src.Music));
        }
        string thRoot = Path.Combine(vm, "THEMES");
        var newDirs = new List<(string Dir, bool Existed)> { (thRoot, Directory.Exists(thRoot)) };
        if (themes.Count > 0) Directory.CreateDirectory(thRoot);
        foreach (var (n, d) in themes.OrderBy(kv => kv.Key, StringComparer.Ordinal))
        {
            string td = Path.Combine(thRoot, n);
            newDirs.Insert(0, (td, Directory.Exists(td)));
            Directory.CreateDirectory(td);
            foreach (var f in ThemeFiles)
                if (File.Exists(Path.Combine(d, f))) sources.Add(($"aether/THEMES/{n}/{f}", Path.Combine(td, f), Path.Combine(d, f)));
        }
        void DropNewDirs()
        {
            foreach (var (d, existed) in newDirs.Append((mus, musExisted)).Append((vm, vmExisted)))
                if (!existed)
                    try { Directory.Delete(d); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }

        // 1. copy every new file under another name; nothing old is touched, so Cancel is safe
        var staged = new List<string>();
        Meter?.Step("Copying Aether to the card", sources.Count, canCancel: true);
        foreach (var (label, final, source) in sources)
        {
            string tmp = final + StageSuffix;
            if (Cancel.IsCancellationRequested)
            {
                foreach (var s in staged) TryDelete(s);
                DropNewDirs();
                throw new InstallException("cancelled before anything on the card was replaced; the copies made so far were removed");
            }
            Meter?.Item(label);
            try
            {
                BeforeCopy?.Invoke(label);
                Verify();
                CopyDurable(source, tmp);
            }
            catch (Core.Card.CardChangedException e)
            {
                // the folder leads to another card now: touch nothing there, not even to clean up
                throw new InstallException($"the update stopped: {e.Message}; leftover {StageSuffix} files " +
                                           "may remain on the card (they are harmless); nothing there was replaced", e);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                foreach (var s in staged.Append(tmp)) TryDelete(s);
                DropNewDirs();
                throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"could not copy Aether to the card ({e.Message}); nothing on the card was replaced", $"install failed while staging: {label}: {e.Message}"), e);
            }
            staged.Add(tmp);
            Meter?.Done(label);
        }
        if (Cancel.IsCancellationRequested)                      // still before the first rename
        {
            foreach (var s in staged) TryDelete(s);
            DropNewDirs();
            throw new InstallException("cancelled before anything on the card was replaced; the copies made so far were removed");
        }

        // 2. rename: the old files aside, the new ones into place
        var (plan, backups, held, restored) = PlanCommit(target, stamp, sources, staged, src.Mode, src.RestoreOtherMenu, neverHold: menu);
        var done = new List<(string Src, string Dst)>();
        // somebody put a menu.bin there in the meantime: it stays, and ours is not used
        string? appeared = null;
        Meter?.Step("Putting the new files in place", plan.Count, canCancel: false);
        try
        {
            foreach (var (a, b) in plan)
            {
                if (b == menu && File.Exists(menu)) { appeared = Sha(menu); newMenu = null; continue; }
                Rename(a, b); done.Add((a, b)); Meter?.Done(Path.GetFileName(b));
            }
        }
        catch (Exception commitErr) when (commitErr is IOException or UnauthorizedAccessException)
        {
            // 3. on a failure: undo every rename, each on its own
            var failures = new List<(string Src, string Dst, Exception Err)>();
            for (int i = done.Count - 1; i >= 0; i--)
                try { Rename(done[i].Dst, done[i].Src); }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { failures.Add((done[i].Src, done[i].Dst, e)); }
            if (failures.Count == 0)
            {
                foreach (var s in staged) TryDelete(s);
                DropNewDirs();
                throw new InstallException($"install failed, card restored: {commitErr.Message}", commitErr);
            }
            string stranded = string.Join("; ", failures.Select(f => $"{f.Dst} should be renamed back to {f.Src} ({f.Err.Message})"));
            string manual = string.Join("; ", failures.Select(f => $"mv \"{f.Dst}\" \"{f.Src}\""));
            throw new InstallException($"install failed AND rollback incomplete: {commitErr.Message}. Stranded: {stranded}. Manual fix: {manual}", commitErr);
        }
        var warnings = new List<string>();
        if (cheatsBak != null) warnings.Add(cheatsBak);
        if (appeared != null)
        {
            TryDelete(menu + StageSuffix);                         // ours, never used
            warnings.Add("a /menu.bin was put on the card during the install: it was left as it is, and the official Satiator menu was not added");
        }
        BeforeCleanup?.Invoke();
        foreach (var o in held)                                   // the old files; one that cannot be deleted is only a warning
            if (TryDelete(o) is string err) warnings.Add($"could not delete {o} (the old copy, set aside): {err}; delete it by hand");
        AfterCommit?.Invoke();
        // unchanged, or exactly the one this install wrote
        if (Sha(menu) != (newMenu ?? appeared ?? before)) throw new InstallException("menu.bin changed during install -- this must never happen");
        // the menu writes into this folder, so it must exist
        try { Directory.CreateDirectory(Path.Combine(vm, "SAVES")); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { warnings.Add($"could not make the saves folder ({e.Message}); the menu makes it when it needs it"); }
        // The marker by which the menu notices that the in-game reset came back after cheats; one that is there stays.
        try
        {
            string trip = Path.Combine(vm, "trip");
            Directory.CreateDirectory(trip);
            if (!File.Exists(Path.Combine(trip, TripMark))) File.WriteAllBytes(Path.Combine(trip, TripMark), TripText);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { warnings.Add(global::VibeMenuCardManager.Core.About.AppLog.Say($"a small helper file could not be written ({e.Message}); the menu makes it at its next start", $"could not make /aether/trip/{TripMark}: {e.Message}; the menu makes it at its next start")); }

        if (Directory.EnumerateFiles(target).Any(f => string.Equals(Path.GetFileName(f), "autoboot.elf", StringComparison.OrdinalIgnoreCase)))
            warnings.Add("/autoboot.elf is on the card: the Satiator menu may start it before /autoboot.iso (unverified); it was left as it is");
        var copied = DataFiles.Concat(["LAUNCHER.BIN", "VRTILES.BIN"]).ToList();
        if (src.LoadBg != null) copied.Add("LOADBG.BIN");
        if (src.Cheats != null) copied.Add(Formats.CheatPak.Name);
        if (src.Music != null) copied.Add("MUSIC/BGM.MUS");
        foreach (var (n, d) in themes.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            foreach (var f in ThemeFiles) if (File.Exists(Path.Combine(d, f))) copied.Add($"THEMES/{n}/{f}");
        copied.Add(src.Mode == Card.MenuMode.OtherMenu ? Path.GetFileName(image) : image);
        backups.Sort(StringComparer.Ordinal);
        if (newMenu != null) copied.Add("menu.bin");
        return new InstallReport(backups, copied, before != null || appeared != null, oldOm, plan.Count, warnings, cheatsRep, image, restored, newMenu != null);
    }

    /// <summary>The renames, in order. It keeps account of what exists after each step, as none has run yet.</summary>
    static (List<(string, string)> Plan, List<string> Backups, List<string> Held, string? Restored) PlanCommit(
        string target, string stamp, List<(string Label, string Final, string Source)> sources, List<string> staged,
        Card.MenuMode mode, bool restoreOtherMenu, string? neverHold = null)
    {
        var willExist = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
        bool Exists(string p) => willExist.TryGetValue(p, out var e) ? e : File.Exists(p) || Directory.Exists(p);
        var plan = new List<(string, string)>();
        var claimed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        void Add(string a, string b) { plan.Add((a, b)); willExist[a] = false; willExist[b] = true; }
        string Unique(string path)
        {
            string c = path;
            for (int n = 1; File.Exists(c) || Directory.Exists(c) || claimed.Contains(Path.GetFileName(c)); n++)
                c = path + "." + n.ToString(System.Globalization.CultureInfo.InvariantCulture);
            claimed.Add(Path.GetFileName(c));
            return c;
        }
        var backups = new List<string>();
        // Only Aether's own /autoboot.iso, or in Main any /autoboot.iso, is ever set aside: other files with similar names
        // belong to other menus.
        string? restoreFrom = mode == Card.MenuMode.OtherMenu && restoreOtherMenu ? Card.MenuImage.OtherMenuBackup(target) : null;
        foreach (var p in Directory.EnumerateFiles(target).OrderBy(Path.GetFileName, StringComparer.OrdinalIgnoreCase))
        {
            string name = Path.GetFileName(p);
            if (string.Equals(name, "autoboot.iso", StringComparison.OrdinalIgnoreCase) &&
                (mode == Card.MenuMode.Main || Card.MenuImage.IsAether(p)))
            {
                string dst = Unique(p + ".bak-" + stamp);
                Add(p, dst);
                backups.Add(Path.GetFileName(dst));
            }
        }
        var held = new List<string>();
        // Main: /aether/Aether.iso must go, as the launcher would start it first
        string alt = Path.Combine(target, Card.MenuImage.Alt.Replace('/', Path.DirectorySeparatorChar));
        if (mode == Card.MenuMode.Main && File.Exists(alt))
        {
            string old = Unique(alt + HoldSuffix);
            Add(alt, old);
            held.Add(old);
        }
        for (int i = 0; i < sources.Count; i++)
        {
            string final = sources[i].Final;
            if (final != neverHold && Exists(final))              // /menu.bin is never set aside
            {
                string old = Unique(final + HoldSuffix);
                Add(final, old);
                held.Add(old);
            }
            Add(staged[i], final);
        }
        string autoboot = Path.Combine(target, "autoboot.iso");
        string? restored = null;
        if (restoreFrom != null && !Exists(autoboot))
        {
            Add(Path.Combine(target, restoreFrom), autoboot);
            restored = restoreFrom;
        }
        return (plan, backups, held, restored);
    }
}

/// <summary>The header of LAUNCHER.BIN, as in menu/src/handoff.h and tools/omsat/lnchhdr.py.</summary>
public static class LauncherHeader
{
    public const int Hdr = 0x1000, MaxBody = 0x7F000;

    public static (uint BodySize, uint BodyCrc) Parse(byte[] file)
    {
        if (file.Length < Hdr || !file.AsSpan(0, 8).SequenceEqual("OMSATLNC"u8)) throw new FormatException("magic");
        if (Be.Get32(file, 24) != Formats.CommonHeader.Crc32(file.AsSpan(0, 24))) throw new FormatException("header CRC");
        if (Be.Get32(file, 8) != 1 || Be.Get32(file, 12) != 0x00200000) throw new FormatException("version/load");
        uint size = Be.Get32(file, 16);
        if (size == 0 || size > MaxBody || file.Length != Hdr + size) throw new FormatException("size");
        return (size, Be.Get32(file, 20));
    }
}
