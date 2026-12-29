// Aether Card Manager, GPL-3.0-or-later.
// Renames several games at once from their database title, disc title, folder or file name; staged like a single rename.
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public enum RenameSource { DbTitle, DiscHeader, FolderName, FileName }

public static class BatchRename
{
    /// <summary>What a source says for a game; "" when it says nothing.</summary>
    public static string SourceText(GameRow row, RenameSource source, IReadOnlyDictionary<string, GameRecord> db) => source switch
    {
        RenameSource.DbTitle => row.Key != "" && db.TryGetValue(row.Key, out var r) ? r.TitleEn : "",
        RenameSource.DiscHeader => row.Sid is { Title: var t } ? t.Trim() : "",
        RenameSource.FolderName => row.Folder == "" ? "" : row.Folder[(row.Folder.LastIndexOf('/') + 1)..],
        RenameSource.FileName => System.IO.Path.GetFileNameWithoutExtension(row.FileName),
        _ => "",
    };

    /// <summary>Makes each word's first letter a capital and the rest small.</summary>
    public static string TitleCase(string s) =>
        s == "" ? s : System.Globalization.CultureInfo.InvariantCulture.TextInfo.ToTitleCase(s.ToLowerInvariant());

    public sealed record Preview(GameRow Row, string OldTitle, string NewTitle)
    {
        /// <summary>True when there is nothing to stage: no text, or the title staged already.</summary>
        public bool NoOp => NewTitle == "" || NewTitle == Row.TitleOverride;
    }

    /// <summary>The titles Apply would stage, for the player to confirm.</summary>
    public static List<Preview> Compute(IEnumerable<GameRow> rows, RenameSource source, bool titleCase, IReadOnlyDictionary<string, GameRecord> db) =>
        rows.Select(r =>
        {
            string old = r.TitleOverride != "" ? r.TitleOverride : r.DisplayTitle(db);
            string nw = SourceText(r, source, db);
            if (titleCase) nw = TitleCase(nw);
            return new Preview(r, old, nw);
        }).ToList();

    /// <summary>Stages the changed titles and returns how many there were.</summary>
    public static int Apply(IEnumerable<Preview> previews)
    {
        int n = 0;
        foreach (var p in previews)
        {
            if (p.NoOp) continue;
            p.Row.TitleOverride = p.NewTitle;
            n++;
        }
        return n;
    }
}
