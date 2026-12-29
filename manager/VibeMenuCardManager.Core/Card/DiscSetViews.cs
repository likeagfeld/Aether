// Aether Card Manager, GPL-3.0-or-later.
// The disc sets as the window shows them, exactly as the next save writes them, with their warnings. A warning never blocks.
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public sealed record SetSlot(GameRow Row, int Disc, bool Alt);

public sealed class SetView
{
    public string Name = "";
    public List<SetSlot> Slots = [];
    /// <summary>The player's own set; null for one found from the discs' headers.</summary>
    public DiscSetEdit? Edit;
    public bool Organized;
    public List<string> Warnings = [];

    public int Total => Slots.Max(s => s.Disc);
    public bool HasAlternates => Slots.GroupBy(s => s.Disc).Any(g => g.Count() > 1);
    /// <summary>True for a detected set that is not in one folder, has two versions of a disc, or has a warning.</summary>
    public bool NeedsReview => Edit == null && (!Organized || HasAlternates || Warnings.Count > 0) || Edit != null && Warnings.Count > 0;
    public string Status => Warnings.Count > 0 || Edit == null && HasAlternates ? "Needs review" : Organized ? "Ready to swap" : "Not organized";
    /// <summary>"OK", or "Review: " with the first reason.</summary>
    public string ListStatus => DiscSetViews.ReviewReasons(this) is [var first, ..] ? "Review: " + first : NeedsReview ? "Review" : "OK";

    public DiscSetEdit ToEdit() => new() { Name = Name, Members = [.. Slots.Select(s => new DiscSetMember(s.Row.Path, s.Disc, s.Alt))] };
}

public static partial class DiscSetViews
{
    static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";

    public static List<(string Path, string Product, int Disc, int Total)> Items(IReadOnlyList<GameRow> rows) =>
        [.. rows.Select(r => (r.Path, r.Sid?.Product ?? "", r.Disc, r.DiscTotal))];

    public static List<SetView> All(CardLoad load)
    {
        var rows = load.Rows.Where(r => !r.Removed).ToList();
        var o = new List<SetView>();
        foreach (var r in DiscSets.Resolve(Items(rows), load.DiscSets))
        {
            var slots = r.Members.Select(m => new SetSlot(rows[m.Index], m.Disc, m.Alt))
                                 .OrderBy(s => s.Disc).ThenBy(s => s.Alt).ThenBy(s => s.Row.Path, StringComparer.Ordinal).ToList();
            var lead = slots.First(s => !s.Alt);
            var v = new SetView { Name = r.Edit?.Name is { Length: > 0 } n ? n : DefaultName(lead.Row), Slots = slots, Edit = r.Edit };
            v.Organized = IsOrganized(rows, slots.Select(s => s.Row.Path).ToList());
            v.Warnings = Warnings(slots, user: r.Edit != null);
            o.Add(v);
        }
        return o;
    }

    public static SetView? Of(IEnumerable<SetView> sets, GameRow row) => sets.FirstOrDefault(s => s.Slots.Any(x => x.Row == row));

    [GeneratedRegex(@"\s*[\(\[]\s*(disc|disk|cd)\s*([0-9]{1,2}|[ivx]{1,4})(\s*(of|/)\s*[0-9]{1,2})?\s*[\)\]]", RegexOptions.IgnoreCase)]
    private static partial Regex Bracketed();
    [GeneratedRegex(@"[\s_-]*\b(disc|disk|cd)\s*([0-9]{1,2}|[ivx]{1,4})\b", RegexOptions.IgnoreCase)]
    private static partial Regex Bare();
    [GeneratedRegex(@"_[0-9]{1,2}$")]
    private static partial Regex Underscore();

    /// <summary>The set's name: its first disc's folder or file name without the disc number, so "Policenauts (Disc 1)
    /// (English v1.01)" gives "Policenauts (English v1.01)".</summary>
    public static string DefaultName(GameRow lead)
    {
        string s = lead.OwnFolder && lead.Folder != "" ? lead.Folder[(lead.Folder.LastIndexOf('/') + 1)..] : Path.GetFileNameWithoutExtension(lead.FileName);
        string t = Underscore().Replace(Bare().Replace(Bracketed().Replace(s, ""), ""), "");
        t = string.Join(' ', t.Split(' ', StringSplitOptions.RemoveEmptyEntries)).Trim(' ', '-', '_');
        return t != "" ? t : s;
    }

    /// <summary>True when the set's images share a folder with no other game in it, each loose or one folder down.</summary>
    public static bool IsOrganized(IReadOnlyList<GameRow> rows, IReadOnlyList<string> members)
    {
        string? c = null;
        foreach (var d in members.Select(Dir))
        {
            if (c == null) { c = d; continue; }
            var a = c.Split('/'); var b = d.Split('/');
            int n = 0;
            while (n < a.Length && n < b.Length && a[n] == b[n]) n++;
            c = string.Join('/', a.Take(n));
        }
        if (string.IsNullOrEmpty(c)) return false;
        var set = members.ToHashSet(StringComparer.Ordinal);
        return members.All(p => Dir(p) == c || Dir(Dir(p)) == c)
            && !rows.Any(r => !r.Removed && !set.Contains(r.Path) && (r.Path.StartsWith(c + "/", StringComparison.Ordinal)));
    }

    /// <summary>What a disc's header says about its slot. A header without a disc number is no mismatch.</summary>
    public static (string Text, bool Ok) HeaderCheck(GameRow row, int disc)
    {
        if (row.Sid == null) return ("No readable header", false);
        if (row.DiscTotal <= 1) return ("Header: no disc number", true);
        return row.Disc == disc ? ($"Header: disc {row.Disc} of {row.DiscTotal}", true)
                                : ($"Header says disc {row.Disc} of {row.DiscTotal}", false);
    }

    /// <summary>The editor's warnings: a header that does not fit its slot, another game's code, a missing disc number, or
    /// two versions of a disc with no choice made.</summary>
    public static List<string> Warnings(IReadOnlyList<SetSlot> slots, bool user)
    {
        var o = new List<string>();
        if (slots.Count == 0) return o;
        var lead = slots.OrderBy(s => s.Disc).ThenBy(s => s.Alt).First();
        foreach (var s in slots)
        {
            if (!HeaderCheck(s.Row, s.Disc).Ok) o.Add($"{s.Row.FileName} is in Disc {s.Disc}, but {HeaderCheck(s.Row, s.Disc).Text.ToLowerInvariant()}.");
            string p = s.Row.Sid?.Product.Trim() ?? "", lp = lead.Row.Sid?.Product.Trim() ?? "";
            if (p != "" && lp != "" && DiscSets.NormProduct(p) != DiscSets.NormProduct(lp))
                o.Add($"{s.Row.FileName} has game code {p}, the first disc {lp}.");
        }
        var nums = slots.Select(s => s.Disc).Distinct().Order().ToList();
        for (int n = 1; n < nums.Max(); n++) if (!nums.Contains(n)) o.Add($"There is no Disc {n}.");
        if (!user)
            foreach (var g in slots.GroupBy(s => s.Disc).Where(g => g.Count() > 1))
                o.Add($"Two versions of Disc {g.Key}: pick which one launches.");
        return o;
    }

    /// <summary>Why a set needs a review, in a few words for the game list.</summary>
    public static List<string> ReviewReasons(SetView v)
    {
        var o = new List<string>();
        if (!v.NeedsReview || v.Slots.Count == 0) return o;
        if (v.Edit == null)
            foreach (var g in v.Slots.GroupBy(s => s.Disc).Where(g => g.Count() > 1).OrderBy(g => g.Key))
                o.Add($"{g.Count()} versions of disc {g.Key}");
        foreach (var s in v.Slots.Where(s => !HeaderCheck(s.Row, s.Disc).Ok))
            o.Add(s.Row.Sid == null ? $"disc {s.Disc} has no readable header" : $"disc {s.Disc}'s header says disc {s.Row.Disc}");
        var lead = v.Slots.OrderBy(s => s.Disc).ThenBy(s => s.Alt).First();
        string lp = DiscSets.NormProduct(lead.Row.Sid?.Product.Trim() ?? "");
        if (lp != "" && v.Slots.Any(s => DiscSets.NormProduct(s.Row.Sid?.Product.Trim() ?? "") is { Length: > 0 } p && p != lp)) o.Add("game codes differ");
        var nums = v.Slots.Select(s => s.Disc).Distinct().ToHashSet();
        for (int n = 1; n < nums.Max(); n++) if (!nums.Contains(n)) o.Add($"no disc {n}");
        if (v.Edit == null && !v.Organized) o.Add("not organized");
        return o;
    }

    /// <summary>Images that may belong to the set: the same product code, or the same name before the disc number.</summary>
    public static List<GameRow> Candidates(CardLoad load, IReadOnlyCollection<string> memberPaths)
    {
        var members = load.Rows.Where(r => memberPaths.Contains(r.Path)).ToList();
        var products = members.Select(r => DiscSets.NormProduct(r.Sid?.Product ?? "")).Where(p => p != "").ToHashSet();
        var stems = members.Select(r => DiscSets.Stem(r.Path)).Where(s => s.Contains('#')).ToHashSet(StringComparer.Ordinal);
        return [.. load.Rows.Where(r => !r.Removed && !memberPaths.Contains(r.Path)
                                     && (products.Contains(DiscSets.NormProduct(r.Sid?.Product ?? "")) || stems.Contains(DiscSets.Stem(r.Path))))];
    }
}
