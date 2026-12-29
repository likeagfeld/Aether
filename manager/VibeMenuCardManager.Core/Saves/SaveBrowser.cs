// Aether Card Manager, GPL-3.0-or-later.
// Reads the saves in /aether/SAVES for the saves window. Never writes: choosing between sets of saves is the player's, by hand.
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Match;

namespace VibeMenuCardManager.Core.Saves;

public sealed record SaveFile(string Name, long Size, string Record, string Comment, DateTime? Date);

public sealed record SaveSet(string Label, string Path, bool Complete, bool Current, List<SaveFile> Files);

public sealed record SaveSlot(int Slot, string Path, List<SaveSet> Sets, List<SaveFile> Alternates, List<SaveFile> CartOnly)
{
    public int Files => Sets.Sum(s => s.Files.Count) + Alternates.Count + CartOnly.Count;
}

/// <param name="Named">True when Title is from GAMES.DB, false when it is from the saves.</param>
public sealed record SaveFolder(string Folder, string Product, string Areas, string Key, string Title, bool Named, List<SaveSlot> Slots)
{
    public int Files => Slots.Sum(s => s.Files);
}

public static class SaveBrowser
{
    static readonly DateTime Epoch = new(1980, 1, 1, 0, 0, 0, DateTimeKind.Unspecified);

    static bool Bup(string n) => n.EndsWith(".bup", StringComparison.OrdinalIgnoreCase);

    /// <summary>Reads one save's header; one that cannot be read is listed by its file name only.</summary>
    static SaveFile Read(CardFs fs, string sd, CardFs.Entry e)
    {
        try
        {
            byte[] h = e.Size >= BupFile.Hdr ? fs.ReadAt(sd, 0, BupFile.Hdr) : [];
            if (BupFile.TryDecode(h, (uint)Math.Min(e.Size, uint.MaxValue), out var d) == BupError.None && d != null)
                return new SaveFile(e.Name, e.Size, System.Text.Encoding.ASCII.GetString(d.Name), Comment(d.Comment),
                                    d.Date > 0 ? Epoch.AddMinutes(d.Date) : null);
        }
        catch (IOException) { }
        return new SaveFile(e.Name, e.Size, "", "", null);
    }

    /// <summary>The comment with '?' for everything but ASCII; real ones are Shift-JIS.</summary>
    static string Comment(byte[] c)
    {
        var o = new System.Text.StringBuilder();
        foreach (var b in c) { if (b == 0) break; o.Append(b is >= 0x20 and <= 0x7E ? (char)b : '?'); }
        return o.ToString().TrimEnd();
    }

    static List<SaveFile> Files(CardFs fs, string dir) =>
        [.. fs.List(dir).Where(e => !e.IsDir && Bup(e.Name)).Select(e => Read(fs, dir + "/" + e.Name, e))];

    /// <summary>One slot with its sets, the newest first. Without a finished set, the folder's own files are the current
    /// one.</summary>
    static SaveSlot Slot(CardFs fs, int slot, string d)
    {
        var (cur, gen) = SaveGen.Cur(fs, d);
        var sets = new List<SaveSet>();
        foreach (var sh in fs.List(d).Where(e => e.IsDir && SaveGen.Num(e.Name, 3) >= 0))
            foreach (var g in fs.List(d + "/" + sh.Name).Where(e => e.IsDir && SaveGen.Num(e.Name, 5) > 0))
            {
                string p = d + "/" + sh.Name + "/" + g.Name;
                bool done = !fs.Absent(p + "/" + SaveGen.Done);
                sets.Add(new SaveSet($"Generation {SaveGen.Num(g.Name, 5)}", p, done, done && p == cur, Files(fs, p)));
            }
        sets.Sort((a, b) => string.CompareOrdinal(b.Path, a.Path));
        var own = Files(fs, d);
        if (gen == 0 || own.Count > 0) sets.Add(new SaveSet("Slot folder", d, true, gen == 0, own));
        return new SaveSlot(slot, d, sets, Files(fs, cur + "/ALT"), Files(fs, d + "/CART"));
    }

    /// <summary>Every game's folder, named by the scan's matcher: folder names have other forms than GAMES.DB's keys.</summary>
    public static List<SaveFolder> Read(CardFs fs, GamesDbData db)
    {
        var matcher = new Matcher(db.Records.Select(r => r.Key), db.Aliases);
        var byKey = db.Records.GroupBy(r => r.Key).ToDictionary(g => g.Key, g => g.First());
        var o = new List<SaveFolder>();
        foreach (var e in fs.List(SaveImporter.Saves).Where(e => e.IsDir))
        {
            if (e.Name.StartsWith("_QUARANTINE", StringComparison.OrdinalIgnoreCase)) continue;
            string d = SaveImporter.Saves + "/" + e.Name;
            var slots = new List<SaveSlot> { Slot(fs, 0, d) };
            foreach (var s in fs.List(d).Where(x => x.IsDir && x.Name.Length == 2 && x.Name[0] == '0' && x.Name[1] is >= '1' and <= '9'))
                slots.Add(Slot(fs, s.Name[1] - '0', d + "/" + s.Name));
            slots.RemoveAll(s => s.Slot != 0 && s.Files == 0);
            int b = e.Name.IndexOf('[');
            string product = b >= 0 ? e.Name[..b] : e.Name, areas = b >= 0 ? e.Name[(b + 1)..].TrimEnd(']') : "";
            string key = "", title;
            bool named = false;
            if (e.Name == "_GENERAL") title = "General saves (no game of their own)";
            else if (matcher.Match(product, areas).Key is string k && byKey.TryGetValue(k, out var rec))
            {
                (key, title, named) = (k, rec.TitleEn != "" ? rec.TitleEn : k, true);
            }
            else
            {
                var recs = slots.SelectMany(s => s.Sets.SelectMany(x => x.Files)).Select(f => f.Record != "" ? f.Record : Path.GetFileNameWithoutExtension(f.Name))
                                .Distinct(StringComparer.Ordinal).Order(StringComparer.Ordinal).ToList();
                title = recs.Count == 0 ? e.Name : string.Join(", ", recs.Take(3)) + (recs.Count > 3 ? $" (+{recs.Count - 3})" : "");
            }
            o.Add(new SaveFolder(e.Name, product, areas, key, title, named, slots));
        }
        return [.. o.OrderBy(f => f.Named ? 0 : 1).ThenBy(f => f.Title, StringComparer.OrdinalIgnoreCase)];
    }
}
