// Aether Card Manager, GPL-3.0-or-later.
// The main window: what an opened card holds for online play, read in the background, and the moves and renames it offers.
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Each image's detected kind (path -> kind), filled in the background after OpenCard.</summary>
    readonly Dictionary<string, OnlineKind> _onlineKinds = new(StringComparer.Ordinal);
    /// <summary>Tests: the background detection OpenCard started.</summary>
    public Task? OnlineScanTaskForTests;
    int _onlineScanGen;

    OnlineKind KindOf(GameRow r) => _onlineKinds.GetValueOrDefault(r.Path);

    // ---------------- detection ----------------

    /// <summary>Reads every image's disc root off the UI thread, then refreshes the counts (CHECK, the pills).</summary>
    void StartOnlineScan()
    {
        _onlineKinds.Clear();
        _leave = null;
        if (Load is not { Problem: null } load) { OnlineScanTaskForTests = Task.CompletedTask; return; }
        int gen = ++_onlineScanGen;
        var paths = load.Rows.Select(r => r.Path).ToList();
        string root = load.Root;
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);   // the offers below start first
        OnlineScanTaskForTests = done.Task;
        Task.Run(() => paths.Select(p => (p, OnlineBuckets.Detect(Path.Combine(root, p.Replace('/', Path.DirectorySeparatorChar))))).ToList())
            .ContinueWith(t => Dispatcher.UIThread.Post(() =>
            {
                try
                {
                    if (t.IsFaulted || gen != _onlineScanGen) return;    // another card (or a refresh) since
                    foreach (var (p, k) in t.Result) _onlineKinds[p] = k;
                    if (IsBucketView(_activeView)) RefreshGameList(); else UpdateStatusCounts();
                }
                finally { done.TrySetResult(); }
                if (gen == _onlineScanGen) _ = OfferOnCardOpen(root);
            }), TaskScheduler.Default);
    }

    /// <summary>The card's one-time offers, one after the other: the old homebrew folder's move, then the online renames.</summary>
    async Task OfferOnCardOpen(string root)
    {
        if (Directory.Exists(Path.Combine(root, OnlineBuckets.OldHomebrewFolder.Replace('/', Path.DirectorySeparatorChar))))
            await OfferHomebrewMigration();
        await OfferOnlineRenames();
    }

    /// <summary>A card with the old classic folder's Homebrew subfolder: asks once (yes stages the move into Online
    /// Homebrew; no is remembered for this card on this PC). Nothing moves before Save changes.</summary>
    public async Task OfferHomebrewMigration()
    {
        if (Load is not { Problem: null } load || LeaveSet().Contains(OnlineBuckets.OldHomebrewFolder)) return;
        if (load.BucketMoves.Any(m => m.From.StartsWith(OnlineBuckets.OldHomebrewFolder, StringComparison.OrdinalIgnoreCase))) return;
        var moves = OnlineBuckets.MigrationMoves(load.Root);
        if (moves.Count == 0) return;
        bool yes = await Ask2("Move your homebrew to Online Homebrew?",
            $"Homebrew now has its own bucket, /{OnlineBuckets.HomebrewFolder}. Move /{OnlineBuckets.OldHomebrewFolder} into it? " +
            "Nothing moves until you click Save changes; your saves stay where they are.");
        if (!yes)
        {
            LeaveSet().Add(OnlineBuckets.OldHomebrewFolder);
            SaveLeaveSet();
            Status.Text = $"Left /{OnlineBuckets.OldHomebrewFolder} where it is (you can move it with Move to… any time).";
            return;
        }
        Stage();
        load.BucketMoves.AddRange(moves);
        AfterBucketChange($"Staged: /{OnlineBuckets.OldHomebrewFolder} moves into /{OnlineBuckets.HomebrewFolder} at Save changes.");
    }

    /// <summary>The "no" to renaming the Aether Online discs, kept in the same per-card store as "Leave it here" (a key
    /// no card path can be).</summary>
    const string NoOnlineRenames = "?online-renames";
    Task? _renameOffer;

    /// <summary>A card with Aether Online discs not under their names (OnlineRename.Plan): asks once, listing each
    /// rename and each skipped game with why (yes stages the renames; no is remembered for this card on this PC; each
    /// game is still renamed by its next update). Nothing is renamed before Save changes. Only skipped games: no ask.
    /// A second call while one is asking waits for it.</summary>
    public Task OfferOnlineRenames() =>
        _renameOffer is { IsCompleted: false } running ? running : (_renameOffer = OfferOnlineRenamesNow());

    Task? _renamePlan;

    /// <summary>The reads of the card's discs that opening it started (the scan, then the renames' plan), ended: a folder with
    /// a file open cannot be renamed on Windows, so a save that moves or replaces one waits for them.</summary>
    async Task CardReadsDone()
    {
        if (OnlineScanTaskForTests is { } scan) await scan;
        if (_renamePlan is { } plan)
            try { await plan; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    async Task OfferOnlineRenamesNow()
    {
        if (Load is not { Problem: null } load || LeaveSet().Contains(NoOnlineRenames)) return;
        var feed = OnlineList;
        IReadOnlyList<Core.Online.OnlineRenameItem> plan;
        var reads = Task.Run(() => Core.Online.OnlineRename.Plan(load.Root, feed));
        _renamePlan = reads;
        try { plan = await reads; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return; }
        if (!ReferenceEquals(Load, load)) return;                                   // another card since
        var renames = plan.Where(i => i.Skip == null && !load.OnlineRenames.Any(s => string.Equals(s.OldFolder, i.OldFolder, StringComparison.OrdinalIgnoreCase))).ToList();
        if (renames.Count == 0) return;
        static string Leaf(string p) => p[(p.LastIndexOf('/') + 1)..];
        string q = renames.Count == 1 ? "Rename 1 online game to its new name?" : $"Rename {renames.Count} online games to their new names?";
        var text = new System.Text.StringBuilder();
        text.AppendJoin("\n", renames.Select(i => i.OldFolder == i.NewFolder ? $"{Leaf(i.NewFolder)} (its files)" : $"{Leaf(i.OldFolder)} -> {Leaf(i.NewFolder)}"));
        var skipped = plan.Where(i => i.Skip != null).ToList();
        if (skipped.Count > 0) text.Append("\n\nNot renamed:\n").AppendJoin("\n", skipped.Select(i => $"{Leaf(i.OldFolder)}: {i.Skip}"));
        text.Append("\n\nNothing is renamed until you click Save changes.");
        bool yes = await Ask2(q, text.ToString());
        if (!ReferenceEquals(Load, load)) return;
        if (!yes)
        {
            LeaveSet().Add(NoOnlineRenames);
            SaveLeaveSet();
            Status.Text = "Online games keep their names for now (each is renamed when it is updated).";
            return;
        }
        Stage();
        Core.Online.OnlineRename.Stage(load, renames);
        AfterBucketChange($"Staged: {renames.Count} online game(s) renamed at Save changes.");
    }
}
