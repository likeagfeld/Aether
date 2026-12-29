// Aether Card Manager, GPL-3.0-or-later.
// The list of the card's games as DISCLIST.TXT and DISCLIST.XLSX; goes to a folder on this PC, never onto the card.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public sealed record DiscListRow(string Title, string Code, string Region, string Disc, string Folder, bool Cover, string Loader);

public static class DiscListReport
{
    public static readonly string[] Header = ["Title", "Code", "Region", "Disc", "Folder", "Cover", "Loader"];

    /// <summary>Every game that is not staged for removal, by folder, then title.</summary>
    public static List<DiscListRow> BuildRows(CardLoad load)
    {
        var db = load.Db.Records.ToDictionary(r => r.Key);
        return load.Rows.Where(r => !r.Removed)
            .OrderBy(r => r.Folder, StringComparer.Ordinal).ThenBy(r => r.DisplayTitle(db, load.UserEdits), StringComparer.OrdinalIgnoreCase)
            .Select(r => new DiscListRow(r.DisplayTitle(db, load.UserEdits), r.Code, r.RegionText, r.DiscText,
                                         r.Folder == "" ? "(root)" : r.Folder, r.HasArt || r.PendingCover != null,
                                         r.Loader == "auto" ? "Auto" : r.Loader.ToUpperInvariant()))
            .ToList();
    }

    static IEnumerable<string> Cells(DiscListRow r) => [r.Title, r.Code, r.Region, r.Disc, r.Folder, r.Cover ? "yes" : "no", r.Loader];

    /// <summary>One game a line, separated by tabs.</summary>
    public static string WriteTxt(IReadOnlyList<DiscListRow> rows)
    {
        var sb = new System.Text.StringBuilder();
        sb.Append(string.Join('\t', Header)).Append("\r\n");
        foreach (var r in rows) sb.Append(string.Join('\t', Cells(r))).Append("\r\n");
        return sb.ToString();
    }

    public static byte[] WriteXlsx(IReadOnlyList<DiscListRow> rows) =>
        MiniXlsx.Write(Header, rows.Select(r => Cells(r).ToList()));
}
