// Aether Card Manager, GPL-3.0-or-later.
// A set for one adapter: nothing is written to any other one, whichever way leads there, and no build for others has it inside.
using System.Diagnostics;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public class OneAdapterTests
{
    const string Mine = "11:22:33:44:55:66", Other = "00:00:00:00:99:aa";
    const ulong Second = 0x99AA;
    static readonly HomeWifi Wifi = new("Home", "password1");
    static readonly AdapterTimes Fast = new()
    {
        Gone = TimeSpan.FromSeconds(1), Look = TimeSpan.FromMilliseconds(5), Restart = TimeSpan.FromMilliseconds(60), Poll = TimeSpan.FromMilliseconds(5), NetLook = TimeSpan.FromMilliseconds(20),
    };

    sealed class Rig : IAsyncDisposable
    {
        public readonly FakeAdapter A = new();
        public readonly AdapterSession S;
        readonly CancellationTokenSource _stop = new();
        readonly Task _run;
        public Rig(string? address, Action<FakeAdapter> set, string project = OneAdapter.Project, bool told = true)
        {
            set(A);
            var full = AdapterNetTests.Full(70_000, project);
            S = new(A, A, FakeAdapter.Door(), true, Fast, full: full, one: told ? OneAdapter.For(full, address) : null);
            _run = Task.Run(() => S.Run(_stop.Token));
        }
        public async Task<AdapterView> Until(Func<AdapterView, bool> done)
        {
            for (var sw = Stopwatch.StartNew(); sw.Elapsed < TimeSpan.FromSeconds(30); await Task.Delay(5)) if (S.View is var v && done(v)) return v;
            throw new TimeoutException(S.View.ToString());
        }
        public Task<AdapterView> Until(AdapterStep s) => Until(v => v.Step == s);
        public async ValueTask DisposeAsync() { await _stop.CancelAsync(); await _run.WaitAsync(TimeSpan.FromSeconds(30)); }
    }

    [Theory]
    [InlineData("11:22:33:44:55:66", 0x112233445566ul)]
    [InlineData(" 11:22:33:aa:BB:66\r\n", 0x112233aabb66ul)]
    [InlineData(null, null)]
    [InlineData("", null)]
    [InlineData("112233445566", null)]
    [InlineData("11-22-33-44-55-66", null)]
    [InlineData("11:22:33:44:55", null)]
    [InlineData("11:22:33:44:55:66:77", null)]
    [InlineData("11:22:33:44:55:6g", null)]
    [InlineData("11:22:33:44:55: 6", null)]
    [InlineData("00:00:00:00:00:00", null)]
    [InlineData("ff:ff:ff:ff:ff:ff", null)]
    public void The_address_counts_only_in_the_right_form(string? text, ulong? id) => Assert.Equal(id, OneAdapter.Parse(text));

    [Fact]
    public async Task The_right_adapter_is_installed_and_goes_back()
    {
        await using var r = new Rig(Mine, a => a.Now = FakeAdapter.Runs.BlueRetro);
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(AdapterStep.Installed);
        r.S.GoBack();
        await r.Until(AdapterStep.Back);
        Assert.Equal(1, r.A.Backs);
    }

    [Theory]
    [InlineData(Other, true, "made for another adapter")]
    [InlineData(null, true, "doesn't say which")]
    [InlineData("11:22:33", true, "doesn't say which")]
    [InlineData(null, false, "doesn't say which")]          // whoever makes the session forgot it
    public async Task No_other_adapter_gets_a_byte(string? address, bool told, string says)
    {
        await using var r = new Rig(address, a => { a.Now = FakeAdapter.Runs.BlueRetro; a.Version = "v25.04 hw1 saturn"; a.Name = "BlueRetro_hw1_saturn"; }, told: told);      // this version is asked for its name by a write
        var v = await r.Until(AdapterStep.Refused);
        Assert.Contains(says, v.Next);
        r.S.Install(Wifi); r.S.Install(Wifi, v with { AskWifi = true, Adapter = FakeAdapter.Id }); r.S.GoBack(); r.S.Again();
        await Task.Delay(300);
        Assert.Equal((0, 0, null, AdapterStep.Refused), (r.A.Wrote.Count, r.A.Starts, r.A.Taken, r.S.View.Step));
    }

    [Fact]
    public async Task A_kept_press_and_a_choice_lead_to_no_other_adapter()
    {
        await using var r = new Rig(Mine, a => a.Now = FakeAdapter.Runs.BlueRetro);
        await r.Until(AdapterStep.Ready);
        r.A.Found += h => { if (h.Id == Second) r.S.Install(Wifi); };
        r.A.Others = [new(Second, "BlueRetro", -40)];
        await r.Until(AdapterStep.Choose);
        r.S.Choose(Second);
        await r.Until(AdapterStep.Refused);
        r.S.Install(Wifi);
        r.A.Now = FakeAdapter.Runs.Off;
        await Task.Delay(1500);
        Assert.Equal((0, AdapterStep.Refused), (r.A.Wrote.Count, r.S.View.Step));
    }

    [Fact]
    public async Task A_broken_install_goes_on_on_no_other_adapter()
    {
        await using var r = new Rig(Mine, a => { a.Now = FakeAdapter.Runs.BlueRetro; a.BreakAt = 9000; });
        r.A.AtBreak = () => { r.A.Now = FakeAdapter.Runs.Off; r.A.Others = [new(Second, "BlueRetro", -40)]; };
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        await r.Until(v => v.Next.Contains("starting again"));
        await Task.Delay(1500);
        Assert.DoesNotContain(Second, r.A.Wrote);
    }

    [Fact]
    public async Task After_the_way_back_another_adapter_gets_nothing()
    {
        await using var r = new Rig(Mine, a => a.Now = FakeAdapter.Runs.Full);
        await r.Until(AdapterStep.Installed);
        r.S.GoBack();
        r.A.Others = [new(Second, "BlueRetro", -40)];
        await r.Until(v => v.Button != null && v.Step is AdapterStep.Back or AdapterStep.Failed);
        r.A.Now = FakeAdapter.Runs.Off;
        r.S.Again();
        await r.Until(AdapterStep.Refused);
        r.S.Install(Wifi);
        await Task.Delay(300);
        Assert.Empty(r.A.Wrote);
    }

    [Fact]
    public async Task An_adapter_that_calls_itself_something_else_gets_nothing()
    {
        await using var r = new Rig(Other, a => a.Others = [new(Second, "BlueRetro", -40)]);      // heard under the right address, but it says 11:22:…
        Assert.Contains("another adapter", (await r.Until(AdapterStep.Refused)).Next);
        Assert.Equal((true, 0), (r.A.Connects > 0, r.A.Wrote.Count));
    }

    static bool Untouched(FakeAdapter a) => a.Gives == 0 && a.Given == null && a.Fetches == 0 && a.Backs == 0 && a.Asked.Count == 0;

    /// <summary>Another adapter's first program is on the network: before, and while this one is installed.</summary>
    [Theory, InlineData(false), InlineData(true)]
    public async Task Another_ones_first_program_gets_no_firmware_and_no_order(bool later)
    {
        var other = new FakeAdapter { Now = FakeAdapter.Runs.Door, Host = "192.0.2.9", Number = Second - 2 };
        await using var r = new Rig(Mine, a => { a.Now = FakeAdapter.Runs.BlueRetro; if (!later) a.Neighbour = other; });
        await r.Until(AdapterStep.Ready);
        r.S.Install(Wifi);
        if (later) { await r.Until(v => v.Step is AdapterStep.Sending or AdapterStep.Starting); r.A.Neighbour = other; }
        await r.Until(AdapterStep.Installed);
        Assert.Equal((true, true), (Untouched(other), r.A.Given != null));
    }

    [Theory]
    [InlineData(Mine, Second - 2)]          // another one
    [InlineData(Mine, null)]                // it doesn't say
    [InlineData(null, FakeAdapter.Id - 2)]  // the set doesn't say
    public async Task A_first_program_that_is_not_the_right_one_gets_nothing(string? address, ulong? number)
    {
        await using var r = new Rig(address, a => { a.Now = FakeAdapter.Runs.Door; a.Number = number; });
        await Task.Delay(1000);
        r.S.Install(Wifi); r.S.Again();
        await Task.Delay(1000);
        Assert.True(Untouched(r.A), string.Join(" ", r.A.Asked));
    }

    /// <summary>The last place before the network.</summary>
    [Theory]
    [InlineData(FakeAdapter.Id - 2, true, true)]
    [InlineData(Second - 2, false, false)]
    [InlineData(null, false, true)]         // BlueRetro may come back all the same
    public async Task Every_order_goes_through_the_check(ulong? number, bool goes, bool back)
    {
        var a = new FakeAdapter { Now = FakeAdapter.Runs.Door, Number = number };
        var net = new OnlyOneNet(a, new(OneAdapter.Parse(Mine)));
        Assert.Equal(goes, await net.Give(a.Host, AdapterNetTests.Full(70_000, OneAdapter.Project), _ => { }, default) == null);
        foreach (string what in new[] { "fetch", "keep" }) await net.Tell(a.Host, what, default);
        Assert.Equal(goes, a.Asked.Contains("signed") && a.Asked.Contains("fetch") && a.Asked.Contains("keep"));
        if (!goes) Assert.Empty(a.Asked);
        a = new() { Now = FakeAdapter.Runs.Door, Number = number };
        Assert.Equal(back, await new OnlyOneNet(a, new(OneAdapter.Parse(Mine))).Tell(a.Host, "back", default) == null);
        Assert.Equal(back ? 1 : 0, a.Backs);
    }

    [Theory]
    [InlineData("AETHER!1 112233445564", 0x112233445564ul)]
    [InlineData("AETHER!1 11223344556", null)]
    [InlineData("AETHER!1 11223344556g", null)]
    [InlineData("AETHER!2 112233445564", null)]
    public async Task The_number_is_asked_for_as_the_first_program_says_it(string says, ulong? number)
    {
        using var u = new System.Net.Sockets.UdpClient(new System.Net.IPEndPoint(System.Net.IPAddress.Loopback, 0));
        using var stop = new CancellationTokenSource();
        int asked = 0;
        var answers = Task.Run(async () =>
        {
            try
            {
                while (true)
                {
                    var q = await u.ReceiveAsync(stop.Token);
                    if (System.Text.Encoding.ASCII.GetString(q.Buffer) == "AETHER?1" && ++asked > 1)        // the first one gets lost
                        await u.SendAsync(System.Text.Encoding.ASCII.GetBytes(says), q.RemoteEndPoint, stop.Token);
                }
            }
            catch (OperationCanceledException) { }
        });
        Assert.Equal(number, await AdapterNet.Who("127.0.0.1", ((System.Net.IPEndPoint)u.Client.LocalEndPoint!).Port, default));
        await stop.CancelAsync(); await answers;
    }

    /// <summary>The last place before the air, whatever calls it.</summary>
    [Theory, InlineData(Mine, true), InlineData(Other, false), InlineData(null, false)]
    public async Task Every_write_goes_through_the_check(string? address, bool goes)
    {
        var a = new FakeAdapter { Now = FakeAdapter.Runs.BlueRetro };
        await using var link = await new OnlyOne(a, new(OneAdapter.Parse(address))).Connect(FakeAdapter.Id, default);
        foreach (byte b in new[] { BlueRetroService.GetName, BlueRetroService.UpdateAbort, BlueRetroService.UpdateStart })
            if (goes) await link.Write(BlueRetroService.Command, new[] { b }, default);
            else await Assert.ThrowsAsync<InvalidOperationException>(() => link.Write(BlueRetroService.Command, new[] { b }, default));
        Assert.Equal((goes ? 3 : 0, goes ? 1 : 0), (a.Wrote.Count, a.Starts));
    }

    [Fact]
    public async Task The_set_for_everybody_asks_for_no_address()
    {
        await using var r = new Rig(null, a => a.Now = FakeAdapter.Runs.BlueRetro, "aether-wifi-adapter");
        await r.Until(AdapterStep.Ready);
    }

    [Theory]
    [InlineData("", "aether-wifi-adapter", false, "", true)]
    [InlineData("for the first tester", "aether-wifi-adapter", false, "", true)]
    [InlineData("for my adapter", "aether-wifi-adapter", false, "", false)]
    [InlineData("", "aether-wifi-adapter-one", false, "", false)]
    [InlineData("", "aether-wifi-adapter", true, "", false)]
    [InlineData("for my adapter", "aether-wifi-adapter-one", true, "-p:AdapterOne=yes", true)]
    public async Task A_build_for_others_never_has_such_a_set(string who, string project, bool address, string more, bool builds)
    {
        string d = Directory.CreateTempSubdirectory("adapter-set-").FullName;
        try
        {
            if (who != "") File.WriteAllText(Path.Combine(d, "for.txt"), who);
            var full = AdapterNetTests.Full(0x2000, project);
            File.WriteAllBytes(Path.Combine(d, "full.bin"), full.Image);
            if (address) File.WriteAllText(Path.Combine(d, "address.txt"), Mine);
            var p = new ProcessStartInfo("dotnet") { RedirectStandardOutput = true, RedirectStandardError = true };
            foreach (var x in new[] { "msbuild", Repo.P("manager/VibeMenuCardManager.Core/VibeMenuCardManager.Core.csproj"), "-t:AdapterSetCheck", "-nologo", "-nodeReuse:false", "-p:AdapterFiles=" + d, more }) if (x != "") p.ArgumentList.Add(x);
            using var run = Process.Start(p)!;
            var err = run.StandardError.ReadToEndAsync();
            string said = await run.StandardOutput.ReadToEndAsync() + await err;
            await run.WaitForExitAsync();
            Assert.Equal((builds, !builds), (run.ExitCode == 0, said.Contains("a set for one adapter")));
        }
        finally { Directory.Delete(d, true); }
    }
}
