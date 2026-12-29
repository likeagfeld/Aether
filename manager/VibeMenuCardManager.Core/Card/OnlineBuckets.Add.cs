// Aether Card Manager, GPL-3.0-or-later.
// OnlineBuckets: images on this PC, staged to be copied into the online folders.
using System.Text;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineBuckets
{
    /// <summary>The files a staged copy takes: the image and what its .cue names beside it; `missing` collects those not
    /// there.</summary>
    public static List<string> AddFiles(string source, List<string>? missing = null)
    {
        var files = new List<string> { source };
        if (!source.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return files;
        string dir = Path.GetDirectoryName(source)!;
        string text;
        try { text = File.ReadAllText(source, Encoding.Latin1); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return files; }
        foreach (var f in SystemIdReader.CueFiles(text).Distinct(StringComparer.OrdinalIgnoreCase))
        {
            string file = Path.Combine(dir, f);
            if (!File.Exists(file)) missing?.Add(f);
            else if (!files.Contains(file, StringComparer.OrdinalIgnoreCase)) files.Add(file);
        }
        return files;
    }

    /// <summary>Makes a staged copy of an image on this PC; `target` null means where its header puts it. Null, with `why`,
    /// when it cannot be added.</summary>
    public static PendingAdd? MakeAdd(string root, string source, BucketTarget? target, ISet<string> taken, out string? why)
    {
        why = null;
        if (!IsImageFile(source)) { why = $"{Path.GetFileName(source)}: only .cue and .iso images go on the card"; return null; }
        var missing = new List<string>();
        var files = AddFiles(source, missing);
        if (missing.Count > 0) { why = $"{Path.GetFileName(source)}: {string.Join(", ", missing)} not found beside it"; return null; }
        var kind = Detect(source);
        SystemId? header = null;
        try { header = SystemIdReader.ReadImage(source); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        string parent = FolderOf(target ?? TargetFor(kind, header)) ?? FolderOf(TargetFor(kind, header))!;
        string clean = DiscSetOrganizer.CleanFolderName(OwnFolderOnPc(source) ?? Path.GetFileNameWithoutExtension(source));
        string to = Join(parent, FreeName(root, parent, clean == "" ? "Game" : clean, taken));
        taken.Add(to);
        return new PendingAdd(source, to, Path.GetFileNameWithoutExtension(source), kind, files.Sum(f => new FileInfo(f).Length));
    }

    static bool IsImageFile(string file) => file.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) || file.EndsWith(".iso", StringComparison.OrdinalIgnoreCase);

    /// <summary>The name of the image's folder when it holds no other image; else null.</summary>
    static string? OwnFolderOnPc(string source)
    {
        string dir = Path.GetDirectoryName(source) ?? "";
        return Path.GetFileName(dir) is { Length: > 0 } name && Directory.EnumerateFiles(dir).Count(IsImageFile) == 1 ? name : null;
    }
}
