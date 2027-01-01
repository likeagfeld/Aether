// Aether Card Manager, GPL-3.0-or-later.
// The way out by short starts: the right number for the firmware that is installed, there before anything is sent and when the
// adapter doesn't answer, and no install without it.
using System.Diagnostics;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public class WayHomeTests
{
    const string Plain = "aether-wifi-adapter", One = "aether-wifi-adapter-one";
    const string Five = "If something goes wrong: switch the Saturn on for 5 seconds and off for 5 seconds, five times. Then leave it on for a minute: BlueRetro is back.\nOtherwise leave it on for at least 20 seconds each time.";
    const string Three = "If something goes wrong: switch the Saturn on for 5 seconds and off for 5 seconds, three times. Then leave it on for a minute: your firmware 0.2.0 is back.\nOtherwise leave it on for at least 20 seconds each time.";
    static readonly AdapterTimes Fast = new()
    {
        Gone = TimeSpan.FromMilliseconds(400), Look = TimeSpan.FromMilliseconds(5), Restart = TimeSpan.FromMilliseconds(60), Home = TimeSpan.FromMilliseconds(150),
        Poll = TimeSpan.FromMilliseconds(5), NetLook = TimeSpan.FromMilliseconds(20), Hint = TimeSpan.FromMilliseconds(100),
    };

    /// <summary>One session, from the search to where <paramref name="end"/> is true; what it showed on the way.</summary>
    static async Task<List<AdapterView>> Run(FakeAdapter a, FullFirmware? full, Func<AdapterView, bool> end, bool install = true)
    {
        var seen = new List<AdapterView>();
        using var stop = new CancellationTokenSource();
        var s = new AdapterSession(a, a, FakeAdapter.Door(), true, Fast, full: full, one: OneAdapter.For(full, full?.Project == One ? "11:22:33:44:55:66" : null));
        s.Changed += v => { lock (seen) seen.Add(v); };
        var run = Task.Run(() => s.Run(stop.Token));
        bool asked = false;
        try
        {
            for (var sw = Stopwatch.StartNew(); !end(s.View); await Task.Delay(5))
            {
                if (install && !asked && s.View.Step == AdapterStep.Ready) { asked = true; s.Install(new("Home", "password1")); }
                if (sw.Elapsed > TimeSpan.FromSeconds(60)) throw new TimeoutException(s.View.ToString());
            }
        }
        finally { await stop.CancelAsync(); await run.WaitAsync(TimeSpan.FromSeconds(10)); }
        lock (seen) return [.. seen];
    }

    [Theory]
    [InlineData(Plain, Five)]
    [InlineData(One, Three)]
    public async Task Said_before_during_and_after_the_install(string project, string says)
    {
        var seen = await Run(new() { Now = FakeAdapter.Runs.BlueRetro }, AdapterNetTests.Full(70_000, project), v => v.Step == AdapterStep.Installed);
        foreach (var step in new[] { AdapterStep.Ready, AdapterStep.Sending, AdapterStep.Starting, AdapterStep.Loading, AdapterStep.Installed })
        {
            Assert.Contains(seen, v => v.Step == step);
            Assert.All(seen.Where(v => v.Step == step), v => Assert.Equal(says, v.WayHome));
        }
    }

    [Theory]
    [InlineData(Plain, Five)]
    [InlineData(One, Three)]
    public async Task Said_when_nothing_answers(string project, string says)
    {
        var full = AdapterNetTests.Full(70_000, project);
        await Run(new() { Now = FakeAdapter.Runs.Off }, full, v => v.Step == AdapterStep.Searching && v.WayHome == says, install: false);
        // sent and restarted, but never on the WiFi
        await Run(new() { Now = FakeAdapter.Runs.BlueRetro, Boot = TimeSpan.FromSeconds(30) }, full, v => v.Line.Contains("isn't on your WiFi yet") && v.WayHome == says);
    }

    [Fact]
    public async Task What_the_button_can_do_is_said_before_the_install()
    {
        var seen = await Run(new() { Now = FakeAdapter.Runs.BlueRetro }, AdapterNetTests.Full(70_000), v => v.Step == AdapterStep.Ready, install: false);
        Assert.EndsWith("\n" + AdapterSession.Button, seen[^1].Next);
        Assert.Contains("only while a program is running", AdapterSession.Button);
    }

    [Fact]
    public async Task Not_said_about_a_firmware_this_window_did_not_install()
    {
        var seen = await Run(new() { Now = FakeAdapter.Runs.Full }, AdapterNetTests.Full(70_000), v => v.Step == AdapterStep.Installed, install: false);
        Assert.Equal("", seen[^1].WayHome);
    }

    [Theory]
    [InlineData("aether-wifi-adapter-two", null)]           // unknown
    [InlineData("", null)]
    [InlineData(Plain, One)]                                // the signed text and the image don't agree
    [InlineData(One, Plain)]
    [InlineData(null, null)]                                // none at all
    public async Task A_firmware_without_a_known_way_home_is_not_installed(string? project, string? signedFor)
    {
        var full = project == null ? null : AdapterNetTests.Full(70_000, project, signedFor);
        var a = new FakeAdapter { Now = FakeAdapter.Runs.BlueRetro };
        var v = (await Run(a, full, x => x.Step is AdapterStep.Refused or AdapterStep.Installed))[^1];
        Assert.Equal((AdapterStep.Refused, "", false, 0), (v.Step, v.WayHome, v.AskWifi, a.Starts));
        Assert.Contains("doesn't know the firmware", v.Next);
        if (full == null) return;
        a = new() { Now = FakeAdapter.Runs.Door };          // and not handed to a first program that is already there
        v = (await Run(a, full, x => x.Step is AdapterStep.Failed or AdapterStep.Installed))[^1];
        Assert.Equal((AdapterStep.Failed, "", true, 0), (v.Step, v.WayHome, v.CanGoBack, a.Gives));
    }

    static readonly string[] Words = ["zero", "one", "two", "three", "four", "five", "six", "seven"];

    /// <summary>The number in the sentence is the adapter's own. AETHER_ADAPTER_SOURCE: the firmware's source folder.</summary>
    [SkippableTheory]
    [InlineData(Plain)]
    [InlineData(One)]
    public void The_number_is_the_one_the_firmware_counts_to(string project)
    {
        var (file, counts) = project == Plain
            ? ("components/aedoor/dg_core.c", @"if \(c\.unsure >= (\d+)\) \{\s*info->why = DG_GAVE_UP;")
            : ("rehearse/chooser/ch_core.c", @"if \(h\.unsure >= (\d+)\) \{\s*i->why = CH_ASKED;");
        var way = WayHome.For(project)!;
        Assert.Contains($", {Words[way.Starts]} times.", way.Text);
        Assert.Single(Words.Skip(2), w => way.Text.Contains(w + " times"));
        string? src = Environment.GetEnvironmentVariable("AETHER_ADAPTER_SOURCE");
        Skip.If(string.IsNullOrEmpty(src), "AETHER_ADAPTER_SOURCE is not set");
        Assert.Equal(way.Starts, int.Parse(Assert.Single(Regex.Matches(File.ReadAllText(Path.Combine(src!, file)), counts)).Groups[1].Value));
    }

    /// <summary>The number by which the first program says "three starts failed" is counted out of its own list.</summary>
    [SkippableFact]
    public void Failed_starts_have_the_number_the_firmware_gives_them()
    {
        string? src = Environment.GetEnvironmentVariable("AETHER_ADAPTER_SOURCE");
        Skip.If(string.IsNullOrEmpty(src), "AETHER_ADAPTER_SOURCE is not set");
        var list = Assert.Single(Regex.Matches(File.ReadAllText(Path.Combine(src!, "components/aedoor/dg_core.h")), @"typedef enum \{([\w\s,]+)\} dg_why;")).Groups[1].Value;
        Assert.Equal("DG_FAILED_STARTS", list.Split(',')[AdapterNet.StartsFailed].Trim());
    }
}
