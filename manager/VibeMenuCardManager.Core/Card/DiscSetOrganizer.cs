// Aether Card Manager, GPL-3.0-or-later.
// Puts a disc set's images into one folder, by renames only. A journal on the card lets the next save undo a cut-off one.
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

/// <summary>One step: "mkdir", "rmdir" (only an empty folder) or "move". Paths are card paths with no leading '/'.</summary>
public sealed record MoveStep(string Kind, string From, string To);

public sealed class MovePlan
{
    public string SetName = "";
    /// <summary>The set's folder after the moves; "" for a recovery.</summary>
    public string SetFolder = "";
    public List<MoveStep> Steps = [];
    public List<string> Errors = [];
    /// <summary>The new path of each image that the plan moves.</summary>
    public Dictionary<string, string> Images = new(StringComparer.Ordinal);
    /// <summary>Files to write before the journal, for the steps to move into place; deleted again when the save is
    /// undone.</summary>
    public List<(string Path, byte[] Data)> PreWrites = [];
    /// <summary>Compare size and md5 of every moved file before and after.</summary>
    public bool VerifyMd5;

    public bool Ok => Errors.Count == 0;
    public int Moves => Steps.Count(s => s.Kind == "move");

    /// <summary>A path as it is after the moves.</summary>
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

public static partial class DiscSetOrganizer
{
    public const string Journal = "aether/DISCSET.JNL";
    /// <summary>A journal line that moves nothing: it says that a new .cue is the same disc as an old one, so that a
    /// recovery can restore the old path. Its fields are separated by tabs.</summary>
    public const string CueKind = "cue";
    static readonly char[] Bad = ['<', '>', ':', '"', '/', '\\', '|', '?', '*'];

    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
    static string Name(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[(i + 1)..] : p;
    static string Join(string a, string b) => a == "" ? b : a + "/" + b;
    static string H(string root, string sd) => sd == "" ? root : Path.Combine(root, sd.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    static bool IsImage(string n) => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || n.EndsWith(".iso", StringComparison.OrdinalIgnoreCase);

    /// <summary>A folder name that FAT accepts: no forbidden characters, no dots or spaces at the end.</summary>
    public static string CleanFolderName(string name)
    {
        var s = new string([.. (name ?? "").Where(c => c >= ' ' && Array.IndexOf(Bad, c) < 0)]).Trim();
        return s.TrimEnd('.', ' ');
    }

    /// <summary>The images in a folder that count as games, by CardScanner's rule.</summary>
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

    /// <summary>An image with the files its .cue names in the same folder.</summary>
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

    /// <summary>True when a game has its folder to itself, by CardScanner's rule.</summary>
    public static bool OwnFolder(string root, string image)
    {
        string d = Dir(image);
        if (d == "" || Directory.EnumerateDirectories(H(root, d)).Any()) return false;
        var imgs = GameImages(new FsSource(root), root, d);
        return imgs.Count == 1 && Same(imgs[0], Name(image));
    }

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

    /// <summary>Each disc's folder in the set: "Disc N", and for an alternate "Disc N (x)", where x is what its name has
    /// and the first one's has not.</summary>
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

    /// <summary>Every file the moves carry along; Windows cannot rename a folder while a file in it is open.</summary>
    public static IEnumerable<string> HostFilesMoved(string root, MovePlan plan)
    {
        foreach (var s in plan.Steps.Where(s => s.Kind == "move"))
        {
            string h = H(root, s.From);
            if (Directory.Exists(h)) foreach (var f in Directory.EnumerateFiles(h, "*", SearchOption.AllDirectories)) yield return f;
            else if (File.Exists(h)) yield return h;     // a file that an earlier step brings is not there yet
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

    /// <summary>The steps in the card's journal; null when there is none.</summary>
    public static List<MoveStep>? ReadJournal(string root)
    {
        string h = H(root, Journal);
        if (!File.Exists(h)) return null;
        var o = new List<MoveStep>();
        foreach (var line in File.ReadAllText(h, Encoding.UTF8).Replace("\r\n", "\n").Split('\n'))
        {
            if (line == "" || line[0] == '#') continue;
            var f = line.Split('\t');
            if (f.Length == 3 && f[0] is "mkdir" or "move" or CueKind) o.Add(new MoveStep(f[0], f[1], f[2]));
        }
        return o;
    }

    /// <summary>The plan that undoes a cut-off save: the journal's steps backwards, but only those the card shows were
    /// done. Each is checked against the card as the earlier steps back leave it.</summary>
    public static MovePlan Recovery(string root, IReadOnlyList<MoveStep> journal)
    {
        var plan = new MovePlan { SetName = "an interrupted organize" };
        static bool Under(string p, string x) =>
            Same(p, x) || (p.Length > x.Length && p[x.Length] == '/' && p.StartsWith(x, StringComparison.OrdinalIgnoreCase));
        // is `p` there after the moves planned so far: follow them back to the card as it is now
        bool at(string p)
        {
            for (int k = plan.Steps.Count - 1; k >= 0; k--)
            {
                var m = plan.Steps[k];
                if (m.Kind != "move") continue;
                if (Under(p, m.To)) p = m.From + p[m.To.Length..];
                else if (Under(p, m.From)) return false;
            }
            return File.Exists(H(root, p)) || Directory.Exists(H(root, p));
        }
        for (int i = journal.Count - 1; i >= 0; i--)
        {
            var s = journal[i];
            if (s.Kind == "move" && at(s.To) && !at(s.From)) plan.Steps.Add(new MoveStep("move", s.To, s.From));
            else if (s.Kind == "mkdir" && Directory.Exists(H(root, s.To))) plan.Steps.Add(new MoveStep("rmdir", "", s.To));
            else if (s.Kind == CueKind)
            {   // the old .cue's path before all the steps in front of this line
                string p = s.From;
                for (int j = i - 1; j >= 0; j--)
                    if (journal[j] is { Kind: "move" } m && Under(p, m.To)) p = m.From + p[m.To.Length..];
                plan.Images[s.To] = p;
            }
        }
        return plan;
    }

    /// <summary>Runs a plan and puts each step's undo on `undo`, which the caller runs backwards on a failure. A folder
    /// that is not empty is not removed.</summary>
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
