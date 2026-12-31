// Aether Card Manager, GPL-3.0-or-later.
// The adapter window's work against the stand-in: found whichever comes first, retried by itself, nothing written to what is not
// known, a broken transfer begun again, and the way back.
using System.Diagnostics;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public class AdapterSessionTests
{
    static readonly AdapterTimes Fast = new()
    {
        Gone = TimeSpan.FromMilliseconds(400), Look = TimeSpan.FromMilliseconds(5), Connect = TimeSpan.FromSeconds(5), Answer = TimeSpan.FromSeconds(5),
        Erase = TimeSpan.FromSeconds(5), Restart = TimeSpan.FromMilliseconds(60), Home = TimeSpan.FromSeconds(10), Poll = TimeSpan.FromMilliseconds(5),
        NetLook = TimeSpan.FromMilliseconds(20), Hint = TimeSpan.FromMilliseconds(100),
    };
    static readonly HomeWifi Wifi = new("Home", "password1");

    sealed class Rig : IAsyncDisposable
    {
        public readonly FakeAdapter A = new();
        public readonly AdapterSession S;
        public readonly List<AdapterView> Seen = [];
        readonly CancellationTokenSource _stop = new();
        readonly Task _run;
        public Rig(Action<FakeAdapter>? set = null, bool open = true, FullFirmware? full = null)
        {
            set?.Invoke(A);
            S = new(A, A, FakeAdapter.Door(), open, Fast, full: full ?? AdapterNetTests.Full(70_000));
            S.Changed += v => { lock (Seen) Seen.Add(v); };
            _run = Task.Run(() => S.Run(_stop.Token));
        }
        public async Task<AdapterView> Until(AdapterStep step, Func<AdapterView, bool>? also = null)
        {
            for (var sw = Stopwatch.StartNew(); sw.Elapsed < TimeSpan.FromSeconds(30); await Task.Delay(5))
                if (S.View is { } v && v.Step == step && also?.Invoke(v) != false) return v;
            throw new TimeoutException($"waited for {step}, shows {S.View}");
        }
        public async ValueTask DisposeAsync() { await _stop.CancelAsync(); await _run.WaitAsync(TimeSpan.FromSeconds(10)); }
    }

    [Fact]
    public async Task Found_when_the_window_is_first_and_when_the_adapter_is_first()
    {
        await using (var r = new Rig())
        {
            await r.Until(AdapterStep.Searching);
            await Task.Delay(50);
            r.A.Now = FakeAdapter.Runs.BlueRetro;
            Assert.True((await r.Until(AdapterStep.Ready)).AskWifi);
        }
        await using (var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro))
            Assert.Contains("v1.8.3", (await r.Until(AdapterStep.Ready)).Line);
    }

    [Fact]
    public async Task Refused_connections_are_tried_again_and_only_Connecting_is_shown()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.RefuseConnects = 4; });
        await r.Until(AdapterStep.Ready);
        Assert.Equal(5, r.A.Connects);
        lock (r.Seen) Assert.All(r.Seen, v => Assert.Contains(v.Step, new[] { AdapterStep.Searching, AdapterStep.Connecting, AdapterStep.Ready }));
    }

    [Fact]
    public async Task Installs_all_the_way_and_goes_back()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro);
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Installed);
        Assert.Equal("Home", r.A.WifiName);
        Assert.Equal((1, 1, 0), (r.A.Starts, r.A.Gives, r.A.Fetches));
        Assert.True(v.CanGoBack);
        Assert.Equal("http://192.0.2.7/", v.Page);
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
        Assert.Equal((1, FakeAdapter.Runs.BlueRetro), (r.A.Backs, r.A.Now));
        r.S.Again();
        await r.Until(AdapterStep.Ready);
    }

    [Fact]
    public async Task The_firmware_this_app_brings_is_handed_over_and_tried_again_and_nothing_is_fetched()
    {
        var full = AdapterNetTests.Full(70_000);
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.RefuseGives = 1; }, full: full);
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);
        Assert.Equal((2, 0), (r.A.Gives, r.A.Fetches));
        Assert.Equal(full.Image, r.A.Given);
        lock (r.Seen) Assert.Contains(r.Seen, v => v.Step == AdapterStep.Loading && v.Progress == 0.5);
    }

    [Fact]
    public async Task An_adapter_that_hands_itself_back_names_the_button_and_nothing_is_sent_by_itself()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.HandsBack = true; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Failed);
        Assert.Equal("BlueRetro is back.", v.Line);
        Assert.Contains("30 seconds", v.Next);
        await Task.Delay(100);
        Assert.Equal((1, FakeAdapter.Runs.BlueRetro), (r.A.Starts, r.A.Now));
    }

    [Fact]
    public async Task A_broken_transfer_leaves_BlueRetro_and_begins_again_by_itself()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.BreakAt = 9000; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);
        Assert.Equal(2, r.A.Starts);
        Assert.Equal(FakeAdapter.Door().With(Wifi), r.A.Taken);      // whole, from byte 0
    }

    [Fact]
    public async Task A_file_the_adapter_refuses_is_not_taken_for_installed()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.RefuseFiles = 3; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        Assert.Contains("BlueRetro is still there", (await r.Until(AdapterStep.Failed)).Next);
        Assert.Equal((3, FakeAdapter.Runs.BlueRetro), (r.A.Starts, r.A.Now));
        r.S.Again();
        await r.Until(AdapterStep.Ready);
    }

    [Theory]                    // WiFi counts bytes, not letters: 32 for the name, 8 to 63 for the password, or none
    [InlineData("", 8, false)]
    [InlineData("1234567890123456789012345678901", 8, true)]
    [InlineData("12345678901234567890123456789012", 8, true)]
    [InlineData("123456789012345678901234567890123", 8, false)]
    [InlineData("\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9", 8, true)]
    [InlineData("\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9\u00e9", 8, false)]
    [InlineData("Home", 0, true)]
    [InlineData("Home", 7, false)]
    [InlineData("Home", 63, true)]
    [InlineData("Home", 64, false)]
    public void Only_a_wifi_the_adapter_can_use_is_taken(string name, int password, bool good) =>
        Assert.Equal(good, HomeWifi.Problem(name, new string('p', password)) is null);

    [Theory]
    [InlineData("v1.8.3 hw2 saturn", "", "HW2")]
    [InlineData("v1.8.3 hw1 n64", "", "Saturn version")]
    [InlineData("v9.9 hw1 saturn", "", "hasn't been tested")]
    [InlineData("v25.04 hw1 saturn", "BlueRetro_hw1_universal", "hasn't been tested")]
    public async Task Another_board_or_version_gets_one_sentence_and_no_write(string version, string name, string says)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Version = version; a.Name = name; });
        var v = await r.Until(AdapterStep.Refused);
        Assert.Contains(says, v.Next);
        Assert.False(v.AskWifi);
        r.S.Install(Wifi);
        await Task.Delay(100);
        Assert.Equal((0, AdapterStep.Refused), (r.A.Starts, r.S.View.Step));
    }

    [Fact]
    public async Task Closed_for_players_nothing_can_be_installed()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro, open: false);
        Assert.Contains("isn't open yet", (await r.Until(AdapterStep.Refused)).Next);
        r.S.Install(Wifi);
        await Task.Delay(100);
        Assert.Equal(0, r.A.Starts);
    }

    [Fact]
    public async Task Several_adapters_ask_once_and_the_chosen_one_is_used()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Others.Add(new(0x99AA, "BlueRetro", -70)); });
        var v = await r.Until(AdapterStep.Choose, x => x.Choices!.Count == 2);
        Assert.Equal(0, r.A.Connects);
        Assert.Contains("nearest", v.Choices!.Single(c => c.Id == FakeAdapter.Id).Text);
        r.S.Choose(FakeAdapter.Id);
        await r.Until(AdapterStep.Ready);
    }

    [Fact]
    public async Task Bluetooth_off_or_missing_says_so_and_goes_on_by_itself()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Radio = RadioState.None; });
        Assert.Equal("This PC has no Bluetooth.", (await r.Until(AdapterStep.NoBluetooth)).Line);
        r.A.Radio = RadioState.Off;
        await r.Until(AdapterStep.NoBluetooth, v => v.Next.StartsWith("Turn Bluetooth on in Windows."));
        r.A.Radio = RadioState.On;
        await r.Until(AdapterStep.Ready);
    }

    [Fact]
    public async Task The_saturn_switched_off_while_connected_is_noticed_and_found_again()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro);
        await r.Until(AdapterStep.Ready);
        r.A.Now = FakeAdapter.Runs.Off; r.A.Drop();
        await r.Until(AdapterStep.Searching);
        r.A.Now = FakeAdapter.Runs.BlueRetro;
        await r.Until(AdapterStep.Ready);
    }

    [Fact]
    public void The_password_is_never_in_what_a_log_would_print() => Assert.DoesNotContain("password1", Wifi.ToString());
}
