// Aether Card Manager, GPL-3.0-or-later.
// Runs the helper and the tunnel together on Windows, keeps their log, and starts one that ends by itself again, once.
using System.Diagnostics;
using System.Text;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>One program to run. The next one starts only when `Ready` says true; false stops both.</summary>
public sealed record ChildSpec(string Name, string File, IReadOnlyList<string> Args, string WorkDir)
{
    public Func<CancellationToken, Task<bool>>? Ready { get; init; }
    /// <summary>Environment variables to set for it.</summary>
    public IReadOnlyDictionary<string, string>? Env { get; init; }
    /// <summary>Runs before every start of it; its result, when there is one, goes into the log.</summary>
    public Func<string?>? Before { get; init; }
    /// <summary>A file that says its files are new and have not run yet; the next start is then on trial.</summary>
    public string? TrialMarker { get; init; }
    /// <summary>The file written when a start on trial fails, for the helper to put the old files back.</summary>
    public string? FailedMarker { get; init; }
}

public interface IChild : IDisposable
{
    Task<int> Exited { get; }
    void Kill();
}

public interface IChildLauncher
{
    /// <summary>Starts the program; `line` gets each line it prints.</summary>
    IChild Start(ChildSpec spec, Action<string> line);
}

public sealed class ProcessLauncher : IChildLauncher
{
    sealed class Child(Process p) : IChild
    {
        readonly TaskCompletionSource<int> _exit = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public Task<int> Exited => _exit.Task;
        public void Watch() => _ = p.WaitForExitAsync().ContinueWith(_ => _exit.TrySetResult(p.HasExited ? p.ExitCode : -1));
        public void Kill() { try { if (!p.HasExited) p.Kill(entireProcessTree: true); } catch (InvalidOperationException) { } }
        public void Dispose() => p.Dispose();
    }

    public IChild Start(ChildSpec spec, Action<string> line)
    {
        var psi = new ProcessStartInfo(spec.File)
        {
            WorkingDirectory = spec.WorkDir, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        foreach (var a in spec.Args) psi.ArgumentList.Add(a);
        psi.Environment["PYTHONUNBUFFERED"] = "1";
        if (spec.Env != null) foreach (var (k, v) in spec.Env) psi.Environment[k] = v;
        var p = new Process { StartInfo = psi, EnableRaisingEvents = true };
        p.OutputDataReceived += (_, e) => { if (e.Data != null) line(e.Data); };
        p.ErrorDataReceived += (_, e) => { if (e.Data != null) line(e.Data); };
        p.Start();
        p.BeginOutputReadLine();
        p.BeginErrorReadLine();
        var c = new Child(p);
        c.Watch();
        return c;
    }
}

public sealed class TunnelSupervisor : IHelperRun
{
    readonly IChildLauncher _launch;
    readonly IReadOnlyList<ChildSpec> _specs;
    readonly string _log;
    readonly int _ringLines;
    readonly long _rotate;
    readonly object _gate = new();
    readonly LinkedList<string> _ring = new();
    readonly Dictionary<string, IChild> _children = [];
    readonly Dictionary<string, int> _restarts = [];
    readonly Dictionary<IChild, Stopwatch> _trials = [];
    readonly TimeSpan _poll, _trial, _failWait;
    bool _stopping;
    int _generation;

    /// <param name="pollEvery">How often it looks whether the FailedMarker is gone.</param>
    /// <param name="trialWindow">A start on trial that ends within this time has failed.</param>
    /// <param name="failWait">How long it then waits for the old files.</param>
    public TunnelSupervisor(IChildLauncher launcher, IReadOnlyList<ChildSpec> specs, string logPath, int ringLines = 2000, long rotateBytes = 5L << 20,
                            TimeSpan? pollEvery = null, TimeSpan? trialWindow = null, TimeSpan? failWait = null)
    {
        _launch = launcher; _specs = specs; _log = logPath; _ringLines = ringLines; _rotate = rotateBytes;
        _poll = pollEvery ?? TimeSpan.FromSeconds(2);
        _trial = trialWindow ?? TimeSpan.FromSeconds(30);
        _failWait = failWait ?? TimeSpan.FromSeconds(60);
    }

    public event Action<string>? Line;
    public bool Running { get; private set; }
    /// <summary>Why it stopped by itself, or null.</summary>
    public string? Failure { get; private set; }

    public IReadOnlyList<string> Lines() { lock (_gate) return _ring.ToList(); }

    /// <summary>The programs' names, in the order they start.</summary>
    public IReadOnlyList<string> Names => _specs.Select(s => s.Name).ToList();

    void Say(string line)
    {
        lock (_gate)
        {
            _ring.AddLast(line);
            while (_ring.Count > _ringLines) _ring.RemoveFirst();
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(_log)!);
                if (File.Exists(_log) && new FileInfo(_log).Length >= _rotate) File.Move(_log, _log + ".1", overwrite: true);
                File.AppendAllText(_log, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + line + Environment.NewLine);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
        Line?.Invoke(line);
    }

    public void Start() => _ = StartAsync();

    /// <summary>Starts them in order, all or none; true when all run.</summary>
    public async Task<bool> StartAsync(CancellationToken ct = default)
    {
        lock (_gate)
        {
            if (Running) return true;
            Running = true; _stopping = false; Failure = null; _restarts.Clear(); _trials.Clear();
            _generation++;
        }
        Say("[aether] starting");
        foreach (var s in _specs)
        {
            if (!Launch(s)) return false;
            if (s.Ready != null)
            {
                bool ok;
                try { ok = await s.Ready(ct); }
                catch (OperationCanceledException) { ok = false; }
                lock (_gate) if (_stopping) return false;
                if (!ok)
                {
                    Say($"[aether] {s.Name} did not answer: stopping");
                    await StopAsync($"{s.Name} did not answer. See the log, then press Start.");
                    return false;
                }
            }
        }
        lock (_gate) return Running && !_stopping;
    }

    bool Launch(ChildSpec s)
    {
        IChild c;
        bool trial = false;
        try
        {
            if (s.TrialMarker != null && File.Exists(s.TrialMarker))
            {
                File.Delete(s.TrialMarker);
                trial = s.FailedMarker != null;
                if (trial) Say($"[aether] {s.Name}: starting on its updated files");
            }
            if (s.Before?.Invoke() is { } note) Say("[aether] " + note);
            c = _launch.Start(s, l => Say("[" + s.Name + "] " + l));
        }
        catch (Exception x) when (x is System.ComponentModel.Win32Exception or InvalidOperationException or IOException)
        {
            Say($"[aether] {s.Name} did not start: {x.Message}");
            StopAsync(s.Name + " did not start: " + x.Message).GetAwaiter().GetResult();
            return false;
        }
        lock (_gate)
        {
            _children[s.Name] = c;
            if (trial) _trials[c] = Stopwatch.StartNew();
        }
        _ = Watch(s, c);
        return true;
    }

    /// <summary>After a failed trial: asks for the old files, starts the program again once they are back, else stops
    /// both.</summary>
    async Task TrialFailed(ChildSpec s, int code, int gen)
    {
        Say($"[aether] {s.Name} did not come up on its updated files (exit {code}): asking for the previous files");
        // written whole, then renamed, so that the helper never reads it empty
        try { File.WriteAllText(s.FailedMarker! + ".tmp", $"exit {code}\n"); File.Move(s.FailedMarker! + ".tmp", s.FailedMarker!, true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Say($"[aether] could not write {s.FailedMarker}: {e.Message}"); }
        var waited = Stopwatch.StartNew();
        while (File.Exists(s.FailedMarker!) && waited.Elapsed < _failWait)
        {
            await Task.Delay(_poll);
            lock (_gate) if (!Running || _stopping || _generation != gen) return;
        }
        lock (_gate) if (!Running || _stopping || _generation != gen || _children.ContainsKey(s.Name)) return;
        if (!File.Exists(s.FailedMarker!))
        {
            Say($"[aether] {s.Name}: the previous files are back: starting it again");
            Launch(s);
            return;
        }
        Say($"[aether] {s.Name}: the previous files did not come back: stopping");
        await StopAsync($"The {s.Name} did not start after its update. See the log, then press Start.");
    }

    async Task Watch(ChildSpec s, IChild c)
    {
        int code = await c.Exited;
        bool restart, failedTrial;
        int gen;
        lock (_gate)
        {
            bool onTrial = _trials.Remove(c, out var t);
            if (_stopping || !_children.TryGetValue(s.Name, out var cur) || cur != c) return;
            gen = _generation;
            failedTrial = onTrial && t!.Elapsed < _trial;    // does not count as an exit: the old files come back and it starts again
            if (failedTrial) { _children.Remove(s.Name); restart = false; }
            else
            {
                _restarts.TryGetValue(s.Name, out var n);
                restart = n == 0;
                _restarts[s.Name] = n + 1;
            }
        }
        if (failedTrial)
        {
            await TrialFailed(s, code, gen);
            return;
        }
        if (restart)
        {
            Say($"[aether] {s.Name} exited (code {code}): restarting it once");
            Launch(s);
        }
        else
        {
            Say($"[aether] {s.Name} exited again (code {code}): stopping");
            await StopAsync($"The {s.Name} stopped twice. See the log, then press Start.");
        }
    }

    public Task StopAsync() => StopAsync(null);

    async Task StopAsync(string? failure)
    {
        List<IChild> all;
        lock (_gate)
        {
            if (!Running) return;
            _stopping = true;
            Failure = failure;
            all = _children.Values.Reverse().ToList();
            _children.Clear();
        }
        foreach (var c in all) c.Kill();
        foreach (var c in all)
        {
            try { await c.Exited.WaitAsync(TimeSpan.FromSeconds(10)); } catch (TimeoutException) { }
            c.Dispose();
        }
        lock (_gate) Running = false;
        Say("[aether] stopped");
    }
}
