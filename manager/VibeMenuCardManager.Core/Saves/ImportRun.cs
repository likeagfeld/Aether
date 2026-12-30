// Aether Card Manager, GPL-3.0-or-later. The tables are menu/launcher/pgsimp.h's (BSD-3-Clause): the console's sizes decide what
// is left out, and the import here leaves out the same.
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Saves;

/// <summary>What one import knows while it runs.</summary>
sealed class ImportRun(CardFs card, Action<string>? say, CancellationToken cancel)
{
    public CardFs Card { get; } = card;
    public ImportResult Result { get; } = new();
    public SkippedSaves Skipped { get; } = new();
    public bool ReversePrefer { get; init; }              // tests only
    public IReadOnlySet<string>? Picked { get; init; }

    public FolderList Kai { get; } = new(384);
    public FolderList Rings { get; } = new(192);
    public RingsSlotList RingsSlots { get; } = new();
    public FolderList Own { get; } = new(256);

    public bool IsPicked(string game) => Picked == null || Picked.Contains(game);

    public void Say(string line) => say?.Invoke(line);

    /// <summary>Called between files, never inside one.</summary>
    public void StopIfCancelled()
    {
        if (cancel.IsCancellationRequested) throw new ImportCancelledException(Result);
    }

    public void Skip(string why, string path, int count = 1)
    {
        if (count == 0) return;
        Result.Skipped += count;
        Skipped.Add(why, path, count);
    }
}

/// <summary>A folder with saves to import, Kai's or Rings'.</summary>
sealed record ImportSource(string Path, bool Kai);

sealed class FolderList(int cap)
{
    public const int NameBytes = 24;                  // with the console's NUL

    public int Cap { get; } = cap;
    public List<string> Names { get; } = [];
    public int Over;                                  // folders that did not fit

    public void Add(CardFs.Entry e)
    {
        if (!e.IsDir) return;
        if (e.NameBytes >= NameBytes || Names.Count >= Cap) Over++;
        else Names.Add(e.Name);
    }
}

/// <summary>The game folders in Rings' slots 1 to 19.</summary>
sealed class RingsSlotList
{
    const int Cap = 192;
    public List<(int Slot, string Folder)> Names { get; } = [];

    public bool Add(int slot, string folder)
    {
        if (Names.Count >= Cap || Encoding.UTF8.GetByteCount(folder) > FolderList.NameBytes - 2) return false;
        Names.Add((slot, folder));
        return true;
    }
}

/// <summary>IMPORT.TXT's lines about what was left out, as long as the console's 4,096 bytes last.</summary>
sealed class SkippedSaves
{
    const int Cap = 4096;
    readonly List<byte> lines = [];
    int notNamed;

    public void Add(string why, string path, int count)
    {
        if (lines.Count + Encoding.UTF8.GetByteCount(why) + Encoding.UTF8.GetByteCount(path) + 24 >= Cap) { notNamed += count; return; }
        string times = count != 1 ? " x" + count.ToString(CultureInfo.InvariantCulture) : "";
        lines.AddRange(Encoding.UTF8.GetBytes($"skipped {why} {path}{times}\n"));
    }

    public byte[] ImportTxt(ImportResult result)
    {
        var text = new List<byte>(Encoding.ASCII.GetBytes(result.ImportTxtLine()));
        text.AddRange(lines);
        if (notNamed > 0) text.AddRange(Encoding.ASCII.GetBytes("skipped-more " + notNamed.ToString(CultureInfo.InvariantCulture) + "\n"));
        return [.. text];
    }
}
