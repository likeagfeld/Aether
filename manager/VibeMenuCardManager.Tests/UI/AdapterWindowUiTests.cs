// Aether Card Manager, GPL-3.0-or-later.
// File > "Setup WiFi Adapter…", headless: the window searches as soon as it is open, the WiFi is checked before anything is sent, and
// one button installs. The adapter is the stand-in.
using System.Diagnostics;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.LogicalTree;
using VibeMenuCardManager.Core.Adapter;
using VibeMenuCardManager.Tests.Adapter;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class AdapterWindowUiTests
{
    static readonly AdapterTimes Fast = new()
    {
        Look = TimeSpan.FromMilliseconds(5), Restart = TimeSpan.FromMilliseconds(60), Poll = TimeSpan.FromMilliseconds(5), NetLook = TimeSpan.FromMilliseconds(20),
    };

    static async Task Until(Func<bool> done, string what)
    {
        for (var sw = Stopwatch.StartNew(); sw.Elapsed < TimeSpan.FromSeconds(30); await Task.Delay(5)) if (done()) return;
        throw new TimeoutException(what);
    }
    static void Click(Button b) => b.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));

    [Fact]
    public async Task One_button_installs_and_one_puts_BlueRetro_back() => await HeadlessApp.Run(async () =>
    {
        var a = new FakeAdapter { Now = FakeAdapter.Runs.BlueRetro };
        var w = new AdapterWindow(new AdapterSession(a, a, FakeAdapter.Door(), true, Fast, full: AdapterNetTests.Full(70_000)));
        w.Show();
        Assert.True(w.WantAether.IsEffectivelyVisible && w.WantBlueRetro.IsEffectivelyVisible);      // the first thing the player sees
        Assert.False(w.StartOver.IsEffectivelyVisible);
        await Until(() => w.Next.Text == "Found your adapter: BlueRetro v1.8.3.", "found behind the question");
        Assert.False(w.WifiName.IsEffectivelyVisible);
        Click(w.WantAether);
        Assert.True(w.WifiName.IsEffectivelyVisible);       // it was found already: no wait
        Assert.False(w.WantAether.IsEffectivelyVisible);
        Assert.True(w.MayClose);
        Assert.True(w.Rescue.IsEffectivelyVisible);         // read while everything still works
        Assert.Contains("five times", w.Rescue.Text);
        Click(w.Main);
        Assert.Equal("Enter the name of your WiFi.", w.Wrong.Text);
        w.WifiName.Text = "Home"; w.WifiPassword.Text = "short";
        Click(w.Main);
        Assert.Contains("at least 8", w.Wrong.Text);
        Assert.Equal(0, a.Starts);
        w.WifiPassword.Text = "password1";
        Click(w.Main);
        await Until(() => w.Page.IsVisible, "installed");
        Assert.False(w.WifiName.IsEffectivelyVisible);
        Assert.Equal(1, a.Starts);
        Assert.True(w.Rescue.IsEffectivelyVisible);
        Click(w.Back);
        await Until(() => a.Backs == 1 && w.Line.Text == "BlueRetro is back.", "back");
        w.Close();
        await w.Finished.WaitAsync(TimeSpan.FromSeconds(10));
        return true;
    });

    [Theory]
    [InlineData(FakeAdapter.Runs.Full, "BlueRetro is back.", 1)]
    [InlineData(FakeAdapter.Runs.BlueRetro, "This adapter already has BlueRetro.", 0)]
    public async Task Put_BlueRetro_back_from_the_first_question(FakeAdapter.Runs has, string says, int backs) => await HeadlessApp.Run(async () =>
    {
        var a = new FakeAdapter { Now = has };
        var w = new AdapterWindow(new AdapterSession(a, a, FakeAdapter.Door(), true, Fast));
        w.Show();
        Click(w.WantBlueRetro);                             // pressed before anything was found
        await Until(() => w.Line.Text == says, says);
        Assert.Equal((backs, 0), (a.Backs, a.Starts));
        Click(w.StartOver);
        Assert.True(w.WantAether.IsEffectivelyVisible);
        w.Close();
        await w.Finished.WaitAsync(TimeSpan.FromSeconds(10));
        return true;
    });

    [Fact]
    public async Task Put_BlueRetro_back_that_was_answered_is_not_kept_for_the_next_adapter() => await HeadlessApp.Run(async () =>
    {
        var a = new FakeAdapter { Now = FakeAdapter.Runs.BlueRetro };
        var w = new AdapterWindow(new AdapterSession(a, a, FakeAdapter.Door(), true, Fast with { Gone = TimeSpan.FromMilliseconds(400) }));
        w.Show();
        Click(w.WantBlueRetro);
        await Until(() => w.Line.Text == "This adapter already has BlueRetro.", "answered");
        a.Neighbour = new FakeAdapter { Now = FakeAdapter.Runs.Full, Host = "192.0.2.8" };
        a.Now = FakeAdapter.Runs.Off; a.Drop();
        await Until(() => w.Back.IsEffectivelyVisible, "the other one's page");
        await Task.Delay(300);
        Assert.Empty(a.Neighbour.Asked);
        Click(w.Back);
        await Until(() => a.Neighbour.Backs == 1, "pressed for this one");
        Assert.False(w.MayClose);                           // it waits for that one's BlueRetro, which this stand-in doesn't play
        w.Close();
        w.Close();
        await w.Finished.WaitAsync(TimeSpan.FromSeconds(10));
        return true;
    });

    [Fact]
    public async Task The_File_menu_opens_it() => await HeadlessApp.Run(async () =>
    {
        var m = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
        m.Show();
        var shown = new TaskCompletionSource<AdapterWindow>();
        m.AdapterPrompt = (_, x) => { shown.SetResult(x); return Task.CompletedTask; };
        m.GetLogicalDescendants().OfType<Menu>().First().Items.OfType<MenuItem>().Single(x => (x.Header as string) == "_File")
         .Items.OfType<MenuItem>().Single(x => (x.Header as string) == MainWindow.AdapterMenuItem).Command!.Execute(null);
        Assert.StartsWith("Setup WiFi Adapter", (await shown.Task.WaitAsync(TimeSpan.FromSeconds(10))).Title);
        return true;
    });
}
