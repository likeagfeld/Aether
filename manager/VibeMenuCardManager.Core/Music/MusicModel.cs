// Aether Card Manager, GPL-3.0-or-later.
// What the menu music's row shows and what its buttons do; UI/MusicRow.cs draws it.
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Core.Music;

public enum MusicStep { Idle, Checking, Downloading, Paused, Ready, Failed }

public sealed class MusicModel(MusicManifest manifest, MusicCache cache, Func<HttpClient> http, Func<string, long?>? free = null,
                               AppUpdate.DownloadOptions? options = null)
{
    /// <summary>What is fetched: the given manifest, or main's when that is newer.</summary>
    public MusicManifest Manifest { get; private set; } = manifest;
    /// <summary>Tests: where main's manifest is read from.</summary>
    public string? MainManifestUrl { get; init; }
    public MusicCache Cache { get; } = cache;

    public MusicStep Step { get; private set; }
    public long Done { get; private set; }
    public long Total => Manifest.File.Size;
    /// <summary>Why the music is not here, after Failed.</summary>
    public string? Problem { get; private set; }
    /// <summary>Other places on this PC where a copy may be.</summary>
    public IReadOnlyList<string> Elsewhere { get; init; } = [];

    public bool CanPause => Step == MusicStep.Downloading;
    public bool CanResume => Step == MusicStep.Paused;
    public bool CanCancel => Step is MusicStep.Checking or MusicStep.Downloading or MusicStep.Paused;
    public bool Busy => CanCancel;

    /// <summary>The line the row shows.</summary>
    public string Line => Step switch
    {
        MusicStep.Checking => MusicText.Checking,
        MusicStep.Downloading => MusicText.Downloading(Done, Total),
        MusicStep.Paused => MusicText.Paused(Done, Total),
        MusicStep.Ready => MusicText.OnPc,
        MusicStep.Failed => char.ToUpperInvariant((Problem ?? "")[0]) + (Problem ?? "")[1..] + ".",
        _ => MusicText.Offer(Manifest),
    };

    /// <summary>Raised on any thread: a window must post it to its own.</summary>
    public event Action? Changed;

    readonly object _lock = new();
    CancellationTokenSource? _run;
    TaskCompletionSource<bool>? _paused;      // true goes on, false cancels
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

    /// <summary>Takes a copy that is on this PC or the card already, without a question or a download; null when there is
    /// none.</summary>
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

    /// <summary>Brings the music here and returns its path, or null with Problem set. `card` is the one it is for, whose
    /// room is checked first.</summary>
    public async Task<string?> EnsureAsync(string? card = null)
    {
        lock (_lock) { _cancel = _pause = false; }
        try
        {
            if (await TakeAsync(card).ConfigureAwait(false) is string taken) return taken;
            if (Step == MusicStep.Failed) return null;
            // before a download, ask main for its newest music: older pieces are gone from there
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
