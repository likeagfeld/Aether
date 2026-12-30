// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimpgame.c (BSD-3-Clause).
// A game's folders at Kai and Rings, and which of Aether's folders and slots they go to.
using System.Globalization;

namespace VibeMenuCardManager.Core.Saves;

static class ImportGame
{
    const int MaxFolders = 64;                        // the console's: Aether's folders of one game,
    const int MaxKaiFolders = 8;                      // Kai's for one of them,
    const int MaxSources = 12;                        // and all sources of one slot

    /// <summary>One of Aether's folders for the game, and Kai's folders with areas that go into it.</summary>
    sealed record Target(string Folder, List<string> KaiFolders);

    /// <summary>Copies one game's saves into every folder Aether reads for it.</summary>
    public static void Import(ImportRun run, string game)
    {
        var targets = Targets(run, game);
        string? kai = run.Kai.Names.Contains(game) ? game : null;                     // without areas: for every folder
        string? rings = run.Rings.Names.FindLast(n => SaveImporter.ProductOf(n) == game);
        var ringsSlots = run.RingsSlots.Names.Where(s => SaveImporter.ProductOf(s.Folder) == game).ToList();
        bool forAll = kai != null || rings != null || ringsSlots.Count > 0;
        if (targets.Count == 0 && !forAll) return;
        if (targets.Count == 0) targets.Add(new Target(game, []));

        foreach (var target in targets.Where(t => forAll || t.KaiFolders.Count > 0))
        {
            string folder = "SAVES/" + target.Folder;
            run.Say("IMPORT: " + target.Folder);
            if (!run.Result.Destinations.Contains(folder)) run.Result.Destinations.Add(folder);
            var kaiFolders = kai != null ? [.. target.KaiFolders, kai] : target.KaiFolders;
            int kaiSlots = 0;                         // slots 1 to 9 seen in Kai's folders, as bits
            for (int slot = 0; slot <= 9; slot++)
            {
                var here = ringsSlots.Where(s => s.Slot == slot).ToList();
                if (slot > 0 && (kaiSlots & (1 << slot)) == 0 && here.Count == 0) continue;
                var from = kaiFolders.Select(k => new ImportSource(InSlot(SaveImporter.KaiRoot + "/" + k, slot), Kai: true)).ToList();
                if (slot == 0 && rings != null) from.Add(new ImportSource(SaveImporter.RingsRoot + "/" + rings, Kai: false));
                from.AddRange(here.Select(RingsSource));
                if (from.Count == 0) continue;
                int seen = ImportSlot.Merge(run, folder, slot, [.. from.Take(MaxSources)]);
                if (slot == 0) kaiSlots = seen;
            }
            foreach (var high in ringsSlots.Where(s => s.Slot >= 10).OrderBy(s => s.Slot)) ImportHighSlot.Place(run, folder, RingsSource(high));
        }
    }

    /// <summary>The folders Aether has for the game, and new ones for Kai's areas. A game that has a folder without areas never
    /// gets one with areas: that would change which saves a launch uses.</summary>
    static List<Target> Targets(ImportRun run, string game)
    {
        bool plain = run.Own.Names.Contains(game);
        var targets = run.Own.Names
            .Where(n => n.Contains('[') && ImportFolders.VibeFolder(n) == n && SaveImporter.ProductOf(n) == game)
            .Take(MaxFolders).Select(n => new Target(n, [])).ToList();
        if (plain && targets.Count < MaxFolders) targets.Add(new Target(game, []));
        foreach (var kai in run.Kai.Names.Where(n => n != game && SaveImporter.ProductOf(n) == game))
        {
            string into = targets.Exists(t => t.Folder == kai) || !plain ? kai : game;
            var target = targets.Find(t => t.Folder == into);
            if (target == null)
            {
                if (targets.Count == MaxFolders) continue;
                targets.Add(target = new Target(into, []));
            }
            if (target.KaiFolders.Count < MaxKaiFolders) target.KaiFolders.Add(kai);
        }
        return targets;
    }

    static string InSlot(string path, int slot) => slot > 0 ? path + "/0" + slot.ToString(CultureInfo.InvariantCulture) : path;

    static ImportSource RingsSource((int Slot, string Folder) s) =>
        new($"{SaveImporter.RingsRoot}/[SLOT{s.Slot.ToString("00", CultureInfo.InvariantCulture)}]/{s.Folder}", Kai: false);
}
