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
        Gone = TimeSpan.FromMilliseconds(400), Look = TimeSpan.FromMilliseconds(5), Connect = TimeSpan.FromSeconds(20), Answer = TimeSpan.FromSeconds(20),
        Erase = TimeSpan.FromSeconds(20), Restart = TimeSpan.FromMilliseconds(60), Home = TimeSpan.FromSeconds(20), Poll = TimeSpan.FromMilliseconds(5),
        NetLook = TimeSpan.FromMilliseconds(20), Hint = TimeSpan.FromMilliseconds(100), FullStart = TimeSpan.FromSeconds(20),
    };
    /// <summary>An adapter that is there isn't taken for gone on a PC that is slow for a while.</summary>
    static readonly AdapterTimes Steady = Fast with { Gone = TimeSpan.FromSeconds(3) };
    static readonly HomeWifi Wifi = new("Home", "password1");

    sealed class Rig : IAsyncDisposable
    {
        public readonly FakeAdapter A = new();
        public readonly AdapterSession S;
        public readonly List<AdapterView> Seen = [];
        readonly List<long> _when = [];
        readonly CancellationTokenSource _stop = new();
        readonly Task _run;
        public Rig(Action<FakeAdapter>? set = null, bool open = true, FullFirmware? full = null, AdapterTimes? times = null)
        {
            set?.Invoke(A);
            S = new(A, A, FakeAdapter.Door(), open, times ?? Fast, full: full ?? AdapterNetTests.Full(70_000));
            S.Changed += v => { lock (Seen) { Seen.Add(v); _when.Add(Stopwatch.GetTimestamp()); } };
            _run = Task.Run(() => S.Run(_stop.Token));
        }
        public async Task<AdapterView> Until(AdapterStep step, Func<AdapterView, bool>? also = null)
        {
            for (var sw = Stopwatch.StartNew(); sw.Elapsed < TimeSpan.FromSeconds(60); await Task.Delay(5))
                if (S.View is { } v && v.Step == step && also?.Invoke(v) != false) return v;
            string seen; lock (Seen) seen = string.Join("\n", Seen.TakeLast(12).Select(v => $"  {v.Step}: {v.Line} {v.Next}"));
            throw new TimeoutException($"waited for {step}, shows {S.View}\nruns {A.Now}, silent {A.Silent}, asked {string.Join(" ", A.Asked)}\n{seen}");
        }
        /// <summary>Was shown, also when it is gone again by the time this is read: a page that stays only for a moment. Returns when.</summary>
        public async Task<long> Saw(AdapterStep step, Func<AdapterView, bool>? also = null)
        {
            for (var sw = Stopwatch.StartNew(); sw.Elapsed < TimeSpan.FromSeconds(60); await Task.Delay(5))
                lock (Seen) if (Seen.FindIndex(v => v.Step == step && also?.Invoke(v) != false) is >= 0 and var i) return _when[i];
            throw new TimeoutException($"never showed {step}, shows {S.View}");
        }
        public async ValueTask DisposeAsync() { await _stop.CancelAsync(); await _run.WaitAsync(TimeSpan.FromSeconds(60)); }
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
        Assert.Equal(["signed", "image", "image", "image", "keep", "door", "back"], r.A.Asked);      // the full firmware itself can't go back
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
        lock (r.Seen) Assert.Contains(r.Seen, v => v.Step == AdapterStep.Loading && v.Progress is > 0 and < 1);
    }

    [Theory]
    [InlineData(true, "You can play. Version 0.1.3 is out. To get it, put BlueRetro back, then install again with the newest Card Manager.")]
    [InlineData(false, "Version 0.1.3 is out. The adapter installs it by itself when nobody plays.")]
    public async Task A_newer_version_is_said_only_when_the_adapter_names_one(bool beside, string says)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Beside = beside; a.KnowsDoor = true; a.Update = "0.1.3"; });
        Assert.Equal(says, (await r.Until(AdapterStep.Installed)).Next);
        r.A.Update = "";
        r.S.Again();
        await r.Until(AdapterStep.Installed, v => v.Next == "You can play. Its settings are on its own page.");
    }

    [Fact]
    public async Task With_a_password_the_way_back_is_shown_and_the_password_is_named()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Password = true; });
        Assert.True((await r.Until(AdapterStep.Installed)).CanGoBack);
        r.S.GoBack();
        Assert.StartsWith(AdapterNet.HasPassword, (await r.Until(AdapterStep.Failed)).Next);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Put_on_with_a_cable_there_is_no_way_back_and_looking_changes_nothing(bool knowsDoor)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Beside = false; a.KnowsDoor = knowsDoor; a.FullVersion = "0.2.0"; });
        var v = await r.Until(AdapterStep.Installed);
        Assert.Equal((false, "Your adapter is ready (version 0.2.0)."), (v.CanGoBack, v.Line));
        r.S.GoBack();
        await Task.Delay(100);
        Assert.Equal((FakeAdapter.Runs.Full, 0), (r.A.Now, r.A.Asked.Count));
    }

    [Theory]
    [InlineData(false, true, "after the game")]
    [InlineData(true, false, "has a password")]
    public async Task A_full_firmware_that_says_no_is_quoted_and_Try_again_goes_on_with_the_way_back(bool password, bool online, string says)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Password = password; a.Online = online; });
        Assert.True((await r.Until(AdapterStep.Installed)).CanGoBack);
        r.S.GoBack();
        var v = await r.Until(AdapterStep.Failed);
        Assert.Contains(says, v.Next);
        Assert.Contains("once more", v.Next);
        Assert.Equal((FakeAdapter.Runs.Full, 0), (r.A.Now, r.A.Backs));
        r.A.Password = r.A.Online = false;
        r.S.Again();
        await r.Until(AdapterStep.Back);
        Assert.Equal(1, r.A.Backs);
    }

    [Fact]
    public async Task A_first_program_that_comes_late_is_asked_when_it_is_there()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.DoorIsLate = true; }, times: Fast with { Home = TimeSpan.FromSeconds(3) });
        await r.Until(AdapterStep.Installed);
        r.S.GoBack();
        Assert.Contains("didn't answer", (await r.Until(AdapterStep.Failed)).Next);
        r.A.Silent = false;
        r.S.Again();
        await r.Until(AdapterStep.Back);
        Assert.Equal(["door", "back"], r.A.Asked);
    }

    [Fact]
    public async Task A_press_at_the_very_moment_the_sentence_appears_counts()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Online = true; });
        await r.Until(AdapterStep.Installed);
        r.S.Changed += v => { if (v.Step == AdapterStep.Failed) { r.A.Online = false; r.S.Again(); } };
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
    }

    [Theory]
    [InlineData(false, false)]
    [InlineData(false, true)]
    [InlineData(true, false)]
    [InlineData(true, true)]
    public async Task A_press_is_seen_at_once_also_when_the_adapter_is_slow_to_answer(bool failedStarts, bool answersFirst)
    {
        await using var r = new Rig(a => { a.Now = failedStarts ? FakeAdapter.Runs.BlueRetro : FakeAdapter.Runs.Full; a.AfterKeep = FakeAdapter.Runs.Door; a.NobodyAfter = TimeSpan.FromSeconds(2); });
        if (failedStarts) { await r.Until(AdapterStep.Ready); r.S.Install(Wifi); await r.Until(AdapterStep.Failed); }
        else await r.Until(AdapterStep.Installed);
        r.A.Silent = true;
        await Task.Delay(50);
        int from; lock (r.Seen) from = r.Seen.Count;
        r.S.GoBack();
        int pressed; lock (r.Seen) pressed = r.Seen.Count;
        Assert.True(pressed > from);                // before GoBack returned: nobody had to answer for it
        var v = await r.Until(AdapterStep.Failed);
        Assert.Contains("didn't answer", v.Next);
        lock (r.Seen)
        {
            Assert.Equal([AdapterStep.GoingBack, AdapterStep.Failed], r.Seen.Skip(from).Select(x => x.Step));       // and the button doesn't come back in between
            Assert.Equal((false, null), (r.Seen[from].CanGoBack, r.Seen[from].Button));
            from = r.Seen.Count;
        }
        if (answersFirst) r.A.Silent = false;       // then the window may be a step further before the next line here runs,
        r.S.Again();
        if (answersFirst) await r.Until(AdapterStep.GoingBack, _ => { lock (r.Seen) return r.Seen.Count > from + 1; });
        else Assert.Equal((AdapterStep.Searching, null), (r.S.View.Step, r.S.View.Button));      // else it can't be
        r.A.Silent = false;
        await r.Until(AdapterStep.Back);
        Assert.Equal(1, r.A.Backs);
        lock (r.Seen)
        {
            Assert.Equal(AdapterStep.Searching, r.Seen[from].Step);      // the press itself, whatever came after
            Assert.All(r.Seen.Skip(from).SkipLast(1), x => Assert.Equal((false, null), (x.CanGoBack, x.Button)));
        }
    }

    [Fact]
    public async Task A_second_press_is_not_kept_for_later()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.Full);
        await r.Until(AdapterStep.Installed);
        r.S.GoBack();
        await Task.Delay(50);
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
        r.A.Now = FakeAdapter.Runs.Full;
        await Task.Delay(500);                      // its BlueRetro is out of reach
        r.S.Again();
        r.S.Again();
        await r.Until(AdapterStep.Installed);
        await Task.Delay(200);
        Assert.Equal((AdapterStep.Installed, 1, FakeAdapter.Runs.Full), ((await r.Until(AdapterStep.Installed)).Step, r.A.Backs, r.A.Now));
    }

    [Fact]
    public async Task While_the_full_firmware_is_being_started_there_is_no_way_back_to_press_and_the_start_is_waited_for()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.NobodyAfter = TimeSpan.FromMilliseconds(300); a.Boot = TimeSpan.FromSeconds(2); });
        bool? offered = null;
        r.A.AtKeep = () => { offered = r.S.View.CanGoBack; r.S.GoBack(); };
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);           // 2 s of silence: more than two questions without an answer
        await Task.Delay(200);
        Assert.Equal((false, AdapterStep.Installed, 0), (offered, r.S.View.Step, r.A.Backs));
        lock (r.Seen) Assert.DoesNotContain(r.Seen, v => v.Step is AdapterStep.Failed or AdapterStep.GoingBack);
    }

    [Fact]
    public async Task Put_BlueRetro_back_pressed_as_the_sending_begins_ends_the_sending()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.FetchStep = TimeSpan.FromMilliseconds(1500); });
        await r.Until(AdapterStep.Ready);
        r.S.Changed += v => { if (v.Step == AdapterStep.Loading && v.CanGoBack) r.S.GoBack(); };      // the button is there for a moment only
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Back);
        Assert.Equal((1, null), (r.A.Backs, r.A.Given));
        Assert.DoesNotContain("keep", r.A.Asked);
    }

    [Fact]
    public async Task A_way_back_that_was_not_needed_any_more_does_not_undo_the_next_install()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.Full; a.Online = true; });
        await r.Until(AdapterStep.Installed);
        r.S.GoBack();
        await r.Until(AdapterStep.Failed);
        r.A.Now = FakeAdapter.Runs.BlueRetro;
        r.S.Again();
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);
        Assert.Equal(0, r.A.Backs);
    }

    [Fact]
    public async Task A_firmware_that_never_shows_up_is_said_after_the_limit_and_not_before_and_the_window_goes_on()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.AfterKeep = FakeAdapter.Runs.Off; }, times: Fast with { FullStart = TimeSpan.FromMilliseconds(600) });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        long began = await r.Saw(AdapterStep.Loading, v => v.Line.Contains("starting"));
        var v = await r.Until(AdapterStep.Failed);
        Assert.InRange(Stopwatch.GetElapsedTime(began, await r.Saw(AdapterStep.Failed)).TotalMilliseconds, 550, 20_000);
        lock (r.Seen) Assert.DoesNotContain(r.Seen, x => x.Step is (AdapterStep.Starting or AdapterStep.Loading) && x.Next.Contains("off"));
        Assert.Equal(("The new firmware hasn't shown up on your WiFi.", "Switch the Saturn off for 5 seconds, then on again, and leave it on. This window goes on by itself."), (v.Line, v.Next));
        r.A.Now = FakeAdapter.Runs.Full;
        await r.Until(AdapterStep.Installed);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task BlueRetro_back_over_Bluetooth_is_said_at_once_while_the_network_is_still_silent(bool started)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.AfterKeep = FakeAdapter.Runs.Off; a.NobodyAfter = TimeSpan.FromSeconds(4); if (!started) a.FetchStep = TimeSpan.FromSeconds(1); });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Loading, v => v.Line.Contains(started ? "starting" : "loading"));
        await Task.Delay(300);
        r.A.Now = FakeAdapter.Runs.BlueRetro;
        var sw = Stopwatch.StartNew();
        var v = await r.Until(AdapterStep.Failed);
        if (started) Assert.InRange(sw.ElapsedMilliseconds, 0, 3500);       // less than one question nobody answers
        Assert.Equal(("BlueRetro is back.", "Try again"), (v.Line, v.Button));
        Assert.Equal(started ? "The new firmware didn't start. Press Try again to install it once more." : "The install was interrupted. Press Try again.", v.Next);
        r.S.Again();
        Assert.True((await r.Until(AdapterStep.Ready)).AskWifi);
    }

    [Fact]
    public async Task Another_BlueRetro_nearby_is_not_taken_for_this_one()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.AfterKeep = FakeAdapter.Runs.Off; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Loading, v => v.Line.Contains("starting"));
        r.A.Others = [new(0x99, "BlueRetro", -40)];
        await Task.Delay(300);
        Assert.Equal(AdapterStep.Loading, r.S.View.Step);
        r.A.Others = [];
        await Task.Delay(600);      // it is out of reach again
        r.A.Now = FakeAdapter.Runs.Full;
        await r.Until(AdapterStep.Installed);
    }

    [Fact]
    public async Task After_three_failed_starts_the_first_program_is_back_and_the_way_home_is_offered()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.AfterKeep = FakeAdapter.Runs.Door; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Failed);
        Assert.Equal(("The new firmware didn't start.", "Press Put BlueRetro back.", true), (v.Line, v.Next, v.CanGoBack));
        await Task.Delay(100);
        Assert.Single(r.A.Asked, "keep");
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
        Assert.Equal((1, FakeAdapter.Runs.BlueRetro), (r.A.Backs, r.A.Now));
    }

    [Fact]
    public async Task The_version_from_before_is_not_taken_for_the_new_one()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Instead = "0.1.0"; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Failed);
        Assert.Equal(("The new firmware didn't start.", "Version 0.1.0 runs on the adapter, as before. Press Look again.", "Look again"), (v.Line, v.Next, v.Button));
        r.S.Again();
        Assert.Contains("0.1.0", (await r.Until(AdapterStep.Installed)).Line);
    }

    [Fact]
    public async Task A_first_program_that_refuses_the_adapter_says_why_in_a_whole_sentence()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Why = "its chip (revision 3.1) has not been tested yet"; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Failed);
        Assert.Equal("BlueRetro comes back by itself. The reason: its chip (revision 3.1) has not been tested yet.", v.Next);
        Assert.Equal((true, 0), (v.CanGoBack, r.A.Gives));
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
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

    const ulong Second = 0x99AA;

    [Theory, InlineData(0), InlineData(50)]
    public async Task Several_adapters_ask_once_and_the_chosen_one_is_used(int between)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Between = TimeSpan.FromMilliseconds(between); a.Others.Add(new(Second, "BlueRetro", -70)); }, times: Steady);
        var v = await r.Until(AdapterStep.Choose, x => x.Choices!.Count == 2);
        Assert.Equal((0, 0), (r.A.Wrote.Count, r.A.Starts));       // the first one heard may have been connected to and read
        Assert.Contains("nearest", v.Choices!.Single(c => c.Id == FakeAdapter.Id).Text);
        r.S.Choose(FakeAdapter.Id);
        await r.Until(AdapterStep.Ready);
    }

    /// <summary>One adapter is found and connected, then a second one is heard, and Install is pressed in that very moment.</summary>
    static async Task<Rig> Pressed_as_a_second_one_is_heard()
    {
        var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro, times: Steady);
        await r.Until(AdapterStep.Ready);
        int pressed = 0;
        r.A.Found += h => { if (h.Id == Second && Interlocked.Exchange(ref pressed, 1) == 0) r.S.Install(Wifi); };
        r.A.Others = [new(Second, "BlueRetro", -70)];
        await r.Until(AdapterStep.Choose, x => x.Choices!.Count == 2);
        await Task.Delay(200);
        Assert.Equal((1, 0, AdapterStep.Choose), (pressed, r.A.Wrote.Count, r.S.View.Step));
        return r;
    }

    [Fact]
    public async Task A_second_adapter_heard_later_is_asked_about_and_the_first_was_only_read()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro, times: Steady);
        await r.Until(AdapterStep.Ready);
        r.A.Others = [new(Second, "BlueRetro", -70)];
        await r.Until(AdapterStep.Choose, x => x.Choices!.Count == 2);
        await Task.Delay(200);
        Assert.Equal((0, AdapterStep.Choose), (r.A.Wrote.Count, r.S.View.Step));
    }

    [Theory, InlineData(FakeAdapter.Id), InlineData(Second)]
    public async Task Install_pressed_as_a_second_adapter_is_heard_waits_for_the_choice(ulong chosen)
    {
        await using var r = await Pressed_as_a_second_one_is_heard();
        r.S.Choose(chosen);
        var v = await r.Until(AdapterStep.Ready);
        await Task.Delay(300);
        Assert.Equal((0, AdapterStep.Ready), (r.A.Wrote.Count, r.S.View.Step));
        Assert.Equal((true, "Install", chosen), (v.AskWifi, v.Button, v.Adapter));
        Assert.EndsWith("then press Install. BlueRetro stays on the adapter, so you can go back.\n" + AdapterSession.Button, v.Next);
        r.S.Install(Wifi);
        for (var sw = Stopwatch.StartNew(); r.A.Taken == null && sw.Elapsed < TimeSpan.FromSeconds(20);) await Task.Delay(5);
        Assert.NotNull(r.A.Taken);
        Assert.All(r.A.Wrote, id => Assert.Equal(chosen, id));
    }

    [Fact]
    public async Task Install_pressed_as_a_second_adapter_is_heard_is_not_for_the_one_that_is_left_over()
    {
        await using var r = await Pressed_as_a_second_one_is_heard();
        r.A.Now = FakeAdapter.Runs.Off;
        await r.Until(AdapterStep.Ready);
        await Task.Delay(200);
        Assert.Equal((0, AdapterStep.Ready), (r.A.Wrote.Count, r.S.View.Step));
    }

    [Fact]
    public async Task Install_pressed_as_the_adapter_is_switched_off_is_not_for_another_one()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro);
        await r.Until(AdapterStep.Ready);
        r.A.Now = FakeAdapter.Runs.Off; r.A.Drop();
        r.S.Install(Wifi);
        r.A.Others = [new(Second, "BlueRetro", -70)];
        for (var sw = Stopwatch.StartNew(); r.S.View is not { Step: AdapterStep.Ready, Adapter: Second } && !r.A.Wrote.Contains(Second) && sw.Elapsed < TimeSpan.FromSeconds(60);) await Task.Delay(5);
        await Task.Delay(200);
        Assert.DoesNotContain(Second, r.A.Wrote);
    }

    [Fact]
    public async Task Install_pressed_on_the_page_of_another_adapter_writes_nothing()
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro);
        var v = await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi, v with { Adapter = Second });      // the window still shows the page from before
        await Task.Delay(300);
        Assert.Equal((0, AdapterStep.Ready), (r.A.Wrote.Count, (await r.Until(AdapterStep.Ready)).Step));
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);
    }

    [Fact]
    public async Task An_install_that_breaks_off_goes_on_by_itself_on_the_same_adapter_only()
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.BreakAt = 9000; }, times: Steady);
        r.A.AtBreak = () => { r.A.Now = FakeAdapter.Runs.Off; r.A.Others = [new(Second, "BlueRetro", -40)]; };       // only the other one is left
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Saw(AdapterStep.Sending, v => v.Next.Contains("starting again"));
        await Task.Delay(3500);                             // the first one counts as gone by now
        Assert.Equal(AdapterStep.Sending, r.S.View.Step);
        Assert.All(r.A.Wrote, id => Assert.Equal(FakeAdapter.Id, id));
        r.A.Now = FakeAdapter.Runs.BlueRetro;
        for (var sw = Stopwatch.StartNew(); r.A.Taken == null && sw.Elapsed < TimeSpan.FromSeconds(20);) await Task.Delay(5);
        Assert.Equal(FakeAdapter.Door().With(Wifi), r.A.Taken);
        Assert.All(r.A.Wrote, id => Assert.Equal(FakeAdapter.Id, id));
    }

    static FakeAdapter Next(FakeAdapter.Runs now) => new() { Now = now, Host = "192.0.2.8" };

    [Theory, InlineData(FakeAdapter.Runs.Door), InlineData(FakeAdapter.Runs.Full)]
    public async Task Put_BlueRetro_back_is_for_the_adapter_it_was_pressed_for_also_when_another_one_comes(FakeAdapter.Runs other)
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.Full);
        await r.Until(AdapterStep.Installed);
        r.A.Neighbour = Next(other);
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
        Assert.Equal((1, 0), (r.A.Backs, r.A.Neighbour.Asked.Count));
    }

    [Theory, InlineData(FakeAdapter.Runs.Door), InlineData(FakeAdapter.Runs.Full)]
    public async Task Put_BlueRetro_back_pressed_as_the_adapter_is_switched_off_is_not_for_another_one(FakeAdapter.Runs other)
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.Full);
        await r.Until(AdapterStep.Installed);
        r.A.Now = FakeAdapter.Runs.Off;
        r.S.GoBack();
        r.A.Neighbour = Next(other);
        await r.Until(AdapterStep.Failed, v => v.Button == "Try again");
        r.S.Again();
        await r.Until(AdapterStep.Failed, v => v.Line == "This is another adapter than before.");
        await Task.Delay(200);
        Assert.Empty(r.A.Neighbour.Asked);
    }

    [Theory, InlineData(FakeAdapter.Runs.Door), InlineData(FakeAdapter.Runs.Full)]
    public async Task The_second_step_is_not_for_an_adapter_that_was_on_the_network_before(FakeAdapter.Runs other)
    {
        await using var r = new Rig(a => a.Now = FakeAdapter.Runs.BlueRetro, times: Steady);
        await r.Until(AdapterStep.Ready);
        r.A.Neighbour = Next(other);
        r.S.Install(Wifi);
        var v = await r.Until(AdapterStep.Installed);
        Assert.Equal(("http://192.0.2.7/", 1, 0), (v.Page, r.A.Gives, r.A.Neighbour.Asked.Count));
    }

    [Theory, InlineData(5), InlineData(1000)]
    public async Task The_second_step_does_not_move_to_another_adapter_by_itself(int step)
    {
        await using var r = new Rig(a => { a.Now = FakeAdapter.Runs.BlueRetro; a.FetchStep = TimeSpan.FromMilliseconds(step); a.AfterKeep = FakeAdapter.Runs.Off; }, times: Fast with { FullStart = TimeSpan.FromMilliseconds(600) });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Saw(AdapterStep.Loading, v => v.Line.Contains(step == 5 ? "starting" : "loading"));
        if (step != 5) r.A.Now = FakeAdapter.Runs.Off;
        r.A.Neighbour = Next(FakeAdapter.Runs.Door);
        await Task.Delay(1500);
        Assert.Empty(r.A.Neighbour.Asked);
        if (step == 5) return;
        await r.Until(AdapterStep.Failed, v => v.Button == "Go on");
        r.S.Again();
        Assert.Equal("http://192.0.2.8/", (await r.Until(AdapterStep.Installed)).Page);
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
