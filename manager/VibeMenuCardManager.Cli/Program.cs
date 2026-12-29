// Aether Card Manager (vmcm), GPL-3.0-or-later. Derived from GD MENU Card Manager (sonik-br, Derek Pascarella / ateam).
// The command line: one command for each thing Core can do.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Cli;

public static partial class Program
{
    public const string Usage =
        "Aether Card Manager " + Core.About.Credits.Version + "\n" +
        "usage: vmcm header <image.cue|.iso>     print the disc's System ID and its game id\n" +
        "       vmcm notice                      print NOTICE.txt (third-party attributions for a packaged release)\n" +
        "       vmcm scan <card-root> --gamesdb <GAMES.DB> --out <dir> [--allow-fixed]   write <dir>/LIBRARY.IDX (SPEC 5.4)\n" +
        "       vmcm install <card-root> --iso F --launcher F --data DIR --vrtiles F [--loadbg F] [--music F] [--theme NAME=DIR]...\n" +
        "                  [--mode main|other-menu] [--restore-other-menu] [--official-menu] [--allow-fixed]\n" +
        "                                         write Aether's image and /aether/: main, /autoboot.iso (the old one backed up);\n" +
        "                                         other-menu, /aether/Aether.iso (another menu keeps /autoboot.iso; --restore-other-menu\n" +
        "                                         puts its backup back); default the card's mode, else main. An existing menu.bin is\n" +
        "                                         never touched; --official-menu adds the official Satiator menu when there is none\n" +
        "       vmcm build <card-root> --release DIR [--covers-zip ZIP] [--art-cache DIR] [--download] [--folder-art PATH=IMAGE]...\n" +
        "                  [--art-prefer KEY=SOURCE]... [--no-compat] [--date YYYYMMDD] [--font OTF] [--allow-fixed]\n" +
        "                                         build LIBRARY.IDX, GAMES.DB and ART.PAK from the card's games and install Aether\n" +
        "       vmcm assemble-release --out DIR [--repo ROOT] [--from DIR] [--allow-stale]   the release folder build --release takes, from a\n" +
        "                                         Aether checkout's build outputs (ROOT default .; --from default ROOT/build/release)\n" +
        "       vmcm rollback-folder <card-root> --backup DIR [--allow-fixed]   undo the Aether rename's folder move: /aether back to\n" +
        "                                         /vibemenu, the menu files and autoboot.iso from before it (DIR: the move's PC backup)\n" +
        "       vmcm make-online <image.cue|.iso|.ccd|folder> --out <folder> [--single-bin] [--game <disc|title>] [--dry-run]\n" +
        "                                         make an Aether Online disc for another drive or for burning (Aether Online\n" +
        "                                         Lite) from your vanilla Redump/TOSEC image: <folder>/<Title> (Aether)/ with its\n" +
        "                                         .cue and (Track NN).bin files (--single-bin: one .bin); the live games list, the\n" +
        "                                         kept copy offline; only the games that play from a plain disc; your image is only read\n" +
        "       vmcm lite-updates <folder> [--apply --image <image|folder>]   list the Aether Online Lite discs in <folder> with their\n" +
        "                                         updates; --apply remakes each from your vanilla image and replaces it, checked\n" +
        ListsUsage +
        MusicUsage +
        "every verb that writes to a card refuses the system drive and a target it cannot resolve; a fixed (non-removable) disk needs\n" +
        "--allow-fixed; the card is re-checked before every file. The CLI asks no question: it is for scripts.\n";

    public static int Main(string[] args)
    {
        System.Globalization.CultureInfo.CurrentCulture = System.Globalization.CultureInfo.InvariantCulture;   // numbers and dates must not depend on the system's language
        return Run(args, Console.Out, Console.Error);
    }

    /// <summary>The date as YYYYMMDD in the Gregorian calendar, whatever the system's is.</summary>
    public static uint BuildDate(DateTime t) => (uint)(t.Year * 10000 + t.Month * 100 + t.Day);

    public static int Run(string[] args, TextWriter o, TextWriter err) => Run(args, o, err, null);

    /// <param name="systemVolumes">Tests: the drives refused as the system's.</param>
    internal static int Run(string[] args, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        if (args.Length >= 1 && args[0] == "make-online") return MakeOnlineVerb(args, o, err, null, null);
        if (args.Length >= 1 && args[0] == "lite-updates") return LiteUpdatesVerb(args, o, err, null, null);
        if (args.Length >= 2 && args[0] == "build") return BuildVerb(args, o, err, systemVolumes);
        if (args.Length >= 2 && args[0] == "lists") return ListsVerb(args, o, err, systemVolumes);
        if (args.Length >= 1 && args[0] == "assemble-release") return AssembleVerb(args, o, err);
        if (args.Length >= 1 && args[0] == "music") return MusicVerb(args, o, err, systemVolumes);
        if (args.Length == 2 && args[0] == "header") return Header(args[1], o, err);
        if (args.Length == 1 && args[0] == "notice") { o.Write(Core.About.NoticeFile.Text()); return 0; }   // for packaging: NOTICE.txt
        if (args.Length >= 2 && args[0] == "install") return InstallVerb(args, o, err, systemVolumes);
        if (args.Length is 4 or 5 && args[0] == "rollback-folder" && args[2] == "--backup" && (args.Length == 4 || args[4] == "--allow-fixed"))
        {
            if (Guard(args[1], args.Length == 5, systemVolumes, err, out int rrc) is not CardTarget rt) return rrc;
            try { foreach (var l in CardFolderMigration.Rollback(rt.Root, args[3], rt.Volume.Identity, Core.Backup.CardBackup.CardFolderName(rt))) o.WriteLine(l); return 0; }
            catch (Exception e) when (e is InstallException or IOException or UnauthorizedAccessException) { err.WriteLine(e.Message); return 1; }
        }
        if (args.Length is 6 or 7 && args[0] == "scan" && args[2] == "--gamesdb" && args[4] == "--out" && (args.Length == 6 || args[6] == "--allow-fixed"))
            return Scan(args[1], args[3], args[5], args.Length == 7, o, err, systemVolumes);
        err.Write(Usage);
        return 2;
    }

    /// <summary>The check before every write, like the window's CardWriteGuard: refuses a system drive, and a fixed one
    /// without --allow-fixed. Null when refused, with the reason printed; else every write must stay on this
    /// target.</summary>
    static CardTarget? Guard(string root, bool allowFixed, IReadOnlyList<string>? systemVolumes, TextWriter err, out int rc)
    {
        rc = 1;
        CardTarget t;
        try { t = CardTarget.Inspect(root, systemVolumes); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { err.WriteLine($"{root}: {e.Message}"); return null; }
        if (t.Refusal != null) { err.WriteLine(t.Refusal); return null; }
        if (t.NeedsFixedOverride && !allowFixed)
        {
            err.WriteLine($"{t.Root} is on a fixed (non-removable) disk, {t.Volume.FinalPath} ({t.Volume.Id}); if it really is your SD card, add --allow-fixed");
            return null;
        }
        if (t.Volume.Identity == null) { err.WriteLine($"{t.Root}: its volume could not be resolved; nothing was written"); return null; }
        rc = 0;
        return t;
    }

    static int Scan(string card, string gamesdb, string outDir, bool allowFixed, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        // --out may not exist yet: check the nearest folder above it before creating anything, then --out itself.
        string probe = Path.GetFullPath(outDir);
        while (!Directory.Exists(probe) && Path.GetDirectoryName(probe) is string up) probe = up;
        if (Guard(probe, allowFixed, systemVolumes, err, out int guardCode) is not CardTarget pt) return guardCode;
        GamesDbData db;
        try { db = GamesDb.Read(File.ReadAllBytes(gamesdb)); }
        catch (Exception e) when (e is IOException or VibeMenuCardManager.Core.Formats.FormatException) { err.WriteLine($"{gamesdb}: {e.Message}"); return 1; }
        ScanResult r;
        try
        {
            uint date = BuildDate(DateTime.Now);
            r = DiscSets.Apply(CardScanner.Scan(new FsSource(card), db.Records.Select(x => x.Key), db.Aliases, date), date);   // puts the disc sets in
            if (r.Data.Length > LibraryIndex.ConsoleMax) { err.WriteLine($"LIBRARY.IDX {r.Data.Length} B is over the menu's {LibraryIndex.ConsoleMax} B"); return 1; }
            Directory.CreateDirectory(outDir);
            if (Guard(outDir, allowFixed, systemVolumes, err, out guardCode) is not CardTarget outTarget) return guardCode;
            if (outTarget.Volume.Id != pt.Volume.Id) { err.WriteLine($"{outDir}: it is not on the volume that was checked ({pt.Volume.Id})"); return 1; }
            new CardFs(outDir, outTarget.Volume.Identity).WriteReplace("/LIBRARY.IDX", r.Data);   // replaced as a whole, since --out can be a card's /aether
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)   // a read-only --out, or a card pulled out
        {
            err.WriteLine($"scan stopped: {e.Message}");
            return 1;
        }
        o.WriteLine($"{r.Denominator}: {r.Matched} matched, {r.Entries.Count - r.Matched} unmatched, {r.Unreadable} unreadable System IDs; " +
                    $"{r.Folders.Count} folders, {r.SkippedFolders} folders skipped, {r.SkippedLongPaths} paths over 255 B skipped");
        return 0;
    }

    /// <summary>Builds a card's lists and installs Aether, after the same checks of the drive as in the window.</summary>
    static int BuildVerb(string[] a, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        string? release = null, coversZip = null, artCache = null, date = null, font = null;
        bool download = false, compat = true, allowFixed = false;
        var folderArt = new Dictionary<string, string>();
        var prefer = new Dictionary<string, string>();
        for (int i = 2; i < a.Length; i++)
        {
            string k = a[i];
            if (k is "--download") { download = true; continue; }
            if (k is "--no-compat") { compat = false; continue; }
            if (k is "--allow-fixed") { allowFixed = true; continue; }
            if (i + 1 >= a.Length) { err.Write(Usage); return 2; }
            string v = a[++i];
            switch (k)
            {
                case "--release": release = v; break;
                case "--covers-zip": coversZip = v; break;
                case "--art-cache": artCache = v; break;
                case "--date": date = v; break;
                case "--font": font = v; break;
                case "--folder-art" or "--art-prefer":
                    int eq = v.IndexOf('=');
                    if (eq <= 0) { err.WriteLine($"{k} {v}: give NAME=VALUE"); return 2; }
                    if (k == "--art-prefer" && !CardBuilder.ArtPreferSources.Contains(v[(eq + 1)..]))
                    { err.WriteLine($"--art-prefer {v}: SOURCE is one of {string.Join("/", CardBuilder.ArtPreferSources)}"); return 2; }
                    (k == "--folder-art" ? folderArt : prefer)[v[..eq].Trim('/')] = v[(eq + 1)..];
                    break;
                default: err.Write(Usage); return 2;
            }
        }
        if (release == null) { err.WriteLine("build: --release DIR is required"); return 2; }
        uint buildDate = date != null && uint.TryParse(date, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out var given)
            ? given : BuildDate(DateTime.Now);
        if (Guard(a[1], allowFixed, systemVolumes, err, out int guardCode) is not CardTarget t) return guardCode;
        if (CardFolderMigration.Detect(t.Root) == CardFolderState.Both) { err.WriteLine(CardFolderMigration.BothMessage(t.Root)); return 1; }
        o.WriteLine(t.Describe("Build an Aether card", CardFolderMigration.BuildWrites(t.Root)));
        try
        {
            var r = CardPipeline.Run(t.Root, new PipelineOptions(release, coversZip, artCache, download, folderArt, prefer, compat, font), buildDate, t.Volume.Identity);
            if (CardBuilder.JpWarning(r.Build) is string jw) err.WriteLine("warning: " + jw);
            var s = r.Build.Report["scan"]!;
            o.WriteLine($"{s["denominator"]}: {s["matched"]} matched; covers {r.Build.Report["covers"]!.ToJsonString()}; JP titles {r.Build.Report["jp"]!["rendered"]}");
            if (r.Folder is { Moved: true } mf)
                foreach (var l in mf.Log) o.WriteLine("folder: " + l);
            foreach (var b in r.Install.Backups) o.WriteLine("backed up: " + b);
            foreach (var w in r.Install.Warnings) err.WriteLine("warning: " + w);
            o.WriteLine("installed: " + string.Join(", ", r.Install.Copied));
            return 0;
        }
        catch (InstallException e) { err.WriteLine(e.Message); return 1; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or VibeMenuCardManager.Core.Formats.FormatException
                                       or System.Text.Json.JsonException or ArgumentException)   // a damaged release
        { err.WriteLine($"build failed: {e.Message}"); return 1; }
    }

    static int Header(string image, TextWriter o, TextWriter err)
    {
        var s = File.Exists(image) ? SystemIdReader.ReadImage(image) : null;
        if (s == null) { err.WriteLine($"{image}: no Saturn System ID"); return 1; }
        o.WriteLine($"product={s.Product} version={s.Version} date={s.ReleaseDate} device={s.Device} area={s.Area} " +
                    $"peripherals={s.Peripherals} maker={s.Maker}");
        o.WriteLine($"title={s.Title}");
        o.WriteLine($"game id={GameId.Ini(s.ProductField, s.AreaField) ?? "(none: empty product)"}");
        return 0;
    }

    /// <summary>Puts a release folder together from a checkout (ReleaseAssembler). Writes only to --out on this PC.</summary>
    static int AssembleVerb(string[] a, TextWriter o, TextWriter err)
    {
        string? outDir = null, repo = ".", from = null;
        bool allowStale = false;
        for (int i = 1; i < a.Length; i += 2)
        {
            if (a[i] == "--allow-stale") { allowStale = true; i--; continue; }
            if (i + 1 >= a.Length) { err.Write(Usage); return 2; }
            switch (a[i])
            {
                case "--out": outDir = a[i + 1]; break;
                case "--repo": repo = a[i + 1]; break;
                case "--from": from = a[i + 1]; break;
                default: err.Write(Usage); return 2;
            }
        }
        if (outDir == null) { err.WriteLine("assemble-release: --out DIR is required"); return 2; }
        try
        {
            var r = ReleaseAssembler.Assemble(repo, outDir, from, allowStale);
            o.WriteLine("menu: " + r.Build);
            foreach (var (f, src, _) in r.Files) o.WriteLine($"  {f} <- {src}");
            foreach (var w in r.Warnings) err.WriteLine("warning: " + w);
            o.WriteLine($"release folder {r.Dir}: {r.Files.Count} files, menu {r.Build}; use it as vmcm build --release, or in Build card");
            return 0;
        }
        catch (ReleaseException e) { err.WriteLine(e.Message); return 1; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { err.WriteLine($"assemble-release stopped: {e.Message}"); return 1; }
    }
}
