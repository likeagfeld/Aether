// Aether Card Manager, GPL-3.0-or-later.
// Renames the online discs on a card to their games' names, as moves that a journal can undo after a cut (DiscSetOrganizer).
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.Core.Online;

/// <param name="NewFolder">The same folder when only its files are renamed.</param>
/// <param name="Skip">Why it is not renamed; null when it is.</param>
public sealed record OnlineRenameItem(string OldFolder, string NewFolder, string? Skip);

public static class OnlineRename
{
    public const string SetName = "the Aether Online names";

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

    /// <summary>One disc's rename as read from the card.
    /// <param name="NewCue">The new .cue's text; null when the .cue stays as it is.</param>
    /// <param name="Mid">A name in between for the old .cue, needed when the new one takes its name.</param></summary>
    sealed record Disc(string Folder, string NewFolder, string Cue, string? NewCue, string? Mid, IReadOnlyList<(string From, string To)> Files);

    /// <summary>The card's online discs that do not have their game's name, each with its new folder or the reason it is
    /// skipped.</summary>
    public static IReadOnlyList<OnlineRenameItem> Plan(string root, OnlineGames feed)
    {
        // a save was cut off: offer nothing until the next one has put things right
        if (DiscSetOrganizer.ReadJournal(root) != null) return [];
        var discs = OnlineUpdates.CardDiscs(root);
        var found = new List<(string Folder, string Name)>();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var g in feed.Games)
            if (discs.TryGetValue(g.MatchId, out var d) && seen.Add(d.Folder)) found.Add((d.Folder, OnlineNames.For(g)));
        // of two games with one name, the one that has it already keeps it
        var names = new HashSet<string>(found.Where(f => Same(Name(f.Folder), f.Name)).Select(f => f.Name), StringComparer.OrdinalIgnoreCase);
        var o = new List<OnlineRenameItem>();
        foreach (var (folder, baseName) in found)
        {
            string name = Same(Name(folder), baseName) ? baseName : OnlineNames.Unique(baseName, names);
            names.Add(name);
            if (Name(folder) == ".")
            {
                o.Add(new OnlineRenameItem(folder, folder, "its disc is not in a folder of its own (it sits loose in AetherOnlineGames)"));
                continue;
            }
            var (disc, skip) = Read(root, folder, name);
            if (disc == null && skip == null) continue;                  // it has its name already
            o.Add(new OnlineRenameItem(folder, Join(Dir(folder), name), skip));
        }
        return o;
    }

    /// <summary>The disc and its rename. Both null: it has its name already. Only `Skip`: it cannot be renamed.</summary>
    static (Disc? Disc, string? Skip) Read(string root, string folder, string name)
    {
        string dir = H(root, folder);
        List<string> entries;
        try { entries = [.. Directory.EnumerateFileSystemEntries(dir).Select(Path.GetFileName).OfType<string>()]; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return (null, $"its folder does not read ({e.Message})"); }
        var cues = entries.Where(n => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && File.Exists(Path.Combine(dir, n))).ToList();
        if (cues.Count != 1) return (null, "its folder holds more than one .cue");
        string cue = cues[0];
        if (Encoding.Latin1.GetString(Encoding.Latin1.GetBytes(name)) != name) return (null, "its name has characters a .cue cannot hold");
        string text;
        try { text = File.ReadAllText(Path.Combine(dir, cue), Encoding.Latin1); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return (null, $"its cue does not read ({e.Message})"); }
        if (OnlineNames.RenameCue(text, name) is not { } r) return (null, "its cue is not in the expected form");
        string newCue = name + ".cue";
        if (Same(Name(folder), name) && Same(cue, newCue) && r.Files.All(f => Same(f.From, f.To))) return (null, null);

        bool Has(string n) => entries.Contains(n, StringComparer.OrdinalIgnoreCase);
        foreach (var (from, _) in r.Files)
            if (!Has(from)) return (null, $"{from}, a file its cue names, is not in its folder");
        string newFolder = Join(Dir(folder), name);
        if (!Same(newFolder, folder) && (Directory.Exists(H(root, newFolder)) || File.Exists(H(root, newFolder))))
            return (null, $"a folder named {name} is already on the card");
        foreach (var (from, to) in r.Files)
            if (!Same(from, to) && Has(to)) return (null, $"a file named {to} is already in its folder");
        // the .cue has its name and text already and stays
        bool cueStays = Same(cue, newCue) && text == r.Cue;
        // The new .cue takes the old one's name: move the old one away under a name of its own first, so that the folder
        // always holds a .cue.
        string? mid = !cueStays && Same(cue, newCue) ? Path.GetFileNameWithoutExtension(cue) + " (old).cue" : null;
        var made = new List<string>();
        if (!cueStays)
        {
            if (!Same(cue, newCue) && Has(newCue)) return (null, $"a file named {newCue} is already in its folder");
            if (Has(cue + ".bak")) return (null, $"a file named {cue}.bak is already in its folder");
            if (mid != null && Has(mid)) return (null, $"a file named {mid} is already in its folder");
            made.Add(newCue);
            made.Add(cue + ".bak");
            if (mid != null) made.Add(mid);
        }
        string After(string n) => r.Files.Where(f => Same(f.From, n)).Select(f => f.To).FirstOrDefault() ?? n;
        foreach (var n in entries.Select(After).Concat(made).Select(n => Join(newFolder, n)))
            if (Encoding.UTF8.GetByteCount(n) > 255) return (null, $"{n} would be longer than the 255 bytes a card path can have");
        return (new Disc(folder, newFolder, cue, cueStays ? null : r.Cue, mid, r.Files), null);
    }

    /// <summary>Stages the renames that are possible.</summary>
    public static void Stage(CardLoad load, IReadOnlyList<OnlineRenameItem> items)
    {
        foreach (var i in items.Where(i => i.Skip == null))
            if (!load.OnlineRenames.Any(s => Same(s.OldFolder, i.OldFolder))) load.OnlineRenames.Add(i);
    }

    /// <summary>The moves for the staged renames, read again from the card. The new .cue is written before the journal and
    /// moved in; the old one is kept as .cue.bak. `taken` are the destinations of the save's other plans.</summary>
    public static MovePlan Moves(string root, IReadOnlyList<OnlineRenameItem> items, ISet<string>? taken = null)
    {
        var plan = new MovePlan { SetName = SetName, VerifyMd5 = true };
        var dests = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var item in items)
        {
            var (d, skip) = Read(root, item.OldFolder, Name(item.NewFolder));
            if (skip != null) { plan.Errors.Add($"{item.OldFolder}: {skip}"); continue; }
            if (d == null) continue;                                       // it has its name already
            if (!Same(d.NewFolder, item.NewFolder)) { plan.Errors.Add($"{item.OldFolder}: its new folder is not {item.NewFolder} any more"); continue; }
            if (taken?.Contains(d.NewFolder) == true || !dests.Add(d.NewFolder)) { plan.Errors.Add($"two moves would land on {d.NewFolder}"); continue; }
            // The folder first, then the files in it: undone backwards, each step then finds its files where it left them.
            string f = d.Folder, nf = d.NewFolder, name = Name(nf);
            if (!Same(f, nf)) plan.Steps.Add(new MoveStep("move", f, nf));
            foreach (var (from, to) in d.Files)
                if (!Same(from, to)) plan.Steps.Add(new MoveStep("move", Join(nf, from), Join(nf, to)));
            if (d.NewCue != null)
            {
                string cue = Join(nf, d.Cue), newCue = Join(nf, name + ".cue"), bak = Join(nf, d.Cue + ".bak"), tmp = Join(nf, name + ".cue.tmp");
                // This line moves nothing: it tells a recovery that the new .cue is this disc, so that favorites stay with
                // the game.
                plan.Steps.Add(new MoveStep(DiscSetOrganizer.CueKind, cue, newCue));
                // the new .cue comes in before the old one goes, so that the folder always has one
                if (d.Mid != null)
                {
                    string mid = Join(nf, d.Mid);
                    plan.Steps.Add(new MoveStep("move", cue, mid));
                    plan.Steps.Add(new MoveStep("move", tmp, newCue));
                    plan.Steps.Add(new MoveStep("move", mid, bak));
                }
                else
                {
                    plan.Steps.Add(new MoveStep("move", tmp, newCue));
                    plan.Steps.Add(new MoveStep("move", cue, bak));
                }
                plan.PreWrites.Add((Join(f, name + ".cue.tmp"), Encoding.Latin1.GetBytes(d.NewCue)));
            }
            plan.Images[Join(f, d.Cue)] = Join(nf, d.NewCue != null ? name + ".cue" : d.Cue);
        }
        return plan;
    }

    /// <summary>Size and md5 of every file the plan moves, by its new path. Take it before the moves, but after the plan's
    /// new files are written.</summary>
    public static Dictionary<string, (long Size, string Md5)> Snapshot(string root, MovePlan plan)
    {
        var o = new Dictionary<string, (long, string)>(StringComparer.OrdinalIgnoreCase);
        void Add(string sd)
        {
            string after = plan.Remap(sd);
            if (o.ContainsKey(after)) return;
            o[after] = (new FileInfo(H(root, sd)).Length, Md5(H(root, sd)));
        }
        foreach (var s in plan.Steps.Where(s => s.Kind == "move"))
        {
            string h = H(root, s.From);
            if (Directory.Exists(h))
                foreach (var file in Directory.EnumerateFiles(h, "*", SearchOption.AllDirectories))
                    Add(Join(s.From, Path.GetRelativePath(h, file).Replace(Path.DirectorySeparatorChar, '/')));
            else if (File.Exists(h)) Add(s.From);
        }
        return o;
    }

    /// <summary>Checks the moved files against a snapshot; an IOException names the first that differs.</summary>
    public static void Verify(string root, IReadOnlyDictionary<string, (long Size, string Md5)> snapshot)
    {
        foreach (var (sd, (size, md5)) in snapshot)
        {
            string h = H(root, sd);
            if (!File.Exists(h)) throw new IOException($"/{sd} is not there after the move");
            if (new FileInfo(h).Length != size || !string.Equals(Md5(h), md5, StringComparison.Ordinal))
                throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"/{sd} changed while it was moved", $"/{sd}: its size and md5 are not what they were before the move"));
        }
    }

    static string Md5(string path)
    {
        using var f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        return Convert.ToHexStringLower(MD5.HashData(f));
    }
}
