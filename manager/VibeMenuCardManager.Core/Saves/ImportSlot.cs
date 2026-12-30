// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimpslot.c (BSD-3-Clause).
// The saves of up to twelve folders into one slot's folder.
using System.Globalization;

namespace VibeMenuCardManager.Core.Saves;

/// <summary>What happens to a save the slot has in another version: counted and left out, or kept in the set's ALT folder, which
/// is never loaded. AllToAlt puts every save there.</summary>
enum ConflictRule { Count, AllToAlt, ToAlt }

static class ImportSlot
{
    const int MaxFiles = 256;                         // the console's, of one slot's sources
    const int SourceNameBytes = 96;
    const string Quarantine = "/aether/SAVES/_QUARANTINE/IMPORT/";
    const string Cart = "CART";                       // saves too large for the console's memory; no launch reads them

    sealed record SourceSave(string Path, string Name, long Size, bool Kai)
    {
        public byte[] Header = [];
        public bool ForCart => Size > SaveFiles.MaxRecordFile;
        public uint DataSize => Be.Get32(Header, 0x2C);
    }

    public static string PathOf(string folder, int slot) =>
        "/aether/" + folder + (slot > 0 ? "/0" + slot.ToString(CultureInfo.InvariantCulture) : "");

    /// <summary>Fills one slot from all sources and returns the slots 1 to 9 it saw in them, as bits. Everything goes into the
    /// current set, which a launch loads, and only under new names: nothing on the card is written over.</summary>
    /// <param name="copied">Told of every version that is in the slot now.</param>
    public static int Merge(ImportRun run, string folder, int slot, IReadOnlyList<ImportSource> from,
                            ConflictRule rule = ConflictRule.Count, GeneralList? copied = null)
    {
        var files = ListSources(run, from, out int slots);
        var saves = files.Where(f => ReadHeader(run, f)).ToList();
        if (files.Count == 0) return slots;
        string path = PathOf(folder, slot), older = Quarantine + path["/aether/SAVES/".Length..];
        string set = SaveGen.Cur(run.Card, path).Path;
        var into = new Destination(run, rule == ConflictRule.AllToAlt ? set + "/ALT" : set, older, rule, set + "/ALT", copied);
        foreach (var versions in ByRecord(saves.Where(s => !s.ForCart))) into.Take(versions);
        into = new Destination(run, path + "/" + Cart, older + "/" + Cart, ConflictRule.Count, "", copied: null) { IsCart = true };
        foreach (var versions in ByRecord(saves.Where(s => s.ForCart))) into.Take(versions);
        return slots;
    }

    static List<SourceSave> ListSources(ImportRun run, IReadOnlyList<ImportSource> from, out int slots)
    {
        var files = new List<SourceSave>();
        int over = 0;
        slots = 0;
        foreach (var source in from)
            foreach (var e in run.Card.List(source.Path))
                if (e.IsDir) { if (e.Name.Length == 2 && e.Name[0] == '0' && e.Name[1] is >= '1' and <= '9') slots |= 1 << (e.Name[1] - '0'); }
                else if (!SaveFiles.IsSave(e.Name)) continue;
                else if (e.NameBytes >= SourceNameBytes || files.Count >= MaxFiles) over++;
                else files.Add(new SourceSave(source.Path + "/" + e.Name, e.Name, e.Size, source.Kai));
        run.Skip("too-many-files", from[0].Path, over);
        return files;
    }

    /// <summary>False, and named as skipped, for a file that is no save or belongs to a menu.</summary>
    static bool ReadHeader(ImportRun run, SourceSave save)
    {
        try { save.Header = run.Card.ReadAt(save.Path, 0, BupFile.Hdr); }
        catch (ShortReadException) { run.Skip("not-a-save", save.Path); return false; }
        if (BupFile.TryDecode(save.Header, (uint)save.Size, out var d) != BupError.None) { run.Skip("not-a-save", save.Path); return false; }
        if (SaveNames.Reserved(SaveFiles.Name12(d!.Name))) { run.Skip("reserved", save.Path); return false; }
        return true;
    }

    /// <summary>The files of each record, in the order of their first ones.</summary>
    static IEnumerable<List<SourceSave>> ByRecord(IEnumerable<SourceSave> saves) =>
        saves.GroupBy(s => Convert.ToHexString(s.Header.AsSpan(0x10, 11))).Select(g => g.ToList());

    /// <summary>A folder that takes one version of each record; the others go into `older`.</summary>
    sealed class Destination(ImportRun run, string path, string olderPath, ConflictRule rule, string alternatesPath, GeneralList? copied)
    {
        readonly SaveFiles saves = new(run, path), older = new(run, olderPath), alternates = new(run, alternatesPath);
        public bool IsCart { get; init; }

        public void Take(List<SourceSave> versions)
        {
            run.StopIfCancelled();
            var best = versions[0];
            foreach (var v in versions.Skip(1))
                if (BupFile.Prefer(v.Header, v.Name, best.Header, best.Name) != run.ReversePrefer) best = v;
            var name = SaveFiles.Name12(best.Header.AsSpan(0x10, 11));
            if (!BupFile.NameNorm(name, name)) { run.Skip("bad-name", best.Path); return; }
            foreach (var v in versions.Where(v => v != best && !SaveFiles.SameSave(run.Card, best.Path, best.Header, v.Path, v.Header)))
                KeepOlder(name, v);
            TakeBest(name, best);
        }

        void KeepOlder(byte[] name, SourceSave v)
        {
            if (older.IsFull) { run.Skip("quarantine-full", v.Path); return; }        // it stays where it is, in its source
            if (older.Has(name, v.Path, v.Header, out _)) return;
            Copy(older, name, v);
            run.Result.Older++;
        }

        void TakeBest(byte[] name, SourceSave best)
        {
            var result = run.Result;
            if (saves.IsFull) { run.Skip("destination-full", best.Path); return; }
            if (saves.Has(name, best.Path, best.Header, out bool another)) { result.Present++; copied?.Note(run.Card, best.Path); return; }
            if (another && rule == ConflictRule.ToAlt)
            {
                if (alternates.Has(name, best.Path, best.Header, out _)) { result.Present++; return; }
                Copy(alternates, name, best);
                result.Alternates++;
                return;
            }
            if (another && rule != ConflictRule.AllToAlt) { result.Conflicts++; return; }     // never over one of Aether's saves
            Copy(saves, name, best);
            if (IsCart) { result.Cart++; return; }
            copied?.Note(run.Card, best.Path);
            if (rule == ConflictRule.AllToAlt) result.Alternates++;
            else if (best.Kai) result.Kai++;
            else result.Rings++;
            int done = result.Kai + result.Rings;
            if ((done & 7) == 0) run.Say("SAVES: COPYING KAI/RINGS SAVES " + done.ToString(CultureInfo.InvariantCulture));
        }

        void Copy(SaveFiles to, byte[] name, SourceSave v) =>
            to.Add(name, IsCart ? SaveFiles.ReadRecord(run.Card, v.Path, BupFile.Hdr + (long)v.DataSize) : SaveFiles.ReadFile(run.Card, v.Path));
    }
}
