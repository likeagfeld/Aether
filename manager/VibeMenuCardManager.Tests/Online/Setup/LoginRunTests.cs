// Aether Card Manager, GPL-3.0-or-later.
// What the Card Manager's Start and Stop do on a Mac or on Linux, where the log-in item (not the Card Manager) runs the
// helper and the tunnel: Start writes the chosen modem port for the runner and starts the item, Stop stops it, and a
// Card Manager that opens while it already runs takes it up without restarting anything. The log shown is the
// runner's own file. A fake process runner stands in for systemctl.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class LoginRunTests : IDisposable
{
    readonly string _home = Path.Combine(Path.GetTempPath(), "aether-lrun-" + Guid.NewGuid().ToString("N")[..8]);
    string Root => Path.Combine(_home, "aether-netlink");
    public void Dispose() { if (Directory.Exists(_home)) Directory.Delete(_home, true); }

    bool _active, _up;
    string? _startFails;
    readonly List<string> _ran = [];

    LoginItem Item() => new(new LocalSetupTests.FakeRunner((file, args, _) =>
    {
        _ran.Add(string.Join(' ', args.Skip(1)));
        if (args.Contains("start")) { if (_startFails != null) return new(1, "", _startFails); _active = true; }
        if (args.Contains("stop")) _active = _up = false;
        if (args.Contains("is-active")) return new(_active ? 0 : 3, "", "");
        return new(0, "", "");
    }), LoginKind.SystemdUser, Root, _home, Path.Combine(_home, ".config"));

    LoginRun Run(string port = "/dev/ttyACM0") =>
        new(Item(), Root, port, _ => _up, pollEvery: TimeSpan.FromMilliseconds(20), readyWait: TimeSpan.FromMilliseconds(300));

    void Log(params string[] lines)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(OwnTunnel.LogPath(Root))!);
        File.AppendAllText(OwnTunnel.LogPath(Root), string.Concat(lines.Select(l => l + "\n")));
    }

    static async Task Until(Func<bool> ok)
    {
        for (int i = 0; i < 200 && !ok(); i++) await Task.Delay(20);
        Assert.True(ok());
    }

    [Fact]
    public async Task Start_writes_the_port_for_the_runner_and_starts_the_login_item()
    {
        _up = true;
        var r = Run("/dev/ttyUSB0");
        Assert.True(await r.StartAsync());
        Assert.True(r.Running);
        Assert.Equal("/dev/ttyUSB0\n", File.ReadAllText(Path.Combine(Root, "port")));
        Assert.Contains("start aether-online.service", _ran);
        Assert.Equal(["online"], r.Names);
        await r.StopAsync();
        Assert.False(r.Running);
        Assert.False(_active);
        Assert.Null(r.Failure);
    }

    [Fact]
    public async Task A_login_item_that_is_already_running_is_taken_up_as_it_is()
    {
        _active = _up = true;
        Log("2026-12-23 10:00:00 [aether] starting", "2026-12-23 10:00:01 [helper] up");
        var r = Run();
        Assert.True(await r.StartAsync());
        Assert.DoesNotContain(_ran, c => c.StartsWith("restart") || c.StartsWith("stop"));
        Assert.Equal(["2026-12-23 10:00:00 [aether] starting", "2026-12-23 10:00:01 [helper] up"], r.Lines());
        await r.StopAsync();
    }

    [Fact]
    public async Task A_helper_that_never_answers_is_stopped_and_said()
    {
        var r = Run();
        Assert.False(await r.StartAsync());
        Assert.False(r.Running);
        Assert.Equal("The helper did not answer. See the log, then press Start.", r.Failure);
        Assert.False(_active);
    }

    [Fact]
    public async Task A_login_item_the_computer_will_not_start_is_said_in_its_own_words()
    {
        _startFails = "Failed to start aether-online.service: Unit not found.";
        var r = Run();
        Assert.False(await r.StartAsync());
        Assert.Equal("Aether Online did not start. Click Repair / Reinstall.", r.Failure);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains("Unit not found"));
    }

    [Fact]
    public async Task New_log_lines_are_passed_on_as_they_are_written()
    {
        _up = true;
        var r = Run();
        var got = new List<string>();
        r.Line += l => { lock (got) got.Add(l); };
        Assert.True(await r.StartAsync());
        Log("2026-12-23 10:00:02 [tunnel] Modem found at /dev/ttyACM0");
        await Until(() => { lock (got) return got.Contains("2026-12-23 10:00:02 [tunnel] Modem found at /dev/ttyACM0"); });
        Assert.Contains("2026-12-23 10:00:02 [tunnel] Modem found at /dev/ttyACM0", r.Lines());
        await r.StopAsync();
    }

    [Fact]
    public async Task A_login_item_that_stops_by_itself_is_noticed_and_said()
    {
        _up = true;
        var r = Run();
        string? last = null;
        r.Line += l => last = l;
        Assert.True(await r.StartAsync());
        _active = _up = false;
        await Until(() => !r.Running);
        Assert.Equal("Aether Online stopped. See the log, then press Start.", r.Failure);
        await Until(() => last == "[aether] stopped");
    }
}
