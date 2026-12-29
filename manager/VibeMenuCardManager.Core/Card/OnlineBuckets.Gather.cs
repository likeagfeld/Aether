// Aether Card Manager, GPL-3.0-or-later.
// OnlineBuckets: the online discs that lie elsewhere on the card, and where each would go.
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineBuckets
{
    /// <summary>A disc as Gather takes it.</summary>
    public sealed record Disc(string Path, OnlineKind Kind, SystemId? Sid);

    /// <summary>The online discs outside their folder and every disc in the player's own "!_NET..." folders, each with its
    /// place. A folder whose discs all go to one place moves whole; a mixed one is split. A move that cannot work is set to
    /// Leave.</summary>
    public static List<GatherItem> Gather(string root, IReadOnlyList<Disc> discs) =>
        new Gatherer(root, discs.Where(d => BucketOf(d.Path) == OnlineKind.None).ToList()).Run();

    static bool IsSubName(string n) => Same(n, Japan) || Same(n, Usa) || Same(n, Homebrew);

    sealed class Gatherer(string root, List<Disc> discs)
    {
        readonly List<GatherItem> _items = [];
        readonly HashSet<string> _taken = new(StringComparer.OrdinalIgnoreCase);

        public List<GatherItem> Run()
        {
            var topFolders = discs.Where(d => d.Path.Contains('/')).Select(d => d.Path.Split('/')[0]);
            foreach (var folder in topFolders.Distinct(StringComparer.Ordinal).Order(StringComparer.OrdinalIgnoreCase)) AddFolder(folder);
            foreach (var disc in discs.Where(d => !d.Path.Contains('/'))) AddImage(disc);
            return _items;
        }

        /// <summary>Where a disc goes; null when it is not one for the online folders.</summary>
        static BucketTarget? TargetOf(Disc d)
        {
            if (d.Kind != OnlineKind.None) return TargetFor(d.Kind, d.Sid);
            return d.Path.Contains('/') && IsUserNetFolder(d.Path.Split('/')[0]) ? Region(d.Sid) : null;
        }

        void AddFolder(string folder)
        {
            var inside = discs.Where(d => d.Path.StartsWith(folder + "/", StringComparison.Ordinal)).ToList();
            var targets = inside.Select(TargetOf).ToList();
            if (inside.Count == 0 || targets.All(t => t == null)) return;
            // never "USA/USA": a folder named after a region folder, or holding one, is split
            bool regionInside = inside.Any(d => d.Path[folder.Length..].Split('/').SkipLast(1).Any(IsSubName));
            bool whole = targets.All(t => t != null) && targets.Distinct().Count() == 1 && !regionInside
                         && !IsSubName(CleanName(Name(folder)));
            if (whole)
            {
                string parent = FolderOf(targets[0]!.Value)!;
                AddItem(new BucketMove(folder, Join(parent, FreeName(root, parent, CleanName(Name(folder)), _taken)), true), targets[0]!.Value, inside.Count, Why(inside));
                return;
            }
            var subfolders = inside.Select(d => d.Path[(folder.Length + 1)..]).Where(r => r.Contains('/'))
                                   .Select(r => Join(folder, r.Split('/')[0])).Distinct(StringComparer.Ordinal).Order(StringComparer.OrdinalIgnoreCase);
            foreach (var sub in subfolders) AddFolder(sub);
            foreach (var disc in inside.Where(d => Dir(d.Path) == folder)) AddImage(disc);
        }

        void AddImage(Disc disc)
        {
            if (TargetOf(disc) is not BucketTarget target) return;
            string parent = FolderOf(target)!;
            var move = MoveFor(disc.Path, false, parent);
            AddItem(move with { To = Join(parent, FreeName(root, parent, Name(move.To), _taken)) }, target, 1, Why([disc]));
        }

        void AddItem(BucketMove move, BucketTarget target, int discCount, string why)
        {
            var check = Plan(root, [move]);
            _taken.Add(move.To);
            _items.Add(new GatherItem(move.From, move.Folder, Name(move.To), check.Ok ? target : BucketTarget.Leave, discCount,
                                      check.Ok ? why : why + "; can't move: " + string.Join("; ", check.Errors)));
        }

        static string Why(List<Disc> group)
        {
            if (group.Any(d => d.Kind == OnlineKind.AetherOnline)) return "Aether Online disc (its online front end has the Aether payload)";
            if (group.All(d => d.Kind == OnlineKind.Classic)) return "a classic online front end on the disc";
            return group.Any(d => IsRetailCode(d.Sid?.Product)) ? "in your NetLink folder; region from its header" : "in your NetLink folder; no retail product code (homebrew)";
        }
    }
}
