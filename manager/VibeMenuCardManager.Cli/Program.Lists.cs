// Aether Card Manager (vmcm), GPL-3.0-or-later.
// vmcm lists: the rebuild Save changes runs (CardEditSession.Apply: CardRebuilder.Run over the card's own load, with the
// bundled cover pack), for a card whose games were put on or taken off by a script or a copy. It writes GAMES.DB,
// LIBRARY.IDX and ART.PAK and nothing else: no staged edit, no FAVS.TXT, PERGAME.INI, USEREDIT.INI or SETTINGS.INI, no
// save, no online list (python -m omsat online-idx writes ONLINE.IDX and ONLINE.MAN).
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Cli;

public static partial class Program
{
    public const string ListsUsage =
        "       vmcm lists <card-root> [--covers COVERS.PAK] [--date YYYYMMDD] [--dry-run] [--allow-fixed]\n" +
        "                                         rebuild the card's GAMES.DB, LIBRARY.IDX and ART.PAK as Save changes does,\n" +
        "                                         after games were copied onto it or removed; nothing else is written\n";

    /// <summary>The three files Save changes rebuilds, from the card as it stands.</summary>
    static readonly string[] ListFiles = ["/aether/GAMES.DB", "/aether/LIBRARY.IDX", "/aether/ART.PAK"];

    static int ListsVerb(string[] a, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        string? covers = null, date = null;
        bool dry = false, allowFixed = false;
        for (int i = 2; i < a.Length; i++)
        {
            string k = a[i];
            if (k is "--dry-run") { dry = true; continue; }
            if (k is "--allow-fixed") { allowFixed = true; continue; }
            if (i + 1 >= a.Length || k is not ("--covers" or "--date")) { err.Write(Usage); return 2; }
            if (k == "--covers") covers = a[++i]; else date = a[++i];
        }
        uint d = BuildDate(DateTime.Now);
        if (date != null && !uint.TryParse(date, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out d))
        { err.WriteLine($"--date {date}: give YYYYMMDD"); return 2; }
        if (Guard(a[1], allowFixed, systemVolumes, err, out int grc) is not CardTarget t) return grc;
        try
        {
            var load = CardEditSession.Load(t.Root, d);
            if (load.Problem != null) { err.WriteLine(load.Problem); return 1; }
            if (load.PendingRecovery != null)
            { err.WriteLine($"{t.Root}: an earlier organize was cut off: open the card in the Card Manager and save once, then run this again"); return 1; }
            // as Apply: each path's title, the staged matches and the disc sets, with nothing staged
            var overrides = load.Rows.Where(r => !r.Removed).GroupBy(r => r.Path)
                                .ToDictionary(g => g.Key, g => g.Select(r => r.TitleOverride).FirstOrDefault(x => x != "") ?? "");
            var matches = CardEditSession.MatchOverrides(load);
            using var pack = covers != null ? CoverPack.Open(covers) : CoverPack.OpenDefault();
            if (pack == null) err.WriteLine("warning: no bundled COVERS.PAK here: a new game gets a cover only from its own BOX.TGA (give --covers)");
            var rb = CardRebuilder.Run(load.Root, d, load.GamesDbBytes, load.ArtPak, overrides, load.UserEdits, matches, pack,
                                       load.DiscSets.Count > 0 ? load.DiscSets : null);
            if (rb.LibraryIdx.Length > LibraryIndex.ConsoleMax)
            { err.WriteLine($"LIBRARY.IDX {rb.LibraryIdx.Length} B is over the menu's {LibraryIndex.ConsoleMax} B: nothing was written"); return 1; }

            var lib = LibraryIndex.Read(rb.LibraryIdx);
            var art = ArtPak.Read(rb.ArtPak);
            int matched = lib.Entries.Count(e => e.Key != "");
            var bare = lib.Entries.Where(e => e.Key != "" && !e.HasBox && !CoverLookup.HasCover(art, e.Key, e.Disc)).ToList();
            o.WriteLine($"{lib.Entries.Count} images: {matched} matched, {lib.Entries.Count - matched} unmatched; {bare.Count} matched without a cover");
            string online = OnlineIndex.Folder + "/";
            foreach (var e in lib.Entries.Where(e => e.Path.StartsWith(online, StringComparison.OrdinalIgnoreCase)))
                o.WriteLine($"online: {e.Path}\tkey {(e.Key == "" ? "none" : e.Key)}\tcover {(e.HasBox || (e.Key != "" && CoverLookup.HasCover(art, e.Key, e.Disc)) ? "yes" : "NO")}");

            byte[][] data = [rb.GamesDb, rb.LibraryIdx, rb.ArtPak];
            var fs = new CardFs(t.Root, t.Volume.Identity);
            for (int i = 0; i < ListFiles.Length; i++)
            {
                if (!dry) fs.WriteReplace(ListFiles[i], data[i]);
                o.WriteLine($"{(dry ? "would write" : "wrote")} {ListFiles[i]} ({data[i].Length} B)");
            }
            return 0;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or VibeMenuCardManager.Core.Formats.FormatException or ArgumentException)
        {
            err.WriteLine($"lists stopped: {e.Message}");
            return 1;
        }
    }
}
