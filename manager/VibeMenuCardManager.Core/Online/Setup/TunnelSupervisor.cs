// Aether Card Manager, GPL-3.0-or-later.
// The own NetLink tunnel's supervisor: Start runs the Aether Online helper, then eaudunord's tunnel.py, as child
// processes of the Card Manager; every line they print goes to an in-memory ring (the live log panel) and to
// <root>\logs\aether-netlink.log (rotated to .1 at 5 MB). A child that exits on its own is restarted once; a second
// exit stops both and says why. Stop ends both. Only our own children are ever stopped.
using System.Diagnostics;
using System.Text;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>A child process. `Ready`, when given, is awaited after it starts and before the next one does (the
/// helper answering before the tunnel starts); false stops both.</summary>
public sealed record ChildSpec(string Name, string File, IReadOnlyList<string> Args, string WorkDir)
{
    public Func<CancellationToken, Task<bool>>? Ready { get; init; }
    /// <summary>Environment variables set for it (on top of the Card Manager's own).</summary>
    public IReadOnlyDictionary<string, string>? Env { get; init; }
    /// <summary>Run before every launch of it (a restart too); a non-null result is logged as an [aether] line.</summary>
    public Func<string?>? Before { get; init; }
}

public interface IChild : IDisposable
{
    Task<int> Exited { get; }
    void Kill();
}

public interface IChildLauncher
{
    /// <summary>Starts the process; `line` gets each stdout/stderr line.</summary>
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

public sealed class TunnelSupervisor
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
    bool _stopping;

    public TunnelSupervisor(IChildLauncher launcher, IReadOnlyList<ChildSpec> specs, string logPath, int ringLines = 2000, long rotateBytes = 5L << 20)
    {
        _launch = launcher; _specs = specs; _log = logPath; _ringLines = ringLines; _rotate = rotateBytes;
    }

    public event Action<string>? Line;
    public bool Running { get; private set; }
    /// <summary>Why the supervisor stopped on its own (a child exited twice); null otherwise.</summary>
    public string? Failure { get; private set; }

    public IReadOnlyList<string> Lines() { lock (_gate) return _ring.ToList(); }

    /// <summary>The processes it runs together, in start order.</summary>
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

    /// <summary>Starts them in order, each after the one before is ready. All run, or none: one that does not start,
    /// or is not ready, stops the others. True when all are up.</summary>
    public async Task<bool> StartAsync(CancellationToken ct = default)
    {
        lock (_gate)
        {
            if (Running) return true;
            Running = true; _stopping = false; Failure = null; _restarts.Clear();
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
        try
        {
            if (s.Before?.Invoke() is { } note) Say("[aether] " + note);
            c = _launch.Start(s, l => Say("[" + s.Name + "] " + l));
        }
        catch (Exception x) when (x is System.ComponentModel.Win32Exception or InvalidOperationException or IOException)
        {
            Say($"[aether] {s.Name} did not start: {x.Message}");
            StopAsync(s.Name + " did not start: " + x.Message).GetAwaiter().GetResult();
            return false;
        }
        lock (_gate) _children[s.Name] = c;
        _ = Watch(s, c);
        return true;
    }

    async Task Watch(ChildSpec s, IChild c)
    {
        int code = await c.Exited;
        bool restart;
        lock (_gate)
        {
            if (_stopping || !_children.TryGetValue(s.Name, out var cur) || cur != c) return;
            _restarts.TryGetValue(s.Name, out var n);
            restart = n == 0;
            _restarts[s.Name] = n + 1;
        }
        if (restart)
        {
            Say($"[aether] {s.Name} exited (code {code}): restarting it once");
            Launch(s);
        }
        else
        {
            Say($"[aether] {s.Name} exited again (code {code}): stopping");
            await StopAsync($"{s.Name} exited twice (code {code}). See the log, then press Start.");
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
