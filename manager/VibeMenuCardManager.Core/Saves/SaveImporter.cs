// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimp.c (BSD-3-Clause).
// Copies saves from Pseudo Saturn Kai and Satiator Rings as the console does (manager/golden); never changes the originals.
namespace VibeMenuCardManager.Core.Saves;

public static class SaveImporter
{
    public const string KaiRoot = "/SAVES/BRAM";
    public const string KaiLatest = "/SAVES/LATEST";          // Kai's saves that belong to no game
    public const string RingsRoot = "/satiator-saves";
    public const string Saves = "/aether/SAVES";
    public const string ImportTxt = "/aether/SAVES/IMPORT.TXT";
    public const string General = "SAVES/_GENERAL";

    const int RingsSlots = 19;

    /// <summary>Runs the import on a card that has /aether, and writes IMPORT.TXT last. When it stops halfway, run it
    /// again: it goes on where it was.
    /// <param name="cancel">Looked at between files, so every file on the card stays whole.</param>
    /// <param name="picked">The games to import (ImportScan's keys); null means all.</param></summary>
    public static ImportResult Run(CardFs fs, Action<string>? progress = null, CancellationToken cancel = default,
                                   IReadOnlySet<string>? picked = null) =>
        Run(fs, progress, reversePrefer: false, cancel, picked);

    /// <summary>The same with the rule for duplicates turned around, for a test.</summary>
    internal static ImportResult Run(CardFs fs, Action<string>? progress, bool reversePrefer, CancellationToken cancel = default,
                                     IReadOnlySet<string>? picked = null)
    {
        var run = new ImportRun(fs, progress, cancel) { ReversePrefer = reversePrefer, Picked = picked };
        try
        {
            if (fs.Absent("/aether") || (File.GetAttributes(fs.Host("/aether")) & FileAttributes.Directory) == 0)
                throw new ImportStoppedException("not an Aether card: /aether is missing (install Aether first)", run.Result);
            fs.Verify();                                  // at the start: still the card the player confirmed
            ImportAll(run);
            fs.Verify();                                  // and before IMPORT.TXT
            fs.MkDir(Saves);
            fs.WriteReplace(ImportTxt, run.Skipped.ImportTxt(run.Result));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)   // also for a read-only card or a file in use
        {
            throw new ImportStoppedException("IMPORT STOPPED: " + e.Message, run.Result, e);
        }
        return run.Result;
    }

    static void ImportAll(ImportRun run)
    {
        run.Say("SAVES: READING KAI/RINGS FOLDERS");
        ReadKaiFolders(run);
        ReadRingsFolders(run);
        foreach (var e in run.Card.List(Saves)) run.Own.Add(e);   // too many of these: nothing is lost by one not seen
        run.Skip("too-many-folders", KaiRoot, run.Kai.Over);
        run.Skip("too-many-folders", RingsRoot, run.Rings.Over);

        foreach (var product in Products(run).Where(run.IsPicked)) ImportGame.Import(run, product);

        // The other folders in Kai's SAVES are copies of whole memories and are never read.
        run.Say("SAVES: KAI'S LATEST SAVES");
        if (!run.IsPicked(ImportScan.General)) return;
        var copied = new GeneralList();
        ImportSlot.Merge(run, General, 0, [new ImportSource(KaiLatest, Kai: true)], ConflictRule.Count, copied);
        copied.AddTo(run.Card);
    }

    /// <summary>Every game of the three lists, once each, in their order.</summary>
    static IEnumerable<string> Products(ImportRun run) =>
        run.Kai.Names.Concat(run.Rings.Names).Concat(run.RingsSlots.Names.Select(s => s.Folder))
            .Select(ProductOf).Where(p => p != "").Distinct();

    /// <summary>Our name of a source's folder, without its areas; "" for a name that is no game's.</summary>
    internal static string ProductOf(string folder)
    {
        string? ours = ImportFolders.VibeFolder(folder);
        if (ours == null) return "";
        int areas = ours.IndexOf('[');
        return areas >= 0 ? ours[..areas] : ours;
    }

    static string WhyNoGame(string folder) => folder[0] == '_' ? "general-set-backup" : "not-a-game-folder";

    static void ReadKaiFolders(ImportRun run)
    {
        var all = new FolderList(run.Kai.Cap);
        foreach (var e in run.Card.List(KaiRoot)) all.Add(e);
        run.Kai.Over = all.Over;
        foreach (var n in all.Names)                  // Kai cleans its folder names, so any other name is not its own
            if (ImportFolders.VibeFolder(n) == n) run.Kai.Names.Add(n);
            else SkipFolder(run, KaiRoot + "/" + n, WhyNoGame(n));
    }

    static void ReadRingsFolders(ImportRun run)
    {
        var all = new FolderList(run.Rings.Cap);
        foreach (var e in run.Card.List(RingsRoot)) all.Add(e);
        run.Rings.Over = all.Over;
        foreach (var n in all.Names)
        {
            int slot = ImportFolders.RingsSlot(n);
            string path = RingsRoot + "/" + n;
            if (slot > RingsSlots) SkipFolder(run, path, "no-such-slot");
            else if (slot != 0) ReadRingsSlot(run, path, slot);
            else if (IsRingsGame(n)) run.Rings.Names.Add(n);
            else SkipFolder(run, path, WhyNoGame(n));
        }
    }

    static bool IsRingsGame(string folder) => ImportFolders.VibeFolder(folder) is string ours && !ours.Contains('[');

    static void ReadRingsSlot(ImportRun run, string path, int slot)
    {
        var games = new FolderList(256);
        foreach (var e in run.Card.List(path)) games.Add(e);
        run.Skip("too-many-folders", path, games.Over);
        foreach (var g in games.Names)
            if (!IsRingsGame(g) || !run.RingsSlots.Add(slot, g)) SkipFolder(run, path + "/" + g, "not-a-game-folder");
    }

    /// <summary>Names every save in a folder and one level below it as skipped.</summary>
    static void SkipFolder(ImportRun run, string path, string why, bool deep = true)
    {
        var inside = new List<string>();
        int more = 0;
        foreach (var e in run.Card.List(path))
        {
            if (!e.IsDir) { if (SaveFiles.IsSave(e.Name)) run.Skip(why, path + "/" + e.Name); }
            else if (e.NameBytes < FolderList.NameBytes && inside.Count < 16) inside.Add(e.Name);
            else more++;
        }
        run.Skip("too-many-folders", path, more);
        if (deep) foreach (var s in inside) SkipFolder(run, path + "/" + s, why, deep: false);
    }
}
