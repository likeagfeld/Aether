// Aether Card Manager, GPL-3.0-or-later.
// The import picker's scan (contract/SPEC.md §5.17 "Import"): every game with importable saves, one row per product
// id plus "_GENERAL" (Kai's SAVES/LATEST), with its count of "*.BUP" files. A port of menu/src/impscan.c om_isc_scan
// (BSD-3-Clause), so the Card Manager's checklist lists what the console's Settings > Import picker lists:
//   /SAVES/BRAM/<folder> and its 01..09 (a folder that is its own sanitized name; '_' folders are not games),
//   /SAVES/LATEST (row "_GENERAL"),
//   /satiator-saves/<id> and /satiator-saves/[SLOTnn]/<id> (nn 01..19; <id> a product id, no areas).
// A game with no save file is not a row. Read only.
namespace VibeMenuCardManager.Core.Saves;

public sealed record ImportRow(string Key, int Count);

public static class ImportScan
{
    public const string General = "_GENERAL";               // OM_ISC_GENERAL

    static bool Bup(string n) => n.Length > 4 && n.EndsWith(".bup", StringComparison.OrdinalIgnoreCase);
    static bool SlotDir(string d) => d.Length == 2 && d[0] == '0' && d[1] is >= '1' and <= '9';

    static (int Files, List<string> Dirs) Lst(CardFs fs, string p, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        int files = 0;
        var dirs = new List<string>();
        foreach (var e in fs.List(p))
            if (e.IsDir) { if (e.NameBytes < 24) dirs.Add(e.Name); }
            else if (Bup(e.Name)) files++;
        return (files, dirs);
    }

    static string Prod(string name)
    {
        string? f = ImportFolders.VibeFolder(name);
        if (f == null) return "";
        int b = f.IndexOf('[');
        return b >= 0 ? f[..b] : f;
    }

    /// <summary>The rows, in the order the scan meets them (Kai's games, _GENERAL, then Rings'); every row is "on".</summary>
    public static List<ImportRow> Scan(CardFs fs, CancellationToken token = default)
    {
        var rows = new List<(string Key, int N)>();
        void Add(string key, int n)
        {
            if (n == 0 || key == "") return;
            int i = rows.FindIndex(r => r.Key == key);
            if (i < 0) rows.Add((key, Math.Min(n, 65535)));
            else rows[i] = (key, Math.Min(rows[i].N + n, 65535));
        }

        var (_, kai) = Lst(fs, SaveImporter.KaiRoot, token);
        foreach (var n in kai)
        {
            if (ImportFolders.VibeFolder(n) is not string f || f != n) continue;     // not one of Kai's game folders
            string p = SaveImporter.KaiRoot + "/" + n;
            var (c, subs) = Lst(fs, p, token);
            foreach (var d in subs.Where(SlotDir)) c += Lst(fs, p + "/" + d, token).Files;
            Add(Prod(n), c);
        }
        Add(General, Lst(fs, SaveImporter.KaiLatest, token).Files);
        var (_, rings) = Lst(fs, SaveImporter.RingsRoot, token);
        foreach (var n in rings)
        {
            int sl = ImportFolders.RingsSlot(n);
            string p = SaveImporter.RingsRoot + "/" + n;
            if (sl == 0)
            {
                if (ImportFolders.VibeFolder(n) is not string f || f.Contains('[')) continue;
                Add(Prod(n), Lst(fs, p, token).Files);
                continue;
            }
            if (sl > 19) continue;
            foreach (var g in Lst(fs, p, token).Dirs)
            {
                if (ImportFolders.VibeFolder(g) is not string f || f.Contains('[')) continue;
                Add(Prod(g), Lst(fs, p + "/" + g, token).Files);
            }
        }
        return [.. rows.Select(r => new ImportRow(r.Key, r.N))];
    }
}
