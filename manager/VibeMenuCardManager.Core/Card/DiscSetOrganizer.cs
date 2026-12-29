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
    static string HostPath(string root, string cardPath) => cardPath == "" ? root : Path.Combine(root, cardPath.Replace('/', Path.DirectorySeparatorChar));
    static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    static bool IsImage(string n) => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || n.EndsWith(".iso", StringComparison.OrdinalIgnoreCase);

    /// <summary>A folder name that FAT accepts: no forbidden characters, no dots or spaces at the end.</summary>
    public static string CleanFolderName(string name)
    {
        var s = new string([.. (name ?? "").Where(c => c >= ' ' && Array.IndexOf(Bad, c) < 0)]).Trim();
        return s.TrimEnd('.', ' ');
    }

    /// <summary>The images in a folder that count as games, by CardScanner's rule.</summary>
    static List<string> GameImages(FsSource card, string root, string dir)
    {
        string folder = HostPath(root, dir);
        if (!Directory.Exists(folder)) return [];
        var images = Directory.EnumerateFiles(folder).Select(Path.GetFileName).OfType<string>().Where(IsImage).ToList();
        var consumed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var cue in images.Where(n => n.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
            foreach (var f in card.CueFiles(Join(dir, cue))) if (!Same(f, cue)) consumed.Add(f);
        return [.. images.Where(n => !consumed.Contains(n))];
    }

    /// <summary>An image with the files its .cue names in the same folder.</summary>
    public static List<string> FilesOf(string root, string image)
    {
        var files = new List<string> { Name(image) };
        if (!image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return files;
        string folder = HostPath(root, Dir(image));
        var names = Directory.Exists(folder) ? Directory.EnumerateFiles(folder).Select(Path.GetFileName).OfType<string>().ToList() : [];
        foreach (var f in new FsSource(root).CueFiles(image))
            if (names.FirstOrDefault(n => Same(n, f)) is string real && !files.Any(x => Same(x, real))) files.Add(real);
        return files;
    }

    /// <summary>True when a game has its folder to itself, by CardScanner's rule.</summary>
    public static bool OwnFolder(string root, string image)
    {
        string folder = Dir(image);
        if (folder == "" || Directory.EnumerateDirectories(HostPath(root, folder)).Any()) return false;
        var images = GameImages(new FsSource(root), root, folder);
        return images.Count == 1 && Same(images[0], Name(image));
    }

    static List<string> ImagesUnder(FsSource card, string root, string dir)
    {
        var images = GameImages(card, root, dir).Select(n => Join(dir, n)).ToList();
        foreach (var sub in Directory.EnumerateDirectories(HostPath(root, dir)))
            images.AddRange(ImagesUnder(card, root, Join(dir, Path.GetFileName(sub))));
        return images;
    }

    static string CommonFolder(IEnumerable<string> dirs)
    {
        string? common = null;
        foreach (var d in dirs)
        {
            if (common == null) { common = d; continue; }
            var commonParts = common.Split('/'); var parts = d.Split('/');
            int same = 0;
            while (same < commonParts.Length && same < parts.Length && commonParts[same] == parts[same]) same++;
            common = string.Join('/', commonParts.Take(same));
        }
        return common ?? "";
    }

    static List<string> Groups(string s)
    {
        var groups = new List<string>();
        for (int i = 0; i < s.Length; i++)
        {
            char close = s[i] == '(' ? ')' : s[i] == '[' ? ']' : '\0';
            if (close == '\0') continue;
            int end = s.IndexOf(close, i + 1);
            if (end < 0) break;
            groups.Add(s[(i + 1)..end].Trim());
            i = end;
        }
        return groups;
    }

    static string Stem(string root, string image) =>
        OwnFolder(root, image) ? Name(Dir(image)) : Path.GetFileNameWithoutExtension(Name(image));

    /// <summary>Each disc's folder in the set: "Disc N", and for an alternate "Disc N (x)", where x is what its name has
    /// and the first one's has not.</summary>
    public static Dictionary<DiscSetMember, string> DiscFolders(string root, DiscSetEdit set)
    {
        var folders = new Dictionary<DiscSetMember, string>();
        var used = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var sameDisc in set.Members.GroupBy(m => m.Disc).OrderBy(g => g.Key))
        {
            var lead = sameDisc.FirstOrDefault(m => !m.Alt) ?? sameDisc.First();
            string baseName = $"Disc {sameDisc.Key}";
            folders[lead] = baseName;
            used.Add(baseName);
            var leadGroups = Groups(Stem(root, lead.Path)).ToHashSet(StringComparer.OrdinalIgnoreCase);
            foreach (var m in sameDisc.Where(m => m != lead))
            {
                var extra = Groups(Stem(root, m.Path)).Where(g => g != "" && !leadGroups.Contains(g)).ToList();
                string label = CleanFolderName(extra.Count > 0 ? string.Join(", ", extra) : "alternate");
                if (label == "") label = "alternate";
                string folderName = $"{baseName} ({label})";
                for (int k = 2; !used.Add(folderName); k++) folderName = $"{baseName} ({label} {k})";
                folders[m] = folderName;
            }
        }
        return folders;
    }

    /// <summary>Every file the moves carry along; Windows cannot rename a folder while a file in it is open.</summary>
    public static IEnumerable<string> HostFilesMoved(string root, MovePlan plan)
    {
        foreach (var step in plan.Steps.Where(step => step.Kind == "move"))
        {
            string moved = HostPath(root, step.From);
            if (Directory.Exists(moved)) foreach (var f in Directory.EnumerateFiles(moved, "*", SearchOption.AllDirectories)) yield return f;
            else if (File.Exists(moved)) yield return moved;     // a file that an earlier step brings is not there yet
        }
    }

    public static string JournalText(IEnumerable<MovePlan> plans)
    {
        var text = new StringBuilder("# Aether Card Manager: a disc-set organize in progress. If this file is still here, the\n" +
                                   "# next Save changes in the Card Manager moves everything back.\n");
        foreach (var step in plans.SelectMany(p => p.Steps))
            text.Append(step.Kind).Append('\t').Append(step.From).Append('\t').Append(step.To).Append('\n');
        return text.ToString();
    }

    /// <summary>The steps in the card's journal; null when there is none.</summary>
    public static List<MoveStep>? ReadJournal(string root)
    {
        string file = HostPath(root, Journal);
        if (!File.Exists(file)) return null;
        var steps = new List<MoveStep>();
        foreach (var line in File.ReadAllText(file, Encoding.UTF8).Replace("\r\n", "\n").Split('\n'))
        {
            if (line == "" || line[0] == '#') continue;
            var fields = line.Split('\t');
            if (fields.Length == 3 && fields[0] is "mkdir" or "move" or CueKind) steps.Add(new MoveStep(fields[0], fields[1], fields[2]));
        }
        return steps;
    }

    /// <summary>The plan that undoes a cut-off save: the journal's steps backwards, but only those the card shows were
    /// done. Each is checked against the card as the earlier steps back leave it.</summary>
    public static MovePlan Recovery(string root, IReadOnlyList<MoveStep> journal)
    {
        var plan = new MovePlan { SetName = "an interrupted organize" };
        static bool Under(string p, string x) =>
            Same(p, x) || (p.Length > x.Length && p[x.Length] == '/' && p.StartsWith(x, StringComparison.OrdinalIgnoreCase));
        // is `p` there after the moves planned so far: follow them back to the card as it is now
        bool IsThere(string p)
        {
            for (int k = plan.Steps.Count - 1; k >= 0; k--)
            {
                var move = plan.Steps[k];
                if (move.Kind != "move") continue;
                if (Under(p, move.To)) p = move.From + p[move.To.Length..];
                else if (Under(p, move.From)) return false;
            }
            return File.Exists(HostPath(root, p)) || Directory.Exists(HostPath(root, p));
        }
        for (int i = journal.Count - 1; i >= 0; i--)
        {
            var step = journal[i];
            if (step.Kind == "move" && IsThere(step.To) && !IsThere(step.From)) plan.Steps.Add(new MoveStep("move", step.To, step.From));
            else if (step.Kind == "mkdir" && Directory.Exists(HostPath(root, step.To))) plan.Steps.Add(new MoveStep("rmdir", "", step.To));
            else if (step.Kind == CueKind)
            {   // the old .cue's path before all the steps in front of this line
                string p = step.From;
                for (int j = i - 1; j >= 0; j--)
                    if (journal[j] is { Kind: "move" } move && Under(p, move.To)) p = move.From + p[move.To.Length..];
                plan.Images[step.To] = p;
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
