// Aether Card Manager, GPL-3.0-or-later.
// What the window shows about the menu music and what its buttons do, without a window: bringing the music onto this
// PC (a copy found on this PC or on the card is taken; else room is checked and it is downloaded), with Pause, Resume
// and Cancel. The view (UI/MusicRow.cs) only draws Line, Done/Total and the buttons this allows.
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Core.Music;

public enum MusicStep { Idle, Checking, Downloading, Paused, Ready, Failed }

public sealed class MusicModel(MusicManifest manifest, MusicCache cache, Func<HttpClient> http, Func<string, long?>? free = null,
                               AppUpdate.DownloadOptions? options = null)
{
    /// <summary>What is fetched: the manifest given, or main's once EnsureAsync found a newer music version there.</summary>
    public MusicManifest Manifest { get; private set; } = manifest;
    /// <summary>Tests: where main's manifest is read from (a local server).</summary>
    public string? MainManifestUrl { get; init; }
    public MusicCache Cache { get; } = cache;

    public MusicStep Step { get; private set; }
    public long Done { get; private set; }
    public long Total => Manifest.File.Size;
    /// <summary>Why the music is not on this PC (a MusicText reason), after Failed.</summary>
    public string? Problem { get; private set; }
    /// <summary>Other places a copy may be (an older version's release folder): taken in place of a download.</summary>
    public IReadOnlyList<string> Elsewhere { get; init; } = [];

    public bool CanPause => Step == MusicStep.Downloading;
    public bool CanResume => Step == MusicStep.Paused;
    public bool CanCancel => Step is MusicStep.Checking or MusicStep.Downloading or MusicStep.Paused;
    public bool Busy => CanCancel;

    /// <summary>The one line the row shows.</summary>
    public string Line => Step switch
    {
        MusicStep.Checking => MusicText.Checking,
        MusicStep.Downloading => MusicText.Downloading(Done, Total),
        MusicStep.Paused => MusicText.Paused(Done, Total),
        MusicStep.Ready => MusicText.OnPc,
        MusicStep.Failed => char.ToUpperInvariant((Problem ?? "")[0]) + (Problem ?? "")[1..] + ".",
        _ => MusicText.Offer(Manifest),
    };

    /// <summary>Raised on whatever thread the work is on: a view posts it to its own.</summary>
    public event Action? Changed;

    readonly object _lock = new();
    CancellationTokenSource? _run;
    TaskCompletionSource<bool>? _paused;      // true: resume, false: cancel
    bool _pause, _cancel;

    void Set(MusicStep s, string? problem = null)
    {
        Step = s;
        Problem = problem;
        Changed?.Invoke();
    }

    sealed class Reporter(Action<(long, long)> a) : IProgress<(long Done, long Total)>
    {
        public void Report((long Done, long Total) v) => a(v);
    }

    public void Pause()
    {
        lock (_lock)
        {
            if (Step != MusicStep.Downloading || _run == null) return;
            _pause = true;
            _run.Cancel();
        }
    }

    public void Resume()
    {
        lock (_lock) _paused?.TrySetResult(true);
    }

    public void Cancel()
    {
        lock (_lock)
        {
            _cancel = true;
            _run?.Cancel();
            _paused?.TrySetResult(false);
        }
    }

    string LogPath => Path.Combine(Cache.Root, "music.log");
    void Log(string line) => AppUpdate.Log(LogPath, line);

    readonly HashSet<string> _tried = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>A copy that is already on this PC or on the card, checked and taken into the cache: its path, or null
    /// when there is none (each place is read once). No question is needed for this and nothing is downloaded.</summary>
    public async Task<string?> TakeAsync(string? card = null)
    {
        var f = Manifest.File;
        if (Cache.Find(f) is string have) { Done = f.Size; Set(MusicStep.Ready); return have; }
        string? onCard = card != null ? MusicCard.FileOn(card) : null;
        var places = Elsewhere.Concat(onCard != null ? [onCard] : Array.Empty<string>()).Where(p => !_tried.Contains(p)).ToList();
        if (places.Count == 0) return null;
        Done = 0;
        Set(MusicStep.Checking);
        var progress = new Reporter(v => { Done = v.Item1; Changed?.Invoke(); });
        using var check = new CancellationTokenSource();
        lock (_lock) { _run = check; if (_cancel) check.Cancel(); }
        try
        {
            foreach (var c in places)
            {
                _tried.Add(c);
                if (!await Cache.AdoptAsync(f, c, progress, check.Token).ConfigureAwait(false)) continue;
                Log($"taken from {c}: no download");
                if (c == onCard) Cache.RememberCard(c, f);
                Done = f.Size;
                Set(MusicStep.Ready);
                return Cache.PathOf(f);
            }
        }
        catch (OperationCanceledException) { Set(MusicStep.Failed, MusicText.Cancelled); return null; }
        finally { lock (_lock) _run = null; }
        Done = 0;
        Set(MusicStep.Idle);
        return null;
    }

    /// <summary>The music on this PC: its path, or null with Problem set. `card`: the card it is meant for (its own
    /// copy is taken when it is the pinned file, and its free space is checked before a download starts).</summary>
    public async Task<string?> EnsureAsync(string? card = null)
    {
        lock (_lock) { _cancel = _pause = false; }
        try
        {
            if (await TakeAsync(card).ConfigureAwait(false) is string taken) return taken;
            if (Step == MusicStep.Failed) return null;
            // a download lies ahead: main is asked which music it has now (it only keeps the newest pieces)
            if (Manifest.Pieces.Count > 0)
                using (var ask = http())
                    Manifest = await MusicManifest.FollowMainAsync(ask, Manifest, Cache, MainManifestUrl, Log).ConfigureAwait(false);
            var f = Manifest.File;
            if (Cache.Find(f) is string here) { Done = f.Size; Set(MusicStep.Ready); return here; }
            var progress = new Reporter(v => { Done = v.Item1; Changed?.Invoke(); });
            Done = Cache.PartBytes(f);
            if (MusicDownload.SpaceProblem(Manifest, Cache, card, free) is string room) { Log(room); Set(MusicStep.Failed, room); return null; }
            while (true)
            {
                using var run = new CancellationTokenSource();
                lock (_lock) { _run = run; if (_cancel) run.Cancel(); }
                Set(MusicStep.Downloading);
                try
                {
                    using var client = http();
                    string path = await MusicDownload.FetchAsync(client, Manifest, Cache, progress, run.Token, options, Log).ConfigureAwait(false);
                    Done = f.Size;
                    Set(MusicStep.Ready);
                    return path;
                }
                catch (OperationCanceledException)
                {
                    Task<bool> wait;
                    lock (_lock)
                    {
                        _run = null;
                        if (_cancel || !_pause) { wait = Task.FromResult(false); }
                        else
                        {
                            _pause = false;
                            _paused = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
                            wait = _paused.Task;
                        }
                    }
                    if (!wait.IsCompleted) { Done = Cache.PartBytes(f); Set(MusicStep.Paused); }
                    bool resume = await wait.ConfigureAwait(false);
                    lock (_lock) _paused = null;
                    if (!resume) { Log("cancelled; what arrived is kept"); Set(MusicStep.Failed, MusicText.Cancelled); return null; }
                }
                finally { lock (_lock) _run = null; }
            }
        }
        catch (OperationCanceledException) { Set(MusicStep.Failed, MusicText.Cancelled); return null; }
        catch (MusicException e) { Set(MusicStep.Failed, e.Message); return null; }
    }
}
