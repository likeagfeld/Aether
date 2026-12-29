// Aether Card Manager, GPL-3.0-or-later.
// A filled-in feedback form as text, and as the link that opens it as a GitHub issue.
using System.Text;

namespace VibeMenuCardManager.UI;

/// <param name="Values">Field id to answer; ticked options are joined by "; ".</param>
/// <param name="DetectedRaw">DIAG.TXT's lines for a folded block; "" when there are none.</param>
public sealed record FeedbackReport(FeedbackKind Kind, IReadOnlyDictionary<string, string> Values, string AetherVersion, string CardManagerVersion, string Os,
                                    string DetectedRaw = "")
{
    public FeedbackForm Form => FeedbackForms.For(Kind);

    /// <summary>A field's value; "" for a hidden field, so that it never reaches the issue.</summary>
    public string V(string id)
    {
        var field = Form.All.FirstOrDefault(x => x.Id == id);
        string raw = (Values.GetValueOrDefault(id) ?? "").Trim();
        return field == null || FeedbackForms.Shown(field, i => (Values.GetValueOrDefault(i) ?? "").Trim()) ? raw : "";
    }

    /// <summary>The labels of the required fields that are still empty.</summary>
    public List<string> Missing()
    {
        var missing = Form.All.Where(f => f.Required && V(f.Id) == "").Select(f => f.Label.TrimEnd('?')).ToList();
        if (V("saturn-model") == FeedbackForms.OtherModel && V("saturn-model-other") == "") missing.Add("Other model (describe)");
        return missing;
    }

    public string Title()
    {
        string first = V(Form.Fields[0].Id).Split('\n')[0].Trim();
        if (first.Length > 80) first = first[..77].TrimEnd() + "...";
        return Form.TitlePrefix + first;
    }

    /// <summary>Every field with its value, as the link fills in the form.</summary>
    public List<(string Id, string Value)> Fields() =>
        [.. Form.All.Select(f => (f.Id, V(f.Id))), ("aether-version", AetherVersion), ("card-manager-version", CardManagerVersion), ("os", Os)];

    /// <summary>The report as text: the type's own sections, the setup, the card, the game, then the versions.</summary>
    public string Body()
    {
        var text = new StringBuilder();
        void Section(string heading, string value) { text.Append("### ").Append(heading).Append("\n\n").Append(value == "" ? "_No response_" : value).Append("\n\n"); }
        foreach (var f in Form.Fields)
            Section(f.Label, f.Id == "photo" && V(f.Id) != "" ? V(f.Id) + "\n\n(Drag the file into this issue to attach it.)" : V(f.Id));
        var setup = Form.Setup.Where(f => f.Id is not ("card" or "game" or "game-details") && V(f.Id) != "").Select(f => $"- {f.Label}: {V(f.Id)}").ToList();
        if (setup.Count > 0) Section("Setup", string.Join("\n", setup));
        if (V("card") != "") Section("SD card", V("card"));
        if (V("game-details") != "") Section("Game", V("game-details"));
        if (DetectedRaw != "")
            text.Append("<details><summary>Detected setup (Aether's DIAG.TXT)</summary>\n\n```\n").Append(DetectedRaw).Append("\n```\n</details>\n\n");
        Section("Aether version", AetherVersion);
        Section("Card Manager version", CardManagerVersion);
        Section("Operating system", Os);
        return text.ToString().TrimEnd() + "\n";
    }
}

public static class FeedbackUrl
{
    public const string NewIssue = "https://github.com/likeagfeld/Aether/issues/new";
    /// <summary>GitHub refuses links longer than about 8 KB.</summary>
    public const int MaxLength = 7500;
    /// <summary>When signed out, GitHub puts the link, escaped again, into its login page's address, which fails past about
    /// 7,500 characters.</summary>
    public const int LoginRedirectMax = 6000;
    public static int SignedOutLength(string url) => ("https://github.com/login?return_to=" + Uri.EscapeDataString(url)).Length;
    static bool Fits(string url) => url.Length <= MaxLength && SignedOutLength(url) <= LoginRedirectMax;
    public const string TruncatedNote = " [cut to fit the link: please paste the rest here]";

    /// <summary>The link that opens the filled-in issue, and whether something was left out. Too long, it first drops the
    /// whole-report text, then cuts the free-text fields to one length.</summary>
    public static (string Url, bool Truncated) Build(FeedbackReport r)
    {
        string title = r.Title(), body = r.Body();
        var fields = r.Fields();
        var freeText = r.Form.All.Where(f => f.Multi || f.Id == "photo").Select(f => f.Id).ToHashSet();
        string Make(IEnumerable<(string Id, string Value)> values, string? bodyText) =>
            $"{NewIssue}?template={r.Form.Template}&labels={r.Form.Label}&title={Uri.EscapeDataString(title)}" +
            string.Concat(values.Where(f => f.Value != "").Select(f => $"&{f.Id}={Uri.EscapeDataString(f.Value)}")) +
            (bodyText != null ? $"&body={Uri.EscapeDataString(bodyText)}" : "");
        string full = Make(fields, body);
        if (Fits(full)) return (full, false);
        string noBody = Make(fields, null);
        if (Fits(noBody)) return (noBody, false);
        List<(string, string)> Capped(int n) => [.. fields.Select(f => freeText.Contains(f.Id) && f.Value.Length > n ? (f.Id, Cut(f.Value, n) + TruncatedNote) : f)];
        int lo = 0, hi = fields.Max(f => f.Value.Length);
        while (lo < hi)
        {
            int mid = (lo + hi + 1) / 2;
            if (Fits(Make(Capped(mid), null))) lo = mid; else hi = mid - 1;
        }
        return (Make(Capped(lo), null), true);
    }

    static string Cut(string s, int n)
    {
        if (n > 0 && n < s.Length && char.IsHighSurrogate(s[n - 1])) n--;
        return s[..n];
    }
}
