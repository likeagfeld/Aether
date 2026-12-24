// Aether Card Manager, GPL-3.0-or-later.
// The installer (design spec §8.1 Installer): writes /autoboot.iso and /aether/, never touches an existing /menu.bin
// (its SHA-256 is compared before and after; an absent one may be added, InstallSources.MenuBin), and backs up the existing /autoboot.iso (Satiator Rings, Pseudo Saturn Kai) first --
// only that file: every other root file, other autoboot.* names included (a Rings autoboot.rings.iso, a Satiator
// autobootdesc.txt), is left exactly as it is, as tools/omsat/install.py does. A port of tools/omsat/install.py, transactional
// in its three phases:
//   1. stage: every new file copied (written through and flushed) under a transient name next to its destination;
//   2. commit: one flat plan of plain renames -- /autoboot.iso to a unique ".bak-<stamp>" name, then for each staged
//      file its existing destination moved aside (".omsat-old"), then the staged file into place;
//   3. undo on failure: every rename done so far reversed, each independently; if all succeed the card is exactly as
//      it was ("install failed, card restored"), else the error names every stranded file and the command to fix it.
// An old /openmenu/ folder (the project's former name) is reported, never touched.
// The mode (2026-12-17, Card.MenuImage): Main puts the image at /autoboot.iso as above and removes an /aether/Aether.iso
// (held aside, deleted after the commit); OtherMenu puts it at /aether/Aether.iso and never names another menu's
// /autoboot.iso (Kai, Rings) in the plan: only an Aether /autoboot.iso is backed up, and with RestoreOtherMenu the newest
// non-Aether autoboot.iso.bak-* goes back to /autoboot.iso when that is then free. At most one Aether image after it.
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Install;

/// <param name="Cheats">the shipped CHEATS.PAK (SPEC §5.15): what goes to /aether/CHEATS.PAK is it merged with the
/// card's own copy (the user's on/off choices, added cheats and card-only games kept), in the same transaction.</param>
/// <param name="Mode">where the image goes (Card.MenuImage): /autoboot.iso, or /aether/Aether.iso.</param>
/// <param name="RestoreOtherMenu">OtherMenu only: put the newest non-Aether autoboot.iso.bak-* (Card.MenuImage.OtherMenuBackup)
/// back as /autoboot.iso when no /autoboot.iso is left, in the same transaction.</param>
/// <param name="MenuBin">the official Satiator menu (OfficialMenu.FetchAsync, saved to a file): written as /menu.bin in the
/// same transaction only when the card has none; an existing /menu.bin is never touched. Checked against MenuBinSha256
/// (default: OfficialMenu.Pinned's) before anything is written.</param>
public sealed record InstallSources(string Iso, string Launcher, string DataDir, string VrTiles, string? LoadBg = null,
                                    string? Music = null, IReadOnlyDictionary<string, string>? Themes = null, string? Cheats = null,
                                    Card.MenuMode Mode = Card.MenuMode.Main, bool RestoreOtherMenu = false,
                                    string? MenuBin = null, string? MenuBinSha256 = null);

/// <param name="Warnings">things left over after a committed install (a moved-aside original that could not be
/// deleted, a card CHEATS.PAK that was partly or wholly set aside): the install itself succeeded.</param>
/// <param name="Cheats">the CHEATS.PAK merge, when one was installed.</param>
/// <param name="Image">where the menu image went, card-relative (Card.MenuImage.Main or .Alt).</param>
/// <param name="Restored">the autoboot.iso.bak-* put back as /autoboot.iso (RestoreOtherMenu), or null.</param>
/// <param name="MenuBinPresent">a /menu.bin was on the card before the install, or was put there during it (left as it is).</param>
/// <param name="MenuBinWritten">the card had none and the official one was written (InstallSources.MenuBin).</param>
public sealed record InstallReport(List<string> Backups, List<string> Copied, bool MenuBinPresent, bool OldOpenMenuFolder, int Renames,
                                   List<string> Warnings, Formats.CheatMergeReport? Cheats = null, string? Image = null, string? Restored = null,
                                   bool MenuBinWritten = false);

public sealed class InstallException(string message, Exception? inner = null) : Exception(message, inner);

public sealed class Installer
{
    public static readonly string[] DataFiles = ["GAMES.DB", "ART.PAK", "LIBRARY.IDX"];
    // 0.2: the cheat trip marker in /aether/trip (menu/app/sd.h OM_TRIP_MARK; the text is pop/ptrip.c's)
    public const string TripMark = "AETHER.TRP";
    static readonly byte[] TripText = System.Text.Encoding.ASCII.GetBytes("Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n");

    public static readonly string[] ThemeFiles = ["THEME.INI", "BG.BIN"];

    /// <summary>The image's card-relative path in a mode.</summary>
    public static string ImagePath(Card.MenuMode mode) => mode == Card.MenuMode.OtherMenu ? Card.MenuImage.Alt : Card.MenuImage.Main;
    public const string StageSuffix = ".omsat-new", HoldSuffix = ".omsat-old";

    /// <summary>Test hooks (fault injection): before every rename (commit and undo), before every staging copy, and
    /// right after the commit (before the menu.bin check).</summary>
    internal Action<string, string>? BeforeRename;
    internal Action<string>? BeforeCopy;
    internal Action? AfterCommit;
    internal Action? BeforeCleanup;

    /// <param name="confirmedIdentity">the ResolvedVolume.Identity the user confirmed: the target is re-resolved before
    /// staging, before every staged copy and before every rename (commit and undo), and the install stops when it changed
    /// (a SUBST or junction retargeted during a write); a rename that would land on the changed target is never
    /// made, so an undo that cannot run there is reported as stranded.</param>
    public static InstallReport Install(string target, InstallSources src, string? stamp = null, string? confirmedIdentity = null,
                                        Card.ProgressMeter? meter = null, CancellationToken cancel = default) =>
        new Installer { ConfirmedIdentity = confirmedIdentity, Meter = meter, Cancel = cancel }.Run(target, src, stamp);

    /// <summary>Progress (the staged copies, then the renames) and a Cancel that is honored only while staging -- before
    /// anything on the card is replaced; the commit's renames always run to the end (or are undone).</summary>
    public Card.ProgressMeter? Meter { get; init; }
    public CancellationToken Cancel { get; init; }

    /// <summary>Every file an install writes (card-relative path, source), as RunWith lays them out; CHEATS.PAK by the
    /// shipped file's size (the merge is about that size).</summary>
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

    /// <summary>Before an install writes anything: room on the card for every new file while the old ones are still
    /// there (the stage step keeps both until the commit), with a 5% margin of at least 1 MB, and every file it will
    /// replace free (not open in another program). Each problem says what to do; empty = go.</summary>
    public static List<string> PreCheck(string target, InstallSources src, long freeBytes)
    {
        var problems = new List<string>();
        long needed = 0;
        foreach (var (_, s) in Files(src, target)) if (File.Exists(s)) needed += new FileInfo(s).Length;
        long required = needed + Math.Max(1_000_000, needed / 20);
        if (freeBytes < required)
            problems.Add($"Not enough free space: this needs about {required / 1_048_576 + 1} MB on the card and {freeBytes / 1_048_576} MB is free. " +
                         "Make room on the card (move a few games off it to the PC), then try again.");
        // a card from before the Aether rename: its files are still under /vibemenu until the move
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

    /// <summary>Delete a transient file of ours; a read-only one gets its attribute cleared and one retry (review-2: an
    /// UnauthorizedAccessException is not an IOException). Returns the error, or null when the file is gone.</summary>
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

    // The menu (autoboot.iso) and LAUNCHER.BIN always go together, in one plan: the hand-off block between them is
    // versioned (menu/src/handoff.h) and each refuses the other's from another build, so a card never gets one alone.
    InstallReport RunWith(string target, InstallSources src, string? stamp, List<string> temps)
    {
        var themes = (src.Themes ?? new Dictionary<string, string>()).ToDictionary(kv => kv.Key, kv => kv.Value);
        foreach (var (n, d) in themes)
            if (n == "" || n.Contains('/') || n.Contains('\\') || n.Length > 31 || !File.Exists(Path.Combine(d, "THEME.INI")))
                throw new InstallException($"theme '{n}': needs a plain name (31 chars at most) and {Path.Combine(d, "THEME.INI")}");
        if (!Directory.Exists(target)) throw new InstallException($"target {target} is not a directory");
        if (Directory.Exists(Path.Combine(target, Core.Card.CardPaths.OldFolder)))   // the Aether rename: never beside it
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

        // an existing /menu.bin is never staged, planned or renamed: read only. An absent one gets the verified official
        // menu (src.MenuBin) staged and renamed into place with everything else, so the undo takes it away again.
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
            // merged, never a plain overwrite; when any of the card's copy does not read (a record: Unreadable, or its
            // index: OldError) the copy is kept beside it as it was, under a name not already there (BakNameFor)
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

        // 1. stage: every new file copied under a transient name; nothing old is touched yet (Cancel is safe here)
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
                // the target now resolves to another card: touch nothing more there (no cleanup through the changed path)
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
        if (Cancel.IsCancellationRequested)                      // a cancel during the last copy: still before any rename
        {
            foreach (var s in staged) TryDelete(s);
            DropNewDirs();
            throw new InstallException("cancelled before anything on the card was replaced; the copies made so far were removed");
        }

        // 2. commit: a flat plan of plain renames (backups, then each staged file into place)
        var (plan, backups, held, restored) = PlanCommit(target, stamp, sources, staged, src.Mode, src.RestoreOtherMenu, neverHold: menu);
        var done = new List<(string Src, string Dst)>();
        // a /menu.bin that was not there at the start and is there when ours would be placed: left as it is, ours not placed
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
            // 3. undo: reverse every rename done, each independently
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
        if (cheatsBak != null) warnings.Add(cheatsBak);                  // shown with the install's result (UI: Warnings)
        if (appeared != null)
        {
            TryDelete(menu + StageSuffix);                         // ours, never placed
            warnings.Add("a /menu.bin was put on the card during the install: it was left as it is, and the official Satiator menu was not added");
        }
        BeforeCleanup?.Invoke();
        foreach (var o in held)                                   // the moved-aside originals: a leftover is a warning
            if (TryDelete(o) is string err) warnings.Add($"could not delete {o} (the old copy, set aside): {err}; delete it by hand");
        AfterCommit?.Invoke();
        // unchanged, unless it was absent and this install wrote it (then it is exactly the verified one)
        if (Sha(menu) != (newMenu ?? appeared ?? before)) throw new InstallException("menu.bin changed during install -- this must never happen");
        // an empty SAVES (2026-11-27, when Settings > Import wrote IMPORT.SEL there before any launch had made it)
        try { Directory.CreateDirectory(Path.Combine(vm, "SAVES")); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { warnings.Add($"could not make the saves folder ({e.Message}); the menu makes it when it needs it"); }
        // 0.2, the cheat trip marker (menu/app/sd.h): the in-game reset leaves the Satiator in /aether/trip after the
        // cheats stopped, and the menu finds TripMark there; kept as it is when present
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

    /// <summary>_plan_commit: the renames, the backup names and the held-aside paths. Existence is tracked virtually,
    /// because earlier steps of the same plan have not run when later ones are planned.</summary>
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
        // sorted(target.iterdir()) on Windows (PureWindowsPath orders case-insensitively)
        // Only /autoboot.iso itself, the one file this install replaces (2026-11-25, the user's card: autoboot.rings.iso,
        // the Rings menu their swap scripts use, and autobootdesc.txt, a Satiator autoboot descriptor, were renamed to
        // .bak-<stamp> by the old "every autoboot.*" rule). No other root file is ever renamed, moved or removed.
        // OtherMenu: only an Aether /autoboot.iso (the image moves to /aether/Aether.iso); another menu's is never named.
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
        // Main: whatever is at /aether/Aether.iso goes (the menu and the launcher would boot it ahead of /autoboot.iso)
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
            if (final != neverHold && Exists(final))              // /menu.bin: never moved aside (decided at its rename)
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

/// <summary>LAUNCHER.BIN's 4 KB header (menu/src/handoff.h; a port of tools/omsat/lnchhdr.py parse_header):
/// "OMSATLNC", u32 version 1, u32 load address 0x00200000, u32 body size, u32 body CRC-32, u32 CRC-32 of bytes 0-0x17.</summary>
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
