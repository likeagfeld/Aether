// Aether Card Manager, GPL-3.0-or-later.
// DiscSetOrganizer: the plan of the moves that bring one disc set into one folder.
using System.Text;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public static partial class DiscSetOrganizer
{
    /// <summary>The moves that bring the set into one folder. A plan with Errors must not run; one without Steps has
    /// nothing to do. `taken` are the destinations of the same save's other plans.</summary>
    public static MovePlan Plan(string root, DiscSetEdit set, ISet<string>? taken = null) => new Planner(root, set, taken).Make();

    sealed class Planner(string root, DiscSetEdit set, ISet<string>? taken)
    {
        readonly MovePlan _plan = new() { SetName = set.Name };
        readonly FsSource _card = new(root);
        readonly string _folderName = CleanFolderName(set.FolderName);
        readonly List<DiscSetMember> _members = set.Members.Where(m => m.Disc is >= 1 and <= 9).ToList();
        /// <summary>Whether a member has its folder to itself.</summary>
        Dictionary<DiscSetMember, bool> _ownsFolder = [];
        readonly HashSet<string> _destinations = new(StringComparer.OrdinalIgnoreCase);
        readonly HashSet<string> _newFolders = new(StringComparer.OrdinalIgnoreCase);

        public MovePlan Make()
        {
            CheckSet();
            if (!_plan.Ok) return _plan;
            _ownsFolder = _members.ToDictionary(m => m, m => OwnFolder(root, m.Path));
            PlaceSetFolder();
            CheckSetFolder();
            if (!_plan.Ok) return _plan;
            var names = DiscFolders(root, set);
            foreach (var m in _members.OrderBy(m => m.Disc).ThenBy(m => m.Alt)) PlaceDisc(m, Join(_plan.SetFolder, names[m]));
            return _plan;
        }

        void CheckSet()
        {
            if (set.Split || _members.Count < 2) { _plan.Errors.Add("a disc set needs at least two images to organize"); return; }
            if (_folderName == "") { _plan.Errors.Add("the set's folder needs a name"); return; }
            foreach (var m in _members.Where(m => !File.Exists(HostPath(root, m.Path))))
                _plan.Errors.Add($"{m.Path} is not on the card");
        }

        /// <summary>Claims a path as a destination. False, with an error in the plan, when something is or will be there.</summary>
        bool Claim(string path)
        {
            if (_destinations.Contains(path) || taken?.Contains(path) == true) { _plan.Errors.Add($"two moves would land on {path}"); return false; }
            if (File.Exists(HostPath(root, path)) || Directory.Exists(HostPath(root, path))) { _plan.Errors.Add($"{path} already exists on the card (nothing is ever moved onto it)"); return false; }
            _destinations.Add(path);
            return true;
        }

        /// <summary>Gives the set the folder it already has, under its new name, or else a new one beside its discs.</summary>
        void PlaceSetFolder()
        {
            string common = CommonFolder(_members.Select(m => Dir(m.Path)));
            if (IsSetsOwnFolder(common))
            {
                string renamed = Join(Dir(common), _folderName);
                // only upper and lower case differ: leave it
                _plan.SetFolder = Same(common, renamed) ? common : renamed;
                if (!Same(common, renamed) && Claim(renamed)) _plan.Steps.Add(new MoveStep("move", common, renamed));
                return;
            }
            string parent = CommonFolder(_members.Select(m => Dir(_ownsFolder[m] ? Dir(m.Path) : m.Path)));
            _plan.SetFolder = Join(parent, _folderName);
            MakeFolder(_plan.SetFolder);
        }

        // It must also look like one (loose discs, the set's name, or "Disc N" folders), or a folder such as "Games" that
        // happens to hold nothing else would be renamed.
        bool IsSetsOwnFolder(string folder)
        {
            var memberPaths = _members.Select(m => m.Path).ToHashSet(StringComparer.OrdinalIgnoreCase);
            return folder != "" && ImagesUnder(_card, root, folder).All(memberPaths.Contains)
                   && _members.All(m => Dir(m.Path) == folder || Dir(Dir(m.Path)) == folder)
                   && (_members.Any(m => Dir(m.Path) == folder) || Same(Name(folder), _folderName)
                       || _members.All(m => Name(Dir(m.Path)).StartsWith("Disc ", StringComparison.OrdinalIgnoreCase)));
        }

        bool MakeFolder(string path)
        {
            if (!Claim(path)) return false;
            _plan.Steps.Add(new MoveStep("mkdir", "", path));
            _newFolders.Add(path);
            return true;
        }

        void CheckSetFolder()
        {
            string folder = _plan.SetFolder;
            if (LibraryIndex.IsHiddenName(_folderName, Dir(folder) == ""))
                _plan.Errors.Add($"\"{_folderName}\" is a name the card scan hides; pick another folder name");
            if (folder.Split('/').Length > CardScanner.MaxDepth)
                _plan.Errors.Add($"{folder} is more than {CardScanner.MaxDepth} folders deep, where the card scan stops");
        }

        void PlaceDisc(DiscSetMember disc, string discFolder)
        {
            string now = _plan.Remap(disc.Path);      // where the steps so far have put it
            if (Same(Dir(now), discFolder)) { _plan.Images[disc.Path] = now; return; }
            bool moved = _ownsFolder[disc] && !Same(Dir(now), _plan.SetFolder)
                ? MoveWholeFolder(Dir(now), discFolder)
                : MoveFiles(disc, Dir(now), discFolder);
            if (!moved) return;
            string after = _plan.Remap(disc.Path);
            if (Encoding.UTF8.GetByteCount(after) > 255) _plan.Errors.Add($"{after} would be longer than the 255 bytes a card path can have");
            _plan.Images[disc.Path] = after;
        }

        bool MoveWholeFolder(string from, string to)
        {
            if (!Claim(to)) return false;
            _plan.Steps.Add(new MoveStep("move", from, to));
            return true;
        }

        bool MoveFiles(DiscSetMember disc, string from, string to)
        {
            if (!_newFolders.Contains(to) && !MakeFolder(to)) return false;
            var files = FilesOf(root, disc.Path);
            if (disc.Path.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && files.Count - 1 < _card.CueFiles(disc.Path).Distinct(StringComparer.OrdinalIgnoreCase).Count())
            {
                _plan.Errors.Add($"{disc.Path} names a track file that is not beside it; move that disc into a folder of its own first");
                return false;
            }
            foreach (var f in files)
                if (Claim(Join(to, f))) _plan.Steps.Add(new MoveStep("move", Join(from, f), Join(to, f)));
            return true;
        }
    }
}
