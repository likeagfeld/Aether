// Aether Card Manager, GPL-3.0-or-later.
// The renames that finish an install: the old files aside, the new ones into place.
namespace VibeMenuCardManager.Core.Install;

/// <param name="Label">Its path on the card, for the progress.</param>
sealed record NewFile(string Label, string Final, string Source)
{
    /// <summary>The other name under which it is copied to the card first.</summary>
    public string Copy => Final + Installer.StageSuffix;
}

/// <summary>Only the plan: it renames nothing itself, and keeps account of what exists after each step.</summary>
sealed class RenamePlan
{
    public List<(string From, string To)> Renames { get; } = [];
    public List<string> Backups { get; } = [];
    /// <summary>The old files, to be deleted once every rename is done.</summary>
    public List<string> SetAside { get; } = [];
    /// <summary>The backup put back as /autoboot.iso, or null.</summary>
    public string? Restored { get; private set; }

    readonly string _target;
    readonly Dictionary<string, bool> _willExist = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _takenNames = new(StringComparer.OrdinalIgnoreCase);

    public RenamePlan(string target, string stamp, List<NewFile> files, Card.MenuMode mode, bool restoreOtherMenu, string neverSetAside)
    {
        _target = target;
        string? otherMenu = mode == Card.MenuMode.OtherMenu && restoreOtherMenu ? Card.MenuImage.OtherMenuBackup(target) : null;
        BackUpAutoboot(stamp, mode);
        if (mode == Card.MenuMode.Main) SetAsideAlternativeImage();
        foreach (var file in files)
        {
            if (file.Final != neverSetAside && Exists(file.Final)) PutAside(file.Final);
            Add(file.Copy, file.Final);
        }
        if (otherMenu != null) Restore(otherMenu);
    }

    // Only Aether's own /autoboot.iso, or in Main any /autoboot.iso, is ever set aside: other files with similar names
    // belong to other menus.
    void BackUpAutoboot(string stamp, Card.MenuMode mode)
    {
        foreach (var path in Directory.EnumerateFiles(_target).OrderBy(Path.GetFileName, StringComparer.OrdinalIgnoreCase))
        {
            if (!string.Equals(Path.GetFileName(path), "autoboot.iso", StringComparison.OrdinalIgnoreCase)) continue;
            if (mode != Card.MenuMode.Main && !Card.MenuImage.IsAether(path)) continue;
            string backup = FreeName(path + ".bak-" + stamp);
            Add(path, backup);
            Backups.Add(Path.GetFileName(backup));
        }
    }

    // Main: /aether/Aether.iso must go, as the launcher would start it first
    void SetAsideAlternativeImage()
    {
        string image = Path.Combine(_target, Card.MenuImage.Alt.Replace('/', Path.DirectorySeparatorChar));
        if (File.Exists(image)) PutAside(image);
    }

    void PutAside(string path)
    {
        string aside = FreeName(path + Installer.HoldSuffix);
        Add(path, aside);
        SetAside.Add(aside);
    }

    void Restore(string backup)
    {
        string autoboot = Path.Combine(_target, "autoboot.iso");
        if (Exists(autoboot)) return;
        Add(Path.Combine(_target, backup), autoboot);
        Restored = backup;
    }

    void Add(string from, string to)
    {
        Renames.Add((from, to));
        _willExist[from] = false;
        _willExist[to] = true;
    }

    bool Exists(string path) => _willExist.TryGetValue(path, out var exists) ? exists : File.Exists(path) || Directory.Exists(path);

    string FreeName(string path)
    {
        string free = path;
        for (int n = 1; File.Exists(free) || Directory.Exists(free) || _takenNames.Contains(Path.GetFileName(free)); n++)
            free = path + "." + n.ToString(System.Globalization.CultureInfo.InvariantCulture);
        _takenNames.Add(Path.GetFileName(free));
        return free;
    }
}
