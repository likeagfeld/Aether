// Aether Card Manager, GPL-3.0-or-later.
// OnlineBuckets: the moves into the online folders, checked and as steps, and the renames of their old names.
using System.Text;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineBuckets
{
    /// <summary>The move that brings a game into `folder`: its own folder whole, else its files into a new folder named
    /// after the image or `name`.</summary>
    public static BucketMove MoveFor(string imagePath, bool ownFolder, string folder, string? name = null)
    {
        if (ownFolder && Dir(imagePath) != "")
            return new BucketMove(Dir(imagePath), Join(folder, name ?? Name(Dir(imagePath))), true);
        string stem = DiscSetOrganizer.CleanFolderName(Path.GetFileNameWithoutExtension(Name(imagePath)));
        return new BucketMove(imagePath, Join(folder, name ?? (stem == "" ? "Game" : stem)), false);
    }

    /// <summary>`name`, or "name (2)" and so on when the card or `taken` has it already.</summary>
    public static string FreeName(string root, string parent, string name, ISet<string> taken)
    {
        string free = name;
        for (int n = 2; taken.Contains(Join(parent, free)) || File.Exists(HostPath(root, Join(parent, free))) || Directory.Exists(HostPath(root, Join(parent, free))); n++)
            free = $"{name} ({n})";
        return free;
    }

    /// <summary>The steps for the staged moves, checked against the card and against the scan's limits. Nothing lands on an
    /// existing name. `taken` are the destinations of the same save's other plans.</summary>
    public static MovePlan Plan(string root, IReadOnlyList<BucketMove> moves, ISet<string>? taken = null)
    {
        var planner = new Planner(root, taken);
        foreach (var move in moves) planner.Add(move);
        return planner.Plan;
    }

    sealed class Planner(string root, ISet<string>? taken)
    {
        public MovePlan Plan { get; } = new() { SetName = "the online buckets" };
        readonly HashSet<string> _newFolders = new(StringComparer.OrdinalIgnoreCase);
        readonly HashSet<string> _destinations = new(StringComparer.OrdinalIgnoreCase);
        readonly FsSource _card = new(root);

        public void Add(BucketMove move)
        {
            string from = Plan.Remap(move.From);
            if (WhyNot(move, from) is string why) { Plan.Errors.Add(why); return; }
            MakeFolders(Dir(move.To));
            if (move.Folder ? MoveFolder(move, from) : MoveImage(move, from)) Plan.Images[move.From] = Plan.Remap(move.From);
        }

        string? WhyNot(BucketMove move, string from)
        {
            if (!Exists(from)) return $"{move.From} is not on the card";
            if (move.Folder && (Same(move.To, from) || move.To.StartsWith(from + "/", StringComparison.OrdinalIgnoreCase))) return $"{move.From} cannot move into itself";
            if (move.To.Split('/').Length > CardScanner.MaxDepth) return $"{move.To} is more than {CardScanner.MaxDepth} folders deep, where the card scan stops";
            if (Formats.LibraryIndex.IsHiddenName(Name(move.To), Dir(move.To) == "")) return $"\"{Name(move.To)}\" is a name the card scan hides";
            return null;
        }

        bool Exists(string path) => File.Exists(HostPath(root, path)) || Directory.Exists(HostPath(root, path));

        void MakeFolders(string path)
        {
            if (path == "" || _newFolders.Contains(path) || Directory.Exists(HostPath(root, path))) return;
            MakeFolders(Dir(path));
            if (File.Exists(HostPath(root, path))) { Plan.Errors.Add($"{path} is a file on the card, not a folder"); return; }
            Plan.Steps.Add(new MoveStep("mkdir", "", path));
            _newFolders.Add(path);
        }

        /// <summary>Claims a path as a destination. False, with an error in the plan, when something is or will be there.</summary>
        bool Claim(string path)
        {
            if (_destinations.Contains(path) || taken?.Contains(path) == true) { Plan.Errors.Add($"two moves would land on {path}"); return false; }
            if (Exists(path)) { Plan.Errors.Add($"{path} already exists on the card (nothing is ever moved onto it)"); return false; }
            _destinations.Add(path);
            return true;
        }

        bool MoveFolder(BucketMove move, string from)
        {
            if (!Claim(move.To)) return false;
            string host = HostPath(root, from);
            var files = Directory.Exists(host)
                ? Directory.EnumerateFiles(host, "*", SearchOption.AllDirectories).Select(f => Path.GetRelativePath(host, f)).ToList() : [];
            int deepest = files.Select(f => f.Split(Path.DirectorySeparatorChar).Length).DefaultIfEmpty(0).Max();
            if (move.To.Split('/').Length + deepest - 1 > CardScanner.MaxDepth)
                Plan.Errors.Add($"{move.From} has folders inside it that would end up more than {CardScanner.MaxDepth} deep in {move.To}");
            if (files.Select(f => Join(move.To, f.Replace(Path.DirectorySeparatorChar, '/'))).FirstOrDefault(TooLong) is string after)
                Plan.Errors.Add($"{after} would be longer than the 255 bytes a card path can have");
            Plan.Steps.Add(new MoveStep("move", from, move.To));
            return true;
        }

        bool MoveImage(BucketMove move, string from)
        {
            var files = DiscSetOrganizer.FilesOf(root, from);
            if (from.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && files.Count - 1 < _card.CueFiles(from).Distinct(StringComparer.OrdinalIgnoreCase).Count())
            {
                Plan.Errors.Add($"{move.From} names a track file that is not beside it");
                return false;
            }
            if (!_newFolders.Contains(move.To))
            {
                if (!Claim(move.To)) return false;
                Plan.Steps.Add(new MoveStep("mkdir", "", move.To));
                _newFolders.Add(move.To);
            }
            foreach (var f in files)
            {
                string to = Join(move.To, f);
                if (TooLong(to)) Plan.Errors.Add($"{to} would be longer than the 255 bytes a card path can have");
                if (Claim(to)) Plan.Steps.Add(new MoveStep("move", Join(Dir(from), f), to));
            }
            return true;
        }

        static bool TooLong(string path) => Encoding.UTF8.GetByteCount(path) > 255;
    }

    /// <summary>Renames the old Classic Online folder: whole when the new one is not there yet, else game by game into it.
    /// Empty when there is no old folder.</summary>
    public static List<BucketMove> ClassicRename(string root)
    {
        string old = HostPath(root, OldClassicFolder);
        if (!Directory.Exists(old)) return [];
        bool homebrew = Directory.Exists(HostPath(root, OldHomebrewFolder));   // MigrationMoves asks the player about these
        if (!homebrew && !Directory.Exists(HostPath(root, ClassicFolder)) && !File.Exists(HostPath(root, ClassicFolder)))
            return [new BucketMove(OldClassicFolder, ClassicFolder, true)];
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var moves = new List<BucketMove>();
        foreach (var sub in Directory.EnumerateDirectories(old).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
        {
            if (Same(sub, Homebrew)) continue;
            if (!Directory.Exists(HostPath(root, ClassicFolder + "/" + sub)))
            {
                moves.Add(new BucketMove(OldClassicFolder + "/" + sub, ClassicFolder + "/" + sub, true));
                continue;
            }
            foreach (var d in Directory.EnumerateDirectories(Path.Combine(old, sub)).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
            {
                string into = ClassicFolder + "/" + sub, to = into + "/" + FreeName(root, into, d, taken);
                taken.Add(to);
                moves.Add(new BucketMove(OldClassicFolder + "/" + sub + "/" + d, to, true));
            }
        }
        return moves;
    }

    /// <summary>Moves the old homebrew folder into Online Homebrew, once the player agreed: whole when that is not there
    /// yet, else game by game.</summary>
    public static List<BucketMove> MigrationMoves(string root)
    {
        string old = HostPath(root, OldHomebrewFolder);
        if (!Directory.Exists(old)) return [];
        if (!Directory.Exists(HostPath(root, HomebrewFolder)) && !File.Exists(HostPath(root, HomebrewFolder)))
            return [new BucketMove(OldHomebrewFolder, HomebrewFolder, true)];
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var moves = new List<BucketMove>();
        foreach (var d in Directory.EnumerateDirectories(old).Select(Path.GetFileName).OfType<string>().Order(StringComparer.OrdinalIgnoreCase))
        {
            string to = HomebrewFolder + "/" + FreeName(root, HomebrewFolder, d, taken);
            taken.Add(to);
            moves.Add(new BucketMove(OldHomebrewFolder + "/" + d, to, true));
        }
        foreach (var f in Directory.EnumerateFiles(old).Select(Path.GetFileName).OfType<string>()
                                   .Where(IsImageFile))
        {
            var move = MoveFor(OldHomebrewFolder + "/" + f, false, HomebrewFolder);
            string to = HomebrewFolder + "/" + FreeName(root, HomebrewFolder, move.To[(HomebrewFolder.Length + 1)..], taken);
            taken.Add(to);
            moves.Add(move with { To = to });
        }
        return moves;
    }
}
