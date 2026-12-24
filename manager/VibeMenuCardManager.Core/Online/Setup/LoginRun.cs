// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's Start and Stop on a Mac or on Linux. There the helper and the tunnel are run by the log-in item's
// runner (LoginItem, aether_run.py), not by the Card Manager, so they keep running when it closes and start without it
// at log-in. Start writes the chosen modem port where the runner reads it (<root>/port) and starts the item when it is
// not running; an item that already runs is taken up as it is. Stop stops the item until the next log-in or Start.
// The log shown is the runner's own file (<root>/logs/aether-netlink.log), followed while this runs.
using System.Text;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>What Start and Stop drive: the Card Manager's own supervisor on Windows (TunnelSupervisor), the log-in
/// item elsewhere (LoginRun).</summary>
public interface IHelperRun
{
    event Action<string>? Line;
    bool Running { get; }
    /// <summary>Why it stopped on its own; null otherwise.</summary>
    string? Failure { get; }
    IReadOnlyList<string> Lines();
    IReadOnlyList<string> Names { get; }
    Task<bool> StartAsync(CancellationToken ct = default);
    Task StopAsync();
}

public sealed class LoginRun : IHelperRun
{
    public const string PortFile = "port";

    readonly LoginItem _item;
    readonly string _root, _port;
    readonly Func<int, bool> _listening;
    readonly TimeSpan _poll, _ready;
    readonly int _ringLines;
    readonly object _gate = new();
    readonly LinkedList<string> _ring = new();
    long _read;
    CancellationTokenSource? _watch;

    public LoginRun(LoginItem item, string root, string port, Func<int, bool>? listening = null, TimeSpan? pollEvery = null, TimeSpan? readyWait = null, int ringLines = 2000)
    {
        _item = item; _root = root; _port = port;
        _listening = listening ?? LocalSetup.Listening;
        _poll = pollEvery ?? TimeSpan.FromSeconds(2);
        _ready = readyWait ?? TimeSpan.FromSeconds(30);
        _ringLines = ringLines;
    }

    public event Action<string>? Line;
    public bool Running { get; private set; }
    public string? Failure { get; private set; }
    public IReadOnlyList<string> Names => ["online"];
    public IReadOnlyList<string> Lines() { lock (_gate) return _ring.ToList(); }

    /// <summary>The port the runner was last given, or null.</summary>
    public static string? ChosenPort(string root)
    {
        try
        {
            var p = Path.Combine(root, PortFile);
            return File.Exists(p) && File.ReadAllText(p).Trim() is { Length: > 0 } s ? s : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    public static void WritePort(string root, string port)
    {
        Directory.CreateDirectory(root);
        var p = Path.Combine(root, PortFile);
        if (ChosenPort(root) == port.Trim()) return;
        File.WriteAllText(p + ".tmp", port.Trim() + "\n", new UTF8Encoding(false));
        File.Move(p + ".tmp", p, overwrite: true);
    }

    void Add(string line, bool raise = true)
    {
        lock (_gate)
        {
            _ring.AddLast(line);
            while (_ring.Count > _ringLines) _ring.RemoveFirst();
        }
        if (raise) Line?.Invoke(line);
    }

    /// <summary>The log's lines written since the last look (a rotated log is read from its start).</summary>
    void ReadLog(bool raise)
    {
        try
        {
            var path = OwnTunnel.LogPath(_root);
            if (!File.Exists(path)) return;
            using var f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            if (f.Length < _read) _read = 0;
            f.Seek(_read, SeekOrigin.Begin);
            var b = new byte[f.Length - _read];
            int n = f.ReadAtLeast(b, b.Length, throwOnEndOfStream: false);
            int end = Array.LastIndexOf(b, (byte)'\n', n - 1);              // whole lines only
            if (end < 0) return;
            _read += end + 1;
            foreach (var l in Encoding.UTF8.GetString(b, 0, end).Split('\n')) Add(l.TrimEnd('\r'), raise);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    public async Task<bool> StartAsync(CancellationToken ct = default)
    {
        if (Running) return true;
        Failure = null;
        try { WritePort(_root, _port); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Failure = "The modem's port could not be saved: " + e.Message; return false; }
        if (await _item.StartAsync(ct) is { } bad)
        {
            Failure = global::VibeMenuCardManager.Core.About.AppLog.Say("Aether Online did not start. Click Repair / Reinstall.", "the log-in item did not start: " + bad);
            return false;
        }
        var until = DateTime.UtcNow + _ready;
        while (!_listening(SetupChecks.HelperPort) && DateTime.UtcNow < until) await Task.Delay(_poll < TimeSpan.FromMilliseconds(250) ? _poll : TimeSpan.FromMilliseconds(250), ct);
        ReadLog(raise: false);
        if (!_listening(SetupChecks.HelperPort))
        {
            await _item.StopAsync(ct);
            Failure = "The helper did not answer. See the log, then press Start.";
            return false;
        }
        Running = true;
        _watch = new CancellationTokenSource();
        _ = Watch(_watch.Token);
        return true;
    }

    async Task Watch(CancellationToken ct)
    {
        try
        {
            while (!ct.IsCancellationRequested)
            {
                await Task.Delay(_poll, ct);
                ReadLog(raise: true);
                if (await _item.RunningAsync(ct)) continue;
                if (ct.IsCancellationRequested) return;
                Running = false;
                Failure = "Aether Online stopped. See the log, then press Start.";
                Add("[aether] stopped");
                return;
            }
        }
        catch (OperationCanceledException) { }
    }

    public async Task StopAsync()
    {
        _watch?.Cancel();
        _watch = null;
        if (!Running) return;
        await _item.StopAsync();
        Running = false;
        ReadLog(raise: true);
    }
}
