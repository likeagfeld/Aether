// Aether Card Manager, GPL-3.0-or-later.
// "Organize on card" (the disc-set editor): a disc set's images moved into one folder per game, each disc in its own
// "Disc N" folder ("Disc N (<what differs>)" for an alternate), so the card reads as one game and the menu's lid swap
// finds the discs side by side. Moves only: every step is a rename on the card's own volume (a disc's own folder moves
// whole, with its BOX.TGA; a loose image moves with the files its .cue names), never a copy, never onto an existing
// name, and nothing is deleted. A plan is checked against the card before anything moves (names, collisions, the 255-
// byte path and folder-depth limits the scan has); Save changes writes the whole plan to /aether/DISCSET.JNL before the
// first move and removes it after the last write, so a cut part-way leaves a journal the next Save changes undoes
// (Recovery), and a failure inside the save is undone on the spot, step by step in reverse (CardEditSession.Apply).
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

/// <summary>One step: "mkdir" (To), "rmdir" (To, only when empty: a recovery's undo of a mkdir) or "move" (From to To).
/// Paths are SD paths with no leading '/'.</summary>
public sealed record MoveStep(string Kind, string From, string To);

public sealed class MovePlan
{
    public string SetName = "";
    /// <summary>The set's folder after the moves ("" for a recovery).</summary>
    public string SetFolder = "";
    public List<MoveStep> Steps = [];
    public List<string> Errors = [];
    /// <summary>Each image's path after the plan (images the plan does not move are absent).</summary>
    public Dictionary<string, string> Images = new(StringComparer.Ordinal);

    public bool Ok => Errors.Count == 0;
    public int Moves => Steps.Count(s => s.Kind == "move");

    /// <summary>A path as it reads after the moves: each move, in order, renames the path or a folder above it.</summary>
    public string Remap(string path)
    {
        foreach (var s in Steps)
        {
            if (s.Kind != "move") continue;
            if (path == s.From) path = s.To;
            else if (path.StartsWith(s.From + "/", StringComparison.Ordinal)) path = s.To + path[s.From.Length..];
        }
        return path;
    }
}

public static class DiscSetOrganizer
{
    public const string Journal = "aether/DISCSET.JNL";
    static readonly char[] Bad = ['<', '>', ':', '"', '/', '\\', '|', '?', '*'];

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    static bool IsImage(string n) => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || n.EndsWith(".iso", StringComparison.OrdinalIgnoreCase);

    /// <summary>A folder name the card can hold: the characters FAT refuses dropped, no trailing dots or spaces.</summary>
    public static string CleanFolderName(string name)
    {
        var s = new string([.. (name ?? "").Where(c => c >= ' ' && Array.IndexOf(Bad, c) < 0)]).Trim();
        return s.TrimEnd('.', ' ');
    }

    /// <summary>The images a folder holds as games (CardScanner's rule): .cue/.iso, less any a sibling .cue names.</summary>
    static List<string> GameImages(FsSource src, string root, string dir)
    {
        string h = H(root, dir);
        if (!Directory.Exists(h)) return [];
        var imgs = Directory.EnumerateFiles(h).Select(Path.GetFileName).OfType<string>().Where(IsImage).ToList();
        var consumed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var c in imgs.Where(n => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
            foreach (var f in src.CueFiles(Join(dir, c))) if (!Same(f, c)) consumed.Add(f);
        return [.. imgs.Where(n => !consumed.Contains(n))];
    }

    /// <summary>The image and every file its .cue names that is in the same folder (by the names on the card).</summary>
    public static List<string> FilesOf(string root, string image)
    {
        var o = new List<string> { Name(image) };
        if (!image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return o;
        string h = H(root, Dir(image));
        var names = Directory.Exists(h) ? Directory.EnumerateFiles(h).Select(Path.GetFileName).OfType<string>().ToList() : [];
        foreach (var f in new FsSource(root).CueFiles(image))
            if (names.FirstOrDefault(n => Same(n, f)) is string real && !o.Any(x => Same(x, real))) o.Add(real);
        return o;
    }

    /// <summary>A single-game folder (CardScanner.IsGameDir): not the root, no subfolder, and `image` its one game.</summary>
    public static bool OwnFolder(string root, string image)
    {
        string d = Dir(image);
        if (d == "" || Directory.EnumerateDirectories(H(root, d)).Any()) return false;
        var imgs = GameImages(new FsSource(root), root, d);
        return imgs.Count == 1 && Same(imgs[0], Name(image));
    }

    /// <summary>Every game image under a folder, at any depth.</summary>
    static List<string> ImagesUnder(FsSource src, string root, string dir)
    {
        var o = GameImages(src, root, dir).Select(n => Join(dir, n)).ToList();
        foreach (var sub in Directory.EnumerateDirectories(H(root, dir)))
            o.AddRange(ImagesUnder(src, root, Join(dir, Path.GetFileName(sub))));
        return o;
    }

    static string CommonFolder(IEnumerable<string> dirs)
    {
        string? c = null;
        foreach (var d in dirs)
        {
            if (c == null) { c = d; continue; }
            var a = c.Split('/'); var b = d.Split('/');
            int n = 0;
            while (n < a.Length && n < b.Length && a[n] == b[n]) n++;
            c = string.Join('/', a.Take(n));
        }
        return c ?? "";
    }

    static List<string> Groups(string s)
    {
        var o = new List<string>();
        for (int i = 0; i < s.Length; i++)
        {
            char close = s[i] == '(' ? ')' : s[i] == '[' ? ']' : '\0';
            if (close == '\0') continue;
            int j = s.IndexOf(close, i + 1);
            if (j < 0) break;
            o.Add(s[(i + 1)..j].Trim());
            i = j;
        }
        return o;
    }

    static string Stem(string root, string image) =>
        OwnFolder(root, image) ? Name(Dir(image)) : Path.GetFileNameWithoutExtension(Name(image));

    /// <summary>Each member's folder name inside the set folder: "Disc N", and for an alternate "Disc N (x)", x being
    /// the bracketed parts of its own name its disc's launching image does not have ("alternate" when none differ).</summary>
    public static Dictionary<DiscSetMember, string> DiscFolders(string root, DiscSetEdit set)
    {
        var o = new Dictionary<DiscSetMember, string>();
        var used = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var grp in set.Members.GroupBy(m => m.Disc).OrderBy(g => g.Key))
        {
            var lead = grp.FirstOrDefault(m => !m.Alt) ?? grp.First();
            string baseName = $"Disc {grp.Key}";
            o[lead] = baseName;
            used.Add(baseName);
            var leadGroups = Groups(Stem(root, lead.Path)).ToHashSet(StringComparer.OrdinalIgnoreCase);
            foreach (var m in grp.Where(m => m != lead))
            {
                var extra = Groups(Stem(root, m.Path)).Where(g => g != "" && !leadGroups.Contains(g)).ToList();
                string label = CleanFolderName(extra.Count > 0 ? string.Join(", ", extra) : "alternate");
                if (label == "") label = "alternate";
                string n = $"{baseName} ({label})";
                for (int k = 2; !used.Add(n); k++) n = $"{baseName} ({label} {k})";
                o[m] = n;
            }
        }
        return o;
    }

    /// <summary>The moves that put `set` in one folder named set.FolderName: in the folder that holds only the set
    /// already (renamed when the name differs), else a new folder beside the discs' own folders. `taken`: destinations
    /// other plans of the same save use. A plan with Errors must not run; one with no Steps is organized already.</summary>
    public static MovePlan Plan(string root, DiscSetEdit set, ISet<string>? taken = null)
    {
        var plan = new MovePlan { SetName = set.Name };
        var src = new FsSource(root);
        string folderName = CleanFolderName(set.FolderName);
        var members = set.Members.Where(m => m.Disc is >= 1 and <= 9).ToList();
        if (set.Split || members.Count < 2) { plan.Errors.Add("a disc set needs at least two images to organize"); return plan; }
        if (folderName == "") { plan.Errors.Add("the set's folder needs a name"); return plan; }
        foreach (var m in members.Where(m => !File.Exists(H(root, m.Path))))
            plan.Errors.Add($"{m.Path} is not on the card");
        if (!plan.Ok) return plan;

        var dests = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var made = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        bool Free(string sd)
        {
            if (dests.Contains(sd) || taken?.Contains(sd) == true) { plan.Errors.Add($"two moves would land on {sd}"); return false; }
            if (File.Exists(H(root, sd)) || Directory.Exists(H(root, sd))) { plan.Errors.Add($"{sd} already exists on the card (nothing is ever moved onto it)"); return false; }
            dests.Add(sd);
            return true;
        }

        var own = members.ToDictionary(m => m, m => OwnFolder(root, m.Path));
        string common = CommonFolder(members.Select(m => Dir(m.Path)));
        var memberPaths = members.Select(m => m.Path).ToHashSet(StringComparer.OrdinalIgnoreCase);
        // the set's own folder already: it holds only the set's images, each loose in it or one folder down, and it is
        // the set's folder in kind -- its discs loose in it, or its name the set's, or "Disc N" folders inside -- so a
        // container that happens to hold nothing else (a "Games" folder) is never renamed after the game
        bool dedicated = common != "" && ImagesUnder(src, root, common).All(memberPaths.Contains)
                         && members.All(m => Dir(m.Path) == common || Dir(Dir(m.Path)) == common)
                         && (members.Any(m => Dir(m.Path) == common) || Same(Name(common), folderName)
                             || members.All(m => Name(Dir(m.Path)).StartsWith("Disc ", StringComparison.OrdinalIgnoreCase)));
        string target;
        if (dedicated)
        {
            target = Join(Dir(common), folderName);
            if (common != target)
            {
                if (Same(common, target)) target = common;                // the same name but for case: left as it is
                else if (Free(target)) plan.Steps.Add(new MoveStep("move", common, target));
            }
        }
        else
        {
            string parent = CommonFolder(members.Select(m => Dir(own[m] ? Dir(m.Path) : m.Path)));
            target = Join(parent, folderName);
            if (Free(target)) { plan.Steps.Add(new MoveStep("mkdir", "", target)); made.Add(target); }
        }
        plan.SetFolder = target;
        if (LibraryIndex.IsHiddenName(folderName, Dir(target) == ""))
            plan.Errors.Add($"\"{folderName}\" is a name the card scan hides; pick another folder name");
        if (target.Split('/').Length > CardScanner.MaxDepth)
            plan.Errors.Add($"{target} is more than {CardScanner.MaxDepth} folders deep, where the card scan stops");
        if (!plan.Ok) return plan;

        var names = DiscFolders(root, set);
        foreach (var m in members.OrderBy(m => m.Disc).ThenBy(m => m.Alt))
        {
            string cur = plan.Remap(m.Path);
            string dd = Join(target, names[m]);
            if (Same(Dir(cur), dd)) { plan.Images[m.Path] = cur; continue; }
            if (own[m] && !Same(Dir(cur), target))
            {
                if (!Free(dd)) continue;
                plan.Steps.Add(new MoveStep("move", Dir(cur), dd));
            }
            else
            {
                if (!made.Contains(dd))
                {
                    if (!Free(dd)) continue;
                    plan.Steps.Add(new MoveStep("mkdir", "", dd));
                    made.Add(dd);
                }
                var files = FilesOf(root, m.Path);
                if (m.Path.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && files.Count - 1 < src.CueFiles(m.Path).Distinct(StringComparer.OrdinalIgnoreCase).Count())
                {
                    plan.Errors.Add($"{m.Path} names a track file that is not beside it; move that disc into a folder of its own first");
                    continue;
                }
                foreach (var f in files)
                    if (Free(Join(dd, f))) plan.Steps.Add(new MoveStep("move", Join(Dir(cur), f), Join(dd, f)));
            }
            string after = plan.Remap(m.Path);
            if (Encoding.UTF8.GetByteCount(after) > 255) plan.Errors.Add($"{after} would be longer than the 255 bytes a card path can have");
            plan.Images[m.Path] = after;
        }
        return plan;
    }

    /// <summary>Every file on the card a plan's moves carry (inside a moved folder, at any depth): each must be free to
    /// move -- Windows refuses to rename a folder while a file in it is open.</summary>
    public static IEnumerable<string> HostFilesMoved(string root, MovePlan plan)
    {
        foreach (var s in plan.Steps.Where(s => s.Kind == "move"))
        {
            string h = H(root, s.From);
            if (Directory.Exists(h)) foreach (var f in Directory.EnumerateFiles(h, "*", SearchOption.AllDirectories)) yield return f;
            else yield return h;
        }
    }

    public static string JournalText(IEnumerable<MovePlan> plans)
    {
        var sb = new StringBuilder("# Aether Card Manager: a disc-set organize in progress. If this file is still here, the\n" +
                                   "# next Save changes in the Card Manager moves everything back.\n");
        foreach (var s in plans.SelectMany(p => p.Steps))
            sb.Append(s.Kind).Append('\t').Append(s.From).Append('\t').Append(s.To).Append('\n');
        return sb.ToString();
    }

    /// <summary>The journal's steps (null: no journal on the card).</summary>
    public static List<MoveStep>? ReadJournal(string root)
    {
        string h = H(root, Journal);
        if (!File.Exists(h)) return null;
        var o = new List<MoveStep>();
        foreach (var line in File.ReadAllText(h, Encoding.UTF8).Replace("\r\n", "\n").Split('\n'))
        {
            if (line == "" || line[0] == '#') continue;
            var f = line.Split('\t');
            if (f.Length == 3 && f[0] is "mkdir" or "move") o.Add(new MoveStep(f[0], f[1], f[2]));
        }
        return o;
    }

    /// <summary>The plan that undoes an interrupted organize: each journal step in reverse, only where the card shows it
    /// was done (a move whose destination is there and whose source is not; a folder it made).</summary>
    public static MovePlan Recovery(string root, IReadOnlyList<MoveStep> journal)
    {
        var plan = new MovePlan { SetName = "an interrupted organize" };
        for (int i = journal.Count - 1; i >= 0; i--)
        {
            var s = journal[i];
            bool at(string p) => File.Exists(H(root, p)) || Directory.Exists(H(root, p));
            if (s.Kind == "move" && at(s.To) && !at(s.From)) plan.Steps.Add(new MoveStep("move", s.To, s.From));
            else if (s.Kind == "mkdir" && Directory.Exists(H(root, s.To))) plan.Steps.Add(new MoveStep("rmdir", "", s.To));
        }
        return plan;
    }

    /// <summary>Runs a plan's steps; each done step pushes its undo onto `undo` (the caller runs them in reverse on a
    /// failure). A "rmdir" leaves a folder that is not empty where it is.</summary>
    public static void Execute(CardFs fs, MovePlan plan, List<Action> undo, Action<string>? progress, CancellationToken token,
                               ProgressMeter? meter = null)
    {
        foreach (var s in plan.Steps)
        {
            token.ThrowIfCancellationRequested();
            fs.Verify();
            switch (s.Kind)
            {
                case "mkdir":
                    if (Directory.Exists(fs.Host(s.To))) throw new IOException($"{s.To} already exists: nothing was moved");
                    fs.MkDir(s.To);
                    undo.Add(() => { fs.Verify(); if (!Directory.EnumerateFileSystemEntries(fs.Host(s.To)).Any()) Directory.Delete(fs.Host(s.To)); });
                    break;
                case "rmdir":
                    if (Directory.Exists(fs.Host(s.To)) && !Directory.EnumerateFileSystemEntries(fs.Host(s.To)).Any())
                    {
                        Directory.Delete(fs.Host(s.To));
                        undo.Add(() => { fs.Verify(); fs.MkDir(s.To); });
                    }
                    break;
                case "move":
                    fs.Move(s.From, s.To);
                    undo.Add(() => fs.Move(s.To, s.From));
                    progress?.Invoke($"MOVED: {s.From} -> {s.To}");
                    meter?.Done(s.To);
                    break;
            }
        }
    }
}
