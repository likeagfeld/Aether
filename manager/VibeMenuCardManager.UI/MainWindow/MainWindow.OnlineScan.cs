// Aether Card Manager, GPL-3.0-or-later.
// The main window: what an opened card holds for online play, read in the background, and the moves and renames it offers.
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>The online kind of each image by path, filled in the background after a card is opened.</summary>
    readonly Dictionary<string, OnlineKind> _onlineKinds = new(StringComparer.Ordinal);
    /// <summary>Tests: waits for that background reading.</summary>
    public Task? OnlineScanTaskForTests;
    int _onlineScanGen;

    OnlineKind KindOf(GameRow r) => _onlineKinds.GetValueOrDefault(r.Path);

    /// <summary>Reads what each image is off the window's thread, then shows the counts again.</summary>
    void StartOnlineScan()
    {
        _onlineKinds.Clear();
        _leave = null;
        if (Load is not { Problem: null } load) { OnlineScanTaskForTests = Task.CompletedTask; return; }
        int gen = ++_onlineScanGen;
        var paths = load.Rows.Select(r => r.Path).ToList();
        string root = load.Root;
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);   // so that the offers below run before whoever waits for the scan
        OnlineScanTaskForTests = done.Task;
        Task.Run(() => paths.Select(p => (p, OnlineBuckets.Detect(Path.Combine(root, p.Replace('/', Path.DirectorySeparatorChar))))).ToList())
            .ContinueWith(t => Dispatcher.UIThread.Post(() =>
            {
                try
                {
                    if (t.IsFaulted || gen != _onlineScanGen) return;    // another card, or a refresh, came in between
                    foreach (var (p, k) in t.Result) _onlineKinds[p] = k;
                    if (IsBucketView(_activeView)) RefreshGameList(); else UpdateStatusCounts();
                }
                finally { done.TrySetResult(); }
                if (gen == _onlineScanGen) _ = OfferOnCardOpen(root);
            }), TaskScheduler.Default);
    }

    /// <summary>Makes the card's one-time offers one after the other: the old homebrew folder first, then the renames.</summary>
    async Task OfferOnCardOpen(string root)
    {
        if (Directory.Exists(Path.Combine(root, OnlineBuckets.OldHomebrewFolder.Replace('/', Path.DirectorySeparatorChar))))
            await OfferHomebrewMigration();
        await OfferOnlineRenames();
    }

    /// <summary>Offers once to move the old classic folder's Homebrew subfolder into Online Homebrew. A "no" is kept on
    /// this PC for this card; nothing moves before Save changes.</summary>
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

    /// <summary>The "no" to renaming discs, in the same file as "Leave it here"; no card path can start with "?".</summary>
    const string NoOnlineRenames = "?online-renames";
    Task? _renameOffer;

    /// <summary>Offers once to give the online discs their names, and lists what is renamed and what is not, with the
    /// reason. A second call waits for the question already open.</summary>
    public Task OfferOnlineRenames() =>
        _renameOffer is { IsCompleted: false } running ? running : (_renameOffer = OfferOnlineRenamesNow());

    Task? _renamePlan;

    /// <summary>Waits until the card's discs are no longer being read: Windows cannot rename a folder with an open file, so
    /// a save that moves a disc must wait.</summary>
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
        if (!ReferenceEquals(Load, load)) return;                                   // another card came in between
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
