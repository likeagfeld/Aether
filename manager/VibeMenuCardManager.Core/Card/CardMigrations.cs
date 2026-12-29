// Aether Card Manager, GPL-3.0-or-later.
// Steps that change a card's own files when a newer version lays them out differently; none are needed so far.
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Core.Card;

/// <param name="From">Runs for a card from a version below this one ...</param>
/// <param name="To">... that is updated to this one or a later one.</param>
public sealed record CardMigration(string From, string To, string What, Action<string, List<string>> Apply);

public static class CardMigrations
{
    public static readonly IReadOnlyList<CardMigration> Steps = [];

    /// <summary>Runs the steps between two versions, each once and in order, and returns what they did. `installed` is null
    /// for a new card.</summary>
    public static List<string> Run(string card, string? installed, string target, IReadOnlyList<CardMigration>? steps = null)
    {
        var log = new List<string>();
        if (installed == null) return log;
        foreach (var s in (steps ?? Steps).OrderBy(s => s.To, Comparer<string>.Create(AppVersion.Compare)))
            if (AppVersion.Compare(installed, s.To) < 0 && AppVersion.Compare(target, s.To) >= 0)
            {
                log.Add($"{s.From} -> {s.To}: {s.What}");
                s.Apply(card, log);
            }
        return log;
    }
}
