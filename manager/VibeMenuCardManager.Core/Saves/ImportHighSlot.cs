// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimpgame.c (BSD-3-Clause).
// Rings has 20 slots, Aether 10. A slot from 10 up goes into the one that has its saves already, else into the lowest empty one,
// 1 to 9, then 0, else into slot 0's ALT. A game with no saves at all gets it in slot 0, which a launch uses.
using System.Globalization;

namespace VibeMenuCardManager.Core.Saves;

static class ImportHighSlot
{
    const int SlotFiles = 48;                         // the console looks at so many files of a slot
    static readonly int[] Order = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0];

    public static void Place(ImportRun run, string folder, ImportSource from)
    {
        int empty = -1;
        bool used = false;
        var source = Files(run.Card, from.Path);
        foreach (int slot in Order)
        {
            string set = SaveGen.Cur(run.Card, ImportSlot.PathOf(folder, slot)).Path;
            var own = Files(run.Card, set);
            // the other way round: all saves here are from there, an earlier import was cut off
            if (AllIn(run.Card, source, from.Path, own, set) || AllIn(run.Card, own, set, source, from.Path))
            {
                ImportSlot.Merge(run, folder, slot, [from], ConflictRule.ToAlt);
                return;
            }
            if (own.Count > 0) used = true;
            else if (empty < 0) empty = slot;
        }
        if (!used) empty = 0;
        string alternates = SaveGen.Cur(run.Card, ImportSlot.PathOf(folder, 0)).Path + "/ALT";
        bool keptBefore = AllIn(run.Card, source, from.Path, Files(run.Card, alternates), alternates);
        if (empty >= 0 && !keptBefore) ImportSlot.Merge(run, folder, empty, [from], ConflictRule.ToAlt);
        else ImportSlot.Merge(run, folder, 0, [from], ConflictRule.AllToAlt);
    }

    /// <summary>A folder's saves. A name that is too long is ""; with more than 48 the last place is "", exactly as on the
    /// console.</summary>
    static List<string> Files(CardFs card, string path)
    {
        var names = new List<string>();
        foreach (var e in card.List(path).Where(e => !e.IsDir && SaveFiles.IsSave(e.Name)))
            if (names.Count < SlotFiles) names.Add(e.NameBytes < SaveFiles.FileNameBytes ? e.Name : "");
            else names[^1] = "";
        return names;
    }

    /// <summary>True when there are files and every one is among `others` in the same version. One that can't be read makes it
    /// false; one of the others is passed over.</summary>
    static bool AllIn(CardFs card, List<string> files, string path, List<string> others, string othersPath) =>
        files.Count > 0 && files.TrueForAll(f =>
        {
            if (f == "" || HeaderOrNull(card, path + "/" + f) is not byte[] header) return false;
            return others.Exists(o => o != "" && HeaderOrNull(card, othersPath + "/" + o) is byte[] other && SaveFiles.SameName(header, other)
                                      && SaveFiles.SameSave(card, path + "/" + f, header, othersPath + "/" + o, other));
        });

    static byte[]? HeaderOrNull(CardFs card, string path)
    {
        try { return card.ReadAt(path, 0, BupFile.Hdr); }
        catch (IOException) { return null; }
    }
}
